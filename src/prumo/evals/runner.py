from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from prumo.bancada import Bancada
from prumo.erros import ErroBancada

_SENSIVEL = ("KEY", "SECRET", "TOKEN", "PASSWORD", "PASSWD", "CREDENTIAL")


def raiz_do_repositorio() -> Path:
    return Path(__file__).resolve().parents[3]


def carregar_conjunto():
    caminho = raiz_do_repositorio() / "evals" / "conjunto.py"
    spec = importlib.util.spec_from_file_location("prumo_conjunto_eval", caminho)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(caminho)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return list(modulo.TAREFAS)


def redigir(texto: str) -> str:
    limpo = texto or ""
    for nome in ("OPENAI_API_KEY",):
        valor = os.environ.get(nome, "")
        if valor and valor in limpo:
            limpo = limpo.replace(valor, "[redigido]")
    return limpo


def executar_conjunto(provedor, tarefas, pasta: Path, modelo: str = "", timeout_s: float = 90) -> dict:
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    identificador = getattr(provedor, "id", "")
    nome = getattr(provedor, "nome", identificador)
    if hasattr(provedor, "disponivel") and not provedor.disponivel():
        mensagem = ""
        if hasattr(provedor, "erro"):
            mensagem = provedor.erro() or ""
        return _cabecalho(
            identificador,
            nome,
            modelo,
            len(tarefas),
            [],
            0,
            False,
            mensagem or "O provedor está indisponível.",
        )
    modelos = provedor.listar_modelos()
    if not modelos:
        return _cabecalho(
            identificador,
            nome,
            modelo,
            len(tarefas),
            [],
            0,
            False,
            "O provedor não listou modelos.",
        )
    escolhido = modelo or modelos[0].id
    if not any(item.id == escolhido for item in modelos):
        return _cabecalho(
            identificador,
            nome,
            escolhido,
            len(tarefas),
            [],
            0,
            False,
            "O modelo escolhido não está neste provedor.",
        )
    inicio = time.perf_counter()
    resultados = [_uma(provedor, tarefa, pasta, escolhido, timeout_s) for tarefa in tarefas]
    duracao = time.perf_counter() - inicio
    return _cabecalho(identificador, nome, escolhido, len(tarefas), resultados, duracao, True, "")


