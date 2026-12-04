"""Contratos de dados do app: o formato das mensagens, do estado das etapas e dos exercícios.

São os mesmos dicionários gravados em 'dados/*.json'; os TypedDicts só documentam o formato
e deixam o mypy conferir o uso (em tempo de execução continuam sendo dicts comuns).
"""

from typing import Any, NotRequired, TypedDict


class ConceitoChave(TypedDict):
    nome: str
    formula: str  # LaTeX sem $, ou ""
    resumo: str


class Destaque(TypedDict):
    trecho: str  # copiado do enunciado
    tipo: str  # chave de leitura.TIPOS_DESTAQUE
    nota: str  # tradução curta para a matemática


class Estado(TypedDict):
    """Bloco de estado que o tutor devolve no fim de cada resposta (já validado)."""

    materia: str
    etapas: list[str]
    movimentos: list[str]
    etapa_atual: int
    concluido: bool
    conceitos_chave: list[ConceitoChave]
    destaques: list[Destaque]
    conceitos: list[str]
    revisar: list[str]


class MarcaTrilha(TypedDict):
    conceito: str  # id em trilha.POR_ID
    fase: str  # "aula" ou "questao"


class Mensagem(TypedDict):
    """Uma mensagem do histórico (o histórico alterna sempre usuário, assistente, ...)."""

    role: str  # "user" ou "assistant"
    content: str
    # --- só em mensagens do usuário ---
    exibir: NotRequired[str]  # texto amigável quando 'content' é uma instrução ao tutor
    dica: NotRequired[int]  # nível da dica pedida
    teste: NotRequired[bool]  # pedido do "Me teste"
    retomar_id: NotRequired[str]  # exercício do banco sendo retomado
    trilha: NotRequired[MarcaTrilha]
    # --- só em respostas do tutor ---
    calculos_latex: NotRequired[list[dict[str, Any]]]
    estado: NotRequired[Estado | None]
    exercicio_id: NotRequired[str]
    enunciado: NotRequired[str]


class Exercicio(TypedDict):
    id: str
    enunciado: str
    materia: str
    origem: str  # "professor" ou "aluno"
    situacao: str  # chave de memoria.SITUACOES
    criado_em: str
    estrelas: int | None


class ExercicioProposto(TypedDict):
    enunciado: str
    materia: str
