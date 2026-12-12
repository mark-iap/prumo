from __future__ import annotations

import json
import shutil
import sys
import threading
from pathlib import Path

import pytest

from prumo.contexto import Parte, avaliar, aviso_medicao, estimar_texto, explicar_recusa
from prumo.difftexto import parsear, preparar
from prumo.erros import ErroBancada
from prumo.ferramentas import caminho_interno, esquemas_para, executar_ferramenta
from prumo.provedores import criar
from prumo.provedores.base import Evento, Pedido
from prumo.provedores.ollama import OllamaProvedor
from prumo.servidor import criar_servidor
from suporte import ProvedorFalso, ProvedorSemFerramenta, bancada, esperar, repo_git

DIFF = """diff --git a/src/app.py b/src/app.py
--- a/src/app.py
+++ b/src/app.py
@@ -1,3 +1,4 @@
 linha
-velha
+nova
+extra
"""


def test_orcamento_recusa_quando_nao_cabe():
    partes = [Parte("PRUMO.md", 900), Parte("instruções", 200)]
    avaliacao = avaliar(partes, 512)
    assert not avaliacao.cabe
    texto = explicar_recusa(avaliacao)
    assert "512" in texto
    assert "PRUMO.md" in texto


def test_aviso_quando_medicao_cai_no_teto_padrao():
    texto = aviso_medicao(4096, 6000, 8192)
    assert "4096" in texto
    assert "8192" in texto
    assert aviso_medicao(100, 80, 8192) == ""


def test_diff_separa_trechos():
    trechos = parsear(DIFF)
    assert len(trechos) == 1
    assert trechos[0].arquivo == "src/app.py"
    assert trechos[0].id == "0:0"
    assert "+nova" in trechos[0].texto
    assert preparar(DIFF).arquivos == ("src/app.py",)


def test_caminho_nao_sai_do_repositorio(tmp_path: Path):
    with pytest.raises(ValueError):
        caminho_interno(tmp_path, "../segredo.txt")
    with pytest.raises(ValueError):
        caminho_interno(tmp_path, "..\\..\\Windows")
    assert "ERRO" in executar_ferramenta("ler_arquivo", {"caminho": "../segredo.txt"}, tmp_path)


def test_escrita_fica_dentro_da_pasta(tmp_path: Path):
    saida = executar_ferramenta(
        "escrever_arquivo",
        {"caminho": "notas/a.txt", "conteudo": "um\n"},
        tmp_path,
    )
    assert "Arquivo escrito" in saida
    assert (tmp_path / "notas" / "a.txt").read_text(encoding="utf-8") == "um\n"


def test_modo_plano_esconde_escrita():
    nomes = [item["function"]["name"] for item in esquemas_para(True)]
    assert "escrever_arquivo" not in nomes
    assert "atualizar_plano" in nomes
    assert "web_search" in nomes
    assert "escrever_arquivo" in [item["function"]["name"] for item in esquemas_para(False)]
    assert "web_search" in [item["function"]["name"] for item in esquemas_para(False)]


def test_so_existe_o_provedor_ollama(tmp_path: Path):
    provedor = criar("ollama", tmp_path)
    assert isinstance(provedor, OllamaProvedor)
    with pytest.raises(KeyError):
        criar("outro", tmp_path)


def test_ollama_envia_num_ctx_e_respeita_o_anuncio(tmp_path: Path):
    corpos = []

    def transport(metodo, caminho, corpo):
        if caminho == "/api/tags":
            yield json.dumps({"models": [{"name": "qwen", "capabilities": ["completion"]}]})
            return
        if caminho == "/api/show":
            yield json.dumps({"model_info": {"qwen.context_length": 4096}, "capabilities": ["tools"]})
            return
        corpos.append(corpo)
        yield json.dumps({"message": {"role": "assistant", "content": "ok"}, "done": True, "prompt_eval_count": 15})

    provedor = OllamaProvedor(pasta_dados=tmp_path, transport=transport)
    modelos = provedor.listar_modelos()
    assert modelos[0].aceita_ferramentas is False
    assert provedor.limite_contexto("qwen", 8192) == 4096
    eventos = list(provedor.conversar(Pedido("qwen", [{"role": "user", "content": "oi"}], [], 8192)))
    assert corpos[0]["options"]["num_ctx"] == 4096
    assert eventos[-1].tipo == "fim"
    assert eventos[-1].tokens_prompt == 15


def test_ollama_le_chamada_de_ferramenta(tmp_path: Path):
    def transport(metodo, caminho, corpo):
        argumentos = json.dumps({"caminho": "a.py"})
        yield json.dumps(
            {
                "done": True,
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{"function": {"name": "ler_arquivo", "arguments": argumentos}}],
                },
                "prompt_eval_count": 20,
            }
        )

    provedor = OllamaProvedor(pasta_dados=tmp_path, transport=transport)
    eventos = list(provedor.conversar(Pedido("qwen", [], [], 1024)))
    chamada = next(evento for evento in eventos if evento.tipo == "chamada_ferramenta")
    assert chamada.nome == "ler_arquivo"
    assert chamada.argumentos["caminho"] == "a.py"


