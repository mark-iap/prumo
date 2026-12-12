from __future__ import annotations

from prumo.provedores.base import Evento, Modelo, Pedido, Provedor
from prumo.provedores.ollama import OllamaProvedor
from prumo.provedores.openai_compativel import OpenAICompativel

__all__ = ["Evento", "Modelo", "OllamaProvedor", "OpenAICompativel", "Pedido", "Provedor", "criar"]


def criar(identificador: str = "ollama", pasta_dados=None) -> Provedor:
    if identificador == "ollama":
        return OllamaProvedor(pasta_dados=pasta_dados)
    if identificador == "openai":
        return OpenAICompativel(pasta_dados=pasta_dados)
    raise KeyError(identificador)
