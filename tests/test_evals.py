from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from prumo.evals.falso import ProvedorDeterministico
from prumo.evals.runner import carregar_conjunto, escrever_relatorio, executar_conjunto
from suporte import ProvedorFalso


def test_conjunto_tem_criterio_verificavel():
    tarefas = carregar_conjunto()
    assert 15 <= len(tarefas) <= 30
    ids = [tarefa.id for tarefa in tarefas]
    assert len(ids) == len(set(ids))
    for tarefa in tarefas:
        assert tarefa.id.replace("-", "").isalnum()
        assert tarefa.intencao.strip()
        assert tarefa.checagem.strip()
        assert "solucao" not in tarefa.intencao


def test_runner_com_provedor_falso_acerta_o_conjunto(tmp_path: Path):
    tarefas = carregar_conjunto()
    provedor = ProvedorDeterministico(tarefas)
    relatorio = executar_conjunto(provedor, tarefas, tmp_path, timeout_s=15)
    falhas = [item for item in relatorio["resultados"] if not item["ok"]]
    assert falhas == []
    assert relatorio["executado"] is True
    assert relatorio["total"] == len(tarefas)
    assert relatorio["acertos"] == len(tarefas)
    assert relatorio["taxa"] == 1
    assert relatorio["duracao_s"] >= 0
    json_path, md_path = escrever_relatorio(relatorio, tmp_path / "saida")
    gravado = json.loads(json_path.read_text(encoding="utf-8"))
    assert gravado["acertos"] == len(tarefas)
    texto = md_path.read_text(encoding="utf-8")
    assert "100.0%" in texto
    assert "corrigir-soma" in texto


def test_gabarito_nao_entra_no_pedido(tmp_path: Path):
    tarefas = carregar_conjunto()
    provedor = ProvedorDeterministico(tarefas)
    executar_conjunto(provedor, tarefas[:1], tmp_path, timeout_s=15)
    primeiro = next(
        pedido
        for pedido in provedor.pedidos
        if not any(mensagem.get("role") == "tool" for mensagem in pedido.mensagens)
    )
    bruto = json.dumps(primeiro.mensagens, ensure_ascii=False)
    assert "return a + b" not in bruto
    assert tarefas[0].solucao["calc.py"] not in bruto


def test_resposta_errada_conta_como_erro(tmp_path: Path):
    tarefa = carregar_conjunto()[0]
    relatorio = executar_conjunto(ProvedorFalso(), [tarefa], tmp_path, timeout_s=15)
    assert relatorio["acertos"] == 0
    assert relatorio["taxa"] == 0
    assert relatorio["resultados"][0]["ok"] is False
    assert relatorio["resultados"][0]["erro"]


def test_cli_do_provedor_falso(tmp_path: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    env["OPENAI_API_KEY"] = "sk-teste-nao-real"
    resultado = subprocess.run(
        [sys.executable, "-m", "prumo.evals", "--provedor", "falso", "--saida", str(tmp_path), "--limite", "2"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert "100.0%" in resultado.stdout
    relatorio = json.loads((tmp_path / "relatorio.json").read_text(encoding="utf-8"))
    assert relatorio["total"] == 2
    assert relatorio["acertos"] == 2
    assert "sk-teste-nao-real" not in (tmp_path / "relatorio.json").read_text(encoding="utf-8")
    assert "sk-teste-nao-real" not in (tmp_path / "relatorio.md").read_text(encoding="utf-8")
    desconhecido = subprocess.run(
        [sys.executable, "-m", "prumo.evals", "--provedor", "outro", "--saida", str(tmp_path / "nada")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert desconhecido.returncode == 2
