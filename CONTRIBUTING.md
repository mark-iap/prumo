# Contribuir

O Prumo é um programa de uma pessoa, escrito para o portfólio. Correção pequena e melhoria com teste são bem-vindas.

## O que não muda sem conversa

- O programa em si usa só a biblioteca padrão do Python. O `pytest` fica em `requirements.txt` e não entra na bancada.
- Escrever arquivo e executar comando continuam pedindo confirmação.
- O servidor continua só no loopback.

## Antes de abrir um pull request

Python 3.11 ou mais novo. Na raiz do repositório:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export PYTHONPATH=src
python -m pytest
python -m prumo.evals --provedor falso
```

No Windows, o ambiente é `.venv\Scripts\Activate.ps1` e a variável é `$env:PYTHONPATH = "src"`.

Os dois comandos rodam sem Ollama e sem rede. O provedor falso não é um modelo: ele aplica a solução já escrita em `evals/conjunto.py` para o runner poder ser conferido.

Não commite `evals/saida/`, cache do pytest nem ambiente virtual. O `.gitignore` já cobre isso.

Texto que a pessoa vê na tela fica em português do Brasil.
