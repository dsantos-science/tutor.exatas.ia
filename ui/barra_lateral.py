"""Barra lateral: conceitos do problema, método de raciocínio e configurações (chave e modelo)."""

import os

import streamlit as st

from aprendizado import conceitos_do_problema_atual, estado_atual
from memoria import salvar_historico
from tipos import Estado, Mensagem
from tutor import MOVIMENTOS, listar_modelos
from ui.comum import GUIA_MOVIMENTOS, ICONES_MATERIA, cabecalho_secao, html


def chave_salva() -> str:
    """Chave salva em .streamlit/secrets.toml ou na variável de ambiente GEMINI_API_KEY."""
    try:
        chave = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:  # sem arquivo de segredos ou arquivo inválido
        chave = ""
    return (chave or os.environ.get("GEMINI_API_KEY", "")).strip()


@st.cache_data(ttl=3600, show_spinner="Consultando modelos disponíveis...")
def modelos_da_chave(api_key: str) -> list[str]:
    return listar_modelos(api_key)


def renderizar_conceitos_chave(historico: list[Mensagem]) -> None:
    """Fórmulas e definições do problema atual, para consulta rápida."""
    materia, conceitos = conceitos_do_problema_atual(historico)
    titulo = "📚 Conceitos do problema"
    if materia:
        titulo += f" · {ICONES_MATERIA[materia]} {materia}"
    cabecalho_secao(titulo)

    if not conceitos:
        st.caption("As leis, definições e fórmulas do problema aparecem aqui assim que você enviar uma questão.")
        return
    for i, conceito in enumerate(conceitos):
        with st.container(border=True, key=f"conceito_{i}"):
            st.markdown(f"**{conceito['nome']}**")
            if conceito["formula"]:
                st.latex(conceito["formula"])
            if conceito["resumo"]:
                st.caption(conceito["resumo"])


def renderizar_metodo(estado: Estado | None) -> None:
    """Os 5 movimentos do raciocínio, com o movimento atual em destaque."""
    cabecalho_secao("🧭 Método de raciocínio")
    atual, feitos = None, set()
    if estado and (movimentos := estado.get("movimentos")):
        etapa = estado["etapa_atual"]
        feitos = set(movimentos if estado["concluido"] else movimentos[: etapa - 1])
        atual = None if estado["concluido"] else movimentos[etapa - 1]

    itens = []
    for numero, movimento in enumerate(MOVIMENTOS, 1):
        icone, pergunta = GUIA_MOVIMENTOS[movimento]
        classe = "ativo" if movimento == atual else "feito" if movimento in feitos else ""
        itens.append(
            f'<div class="movimento {classe}"><span class="mov-num">{numero}</span>'
            f'<div><div class="mov-nome">{icone} {movimento}</div>'
            f'<div class="mov-guia">{pergunta}</div></div></div>'
        )
    html(f'<div class="metodo">{"".join(itens)}</div>')


def renderizar_configuracoes(salva: str) -> tuple[str, str]:
    api_key = st.text_input(
        "Chave da API do Gemini",
        value=salva,
        type="password",
        placeholder="Cole sua chave do Google AI Studio",
        help="Para não precisar colar toda vez, salve a chave em .streamlit/secrets.toml.",
    )
    if salva and api_key == salva:
        st.caption("🔑 Chave carregada automaticamente.")

    modelo = st.selectbox(
        "Modelo Gemini",
        options=modelos_da_chave(api_key),
        index=0,
        help="Modelos liberados para a sua chave, do mais recente para o mais antigo.",
    )

    if st.button(
        "🗑️ Limpar Histórico de Conversa",
        width="stretch",
        help="Apaga a conversa. Os exercícios continuam salvos na aba Exercícios.",
    ):
        st.session_state.chat_history = []
        salvar_historico([])
        st.rerun()

    return api_key, modelo


def renderizar_barra_lateral(historico: list[Mensagem]) -> tuple[str, str]:
    """Desenha a barra lateral e retorna (api_key, modelo)."""
    with st.sidebar:
        renderizar_conceitos_chave(historico)
        renderizar_metodo(estado_atual(historico))

        salva = chave_salva()
        with st.expander("⚙️ Configurações", expanded=not salva):
            api_key, modelo = renderizar_configuracoes(salva)
    return api_key, modelo
