"""Análise do aprendizado guiado: agrupa a conversa em problemas e mede o desempenho.

Funções puras sobre o histórico do chat (lista de mensagens alternando usuário e
assistente), sem dependência do Streamlit.
"""

from typing import Any

from tipos import Estado, Exercicio, Mensagem

DIFICULDADES = ["Automática", "Mais fácil", "Mesma", "Mais difícil"]

Par = tuple[Mensagem, Mensagem]


# ==========================================
# TEXTO
# ==========================================
def encurtar(texto: str, limite: int) -> str:
    """Corta o texto em `limite` caracteres, terminando com reticências."""
    return texto if len(texto) <= limite else texto[: limite - 3] + "..."


def texto_exibido(pergunta: Mensagem) -> str:
    """Pedidos de dica/trilha guardam a instrução ao tutor em 'content' e o texto amigável em 'exibir'."""
    return pergunta.get("exibir", pergunta["content"])


# ==========================================
# ESTRUTURA DA CONVERSA
# ==========================================
def pares_pergunta_resposta(historico: list[Mensagem]) -> list[Par]:
    """Agrupa o histórico (sempre usuário, assistente, ...) em pares."""
    return list(zip(historico[::2], historico[1::2], strict=False))


def estado_atual(historico: list[Mensagem]) -> Estado | None:
    """Estado das etapas registrado na última resposta do tutor."""
    return historico[-1].get("estado") if historico else None


def pergunta_abre_problema(pergunta: Mensagem) -> bool:
    """Pedidos de 'Me teste', de retomar exercício e da trilha sempre começam um problema novo."""
    return bool(pergunta.get("teste") or pergunta.get("retomar_id") or pergunta.get("trilha"))


def inicia_novo_problema(anterior: Estado | None, novo: Estado, pergunta: Mensagem | None = None) -> bool:
    """True se o estado `novo` (resposta a `pergunta`) começa um problema diferente do anterior."""
    return (
        (pergunta is not None and pergunta_abre_problema(pergunta))
        or anterior is None
        or anterior["concluido"]
        or anterior["etapas"] != novo["etapas"]
        or novo["etapa_atual"] < anterior["etapa_atual"]
    )


def mesma_etapa(a: Estado | None, b: Estado | None) -> bool:
    return bool(a and b) and a["etapas"] == b["etapas"] and a["etapa_atual"] == b["etapa_atual"]  # type: ignore[index]


def dicas_usadas(historico: list[Mensagem]) -> int:
    """Quantas dicas o aluno já pediu na etapa atual (zera quando a etapa muda)."""
    estado = estado_atual(historico)
    usadas = 0
    for pergunta, resposta in reversed(pares_pergunta_resposta(historico)):
        if not mesma_etapa(resposta.get("estado"), estado):
            break
        usadas += bool(pergunta.get("dica"))
        if pergunta_abre_problema(pergunta):
            break  # dicas de um problema anterior com etapas de mesmo nome não contam
    return usadas


def aviso_de_progresso(anterior: Estado | None, novo: Estado | None, pergunta: Mensagem) -> str | None:
    """Mensagem de parabéns se o aluno concluiu uma etapa ou o problema."""
    if not anterior or not novo or inicia_novo_problema(anterior, novo, pergunta):
        return None
    if novo["concluido"] and not anterior["concluido"]:
        return "🎉 Problema concluído! Veja seu resumo."
    if novo["etapa_atual"] > anterior["etapa_atual"]:
        return "✅ Etapa concluída! Muito bem!"
    return None


def _estado(resposta: Mensagem) -> Estado:
    """Estado de uma resposta dentro de um grupo (os grupos só contêm respostas com estado)."""
    return resposta["estado"]  # type: ignore[return-value]


def agrupar_problemas(historico: list[Mensagem]) -> list[list[Par]]:
    """Divide a conversa em problemas (sequências de pares com o mesmo plano de etapas).

    Pares sem estado (saudações, modo local) ficam de fora.
    """
    grupos: list[list[Par]] = []
    anterior = None
    for pergunta, resposta in pares_pergunta_resposta(historico):
        estado = resposta.get("estado")
        if not estado:
            continue
        if inicia_novo_problema(anterior, estado, pergunta):
            grupos.append([])
        grupos[-1].append((pergunta, resposta))
        anterior = estado
    return grupos


# ==========================================
# DESEMPENHO
# ==========================================
def estrelas(dicas: int, erros: int) -> int:
    """Nota de 1 a 3 conforme a ajuda necessária."""
    ajuda = dicas + erros
    if ajuda == 0:
        return 3
    return 2 if ajuda <= 2 else 1