def test_tarefa_so_fica_conferida_com_diff_e_teste(tmp_path: Path):
    if shutil.which("git") is None:
        pytest.skip("git ausente")
    mesa = bancada(tmp_path)
    raiz = repo_git(tmp_path)
    mesa.adicionar_projeto(str(raiz))
    mesa.criar_tarefa("mexer no texto", f'"{sys.executable}" -c "raise SystemExit(0)"', False, False)
    tarefa = mesa.estado.tarefas[0]
    mesa.conferir(tarefa.id)
    assert tarefa.estado == "aguardando_revisao"
    assert "diff" in tarefa.aviso_contexto
    (raiz / "a.txt").write_text("novo\n", encoding="utf-8")
    tarefa.arquivos_tocados.append("a.txt")
    mesa.conferir(tarefa.id)
    assert tarefa.estado == "conferida"
    tarefa.estado = "aguardando_revisao"
    tarefa.verificacao = f'"{sys.executable}" -c "raise SystemExit(1)"'
    mesa.conferir(tarefa.id)
    assert tarefa.estado == "aguardando_revisao"
    assert tarefa.teste["ok"] is False


def test_comentario_no_trecho_vira_instrucao(tmp_path: Path):
    if shutil.which("git") is None:
        pytest.skip("git ausente")
    provedor = ProvedorFalso()
    mesa = bancada(tmp_path, provedor)
    raiz = repo_git(tmp_path)
    (raiz / "leia.txt").write_text("ola\nmudei\n", encoding="utf-8")
    mesa.adicionar_projeto(str(raiz))
    mesa.criar_tarefa("rever a linha", "pytest", False, False)
    trechos = mesa.painel(True)["diff"]["trechos"]
    assert trechos
    mesa.comentar(mesa.estado.tarefas[0].id, trechos[0]["id"], "volte a segunda linha", True)
    assert esperar(lambda: not mesa._ocupado)
    assert provedor.pedidos
    assert "Comentário no diff" in provedor.pedidos[0].mensagens[-1]["content"]
    assert "volte a segunda linha" in provedor.pedidos[0].mensagens[-1]["content"]


def test_recusa_antes_de_chamar_o_modelo_quando_a_janela_estoura(tmp_path: Path):
    provedor = ProvedorFalso()
    mesa = bancada(tmp_path, provedor)
    raiz = tmp_path / "repo"
    raiz.mkdir()
    (raiz / "PRUMO.md").write_text("x" * 18000, encoding="utf-8")
    mesa.adicionar_projeto(str(raiz))
    mesa.estado.janela = 512
    mesa.criar_tarefa("fazer algo pequeno", "", False, True)
    assert esperar(lambda: not mesa._ocupado)
    assert provedor.pedidos == []
    junta = "\n".join(mensagem["content"] for mensagem in mesa.estado.tarefas[0].mensagens)
    assert "janela" in junta


def test_escrita_pede_permissao_e_um_so_trabalhador(tmp_path: Path):
    class Escreve(ProvedorFalso):
        def conversar(self, pedido):
            self.pedidos.append(pedido)
            if any(mensagem.get("role") == "tool" for mensagem in pedido.mensagens):
                yield Evento(tipo="texto", texto="escrevi")
                yield Evento(tipo="fim", tokens_prompt=22)
                return
            yield Evento(
                tipo="chamada_ferramenta",
                nome="escrever_arquivo",
                argumentos={"caminho": "a.txt", "conteudo": "oi\n"},
                id_chamada="1",
            )
            yield Evento(tipo="fim", tokens_prompt=18)

    class Segura(ProvedorFalso):
        def __init__(self):
            super().__init__()
            self.entrou = threading.Event()
            self.segue = threading.Event()

        def conversar(self, pedido):
            self.entrou.set()
            assert self.segue.wait(3)
            yield Evento(tipo="texto", texto="ok")
            yield Evento(tipo="fim", tokens_prompt=4)

    escreve = Escreve()
    mesa = bancada(tmp_path, escreve)
    raiz = tmp_path / "repo"
    raiz.mkdir()
    mesa.adicionar_projeto(str(raiz))
    mesa.criar_tarefa("criar a.txt", "", False, True)
    tarefa = mesa.estado.tarefas[0]
    assert esperar(lambda: bool(tarefa.pendente))
    with pytest.raises(ErroBancada):
        mesa.criar_tarefa("outra", "", False, True)
    mesa.permitir(tarefa.id, True, False)
    assert esperar(lambda: not mesa._ocupado)
    assert (raiz / "a.txt").read_text(encoding="utf-8") == "oi\n"
    assert "oi" in mesa.painel()["diff"]["trechos"][0]["texto"]

    segura = Segura()
    mesa.provedor = segura
    mesa.estado.modelo = "falso"
    mesa.criar_tarefa("segunda", "", False, True)
    assert esperar(lambda: segura.entrou.is_set())
    with pytest.raises(ErroBancada) as exc:
        mesa.enviar(mesa.estado.tarefas[0].id, "de novo")
    assert exc.value.status == 409
    segura.segue.set()
    assert esperar(lambda: not mesa._ocupado)


