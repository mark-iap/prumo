from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

FRASE = "A alteração conferida contra a intenção, o diff e o teste."


def pasta_dados() -> Path:
    bruto = os.environ.get("PRUMO_DADOS")
    pasta = Path(bruto) if bruto else Path.home() / ".prumo"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def sugerir_verificacao(raiz: Path) -> str:
    if _tem_pytest(raiz):
        return "python -m pytest"
    if (raiz / "package.json").is_file() and _script_npm(raiz, "test"):
        return "npm test"
    if (raiz / "Cargo.toml").is_file():
        return "cargo test"
    if (raiz / "go.mod").is_file():
        return "go test ./..."
    return ""


def escolher_pasta() -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        raise RuntimeError("pasta") from exc
    raiz = tk.Tk()
    raiz.withdraw()
    try:
        raiz.attributes("-topmost", True)
        raiz.lift()
    except tk.TclError:
        pass
    caminho = filedialog.askdirectory(title="Abrir repositório no Prumo", parent=raiz)
    raiz.destroy()
    return caminho or ""


def gravar_instancia(pasta: Path, porta: int) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "instancia.json").write_text(
        json.dumps({"pid": os.getpid(), "porta": porta}, indent=2),
        encoding="utf-8",
    )


def encerrar_instancia(pasta: Path) -> None:
    arquivo = pasta / "instancia.json"
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return
    if dados.get("pid") == os.getpid():
        arquivo.unlink(missing_ok=True)


def url_da_instancia(pasta: Path) -> str | None:
    try:
        dados = json.loads((pasta / "instancia.json").read_text(encoding="utf-8"))
        porta = int(dados["porta"])
        pid = int(dados["pid"])
    except (OSError, json.JSONDecodeError, TypeError, KeyError, ValueError):
        return None
    if pid == os.getpid() or not _pid_vivo(pid):
        return None
    url = f"http://127.0.0.1:{porta}/"
    try:
        with urllib.request.urlopen(url + "api/painel", timeout=0.6) as resposta:
            corpo = json.loads(resposta.read().decode("utf-8"))
    except (OSError, json.JSONDecodeError, TimeoutError, ValueError):
        return None
    produto = corpo.get("produto") if isinstance(corpo, dict) else None
    if not isinstance(produto, dict) or produto.get("nome") != "Prumo":
        return None
    return url


def _pid_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _tem_pytest(raiz: Path) -> bool:
    marcas = ("pyproject.toml", "pytest.ini", "tox.ini", "setup.cfg")
    if any((raiz / nome).is_file() for nome in marcas) and ((raiz / "tests").is_dir() or (raiz / "test").is_dir()):
        return True
    return (raiz / "pytest.ini").is_file()


def _script_npm(raiz: Path, nome: str) -> bool:
    try:
        corpo = json.loads((raiz / "package.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return False
    scripts = corpo.get("scripts") if isinstance(corpo, dict) else None
    return isinstance(scripts, dict) and nome in scripts
