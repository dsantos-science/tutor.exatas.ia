"""Fixtures compartilhadas pelos testes."""

import pytest

import memoria


@pytest.fixture(autouse=True)
def pasta_dados(tmp_path, monkeypatch):
    """Todo teste grava numa pasta temporária: os dados reais do aluno nunca são tocados."""
    monkeypatch.setattr(memoria, "PASTA", tmp_path)
    return tmp_path


def fazer_estado(etapas=3, atual=1, concluido=False, **extra):
    """Estado de etapas válido, no formato que tutor._validar_estado produz."""
    nomes = [f"Etapa {i}" for i in range(1, etapas + 1)]
    estado = {
        "materia": "Matemática",
        "etapas": nomes,
        "movimentos": [],
        "etapa_atual": atual,
        "concluido": concluido,
        "conceitos_chave": [],
        "destaques": [],
        "conceitos": [],
        "revisar": [],
    }
    estado.update(extra)
    return estado


def resposta(estado, texto="Resposta do tutor", calculos=None, **extra):
    return {"role": "assistant", "content": texto, "calculos_latex": calculos or [], "estado": estado, **extra}


def pergunta(texto="Pergunta do aluno", **extra):
    return {"role": "user", "content": texto, **extra}
