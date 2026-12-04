"""Testes de fumaça da interface: o app real roda inteiro, sem navegador, via AppTest do Streamlit."""

import pytest
from streamlit.testing.v1 import AppTest

import memoria
import ui.barra_lateral


@pytest.fixture
def app(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Nunca consulta a API de verdade durante os testes
    monkeypatch.setattr(ui.barra_lateral, "listar_modelos", lambda chave: ["modelo-teste"])
    at = AppTest.from_file("../app.py", default_timeout=60)
    at.secrets["GEMINI_API_KEY"] = ""
    return at


def test_app_abre_em_modo_local(app):
    app.run()
    assert not app.exception
    assert any("Vamos treinar seu raciocínio" in m.value for m in app.markdown)
    assert any("Modo local" in m.value for m in app.markdown)


def test_pergunta_no_modo_local_e_respondida_e_gravada(app):
    app.run()
    app.chat_input[0].set_value("x^2 - 5x + 6 = 0").run()
    assert not app.exception
    historico = memoria.carregar_historico()
    assert [m["role"] for m in historico] == ["user", "assistant"]
    assert "Modo Local" in historico[1]["content"]
    assert any("Modo Local" in m.value for m in app.markdown)
