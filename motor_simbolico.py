"""Motor de cálculo simbólico (SymPy), independente da interface.

As funções públicas retornam dicionários serializáveis para poderem ser usadas
diretamente como ferramentas (Function Calling) pelo Gemini.

Segurança: o texto das expressões vem do aluno e do modelo (que lê enunciados colados),
e o `parse_expr` do SymPy usa `eval` por baixo. Por isso toda expressão passa por
`_validar_expressao` e é avaliada num namespace mínimo, sem builtins do Python.
"""

import re
from itertools import product

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication,
    parse_expr,
    standard_transformations,
)

TRANSFORMACOES_SYMPY = (*standard_transformations, implicit_multiplication, convert_xor)

TAMANHO_MAXIMO_EXPRESSAO = 1000

# Nomes do SymPy que podem aparecer numa expressão. Qualquer outro nome vira uma variável
# (Symbol): assim Q, S, N, C, beta... funcionam como grandezas físicas em vez de colidir
# com objetos internos do SymPy, e funções que leem texto (sympify, S, latex...) ficam de fora.
# fmt: off
_NOMES_PERMITIDOS = (
    # usados pelas transformações do parser
    "Symbol", "Integer", "Float", "Rational", "Function", "factorial", "factorial2",
    # constantes
    "pi", "E", "I", "oo", "zoo", "nan",
    # funções elementares
    "sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos", "atan", "acot", "atan2",
    "sinh", "cosh", "tanh", "coth", "asinh", "acosh", "atanh",
    "exp", "log", "ln", "sqrt", "cbrt", "root", "Abs", "sign", "floor", "ceiling",
    "binomial", "Max", "Min", "Mod", "Sum", "Product",
)
# fmt: on
_NAMESPACE_SEGURO: dict = {nome: getattr(sp, nome) for nome in _NOMES_PERMITIDOS}
_NAMESPACE_SEGURO |= {"abs": sp.Abs, "max": sp.Max, "min": sp.Min, "__builtins__": {}}

# Dunder, aspas, barra invertida, acesso a atributo (x.algo), colchetes/chaves, lambda...
_PADRAO_PROIBIDO = re.compile(r"__|['\"`\\]|\.\s*[A-Za-z_]|[\[\]{}@:;]|\blambda\b")

# Alias aceito -> operação canônica
ALIASES_OPERACAO = {
    "derivada": "derivada",
    "diff": "derivada",
    "derivar": "derivada",
    "integral": "integral",
    "integrate": "integral",
    "integrar": "integral",
    "limite": "limite",
    "limit": "limite",
    "fatorar": "fatorar",
    "factor": "fatorar",
    "expandir": "expandir",
    "expand": "expandir",
    "simplificar": "simplificar",
}


# ==========================================
# UTILITÁRIOS
# ==========================================
def _validar_expressao(texto: str) -> None:
    """Recusa o que não é matemática antes de chegar ao `eval` do parser."""
    if len(texto) > TAMANHO_MAXIMO_EXPRESSAO:
        raise ValueError(f"Expressão longa demais (máximo de {TAMANHO_MAXIMO_EXPRESSAO} caracteres).")
    if proibido := _PADRAO_PROIBIDO.search(texto):
        raise ValueError(f"Símbolo não permitido numa expressão matemática: '{proibido.group(0)}'.")


def _parse(texto_expr: str) -> sp.Expr:
    """Converte string matemática (suportando 2x, v0, x1 e ^) em expressão SymPy."""
    texto = texto_expr.strip()
    _validar_expressao(texto)
    return parse_expr(
        texto.replace("^", "**"),
        global_dict=dict(_NAMESPACE_SEGURO),  # cópia: o parser pode escrever no dicionário
        transformations=TRANSFORMACOES_SYMPY,
    )


def _ordenar_simbolos(simbolos) -> list:
    return sorted(simbolos, key=lambda s: s.name)


def _erro(mensagem: str) -> dict:
    return {"sucesso": False, "erro": mensagem}


def _equacao_de_bloco(bloco: str) -> tuple[sp.Eq, str]:
    """Converte 'a = b' (ou 'a', igualado a zero) em (Eq, LaTeX)."""
    partes = bloco.split("=") if "=" in bloco else [bloco, "0"]
    if len(partes) != 2:
        raise ValueError(f"Formato inválido na equação '{bloco}'. Use apenas um sinal '=' por equação.")
    esq, dir_ = _parse(partes[0]), _parse(partes[1])
    return sp.Eq(esq, dir_), f"{sp.latex(esq)} = {sp.latex(dir_)}"


