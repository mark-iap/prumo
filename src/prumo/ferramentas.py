from __future__ import annotations

import os
from pathlib import Path

PRECISA_PERMISSAO = {"escrever_arquivo", "executar"}
BLOQUEADAS_NO_PLANO = {"escrever_arquivo", "executar"}
IGNORADOS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".prumo"}
TETO_LEITURA = 400
TETO_BUSCA = 40
TETO_LISTA = 200
TETO_ESCRITA = 1_000_000


def esquemas_para(modo_plano: bool) -> list[dict]:
    if not modo_plano:
        return esquemas()
    return [item for item in esquemas() if item["function"]["name"] not in BLOQUEADAS_NO_PLANO]


def esquemas() -> list[dict]:
    def ferramenta(nome: str, descricao: str, propriedades: dict, obrigatorios: list[str]) -> dict:
        return {
            "type": "function",
            "function": {
                "name": nome,
                "description": descricao,
                "parameters": {
                    "type": "object",
                    "properties": propriedades,
                    "required": obrigatorios,
                },
            },
        }

    texto = {"type": "string"}
    return [
        ferramenta(
            "ler_arquivo",
            "Lê um arquivo do repositório. Caminho relativo à raiz. Use inicio e fim para um intervalo de linhas.",
            {"caminho": texto, "inicio": {"type": "integer"}, "fim": {"type": "integer"}},
            ["caminho"],
        ),
        ferramenta(
            "listar",
            "Lista arquivos e pastas. Caminho relativo; vazio é a raiz.",
            {"caminho": texto},
            [],
        ),
        ferramenta(
            "buscar",
            "Procura um texto literal nos arquivos do repositório.",
            {"texto": texto, "caminho": texto},
            ["texto"],
        ),
        ferramenta(
            "escrever_arquivo",
            "Reescreve um arquivo inteiro. Leia o arquivo antes. Caminho relativo à raiz.",
            {"caminho": texto, "conteudo": texto},
            ["caminho", "conteudo"],
        ),
        ferramenta(
            "executar",
            "Executa um comando no shell, na raiz do repositório. A pessoa precisa aprovar.",
            {"comando": texto},
            ["comando"],
        ),
        ferramenta(
            "atualizar_plano",
            "Substitui o plano da tarefa. No modo plano esta é a única escrita permitida.",
            {"texto": texto},
            ["texto"],
        ),
        ferramenta(
            "web_search",
            "Pesquisa na web por informação atual que não está no repositório: documentação, API ou a causa de um erro. Não use quando o código local já responde.",
            {"consulta": texto},
            ["consulta"],
        ),
    ]


def caminho_interno(raiz: Path, relativo: str) -> Path:
    bruto = (relativo or "").strip().replace("\\", "/")
    if not bruto or bruto == ".":
        return raiz.resolve()
    if bruto.startswith("/") or bruto.startswith("~"):
        raise ValueError("Use um caminho relativo ao repositório.")
    candidato = Path(bruto)
    if candidato.is_absolute() or candidato.drive:
        raise ValueError("Use um caminho relativo ao repositório.")
    raiz_resolvida = raiz.resolve()
    destino = (raiz_resolvida / candidato).resolve()
    if not destino.is_relative_to(raiz_resolvida):
        raise ValueError("O caminho sai do repositório.")
    return destino


def executar_ferramenta(nome: str, argumentos: dict, raiz: Path) -> str:
    try:
        if nome == "ler_arquivo":
            return _ler(raiz, argumentos)
        if nome == "listar":
            return _listar(raiz, str(argumentos.get("caminho") or ""))
        if nome == "buscar":
            return _buscar(raiz, str(argumentos.get("texto") or ""), str(argumentos.get("caminho") or ""))
        if nome == "escrever_arquivo":
            return _escrever(raiz, argumentos)
        if nome == "web_search":
            from prumo.web import pesquisar_web

            return pesquisar_web(str(argumentos.get("consulta") or ""))
        if nome == "executar":
            from prumo.difftexto import encerrar_processo

            comando = str(argumentos.get("comando") or "").strip()
            if not comando or "\x00" in comando:
                return "ERRO: comando vazio."
            codigo, saida = encerrar_processo(comando, raiz, 120)
            corpo = saida[:6000]
            return f"código {codigo}\n{corpo}".strip()
        return f"ERRO: ferramenta desconhecida: {nome}"
    except ValueError as exc:
        return f"ERRO: {exc}"
    except OSError as exc:
        return f"ERRO: {exc}"


