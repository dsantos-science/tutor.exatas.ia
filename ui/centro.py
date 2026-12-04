"""Coluna central: o problema atual, a resposta do tutor, dicas, resumo e o campo de pergunta."""

import streamlit as st

from aprendizado import (
    DIFICULDADES,
    dicas_usadas,
    dificuldade_adaptativa,
    estado_atual,
    leitura_do_problema_atual,
    montar_pedido_teste,
    pares_pergunta_resposta,
    problema_recem_concluido,
    texto_exibido,
)
from leitura import enunciado_destacado_html, legenda_html
from registro import registrar_resposta
from tipos import Estado, MarcaTrilha, Mensagem
from trilha import POR_ID, carregar_progresso, montar_pedido_questao, pedido_do_proximo_passo, proximo_recomendado
from tutor import NIVEIS_DICA, gerar_resposta_pedagogica, montar_pedido_dica
from ui.comum import (
    ALTURA_PAINEL_PX,
    GUIA_MOVIMENTOS,
    html,
    pedir,
    renderizar_conceitos,
    renderizar_pergunta_e_resposta,
    renderizar_tabela_etapas,
)

EXEMPLOS_PERGUNTAS = [
    "Resolva x^2 - 5x + 6 = 0",
    "Um carro parte do repouso com aceleração de 2 m/s². Qual a velocidade após 5 s?",
    "Se chove, a rua fica molhada. A rua está molhada. Logo, choveu? O argumento é válido?",
    "Lançando dois dados, qual a probabilidade de a soma ser 7?",
    "Calcule a derivada de x^3 * sin(x)",
]


def renderizar_progresso(estado: Estado | None) -> None:
    """Barra de progresso e lista das etapas do problema atual."""
    if not estado:
        return
    etapas, atual = estado["etapas"], estado["etapa_atual"]
    concluidas = len(etapas) if estado["concluido"] else atual - 1

    if estado["concluido"]:
        texto = "🎉 Problema concluído! Envie um novo problema quando quiser."
    else:
        texto = f"Etapa {atual} de {len(etapas)}: **{etapas[atual - 1]}**"
    st.progress(concluidas / len(etapas), text=texto)

    movimentos = estado.get("movimentos") or [""] * len(etapas)
    colunas = st.columns(len(etapas))
    for numero, (coluna, nome, movimento) in enumerate(zip(colunas, etapas, movimentos, strict=False), 1):
        if numero <= concluidas:
            icone = "✅"
        elif numero == atual:
            icone = "▶️"
        else:
            icone = "⏳"
        legenda = f"{icone} {nome}"
        if movimento:
            legenda += f"  \n{GUIA_MOVIMENTOS[movimento][0]} *{movimento}*"
        coluna.caption(legenda)


def renderizar_leitura_guiada(historico: list[Mensagem]) -> None:
    """Enunciado com os trechos-chave coloridos e a tradução de cada um para a matemática."""
    enunciado, destaques = leitura_do_problema_atual(historico)
    if not enunciado or not destaques:
        return
    with st.expander("🔎 Leitura guiada da questão — como interpretar o enunciado", expanded=True):
        html(f'<div class="enunciado-destacado">{enunciado_destacado_html(enunciado, destaques)}</div>')
        html(legenda_html(destaques))
        st.caption(
            "Passe o mouse sobre um trecho colorido para ver a tradução. Antes de calcular, "
            "pergunte-se sempre: o que se pede? Que dados tenho? O que o texto esconde?"
        )


def renderizar_botao_dica(historico: list[Mensagem]) -> int | None:
    """Botão de dica da etapa atual; devolve o nível pedido (1 a 3) ou None."""
    estado = estado_atual(historico)
    if not estado or estado["concluido"]:
        return None

    usadas = dicas_usadas(historico)
    total = len(NIVEIS_DICA)
    col_botao, col_info = st.columns([1, 3], vertical_alignment="center")
    if usadas >= total:
        col_botao.button("💡 Dicas esgotadas", disabled=True, width="stretch")
        col_info.caption("Você já viu o passo resolvido. Explique-o com suas palavras para avançar.")
        return None

    nivel = usadas + 1
    clicou = col_botao.button(f"💡 Dica {nivel}/{total}: {NIVEIS_DICA[nivel - 1]}", width="stretch")
    col_info.caption(f"Tente primeiro sozinho! Cada dica revela um pouco mais ({' → '.join(NIVEIS_DICA)}).")
    return nivel if clicou else None


