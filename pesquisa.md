# Pesquisa inicial

Data: 2026-09-22.

Objeto: três agentes de engenharia de software já em uso, mais o que acontece quando o modelo é local via Ollama. A leitura serve para escolher o que copiar e o que o Prumo faz de próprio.

Fontes primárias usadas: página de lançamento do Codex app, documentação de features e worktrees da OpenAI, guia local do Grok Build em `~/.grok/docs/user-guide/`, e relatos técnicos de 2026 sobre a janela padrão do Ollama. Números de benchmark foram deixados de fora: as fontes secundárias divergem entre si e não mudam a decisão de produto.

## Codex app

Aplicativo de desktop da OpenAI, apresentado em fevereiro de 2026 para macOS e em março de 2026 para Windows. A própria OpenAI descreve o problema que ele resolve: o limite deixou de ser “o que o agente consegue fazer” e passou a ser “como uma pessoa dirige vários agentes ao mesmo tempo”. O app é um centro de comando, explícito em não ser uma IDE e em não ser um terminal.

O que a interface organiza:

- **Projeto** é uma pasta, em geral um repositório Git. Vários projetos ficam na barra esquerda.
- **Thread** é uma tarefa. Threads do mesmo projeto convivem. Dá para alternar sem perder o fio.
- **Três faixas.** Esquerda: para onde ir (projeto e thread). Centro: a conversa e a execução. Direita: o resultado — diff, terminal, prévia de arquivo, fontes, artefatos. O fluxo é da esquerda para a direita.
- **Composer** fixo, com modelo, esforço de raciocínio e permissão. Ao abrir uma thread, escolhe-se o modo: Local (na cópia de trabalho), Worktree (cópia Git isolada) ou Cloud.
- **Revisão.** O diff mostra o que mudou. Dá para comentar um trecho; o comentário vira instrução do turno seguinte. Dá para aceitar ou reverter hunks e arquivos, escrever a mensagem e fazer commit, push e pull request.
- **Worktree** existe para dois agentes não pisarem no mesmo índice. A documentação trata Local como primeiro plano e Worktree como fundo, com handoff entre os dois.
- **Skills** empacotam instrução, recurso e script. Há automação agendada. A atualização de abril de 2026 acrescenta browser interno, uso do computador em segundo plano, abas de terminal e SSH para devbox.

O que importa para o Prumo: a tela em que se supervisiona uma alteração, não a tela em que se edita o arquivo. O gesto mais útil é o comentário no hunk. O que não cabe copiar cedo é a promessa de vários agentes em paralelo e o modo nuvem. Isso só existe porque a inferência é barata e remota.

