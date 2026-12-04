"""Registra cada resposta do tutor: histórico, banco de exercícios e progresso da trilha.

Regras de negócio sem Streamlit: a interface só chama `registrar_resposta` e mostra os avisos.
"""

from aprendizado import (
    aviso_de_progresso,
    estado_atual,
    inicia_novo_problema,
    pergunta_abre_problema,
    problema_recem_concluido,
)
from memoria import buscar, carregar_exercicios, novo_exercicio, salvar_exercicios, salvar_historico
from tipos import Estado, ExercicioProposto, MarcaTrilha, Mensagem
from trilha import POR_ID, carregar_progresso, registrar_conclusao, salvar_progresso
from tutor import RespostaTutor


def registrar_exercicios(
    historico: list[Mensagem],
    pergunta: Mensagem,
    estado_anterior: Estado | None,
    id_anterior: str | None,
    proposto: ExercicioProposto | None,
) -> str | None:
    """Grava no banco o exercício da resposta mais recente (já anexada ao histórico).

    - Problema novo enviado pelo aluno → exercício 'aluno'.
    - Problema novo do "Me teste" ou questão da trilha → exercício 'professor' (o enunciado proposto).
    - Retomada pelo banco → reaproveita o mesmo exercício.
    - Exercício sugerido sem começar a resolver → 'professor' pendente.

    Devolve um aviso para o aluno, se houver.
    """
    resposta = historico[-1]
    estado = resposta.get("estado")
    exercicios = carregar_exercicios()
    exercicio_id = None
    aviso = None

    if estado and inicia_novo_problema(estado_anterior, estado, pergunta):
        materia = estado.get("materia", "")
        marca = pergunta.get("trilha")
        fase_trilha = marca["fase"] if marca else None
        if buscar(exercicios, pergunta.get("retomar_id")):
            exercicio_id = pergunta["retomar_id"]
        elif fase_trilha == "aula":
            pass  # aula da trilha não é exercício
        elif pergunta.get("teste") or fase_trilha == "questao":
            enunciado = proposto["enunciado"] if proposto else resposta["content"]
            exercicio = novo_exercicio(enunciado, materia, "professor", "andamento")
            exercicios.append(exercicio)
            exercicio_id, proposto = exercicio["id"], None
        else:
            exercicio = novo_exercicio(pergunta["content"], materia, "aluno", "andamento")
            exercicios.append(exercicio)
            exercicio_id = exercicio["id"]
    elif estado:
        exercicio_id = id_anterior  # mesmo problema: continua o mesmo exercício

    if estado and (atual := buscar(exercicios, exercicio_id)):
        resposta["exercicio_id"] = atual["id"]
        if atual["id"] != id_anterior or pergunta_abre_problema(pergunta):
            resposta["enunciado"] = atual["enunciado"]  # base da leitura guiada colorida
        atual["situacao"] = "concluido" if estado["concluido"] else "andamento"
        if estado["concluido"] and (estatisticas := problema_recem_concluido(historico)):
            atual["estrelas"] = estatisticas["estrelas"]

    # Sugerido para depois (ex: ao fim de um problema): guarda como pendente, sem duplicar
    if proposto and all(e["enunciado"] != proposto["enunciado"].strip() for e in exercicios):
        materia = proposto["materia"] or (estado["materia"] if estado else "")
        exercicios.append(novo_exercicio(proposto["enunciado"], materia, "professor", "pendente"))
        aviso = "📌 Exercício proposto salvo na aba Exercícios!"

    salvar_exercicios(exercicios)
    return aviso


def registrar_trilha(
    historico: list[Mensagem],
    pergunta: Mensagem,
    estado_anterior: Estado | None,
    trilha_anterior: MarcaTrilha | None,
) -> str | None:
    """Marca a resposta com o conceito/fase da trilha e, ao concluir, atualiza o progresso."""
    resposta = historico[-1]
    estado = resposta.get("estado")
    if not estado:
        return None
    novo = inicia_novo_problema(estado_anterior, estado, pergunta)
    marca = pergunta.get("trilha") if novo else trilha_anterior
    if not marca:
        return None
    resposta["trilha"] = marca
    if not estado["concluido"]:
        return None

    estatisticas = problema_recem_concluido(historico)
    progresso = carregar_progresso()
    registrar_conclusao(progresso, marca["conceito"], marca["fase"], estatisticas["estrelas"] if estatisticas else None)
    salvar_progresso(progresso)
    nome = POR_ID[marca["conceito"]]["nome"]
    if marca["fase"] == "aula":
        return f"📖 Aula de {nome} concluída! Agora, uma questão de banca."
    return f"✅ {nome} dominado! Siga para o próximo conceito."


def registrar_resposta(historico: list[Mensagem], pergunta: Mensagem, resposta: RespostaTutor) -> list[str]:
    """Anexa pergunta e resposta ao histórico, atualiza exercícios e trilha e grava tudo em disco.

    Devolve os avisos a mostrar ao aluno (etapa concluída, exercício salvo, trilha...).
    """
    estado_anterior = estado_atual(historico)
    id_anterior = historico[-1].get("exercicio_id") if historico else None
    trilha_anterior = historico[-1].get("trilha") if historico else None

    historico.append(pergunta)
    historico.append(
        {
            "role": "assistant",
            "content": resposta.texto,
            "calculos_latex": resposta.calculos,
            "estado": resposta.estado,
        }
    )

    avisos = [
        aviso_de_progresso(estado_anterior, resposta.estado, pergunta),
        registrar_exercicios(historico, pergunta, estado_anterior, id_anterior, resposta.exercicio_proposto),
        registrar_trilha(historico, pergunta, estado_anterior, trilha_anterior),
    ]
    salvar_historico(historico)
    return [a for a in avisos if a]
