"""Professor de Exatas: ponto de entrada do Streamlit (`streamlit run app.py`).

Este arquivo só monta o layout; cada região da tela está em ui/ e as regras do app
nos módulos da raiz (tutor, motor_simbolico, aprendizado, registro, trilha, memoria).
"""

import logging
from html import escape

import streamlit as st

from memoria import carregar_exercicios, carregar_historico
from ui.abas import (
    renderizar_anteriores,
    renderizar_desempenho,
    renderizar_exercicios,
    renderizar_laboratorio,
    renderizar_trilha,
)
from ui.barra_lateral import renderizar_barra_lateral
from ui.centro import renderizar_centro
from ui.comum import asset, html
from ui.painel_direito import renderizar_calculadora, renderizar_calculos_atuais

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def renderizar_cabecalho(api_key: str, modelo: str) -> None:
    col_titulo, col_status = st.columns([5, 1])
    with col_titulo:
        html(
            '<div class="main-header-card"><div class="header-icon">📐</div><div>'
            '<div class="main-title">Professor de Exatas</div>'
            '<div class="main-desc">Matemática, Física, Lógica e Estatística (ENEM / ITA / concursos): '
            "aprenda a raciocinar de forma <strong>lógica, rápida e bem estruturada</strong>, um movimento "
            "de cada vez, com tudo conferido pelo motor simbólico <strong>SymPy</strong>.</div></div></div>"
        )
    with col_status:
        if api_key.strip():
            selo, nome = '<span class="selo-vivo">Gemini conectado</span>', escape(modelo)
        else:
            selo, nome = '<span class="selo-estatico">Modo local</span>', "Só SymPy"
        html(
            f'<div class="status-card"><span class="status-rotulo">Motor do tutor</span>'
            f'<span class="status-modelo">{nome}</span>{selo}</div>'
        )


def main() -> None:
    st.set_page_config(
        page_title="Professor de Exatas",
        page_icon="📐",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    html(f"<style>{asset('style.css')}</style>")
    if "chat_history" not in st.session_state:
        # Recupera a conversa salva em disco (sobrevive a F5 e a reinícios do app)
        st.session_state.chat_history = carregar_historico()
    historico = st.session_state.chat_history
    for aviso in st.session_state.pop("avisos", []):
        st.toast(aviso)

    api_key, modelo = renderizar_barra_lateral(historico)
    renderizar_cabecalho(api_key, modelo)

    col_esq, col_centro, col_dir = st.columns([1, 2.2, 1.2], gap="large")

    # O centro é processado primeiro para que as laterais já reflitam a nova resposta
    with col_centro:
        renderizar_centro(historico, api_key, modelo)

    with col_esq:
        exercicios = carregar_exercicios()
        pendentes = sum(e["situacao"] != "concluido" for e in exercicios)
        aba_trilha, aba_exercicios, aba_anteriores, aba_desempenho, aba_lab = st.tabs(
            ["🗺️ Trilha", f"📝 Exercícios ({pendentes})", "🕘 Anteriores", "📊 Desempenho", "🧪 Lab"]
        )
        with aba_trilha:
            renderizar_trilha()
        with aba_exercicios:
            renderizar_exercicios(exercicios)
        with aba_anteriores:
            renderizar_anteriores(historico)
        with aba_desempenho:
            renderizar_desempenho(historico)
        with aba_lab:
            renderizar_laboratorio()

    with col_dir:
        renderizar_calculadora()
        renderizar_calculos_atuais(historico)


main()
