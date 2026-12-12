from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from prumo import __version__
from prumo.contexto import partes_presos
from prumo.difftexto import do_repositorio, diff_sombras, encerrar_processo, preparar, ramo
from prumo.erros import ErroBancada, ProvedorErro
from prumo.produto import FRASE, sugerir_verificacao
from prumo.provedores import criar
from prumo.tarefas import Estado, Projeto, Tarefa, carregar, novo_id, salvar, titulo_de


class Bancada:
    def __init__(self, pasta_dados: Path | None = None, provedor=None) -> None:
        self.pasta = Path(pasta_dados) if pasta_dados else Path.home() / ".prumo"
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.provedor = provedor if provedor is not None else criar(_identificador_provedor(), self.pasta)
        self.estado: Estado = carregar(self.pasta)
        self._lock = threading.RLock()
        self._ocupado = False
        self._perm = threading.Event()
        self._decisao = (False, False)
        self._cache_diff: dict = {}
        self._recuperar_turnos()

    def painel(self, arvore: bool = False) -> dict:
        self._garantir_modelo()
        with self._lock:
            modelo = self.estado.modelo
            janela = self.estado.janela
        efetiva = self.provedor.limite_contexto(modelo, janela) if modelo else janela
        with self._lock:
            corpo = self._snapshot(efetiva)
            selecionada = corpo["selecionada"]
        diff = {"trechos": [], "truncado": False, "vazio": True, "arquivos": []}
        if selecionada:
            try:
                pronto = self._diff_pronto(selecionada, arvore)
                diff = {
                    "trechos": [
                        {
                            "id": trecho.id,
                            "arquivo": trecho.arquivo,
                            "cabecalho": trecho.cabecalho,
                            "texto": trecho.texto,
                        }
                        for trecho in pronto.trechos
                    ],
                    "truncado": pronto.truncado,
                    "vazio": not pronto.texto.strip(),
                    "arquivos": list(pronto.arquivos),
                }
            except ErroBancada as exc:
                diff["erro"] = exc.mensagem
        corpo["diff"] = diff
        return corpo

    def adicionar_projeto(self, caminho: str) -> dict:
        bruto = (caminho or "").strip().strip('"')
        if not bruto:
            raise ErroBancada("Informe a pasta do repositório.")
        pasta = Path(bruto).expanduser()
        try:
            resolvido = pasta.resolve()
        except OSError as exc:
            raise ErroBancada(f"Pasta inválida: {exc}") from exc
        if not resolvido.is_dir():
            raise ErroBancada("Essa pasta não existe.")
        with self._lock:
            for projeto in self.estado.projetos:
                if Path(projeto.caminho) == resolvido:
                    self.estado.ativo = projeto.id
                    self._focar_projeto(projeto.id)
                    self._salvar_sem_lock()
                    break
            else:
                projeto = Projeto(id=novo_id(), nome=resolvido.name or str(resolvido), caminho=str(resolvido))
                self.estado.projetos.append(projeto)
                self.estado.ativo = projeto.id
                self.estado.selecionada = None
                self._salvar_sem_lock()
        return self.painel()

    def ativar_projeto(self, projeto_id: str) -> dict:
        with self._lock:
            self._projeto(projeto_id)
            self.estado.ativo = projeto_id
            self._focar_projeto(projeto_id)
            self._salvar_sem_lock()
        return self.painel()

    def remover_projeto(self, projeto_id: str) -> dict:
        with self._lock:
            if self._ocupado and any(t.projeto_id == projeto_id and t.estado == "em_curso" for t in self.estado.tarefas):
                raise ErroBancada("Essa tarefa ainda está em curso.", 409)
            self.estado.projetos = [p for p in self.estado.projetos if p.id != projeto_id]
            self.estado.tarefas = [t for t in self.estado.tarefas if t.projeto_id != projeto_id]
            if self.estado.ativo == projeto_id:
                self.estado.ativo = self.estado.projetos[-1].id if self.estado.projetos else None
            self._focar_projeto(self.estado.ativo)
            self._salvar_sem_lock()
        return self.painel()

    def ajustar(self, modelo: str | None = None, janela: int | None = None, endereco: str | None = None) -> dict:
        if endereco is not None:
            definir = getattr(self.provedor, "definir_endereco", None)
            if definir is None:
                raise ErroBancada("Este provedor não tem endereço configurável.")
            try:
                definir(endereco)
            except ProvedorErro as exc:
                raise ErroBancada(exc.mensagem) from exc
        with self._lock:
            if modelo is not None:
                self.estado.modelo = modelo.strip()
            if janela is not None:
                try:
                    valor = int(janela)
                except (TypeError, ValueError) as exc:
                    raise ErroBancada("A janela precisa ser um número.") from exc
                if valor < 512:
                    raise ErroBancada("A janela mínima é 512 tokens.")
                self.estado.janela = valor
            self._salvar_sem_lock()
        return self.painel()

    def criar_tarefa(self, intencao: str, verificacao: str, modo_plano: bool, iniciar: bool) -> dict:
        texto = (intencao or "").strip()
        if not texto:
            raise ErroBancada("Escreva a intenção da tarefa.")
        with self._lock:
            if not self.estado.ativo:
                raise ErroBancada("Abra um repositório antes.")
            if iniciar and self._ocupado:
                raise ErroBancada("Já existe uma tarefa em curso.", 409)
            tarefa = Tarefa(
                id=novo_id(),
                projeto_id=self.estado.ativo,
                intencao=texto,
                verificacao=(verificacao or "").strip(),
                modo_plano=bool(modo_plano),
                janela=self.estado.janela,
            )
            self.estado.tarefas.append(tarefa)
            self.estado.selecionada = tarefa.id
            self._salvar_sem_lock()
            identificador = tarefa.id
        if iniciar:
            self.iniciar_turno(identificador, texto)
        return self.painel()

    def selecionar(self, tarefa_id: str) -> dict:
        with self._lock:
            tarefa = self._tarefa(tarefa_id)
            self.estado.ativo = tarefa.projeto_id
            self.estado.selecionada = tarefa.id
            self._salvar_sem_lock()
        return self.painel()

    def enviar(self, tarefa_id: str, texto: str) -> dict:
        mensagem = (texto or "").strip()
        with self._lock:
            tarefa = self._tarefa(tarefa_id)
            if not mensagem:
                if tarefa.mensagens:
                    raise ErroBancada("Escreva a mensagem.")
                mensagem = tarefa.intencao
        self.iniciar_turno(tarefa_id, mensagem)
        return self.painel()

    def comentar(self, tarefa_id: str, trecho_id: str, texto: str, arvore: bool) -> dict:
        pedido = (texto or "").strip()
        if not pedido:
            raise ErroBancada("Escreva o comentário.")
        pronto = self._diff_pronto(tarefa_id, arvore)
        trecho = next((item for item in pronto.trechos if item.id == trecho_id), None)
        if trecho is None:
            raise ErroBancada("Esse trecho do diff não está mais na árvore.")
        mensagem = (
            f"Comentário no diff de `{trecho.arquivo}`, trecho:\n"
            f"```\n{trecho.texto.rstrip()}\n```\n"
            f"Pedido: {pedido}"
        )
        self.iniciar_turno(tarefa_id, mensagem)
        return self.painel()

    def permitir(self, tarefa_id: str, permitir: bool, nesta_tarefa: bool) -> dict:
        with self._lock:
            tarefa = self._tarefa(tarefa_id)
            if not tarefa.pendente:
                raise ErroBancada("Não há ação aguardando permissão.", 409)
            self._decisao = (bool(permitir), bool(permitir and nesta_tarefa))
            self._perm.set()
        return self.painel()

    def definir_permissoes(self, tarefa_id: str, escrita: str, comando: str) -> dict:
        if escrita not in {"perguntar", "tarefa"} or comando not in {"perguntar", "tarefa"}:
            raise ErroBancada("Permissão inválida.")
        with self._lock:
            tarefa = self._tarefa(tarefa_id)
            tarefa.permissao_escrita = escrita
            tarefa.permissao_comando = comando
            self._salvar_sem_lock()
        return self.painel()

    def aprovar_plano(self, tarefa_id: str) -> dict:
        with self._lock:
            if self._ocupado:
                raise ErroBancada("Já existe uma tarefa em curso.", 409)
            tarefa = self._tarefa(tarefa_id)
            if not tarefa.modo_plano:
                raise ErroBancada("Esta tarefa não está em modo plano.")
        self._checar_modelo()
        with self._lock:
            if self._ocupado:
                raise ErroBancada("Já existe uma tarefa em curso.", 409)
            tarefa = self._tarefa(tarefa_id)
            tarefa.modo_plano = False
            self._salvar_sem_lock()
        try:
            self.iniciar_turno(tarefa_id, "Plano aprovado. Implemente só o que está no plano.")
        except Exception:
            with self._lock:
                self._tarefa(tarefa_id).modo_plano = True
                self._salvar_sem_lock()
            raise
        return self.painel()

    def conferir(self, tarefa_id: str) -> dict:
        with self._lock:
            if self._ocupado:
                raise ErroBancada("Há uma tarefa em curso.", 409)
            tarefa = self._tarefa(tarefa_id)
            if tarefa.modo_plano:
                raise ErroBancada("Aprove o plano antes de conferir.")
            if tarefa.estado == "descartada":
                raise ErroBancada("Tarefa descartada.")
            comando = tarefa.verificacao.strip()
            if not comando:
                raise ErroBancada("Declare o comando de verificação na tarefa.")
            raiz = self._raiz(tarefa)
            tocados = list(tarefa.arquivos_tocados)
        codigo, saida = encerrar_processo(comando, raiz, 180)
        if tocados:
            texto_diff = self._diff_pronto(tarefa_id, False).texto
        else:
            texto_diff = ""
        with self._lock:
            tarefa = self._tarefa(tarefa_id)
            tarefa.teste = {
                "comando": comando,
                "codigo": codigo,
                "saida": saida[-8000:],
                "ok": codigo == 0,
            }
            if codigo == 0 and texto_diff.strip():
                tarefa.estado = "conferida"
                tarefa.aviso_contexto = ""
            else:
                if tarefa.estado != "descartada":
                    tarefa.estado = "aguardando_revisao"
                if codigo != 0:
                    tarefa.aviso_contexto = "A verificação falhou. A tarefa continua em revisão."
                else:
                    tarefa.aviso_contexto = "Não há diff desta tarefa para conferir. Ela continua em revisão."
            self._salvar_sem_lock()
        return self.painel()

    def descartar(self, tarefa_id: str) -> dict:
        with self._lock:
            tarefa = self._tarefa(tarefa_id)
            tarefa.estado = "descartada"
            tarefa.pendente = None
            self._perm.set()
            self._salvar_sem_lock()
        return self.painel()

    def iniciar_turno(self, tarefa_id: str, texto: str) -> None:
        with self._lock:
            if self._ocupado:
                raise ErroBancada("Já existe uma tarefa em curso.", 409)
            tarefa = self._tarefa(tarefa_id)
            if tarefa.estado == "descartada":
                raise ErroBancada("Tarefa descartada.")
            self._ocupado = True
            self.estado.selecionada = tarefa.id
        try:
            self._checar_modelo()
        except Exception:
            with self._lock:
                self._ocupado = False
            raise
        from prumo.agente import executar_turno

        threading.Thread(
            target=executar_turno,
            args=(self, tarefa_id, texto),
            name="prumo-turno",
            daemon=True,
        ).start()

    def _checar_modelo(self) -> None:
        if not self.provedor.disponivel():
            if getattr(self.provedor, "id", "ollama") == "ollama":
                raise ErroBancada("Ollama indisponível.", 503)
            detalhe = self.provedor.erro() if hasattr(self.provedor, "erro") else ""
            raise ErroBancada(detalhe or "O provedor está indisponível.", 503)
        modelo = (self.estado.modelo or "").strip()
        if not modelo:
            raise ErroBancada("Escolha um modelo em Ajustes.")
        achado = next((item for item in self.provedor.listar_modelos() if item.id == modelo), None)
        if achado is None:
            if getattr(self.provedor, "id", "ollama") == "ollama":
                raise ErroBancada("O modelo escolhido não está no Ollama.")
            raise ErroBancada("O modelo escolhido não está neste provedor.")
        if achado.ferramentas_confirmadas and not achado.aceita_ferramentas:
            raise ErroBancada("Esse modelo não chama ferramentas. Escolha outro em Ajustes.")

    def _garantir_modelo(self) -> None:
        with self._lock:
            if self.estado.modelo:
                return
        for item in self.provedor.listar_modelos():
            if item.aceita_ferramentas:
                with self._lock:
                    if not self.estado.modelo:
                        self.estado.modelo = item.id
                        self._salvar_sem_lock()
                return

    def _snapshot(self, janela_efetiva: int) -> dict:
        ativo = self._projeto_ativo()
        raiz = Path(ativo.caminho) if ativo else None
        presos = []
        nome_ramo = ""
        sugestao = ""
        if raiz and raiz.is_dir():
            presos = [{"nome": parte.nome, "tokens": parte.tokens} for parte in partes_presos(raiz)]
            nome_ramo = ramo(raiz)
            sugestao = sugerir_verificacao(raiz)
        tarefas = [self._resumo(tarefa) for tarefa in self.estado.tarefas if ativo and tarefa.projeto_id == ativo.id]
        selecionada = None
        if self.estado.selecionada:
            atual = next((tarefa for tarefa in self.estado.tarefas if tarefa.id == self.estado.selecionada), None)
            if atual and ativo and atual.projeto_id == ativo.id:
                selecionada = self._completa(atual)
        endereco = self.provedor.endereco() if hasattr(self.provedor, "endereco") else ""
        erro = self.provedor.erro() if hasattr(self.provedor, "erro") else ""
        return {
            "provedor": {"id": self.provedor.id, "nome": self.provedor.nome, "endereco": endereco, "erro": erro},
            "disponivel": self.provedor.disponivel(),
            "modelos": [
                {
                    "id": modelo.id,
                    "nome": modelo.nome,
                    "aceita_ferramentas": modelo.aceita_ferramentas,
                    "contexto_anunciado": modelo.contexto_anunciado,
                    "ferramentas_confirmadas": modelo.ferramentas_confirmadas,
                }
                for modelo in self.provedor.listar_modelos()
            ],
            "ajustes": {"modelo": self.estado.modelo, "janela": self.estado.janela, "janela_efetiva": janela_efetiva},
            "projetos": [
                {"id": projeto.id, "nome": projeto.nome, "caminho": projeto.caminho, "ativo": projeto.id == self.estado.ativo}
                for projeto in self.estado.projetos
            ],
            "ativo": self.estado.ativo,
            "ramo": nome_ramo,
            "sugestao": sugestao,
            "produto": {"nome": "Prumo", "versao": __version__, "frase": FRASE},
            "presos": presos,
            "tarefas": tarefas,
            "selecionada": selecionada["id"] if selecionada else None,
            "tarefa": selecionada,
            "ocupado": self._ocupado,
        }

    def _resumo(self, tarefa: Tarefa) -> dict:
        teste = None
        if tarefa.teste:
            teste = {"ok": bool(tarefa.teste.get("ok")), "codigo": tarefa.teste.get("codigo"), "comando": tarefa.teste.get("comando")}
        return {
            "id": tarefa.id,
            "titulo": titulo_de(tarefa.intencao),
            "estado": tarefa.estado,
            "modo_plano": tarefa.modo_plano,
            "verificacao": tarefa.verificacao,
            "teste": teste,
        }

    def _completa(self, tarefa: Tarefa) -> dict:
        corpo = self._resumo(tarefa)
        corpo.update(
            {
                "intencao": tarefa.intencao,
                "plano": tarefa.plano,
                "mensagens": [_mensagem_ui(item) for item in tarefa.mensagens],
                "parcial": tarefa.parcial,
                "parcial_raciocinio": tarefa.parcial_raciocinio,
                "pendente": _pendente_ui(tarefa.pendente),
                "permissao_escrita": tarefa.permissao_escrita,
                "permissao_comando": tarefa.permissao_comando,
                "arquivos_tocados": list(tarefa.arquivos_tocados),
                "aviso_contexto": tarefa.aviso_contexto,
                "ocupacao_estimada": tarefa.ocupacao_estimada,
                "ocupacao_medida": tarefa.ocupacao_medida,
                "janela": tarefa.janela,
                "teste_saida": (tarefa.teste or {}).get("saida", ""),
            }
        )
        return corpo

    def _diff_pronto(self, tarefa_id: str, arvore: bool):
        with self._lock:
            tarefa = self._tarefa(tarefa_id)
            raiz = self._raiz(tarefa)
            tocados = tuple(tarefa.arquivos_tocados)
        somente = None if arvore or not tocados else set(tocados)
        chave = (tarefa_id, arvore, tocados)
        cache = self._cache_diff.get(chave)
        if cache and time.monotonic() - cache[0] < 0.8:
            return cache[1]
        if (raiz / ".git").exists():
            texto = do_repositorio(raiz, somente)
        else:
            texto = diff_sombras(self.pasta / "sombras", tarefa_id, raiz, somente)
        pronto = preparar(texto)
        self._cache_diff[chave] = (time.monotonic(), pronto)
        return pronto

    def _invalidar_diff(self, tarefa_id: str) -> None:
        self._cache_diff = {chave: valor for chave, valor in self._cache_diff.items() if chave[0] != tarefa_id}

    def _focar_projeto(self, projeto_id: str | None) -> None:
        if not projeto_id:
            self.estado.selecionada = None
            return
        for tarefa in reversed(self.estado.tarefas):
            if tarefa.projeto_id == projeto_id and tarefa.estado != "descartada":
                self.estado.selecionada = tarefa.id
                return
        self.estado.selecionada = None

    def _recuperar_turnos(self) -> None:
        mudou = False
        for tarefa in self.estado.tarefas:
            if tarefa.estado == "em_curso":
                tarefa.estado = "aguardando_revisao"
                tarefa.pendente = None
                tarefa.parcial = ""
                tarefa.parcial_raciocinio = ""
                mudou = True
        if mudou:
            self._salvar_sem_lock()

    def _salvar_sem_lock(self) -> None:
        salvar(self.pasta, self.estado)

    def _tarefa(self, tarefa_id: str) -> Tarefa:
        for tarefa in self.estado.tarefas:
            if tarefa.id == tarefa_id:
                return tarefa
        raise ErroBancada("Tarefa não encontrada.", 404)

    def _projeto(self, projeto_id: str) -> Projeto:
        for projeto in self.estado.projetos:
            if projeto.id == projeto_id:
                return projeto
        raise ErroBancada("Repositório não encontrado.", 404)

    def _projeto_ativo(self) -> Projeto | None:
        if not self.estado.ativo:
            return None
        return next((projeto for projeto in self.estado.projetos if projeto.id == self.estado.ativo), None)

    def _raiz(self, tarefa: Tarefa) -> Path:
        projeto = self._projeto(tarefa.projeto_id)
        caminho = Path(projeto.caminho)
        if not caminho.is_dir():
            raise ErroBancada("O repositório não está mais nessa pasta.")
        return caminho


