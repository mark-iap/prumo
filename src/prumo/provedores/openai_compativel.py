"""Provedor compatível com a API de chat da OpenAI.

A chave sai só da variável OPENAI_API_KEY. Ela não é gravada em arquivo nem colocada em mensagem de erro.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterator
from urllib.parse import urlsplit

from prumo.erros import ProvedorErro
from prumo.provedores.base import Evento, Modelo, Pedido

ENDERECO_PADRAO = "https://api.openai.com/v1"
HOSPEDES_LOCAIS = frozenset({"localhost", "127.0.0.1", "::1"})
Transport = Callable[[str, str, dict | None, dict[str, str]], Iterator[str]]


def _argumentos(valor: object) -> dict:
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, str) and valor.strip():
        try:
            lido = json.loads(valor)
        except json.JSONDecodeError:
            return {"_bruto": valor}
        if isinstance(lido, dict):
            return lido
    return {}


def _inteiro(valor: object) -> int | None:
    try:
        if valor is None:
            return None
        return int(valor)
    except (TypeError, ValueError):
        return None


def _loopback(endereco: str) -> bool:
    hospede = (urlsplit(endereco).hostname or "").lower()
    return hospede in HOSPEDES_LOCAIS


def url_publica(endereco: str, chave: str = "") -> str:
    limpo = (endereco or "").strip().rstrip("/")
    if not limpo.startswith(("http://", "https://")):
        raise ProvedorErro("O endereço precisa começar com http:// ou https://.")
    if any(caractere in limpo for caractere in "\r\n\t "):
        raise ProvedorErro("Endereço inválido.")
    if chave and chave in limpo:
        raise ProvedorErro("O endereço não pode conter a chave.")
    partes = urlsplit(limpo)
    if partes.username or partes.password:
        raise ProvedorErro("O endereço não pode conter senha ou chave.")
    if partes.query or partes.fragment:
        raise ProvedorErro("O endereço não pode trazer parâmetros.")
    if not partes.hostname:
        raise ProvedorErro("Endereço inválido.")
    return limpo


class OpenAICompativel:
    id = "openai"
    nome = "OpenAI"

    def __init__(self, pasta_dados: Path | None = None, transport: Transport | None = None) -> None:
        self._pasta = Path(pasta_dados) if pasta_dados else Path.home() / ".prumo"
        self._transport = transport or self._transport_urllib
        self._chave = os.environ.get("OPENAI_API_KEY", "").strip()
        self._base = self._resolver_base()
        self._modelos: tuple[float, list[Modelo]] = (0.0, [])
        self._erro = ""

    def __repr__(self) -> str:
        return f"OpenAICompativel(base_url={self._base!r})"

    def endereco(self) -> str:
        return self._base

    def definir_endereco(self, endereco: str) -> None:
        limpo = url_publica(endereco, self._chave)
        self._base = limpo
        self._modelos = (0.0, [])
        self._erro = ""
        self._pasta.mkdir(parents=True, exist_ok=True)
        (self._pasta / "openai.json").write_text(
            json.dumps({"base_url": limpo}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def erro(self) -> str:
        return self._erro

    def disponivel(self) -> bool:
        if not self._autorizado():
            self._erro = "Defina a variável de ambiente OPENAI_API_KEY."
            return False
        self.listar_modelos()
        return not self._erro and bool(self._modelos[1])

    def listar_modelos(self) -> list[Modelo]:
        instante, cache = self._modelos
        if time.monotonic() - instante < 5 and (cache or self._erro):
            return list(cache)
        if not self._autorizado():
            self._erro = "Defina a variável de ambiente OPENAI_API_KEY."
            self._modelos = (time.monotonic(), [])
            return []
        try:
            linhas = list(self._transport("GET", "/models", None, self._cabecalhos()))
            corpo = json.loads("".join(linhas) or "{}")
        except ProvedorErro as exc:
            self._erro = self._redigir(exc.mensagem)
            self._modelos = (time.monotonic(), [])
            return []
        except Exception as exc:
            self._erro = self._redigir(f"Falha ao listar modelos: {exc}")
            self._modelos = (time.monotonic(), [])
            return []
        if not isinstance(corpo, dict):
            self._erro = "Resposta inválida ao listar modelos."
            self._modelos = (time.monotonic(), [])
            return []
        if corpo.get("error"):
            self._erro = self._redigir(_mensagem_erro(corpo["error"]))
            self._modelos = (time.monotonic(), [])
            return []
        modelos: list[Modelo] = []
        for item in corpo.get("data") or []:
            if not isinstance(item, dict):
                continue
            nome = str(item.get("id") or "").strip()
            if not nome:
                continue
            modelos.append(Modelo(nome, nome, True, 0, False))
        self._erro = ""
        self._modelos = (time.monotonic(), modelos)
        return list(modelos)

    def limite_contexto(self, modelo: str, janela: int) -> int:
        try:
            return max(1, int(janela))
        except (TypeError, ValueError):
            return 1

    def conversar(self, pedido: Pedido) -> Iterator[Evento]:
        if not self._autorizado():
            raise ProvedorErro("Defina a variável de ambiente OPENAI_API_KEY.")
        corpo = {
            "model": pedido.modelo,
            "messages": _mensagens(pedido.mensagens),
            "stream": True,
        }
        if pedido.ferramentas:
            corpo["tools"] = pedido.ferramentas
        try:
            linhas = self._transport("POST", "/chat/completions", corpo, self._cabecalhos())
            yield from self._eventos(linhas)
        except ProvedorErro as exc:
            raise ProvedorErro(self._redigir(exc.mensagem)) from None
        except Exception as exc:
            raise ProvedorErro(self._redigir(f"Falha ao falar com o provedor: {exc}")) from None

    def _autorizado(self) -> bool:
        return bool(self._chave) or _loopback(self._base)

    def _cabecalhos(self) -> dict[str, str]:
        cabecalhos = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._chave:
            cabecalhos["Authorization"] = f"Bearer {self._chave}"
        return cabecalhos

    def _resolver_base(self) -> str:
        ambiente = os.environ.get("OPENAI_BASE_URL", "").strip()
        if ambiente:
            return url_publica(ambiente, self._chave)
        arquivo = self._ler_base_arquivo()
        if arquivo:
            return url_publica(arquivo, self._chave)
        return ENDERECO_PADRAO

    def _ler_base_arquivo(self) -> str:
        try:
            corpo = json.loads((self._pasta / "openai.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError):
            return ""
        if not isinstance(corpo, dict):
            return ""
        return str(corpo.get("base_url") or "").strip()

    def _redigir(self, texto: str) -> str:
        limpo = texto or ""
        if self._chave and self._chave in limpo:
            limpo = limpo.replace(self._chave, "[redigido]")
        return limpo

    def _transport_urllib(self, metodo: str, caminho: str, corpo: dict | None, cabecalhos: dict[str, str]) -> Iterator[str]:
        dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
        requisicao = urllib.request.Request(
            f"{self._base}{caminho}",
            data=dados,
            headers=cabecalhos,
            method=metodo,
        )
        timeout = 30 if metodo == "GET" else 600
        try:
            with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
                if metodo == "GET":
                    yield resposta.read().decode("utf-8", errors="replace")
                    return
                while True:
                    linha = resposta.readline()
                    if not linha:
                        break
                    yield linha.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detalhe = exc.read().decode("utf-8", errors="replace")[:400]
            raise ProvedorErro(self._redigir(f"O provedor respondeu {exc.code}. {detalhe}".strip())) from None
        except urllib.error.URLError:
            raise ProvedorErro("O provedor não respondeu. Confira o endereço e a variável OPENAI_API_KEY.") from None
        except TimeoutError:
            raise ProvedorErro("O provedor demorou demais para responder.") from None

    def _eventos(self, linhas: Iterator[str]) -> Iterator[Evento]:
        chamadas: dict[int, dict[str, str]] = {}
        tokens_prompt = None
        tokens_resposta = None
        viu_fluxo = False
        acumulado: list[str] = []
        for linha in linhas:
            texto = linha.strip()
            if not texto:
                continue
            if texto.startswith("data:"):
                viu_fluxo = True
                carga = texto[5:].strip()
                if carga == "[DONE]":
                    break
                try:
                    corpo = json.loads(carga)
                except json.JSONDecodeError as exc:
                    raise ProvedorErro("O provedor devolveu uma linha que não é JSON.") from exc
                if isinstance(corpo, dict) and corpo.get("error"):
                    raise ProvedorErro(self._redigir(_mensagem_erro(corpo["error"])))
                if not isinstance(corpo, dict):
                    continue
                uso = corpo.get("usage")
                if isinstance(uso, dict):
                    tokens_prompt = _inteiro(uso.get("prompt_tokens"))
                    tokens_resposta = _inteiro(uso.get("completion_tokens"))
                yield from _deltas(corpo, chamadas)
                continue
            acumulado.append(texto)
        if not viu_fluxo and acumulado:
            try:
                corpo = json.loads("".join(acumulado))
            except json.JSONDecodeError as exc:
                raise ProvedorErro("O provedor devolveu uma resposta que não é JSON.") from exc
            if isinstance(corpo, dict) and corpo.get("error"):
                raise ProvedorErro(self._redigir(_mensagem_erro(corpo["error"])))
            yield from _mensagem_completa(corpo if isinstance(corpo, dict) else {})
            return
        for indice in sorted(chamadas):
            item = chamadas[indice]
            if not item.get("nome"):
                continue
            yield Evento(
                tipo="chamada_ferramenta",
                nome=item["nome"],
                argumentos=_argumentos(item.get("argumentos") or ""),
                id_chamada=item.get("id") or f"c{indice}",
            )
        yield Evento(tipo="fim", tokens_prompt=tokens_prompt, tokens_resposta=tokens_resposta)


def _mensagens(mensagens: list[dict]) -> list[dict]:
    saida: list[dict] = []
    pendentes: list[str] = []
    for mensagem in mensagens:
        papel = mensagem.get("role") or "user"
        if papel == "assistant" and mensagem.get("tool_calls"):
            chamadas = []
            pendentes = []
            for chamada in mensagem["tool_calls"]:
                if not isinstance(chamada, dict):
                    continue
                funcao = chamada.get("function") if isinstance(chamada.get("function"), dict) else {}
                argumentos = funcao.get("arguments")
                if not isinstance(argumentos, str):
                    argumentos = json.dumps(argumentos or {}, ensure_ascii=False)
                identificador = str(chamada.get("id") or f"c{len(chamadas)}")
                pendentes.append(identificador)
                chamadas.append(
                    {
                        "id": identificador,
                        "type": "function",
                        "function": {"name": str(funcao.get("name") or ""), "arguments": argumentos},
                    }
                )
            conteudo = mensagem.get("content") or None
            saida.append({"role": "assistant", "content": conteudo, "tool_calls": chamadas})
            continue
        if papel == "tool":
            identificador = pendentes.pop(0) if pendentes else str(mensagem.get("tool_call_id") or "c0")
            saida.append(
                {
                    "role": "tool",
                    "tool_call_id": identificador,
                    "content": mensagem.get("content") or "",
                }
            )
            continue
        saida.append({"role": papel, "content": mensagem.get("content") or ""})
    return saida


def _deltas(corpo: dict, chamadas: dict[int, dict[str, str]]) -> Iterator[Evento]:
    escolhas = corpo.get("choices") or []
    if not escolhas or not isinstance(escolhas[0], dict):
        return
    delta = escolhas[0].get("delta") if isinstance(escolhas[0].get("delta"), dict) else {}
    conteudo = delta.get("content")
    if conteudo:
        yield Evento(tipo="texto", texto=str(conteudo))
    raciocinio = delta.get("reasoning_content") or delta.get("reasoning")
    if raciocinio:
        yield Evento(tipo="raciocinio", texto=str(raciocinio))
    for chamada in delta.get("tool_calls") or []:
        if not isinstance(chamada, dict):
            continue
        indice = _inteiro(chamada.get("index")) or 0
        atual = chamadas.setdefault(indice, {"id": "", "nome": "", "argumentos": ""})
        if chamada.get("id"):
            atual["id"] = str(chamada["id"])
        funcao = chamada.get("function") if isinstance(chamada.get("function"), dict) else {}
        if funcao.get("name"):
            atual["nome"] += str(funcao["name"])
        if funcao.get("arguments"):
            atual["argumentos"] += str(funcao["arguments"])


def _mensagem_completa(corpo: dict) -> Iterator[Evento]:
    escolhas = corpo.get("choices") or []
    mensagem = {}
    if escolhas and isinstance(escolhas[0], dict):
        bruto = escolhas[0].get("message")
        if isinstance(bruto, dict):
            mensagem = bruto
    if mensagem.get("content"):
        yield Evento(tipo="texto", texto=str(mensagem["content"]))
    for indice, chamada in enumerate(mensagem.get("tool_calls") or []):
        if not isinstance(chamada, dict):
            continue
        funcao = chamada.get("function") if isinstance(chamada.get("function"), dict) else {}
        nome = str(funcao.get("name") or "").strip()
        if not nome:
            continue
        yield Evento(
            tipo="chamada_ferramenta",
            nome=nome,
            argumentos=_argumentos(funcao.get("arguments")),
            id_chamada=str(chamada.get("id") or f"c{indice}"),
        )
    uso = corpo.get("usage") if isinstance(corpo.get("usage"), dict) else {}
    yield Evento(
        tipo="fim",
        tokens_prompt=_inteiro(uso.get("prompt_tokens")),
        tokens_resposta=_inteiro(uso.get("completion_tokens")),
    )


def _mensagem_erro(erro: object) -> str:
    if isinstance(erro, dict):
        return str(erro.get("message") or erro)
    return str(erro)
