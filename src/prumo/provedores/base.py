from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Protocol


@dataclass(frozen=True)
class Modelo:
    id: str
    nome: str
    aceita_ferramentas: bool
    contexto_anunciado: int
    ferramentas_confirmadas: bool


@dataclass(frozen=True)
class Evento:
    tipo: str
    texto: str = ""
    nome: str = ""
    argumentos: dict = field(default_factory=dict)
    id_chamada: str = ""
    tokens_prompt: int | None = None
    tokens_resposta: int | None = None


@dataclass
class Pedido:
    modelo: str
    mensagens: list[dict]
    ferramentas: list[dict]
    janela: int


class Provedor(Protocol):
    id: str
    nome: str

    def listar_modelos(self) -> list[Modelo]: ...

    def limite_contexto(self, modelo: str, janela: int) -> int: ...

    def conversar(self, pedido: Pedido) -> Iterator[Evento]: ...

    def disponivel(self) -> bool: ...
