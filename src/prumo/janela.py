from __future__ import annotations

import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path


def porta_livre(preferida: int) -> int:
    for porta in range(preferida, preferida + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", porta))
            except OSError:
                continue
            return porta
    raise RuntimeError("Não há porta local livre para o Prumo.")


def esperar(url: str, timeout: float = 8) -> None:
    import urllib.request

    limite = time.time() + timeout
    while time.time() < limite:
        try:
            with urllib.request.urlopen(url, timeout=0.4) as resposta:
                if resposta.status == 200:
                    return
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("A bancada não respondeu.")


def _navegador_app(url: str, perfil: Path | None = None) -> subprocess.Popen | None:
    candidatos = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    ]
    for candidato in candidatos:
        if candidato.exists():
            comando = [str(candidato), f"--app={url}", "--new-window", "--disable-extensions"]
            if perfil is not None:
                perfil.mkdir(parents=True, exist_ok=True)
                comando.append(f"--user-data-dir={perfil}")
            return subprocess.Popen(
                comando,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    return None


def abrir(url: str, perfil: Path | None = None) -> None:
    if sys.platform == "win32":
        processo = _navegador_app(url, perfil)
        if processo is not None:
            processo.wait()
            return
    webbrowser.open(url)
    print(f"Prumo em {url}. Interrompa este processo para encerrar.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        return
