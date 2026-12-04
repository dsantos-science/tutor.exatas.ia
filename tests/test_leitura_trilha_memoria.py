import json

import memoria
import trilha
from leitura import enunciado_destacado_html, legenda_html


# ---------------------------------------------------------------- leitura guiada
def test_destaques_sobrepostos_ficam_aninhados():
    enunciado = "Um carro com aceleração constante de 2 m/s². Qual a velocidade?"
    destaques = [
        {"trecho": "aceleração constante de 2 m/s²", "tipo": "condicao", "nota": "a cte"},
        {"trecho": "2 m/s²", "tipo": "dado", "nota": "a = 2"},
        {"trecho": "Qual a velocidade", "tipo": "pedido", "nota": "incógnita: v"},
    ]
    saida = enunciado_destacado_html(enunciado, destaques)
    assert saida.count('class="dest dest-condicao"') == 1
    assert '<mark class="dest dest-dado" title="a = 2">2 m/s²</mark>' in saida
    assert "dest-pedido" in saida


def test_leitura_escapa_html_do_enunciado_e_das_notas():
    destaques = [{"trecho": "<b>", "tipo": "dado", "nota": '" onmouseover="x'}]
    saida = enunciado_destacado_html("<script>alert(1)</script> <b>", destaques)
    assert "<script>" not in saida
    assert 'onmouseover="x' not in saida
    assert "<script>" not in legenda_html([{"trecho": "<script>", "tipo": "dado", "nota": ""}])


# ---------------------------------------------------------------- trilha
def test_trilha_aula_depois_questao():
    progresso = trilha.carregar_progresso()
    primeiro = trilha.proximo_recomendado(progresso)
    assert primeiro["id"] == trilha.CONCEITOS[0]["id"]
    assert trilha.pedido_do_proximo_passo(progresso, primeiro)["trilha"]["fase"] == "aula"

    trilha.registrar_conclusao(progresso, primeiro["id"], "aula", None)
    assert trilha.situacao(progresso, primeiro["id"])["situacao"] == "aula"
    assert trilha.pedido_do_proximo_passo(progresso, primeiro)["trilha"]["fase"] == "questao"

    trilha.registrar_conclusao(progresso, primeiro["id"], "questao", 2)
    trilha.registrar_conclusao(progresso, primeiro["id"], "questao", 1)  # nota pior não substitui
    assert trilha.situacao(progresso, primeiro["id"]) == {"situacao": "dominado", "questoes": 2, "estrelas": 2}
    assert trilha.proximo_recomendado(progresso)["id"] == trilha.CONCEITOS[1]["id"]


def test_progresso_da_trilha_persiste():
    progresso = trilha.carregar_progresso()
    progresso["banca"] = "ENEM"
    trilha.salvar_progresso(progresso)
    assert trilha.carregar_progresso()["banca"] == "ENEM"


def test_conceitos_da_trilha_tem_ids_unicos():
    ids = [c["id"] for c in trilha.CONCEITOS]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------- memória em disco
def test_exercicios_ida_e_volta(pasta_dados):
    exercicio = memoria.novo_exercicio("  Calcule 2+2  ", "Matemática", "aluno", "andamento")
    memoria.salvar_exercicios([exercicio])
    (lido,) = memoria.carregar_exercicios()
    assert lido["enunciado"] == "Calcule 2+2"
    assert memoria.buscar([lido], exercicio["id"]) == lido
    assert (pasta_dados / "exercicios.json").exists()
    assert not list(pasta_dados.glob("*.tmp"))  # gravação atômica não deixa lixo


def test_json_corrompido_e_preservado_em_vez_de_sobrescrito(pasta_dados):
    arquivo = pasta_dados / "historico.json"
    arquivo.write_text('[{"role": "user", "content": "meu histórico', encoding="utf-8")

    assert memoria.carregar_historico() == []
    (copia,) = pasta_dados.glob("historico.corrompido-*.json")
    assert "meu histórico" in copia.read_text(encoding="utf-8")

    memoria.salvar_historico([{"role": "user", "content": "novo"}])
    assert json.loads(arquivo.read_text(encoding="utf-8"))[0]["content"] == "novo"
    assert copia.exists()  # a cópia continua lá para recuperação