def escrever_relatorio(relatorio: dict, pasta: Path) -> tuple[Path, Path]:
    destino = Path(pasta)
    destino.mkdir(parents=True, exist_ok=True)
    corpo = json.loads(redigir(json.dumps(relatorio, ensure_ascii=False)))
    json_path = destino / "relatorio.json"
    md_path = destino / "relatorio.md"
    json_path.write_text(json.dumps(corpo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(_markdown(corpo), encoding="utf-8")
    return json_path, md_path


def _cabecalho(identificador, nome, modelo, total, resultados, duracao, executado, erro) -> dict:
    acertos = sum(1 for item in resultados if item["ok"])
    taxa = round(acertos / total, 4) if total else 0
    return {
        "provedor": identificador,
        "provedor_nome": nome,
        "modelo": modelo,
        "executado": executado,
        "erro": redigir(erro),
        "total": total,
        "acertos": acertos,
        "taxa": taxa,
        "duracao_s": round(duracao, 3),
        "resultados": resultados,
    }


def _uma(provedor, tarefa, pasta: Path, modelo: str, timeout_s: float) -> dict:
    inicio = time.perf_counter()
    if not _id_seguro(tarefa.id):
        return _resultado(tarefa, False, inicio, "Identificador de tarefa inválido.")
    raiz = pasta / "repos" / tarefa.id
    dados = pasta / "dados" / tarefa.id
    try:
        _preparar(raiz, tarefa.arquivos)
        mesa = Bancada(dados, provedor)
        mesa.estado.modelo = modelo
        mesa.adicionar_projeto(str(raiz))
        mesa.criar_tarefa(tarefa.intencao, "", False, False)
        item = mesa.estado.tarefas[-1]
        mesa.definir_permissoes(item.id, "tarefa", "tarefa")
        mesa.iniciar_turno(item.id, tarefa.intencao)
    except ErroBancada as exc:
        return _resultado(tarefa, False, inicio, exc.mensagem)
    except Exception as exc:
        return _resultado(tarefa, False, inicio, str(exc))
    if not _esperar(lambda: not mesa._ocupado, timeout_s):
        return _resultado(tarefa, False, inicio, "Tempo esgotado.")
    resposta = _textos(item, "assistant")
    falhas: list[str] = []
    for trecho in tarefa.contem:
        if trecho not in resposta:
            falhas.append(f"A resposta não contém {trecho!r}.")
            break
    ok_codigo, detalhe = _checar(raiz, tarefa.checagem)
    if not ok_codigo:
        falhas.append(detalhe or "A checagem falhou.")
    return _resultado(tarefa, not falhas, inicio, " ".join(falhas))


def _preparar(raiz: Path, arquivos: dict[str, str]) -> None:
    raiz.mkdir(parents=True, exist_ok=True)
    for nome, conteudo in arquivos.items():
        if not _caminho_relativo(nome):
            raise ValueError(f"Arquivo inicial fora do repositório: {nome}")
        destino = raiz / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo, encoding="utf-8")


def _checar(raiz: Path, codigo: str) -> tuple[bool, str]:
    if not (codigo or "").strip():
        return False, "A tarefa não tem checagem."
    try:
        resultado = subprocess.run(
            [sys.executable, "-c", codigo],
            cwd=raiz,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            env=_ambiente(),
        )
    except subprocess.TimeoutExpired:
        return False, "A checagem passou do tempo."
    except OSError as exc:
        return False, str(exc)
    if resultado.returncode == 0:
        return True, ""
    detalhe = (resultado.stderr or resultado.stdout or "A checagem falhou.").strip()
    return False, redigir(detalhe)[-500:]


def _textos(tarefa, papel: str) -> str:
    partes = []
    for mensagem in tarefa.mensagens:
        if mensagem.get("role") == papel and mensagem.get("content"):
            partes.append(mensagem["content"])
    return "\n".join(partes)


def _resultado(tarefa, ok: bool, inicio: float, erro: str) -> dict:
    return {
        "id": tarefa.id,
        "titulo": tarefa.titulo,
        "ok": ok,
        "duracao_s": round(time.perf_counter() - inicio, 3),
        "erro": redigir(erro),
    }


def _esperar(condicao, timeout_s: float) -> bool:
    limite = time.monotonic() + timeout_s
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.01)
    return bool(condicao())


def _id_seguro(valor: str) -> bool:
    return bool(valor) and valor.replace("-", "").isalnum() and valor == valor.lower() and ".." not in valor and "/" not in valor


def _caminho_relativo(nome: str) -> bool:
    bruto = (nome or "").replace("\\", "/")
    if not bruto or bruto.startswith("/") or bruto.startswith("~") or ".." in Path(bruto).parts:
        return False
    return True


def _ambiente() -> dict[str, str]:
    ambiente = {}
    for chave, valor in os.environ.items():
        nome = chave.upper()
        if any(parte in nome for parte in _SENSIVEL):
            continue
        ambiente[chave] = valor
    ambiente["PYTHONDONTWRITEBYTECODE"] = "1"
    ambiente["PYTHONIOENCODING"] = "utf-8"
    ambiente["PYTHONPATH"] = ""
    return ambiente


def _markdown(relatorio: dict) -> str:
    taxa = relatorio["taxa"] * 100
    linhas = [
        "# Relatório de avaliação",
        "",
        f"- Provedor: {relatorio.get('provedor_nome') or relatorio.get('provedor')}",
        f"- Modelo: {relatorio.get('modelo') or '—'}",
        f"- Executado: {'sim' if relatorio.get('executado') else 'não'}",
        f"- Tarefas: {relatorio['total']}",
        f"- Acertos: {relatorio['acertos']}",
        f"- Taxa: {taxa:.1f}%",
        f"- Tempo: {relatorio['duracao_s']} s",
    ]
    if relatorio.get("erro"):
        linhas.append(f"- Erro: {relatorio['erro']}")
    linhas.extend(["", "| Tarefa | Resultado | Tempo | Erro |", "| --- | --- | --- | --- |"])
    for item in relatorio.get("resultados") or []:
        resultado = "acerto" if item["ok"] else "erro"
        detalhe = (item.get("erro") or "").replace("|", "/").replace("\n", " ")
        linhas.append(f"| {item['id']} | {resultado} | {item['duracao_s']} s | {detalhe} |")
    linhas.append("")
    return "\n".join(linhas)