def _identificador_provedor() -> str:
    return os.environ.get("PRUMO_PROVEDOR", "ollama").strip().lower() or "ollama"


def _corta(valor, limite: int = 1500) -> str:
    texto = valor if isinstance(valor, str) else ""
    if len(texto) <= limite:
        return texto
    return texto[:limite] + "\n…"


def _pendente_ui(pendente: dict | None) -> dict | None:
    if not pendente:
        return None
    argumentos = dict(pendente.get("argumentos") or {})
    if "conteudo" in argumentos:
        argumentos["conteudo"] = _corta(argumentos.get("conteudo"))
    return {"id": pendente.get("id"), "nome": pendente.get("nome"), "argumentos": argumentos}


def _mensagem_ui(mensagem: dict) -> dict:
    copia = {"role": mensagem.get("role") or "user", "content": _corta(mensagem.get("content") or "", 8000)}
    if mensagem.get("tool_name"):
        copia["tool_name"] = mensagem["tool_name"]
    if mensagem.get("raciocinio"):
        copia["raciocinio"] = _corta(mensagem.get("raciocinio") or "", 4000)
    chamadas = []
    for chamada in mensagem.get("tool_calls") or []:
        funcao = chamada.get("function") or {}
        argumentos = funcao.get("arguments") or {}
        if isinstance(argumentos, dict) and "conteudo" in argumentos:
            argumentos = dict(argumentos)
            argumentos["conteudo"] = _corta(argumentos["conteudo"])
        chamadas.append({"nome": funcao.get("name") or "", "argumentos": argumentos})
    if chamadas:
        copia["tool_calls"] = chamadas
    return copia