def renderizar_continuacao_trilha(marca: MarcaTrilha) -> Mensagem | None:
    """Depois da aula: questão de banca. Depois da questão: próximo conceito ou outra questão."""
    progresso = carregar_progresso()
    conceito, banca = POR_ID[marca["conceito"]], progresso["banca"]
    st.divider()
    if marca["fase"] == "aula":
        st.markdown(f"**🗺️ Aula de {conceito['nome']} concluída! Agora aplique o raciocínio numa questão de banca.**")
        if st.button(f"📝 Questão no estilo {banca}", type="primary", key="trilha_questao", width="stretch"):
            return montar_pedido_questao(conceito, banca)
        return None

    st.markdown(f"**🗺️ {conceito['nome']} dominado!** Continue a trilha:")
    col_proximo, col_outra = st.columns(2)
    pedido = None
    if (proximo := proximo_recomendado(progresso)) and col_proximo.button(
        f"▶️ Próximo: {proximo['nome']}", type="primary", key="trilha_proximo", width="stretch"
    ):
        pedido = pedido_do_proximo_passo(progresso, proximo)
    if col_outra.button("📝 Outra questão deste conceito", key="trilha_outra", width="stretch"):
        pedido = montar_pedido_questao(conceito, banca)
    return pedido


def renderizar_resumo(estatisticas: dict, marca_trilha: MarcaTrilha | None = None) -> Mensagem | None:
    """Quadro de resumo do problema concluído; devolve o pedido escolhido (trilha ou 'Me teste')."""
    with st.container(border=True):
        st.markdown("### 📋 Resumo do problema")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Etapas", len(estatisticas["por_etapa"]))
        col2.metric("Dicas usadas", estatisticas["dicas"])
        col3.metric("Respostas erradas", estatisticas["erros"])
        col4.metric("Desempenho", "⭐" * estatisticas["estrelas"])

        renderizar_tabela_etapas(estatisticas)
        renderizar_conceitos(estatisticas)
        pedido_trilha = renderizar_continuacao_trilha(marca_trilha) if marca_trilha else None

        st.divider()
        st.markdown("**🎯 Pronto para fixar? Peça um problema novo sobre o mesmo conteúdo.**")
        sugerida = dificuldade_adaptativa(estatisticas)
        col_escolha, col_botao = st.columns([3, 1], vertical_alignment="bottom")
        escolha = col_escolha.segmented_control(
            "Dificuldade",
            options=DIFICULDADES,
            default="Automática",
            help=f"Automática: com base no seu desempenho, a sugestão é '{sugerida.lower()}'.",
        )
        if not col_botao.button("🎯 Me teste", type="primary", width="stretch"):
            return pedido_trilha

    return montar_pedido_teste(estatisticas, escolha or "Automática")


def renderizar_boas_vindas() -> Mensagem | None:
    """Tela inicial; devolve o pedido da trilha se o aluno clicar em começar."""
    st.markdown("### 👋 Vamos treinar seu raciocínio")
    st.markdown(
        "Envie um problema de **Matemática, Física, Lógica ou Estatística**. Em vez de entregar a "
        "resposta, o professor conduz você pelos **5 movimentos do raciocínio** — compreender, "
        "identificar, planejar, executar e verificar — para que você aprenda a pensar de forma "
        "**lógica, rápida e bem estruturada**. Os conceitos de cada problema aparecem na barra lateral."
    )
    pedido = None
    progresso = carregar_progresso()
    if proximo := proximo_recomendado(progresso):
        with st.container(border=True, key="trilha_boas_vindas"):
            st.markdown(
                f"**🗺️ Trilha de Matemática** — do básico ao avançado, cada conceito com uma aula "
                f"(a ideia por trás da fórmula) e depois uma questão de banca.  \n"
                f"Seu próximo passo: **{proximo['nome']}** · *{proximo['ideia']}*"
            )
            if st.button(f"▶️ Começar: {proximo['nome']}", type="primary", key="trilha_comecar"):
                pedido = pedido_do_proximo_passo(progresso, proximo)
    st.markdown(
        "**Ou envie qualquer questão** — inclusive uma questão real de prova copiada de qualquer banca:\n"
        + "\n".join(f"- `{e}`" for e in EXEMPLOS_PERGUNTAS)
    )
    return pedido