def _formatar_solucoes_latex(solucoes: list[dict]) -> str:
    if not solucoes:
        return r"\emptyset \text{ (Sem solução no domínio analisado)}"
    alternativas = [", \\quad ".join(f"{sp.latex(k)} = {sp.latex(v)}" for k, v in sol.items()) for sol in solucoes]
    return r" \quad \text{ou} \quad ".join(alternativas)


# ==========================================
# FERRAMENTAS (expostas ao Gemini)
# ==========================================
def resolver_equacao(equacao_str: str, variavel_alvo: str = "") -> dict:
    """Resolve uma equação algébrica ou um sistema de equações simbolicamente usando SymPy.

    Args:
        equacao_str: A equação (ex: '2*x + 10 = 20' ou 'x^2 - 5*x + 6 = 0') ou sistema de
            equações separadas por ponto e vírgula (ex: 'x + y = 10; 2*x - y = 5').
            Se nenhum sinal '=' for informado, assume-se que a expressão é igualada a zero.
        variavel_alvo: Nome opcional da variável a isolar (ex: 'x', 't', 'v'). Se vazio,
            detecta automaticamente todas as variáveis livres da equação.

    Returns:
        Dicionário contendo a equação formatada em LaTeX, as variáveis detectadas,
        as soluções exatas e a representação das soluções em LaTeX.
    """
    try:
        blocos = [b.strip() for b in equacao_str.replace("\n", ";").split(";") if b.strip()]
        equacoes, latex_equacoes = [], []
        for bloco in blocos:
            eq, eq_latex = _equacao_de_bloco(bloco)
            equacoes.append(eq)
            latex_equacoes.append(eq_latex)

        simbolos = _ordenar_simbolos(set().union(*(eq.free_symbols for eq in equacoes)))
        if not simbolos:
            return _erro("Nenhuma variável simbólica foi detectada na equação.")

        if variavel_alvo.strip():
            alvo = sp.Symbol(variavel_alvo.strip())
        elif len(equacoes) == 1:
            alvo = simbolos[0]
        else:
            alvo = simbolos

        solucoes = sp.solve(equacoes, alvo, dict=True)

        if len(latex_equacoes) == 1:
            equacao_latex = latex_equacoes[0]
        else:
            linhas = r" \\ ".join(latex_equacoes)
            equacao_latex = rf"\begin{{cases}} {linhas} \end{{cases}}"

        return {
            "sucesso": True,
            "tipo": "Equação / Sistema Algébrico",
            "entrada_original": equacao_str,
            "variaveis_detectadas": [str(s) for s in simbolos],
            "variavel_resolvida": str(alvo),
            "equacao_latex": equacao_latex,
            "solucao_exata": str(solucoes),
            "solucao_latex": _formatar_solucoes_latex(solucoes),
        }

    except ValueError as e:
        return _erro(str(e))
    except Exception as e:
        return _erro(f"Erro no cálculo simbólico de equação: {e}")


