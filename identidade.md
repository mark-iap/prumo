# Identidade

## Nome

**Prumo.**

O prumo de obra confere se a parede está reta. Aqui a parede é uma alteração de código. Ela está no prumo quando três referências concordam: a intenção escrita na tarefa, o diff, e a saída do comando de verificação.

Frase de produto: a alteração conferida contra a intenção, o diff e o teste.

## Para quem

Uma pessoa que escreve software no próprio repositório, com um modelo servido pelo Ollama nesta máquina. Ela revisa o que entra no Git. O modelo propõe; a bancada mostra a proposta inteira antes do commit.

## Diferencial

O Prumo mede a janela real do modelo e só dá a tarefa por feita quando o diff e o comando de verificação concordam com a intenção.

Isso é o miolo, por três motivos que a pesquisa sustenta:

1. **A janela é o recurso escasso.** No Ollama ela costuma ser 4096 tokens em máquinas comuns, e o estouro não gera erro. Codex, Claude Code e Grok Build podem esconder o orçamento. Num modelo local, esconder o orçamento é o defeito principal. A barra de status mostra modelo, `num_ctx` efetivo e quanto desse número já está ocupado por sistema, ferramentas e arquivos presos.
2. **A tarefa carrega o critério de pronto.** Ao abrir a tarefa, a pessoa indica o comando (por exemplo `pytest`, `npm test`, `cargo test`). O modelo trabalha. A bancada roda o comando. O estado “conferida” exige diff presente e comando com sucesso. Conversa sem patch não fecha a tarefa.
3. **A correção acontece no diff.** Comentário num hunk vira a instrução do turno seguinte, como no Codex app. A conversa continua existindo; ela explica e desambigua. O lugar onde se aponta o erro é a linha alterada.

Um trabalhador por vez. A fila guarda as tarefas seguintes como especificação, sem fingir que a GPU roda quatro agentes. Worktree entra quando a tarefa pedir isolamento, uma de cada vez: a cópia de trabalho da pessoa permanece intacta.

## Forma visual

Janela local de três colunas, no espírito do Codex app. O núcleo (provedor, tarefa, diff, verificação) não conhece a janela. Um TUI pode montar as mesmas três colunas depois; a primeira forma é a janela, porque é nela que o desenho do Codex aparece.

```
┌ Projetos e tarefas ┬ Conversa e plano ┬ Resultado ─────────┐
│  repositório       │  intenção        │  diff              │
│  fila              │  plano (se houver)│  comentário no hunk│
│  em curso          │  ferramentas     │  arquivos          │
│  aguardando revisão│  (recolhíveis)   │  saída do teste    │
│                    │                  │                    │
│                    │  composer        │                    │
├────────────────────┴──────────────────┴────────────────────┤
│ modelo · num_ctx · ocupação · branch · último teste        │
└────────────────────────────────────────────────────────────┘
```

- Fundo escuro, densidade alta, pouco cromado.
- Sans no chrome. Mono no diff, no teste e na barra.
- Marca: uma linha vertical fina ao lado do nome.
- Cor só para estado da tarefa: na fila, em curso, aguardando revisão, conferida, descartada.
- O painel da direita abre junto com a tarefa. O log de ferramentas nasce recolhido.
- Composer preso ao centro, com o modelo e o modo de permissão visíveis.

## Porta de provedor

Um provedor é um objeto com quatro capacidades. A interface do programa fala com a porta. Ollama é a primeira implementação.

```text
Provedor
  id
  nome
  listar_modelos() -> lista de modelos
  limite_contexto(modelo) -> inteiro    # obrigatório, nunca implícito
  conversar(pedido) -> fluxo de eventos
```

`limite_contexto` devolve o número que o servidor vai honrar neste pedido, não o número impresso na ficha do modelo. Ollama manda `num_ctx` em toda chamada e a bancada recusa começar se sistema + ferramentas + arquivos presos passarem desse limite. A recusa diz o que soltar ou quanto subir a janela.

Eventos do fluxo, estáveis para qualquer provedor futuro: texto, raciocínio, chamada de ferramenta, resultado de ferramenta, erro, fim.

Ollama, versão inicial:

- Base `http://127.0.0.1:11434`.
- `GET /api/tags` para listar, `POST /api/chat` para conversar.
- Modelo sem suporte a tools aparece na lista e não pode ser escolhido para uma tarefa que edita código.
- Configuração fica num único módulo. O resto do programa não importa URL, nome de campo nem `num_ctx`.

Provedores seguintes entram como outra implementação da mesma porta, registrados num mapa. Candidatos naturais, sem compromisso de ordem: um endpoint Chat Completions, um endpoint Messages, um endpoint Responses. A tela continua dizendo “modelo”. O nome Ollama aparece em Ajustes.

## Instrução do projeto

Na raiz do repositório, `PRUMO.md` opcional. Se existir, entra preso no contexto e conta no orçamento visível. Convive com `AGENTS.md` quando os dois estiverem presentes: os dois entram, os dois contam.

## Primeira versão

O que ela segura:

- Um repositório local por vez, vários na barra.
- Uma tarefa em curso e uma fila.
- Ollama como único provedor, atrás da porta acima.
- Três colunas, diff aberto, comentário no hunk.
- Permissão separada para escrever arquivo e para rodar comando.
- Comando de verificação declarado na tarefa.
- Barra com modelo, janela real e ocupação.
- Modo plano só de leitura quando a pessoa pedir, ou quando a tarefa for marcada como ambígua. O único arquivo editável nesse modo é o plano da tarefa.

O que fica para uma versão posterior, com motivo concreto:

- Segundo provedor.
- Worktree e handoff para a cópia local.
- Vários trabalhadores.
- Skills, hooks, MCP, automação agendada, browser interno.

Essas peças existem nos três produtos pesquisados. Entram no Prumo quando a bancada já conferir uma alteração de ponta a ponta com o modelo local. Antes disso, elas aumentam o prompt e estouram a janela.