def _ler(raiz: Path, argumentos: dict) -> str:
    destino = caminho_interno(raiz, str(argumentos.get("caminho") or ""))
    if not destino.is_file():
        return "ERRO: arquivo não encontrado."
    bruto = destino.read_bytes()
    if b"\0" in bruto[:1024]:
        return "ERRO: arquivo binário."
    linhas = bruto.decode("utf-8", errors="replace").splitlines()
    inicio = _linha(argumentos.get("inicio"), 1)
    fim = _linha(argumentos.get("fim"), len(linhas))
    inicio = max(1, inicio)
    fim = min(len(linhas), max(inicio, fim))
    recorte = linhas[inicio - 1 : fim]
    aviso = ""
    if len(recorte) > TETO_LEITURA:
        recorte = recorte[:TETO_LEITURA]
        aviso = f"\n[truncado em {TETO_LEITURA} linhas]"
    corpo = "\n".join(f"{inicio + desloc}|{linha}" for desloc, linha in enumerate(recorte))
    return (corpo or "(vazio)") + aviso


def _listar(raiz: Path, relativo: str) -> str:
    destino = caminho_interno(raiz, relativo)
    if not destino.exists():
        return "ERRO: caminho não encontrado."
    if destino.is_file():
        return destino.name
    nomes: list[str] = []
    for item in sorted(destino.iterdir(), key=lambda caminho: (not caminho.is_dir(), caminho.name.lower())):
        if item.name in IGNORADOS:
            continue
        sufixo = "/" if item.is_dir() else ""
        nomes.append(item.name + sufixo)
        if len(nomes) >= TETO_LISTA:
            nomes.append("…")
            break
    return "\n".join(nomes) or "(vazio)"


def _buscar(raiz: Path, texto: str, relativo: str) -> str:
    if not texto.strip():
        return "ERRO: texto vazio."
    base = caminho_interno(raiz, relativo)
    achados: list[str] = []
    arquivos = [base] if base.is_file() else _arquivos(base)
    for arquivo in arquivos:
        if len(achados) >= TETO_BUSCA:
            break
        try:
            bruto = arquivo.read_bytes()
        except OSError:
            continue
        if b"\0" in bruto[:1024] or len(bruto) > 200_000:
            continue
        for numero, linha in enumerate(bruto.decode("utf-8", errors="replace").splitlines(), start=1):
            if texto in linha:
                try:
                    rel = arquivo.resolve().relative_to(raiz.resolve()).as_posix()
                except ValueError:
                    continue
                achados.append(f"{rel}:{numero}:{linha[:240]}")
                if len(achados) >= TETO_BUSCA:
                    break
    if len(achados) >= TETO_BUSCA:
        achados.append("…")
    return "\n".join(achados) or "(nenhum)"


def _escrever(raiz: Path, argumentos: dict) -> str:
    relativo = str(argumentos.get("caminho") or "").strip()
    destino = caminho_interno(raiz, relativo)
    conteudo = argumentos.get("conteudo")
    if not isinstance(conteudo, str):
        return "ERRO: conteudo precisa ser texto."
    if len(conteudo) > TETO_ESCRITA:
        return "ERRO: arquivo grande demais."
    if destino.exists() and not destino.is_file():
        return "ERRO: o caminho não é um arquivo."
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(conteudo, encoding="utf-8", newline="\n")
    rel = destino.resolve().relative_to(raiz.resolve()).as_posix()
    return f"Arquivo escrito: {rel} ({conteudo.count(chr(10)) + 1} linhas)."


def _arquivos(base: Path) -> list[Path]:
    achados: list[Path] = []
    for atual, pastas, arquivos in os.walk(base):
        pastas[:] = [nome for nome in pastas if nome not in IGNORADOS and not nome.startswith(".git")]
        for nome in arquivos:
            achados.append(Path(atual) / nome)
            if len(achados) > 4000:
                return achados
    return achados


def _linha(valor: object, padrao: int) -> int:
    try:
        if valor is None or valor == "":
            return padrao
        return int(valor)
    except (TypeError, ValueError):
        return padrao
