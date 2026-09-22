from __future__ import annotations

import subprocess
import threading
from pathlib import Path

from prumo.bancada import Bancada
from prumo.provedores.base import Evento, Modelo


class ProvedorFalso:
    id = "falso"
    nome = "Falso"

    def __init__(self) -> None:
        self.pedidos = []
        self.eventos: list[Evento] = [
            Evento(tipo="texto", texto="pronto"),
            Evento(tipo="fim", tokens_prompt=12),
        ]

    def listar_modelos(self) -> list[Modelo]:
        return [Modelo("falso", "falso", True, 8192, True)]

    def limite_contexto(self, modelo: str, janela: int) -> int:
        return janela

    def disponivel(self) -> bool:
        return True

    def conversar(self, pedido):
        self.pedidos.append(pedido)
        yield from self.eventos


class ProvedorSemFerramenta(ProvedorFalso):
    def listar_modelos(self) -> list[Modelo]:
        return [Modelo("cego", "cego", False, 8192, True)]


def bancada(pasta: Path, provedor=None) -> Bancada:
    mesa = Bancada(pasta / "dados", provedor or ProvedorFalso())
    mesa.estado.modelo = mesa.provedor.listar_modelos()[0].id
    return mesa


def repo_git(pasta: Path) -> Path:
    raiz = pasta / "repo"
    raiz.mkdir()
    (raiz / "leia.txt").write_text("ola\n", encoding="utf-8")
    comandos = [
        ["git", "init"],
        ["git", "config", "user.email", "prumo@teste"],
        ["git", "config", "user.name", "Prumo"],
        ["git", "add", "leia.txt"],
        ["git", "commit", "-m", "base"],
    ]
    for comando in comandos:
        subprocess.run(comando, cwd=raiz, check=True, capture_output=True, text=True)
    return raiz


def esperar(condicao, timeout: float = 3) -> bool:
    limite = threading.Event()

    def pulsar():
        if condicao():
            limite.set()

    inicio = __import__("time").time()
    while __import__("time").time() - inicio < timeout:
        pulsar()
        if limite.is_set():
            return True
        __import__("time").sleep(0.02)
    return condicao()
