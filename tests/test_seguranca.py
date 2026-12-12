from __future__ import annotations

import http.client
import json
import shutil
import sys
import threading
from pathlib import Path

import pytest

from prumo.contexto import ler_presos
from prumo.difftexto import do_repositorio
from prumo.ferramentas import caminho_interno, executar_ferramenta
from prumo.provedores.base import Evento
from prumo.servidor import bind_loopback, criar_servidor, host_local, origem_local
from suporte import ProvedorFalso, bancada, esperar


def _servidor(tmp_path: Path):
    mesa = bancada(tmp_path)
    servidor = criar_servidor(mesa, "127.0.0.1", 0)
    fio = threading.Thread(target=servidor.serve_forever, daemon=True)
    fio.start()
    return mesa, servidor, servidor.server_address[1]


def _pedido(porta: int, metodo: str, caminho: str, host: str, corpo: bytes | None = None, extras=None):
    conexao = http.client.HTTPConnection("127.0.0.1", porta, timeout=3)
    conexao.putrequest(metodo, caminho, skip_host=True)
    conexao.putheader("Host", host)
    conexao.putheader("Connection", "close")
    for chave, valor in extras or []:
        conexao.putheader(chave, valor)
    if corpo is not None:
        conexao.putheader("Content-Type", "application/json")
        conexao.putheader("Content-Length", str(len(corpo)))
        conexao.endheaders(corpo)
    else:
        conexao.endheaders()
    resposta = conexao.getresponse()
    bruto = resposta.read()
    status = resposta.status
    conexao.close()
    return status, bruto


@pytest.mark.parametrize(
    "valor",
    [
        "evil.example:8765",
        "127.0.0.1",
        "127.0.0.1:1",
        "localhost.",
        "127.0.0.1.evil.com:8765",
        "127.0.0.1:8765:80",
        "[::1]",
        "user@127.0.0.1:8765",
        "127.0.0.1:abc",
        "0.0.0.0:8765",
        "[::ffff:127.0.0.1]:8765",
    ],
)
def test_host_recusado(valor: str):
    assert host_local(valor, 8765) is False


@pytest.mark.parametrize("valor", ["127.0.0.1:8765", "localhost:8765", "LOCALHOST:8765", "[::1]:8765"])
def test_host_aceito(valor: str):
    assert host_local(valor, 8765) is True


def test_origem_local_so_aceita_o_loopback_com_a_porta():
    assert origem_local("http://127.0.0.1:8765", 8765)
    assert origem_local("http://localhost:8765", 8765)
    assert origem_local("http://[::1]:8765", 8765)
    assert not origem_local("https://evil.example", 8765)
    assert not origem_local("null", 8765)
    assert not origem_local("http://127.0.0.1:9", 8765)
    assert not origem_local("http://user:segredo@127.0.0.1:8765", 8765)


def test_bind_padrao_e_so_loopback(tmp_path: Path):
    mesa = bancada(tmp_path)
    servidor = criar_servidor(mesa)
    try:
        assert servidor.server_address[0] == "127.0.0.1"
    finally:
        servidor.server_close()
    assert bind_loopback("localhost") == "127.0.0.1"
    with pytest.raises(ValueError):
        criar_servidor(mesa, "0.0.0.0", 0)
    fonte = Path(__file__).resolve().parents[1] / "src" / "prumo" / "__main__.py"
    assert 'criar_servidor(bancada, "127.0.0.1"' in fonte.read_text(encoding="utf-8")


