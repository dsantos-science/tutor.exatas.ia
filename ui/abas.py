"""Abas da coluna esquerda: Trilha, Exercícios, Anteriores, Desempenho e Laboratório."""

import streamlit as st

from aprendizado import (
    encurtar,
    habilidades_da_sessao,
    montar_pedido_retomar,
    pares_pergunta_resposta,
    problemas_da_sessao,
    texto_exibido,
)
from memoria import SITUACOES, salvar_exercicios
from motor_simbolico import analisar_logica, operar_calculo_simbolico, resolver_equacao
from tipos import Exercicio, Mensagem
from trilha import (
    BANCAS,
    CONCEITOS,
    NIVEIS,
    SITUACAO_TRILHA,
    carregar_progresso,
    montar_pedido_aula,
    montar_pedido_questao,
    pedido_do_proximo_passo,
    proximo_recomendado,
    salvar_progresso,
    situacao,
)
from tutor import MOVIMENTOS
from ui.comum import (
    ALTURA_PAINEL_PX,
    GUIA_MOVIMENTOS,
    ICONES_MATERIA,
    cabecalho_secao,
    pedir,
    renderizar_calculo,
    renderizar_conceitos,
    renderizar_lista_calculos,
    renderizar_pergunta_e_resposta,
    renderizar_tabela_etapas,
)

# Rótulo na interface -> operação do motor simbólico
# (None = resolver equação; "logica" = tabela-verdade)
OPERACOES_LABORATORIO = {
    "Resolver Equação / Sistema": None,
    "Derivada": "derivada",
    "Integral": "integral",
    "Limite": "limite",
    "Fatorar": "fatorar",
    "Simplificar": "simplificar",
    "Lógica (tabela-verdade)": "logica",
}

EXEMPLOS_LABORATORIO = {None: "x^2 - 5*x + 6 = 0", "logica": "(p -> q) & p -> q"}

FILTROS_EXERCICIOS = {
    "Todos": lambda e: True,
    "📌 Pendentes": lambda e: e["situacao"] != "concluido",
    "👨‍🏫 Do professor": lambda e: e["origem"] == "professor",
    "🙋 Meus": lambda e: e["origem"] == "aluno",
}


def renderizar_trilha() -> None:
    """Mapa da trilha por nível, com o próximo passo recomendado e a banca das questões."""
    progresso = carregar_progresso()
    with st.container(height=ALTURA_PAINEL_PX, border=False, key="painel_trilha"):
        dominados = sum(situacao(progresso, c["id"])["situacao"] == "dominado" for c in CONCEITOS)
        st.progress(dominados / len(CONCEITOS), text=f"**{dominados} de {len(CONCEITOS)}** conceitos dominados")

        banca = st.selectbox(
            "🏛️ Banca das questões",
            BANCAS,
            index=BANCAS.index(progresso["banca"]) if progresso["banca"] in BANCAS else 0,
            help="As questões são inéditas, criadas no estilo da banca (formato, nível e contexto).",
        )
        if banca != progresso["banca"]:
            progresso["banca"] = banca
            salvar_progresso(progresso)

        proximo = proximo_recomendado(progresso)
        if proximo:
            novo = situacao(progresso, proximo["id"])["situacao"] == "novo"
            with st.container(border=True, key="trilha_proximo_card"):
                st.caption(f"▶️ PRÓXIMO PASSO · Nível {proximo['nivel']}")
                st.markdown(f"**{proximo['nome']}**  \n*{proximo['ideia']}*")
                rotulo = "📖 Começar a aula" if novo else f"📝 Questão no estilo {banca}"
                if st.button(rotulo, type="primary", key="trilha_proximo_aba", width="stretch"):
                    pedir(pedido_do_proximo_passo(progresso, proximo))
        else:
            st.success("🏆 Você dominou todos os conceitos da trilha!")

        for nivel, _ in NIVEIS:
            conceitos = [c for c in CONCEITOS if c["nivel"] == nivel]
            feitos = sum(situacao(progresso, c["id"])["situacao"] == "dominado" for c in conceitos)
            with st.expander(
                f"Nível {nivel} — {feitos}/{len(conceitos)}", expanded=bool(proximo and proximo["nivel"] == nivel)
            ):
                for conceito in conceitos:
                    estado_conceito = situacao(progresso, conceito["id"])
                    icone = SITUACAO_TRILHA[estado_conceito["situacao"]]
                    if proximo and conceito["id"] == proximo["id"]:
                        icone = "▶️"
                    estrelas = " " + "⭐" * estado_conceito["estrelas"] if estado_conceito["estrelas"] else ""

                    col_nome, col_aula, col_questao = st.columns([4, 1, 1], vertical_alignment="center")
                    col_nome.markdown(f"{icone} **{conceito['nome']}**{estrelas}")
                    if col_aula.button("📖", key=f"aula_{conceito['id']}", help="Aula: a ideia por trás do conceito"):
                        pedir(montar_pedido_aula(conceito))
                    if col_questao.button("📝", key=f"questao_{conceito['id']}", help=f"Questão no estilo {banca}"):
                        pedir(montar_pedido_questao(conceito, banca))
        st.caption("⚪ não iniciado · 📖 aula feita · ✅ dominado · ▶️ recomendado")


