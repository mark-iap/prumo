from __future__ import annotations

from prumo.contexto import (
    Avaliacao,
    Parte,
    avaliar,
    aviso_medicao,
    estimar_json,
    estimar_texto,
    explicar_recusa,
    ler_presos,
)
from prumo.difftexto import lembrar_original
from prumo.erros import ProvedorErro
from prumo.ferramentas import (
    BLOQUEADAS_NO_PLANO,
    PRECISA_PERMISSAO,
    caminho_interno,
    esquemas_para,
    executar_ferramenta,
)
from prumo.provedores.base import Evento, Pedido

MAX_RODADAS = 8

INSTRUCOES = """Você é o engenheiro do Prumo. Trabalha num único repositório.
A pessoa revisa o diff antes de aceitar a alteração. Faça a mudança mínima que cumpre a intenção.

- Leia o arquivo antes de reescrevê-lo com escrever_arquivo, enviando o conteúdo completo.
- Não crie arquivos além do que a intenção pede.
- Não execute comandos sem necessidade.
- Use web_search só quando a tarefa depender de documentação, de uma API atual ou da causa de um erro que o repositório não explica. Não pesquise em toda mensagem.
- Quando a alteração estiver pronta, pare. Resuma em até 8 linhas o que mudou.
- Responda em português do Brasil.
"""

MODO_PLANO = """Modo plano. Só leia o repositório, use web_search se a decisão depender de documentação ou de um fato atual, e chame atualizar_plano.
O plano cabe em uma página: abordagem, arquivos que serão tocados e riscos.
"""


def executar_turno(bancada, tarefa_id: str, texto: str) -> None:
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        tarefa.mensagens.append({"role": "user", "content": texto})
        tarefa.estado = "em_curso"
        tarefa.parcial = ""
        tarefa.parcial_raciocinio = ""
        tarefa.aviso_contexto = ""
        bancada._salvar_sem_lock()
    try:
        _rodar(bancada, tarefa_id)
    except Exception as exc:
        _dizer(bancada, tarefa_id, f"Falha interna: {exc}")
    finally:
        with bancada._lock:
            tarefa = bancada._tarefa(tarefa_id)
            tarefa.parcial = ""
            tarefa.parcial_raciocinio = ""
            tarefa.pendente = None
            if tarefa.estado == "em_curso":
                tarefa.estado = "aguardando_revisao"
            bancada._ocupado = False
            bancada._salvar_sem_lock()


def _rodar(bancada, tarefa_id: str) -> None:
    for _ in range(MAX_RODADAS):
        if _descartada(bancada, tarefa_id):
            return
        pedido, avaliacao, estimado = _montar(bancada, tarefa_id)
        with bancada._lock:
            tarefa = bancada._tarefa(tarefa_id)
            tarefa.ocupacao_estimada = estimado
            tarefa.janela = pedido.janela
        if not avaliacao.cabe:
            _dizer(bancada, tarefa_id, explicar_recusa(avaliacao))
            return
        texto: list[str] = []
        raciocinio: list[str] = []
        chamadas: list[Evento] = []
        medido: int | None = None
        try:
            for evento in bancada.provedor.conversar(pedido):
                if evento.tipo == "texto" and evento.texto:
                    texto.append(evento.texto)
                elif evento.tipo == "raciocinio" and evento.texto:
                    raciocinio.append(evento.texto)
                elif evento.tipo == "chamada_ferramenta":
                    chamadas.append(evento)
                elif evento.tipo == "fim":
                    medido = evento.tokens_prompt
                _parcial(bancada, tarefa_id, "".join(texto), "".join(raciocinio))
        except ProvedorErro as exc:
            _dizer(bancada, tarefa_id, exc.mensagem)
            return
        aviso = aviso_medicao(medido, estimado, pedido.janela)
        _fechar_assistente(bancada, tarefa_id, "".join(texto), "".join(raciocinio), chamadas, medido, aviso)
        if not chamadas:
            return
        for chamada in chamadas:
            if _descartada(bancada, tarefa_id):
                return
            resultado = _resolver(bancada, tarefa_id, chamada)
            _anexar_ferramenta(bancada, tarefa_id, chamada, resultado)
    _dizer(bancada, tarefa_id, "Parei depois de 8 rodadas de ferramentas. Revise o diff.")


def _montar(bancada, tarefa_id: str) -> tuple[Pedido, Avaliacao, int]:
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        raiz = bancada._raiz(tarefa)
        modelo = bancada.estado.modelo
        janela_pedida = bancada.estado.janela
        modo_plano = tarefa.modo_plano
        plano = tarefa.plano
        verificacao = tarefa.verificacao
        mensagens = [_para_provedor(item) for item in tarefa.mensagens]
    janela = bancada.provedor.limite_contexto(modelo, janela_pedida)
    presos = ler_presos(raiz)
    instrucoes = INSTRUCOES
    if modo_plano:
        instrucoes += "\n" + MODO_PLANO
    else:
        instrucoes += f"\nComando de verificação, conferido pela pessoa: {verificacao or 'não definido'}.\n"
    bloco_plano = ""
    if plano:
        chamada = "Plano atual:\n" if modo_plano else "Plano aprovado, implemente só isto:\n"
        bloco_plano = "\n" + chamada + plano
    bloco_presos = "\n\n".join(f"# {nome}\n{texto}" for nome, texto in presos)
    sistema = instrucoes + bloco_plano + (("\n\n" + bloco_presos) if bloco_presos else "")
    ferramentas = esquemas_para(modo_plano)
    partes = [Parte("instruções", estimar_texto(instrucoes))]
    if bloco_plano:
        partes.append(Parte("plano", estimar_texto(bloco_plano)))
    partes.extend(Parte(nome, estimar_texto(texto)) for nome, texto in presos)
    partes.append(Parte("ferramentas", estimar_json(ferramentas)))
    partes.append(Parte("mensagens", estimar_json(mensagens)))
    avaliacao = avaliar(partes, janela)
    pedido = Pedido(
        modelo=modelo,
        mensagens=[{"role": "system", "content": sistema}, *mensagens],
        ferramentas=ferramentas,
        janela=janela,
    )
    return pedido, avaliacao, avaliacao.usado


