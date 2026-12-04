"""Coluna direita: calculadora científica e os cálculos do SymPy da resposta atual."""

import streamlit as st
import streamlit.components.v1 as components

from aprendizado import pares_pergunta_resposta
from tipos import Mensagem
from ui.comum import ALTURA_PAINEL_PX, asset, cabecalho_secao, renderizar_lista_calculos

ALTURA_CALCULADORA_PX = 470


def renderizar_calculadora() -> None:
    """Calculadora científica que roda no navegador (sem rerun do Streamlit nem chamada à API)."""
    cabecalho_secao("🧮 Calculadora")
    components.html(asset("calculadora.html"), height=ALTURA_CALCULADORA_PX)


def renderizar_calculos_atuais(historico: list[Mensagem]) -> None:
    pares = pares_pergunta_resposta(historico)
    calculos = pares[-1][1].get("calculos_latex", []) if pares else []
    cabecalho_secao("📐 Cálculos desta resposta")
    with st.container(height=ALTURA_PAINEL_PX, border=True, key="painel_calculos"):
        if any(c.get("sucesso") for c in calculos):
            renderizar_lista_calculos(calculos, expandido=True)
        else:
            st.info("Os cálculos do SymPy usados na resposta atual aparecem aqui.")