def test_servidor_recusa_host_e_origem_estranhos(tmp_path: Path):
    _mesa, servidor, porta = _servidor(tmp_path)
    try:
        status, corpo = _pedido(porta, "GET", "/api/painel", f"evil.example:{porta}")
        assert status == 403
        assert "Host" in corpo.decode("utf-8")

        status, _corpo = _pedido(porta, "GET", "/api/painel", "127.0.0.1:1")
        assert status == 403

        status, corpo = _pedido(porta, "GET", "/api/painel", f"localhost:{porta}")
        assert status == 200
        assert b"Prumo" in corpo

        status, corpo = _pedido(porta, "GET", "/api/painel", f"[::1]:{porta}")
        assert status == 200

        status, corpo = _pedido(
            porta,
            "POST",
            "/api/projetos",
            f"127.0.0.1:{porta}",
            json.dumps({"caminho": str(tmp_path)}).encode("utf-8"),
            [("Origin", "https://evil.example")],
        )
        assert status == 403
        assert "Origem" in corpo.decode("utf-8")

        status, corpo = _pedido(
            porta,
            "POST",
            "/api/projetos",
            f"127.0.0.1:{porta}",
            json.dumps({"caminho": str(tmp_path)}).encode("utf-8"),
            [("Sec-Fetch-Site", "cross-site")],
        )
        assert status == 403

        status, corpo = _pedido(
            porta,
            "POST",
            "/api/ajustes",
            f"127.0.0.1:{porta}",
            b"{}",
            [("Origin", f"http://127.0.0.1:{porta}")],
        )
        assert status == 200
        assert b"ajustes" in corpo

        status, corpo = _pedido(
            porta,
            "POST",
            "/api/ajustes",
            f"127.0.0.1:{porta}",
            b"{}",
            [("Referer", "https://evil.example/ataque")],
        )
        assert status == 403
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_corpo_tem_teto_e_recusa_tamanho_mentiroso(tmp_path: Path):
    _mesa, servidor, porta = _servidor(tmp_path)
    try:
        status, corpo = _pedido_cru(porta, "POST", "/api/ajustes", f"127.0.0.1:{porta}", [("Content-Length", "-1")])
        assert status == 413
        assert "grande" in corpo.decode("utf-8")

        status, corpo = _pedido_cru(
            porta, "POST", "/api/ajustes", f"127.0.0.1:{porta}", [("Content-Length", "2000001")]
        )
        assert status == 413

        status, corpo = _pedido_cru(
            porta, "POST", "/api/ajustes", f"127.0.0.1:{porta}", [("Content-Length", "abc")]
        )
        assert status == 400
        assert "inválido" in corpo.decode("utf-8")

        status, corpo = _pedido_cru(
            porta,
            "POST",
            "/api/ajustes",
            f"127.0.0.1:{porta}",
            [("Content-Length", "2"), ("Content-Length", "2")],
            b"{}",
        )
        assert status == 400

        status, corpo = _pedido_cru(
            porta,
            "POST",
            "/api/ajustes",
            f"127.0.0.1:{porta}",
            [("Transfer-Encoding", "chunked"), ("Content-Length", "2")],
            b"{}",
        )
        assert status == 400
    finally:
        servidor.shutdown()
        servidor.server_close()


def _pedido_cru(porta: int, metodo: str, caminho: str, host: str, cabecalhos: list[tuple[str, str]], corpo: bytes | None = None):
    conexao = http.client.HTTPConnection("127.0.0.1", porta, timeout=3)
    conexao.putrequest(metodo, caminho, skip_host=True)
    conexao.putheader("Host", host)
    conexao.putheader("Connection", "close")
    for chave, valor in cabecalhos:
        conexao.putheader(chave, valor)
    if corpo is None:
        conexao.endheaders()
    else:
        conexao.endheaders(corpo)
    resposta = conexao.getresponse()
    bruto = resposta.read()
    status = resposta.status
    conexao.close()
    return status, bruto