def _para_provedor(mensagem: dict) -> dict:
    publica = {"role": mensagem.get("role") or "user", "content": mensagem.get("content") or ""}
    if mensagem.get("tool_calls"):
        publica["tool_calls"] = mensagem["tool_calls"]
    if mensagem.get("tool_name"):
        publica["tool_name"] = mensagem["tool_name"]
    return publica


def _resolver(bancada, tarefa_id: str, chamada: Evento) -> str:
    nome = chamada.nome
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        modo_plano = tarefa.modo_plano
        if tarefa.estado == "descartada":
            return "ERRO: tarefa descartada."
        if modo_plano and nome in BLOQUEADAS_NO_PLANO:
            return "ERRO: modo plano. O único texto editável é o plano, via atualizar_plano."
        if nome == "atualizar_plano":
            tarefa.plano = str(chamada.argumentos.get("texto") or "")
            bancada._salvar_sem_lock()
            return "Plano atualizado."
        raiz = bancada._raiz(tarefa)
    if nome in PRECISA_PERMISSAO:
        recusa = _aguardar_permissao(bancada, tarefa_id, chamada)
        if recusa:
            return recusa
    if nome == "escrever_arquivo":
        if not str(chamada.argumentos.get("caminho") or "").strip():
            return "ERRO: caminho vazio."
        try:
            destino = caminho_interno(raiz, str(chamada.argumentos.get("caminho") or ""))
            relativo = destino.relative_to(raiz.resolve()).as_posix()
        except ValueError as exc:
            return f"ERRO: {exc}"
        with bancada._lock:
            tarefa = bancada._tarefa(tarefa_id)
            if relativo not in tarefa.arquivos_tocados:
                tarefa.arquivos_tocados.append(relativo)
            bancada._invalidar_diff(tarefa_id)
        if (raiz / ".git").exists():
            pass
        else:
            lembrar_original(bancada.pasta / "sombras", tarefa_id, raiz, relativo)
    return executar_ferramenta(nome, chamada.argumentos, raiz)


def _aguardar_permissao(bancada, tarefa_id: str, chamada: Evento) -> str | None:
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        if tarefa.estado == "descartada":
            return "ERRO: tarefa descartada."
        if _ja_permitido(tarefa, chamada.nome):
            return None
        tarefa.pendente = {
            "id": chamada.id_chamada,
            "nome": chamada.nome,
            "argumentos": chamada.argumentos,
        }
        bancada._decisao = (False, False)
        bancada._perm.clear()
    bancada._perm.wait()
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        tarefa.pendente = None
        if tarefa.estado == "descartada":
            return "ERRO: tarefa descartada."
        permitir, nesta = bancada._decisao
        if permitir and nesta:
            if chamada.nome == "escrever_arquivo":
                tarefa.permissao_escrita = "tarefa"
            elif chamada.nome == "executar":
                tarefa.permissao_comando = "tarefa"
            bancada._salvar_sem_lock()
        if not permitir:
            return "ERRO: a pessoa recusou esta ação."
        return None


def _ja_permitido(tarefa, nome: str) -> bool:
    if nome == "escrever_arquivo":
        return tarefa.permissao_escrita == "tarefa"
    if nome == "executar":
        return tarefa.permissao_comando == "tarefa"
    return True


def _fechar_assistente(bancada, tarefa_id, texto, raciocinio, chamadas, medido, aviso) -> None:
    if not texto and not chamadas and not raciocinio and not aviso:
        with bancada._lock:
            tarefa = bancada._tarefa(tarefa_id)
            tarefa.ocupacao_medida = medido
            tarefa.parcial = ""
            tarefa.parcial_raciocinio = ""
        return
    mensagem: dict = {"role": "assistant", "content": texto}
    if chamadas:
        mensagem["tool_calls"] = [
            {
                "id": chamada.id_chamada,
                "type": "function",
                "function": {"name": chamada.nome, "arguments": chamada.argumentos},
            }
            for chamada in chamadas
        ]
    if raciocinio:
        mensagem["raciocinio"] = raciocinio
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        if texto or chamadas or raciocinio:
            tarefa.mensagens.append(mensagem)
        tarefa.parcial = ""
        tarefa.parcial_raciocinio = ""
        tarefa.ocupacao_medida = medido
        if aviso:
            tarefa.aviso_contexto = aviso
        bancada._salvar_sem_lock()


def _anexar_ferramenta(bancada, tarefa_id, chamada: Evento, resultado: str) -> None:
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        tarefa.mensagens.append(
            {
                "role": "tool",
                "content": (resultado or "")[:6000],
                "tool_name": chamada.nome,
            }
        )
        bancada._salvar_sem_lock()


def _dizer(bancada, tarefa_id: str, texto: str) -> None:
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        tarefa.mensagens.append({"role": "assistant", "content": texto})
        tarefa.aviso_contexto = texto
        bancada._salvar_sem_lock()


def _parcial(bancada, tarefa_id: str, texto: str, raciocinio: str) -> None:
    with bancada._lock:
        tarefa = bancada._tarefa(tarefa_id)
        tarefa.parcial = texto
        tarefa.parcial_raciocinio = raciocinio


def _descartada(bancada, tarefa_id: str) -> bool:
    with bancada._lock:
        return bancada._tarefa(tarefa_id).estado == "descartada"
