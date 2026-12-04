from types import SimpleNamespace

import pytest
from conftest import fazer_estado, pergunta, resposta
from google.genai import errors

import tutor
from tutor import (
    MODELOS_PADRAO,
    extrair_estado,
    filtrar_modelos_chat,
    gerar_resposta_pedagogica,
    listar_modelos,
    montar_pedido_dica,
    recortar_historico,
)


def bloco(json_texto: str) -> str:
    return f"Texto da etapa.\n\n```estado\n{json_texto}\n```"


# ---------------------------------------------------------------- bloco de estado
def test_extrai_e_remove_o_bloco_de_estado():
    texto, estado, proposto = extrair_estado(bloco('{"etapas": ["A", "B"], "etapa_atual": 2, "materia": "Física"}'))
    assert texto == "Texto da etapa."
    assert estado["etapas"] == ["A", "B"]
    assert estado["etapa_atual"] == 2
    assert estado["materia"] == "Física"
    assert proposto is None


def test_tolera_latex_com_barra_simples_e_preserva_quebra_de_linha():
    bruto = (
        r'{"etapas": ["A"], "conceitos_chave": [{"nome": "Razão", "formula": "\frac{a}{b} \cdot \theta"}],'
        r' "exercicio_proposto": "Linha 1\nLinha 2"}'
    )
    _, estado, proposto = extrair_estado(bloco(bruto))
    assert estado["conceitos_chave"][0]["formula"] == r"\frac{a}{b} \cdot \theta"
    assert proposto["enunciado"] == "Linha 1\nLinha 2"


def test_normaliza_valores_fora_do_contrato():
    bruto = '{"etapas": ["A", "B"], "etapa_atual": 99, "materia": "Química", "movimentos": ["Compreender", "Voar"]}'
    _, estado, _ = extrair_estado(bloco(bruto))
    assert estado["etapa_atual"] == 2  # limitado ao número de etapas
    assert estado["materia"] == ""  # matéria desconhecida
    assert estado["movimentos"] == []  # movimento inválido descarta a lista


def test_destaques_de_tipo_desconhecido_sao_descartados():
    bruto = '{"etapas": ["A"], "destaques": [{"trecho": "5 kg", "tipo": "dado"}, {"trecho": "x", "tipo": "outro"}]}'
    _, estado, _ = extrair_estado(bloco(bruto))
    assert [d["trecho"] for d in estado["destaques"]] == ["5 kg"]


def test_sem_bloco_ou_com_json_quebrado():
    assert extrair_estado("Olá!") == ("Olá!", None, None)
    texto, estado, _ = extrair_estado("Oi\n```estado\n{quebrado\n```")
    assert estado is None
    assert "Oi" in texto


def test_saudacao_sem_etapas_ainda_pode_propor_exercicio():
    _, estado, proposto = extrair_estado(
        bloco('{"etapas": [], "exercicio_proposto": "Calcule 2+2", "materia": "Matemática"}')
    )
    assert estado is None
    assert proposto == {"enunciado": "Calcule 2+2", "materia": "Matemática"}


def test_montar_pedido_dica():
    pedido = montar_pedido_dica(fazer_estado(etapas=3, atual=2), nivel=1)
    assert pedido["dica"] == 1
    assert pedido["content"].startswith("[PEDIDO DE DICA — nível 1 de 3")
    assert "Etapa 2" in pedido["content"]


# ---------------------------------------------------------------- histórico enviado ao modelo
def test_recortar_historico_comeca_numa_pergunta():
    historico = [pergunta(f"p{i}") if i % 2 == 0 else resposta(None, f"r{i}") for i in range(10)]
    recorte = recortar_historico(historico, limite=5)
    assert recorte[0]["role"] == "user"
    assert [m["content"] for m in recorte] == ["p6", "r7", "p8", "r9"]
    assert recortar_historico(historico, limite=100) == historico


def test_converter_historico_devolve_o_estado_ao_modelo():
    estado = fazer_estado()
    conteudo = tutor._converter_historico([pergunta("oi"), resposta(estado, "olá")])
    assert [c.role for c in conteudo] == ["user", "model"]
    assert "```estado" in conteudo[1].parts[0].text


# ---------------------------------------------------------------- modelos
def test_ordena_modelos_do_mais_novo_ao_mais_antigo():
    nomes = [
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gemini-3.0-flash-preview",
        "gemini-3.0-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash-tts",  # especializado: fica de fora
        "text-embedding-004",
        "gemini-flash-latest",
    ]
    assert filtrar_modelos_chat(nomes) == [
        "gemini-3.0-flash",
        "gemini-3.0-flash-preview",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest",
    ]


def test_sem_chave_usa_modelos_padrao():
    assert listar_modelos("") == MODELOS_PADRAO


# ---------------------------------------------------------------- modo local
def test_modo_local_resolve_equacao():
    r = gerar_resposta_pedagogica("x^2 - 5x + 6 = 0", [], api_key="")
    assert r.erro is None
    assert "Modo Local" in r.texto
    assert r.calculos[0]["solucao_exata"] == "[{x: 2}, {x: 3}]"


def test_modo_local_analisa_logica():
    r = gerar_resposta_pedagogica("(p -> q) & p -> q", [], api_key="")
    assert "Tautologia" in r.texto


def test_modo_local_sem_calculo_orienta_o_aluno():
    r = gerar_resposta_pedagogica("Qual a capital da França?", [], api_key="")
    assert "GEMINI_API_KEY" in r.texto
    assert r.calculos == []


# ---------------------------------------------------------------- modo Gemini (cliente falso)
class ClienteFalso:
    def __init__(self, texto=None, erro=None):
        self.texto, self.erro, self.chamadas = texto, erro, []
        self.chats = SimpleNamespace(create=self._criar)

    def _criar(self, model, config, history):
        self.chamadas.append({"model": model, "config": config, "history": history})
        return SimpleNamespace(send_message=self._enviar)

    def _enviar(self, mensagem):
        if self.erro:
            raise self.erro
        return SimpleNamespace(text=self.texto)


def test_gemini_resposta_com_estado(monkeypatch):
    cliente = ClienteFalso(texto=bloco('{"etapas": ["A", "B"], "etapa_atual": 1}'))
    monkeypatch.setattr(tutor, "_cliente", lambda chave: cliente)
    r = gerar_resposta_pedagogica("Resolva", [pergunta(), resposta(None)], api_key="chave", nome_modelo="m")
    assert r.erro is None
    assert r.texto == "Texto da etapa."
    assert r.estado["etapas"] == ["A", "B"]
    assert cliente.chamadas[0]["model"] == "m"
    assert len(cliente.chamadas[0]["history"]) == 2


@pytest.mark.parametrize(
    ("codigo", "trecho"),
    [(429, "Limite de uso"), (404, "não está disponível"), (503, "instável")],
)
def test_gemini_erro_vira_mensagem_amigavel(monkeypatch, codigo, trecho):
    erro = errors.APIError(codigo, {"error": {"code": codigo, "message": "falhou", "status": "X"}})
    monkeypatch.setattr(tutor, "_cliente", lambda chave: ClienteFalso(erro=erro))
    r = gerar_resposta_pedagogica("Resolva", [], api_key="chave")
    assert r.erro and trecho in r.erro
    assert r.texto == ""


def test_gemini_resposta_vazia_e_tratada_como_erro(monkeypatch):
    monkeypatch.setattr(tutor, "_cliente", lambda chave: ClienteFalso(texto=None))
    assert gerar_resposta_pedagogica("Resolva", [], api_key="chave").erro
