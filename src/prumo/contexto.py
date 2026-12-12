from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Parte:
    nome: str
    tokens: int


@dataclass(frozen=True)
class Avaliacao:
    usado: int
    janela: int
    limite: int
    reserva: int
    cabe: bool
    partes: tuple[Parte, ...]


def estimar_texto(texto: str) -> int:
    if not texto:
        return 0
    return (len(texto) + 3) // 4


def estimar_json(valor: object) -> int:
    if valor is None:
        return 0
    return estimar_texto(json.dumps(valor, ensure_ascii=False, default=str))


def reserva_de(janela: int) -> int:
    metade = max(1, janela // 2)
    desejada = max(256, janela // 5)
    return min(desejada, metade)


def avaliar(partes: list[Parte], janela: int) -> Avaliacao:
    reserva = reserva_de(janela)
    limite = janela - reserva
    usado = sum(parte.tokens for parte in partes)
    return Avaliacao(
        usado=usado,
        janela=janela,
        limite=limite,
        reserva=reserva,
        cabe=limite > 0 and usado <= limite,
        partes=tuple(partes),
    )


def explicar_recusa(avaliacao: Avaliacao) -> str:
    linhas = [
        (
            f"A tarefa não segue: o contexto ocupa cerca de {avaliacao.usado} tokens "
            f"e a janela efetiva é {avaliacao.janela}, com {avaliacao.reserva} reservados para a resposta."
        ),
        "O que está contando:",
    ]
    for parte in avaliacao.partes:
        if parte.tokens:
            linhas.append(f"- {parte.nome}: {parte.tokens}")
    linhas.append("Enxugue PRUMO.md ou AGENTS.md, abra outra tarefa com menos histórico, ou suba a janela em Ajustes.")
    return "\n".join(linhas)


def aviso_medicao(medido: int | None, estimado: int, janela: int) -> str:
    if not medido or janela <= 0:
        return ""
    if medido >= janela:
        return (
            f"O servidor mediu {medido} tokens de prompt, no teto da janela de {janela}. "
            "O começo do contexto pode ter sido cortado sem erro."
        )
    if medido in (2048, 4096) and estimado > medido + 200 and janela > medido:
        return (
            f"A medição ficou em {medido} tokens, um teto comum do Ollama, "
            f"embora a janela pedida seja {janela} e a estimativa {estimado}. "
            "Reinicie o modelo no Ollama para a janela nova valer."
        )
    return ""


def ler_presos(raiz: Path) -> list[tuple[str, str]]:
    from prumo.ferramentas import caminho_interno

    presos: list[tuple[str, str]] = []
    for nome in ("PRUMO.md", "AGENTS.md"):
        try:
            caminho = caminho_interno(raiz, nome)
        except ValueError:
            continue
        if not caminho.is_file():
            continue
        try:
            texto = caminho.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if texto.strip():
            presos.append((nome, texto))
    return presos


def partes_presos(raiz: Path) -> list[Parte]:
    return [Parte(nome, estimar_texto(texto)) for nome, texto in ler_presos(raiz)]
