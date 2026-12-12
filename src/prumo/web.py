from __future__ import annotations

import json
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from urllib.request import Request, urlopen

LIMITE = 5
TETO_TRECHO = 280


def pesquisar_web(consulta: str) -> str:
    texto = (consulta or "").strip()
    if not texto:
        return "ERRO: consulta vazia."
    if len(texto) > 300:
        texto = texto[:300]
    try:
        resultados = buscar_na_web(texto)[:LIMITE]
    except Exception as exc:
        return f"ERRO: a pesquisa falhou. {exc}"
    return json.dumps(resultados, ensure_ascii=False, indent=2)


def buscar_na_web(consulta: str) -> list[dict]:
    pedido = Request(
        "https://html.duckduckgo.com/html/?q=" + quote_plus(consulta),
        headers={"User-Agent": "Prumo/1.0"},
    )
    with urlopen(pedido, timeout=12) as resposta:
        html = resposta.read().decode("utf-8", errors="replace")
    return extrair_resultados(html)


def extrair_resultados(html: str) -> list[dict]:
    leitor = _Leitor()
    leitor.feed(html)
    leitor.close()
    return leitor.resultados[:LIMITE]


class _Leitor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.resultados: list[dict] = []
        self._atual: dict | None = None
        self._campo: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        atributos = {chave: valor or "" for chave, valor in attrs}
        classes = set(atributos.get("class", "").split())
        if tag == "a" and "result__a" in classes:
            self._fechar()
            self._atual = {"titulo": "", "url": _url_real(atributos.get("href", "")), "trecho": ""}
            self._campo = "titulo"
            self._buf = []
            return
        if self._atual and "result__snippet" in classes:
            self._guardar("titulo")
            self._campo = "trecho"
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        if self._campo == "titulo" and tag == "a":
            self._guardar("titulo")
        elif self._campo == "trecho" and tag in {"a", "td", "div", "span"}:
            self._guardar("trecho")
            self._fechar()

    def handle_data(self, data: str) -> None:
        if self._campo:
            self._buf.append(data)

    def close(self) -> None:
        self._fechar()
        super().close()

    def _guardar(self, campo: str) -> None:
        if self._atual is None or self._campo != campo:
            return
        texto = " ".join("".join(self._buf).split())
        if campo == "trecho":
            texto = texto[:TETO_TRECHO]
        self._atual[campo] = texto
        self._campo = None
        self._buf = []

    def _fechar(self) -> None:
        if self._campo:
            self._guardar(self._campo)
        if self._atual and self._atual.get("titulo") and self._atual.get("url"):
            self.resultados.append(
                {"titulo": self._atual["titulo"], "url": self._atual["url"], "trecho": self._atual.get("trecho") or ""}
            )
        self._atual = None
        self._campo = None
        self._buf = []


def _url_real(href: str) -> str:
    if not href or href.startswith(("javascript:", "mailto:")):
        return ""
    if href.startswith("//"):
        href = "https:" + href
    analisado = urlparse(href)
    if "duckduckgo.com" in analisado.netloc and analisado.path.startswith("/l/"):
        destino = parse_qs(analisado.query).get("uddg", [""])[0]
        return unquote(destino) if destino.startswith("http") else ""
    if href.startswith("http://") or href.startswith("https://"):
        return href
    return ""