def test_modo_plano_nao_escreve_arquivo(tmp_path: Path):
    class TentaEscrever(ProvedorFalso):
        def conversar(self, pedido):
            if any(mensagem.get("role") == "tool" for mensagem in pedido.mensagens):
                yield Evento(tipo="texto", texto="certo")
                yield Evento(tipo="fim", tokens_prompt=9)
                return
            yield Evento(
                tipo="chamada_ferramenta",
                nome="escrever_arquivo",
                argumentos={"caminho": "a.txt", "conteudo": "nao\n"},
                id_chamada="1",
            )
            yield Evento(tipo="fim", tokens_prompt=9)

    mesa = bancada(tmp_path, TentaEscrever())
    raiz = tmp_path / "repo"
    raiz.mkdir()
    mesa.adicionar_projeto(str(raiz))
    mesa.criar_tarefa("pensar", "", True, True)
    assert esperar(lambda: not mesa._ocupado)
    assert not (raiz / "a.txt").exists()
    juntas = " ".join(mensagem.get("content") or "" for mensagem in mesa.estado.tarefas[0].mensagens)
    assert "modo plano" in juntas


def test_medicao_avisa_teto_do_ollama(tmp_path: Path):
    class Mede(ProvedorFalso):
        def conversar(self, pedido):
            yield Evento(tipo="texto", texto="ok")
            yield Evento(tipo="fim", tokens_prompt=4096)

    mesa = bancada(tmp_path, Mede())
    raiz = tmp_path / "repo"
    raiz.mkdir()
    (raiz / "PRUMO.md").write_text("x" * 18000, encoding="utf-8")
    mesa.adicionar_projeto(str(raiz))
    mesa.estado.janela = 8192
    mesa.criar_tarefa("ler o preso", "", False, True)
    assert esperar(lambda: not mesa._ocupado)
    assert "4096" in mesa.estado.tarefas[0].aviso_contexto


