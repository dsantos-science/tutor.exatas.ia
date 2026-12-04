from conftest import fazer_estado, pergunta

import memoria
import trilha
from registro import registrar_resposta
from tutor import RespostaTutor


def responder(historico, msg, estado, proposto=None, calculos=None):
    return registrar_resposta(historico, msg, RespostaTutor("ok", calculos or [], estado, proposto))


def test_problema_do_aluno_vira_exercicio_e_conclui_com_estrelas():
    historico: list = []
    avisos = responder(historico, pergunta("Resolva x + 1 = 3"), fazer_estado(atual=1))
    assert avisos == []
    (exercicio,) = memoria.carregar_exercicios()
    assert (exercicio["origem"], exercicio["situacao"]) == ("aluno", "andamento")
    assert historico[-1]["exercicio_id"] == exercicio["id"]
    assert historico[-1]["enunciado"] == "Resolva x + 1 = 3"

    responder(historico, pergunta("x = 2"), fazer_estado(atual=2))
    avisos = responder(historico, pergunta("confere"), fazer_estado(atual=3, concluido=True))
    assert "🎉 Problema concluído! Veja seu resumo." in avisos

    (exercicio,) = memoria.carregar_exercicios()
    assert exercicio["situacao"] == "concluido"
    assert exercicio["estrelas"] == 3
    assert memoria.carregar_historico() == historico  # gravado em disco


def test_me_teste_grava_o_enunciado_proposto_pelo_professor():
    historico: list = []
    proposto = {"enunciado": "Quanto é 7 x 8?", "materia": "Matemática"}
    responder(historico, pergunta("[ME TESTE]", teste=True), fazer_estado(), proposto=proposto)
    (exercicio,) = memoria.carregar_exercicios()
    assert (exercicio["origem"], exercicio["enunciado"]) == ("professor", "Quanto é 7 x 8?")


def test_exercicio_sugerido_fica_pendente_sem_duplicar():
    historico: list = []
    proposto = {"enunciado": "Exercício extra", "materia": ""}
    responder(historico, pergunta("oi"), None, proposto=proposto)
    avisos = responder(historico, pergunta("oi de novo"), None, proposto=proposto)
    pendentes = [e for e in memoria.carregar_exercicios() if e["situacao"] == "pendente"]
    assert len(pendentes) == 1
    assert avisos == []  # o segundo não gera aviso: já estava salvo


def test_aula_da_trilha_atualiza_progresso_sem_criar_exercicio():
    conceito = trilha.CONCEITOS[0]
    historico: list = []
    responder(historico, trilha.montar_pedido_aula(conceito), fazer_estado(atual=1))
    avisos = responder(historico, pergunta("entendi"), fazer_estado(atual=3, concluido=True))

    assert memoria.carregar_exercicios() == []
    assert historico[-1]["trilha"] == {"conceito": conceito["id"], "fase": "aula"}
    assert trilha.situacao(trilha.carregar_progresso(), conceito["id"])["situacao"] == "aula"
    assert any("Aula de" in a for a in avisos)


def test_retomar_exercicio_reaproveita_o_mesmo_registro():
    exercicio = memoria.novo_exercicio("Problema antigo", "Física", "aluno", "pendente")
    memoria.salvar_exercicios([exercicio])
    historico: list = []
    msg = pergunta("[RETOMAR]", retomar_id=exercicio["id"])
    responder(historico, msg, fazer_estado())
    (lido,) = memoria.carregar_exercicios()
    assert lido["situacao"] == "andamento"
    assert historico[-1]["exercicio_id"] == exercicio["id"]