def estatisticas_problema(grupo: list[Par]) -> dict:
    """Dicas, erros e acertos por etapa de um problema, além do resumo do tutor."""
    estado_final = _estado(grupo[-1][1])
    movimentos = estado_final.get("movimentos") or [""] * len(estado_final["etapas"])
    por_etapa: list[dict[str, Any]] = [
        {"etapa": nome, "movimento": movimento, "dicas": 0, "erros": 0, "acertos": 0}
        for nome, movimento in zip(estado_final["etapas"], movimentos, strict=False)
    ]

    etapa = 1  # etapa em que o aluno estava ao enviar cada mensagem
    for pergunta, resposta in grupo:
        registro = por_etapa[min(etapa, len(por_etapa)) - 1]
        registro["dicas"] += bool(pergunta.get("dica"))
        for calc in resposta.get("calculos_latex", []):
            if "equivalente" in calc:
                registro["acertos" if calc["equivalente"] else "erros"] += 1
        etapa = _estado(resposta)["etapa_atual"]

    dicas = sum(r["dicas"] for r in por_etapa)
    erros = sum(r["erros"] for r in por_etapa)
    return {
        "titulo": texto_exibido(grupo[0][0]),
        "materia": estado_final.get("materia", ""),
        "concluido": estado_final["concluido"],
        "por_etapa": por_etapa,
        "dicas": dicas,
        "erros": erros,
        "estrelas": estrelas(dicas, erros),
        "conceitos": estado_final.get("conceitos", []),
        "revisar": estado_final.get("revisar", []),
    }


def problemas_da_sessao(historico: list[Mensagem]) -> list[dict]:
    return [estatisticas_problema(g) for g in agrupar_problemas(historico)]


def habilidades_da_sessao(problemas: list[dict], movimentos: tuple[str, ...]) -> list[dict]:
    """Soma, por movimento de raciocínio, quantas etapas foram treinadas e quanta ajuda foi necessária."""
    totais: dict[str, dict[str, Any]] = {m: {"movimento": m, "etapas": 0, "dicas": 0, "erros": 0} for m in movimentos}
    for problema in problemas:
        for etapa in problema["por_etapa"]:
            if etapa["movimento"] in totais:
                registro = totais[etapa["movimento"]]
                registro["etapas"] += 1
                registro["dicas"] += etapa["dicas"]
                registro["erros"] += etapa["erros"]
    return [t for t in totais.values() if t["etapas"]]


def leitura_do_problema_atual(historico: list[Mensagem]) -> tuple[str, list]:
    """(enunciado, destaques) do problema em andamento, para a leitura guiada colorida."""
    grupos = agrupar_problemas(historico)
    if not grupos:
        return "", []
    enunciado = next((r["enunciado"] for _, r in grupos[-1] if r.get("enunciado")), "")
    destaques = next((_estado(r)["destaques"] for _, r in grupos[-1] if _estado(r).get("destaques")), [])
    return enunciado, destaques


def conceitos_do_problema_atual(historico: list[Mensagem]) -> tuple[str, list]:
    """(matéria, conceitos-chave) mais recentes do problema em andamento ou recém-concluído."""
    grupos = agrupar_problemas(historico)
    if not grupos:
        return "", []
    for _, resposta in reversed(grupos[-1]):
        estado = _estado(resposta)
        if estado.get("conceitos_chave"):
            return estado.get("materia", ""), estado["conceitos_chave"]
    return _estado(grupos[-1][-1][1]).get("materia", ""), []


def problema_recem_concluido(historico: list[Mensagem]) -> dict | None:
    """Estatísticas do problema se a última resposta do tutor acabou de concluí-lo."""
    estado = estado_atual(historico)
    if not estado or not estado["concluido"]:
        return None
    grupos = agrupar_problemas(historico)
    return estatisticas_problema(grupos[-1]) if grupos else None


# ==========================================
# PEDIDOS AO PROFESSOR
# ==========================================
def montar_pedido_retomar(exercicio: Exercicio) -> Mensagem:
    """Pedido para retomar um exercício do banco do zero."""
    return {
        "role": "user",
        "content": f"[RETOMAR EXERCÍCIO — vamos resolver do início] {exercicio['enunciado']}",
        "exibir": f"↩️ Retomar exercício: {encurtar(exercicio['enunciado'], 80)}",
        "retomar_id": exercicio["id"],
    }


def dificuldade_adaptativa(estatisticas: dict) -> str:
    """Sugere a dificuldade do próximo problema conforme o desempenho."""
    return {3: "Mais difícil", 2: "Mesma", 1: "Mais fácil"}[estatisticas["estrelas"]]


def montar_pedido_teste(estatisticas: dict, escolha: str) -> Mensagem:
    """Pedido do modo 'Me teste': problema novo sobre os mesmos conceitos."""
    dificuldade = dificuldade_adaptativa(estatisticas) if escolha == "Automática" else escolha
    conceitos = ", ".join(estatisticas["conceitos"]) or estatisticas["titulo"]
    sufixo = " (automática)" if escolha == "Automática" else ""
    return {
        "role": "user",
        "content": (
            f"[ME TESTE — crie um problema novo sobre: {conceitos}. "
            f"Dificuldade em relação ao anterior: {dificuldade.lower()}.]"
        ),
        "exibir": f"🎯 Me teste — dificuldade: {dificuldade.lower()}{sufixo}",
        "teste": True,
    }