def operar_calculo_simbolico(
    expressao_str: str,
    operacao: str = "simplificar",
    variavel: str = "",
    ponto_ou_limites: str = "",
) -> dict:
    """Executa operações de Cálculo Diferencial e Integral ou Álgebra Simbólica via SymPy.

    Args:
        expressao_str: A expressão matemática a ser processada (ex: 'x^3 + 2*x', 'sin(x)/x').
        operacao: Tipo de operação desejada. Valores aceitos:
            - 'derivada': Calcula a derivada da expressão em relação à variável.
            - 'integral': Calcula a integral indefinida ou definida (se `ponto_ou_limites` for 'a, b').
            - 'limite': Calcula o limite da expressão quando a variável tende a `ponto_ou_limites`.
            - 'fatorar': Fatora o polinômio ou expressão algébrica.
            - 'expandir': Expande produtos notáveis e polinômios.
            - 'simplificar': Simplifica a expressão algébrica ou trigonométrica.
        variavel: Variável em relação à qual derivar, integrar ou aplicar o limite (ex: 'x', 't').
            Se vazio, detecta automaticamente a primeira variável livre.
        ponto_ou_limites: Para 'limite', informe o ponto para onde a variável tende (ex: '0', 'oo' para infinito).
            Para 'integral' definida, informe os limites inferior e superior separados por vírgula (ex: '0, pi').
            Para 'derivada' de ordem superior, informe a ordem inteira (ex: '2' para segunda derivada).

    Returns:
        Dicionário contendo a expressão original em LaTeX, a operação realizada e o resultado exato em LaTeX.
    """
    try:
        expr = _parse(expressao_str)
        simbolos = _ordenar_simbolos(expr.free_symbols)

        if variavel.strip():
            var = sp.Symbol(variavel.strip())
        else:
            var = simbolos[0] if simbolos else sp.Symbol("x")

        op = ALIASES_OPERACAO.get(operacao.strip().lower(), "simplificar")
        parametro = ponto_ou_limites.strip()
        expr_latex = sp.latex(expr)
        var_latex = sp.latex(var)
        sufixo_resultado = ""

        if op == "derivada":
            ordem = int(parametro) if parametro.isdigit() else 1
            resultado = sp.diff(expr, var, ordem)
            potencia = "" if ordem == 1 else f"^{ordem}"
            enunciado = rf"\frac{{d{potencia}}}{{d{var_latex}{potencia}}}\left({expr_latex}\right)"

        elif op == "integral":
            if "," in parametro:
                lim_inf, lim_sup = (_parse(p) for p in parametro.split(",", 1))
                resultado = sp.integrate(expr, (var, lim_inf, lim_sup))
                enunciado = (
                    rf"\int_{{{sp.latex(lim_inf)}}}^{{{sp.latex(lim_sup)}}} "
                    rf"\left({expr_latex}\right) \, d{var_latex}"
                )
            else:
                resultado = sp.integrate(expr, var)
                enunciado = rf"\int \left({expr_latex}\right) \, d{var_latex}"
                sufixo_resultado = " + C"

        elif op == "limite":
            tende_a = _parse(parametro) if parametro else sp.Integer(0)
            resultado = sp.limit(expr, var, tende_a)
            enunciado = rf"\lim_{{{var_latex} \to {sp.latex(tende_a)}}} \left({expr_latex}\right)"

        else:
            funcao, rotulo = {
                "fatorar": (sp.factor, "Fatoração"),
                "expandir": (sp.expand, "Expansão"),
                "simplificar": (sp.simplify, "Simplificação"),
            }[op]
            resultado = funcao(expr)
            enunciado = rf"\text{{{rotulo} de }} \left({expr_latex}\right)"

        return {
            "sucesso": True,
            "tipo": f"Cálculo Simbólico ({op.capitalize()})",
            "entrada_original": expressao_str,
            "variaveis_detectadas": [str(s) for s in simbolos] or [str(var)],
            "equacao_latex": enunciado,
            "solucao_exata": str(resultado),
            "solucao_latex": f"{enunciado} = {sp.latex(resultado)}{sufixo_resultado}",
        }

    except Exception as e:
        return _erro(f"Erro na operação simbólica '{operacao}': {e}")


def _separar_itens(texto: str) -> list[str]:
    """Separa '2, 3', '2; 3', '2 ou 3' ou '2 e 3' em itens, sem quebrar vírgulas dentro de parênteses."""
    # Só separa 'ou'/'e' entre dois valores, para não quebrar expressões como 'm * e * v'
    texto = re.sub(r"(?<=[\w)\]])\s+(?:ou|e)\s+(?=[\w(\[-])", ";", texto)
    itens, atual, profundidade = [], "", 0
    for caractere in texto:
        if caractere in "([{":
            profundidade += 1
        elif caractere in ")]}":
            profundidade -= 1
        if caractere in ",;" and profundidade == 0:
            itens.append(atual)
            atual = ""
        else:
            atual += caractere
    itens.append(atual)
    return [i.strip() for i in itens if i.strip()]


def _normalizar_item(texto: str) -> tuple[sp.Expr, bool]:
    """'v = 10' vira o valor 10; 'a = b' geral vira a - b (equação); '10' fica 10."""
    if "=" not in texto:
        return _parse(texto), False
    esq, dir_ = (_parse(p) for p in texto.split("=", 1))
    if isinstance(esq, sp.Symbol):
        return dir_, False
    return esq - dir_, True