def renderizar_falha() -> None:
    """Pergunta que falhou na API: mostra o motivo e oferece tentar de novo (nada foi gravado)."""
    falha = st.session_state.get("falha")
    if not falha:
        return
    with st.container(border=True, key="painel_falha"):
        st.error(f"⚠️ {falha['erro']}")
        st.caption(f"Sua mensagem não foi perdida: **{texto_exibido(falha['pergunta'])}**")
        col_repetir, col_descartar = st.columns(2)
        if col_repetir.button("🔁 Tentar novamente", type="primary", key="falha_repetir", width="stretch"):
            pedir(st.session_state.pop("falha")["pergunta"])
        if col_descartar.button("Descartar", key="falha_descartar", width="stretch"):
            st.session_state.pop("falha")
            st.rerun()


def renderizar_centro(historico: list[Mensagem], api_key: str, modelo: str) -> None:
    """Mostra só a pergunta atual e sua resposta; a anterior sai da tela."""
    area_progresso = st.empty()
    with st.container(height=ALTURA_PAINEL_PX, border=True, key="painel_resposta"):
        renderizar_falha()
        area = st.empty()

    pares = pares_pergunta_resposta(historico)
    pedido_tela = None
    with area.container():
        if pares:
            pergunta_atual, resposta_atual = pares[-1]
            renderizar_leitura_guiada(historico)
            renderizar_pergunta_e_resposta(texto_exibido(pergunta_atual), resposta_atual["content"])
            if concluido := problema_recem_concluido(historico):
                pedido_tela = renderizar_resumo(concluido, historico[-1].get("trilha"))
        else:
            pedido_tela = renderizar_boas_vindas()

    nivel_dica = renderizar_botao_dica(historico)
    prompt = st.chat_input(
        "Digite sua questão ou responda à pergunta do tutor (ex: Calcule a derivada de x^3 * sin(x))"
    )

    pergunta: Mensagem | None = None
    if pedido_pendente := st.session_state.pop("pedido_pendente", None):
        pergunta = pedido_pendente  # ex: "Retomar" clicado na aba Exercícios
    elif pedido_tela:
        pergunta = pedido_tela
    elif nivel_dica and (estado := estado_atual(historico)):
        pergunta = montar_pedido_dica(estado, nivel_dica)
    elif prompt:
        pergunta = {"role": "user", "content": prompt}

    if pergunta:
        st.session_state.pop("falha", None)
        with area.container():  # substitui o conteúdo do centro pela nova pergunta
            with st.chat_message("user"):
                st.markdown(f"**{texto_exibido(pergunta)}**")
            with st.chat_message("assistant"), st.spinner("Decompondo o problema e consultando o motor simbólico..."):
                resposta = gerar_resposta_pedagogica(
                    problema=pergunta["content"], historico=historico, api_key=api_key, nome_modelo=modelo
                )

        if resposta.erro:
            st.session_state.falha = {"erro": resposta.erro, "pergunta": pergunta}
        else:
            st.session_state.avisos = registrar_resposta(historico, pergunta, resposta)
        st.rerun()  # redesenha tudo (dica, abas, cálculos) com a resposta nova

    # Desenhado por último para já refletir a resposta nova
    with area_progresso.container():
        renderizar_progresso(estado_atual(historico))
