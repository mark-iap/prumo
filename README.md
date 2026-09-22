# Prumo

Bancada de engenharia de software para um modelo rodando na máquina. A unidade de trabalho é a alteração conferida: intenção, diff e verificação no mesmo lugar.

O modelo entra pela porta Ollama. A janela enviada em cada pedido aparece na barra de status. A tarefa só fica conferida quando existe diff desta tarefa e o comando de verificação passa.

## Abrir

Com o Ollama no ar:

```powershell
.\run.ps1
```

Ou dê dois cliques em `ABRIR.bat`. A janela abre em `http://127.0.0.1:8765/`.

Em Ajustes ficam o modelo, a janela e o endereço do Ollama. Modelo sem suporte a ferramentas aparece na lista e não inicia tarefa.

## Testes

```powershell
python -m pip install -r requirements.txt
python -m pytest
```

## Identidade

**Prumo** mede a janela real do modelo e só dá a tarefa por feita quando o diff e o comando de verificação concordam com a intenção.

A tela segue o Codex app: três colunas. Projetos e tarefas à esquerda, conversa no centro, resultado à direita. O resultado (diff, arquivos, saída do teste) fica aberto. O modelo entra pela porta Ollama. A porta é uma interface; outros provedores entram depois sem redesenhar a bancada.

## Leitura

- [pesquisa.md](pesquisa.md) — Codex app, Claude Code, Grok Build e o campo local (Ollama).
- [identidade.md](identidade.md) — nome, diferencial, forma visual, provedor e o corte da primeira versão.

Pesquisa fechada em 2026-09-22.