def _itens_equivalentes(a: sp.Expr, b: sp.Expr, equacao: bool, tolerancia: float) -> bool:
    diferenca = sp.simplify(a - b)
    if diferenca == 0:
        return True
    if diferenca.is_number and b.is_number:
        return abs(complex(sp.N(diferenca))) <= tolerancia * max(1.0, abs(complex(sp.N(b))))
    if equacao and b != 0:
        razao = sp.simplify(a / b)
        return bool(razao.is_number) and razao != 0
    return False


def verificar_resposta_aluno(
    resposta_aluno: str,
    resposta_esperada: str,
    tolerancia_relativa: float = 0.01,
) -> dict:
    """Confere se a resposta do aluno é matematicamente equivalente à resposta correta.

    Use sempre que o aluno enviar um valor, expressão ou equação como resposta de uma etapa.
    Obtenha antes a resposta correta com `resolver_equacao` ou `operar_calculo_simbolico`.

    Args:
        resposta_aluno: O que o aluno respondeu, sem unidades (ex: '10', 'x = 2', '3*x^2', '2, 3').
            Várias soluções podem ser separadas por vírgula, ponto e vírgula, 'ou' ou 'e'.
        resposta_esperada: A resposta correta no mesmo formato (ex: '10', 'x = 2', '3*x**2', '2; 3').
        tolerancia_relativa: Erro relativo aceito em respostas numéricas arredondadas
            (padrão 0.01 = 1%). Use 0 para exigir valor exato.

    Returns:
        Dicionário com 'equivalente' (True/False) e a comparação em LaTeX.
    """
    try:
        itens_aluno = [_normalizar_item(i) for i in _separar_itens(resposta_aluno)]
        itens_esperados = [_normalizar_item(i) for i in _separar_itens(resposta_esperada)]
        if not itens_aluno or not itens_esperados:
            return _erro("Resposta do aluno ou resposta esperada vazia.")

        def contido(origem, destino):
            return all(
                any(_itens_equivalentes(a, b, eq_a or eq_b, tolerancia_relativa) for b, eq_b in destino)
                for a, eq_a in origem
            )

        equivalente = contido(itens_aluno, itens_esperados) and contido(itens_esperados, itens_aluno)
        simbolos = set().union(*(e.free_symbols for e, _ in itens_aluno + itens_esperados))

        def latex(itens):
            return ", ".join(sp.latex(e) for e, _ in itens)

        return {
            "sucesso": True,
            "tipo": "Verificação da Resposta do Aluno",
            "entrada_original": f"{resposta_aluno} | {resposta_esperada}",
            "variaveis_detectadas": [str(s) for s in _ordenar_simbolos(simbolos)] or ["—"],
            "equivalente": equivalente,
            "equacao_latex": rf"{latex(itens_aluno)} \overset{{?}}{{=}} {latex(itens_esperados)}",
            "solucao_exata": "correto" if equivalente else "incorreto",
            "solucao_latex": r"\checkmark \ \text{Correto}" if equivalente else r"\times \ \text{Incorreto}",
        }

    except Exception as e:
        return _erro(f"Erro ao verificar a resposta do aluno: {e}")


TOKENS_LOGICA = re.compile(r"\s*(<->|<=>|->|=>|[~!¬&∧|∨()]|[A-Za-z_]\w*)")


