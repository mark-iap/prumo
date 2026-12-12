# Prumo

Bancada de engenharia para um modelo rodando na sua máquina. Uma tarefa por vez. A alteração só fecha quando a intenção, o diff e a verificação concordam.

## Abrir

Dê dois cliques em `ABRIR.bat`. A janela do Prumo abre sozinha. Na segunda vez, ela volta para a bancada que já está no ar.

O modelo entra pelo Ollama. Com o repositório aberto, a conversa pergunta como ajudar. A verificação sugerida (`pytest`, `npm test`, `cargo test` ou `go test`) segue com a tarefa. Diff, teste e conferência abrem ao lado da conversa.

Os dados e o registro ficam em `%USERPROFILE%\.prumo`.

Para desenvolver, com o console visível:

```powershell
.\run.ps1
```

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
