# Segurança

O Prumo escuta só nesta máquina. O modelo de ameaça está resumido no [README](README.md#seguranca).

## Como reportar

Abra um aviso privado em [Security Advisories](https://github.com/mark-iap/prumo/security/advisories/new).

Não publique o passo a passo de uma falha numa issue aberta, nem num pull request, enquanto ela não estiver corrigida. Um relatório útil diz o que acontece, em qual versão, e como repetir. Não precisa de um exploit pronto.

Se o aviso privado do GitHub não estiver disponível, abra uma issue só com o título do problema, sem o detalhe que permite repetir, e espere o contato.

## O que interessa

- Um site de fora falar com o servidor local.
- Ler ou gravar arquivo fora do repositório aberto, inclusive por atalho (symlink).
- Executar comando, ou gravar arquivo, sem a confirmação da pessoa.
- A chave `OPENAI_API_KEY` parar em arquivo, log ou mensagem de erro.

## O que fica de fora

- A pessoa leu o pedido e apertou Permitir. Depois disso o comando roda no shell da pasta. Isso é o desenho, não uma falha.
- O modelo em si (Ollama ou um servidor compatível com a OpenAI) e o que ele responde.
- A máquina já comprometida, ou alguém com a sessão da pessoa.
