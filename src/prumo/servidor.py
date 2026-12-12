from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlsplit

from prumo.bancada import Bancada
from prumo.erros import ErroBancada
from prumo.produto import escolher_pasta

UI = Path(__file__).resolve().parents[2] / "ui"
TIPOS = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}
HOSPEDES_LOCAIS = frozenset({"localhost", "127.0.0.1", "::1"})
TETO_CORPO = 2_000_000
METODOS_QUE_ALTERAM = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def bind_loopback(host: str) -> str:
    limpo = (host or "").strip().lower()
    if limpo == "localhost":
        return "127.0.0.1"
    if limpo in {"127.0.0.1", "::1"}:
        return limpo
    raise ValueError("O Prumo só escuta em 127.0.0.1, localhost ou ::1.")


def host_local(valor: str, porta: int) -> bool:
    texto = (valor or "").strip()
    if not texto or any(caractere in texto for caractere in " \t\r\n@\\"):
        return False
    if texto.startswith("["):
        fim = texto.find("]")
        if fim <= 1:
            return False
        nome = texto[1:fim]
        resto = texto[fim + 1 :]
        if not resto.startswith(":") or resto.count(":") != 1:
            return False
        porta_txt = resto[1:]
    else:
        if texto.count(":") != 1:
            return False
        nome, porta_txt = texto.split(":", 1)
    if not nome or not porta_txt.isdigit():
        return False
    numero = int(porta_txt)
    if not 0 < numero < 65536 or numero != porta:
        return False
    return nome.lower() in HOSPEDES_LOCAIS


def origem_local(valor: str, porta: int) -> bool:
    texto = (valor or "").strip()
    if not texto or texto.lower() == "null" or any(caractere in texto for caractere in "\r\n\\@, "):
        return False
    partes = urlsplit(texto)
    if partes.scheme != "http" or partes.username or partes.password or partes.query:
        return False
    hospede = (partes.hostname or "").lower()
    if hospede not in HOSPEDES_LOCAIS:
        return False
    porta_origem = 80 if partes.port is None else partes.port
    return porta_origem == porta


class Servidor(ThreadingHTTPServer):
    def __init__(self, endereco: tuple[str, int], bancada: Bancada) -> None:
        self.bancada = bancada
        host, porta = endereco
        super().__init__((bind_loopback(host), porta), Manipulador)


