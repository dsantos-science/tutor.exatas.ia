import pytest
from conftest import fazer_estado, pergunta, resposta

from aprendizado import (
    agrupar_problemas,
    aviso_de_progresso,
    dicas_usadas,
    encurtar,
    estrelas,
    problema_recem_concluido,
    problemas_da_sessao,
)

ERRO = {"sucesso": True, "equivalente": False}
ACERTO = {"sucesso": True, "equivalente": True}


def test_encurtar():
    assert encurtar("abc", 5) == "abc"
    assert encurtar("abcdefgh", 6) == "abc..."


@pytest.mark.parametrize(("dicas", "erros", "nota"), [(0, 0, 3), (1, 1, 2), (2, 1, 1)])
def test_estrelas(dicas, erros, nota):
    assert estrelas(dicas, erros) == nota


def test_agrupar_problemas_separa_por_plano_de_etapas_e_ignora_saudacoes():
    historico = [
        pergunta("oi"), resposta(None),  # saudação: sem estado
        pergunta("problema 1"), resposta(fazer_estado(etapas=3, atual=1)),
        pergunta("resposta"), resposta(fazer_estado(etapas=3, atual=2)),
        pergunta("problema 2"), resposta(fazer_estado(etapas=4, atual=1)),  # outro plano
    ]  # fmt: skip
    grupos = agrupar_problemas(historico)
    assert [len(g) for g in grupos] == [2, 1]


def test_pedido_do_me_teste_sempre_abre_problema_novo():
    estado = fazer_estado(etapas=3, atual=1)
    historico = [pergunta("p1"), resposta(estado), pergunta("teste", teste=True), resposta(estado)]
    assert len(agrupar_problemas(historico)) == 2


def test_estatisticas_contam_dicas_e_erros_na_etapa_certa():
    historico = [
        pergunta("problema"), resposta(fazer_estado(atual=1)),
        pergunta("dica", dica=1), resposta(fazer_estado(atual=1)),
        pergunta("errei"), resposta(fazer_estado(atual=1), calculos=[ERRO]),
        pergunta("acertei"), resposta(fazer_estado(atual=2), calculos=[ACERTO]),
        pergunta("fim"), resposta(fazer_estado(atual=3, concluido=True), calculos=[ACERTO]),
    ]  # fmt: skip
    (problema,) = problemas_da_sessao(historico)
    assert [(e["dicas"], e["erros"], e["acertos"]) for e in problema["por_etapa"]] == [(1, 1, 1), (0, 0, 1), (0, 0, 0)]
    assert problema["estrelas"] == 2
    assert problema["titulo"] == "problema"
    assert problema_recem_concluido(historico)["concluido"]


def test_dicas_usadas_zera_quando_a_etapa_muda():
    historico = [
        pergunta("problema"), resposta(fazer_estado(atual=1)),
        pergunta("dica", dica=1), resposta(fazer_estado(atual=1)),
        pergunta("dica", dica=2), resposta(fazer_estado(atual=1)),
    ]  # fmt: skip
    assert dicas_usadas(historico) == 2
    historico += [pergunta("acertei"), resposta(fazer_estado(atual=2))]
    assert dicas_usadas(historico) == 0


def test_aviso_de_progresso():
    anterior = fazer_estado(atual=1)
    assert aviso_de_progresso(anterior, fazer_estado(atual=2), pergunta()) == "✅ Etapa concluída! Muito bem!"
    assert "concluído" in aviso_de_progresso(anterior, fazer_estado(atual=3, concluido=True), pergunta())
    assert aviso_de_progresso(anterior, fazer_estado(atual=1), pergunta()) is None
    assert aviso_de_progresso(None, fazer_estado(), pergunta()) is None
