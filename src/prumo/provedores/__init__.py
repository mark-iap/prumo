from __future__ import annotations

from prumo.provedores.base import Evento, Modelo, Pedido, Provedor
from prumo.provedores.ollama import OllamaProvedor

__all__ = ["Evento", "Modelo", "OllamaProvedor", "Pedido", "Provedor", "criar"]


def criar(identificador: str = "ollama", pasta_dados=None) -> Provedor:
    if identificador != "ollama":
        raise KeyError(identificador)
    return OllamaProvedor(pasta_dados=pasta_dados)