def renderizar_exercicios(exercicios: list[Exercicio]) -> None:
    """Banco de exercícios gravados em disco, com opção de retomar ou excluir."""
    with st.container(height=ALTURA_PAINEL_PX, border=False, key="painel_exercicios"):
        if not exercicios:
            st.info(
                "Todo exercício que o professor propuser e todo problema que você enviar "
                "fica gravado aqui — mesmo se fechar o app."
            )
            return

        filtro = st.segmented_control(
            "Mostrar", options=list(FILTROS_EXERCICIOS), default="Todos", key="filtro_exercicios"
        )
        lista = [e for e in reversed(exercicios) if FILTROS_EXERCICIOS[filtro or "Todos"](e)]
        if not lista:
            st.caption("Nenhum exercício neste filtro.")

        for exercicio in lista:
            icone_situacao = SITUACOES[exercicio["situacao"]].split()[0]
            icone_materia = ICONES_MATERIA.get(exercicio["materia"], "📝")
            rotulo = encurtar(exercicio["enunciado"].replace("\n", " "), 50)
            with st.expander(f"{icone_situacao} {icone_materia} {rotulo}"):
                origem = "👨‍🏫 Proposto pelo professor" if exercicio["origem"] == "professor" else "🙋 Enviado por você"
                estrelas = f" · {'⭐' * nota}" if (nota := exercicio.get("estrelas")) else ""
                st.caption(f"{origem} · {exercicio['criado_em']} · {SITUACOES[exercicio['situacao']]}{estrelas}")
                st.markdown(exercicio["enunciado"])

                col_retomar, col_excluir = st.columns([2, 1])
                acao = {"andamento": "↩️ Retomar", "concluido": "🔁 Refazer"}.get(exercicio["situacao"], "✍️ Resolver")
                if col_retomar.button(acao, key=f"retomar_{exercicio['id']}", type="primary", width="stretch"):
                    pedir(montar_pedido_retomar(exercicio))
                if col_excluir.button("🗑️", key=f"excluir_{exercicio['id']}", width="stretch", help="Excluir do banco"):
                    salvar_exercicios([e for e in exercicios if e["id"] != exercicio["id"]])
                    st.rerun()


def renderizar_anteriores(historico: list[Mensagem]) -> None:
    anteriores = pares_pergunta_resposta(historico)[:-1]
    with st.container(height=ALTURA_PAINEL_PX, border=False, key="painel_anteriores"):
        if not anteriores:
            st.info("As perguntas anteriores ficam guardadas aqui.")
            return
        for numero, (pergunta, resposta) in reversed(list(enumerate(anteriores, 1))):
            texto = texto_exibido(pergunta)
            with st.expander(f"#{numero} · {encurtar(texto, 60)}"):
                renderizar_pergunta_e_resposta(texto, resposta["content"])
                renderizar_lista_calculos(resposta.get("calculos_latex", []), expandido=False)