def _parse_logica(texto: str):
    """Converte proposições ('p -> q', '~p & q', 'p <-> q') em expressão lógica SymPy.

    Precedência da lógica (do mais forte ao mais fraco): ~, &, |, ->, <->.
    O '->' associa à direita: 'p -> q -> r' = 'p -> (q -> r)'.
    """
    tokens, posicao = [], 0
    texto = texto.strip()
    while posicao < len(texto):
        encontrado = TOKENS_LOGICA.match(texto, posicao)
        if not encontrado:
            raise ValueError(f"símbolo inesperado em '{texto[posicao:]}'")
        tokens.append(encontrado.group(1))
        posicao = encontrado.end()

    sinonimos = {"<=>": "<->", "=>": "->", "!": "~", "¬": "~", "∧": "&", "∨": "|"}
    tokens = [sinonimos.get(t, t) for t in tokens]
    indice = 0

    def ver():
        return tokens[indice] if indice < len(tokens) else None

    def consumir(esperado=None):
        nonlocal indice
        token = ver()
        if token is None:
            raise ValueError(f"a expressão terminou antes de '{esperado or 'uma proposição'}'")
        if esperado and token != esperado:
            raise ValueError(f"esperava '{esperado}' e encontrei '{token}'")
        indice += 1
        return token

    def equivalencia():
        expr = implicacao()
        while ver() == "<->":
            consumir()
            expr = sp.Equivalent(expr, implicacao())
        return expr

    def implicacao():
        expr = disjuncao()
        if ver() == "->":
            consumir()
            return sp.Implies(expr, implicacao())
        return expr

    def disjuncao():
        expr = conjuncao()
        while ver() == "|":
            consumir()
            expr = sp.Or(expr, conjuncao())
        return expr

    def conjuncao():
        expr = negacao()
        while ver() == "&":
            consumir()
            expr = sp.And(expr, negacao())
        return expr

    def negacao():
        if ver() == "~":
            consumir()
            return sp.Not(negacao())
        if ver() == "(":
            consumir()
            expr = equivalencia()
            consumir(")")
            return expr
        nome = consumir()
        if nome in {"True", "V"}:
            return sp.true
        if nome in {"False", "F"}:
            return sp.false
        if not re.fullmatch(r"[A-Za-z_]\w*", nome):
            raise ValueError(f"esperava uma proposição e encontrei '{nome}'")
        return sp.Symbol(nome)

    expr = equivalencia()
    if ver() is not None:
        raise ValueError(f"sobrou '{' '.join(tokens[indice:])}' no fim da expressão")
    return expr


def analisar_logica(expressao: str) -> dict:
    """Monta a tabela-verdade de uma proposição lógica e a classifica (tautologia, contradição ou contingência).

    Use para conectivos, equivalências, tautologias e validade de argumentos.
    Para testar se um argumento é válido, analise '(premissa1 & premissa2) -> conclusao':
    o argumento é válido se e somente se essa proposição for tautologia.

    Args:
        expressao: Proposição com variáveis minúsculas e os conectivos:
            '~' (não), '&' (e), '|' (ou), '->' (se... então), '<->' (se e somente se).
            Ex: '(p -> q) & p -> q', '~(p & q) <-> (~p | ~q)'.

    Returns:
        Dicionário com a tabela-verdade em LaTeX, a forma simplificada e a classificação.
    """
    try:
        expr = _parse_logica(expressao)
        variaveis = _ordenar_simbolos(expr.free_symbols)
        if not variaveis:
            return _erro("Nenhuma proposição (p, q, r...) encontrada na expressão.")
        if len(variaveis) > 5:
            return _erro("Use no máximo 5 proposições para a tabela-verdade.")

        linhas, resultados = [], []
        for valores in product([True, False], repeat=len(variaveis)):
            resultado = bool(expr.subs(dict(zip(variaveis, valores, strict=True))))
            resultados.append(resultado)
            celulas = ["V" if v else "F" for v in (*valores, resultado)]
            linhas.append(" & ".join(celulas))

        if all(resultados):
            classificacao = "Tautologia (sempre verdadeira)"
        elif not any(resultados):
            classificacao = "Contradição (sempre falsa)"
        else:
            classificacao = "Contingência (depende dos valores)"

        cabecalho = " & ".join(sp.latex(v) for v in variaveis) + f" & {sp.latex(expr)}"
        colunas = "c" * len(variaveis) + "|c"
        corpo = r" \\ ".join(linhas)
        tabela = rf"\begin{{array}}{{{colunas}}} {cabecalho} \\ \hline {corpo} \end{{array}}"
        simplificada = sp.simplify_logic(expr)

        return {
            "sucesso": True,
            "tipo": "Lógica Proposicional",
            "entrada_original": expressao,
            "variaveis_detectadas": [str(v) for v in variaveis],
            "classificacao": classificacao,
            "equacao_latex": tabela,
            "solucao_exata": f"{classificacao}; forma simplificada: {simplificada}",
            "solucao_latex": rf"\text{{{classificacao}}} \qquad \text{{Forma simplificada: }} {sp.latex(simplificada)}",
        }

    except Exception as e:
        return _erro(f"Erro ao analisar a proposição lógica: {e}")


FERRAMENTAS = [resolver_equacao, operar_calculo_simbolico, verificar_resposta_aluno, analisar_logica]