Fontes: [Introducing the Codex app](https://openai.com/index/introducing-the-codex-app/), [Codex app features](https://developers.openai.com/codex/app/features), [Worktrees](https://developers.openai.com/codex/app/worktrees), [Codex for almost everything](https://openai.com/index/codex-for-almost-everything/).

## Claude Code

Agente da Anthropic. A forma original é um TUI de terminal (React/Ink): a conversa é a interface, e as ferramentas aparecem no transcript. Também existe em extensão de IDE, desktop e web.

O que o produto trata como centro:

- **Loop agente.** O modelo lê, busca, edita e roda o shell em vários passos, com recuperação no meio do caminho.
- **Permissão.** Cada escrita e cada comando pode pedir confirmação. Há modos, e hooks conseguem bloquear um passo. A confiança é uma política, configurável, mais do que uma jaula de sistema operacional.
- **Instrução do projeto.** `CLAUDE.md` (e regras em camadas) entra no contexto. Memória de longo prazo fica em arquivos markdown.
- **Extensão.** Skills (`SKILL.md`), hooks em eventos do ciclo, MCP, plugins e subagentes. Comandos custom viraram skills.
- **Projetos com threads** (setembro de 2026). Um coordenador reparte o trabalho em threads; cada thread ainda pode abrir subagentes. A pessoa acompanha o chat do projeto ou entra numa thread.

O que importa para o Prumo: ferramenta pequena e nomeada, permissão antes de escrever e antes de executar, e um arquivo de instrução versionado junto do código. O transcript contínuo, como tela principal, pede um modelo que se corrige sozinho por muitos passos. Esse é o ponto em que modelo local mais se perde.

## Grok Build

TUI de terminal da SpaceXAI (`grok`). O guia local descreve duas regiões: o scrollback (pedidos, respostas, ferramentas, edições) e o prompt embaixo. `Tab` alterna o foco. `@` anexa arquivo ou intervalo de linhas. Permissão é o padrão; aprovação permanente existe à parte.

O que o guia mostra como peças de primeira classe:

- **Modelo padrão** hospedado pela SpaceXAI (`grok-4.5` no guia). Troca por `/model` ou pelo seletor.
- **Modelo custom.** Três protocolos: Chat Completions, Responses e Messages. Um endpoint próprio entra por configuração, com headers extras. Ou seja, o produto já prevê outro backend, embora a experiência seja desenhada em volta do modelo da casa.
- **Modo plano.** Exploração só de leitura. O único arquivo editável é o plano. A implementação espera aprovação.
- **Agente ACP.** Servidor de longa duração para IDE e automação, separado do TUI.
- **Demais superfícies do guia:** skills, plugins, MCP, hooks, regras de projeto, memória em markdown, sandbox, sessões, modo headless, subagentes, workflows e tarefas em fundo.

O que importa para o Prumo: o modo plano como porta antes de código ambíguo, e a separação entre “qual modelo” e “qual tela”. O scrollback denso é um bom registro do que a ferramenta fez; no Prumo ele fica recolhível, porque a peça em revisão precisa de mais área do que o log.

Fonte: `~/.grok/docs/user-guide/`, em especial getting started, custom models, plan mode e agent mode. Lido nesta máquina em 2026-09-22.

## Campo local

Ollama é servidor de modelo na própria máquina, com API nativa (`/api/chat`) e compatível com Chat Completions em `/v1`. Modelos com a marca `tools` conseguem chamar ferramenta. Sem essa marca, o agente descreve a edição em texto e nada acontece no disco.

A restrição que os guias de 2026 repetem:

- Abaixo de cerca de 24 GiB de VRAM, a janela padrão fica em 4096 tokens. Entre 24 e 48 GiB, sobe para 32768. O modelo pode anunciar 128k ou 256k; o servidor não usa esse número sozinho.
- O estouro é silencioso. O pedido segue, o começo do contexto some, e a resposta continua plausível.
- Um agente estoura 4096 antes de trabalhar: prompt de sistema, definição das ferramentas e o primeiro arquivo já passam disso. OpenCode e Aider pedem, na prática, 16k no mínimo e algo perto de 32k para trabalho sério.
- Harness mais pesado pede mais janela. Aider, mais leve e apoiado em diff e git, aguenta janela menor. OpenCode, TUI agente completo, quer mais.

Quem já ocupa esse lugar: Aider (par em terminal, diff e commit) e OpenCode (TUI agente, vários provedores, inclusive Ollama). Os dois são transcripts ou sessões de par. Nenhum dos dois é uma bancada no desenho do Codex, com a janela real escrita na barra de status.

## Leitura cruzada

| | Codex app | Claude Code | Grok Build | Uso local típico |
| --- | --- | --- | --- | --- |
| Forma | Janela, três colunas | TUI de transcript; também IDE e desktop | TUI de scrollback + prompt | TUI ou par no terminal |
| Unidade | Thread por tarefa, vários ao mesmo tempo | Sessão, e agora projeto com threads | Sessão no diretório | Sessão |
| Onde está o código | Diff, terminal, prévia; a IDE fica ao lado | No transcript e no disco | No scrollback e no disco | Diff (Aider) ou transcript (OpenCode) |
| Correção humana | Comentário no hunk | Próxima mensagem no fio | Próxima mensagem no fio | Próxima mensagem |
| Confiança | Sandbox, modos Local/Worktree/Cloud, permissão | Permissão, hooks, modos | Permissão, sandbox, regras | Fraca ou ausente |
| Modelo | Família da OpenAI | Família da Anthropic | SpaceXAI, com endpoint custom | Ollama e compatíveis |
| Premissa física | Inferência remota, vários trabalhadores | Um agente forte, contexto longo | Um agente forte, orquestração (plano, subagente, workflow) | Um trabalhador, janela curta, estouro mudo |

Os três produtos de fronteira otimizam supervisão de autonomia. O hardware local otimiza outra coisa: uma alteração pequena, visível, que cabe na janela e que tem um comando de verificação combinado antes de começar.

## O que a pesquisa pede

1. Copiar o desenho do Codex app: três colunas, thread como tarefa, diff com comentário, composer com modelo e permissão.
2. Copiar do Claude Code a permissão antes de escrever e de executar, e um arquivo de instrução no repositório.
3. Copiar do Grok Build o modo plano só de leitura quando a tarefa ainda tem escolha de abordagem.
4. Tratar `num_ctx` como dado de produto, medido e mostrado, nunca como detalhe de configuração escondido.
5. Começar com um provedor, Ollama, atrás de uma porta estreita. Chat Completions, Responses e Messages, como o Grok já separa, são protocolos futuros nessa mesma porta.
6. Uma tarefa em curso. Fila sim. Paralelismo de agentes fica para quando existir mais de um trabalhador de verdade.