def _ajuda_por_etapa(habilidade: dict) -> float:
    return (habilidade["dicas"] + habilidade["erros"]) / habilidade["etapas"]


def renderizar_desempenho(historico: list[Mensagem]) -> None:
    problemas = problemas_da_sessao(historico)
    with st.container(height=ALTURA_PAINEL_PX, border=False, key="painel_desempenho"):
        if not problemas:
            st.info("Seu desempenho em cada problema aparece aqui.")
            return

        concluidos = [p for p in problemas if p["concluido"]]
        col1, col2, col3 = st.columns(3)
        col1.metric("Concluídos", f"{len(concluidos)}/{len(problemas)}")
        col2.metric("Dicas", sum(p["dicas"] for p in problemas))
        col3.metric("Erros", sum(p["erros"] for p in problemas))

        if habilidades := habilidades_da_sessao(problemas, MOVIMENTOS):
            cabecalho_secao("🧠 Seu raciocínio por movimento")
            st.dataframe(
                [
                    {
                        "Movimento": f"{GUIA_MOVIMENTOS[h['movimento']][0]} {h['movimento']}",
                        "Etapas": h["etapas"],
                        "Ajuda por etapa": round(_ajuda_por_etapa(h), 1),
                    }
                    for h in habilidades
                ],
                hide_index=True,
                width="stretch",
            )
            mais_fraco = max(habilidades, key=_ajuda_por_etapa)
            if mais_fraco["dicas"] + mais_fraco["erros"]:
                icone, pergunta = GUIA_MOVIMENTOS[mais_fraco["movimento"]]
                st.caption(
                    f"🎯 Foco de treino: **{icone} {mais_fraco['movimento']}** — "
                    f"antes de responder, pergunte-se: *{pergunta}*"
                )

        cabecalho_secao("📚 Problemas")
        for numero, p in reversed(list(enumerate(problemas, 1))):
            resultado = "⭐" * p["estrelas"] if p["concluido"] else "⏳ em andamento"
            if p["materia"]:
                resultado = f"{ICONES_MATERIA[p['materia']]} {resultado}"
            with st.expander(f"#{numero} · {resultado} · {encurtar(p['titulo'], 45)}"):
                st.caption(f"💡 {p['dicas']} dicas · ❌ {p['erros']} erros")
                renderizar_tabela_etapas(p)
                if p["concluido"]:
                    renderizar_conceitos(p)


def renderizar_laboratorio() -> None:
    with st.container(height=ALTURA_PAINEL_PX, border=False, key="painel_laboratorio"):
        tipo_teste = st.selectbox("Operação Matemática", options=list(OPERACOES_LABORATORIO))
        operacao = OPERACOES_LABORATORIO[tipo_teste]

        entrada = st.text_input(
            "Expressão ou Equação",
            value=EXEMPLOS_LABORATORIO.get(operacao, "x^3 + 3*x^2"),
            help="Lógica: ~ (não), & (e), | (ou), -> (se... então), <-> (se e somente se)."
            if operacao == "logica"
            else None,
        )
        param_extra = ""
        if operacao != "logica":
            param_extra = st.text_input("Variável / Limites (opcional)", placeholder="Ex: x  ou  0, pi (para integral)")

        if not st.button("Calcular no SymPy", type="primary", width="stretch"):
            return

        if operacao == "logica":
            res = analisar_logica(entrada)
        elif operacao is None:
            res = resolver_equacao(entrada, variavel_alvo=param_extra)
        else:
            res = operar_calculo_simbolico(entrada, operacao=operacao, ponto_ou_limites=param_extra)

        if res["sucesso"]:
            st.success("Cálculo concluído!")
            renderizar_calculo(res)
        else:
            st.error(res.get("erro", "Erro desconhecido."))