class Manipulador(BaseHTTPRequestHandler):
    server: Servidor

    def version_string(self) -> str:
        return "Prumo"

    def log_message(self, formato: str, *args) -> None:
        return

    def do_GET(self) -> None:
        self._tratar("GET")

    def do_POST(self) -> None:
        self._tratar("POST")

    def do_DELETE(self) -> None:
        self._tratar("DELETE")

    def _tratar(self, metodo: str) -> None:
        try:
            if not self._pedido_local(metodo):
                return
            self._despachar(metodo)
        except ErroBancada as exc:
            self.close_connection = True
            self._json({"erro": exc.mensagem}, exc.status)
        except Exception as exc:
            self.close_connection = True
            self._json({"erro": f"Falha interna: {exc}"}, 500)

    def _pedido_local(self, metodo: str) -> bool:
        hosts = self.headers.get_all("Host") or []
        porta = int(self.server.server_address[1])
        if len(hosts) != 1 or not host_local(hosts[0], porta):
            self._recusar("Host recusado.")
            return False
        if metodo not in METODOS_QUE_ALTERAM:
            return True
        if self.headers.get("Transfer-Encoding"):
            self._recusar("Codificação de transferência não aceita.", 400)
            return False
        if not self._origem_aceita(porta):
            self._recusar("Origem recusada.")
            return False
        return True

    def _origem_aceita(self, porta: int) -> bool:
        origens = self.headers.get_all("Origin") or []
        if len(origens) > 1:
            return False
        if len(origens) == 1:
            return origem_local(origens[0], porta)
        sites = self.headers.get_all("Sec-Fetch-Site") or []
        if len(sites) > 1:
            return False
        if sites and sites[0].strip().lower() not in {"same-origin", "none"}:
            return False
        referers = self.headers.get_all("Referer") or []
        if len(referers) > 1:
            return False
        if referers:
            partes = urlsplit(referers[0].strip())
            if not partes.scheme or not partes.netloc:
                return False
            return origem_local(f"{partes.scheme}://{partes.netloc}", porta)
        return True

    def _recusar(self, mensagem: str, status: int = 403) -> None:
        self.close_connection = True
        self._json({"erro": mensagem}, status)

    def _despachar(self, metodo: str) -> None:
        analisado = urlparse(self.path)
        caminho = analisado.path.rstrip("/") or "/"
        bancada = self.server.bancada
        if metodo == "GET" and caminho == "/api/painel":
            arvore = parse_qs(analisado.query).get("arvore", ["0"])[0] == "1"
            self._json(bancada.painel(arvore))
            return
        if metodo == "POST" and caminho == "/api/pasta":
            try:
                escolhido = escolher_pasta()
            except RuntimeError as exc:
                raise ErroBancada("Não foi possível abrir a janela de pastas. Informe o caminho.") from exc
            if not escolhido:
                self._json(bancada.painel())
                return
            self._json(bancada.adicionar_projeto(escolhido))
            return
        if metodo == "POST" and caminho == "/api/projetos":
            self._json(bancada.adicionar_projeto(str(self._corpo().get("caminho") or "")))
            return
        if metodo == "POST" and caminho == "/api/ajustes":
            corpo = self._corpo()
            self._json(
                bancada.ajustar(
                    modelo=corpo.get("modelo"),
                    janela=corpo.get("janela"),
                    endereco=corpo.get("endereco"),
                )
            )
            return
        if metodo == "POST" and caminho == "/api/tarefas":
            corpo = self._corpo()
            self._json(
                bancada.criar_tarefa(
                    intencao=str(corpo.get("intencao") or ""),
                    verificacao=str(corpo.get("verificacao") or ""),
                    modo_plano=bool(corpo.get("modo_plano")),
                    iniciar=bool(corpo.get("iniciar")),
                )
            )
            return
        projeto = _capturar(r"^/api/projetos/([0-9a-f]{12})$", caminho)
        if projeto and metodo == "POST":
            self._json(bancada.ativar_projeto(projeto))
            return
        if projeto and metodo == "DELETE":
            self._json(bancada.remover_projeto(projeto))
            return
        tarefa = _capturar(
            r"^/api/tarefas/([0-9a-f]{12})(?:/(selecionar|mensagem|comentario|permissoes|permissao|plano/aprovar|conferir|descartar))?$",
            caminho,
        )
        if tarefa and metodo == "POST":
            identificador, acao = tarefa
            corpo = self._corpo()
            if acao in ("", "selecionar"):
                self._json(bancada.selecionar(identificador))
            elif acao == "mensagem":
                self._json(bancada.enviar(identificador, str(corpo.get("texto") or "")))
            elif acao == "comentario":
                self._json(
                    bancada.comentar(
                        identificador,
                        str(corpo.get("trecho") or ""),
                        str(corpo.get("texto") or ""),
                        bool(corpo.get("arvore")),
                    )
                )
            elif acao == "permissao":
                self._json(bancada.permitir(identificador, bool(corpo.get("permitir")), bool(corpo.get("nesta_tarefa"))))
            elif acao == "permissoes":
                self._json(
                    bancada.definir_permissoes(
                        identificador,
                        str(corpo.get("escrita") or ""),
                        str(corpo.get("comando") or ""),
                    )
                )
            elif acao == "plano/aprovar":
                self._json(bancada.aprovar_plano(identificador))
            elif acao == "conferir":
                self._json(bancada.conferir(identificador))
            elif acao == "descartar":
                self._json(bancada.descartar(identificador))
            else:
                self._json({"erro": "Caminho não encontrado."}, 404)
            return
        if caminho.startswith("/api/"):
            self._json({"erro": "Caminho não encontrado."}, 404)
            return
        if metodo != "GET":
            self._json({"erro": "Método não aceito."}, 405)
            return
        self._estatico(caminho)

    def _corpo(self) -> dict:
        valores = self.headers.get_all("Content-Length") or []
        if len(valores) > 1:
            raise ErroBancada("Tamanho do pedido inválido.")
        if not valores or not valores[0].strip():
            return {}
        declarado = valores[0].strip()
        if declarado.startswith("-"):
            raise ErroBancada("Pedido grande demais.", 413)
        if len(declarado) > 8 or not declarado.isdigit():
            raise ErroBancada("Tamanho do pedido inválido.")
        tamanho = int(declarado)
        if tamanho > TETO_CORPO:
            raise ErroBancada("Pedido grande demais.", 413)
        bruto = self.rfile.read(tamanho) if tamanho else b""
        if len(bruto) != tamanho:
            raise ErroBancada("Pedido incompleto.")
        if not bruto:
            return {}
        try:
            corpo = json.loads(bruto.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ErroBancada("JSON inválido.") from exc
        if not isinstance(corpo, dict):
            raise ErroBancada("JSON inválido.")
        return corpo

    def _json(self, corpo: dict, status: int = 200) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(dados)

    def _estatico(self, caminho: str) -> None:
        rel = "index.html" if caminho == "/" else caminho.lstrip("/")
        base = UI.resolve()
        alvo = (base / rel).resolve()
        if not alvo.is_relative_to(base) or not alvo.is_file():
            self._json({"erro": "Arquivo não encontrado."}, 404)
            return
        dados = alvo.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TIPOS.get(alvo.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(dados)


def _capturar(expressao: str, caminho: str):
    achado = re.match(expressao, caminho)
    if not achado:
        return None
    grupos = achado.groups()
    if len(grupos) == 1:
        return grupos[0]
    return grupos[0], grupos[1] or ""


def criar_servidor(bancada: Bancada, host: str = "127.0.0.1", porta: int = 8765) -> Servidor:
    return Servidor((bind_loopback(host), porta), bancada)
