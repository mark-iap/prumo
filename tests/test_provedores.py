from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from prumo.bancada import Bancada
from prumo.erros import ProvedorErro
from prumo.provedores import criar
from prumo.provedores.base import Pedido
from prumo.provedores.ollama import OllamaProvedor
from prumo.provedores.openai_compativel import OpenAICompativel


def _linha(payload) -> str:
    return "data: " + json.dumps(payload) + "\n"


def test_ollama_continua_sendo_o_padrao(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("PRUMO_PROVEDOR", raising=False)
    assert isinstance(criar(pasta_dados=tmp_path), OllamaProvedor)
    mesa = Bancada(tmp_path / "dados")
    assert mesa.provedor.id == "ollama"
    with pytest.raises(KeyError):
        criar("outro", tmp_path)


def test_openai_le_chave_do_ambiente_e_nao_grava(tmp_path: Path, monkeypatch, caplog):
    chave = "sk-teste-nao-real"
    monkeypatch.setenv("OPENAI_API_KEY", chave)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    vistos = []

    def transport(metodo, caminho, corpo, cabecalhos):
        vistos.append((metodo, caminho, corpo, dict(cabecalhos)))
        if caminho == "/models":
            yield json.dumps({"data": [{"id": "local"}]})
            return
        if corpo and corpo["messages"][-1]["role"] == "tool":
            yield _linha({"choices": [{"delta": {"content": "li"}}]})
            yield "data: [DONE]\n"
            return
        yield _linha({"choices": [{"delta": {"content": "Olá"}}]})
        yield _linha(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "function": {"name": "ler_arquivo", "arguments": ""},
                                }
                            ]
                        }
                    }
                ]
            }
        )
        yield _linha(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {"index": 0, "function": {"arguments": '{"caminho": "a.py"}'}}
                            ]
                        }
                    }
                ]
            }
        )
        yield _linha({"usage": {"prompt_tokens": 12, "completion_tokens": 3}})
        yield "data: [DONE]\n"

    provedor = OpenAICompativel(pasta_dados=tmp_path, transport=transport)
    assert provedor.endereco() == "https://api.openai.com/v1"
    assert provedor.listar_modelos()[0].id == "local"
    assert "Authorization" not in repr(provedor)
    eventos = list(
        provedor.conversar(
            Pedido(
                "local",
                [
                    {"role": "user", "content": "oi"},
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call_9",
                                "type": "function",
                                "function": {"name": "ler_arquivo", "arguments": {"caminho": "a.py"}},
                            }
                        ],
                    },
                    {"role": "tool", "content": "1|print", "tool_name": "ler_arquivo"},
                ],
                [],
                1024,
            )
        )
    )
    assert eventos[0].texto == "li"
    pedido = vistos[-1][2]
    ferramenta = pedido["messages"][-1]
    assert ferramenta["role"] == "tool"
    assert ferramenta["tool_call_id"] == "call_9"
    assert isinstance(pedido["messages"][1]["tool_calls"][0]["function"]["arguments"], str)
    assert chave not in json.dumps(pedido)

    vistos.clear()
    provedor = OpenAICompativel(pasta_dados=tmp_path / "limpo", transport=transport)
    eventos = list(provedor.conversar(Pedido("local", [{"role": "user", "content": "oi"}], [], 1024)))
    assert [evento.tipo for evento in eventos] == ["texto", "chamada_ferramenta", "fim"]
    chamada = eventos[1]
    assert chamada.nome == "ler_arquivo"
    assert chamada.argumentos == {"caminho": "a.py"}
    assert eventos[-1].tokens_prompt == 12
    assert vistos[-1][3]["Authorization"] == f"Bearer {chave}"
    assert chave not in json.dumps(vistos[-1][2])

    with caplog.at_level(logging.DEBUG):
        logging.getLogger("prumo").info("conversa sem segredo")
    assert chave not in caplog.text
    textos = []
    for arquivo in tmp_path.rglob("*"):
        if arquivo.is_file():
            textos.append(arquivo.read_text(encoding="utf-8"))
    assert chave not in "\n".join(textos)


def test_erro_nao_revela_a_chave(tmp_path: Path, monkeypatch, caplog):
    chave = "sk-teste-nao-real"
    monkeypatch.setenv("OPENAI_API_KEY", chave)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    def transport(metodo, caminho, corpo, cabecalhos):
        raise ProvedorErro(f"falhou {cabecalhos['Authorization']} e também {chave}")

    provedor = OpenAICompativel(pasta_dados=tmp_path, transport=transport)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(ProvedorErro) as exc:
            list(provedor.conversar(Pedido("local", [{"role": "user", "content": "oi"}], [], 512)))
    assert chave not in exc.value.mensagem
    assert "[redigido]" in exc.value.mensagem
    assert chave not in caplog.text
    assert chave not in repr(exc.value)


def test_sem_chave_nao_chama_a_rede(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    def transport(metodo, caminho, corpo, cabecalhos):
        raise AssertionError("não deveria chamar a rede")
        yield ""

    provedor = OpenAICompativel(pasta_dados=tmp_path, transport=transport)
    assert provedor.disponivel() is False
    assert provedor.erro() == "Defina a variável de ambiente OPENAI_API_KEY."
    assert "sk-" not in provedor.erro()


def test_servidor_local_pode_ficar_sem_chave(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:1234/v1")
    vistos = []

    def transport(metodo, caminho, corpo, cabecalhos):
        vistos.append(cabecalhos)
        yield json.dumps({"data": [{"id": "lm"}]})

    provedor = OpenAICompativel(pasta_dados=tmp_path, transport=transport)
    assert provedor.disponivel() is True
    assert "Authorization" not in vistos[0]


def test_endereco_recusa_chave_e_grava_so_a_url(tmp_path: Path, monkeypatch):
    chave = "sk-teste-nao-real"
    monkeypatch.setenv("OPENAI_API_KEY", chave)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    provedor = OpenAICompativel(pasta_dados=tmp_path, transport=lambda *args: iter(()))
    with pytest.raises(ProvedorErro):
        provedor.definir_endereco("https://user:sk-teste-nao-real@exemplo.com/v1")
    with pytest.raises(ProvedorErro):
        provedor.definir_endereco("https://exemplo.com/v1?api_key=sk-teste-nao-real")
    provedor.definir_endereco("http://127.0.0.1:1234/v1")
    texto = (tmp_path / "openai.json").read_text(encoding="utf-8")
    assert chave not in texto
    assert "api_key" not in texto
    assert texto.count("base_url") == 1
    assert "http://127.0.0.1:1234/v1" in texto


def test_bancada_respeita_o_provedor_pedido(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PRUMO_PROVEDOR", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-teste-nao-real")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    mesa = Bancada(tmp_path / "dados")
    assert isinstance(mesa.provedor, OpenAICompativel)
    assert mesa.provedor.id == "openai"
    mesa.ajustar(endereco="http://127.0.0.1:1234/v1")
    juntado = "\n".join(
        arquivo.read_text(encoding="utf-8") for arquivo in (tmp_path / "dados").rglob("*") if arquivo.is_file()
    )
    assert "sk-teste-nao-real" not in juntado
    assert "http://127.0.0.1:1234/v1" in juntado
