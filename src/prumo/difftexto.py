from __future__ import annotations

import difflib
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CRIACAO = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TETO = 150_000


@dataclass(frozen=True)
class Trecho:
    id: str
    arquivo: str
    cabecalho: str
    texto: str


@dataclass(frozen=True)
class DiffPronto:
    texto: str
    trechos: tuple[Trecho, ...]
    truncado: bool
    arquivos: tuple[str, ...]


def _git(raiz: Path, args: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=raiz,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
            creationflags=CRIACAO,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _dentro_do_repositorio(raiz: Path, relativo: str) -> bool:
    from prumo.ferramentas import caminho_interno

    try:
        caminho_interno(raiz, relativo)
    except ValueError:
        return False
    return True


def _sem_git(raiz: Path) -> bool:
    resultado = _git(raiz, ["rev-parse", "--is-inside-work-tree"])
    return resultado is None or resultado.returncode != 0


def do_repositorio(raiz: Path, somente: set[str] | None = None) -> str:
    if _sem_git(raiz):
        return ""
    partes: list[str] = []
    cabeca = _git(raiz, ["rev-parse", "--verify", "HEAD"])
    if cabeca is not None and cabeca.returncode == 0:
        diff = _git(raiz, ["diff", "--no-color", "--no-ext-diff", "HEAD"])
    else:
        diff = _git(raiz, ["diff", "--no-color", "--no-ext-diff"])
    if diff is not None and diff.stdout.strip():
        partes.append(diff.stdout.strip())
    outros = _git(raiz, ["ls-files", "--others", "--exclude-standard"])
    if outros is not None and outros.returncode == 0:
        for relativo in outros.stdout.splitlines():
            relativo = relativo.strip().replace("\\", "/")
            if not relativo:
                continue
            if somente is not None and relativo not in somente:
                continue
            if not _dentro_do_repositorio(raiz, relativo):
                continue
            partes.append(_diff_novo(raiz / relativo, relativo))
    texto = "\n".join(parte for parte in partes if parte.strip())
    if somente is None:
        return texto
    return _filtrar(texto, somente)


def _diff_novo(caminho: Path, relativo: str) -> str:
    try:
        bruto = caminho.read_bytes()
    except OSError:
        return ""
    if b"\0" in bruto[:1024]:
        return f"diff --git a/{relativo} b/{relativo}\nnew file mode 100644\nBinary files differ\n"
    texto = bruto.decode("utf-8", errors="replace")
    linhas = texto.splitlines()
    corpo = "\n".join(f"+{linha}" for linha in linhas) or "+"
    quantidade = max(1, len(linhas))
    return (
        f"diff --git a/{relativo} b/{relativo}\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        f"+++ b/{relativo}\n"
        f"@@ -0,0 +1,{quantidade} @@\n"
        f"{corpo}\n"
    )


def diff_de_textos(relativo: str, antes: str | None, depois: str | None) -> str:
    if antes is None and depois is None:
        return ""
    if antes is None:
        antes = ""
        cabeca = (
            f"diff --git a/{relativo} b/{relativo}\n"
            "new file mode 100644\n"
            "--- /dev/null\n"
            f"+++ b/{relativo}\n"
        )
    elif depois is None:
        cabeca = (
            f"diff --git a/{relativo} b/{relativo}\n"
            "deleted file mode 100644\n"
            f"--- a/{relativo}\n"
            "+++ /dev/null\n"
        )
        depois = ""
    else:
        cabeca = f"diff --git a/{relativo} b/{relativo}\n--- a/{relativo}\n+++ b/{relativo}\n"
    miolo = "\n".join(
        difflib.unified_diff(
            antes.splitlines(),
            (depois or "").splitlines(),
            fromfile=f"a/{relativo}",
            tofile=f"b/{relativo}",
            lineterm="",
            n=3,
        )
    )
    if miolo.startswith("--- "):
        linhas = miolo.splitlines()
        miolo = "\n".join(linhas[2:])
    if not miolo.strip():
        return ""
    return cabeca + miolo + "\n"


def lembrar_original(pasta: Path, tarefa_id: str, raiz: Path, relativo: str) -> None:
    base = pasta / tarefa_id
    manifesto_path = base / "manifesto.json"
    try:
        manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        manifesto = {}
    if relativo in manifesto:
        return
    origem = (raiz / relativo)
    destino = base / "arquivos" / relativo
    if origem.is_file():
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(origem.read_bytes())
        manifesto[relativo] = True
    else:
        manifesto[relativo] = False
    base.mkdir(parents=True, exist_ok=True)
    manifesto_path.write_text(json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")


def diff_sombras(pasta: Path, tarefa_id: str, raiz: Path, somente: set[str] | None) -> str:
    base = pasta / tarefa_id
    try:
        manifesto = json.loads((base / "manifesto.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    partes: list[str] = []
    for relativo, existia in manifesto.items():
        if somente is not None and relativo not in somente:
            continue
        atual = raiz / relativo
        if existia:
            try:
                antes = (base / "arquivos" / relativo).read_text(encoding="utf-8", errors="replace")
            except OSError:
                antes = ""
            if atual.is_file():
                depois = atual.read_text(encoding="utf-8", errors="replace")
                partes.append(diff_de_textos(relativo, antes, depois))
            else:
                partes.append(diff_de_textos(relativo, antes, None))
        elif atual.is_file():
            partes.append(_diff_novo(atual, relativo))
    return "\n".join(parte for parte in partes if parte.strip())


def preparar(texto: str) -> DiffPronto:
    truncado = len(texto) > TETO
    if truncado:
        texto = texto[:TETO] + "\n\n[diff truncado]\n"
    trechos = parsear(texto)
    arquivos = tuple(dict.fromkeys(trecho.arquivo for trecho in trechos))
    return DiffPronto(texto=texto, trechos=tuple(trechos), truncado=truncado, arquivos=arquivos)


def parsear(texto: str) -> list[Trecho]:
    if not texto.strip():
        return []
    blocos = _blocos(texto)
    trechos: list[Trecho] = []
    for indice_arquivo, bloco in enumerate(blocos):
        linhas = bloco.splitlines()
        arquivo = _nome_arquivo(linhas)
        miolo: list[str] = []
        cabecalho = ""
        indice_trecho = 0

        def fechar() -> None:
            nonlocal miolo, cabecalho, indice_trecho
            if not cabecalho:
                return
            trechos.append(
                Trecho(
                    id=f"{indice_arquivo}:{indice_trecho}",
                    arquivo=arquivo,
                    cabecalho=cabecalho,
                    texto="\n".join([cabecalho, *miolo]).strip() + "\n",
                )
            )
            indice_trecho += 1
            miolo = []
            cabecalho = ""

        for linha in linhas:
            if linha.startswith("@@"):
                fechar()
                cabecalho = linha
                continue
            if cabecalho:
                miolo.append(linha)
        fechar()
        if not any(trecho.arquivo == arquivo and trecho.id.startswith(f"{indice_arquivo}:") for trecho in trechos):
            if arquivo and any(linha.startswith("Binary files") for linha in linhas):
                trechos.append(
                    Trecho(
                        id=f"{indice_arquivo}:0",
                        arquivo=arquivo,
                        cabecalho="binário",
                        texto="\n".join(linhas).strip() + "\n",
                    )
                )
    return trechos


def _blocos(texto: str) -> list[str]:
    linhas = texto.splitlines()
    blocos: list[list[str]] = []
    atual: list[str] = []
    for linha in linhas:
        if linha.startswith("diff --git ") and atual:
            blocos.append(atual)
            atual = [linha]
        else:
            atual.append(linha)
    if atual:
        blocos.append(atual)
    return ["\n".join(bloco) for bloco in blocos if bloco]


def _nome_arquivo(linhas: list[str]) -> str:
    for linha in linhas:
        if linha.startswith("+++ "):
            nome = linha[4:].strip()
            if nome.startswith("b/"):
                nome = nome[2:]
            if nome != "/dev/null":
                return nome.replace("\\", "/")
    for linha in linhas:
        if linha.startswith("diff --git "):
            partes = linha.split(" b/", 1)
            if len(partes) == 2:
                return partes[1].strip().replace("\\", "/")
    return "arquivo"


def _filtrar(texto: str, somente: set[str]) -> str:
    if not somente:
        return ""
    blocos = []
    for bloco in _blocos(texto):
        nome = _nome_arquivo(bloco.splitlines())
        if nome in somente:
            blocos.append(bloco)
    return "\n".join(blocos)


def ramo(raiz: Path) -> str:
    if _sem_git(raiz):
        return ""
    resultado = _git(raiz, ["rev-parse", "--abbrev-ref", "HEAD"])
    if resultado is None or resultado.returncode != 0:
        return ""
    nome = resultado.stdout.strip()
    if nome == "HEAD":
        return "destacado"
    return nome


def encerrar_processo(comando: str, raiz: Path, timeout: int) -> tuple[int, str]:
    try:
        resultado = subprocess.run(
            comando,
            cwd=raiz,
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=CRIACAO,
        )
    except subprocess.TimeoutExpired as exc:
        saida = (exc.stdout or "") + (exc.stderr or "")
        return 124, (saida + f"\nTempo esgotado depois de {timeout}s.").strip()
    except OSError as exc:
        return 1, str(exc)
    saida = ((resultado.stdout or "") + (resultado.stderr or "")).strip()
    if sys.platform == "win32" and resultado.returncode == 1 and not saida:
        saida = "O comando terminou com código 1."
    return resultado.returncode, saida
