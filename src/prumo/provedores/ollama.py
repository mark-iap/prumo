from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterator

from prumo.erros import ProvedorErro
from prumo.provedores.base import Evento, Modelo, Pedido

ENDERECO_PADRAO = "http://127.0.0.1:11434"
Transport = Callable[[str, str, dict | None], Iterator[str]]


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


class OllamaProvedor:
    id = "ollama"
    nome = "Ollama"

    def __init__(self, pasta_dados: Path | None = None, transport: Transport | None = None) -> None:
        self._pasta = Path(pasta_dados) if pasta_dados else Path.home() / ".prumo"
        self._transport = transport or self._transport_urllib
        self._endereco = self._ler_endereco()
        self._modelos: tuple[float, list[Modelo]] = (0.0, [])
        self._anunciado: dict[str, int] = {}
        self._erro = ""

    def endereco(self) -> str:
        return self._endereco

    def definir_endereco(self, endereco: str) -> None:
        limpo = (endereco or "").strip().rstrip("/")
        if not limpo.startswith(("http://", "https://")):
            raise ProvedorErro("O endereço do Ollama precisa começar com http:// ou https://.")
        self._endereco = limpo
        self._modelos = (0.0, [])
        self._anunciado.clear()
        self._erro = ""
        self._pasta.mkdir(parents=True, exist_ok=True)
        (self._pasta / "ollama.json").write_text(
            json.dumps({"endereco": limpo}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def erro(self) -> str:
        return self._erro

    def disponivel(self) -> bool:
        self.listar_modelos()
        return not self._erro and bool(self._modelos[1] or self._ping())

    def listar_modelos(self) -> list[Modelo]:
        instante, cache = self._modelos
        if time.monotonic() - instante < 5 and (cache or self._erro):
            return list(cache)
        try:
            linhas = list(self._transport("GET", "/api/tags", None))
        except ProvedorErro as exc:
            self._erro = exc.mensagem
            self._modelos = (time.monotonic(), [])
            return []
        try:
            corpo = json.loads("".join(linhas) or "{}")
        except json.JSONDecodeError as exc:
            self._erro = f"Resposta inválida ao listar modelos: {exc}"
            self._modelos = (time.monotonic(), [])
            return []
        modelos: list[Modelo] = []
        for item in corpo.get("models") or []:
            if not isinstance(item, dict):
                continue
            nome = str(item.get("name") or item.get("model") or "").strip()
            if not nome:
                continue
            capacidades = item.get("capabilities")
            if isinstance(capacidades, list):
                aceita = "tools" in capacidades
                confirmado = True
            else:
                aceita = True
                confirmado = False
            modelos.append(
                Modelo(
                    id=nome,
                    nome=nome,
                    aceita_ferramentas=aceita,
                    contexto_anunciado=self._anunciado.get(nome, 0),
                    ferramentas_confirmadas=confirmado,
                )
            )
        self._erro = ""
        self._modelos = (time.monotonic(), modelos)
        return list(modelos)

    def limite_contexto(self, modelo: str, janela: int) -> int:
        pedido = max(1, int(janela))
        anunciado = self._anunciado.get(modelo)
        if anunciado is None and modelo:
            anunciado = self._inspecionar(modelo)
        if anunciado:
            return max(1, min(pedido, anunciado))
        return pedido

    def conversar(self, pedido: Pedido) -> Iterator[Evento]:
        janela = self.limite_contexto(pedido.modelo, pedido.janela)
        corpo = {
            "model": pedido.modelo,
            "messages": pedido.mensagens,
            "stream": True,
            "options": {"num_ctx": janela},
        }
        if pedido.ferramentas:
            corpo["tools"] = pedido.ferramentas
        acumulado = {"content": "", "thinking": ""}
        try:
            linhas = self._transport("POST", "/api/chat", corpo)
            for linha in linhas:
                yield from self._eventos_da_linha(linha, acumulado)
        except ProvedorErro:
            raise
        except Exception as exc:
            raise ProvedorErro(f"Falha ao falar com o Ollama: {exc}") from exc

    def _inspecionar(self, modelo: str) -> int:
        try:
            linhas = list(self._transport("POST", "/api/show", {"name": modelo}))
            corpo = json.loads("".join(linhas) or "{}")
        except (ProvedorErro, json.JSONDecodeError, TypeError):
            self._anunciado[modelo] = 0
            return 0
        anunciado = 0
        info = corpo.get("model_info")
        if isinstance(info, dict):
            for chave, valor in info.items():
                if str(chave).endswith("context_length"):
                    try:
                        anunciado = max(anunciado, int(valor))
                    except (TypeError, ValueError):
                        continue
        capacidades = corpo.get("capabilities")
        if isinstance(capacidades, list):
            self._atualizar_capacidade(modelo, "tools" in capacidades)
        self._anunciado[modelo] = anunciado
        return anunciado

    def _atualizar_capacidade(self, modelo: str, aceita: bool) -> None:
        instante, cache = self._modelos
        novos: list[Modelo] = []
        for item in cache:
            if item.id == modelo:
                novos.append(
                    Modelo(
                        id=item.id,
                        nome=item.nome,
                        aceita_ferramentas=aceita,
                        contexto_anunciado=item.contexto_anunciado,
                        ferramentas_confirmadas=True,
                    )
                )
            else:
                novos.append(item)
        self._modelos = (instante, novos)

    def _ping(self) -> bool:
        return not self._erro

    def _ler_endereco(self) -> str:
        arquivo = self._pasta / "ollama.json"
        try:
            corpo = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError):
            return ENDERECO_PADRAO
        endereco = str(corpo.get("endereco") or "").strip().rstrip("/")
        if endereco.startswith(("http://", "https://")):
            return endereco
        return ENDERECO_PADRAO

    def _transport_urllib(self, metodo: str, caminho: str, corpo: dict | None) -> Iterator[str]:
        url = f"{self._endereco}{caminho}"
        dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
        requisicao = urllib.request.Request(
            url,
            data=dados,
            headers={"Content-Type": "application/json"},
            method=metodo,
        )
        try:
            with urllib.request.urlopen(requisicao, timeout=600) as resposta:
                bruto = resposta.read() if metodo == "GET" or caminho == "/api/show" else None
                if bruto is not None:
                    yield bruto.decode("utf-8", errors="replace")
                    return
                while True:
                    linha = resposta.readline()
                    if not linha:
                        break
                    yield linha.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detalhe = exc.read().decode("utf-8", errors="replace")[:400]
            raise ProvedorErro(f"Ollama respondeu {exc.code}. {detalhe}".strip()) from exc
        except urllib.error.URLError as exc:
            raise ProvedorErro(
                "Ollama não respondeu. Confira se o servidor está no ar e o endereço em Ajustes."
            ) from exc
        except TimeoutError as exc:
            raise ProvedorErro("O Ollama demorou demais para responder.") from exc

    def _eventos_da_linha(self, linha: str, acumulado: dict[str, str]) -> Iterator[Evento]:
        texto = linha.strip()
        if not texto:
            return
        try:
            corpo = json.loads(texto)
        except json.JSONDecodeError:
            raise ProvedorErro("O Ollama devolveu uma linha que não é JSON.")
        if not isinstance(corpo, dict):
            return
        if corpo.get("error"):
            raise ProvedorErro(str(corpo["error"]))
        mensagem = corpo.get("message") if isinstance(corpo.get("message"), dict) else {}
        for campo, tipo in (("content", "texto"), ("thinking", "raciocinio")):
            novo = mensagem.get(campo) or ""
            if not isinstance(novo, str):
                novo = str(novo)
            velho = acumulado.get(campo, "")
            delta = novo[len(velho) :] if novo.startswith(velho) else novo
            acumulado[campo] = novo if novo.startswith(velho) else velho + delta
            if delta:
                yield Evento(tipo=tipo, texto=delta)
        if not corpo.get("done"):
            return
        for indice, chamada in enumerate(mensagem.get("tool_calls") or []):
            if not isinstance(chamada, dict):
                continue
            funcao = chamada.get("function") if isinstance(chamada.get("function"), dict) else chamada
            nome = str(funcao.get("name") or "").strip()
            if not nome:
                continue
            identificador = str(chamada.get("id") or f"c{indice}")
            yield Evento(
                tipo="chamada_ferramenta",
                nome=nome,
                argumentos=_argumentos(funcao.get("arguments")),
                id_chamada=identificador,
            )
        yield Evento(
            tipo="fim",
            tokens_prompt=_inteiro(corpo.get("prompt_eval_count")),
            tokens_resposta=_inteiro(corpo.get("eval_count")),
        )


def _inteiro(valor: object) -> int | None:
    try:
        if valor is None:
            return None
        return int(valor)
    except (TypeError, ValueError):
        return None
