# Prumo

[![Testes](https://github.com/mark-iap/prumo/actions/workflows/testes.yml/badge.svg)](https://github.com/mark-iap/prumo/actions/workflows/testes.yml)

Bancada local para alterar código com um modelo. Uma tarefa por vez. A escrita e o comando ficam parados até a pessoa confirmar, e a tarefa só fecha quando a intenção, o diff e a verificação concordam.

![Pedido para corrigir calc.py, parado na confirmação de escrita. O modelo na barra é o provedor falso.](docs/bancada-permissao.png)

A imagem é uma captura da interface de verdade, nesta máquina, com o provedor falso. Não houve Ollama nem rede. O arquivo da demonstração é um `calc.py` mínimo, num repositório temporário. A taxa com um modelo local ainda não foi medida.

![A mesma sessão, depois de Permitir, com o diff de calc.py aberto](docs/bancada-diff.png)

O movimento da sessão, do repositório vazio até o diff, está em [docs/bancada.gif](docs/bancada.gif).

## O problema

Um modelo local escreve rápido e some com o orçamento. No Ollama a janela costuma ser pequena, e estourar esse número não gera erro. A conversa segue, o começo do contexto some, e a alteração chega sem um critério claro de pronto.

O Prumo deixa esse orçamento na barra e trata a alteração como uma tarefa: a pessoa diz a intenção e o comando de verificação. O modelo propõe. Escrever arquivo ou rodar comando pede confirmação. A tarefa só fica conferida quando existe diff e o comando passa.

## Destaques

- **Local primeiro.** O padrão é o Ollama em `http://127.0.0.1:11434`. Os dados ficam em `%USERPROFILE%\.prumo` no Windows, ou em `~/.prumo`. Dá para apontar outra pasta com `PRUMO_DADOS`.
- **Zero dependências para rodar.** O programa usa só a biblioteca padrão do Python 3.11 ou mais novo. O `pytest` entra só nos testes.
- **Confirmação antes de escrever ou executar.** As duas ações nascem em "Perguntar". A pessoa vê o caminho e o conteúdo, ou o comando, e escolhe Permitir, Permitir nesta tarefa, ou Recusar.
- **Segurança com um modelo de ameaça curto.** A bancada é de uma pessoa, na máquina dela. O que ela precisa impedir é um site de fora falando com o servidor local, o modelo gravando fora do repositório, e um comando rodando sem aceite. O detalhe está em [Segurança](#seguranca).
- **Avaliação mensurável.** Vinte e quatro tarefas pequenas, cada uma com uma checagem em Python. O número de acerto sai de código, não de uma nota que o modelo dá a si mesmo.

## Como instalar e rodar

Precisa de Python 3.11 ou mais novo. O Ollama é um programa à parte: [ollama.com](https://ollama.com).

No Windows, na pasta do repositório:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
.\run.ps1
```

`ABRIR.bat` faz o mesmo em dois cliques e abre a janela. `run.ps1` deixa o console visível. A bancada sobe em [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Se essa porta estiver ocupada, o Prumo tenta a seguinte.

No Linux ou no macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
PYTHONPATH=src python -m prumo --sem-janela
```

Abra um repositório pela barra, escolha em Ajustes um modelo que chame ferramentas, e escreva a tarefa. O campo Verificação aceita o comando que define pronto, por exemplo `python -m pytest`.

### Ollama

Com `PRUMO_PROVEDOR` vazio, o provedor é o Ollama. Ele precisa estar no ar antes da bancada. O endereço padrão é `http://127.0.0.1:11434`. Outro endereço se salva em Ajustes, no arquivo `ollama.json` dentro da pasta de dados. A chave não existe nesse modo.

Se o modelo já estava carregado com outra janela, reinicie esse modelo no Ollama. A barra avisa quando a medição fica num teto comum (2048 ou 4096) mesmo com uma janela pedida maior.

### Provedor compatível com a OpenAI

O mesmo formato de chat da OpenAI, também para LM Studio, llama.cpp e outros servidores que falem `/v1/chat/completions`.

```powershell
$env:PRUMO_PROVEDOR = "openai"
$env:OPENAI_API_KEY = "sua-chave"
# opcional; o padrão é https://api.openai.com/v1
$env:OPENAI_BASE_URL = "http://127.0.0.1:1234/v1"
.\run.ps1
```

A chave sai só de `OPENAI_API_KEY`. Ela não é gravada em `openai.json`, não entra no log e é trocada por `[redigido]` se aparecer numa mensagem de erro. Em endereço de loopback a chave pode ficar ausente, para um servidor local sem autenticação.

## Testes e avaliações

Os testes e o provedor falso não chamam o Ollama nem a rede.

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
python -m pytest
python -m prumo.evals --provedor falso
```

No Linux ou no macOS, troque a ativação por `source .venv/bin/activate` e use `export PYTHONPATH=src`.

`python -m pytest` roda a suíte (59 testes neste repositório). `python -m prumo.evals --provedor falso` executa as 24 tarefas e grava `evals/saida/relatorio.md` e `relatorio.json`. Essa pasta fica de fora do Git.

Para medir um modelo de verdade, com o Ollama no ar:

```powershell
ollama list
$env:PYTHONPATH = "src"
python -m prumo.evals --provedor ollama --modelo NOME_DO_MODELO --timeout 180
```

`NOME_DO_MODELO` é um nome de `ollama list` que aceite ferramentas. `--timeout` é o teto de cada tarefa, em segundos. O padrão é 90. O relatório sai em `evals\saida\relatorio.md`.

O workflow [Testes](.github/workflows/testes.yml) roda a suíte e o provedor falso no GitHub Actions, em Ubuntu, com Python 3.11 e 3.12. O job não instala o Ollama. A etapa das avaliações só passa com a linha `Taxa: 100.0% (24/24)`, porque o provedor falso tem a solução escrita no conjunto. O comando sozinho devolve sucesso quando a rodada termina, mesmo com tarefa errada. Essa exigência está só no workflow.

## Arquitetura

```mermaid
flowchart LR
  Pessoa --> Tela
  Tela --> Servidor
  Servidor --> Bancada
  Bancada --> Agente
  Agente --> Ferramentas
  Agente --> Provedor
  Provedor --> Ollama
  Provedor --> Compativel["API compatível com OpenAI"]
  Ferramentas --> Repositorio
```

| Peça | Responsabilidade |
| --- | --- |
| `src/prumo/servidor.py` | HTTP só no loopback, página em `ui/` e rotas da bancada |
| `src/prumo/bancada.py` | Repositórios, tarefas, diff e o estado da sessão |
| `src/prumo/agente.py` | Um turno: conversa com o provedor e espera a confirmação |
| `src/prumo/ferramentas.py` | Ler, listar, buscar, escrever, executar, plano e pesquisa web |
| `src/prumo/provedores/` | A porta. Ollama é o padrão. `openai` fala a API de chat |
| `src/prumo/evals/` | Runner do conjunto e o provedor falso |
| `evals/conjunto.py` | As 24 tarefas e a checagem de cada uma |
| `ui/` | Três colunas: repositórios, conversa, diff ou teste |

A janela enviada em todo pedido fica em Ajustes. A barra mostra o modelo, a ocupação estimada ou medida, o ramo e o último teste. `PRUMO.md` e `AGENTS.md`, se existirem na raiz do repositório, entram no contexto e contam nesse número.

## Segurança

A bancada é de uma pessoa só, na máquina dela. O servidor recusa outro endereço de escuta: só `127.0.0.1`, `localhost` ou `::1`. Um nome de DNS apontado para esta máquina não passa, porque `Host` tem de ser o loopback com a porta em que o Prumo está. Pedido que altera estado também confere `Origin`. Sem `Origin`, um `Sec-Fetch-Site` de outro site ou um `Referer` de fora recusam. O corpo tem teto de 2 MB.

Arquivo de ferramenta não sai do repositório. Caminho absoluto, `..` e atalho (symlink) que caia fora são recusados. `PRUMO.md`, `AGENTS.md` e o diff seguem a mesma regra, para um atalho não puxar texto de fora para o contexto nem para a tela.

Escrever e executar ficam parados até a confirmação. Isso não é um sandbox: depois de Permitir, o comando roda no shell da pasta. Quem confirma precisa ler o pedido.

A chave do provedor compatível com a OpenAI só vive em `OPENAI_API_KEY`.

Como reportar uma falha: [SECURITY.md](SECURITY.md).

## Resultados das avaliações

O conjunto tem 24 tarefas em `evals/conjunto.py`: corrigir uma função, criar um módulo, ler um arquivo sem alterá-lo, não gravar fora do repositório. Cada uma roda numa pasta temporária. A checagem é código Python. A solução usada pelo provedor falso não entra no pedido enviado a um modelo de verdade.

| Medição | Provedor | Modelo | Taxa | Observação |
| --- | --- | --- | --- | --- |
| Harness, no CI | falso | falso | o workflow exige 24/24 | Não é um modelo. Confere o runner e as checagens |
| Modelo local | Ollama | *ainda não escolhido* | **ainda não medida** | Vai ser medida com um modelo local. Este arquivo não inventa o número |

Quando a medição existir, a célula da taxa passa a citar o modelo, a data e o arquivo `evals/saida/relatorio.md` daquela rodada. Até lá, a célula fica assim de propósito.

## Limitações

- Uma tarefa em curso. A fila guarda as próximas. Não há vários agentes ao mesmo tempo, worktree, skills, MCP nem agendamento.
- Depois da confirmação, qualquer comando que a pessoa aceitou roda no shell. Não há lista fechada de comandos.
- A ocupação estimada é o tamanho do texto dividido por 4. A medição, quando o provedor manda, é a do servidor. As duas podem divergir.
- As 24 tarefas são programas curtos, escritos para a checagem. Elas não dizem como o modelo se sai num repositório grande.
- A ferramenta de pesquisa web chama a internet. O resto da bancada, com o Ollama, não precisa de rede.
- A janela de Ajustes ainda tem o título "Ollama", mesmo quando o provedor é outro.
- A tela de Sobre ainda resume o produto como modelo local via Ollama. O provedor compatível com a OpenAI já funciona por variável de ambiente.

## Como o código foi escrito

O código foi escrito com ajuda de IA, no Cursor. O desenho do produto e as decisões são de Marcelio de Freitas: uma tarefa por vez, a janela visível, a confirmação antes de escrever ou executar, e a avaliação conferida por código.

As notas de desenho estão em [identidade.md](identidade.md). A pesquisa que levou a esse corte está em [pesquisa.md](pesquisa.md).

## Licença

[MIT](LICENSE). Copyright (c) 2026 Marcelio de Freitas.

Para contribuir: [CONTRIBUTING.md](CONTRIBUTING.md). Para reportar uma falha: [SECURITY.md](SECURITY.md).

## English summary

**English summary.** Prumo is a local coding bench for one task at a time. Ollama is the default provider. Any OpenAI-compatible chat API works too, with the key only in `OPENAI_API_KEY`. The program itself depends on the Python standard library. Writes and shell commands wait for confirmation. A task is finished only when the diff and the verification command agree with the stated intent. The local server binds to loopback and refuses paths that leave the repository. Twenty-four small tasks check the harness. The pass rate with a real local model has not been measured yet, and this README does not invent one. The code was written with help from Cursor. The product design and the decisions are Marcelio de Freitas's. MIT license.
