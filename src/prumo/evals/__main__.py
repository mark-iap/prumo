from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from prumo.evals.falso import ProvedorDeterministico
from prumo.evals.runner import carregar_conjunto, escrever_relatorio, executar_conjunto, raiz_do_repositorio
from prumo.provedores import criar


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Roda o conjunto de avaliação do Prumo.")
    parser.add_argument("--provedor", default="", help="ollama, openai ou falso. O padrão é o Ollama.")
    parser.add_argument("--modelo", default="", help="Modelo do provedor. O padrão é o primeiro da lista.")
    parser.add_argument("--saida", default="", help="Pasta do relatório JSON e Markdown.")
    parser.add_argument("--limite", type=int, default=0, help="Quantidade máxima de tarefas. Zero roda o conjunto todo.")
    parser.add_argument("--timeout", type=float, default=90, help="Tempo máximo de cada tarefa, em segundos.")
    args = parser.parse_args(argv)
    try:
        tarefas = carregar_conjunto()
    except FileNotFoundError as exc:
        print(f"Conjunto não encontrado: {exc}", file=sys.stderr)
        return 2
    if args.limite > 0:
        tarefas = tarefas[: args.limite]
    saida = Path(args.saida) if args.saida else raiz_do_repositorio() / "evals" / "saida"
    nome = (args.provedor or "ollama").strip().lower()
    if nome == "falso":
        provedor = ProvedorDeterministico(tarefas)
        pasta_dados = None
    else:
        pasta_dados = Path(tempfile.mkdtemp(prefix="prumo-evals-"))
        try:
            provedor = criar(nome, pasta_dados)
        except KeyError:
            print("Provedor desconhecido. Use ollama, openai ou falso.", file=sys.stderr)
            return 2
    relatorio = executar_conjunto(provedor, tarefas, saida, modelo=args.modelo, timeout_s=args.timeout)
    json_path, md_path = escrever_relatorio(relatorio, saida)
    print(f"Taxa: {relatorio['taxa'] * 100:.1f}% ({relatorio['acertos']}/{relatorio['total']})")
    print(f"Relatório: {md_path}")
    print(f"JSON: {json_path}")
    if not relatorio["executado"]:
        print(relatorio["erro"], file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
