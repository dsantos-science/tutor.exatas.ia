"""Trilha de Matemática do básico ao avançado: aula do conceito → questão no estilo de uma banca.

O progresso fica em 'dados/trilha.json'.
"""

from memoria import caminho, gravar_json, ler_json
from tipos import Mensagem

ARQUIVO_TRILHA = "trilha.json"

BANCAS = ["Qualquer banca", "ENEM", "FUVEST", "UNICAMP", "ITA / IME", "Cebraspe", "FGV", "Vunesp", "FCC", "OBMEP"]

# (nível, [(id, nome, ideia central que o aluno deve entender — não decorar)])
# fmt: off
NIVEIS = [
    ("1 · Fundamentos", [
        ("expressoes", "Expressões numéricas", "por que existe uma ordem nas operações"),
        ("fracoes", "Frações", "fração como parte de um todo e como divisão"),
        ("porcentagem", "Porcentagem", "porcentagem como fração de 100 e fator multiplicativo"),
        ("proporcao", "Razão, proporção e regra de três", "grandezas direta e inversamente proporcionais"),
        ("potencias", "Potências e raízes", "potência como multiplicação repetida e raiz como operação inversa"),
    ]),
    ("2 · Álgebra", [
        ("eq1grau", "Equação do 1º grau", "a balança: operações iguais nos dois lados mantêm o equilíbrio"),
        ("sistemas", "Sistemas de equações", "duas condições simultâneas e o ponto que satisfaz ambas"),
        ("fatoracao", "Produtos notáveis e fatoração", "a área de quadrados e retângulos explicando (a+b)²"),
        ("eq2grau", "Equação do 2º grau", "completar quadrados e de onde vem a fórmula de Bhaskara"),
        ("inequacoes", "Inequações", "intervalos de solução e por que o sinal inverte ao multiplicar por negativo"),
    ]),
    ("3 · Funções", [
        ("funcao", "Conceito de função", "uma regra que associa cada entrada a uma única saída"),
        ("afim", "Função afim", "taxa de variação constante e o significado de a e b"),
        ("quadratica", "Função quadrática", "parábola, vértice e problemas de máximo e mínimo"),
        ("exponencial", "Função exponencial", "crescimento por fator multiplicativo constante"),
        ("logaritmo", "Logaritmo", "o expoente que procuramos: log como inversa da exponencial"),
    ]),
    ("4 · Geometria e Trigonometria", [
        ("semelhanca", "Semelhança e Teorema de Tales", "proporção entre lados de figuras com a mesma forma"),
        ("pitagoras", "Teorema de Pitágoras", "a demonstração por áreas e quando ele se aplica"),
        ("areas", "Áreas de figuras planas", "decompor figuras em retângulos e triângulos"),
        ("trigonometria", "Trigonometria no triângulo retângulo", "seno e cosseno como razões de semelhança"),
        ("espacial", "Geometria espacial", "volume como área da base vezes altura (princípio de Cavalieri)"),
    ]),
    ("5 · Contagem, Probabilidade e Estatística", [
        ("contagem", "Princípio fundamental da contagem", "árvore de possibilidades e multiplicação de escolhas"),
        ("combinatoria", "Arranjos e combinações", "quando a ordem importa e quando não importa"),
        ("probabilidade", "Probabilidade", "casos favoráveis sobre casos possíveis igualmente prováveis"),
        ("estatistica", "Média, mediana e moda", "qual medida representa melhor cada conjunto de dados"),
        ("progressoes", "Progressões (PA e PG)", "somar uma constante vs. multiplicar por uma constante"),
    ]),
    ("6 · Avançado", [
        ("matrizes", "Matrizes e determinantes", "tabelas que transformam e resolvem sistemas"),
        ("geoanalitica", "Geometria analítica", "traduzir figuras em equações no plano cartesiano"),
        ("complexos", "Números complexos", "a unidade imaginária como rotação de 90° no plano"),
        ("limites", "Limites", "o valor do qual a função se aproxima, mesmo sem chegar"),
        ("derivadas", "Derivadas", "a taxa de variação instantânea como inclinação da reta tangente"),
    ]),
]
# fmt: on

CONCEITOS = [
    {"id": cid, "nome": nome, "ideia": ideia, "nivel": nivel} for nivel, itens in NIVEIS for cid, nome, ideia in itens
]
POR_ID = {c["id"]: c for c in CONCEITOS}

# situação de cada conceito no progresso
SITUACAO_TRILHA = {
    "novo": "⚪",
    "aula": "📖",  # aula concluída, falta a questão
    "dominado": "✅",  # questão de banca concluída
}


# ---- Progresso ---------------------------------------------------------------------
def carregar_progresso() -> dict:
    """{"banca": str, "conceitos": {id: {"situacao", "questoes", "estrelas"}}}"""
    progresso = ler_json(caminho(ARQUIVO_TRILHA), {})
    progresso.setdefault("banca", BANCAS[0])
    progresso.setdefault("conceitos", {})
    return progresso


def salvar_progresso(progresso: dict) -> None:
    gravar_json(caminho(ARQUIVO_TRILHA), progresso)


def situacao(progresso: dict, conceito_id: str) -> dict:
    return progresso["conceitos"].get(conceito_id, {"situacao": "novo", "questoes": 0, "estrelas": None})


def proximo_recomendado(progresso: dict) -> dict | None:
    """Primeiro conceito, na ordem da trilha, que ainda não foi dominado."""
    return next((c for c in CONCEITOS if situacao(progresso, c["id"])["situacao"] != "dominado"), None)


def registrar_conclusao(progresso: dict, conceito_id: str, fase: str, estrelas: int | None) -> None:
    """Aula concluída → 'aula'; questão concluída → 'dominado' (guarda a melhor nota)."""
    atual = dict(situacao(progresso, conceito_id))
    if fase == "aula" and atual["situacao"] == "novo":
        atual["situacao"] = "aula"
    elif fase == "questao":
        atual["situacao"] = "dominado"
        atual["questoes"] += 1
        if estrelas:
            atual["estrelas"] = max(atual["estrelas"] or 0, estrelas)
    progresso["conceitos"][conceito_id] = atual


# ---- Pedidos ao professor ----------------------------------------------------------
def montar_pedido_aula(conceito: dict) -> Mensagem:
    mensagem = (
        f"[TRILHA-AULA — conceito: {conceito['nome']} (nível {conceito['nivel']}). "
        f"Ideia central a construir: {conceito['ideia']}.]"
    )
    return {
        "role": "user",
        "content": mensagem,
        "exibir": f"📖 Aula: {conceito['nome']}",
        "trilha": {"conceito": conceito["id"], "fase": "aula"},
    }


def montar_pedido_questao(conceito: dict, banca: str) -> Mensagem:
    estilo = "de qualquer banca brasileira (escolha a que combinar)" if banca == BANCAS[0] else f"no estilo {banca}"
    mensagem = (
        f"[TRILHA-QUESTAO — crie uma questão inédita {estilo} sobre: {conceito['nome']} "
        f"(ideia central: {conceito['ideia']}).]"
    )
    return {
        "role": "user",
        "content": mensagem,
        "exibir": f"📝 Questão de banca ({banca}): {conceito['nome']}",
        "trilha": {"conceito": conceito["id"], "fase": "questao"},
    }


def pedido_do_proximo_passo(progresso: dict, conceito: dict) -> Mensagem:
    """Aula se o conceito é novo; senão, questão de banca."""
    if situacao(progresso, conceito["id"])["situacao"] == "novo":
        return montar_pedido_aula(conceito)
    return montar_pedido_questao(conceito, progresso["banca"])