def test_api_lista_a_bancada(tmp_path: Path):
    mesa = bancada(tmp_path)
    servidor = criar_servidor(mesa, "127.0.0.1", 0)
    fio = threading.Thread(target=servidor.serve_forever, daemon=True)
    fio.start()
    porta = servidor.server_address[1]
    try:
        import urllib.request

        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/") as resposta:
            pagina = resposta.read().decode("utf-8")
        assert "Prumo" in pagina
        assert 'id="fio"' in pagina
        assert 'id="resultado"' in pagina
        pedido = urllib.request.Request(
            f"http://127.0.0.1:{porta}/api/projetos",
            data=json.dumps({"caminho": str(tmp_path)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(pedido) as resposta:
            painel = json.loads(resposta.read().decode("utf-8"))
        assert painel["projetos"]
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/painel") as resposta:
            assert resposta.status == 200
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_modelo_sem_ferramenta_nao_comeca(tmp_path: Path):
    mesa = bancada(tmp_path, ProvedorSemFerramenta())
    raiz = tmp_path / "repo"
    raiz.mkdir()
    mesa.adicionar_projeto(str(raiz))
    with pytest.raises(ErroBancada):
        mesa.criar_tarefa("editar", "", False, True)


def test_produto_sugere_verificacao_e_ignora_instancia_morta(tmp_path: Path):
    from prumo.produto import sugerir_verificacao, url_da_instancia

    vazio = tmp_path / "vazio"
    vazio.mkdir()
    assert sugerir_verificacao(vazio) == ""
    (vazio / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    assert sugerir_verificacao(vazio) == "python -m pytest"
    pacote = tmp_path / "web"
    pacote.mkdir()
    (pacote / "package.json").write_text('{"scripts": {"test": "vitest"}}', encoding="utf-8")
    assert sugerir_verificacao(pacote) == "npm test"
    (tmp_path / "Cargo.toml").write_text("[package]\nname='x'\nversion='0.1.0'\n", encoding="utf-8")
    assert sugerir_verificacao(tmp_path) == "cargo test"

    mesa = bancada(tmp_path / "dados-mesa")
    assert mesa.painel()["produto"]["nome"] == "Prumo"
    assert mesa.painel()["produto"]["versao"]
    mesa.adicionar_projeto(str(vazio))
    assert mesa.painel()["sugestao"] == "python -m pytest"

    (tmp_path / "instancia.json").write_text('{"pid": 2000000000, "porta": 9}', encoding="utf-8")
    assert url_da_instancia(tmp_path) is None


def test_web_search_estrutura_titulo_url_e_trecho():
    from prumo.web import extrair_resultados, pesquisar_web

    html = """
    <a class="result__a" href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Ffastapi.tiangolo.com%2F&amp;rut=1">FastAPI</a>
    <a class="result__snippet">Framework web para Python.</a>
    <a class="result__a" href="https://example.com/direto">Exemplo</a>
    <div class="result__snippet">Um trecho direto.</div>
    <a class="result__a" href="javascript:void(0)">Ignorar</a>
    """
    resultados = extrair_resultados(html)
    assert resultados[0] == {
        "titulo": "FastAPI",
        "url": "https://fastapi.tiangolo.com/",
        "trecho": "Framework web para Python.",
    }
    assert resultados[1]["url"] == "https://example.com/direto"
    assert resultados[1]["trecho"] == "Um trecho direto."
    assert all(item["url"].startswith("http") for item in resultados)
    assert pesquisar_web("  ") == "ERRO: consulta vazia."


def test_fluxo_chama_web_search_so_quando_o_modelo_pede(tmp_path: Path, monkeypatch):
    from prumo.provedores.base import Evento
    from suporte import ProvedorFalso, bancada, esperar

    consultas = []

    def falso(consulta: str):
        consultas.append(consulta)
        return [{"titulo": "FastAPI", "url": "https://fastapi.tiangolo.com/", "trecho": "Documentação atual."}]

    monkeypatch.setattr("prumo.web.buscar_na_web", falso)

    class Pesquisa(ProvedorFalso):
        def conversar(self, pedido):
            self.pedidos.append(pedido)
            if any(mensagem.get("role") == "tool" for mensagem in pedido.mensagens):
                yield Evento(tipo="texto", texto="Usei a documentação.")
                yield Evento(tipo="fim", tokens_prompt=11)
                return
            yield Evento(
                tipo="chamada_ferramenta",
                nome="web_search",
                argumentos={"consulta": "documentação atual do FastAPI"},
                id_chamada="1",
            )
            yield Evento(tipo="fim", tokens_prompt=9)

    mesa = bancada(tmp_path, Pesquisa())
    raiz = tmp_path / "repo"
    raiz.mkdir()
    mesa.adicionar_projeto(str(raiz))
    mesa.criar_tarefa("Adapte este código à documentação atual do FastAPI.", "", False, True)
    assert esperar(lambda: not mesa._ocupado)
    assert consultas == ["documentação atual do FastAPI"]
    tarefa = mesa.estado.tarefas[0]
    assert tarefa.pendente is None
    ferramenta = next(mensagem for mensagem in tarefa.mensagens if mensagem.get("role") == "tool")
    assert ferramenta["tool_name"] == "web_search"
    assert "https://fastapi.tiangolo.com/" in ferramenta["content"]
    assert "Documentação atual." in ferramenta["content"]
    assert "titulo" in ferramenta["content"]


def test_mensagem_comum_nao_dispara_pesquisa(tmp_path: Path, monkeypatch):
    from suporte import bancada, esperar

    consultas = []
    monkeypatch.setattr("prumo.web.buscar_na_web", lambda consulta: consultas.append(consulta) or [])
    mesa = bancada(tmp_path)
    raiz = tmp_path / "repo"
    raiz.mkdir()
    mesa.adicionar_projeto(str(raiz))
    mesa.criar_tarefa("Explique a função que já está neste arquivo.", "", False, True)
    assert esperar(lambda: not mesa._ocupado)
    assert consultas == []


def test_ui_comeca_pela_conversa():
    raiz = Path(__file__).resolve().parents[1]
    html = (raiz / "ui" / "index.html").read_text(encoding="utf-8")
    js = (raiz / "ui" / "js" / "app.js").read_text(encoding="utf-8")
    css = (raiz / "ui" / "css" / "app.css").read_text(encoding="utf-8")
    assert "Como posso ajudar neste repositório?" in js
    assert "Pesquisou" in js
    assert "Para a primeira alteração" not in html
    assert "Para a primeira alteração" not in js
    assert 'id="fio"' in html and 'id="mensagem"' in html and 'id="resultado"' in html
    assert "Ajustes" in html and "Sobre" in html and 'id="conferir"' in html
    assert "248px minmax(0, 1fr)" in css
    assert "painel-aberto" in css
    assert "#resultado[hidden]" in css


def test_estimativa_nao_zera_texto():
    assert estimar_texto("abcd") == 1
    assert estimar_texto("") == 0
