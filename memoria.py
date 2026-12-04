"""Memória em disco: conversa atual e banco de exercícios (pasta 'dados/').

Sem isso, tudo vive só na sessão do Streamlit e some ao recarregar a página.
A pasta pode ser trocada pela variável de ambiente TUTOR_DADOS (útil em testes).
"""

import json
import logging
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from tipos import Exercicio, Mensagem

log = logging.getLogger(__name__)

PASTA = Path(os.environ.get("TUTOR_DADOS") or Path(__file__).with_name("dados"))

SITUACOES = {
    "pendente": "📌 Pendente",
    "andamento": "⏳ Em andamento",
    "concluido": "✅ Concluído",
}


def caminho(nome: str) -> Path:
    """Arquivo dentro da pasta de dados (lida na hora, para os testes poderem trocá-la)."""
    return PASTA / nome


def ler_json(arquivo: Path, padrao: Any) -> Any:
    """Lê o JSON; se estiver corrompido, guarda uma cópia antes de devolver o padrão.

    Sem a cópia, o próximo salvamento sobrescreveria o arquivo e os dados se perderiam.
    """
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return padrao
    except (json.JSONDecodeError, UnicodeDecodeError):
        copia = arquivo.with_name(f"{arquivo.stem}.corrompido-{datetime.now():%Y%m%d-%H%M%S}{arquivo.suffix}")
        arquivo.replace(copia)
        log.error("Arquivo %s corrompido; cópia guardada em %s", arquivo.name, copia.name)
        return padrao


def gravar_json(arquivo: Path, dados: Any) -> None:
    """Grava num arquivo temporário e troca, para nunca deixar o JSON pela metade."""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    temporario.replace(arquivo)


# ---- Conversa -----------------------------------------------------------------
def carregar_historico() -> list[Mensagem]:
    return ler_json(caminho("historico.json"), [])


def salvar_historico(historico: list[Mensagem]) -> None:
    gravar_json(caminho("historico.json"), historico)


# ---- Banco de exercícios ----------------------------------------------------------
def carregar_exercicios() -> list[Exercicio]:
    return ler_json(caminho("exercicios.json"), [])


def salvar_exercicios(exercicios: list[Exercicio]) -> None:
    gravar_json(caminho("exercicios.json"), exercicios)


def novo_exercicio(enunciado: str, materia: str, origem: str, situacao: str) -> Exercicio:
    """origem: 'professor' (proposto pelo tutor) ou 'aluno' (enviado por você)."""
    return {
        "id": uuid.uuid4().hex[:10],
        "enunciado": enunciado.strip(),
        "materia": materia,
        "origem": origem,
        "situacao": situacao,
        "criado_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "estrelas": None,
    }


def buscar(exercicios: list[Exercicio], exercicio_id: str | None) -> Exercicio | None:
    return next((e for e in exercicios if e["id"] == exercicio_id), None)
