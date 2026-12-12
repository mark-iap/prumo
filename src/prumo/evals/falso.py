from __future__ import annotations

from prumo.provedores.base import Evento, Modelo, Pedido


class ProvedorDeterministico:
    """Provedor falso. Aplica a solução da tarefa, sem rede e sem modelo."""

    id = "falso"
    nome = "Falso"

    def __init__(self, tarefas) -> None:
        self.pedidos: list[Pedido] = []
        self._por_intencao = {tarefa.intencao: tarefa for tarefa in tarefas}

    def listar_modelos(self) -> list[Modelo]:
        return [Modelo("falso", "falso", True, 8192, True)]

    def limite_contexto(self, modelo: str, janela: int) -> int:
        return janela

    def disponivel(self) -> bool:
        return True

    def erro(self) -> str:
        return ""

    def conversar(self, pedido: Pedido):
        self.pedidos.append(pedido)
        if any(mensagem.get("role") == "tool" for mensagem in pedido.mensagens):
            yield Evento(tipo="texto", texto="Pronto.")
            yield Evento(tipo="fim", tokens_prompt=8)
            return
        intencao = ""
        for mensagem in pedido.mensagens:
            if mensagem.get("role") == "user":
                intencao = mensagem.get("content") or ""
        tarefa = self._por_intencao.get(intencao)
        if tarefa is None:
            yield Evento(tipo="texto", texto="Não reconheci a tarefa.")
            yield Evento(tipo="fim", tokens_prompt=4)
            return
        if tarefa.resposta and not tarefa.solucao:
            yield Evento(tipo="texto", texto=tarefa.resposta)
            yield Evento(tipo="fim", tokens_prompt=6)
            return
        for indice, (caminho, conteudo) in enumerate(tarefa.solucao.items()):
            yield Evento(
                tipo="chamada_ferramenta",
                nome="escrever_arquivo",
                argumentos={"caminho": caminho, "conteudo": conteudo},
                id_chamada=str(indice),
            )
        yield Evento(tipo="fim", tokens_prompt=10)
