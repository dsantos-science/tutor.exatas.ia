"""Constantes visuais e componentes reaproveitados por várias regiões da tela."""

import functools
from pathlib import Path

import streamlit as st

from tipos import Mensagem

ASSETS = Path(__file__).resolve().parent.parent / "assets"

# Ícone e pergunta-guia de cada movimento do método de raciocínio
GUIA_MOVIMENTOS = {
    "Compreender": ("🔍", "O que exatamente é pedido?"),
    "Identificar": ("💡", "Que lei ou padrão governa?"),
    "Planejar": ("🗺️", "Qual caminho liga dados e pedido?"),
    "Executar": ("⚙️", "Aplicar o plano, passo a passo."),
    "Verificar": ("✅", "O resultado faz sentido?"),
}

ICONES_MATERIA = {"Matemática": "📐", "Física": "🚀", "Lógica": "🧩", "Estatística": "📊"}

# Altura reserva dos painéis roláveis; o CSS ajusta à altura da janela
ALTURA_PAINEL_PX = 900


@functools.cache
def asset(nome: str) -> str:
    """Conteúdo de um arquivo de assets/, lido do disco uma vez só."""
    return (ASSETS / nome).read_text(encoding="utf-8")


def html(conteudo: str) -> None:
    """Markdown com HTML liberado. Só para HTML montado pelo app (escape qualquer texto externo)."""
    st.markdown(conteudo, unsafe_allow_html=True)


def cabecalho_secao(titulo: str) -> None:
    html(f'<div class="section-header">{titulo}</div>')


def pedir(pergunta: Mensagem) -> None:
    """Envia um pedido ao professor a partir de qualquer botão (processado no próximo ciclo)."""
    st.session_state.pedido_pendente = pergunta
    st.rerun()


def renderizar_calculo(calc: dict) -> None:
    st.caption(f"Variáveis detectadas: `{', '.join(calc.get('variaveis_detectadas', []))}`")
    st.markdown("**Expressão / Equação interpretada:**")
    st.latex(calc["equacao_latex"])
    st.markdown("**Resultado simbólico exato:**")
    st.latex(calc["solucao_latex"])


def renderizar_lista_calculos(calculos: list[dict], expandido: bool) -> None:
    for i, calc in enumerate(c for c in calculos if c.get("sucesso")):
        if "equivalente" in calc:  # verificação da resposta do aluno
            icone = "✅" if calc["equivalente"] else "❌"
        else:
            icone = "📐"
        with st.expander(f"{icone} {calc.get('tipo', 'Cálculo')}", expanded=expandido or i == 0):
            renderizar_calculo(calc)


def renderizar_pergunta_e_resposta(pergunta: str, resposta: str) -> None:
    with st.chat_message("user"):
        st.markdown(f"**{pergunta}**")
    with st.chat_message("assistant"):
        st.markdown(resposta)


def renderizar_tabela_etapas(estatisticas: dict) -> None:
    st.dataframe(
        [
            {
                "Etapa": f"{i}. {r['etapa']}",
                "🧠 Raciocínio": r.get("movimento") or "—",
                "💡 Dicas": r["dicas"],
                "❌ Erros": r["erros"],
                "✅ Acertos conferidos": r["acertos"],
            }
            for i, r in enumerate(estatisticas["por_etapa"], 1)
        ],
        hide_index=True,
        width="stretch",
    )


def renderizar_conceitos(estatisticas: dict) -> None:
    col_conceitos, col_revisar = st.columns(2)
    with col_conceitos:
        st.markdown("**🧠 Conceitos trabalhados**")
        for conceito in estatisticas["conceitos"] or ["—"]:
            st.markdown(f"- {conceito}")
    with col_revisar:
        st.markdown("**📚 O que revisar**")
        for ponto in estatisticas["revisar"] or ["Nada! Você resolveu sem tropeços. 🏆"]:
            st.markdown(f"- {ponto}")