def test_arquivo_estatico_nao_sai_da_ui(tmp_path: Path):
    _mesa, servidor, porta = _servidor(tmp_path)
    try:
        status, corpo = _pedido(porta, "GET", "/../pyproject.toml", f"127.0.0.1:{porta}")
        assert status == 404
        assert b"[project]" not in corpo
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_caminho_recusa_symlink_e_subida(tmp_path: Path):
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "segredo.txt").write_text("segredo", encoding="utf-8")
    raiz = tmp_path / "repo"
    raiz.mkdir()
    (raiz / "atalho").symlink_to(fora, target_is_directory=True)
    (raiz / "arquivo").symlink_to(fora / "segredo.txt")
    with pytest.raises(ValueError):
        caminho_interno(raiz, "atalho/segredo.txt")
    with pytest.raises(ValueError):
        caminho_interno(raiz, "arquivo")
    with pytest.raises(ValueError):
        caminho_interno(raiz, "notas/../../fora/segredo.txt")
    assert "ERRO" in executar_ferramenta("ler_arquivo", {"caminho": "arquivo"}, raiz)
    assert "ERRO" in executar_ferramenta(
        "escrever_arquivo",
        {"caminho": "atalho/novo.txt", "conteudo": "x"},
        raiz,
    )
    assert not (fora / "novo.txt").exists()


def test_preso_nao_segue_symlink_para_fora(tmp_path: Path):
    fora = tmp_path / "segredo.md"
    fora.write_text("segredo do lado de fora", encoding="utf-8")
    raiz = tmp_path / "repo"
    raiz.mkdir()
    (raiz / "PRUMO.md").symlink_to(fora)
    assert ler_presos(raiz) == []
    (raiz / "AGENTS.md").write_text("dentro\n", encoding="utf-8")
    assert ler_presos(raiz) == [("AGENTS.md", "dentro\n")]


def test_diff_ignora_symlink_fora_do_repositorio(tmp_path: Path):
    if shutil.which("git") is None:
        pytest.skip("git ausente")
    from suporte import repo_git

    raiz = repo_git(tmp_path)
    fora = tmp_path / "segredo.txt"
    fora.write_text("segredo-super-secreto", encoding="utf-8")
    (raiz / "atalho").symlink_to(fora)
    texto = do_repositorio(raiz)
    assert "segredo-super-secreto" not in texto


def test_comando_so_roda_depois_da_permissao(tmp_path: Path):
    marcador = tmp_path / "repo" / "marcado.txt"
    codigo = "from pathlib import Path; Path('marcado.txt').write_text('x', encoding='utf-8')"
    comando = f"{sys.executable} -c {json.dumps(codigo)}"

    class Roda(ProvedorFalso):
        def conversar(self, pedido):
            if any(mensagem.get("role") == "tool" for mensagem in pedido.mensagens):
                yield Evento(tipo="texto", texto="fim")
                yield Evento(tipo="fim", tokens_prompt=3)
                return
            yield Evento(
                tipo="chamada_ferramenta",
                nome="executar",
                argumentos={"comando": comando},
                id_chamada="1",
            )
            yield Evento(tipo="fim", tokens_prompt=3)

    mesa = bancada(tmp_path, Roda())
    raiz = tmp_path / "repo"
    raiz.mkdir()
    mesa.adicionar_projeto(str(raiz))
    mesa.criar_tarefa("marcar o arquivo", "", False, True)
    tarefa = mesa.estado.tarefas[0]
    assert esperar(lambda: bool(tarefa.pendente))
    assert tarefa.pendente["nome"] == "executar"
    assert not marcador.exists()
    mesa.permitir(tarefa.id, False, False)
    assert esperar(lambda: not mesa._ocupado)
    assert not marcador.exists()
    junta = " ".join(mensagem.get("content") or "" for mensagem in tarefa.mensagens)
    assert "recusou" in junta

    mesa.provedor = Roda()
    mesa.criar_tarefa("marcar de verdade", "", False, True)
    tarefa = mesa.estado.tarefas[-1]
    assert esperar(lambda: bool(tarefa.pendente))
    mesa.permitir(tarefa.id, True, False)
    assert esperar(lambda: marcador.is_file())
    assert marcador.read_text(encoding="utf-8") == "x"
