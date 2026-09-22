from __future__ import annotations

import json
from dataclasses import MISSING, asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def novo_id() -> str:
    import uuid

    return uuid.uuid4().hex[:12]


def titulo_de(intencao: str) -> str:
    linha = (intencao or "").strip().splitlines()
    texto = linha[0] if linha else "Tarefa"
    return texto[:72]


@dataclass
class Projeto:
    id: str
    nome: str
    caminho: str


@dataclass
class Tarefa:
    id: str
    projeto_id: str
    intencao: str
    verificacao: str = ""
    modo_plano: bool = False
    plano: str = ""
    estado: str = "na_fila"
    mensagens: list = field(default_factory=list)
    permissao_escrita: str = "perguntar"
    permissao_comando: str = "perguntar"
    arquivos_tocados: list = field(default_factory=list)
    teste: dict | None = None
    ocupacao_estimada: int = 0
    ocupacao_medida: int | None = None
    janela: int = 0
    aviso_contexto: str = ""
    criada_em: str = ""
    parcial: str = ""
    parcial_raciocinio: str = ""
    pendente: dict | None = None

    def __post_init__(self) -> None:
        if not self.criada_em:
            self.criada_em = agora()


@dataclass
class Estado:
    projetos: list[Projeto] = field(default_factory=list)
    ativo: str | None = None
    modelo: str = ""
    janela: int = 8192
    selecionada: str | None = None
    tarefas: list[Tarefa] = field(default_factory=list)


def _preencher(cls, dados: dict):
    bruto = {}
    for campo in fields(cls):
        if campo.name in dados:
            bruto[campo.name] = dados[campo.name]
        elif campo.default_factory is not MISSING:
            bruto[campo.name] = campo.default_factory()
        elif campo.default is not MISSING:
            bruto[campo.name] = campo.default
    return cls(**bruto)


def carregar(pasta: Path) -> Estado:
    arquivo = pasta / "estado.json"
    try:
        cru = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Estado()
    if not isinstance(cru, dict):
        return Estado()
    try:
        projetos = [_preencher(Projeto, item) for item in cru.get("projetos") or [] if isinstance(item, dict)]
        tarefas = [_preencher(Tarefa, item) for item in cru.get("tarefas") or [] if isinstance(item, dict)]
        janela = int(cru.get("janela") or 8192)
    except (TypeError, ValueError):
        return Estado()
    return Estado(
        projetos=projetos,
        ativo=cru.get("ativo"),
        modelo=str(cru.get("modelo") or ""),
        janela=janela,
        selecionada=cru.get("selecionada"),
        tarefas=tarefas,
    )


def salvar(pasta: Path, estado: Estado) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    corpo = {
        "versao": 1,
        "projetos": [asdict(item) for item in estado.projetos],
        "ativo": estado.ativo,
        "modelo": estado.modelo,
        "janela": estado.janela,
        "selecionada": estado.selecionada,
        "tarefas": [asdict(item) for item in estado.tarefas],
    }
    destino = pasta / "estado.json"
    temporario = pasta / "estado.json.tmp"
    temporario.write_text(json.dumps(corpo, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(destino)
