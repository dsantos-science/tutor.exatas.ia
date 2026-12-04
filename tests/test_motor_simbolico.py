import pytest

from motor_simbolico import (
    TAMANHO_MAXIMO_EXPRESSAO,
    analisar_logica,
    operar_calculo_simbolico,
    resolver_equacao,
    verificar_resposta_aluno,
)


# ---------------------------------------------------------------- resolver_equacao
@pytest.mark.parametrize(
    ("equacao", "alvo", "esperado"),
    [
        ("x^2 - 5x + 6 = 0", "", "[{x: 2}, {x: 3}]"),
        ("2*x + 10 = 20", "", "[{x: 5}]"),
        ("x + y = 10; 2*x - y = 5", "", "[{x: 5, y: 5}]"),
        ("x^2 + 1", "", "[{x: -I}, {x: I}]"),  # sem '=' iguala a zero
    ],
)
def test_resolver_equacao(equacao, alvo, esperado):
    resultado = resolver_equacao(equacao, alvo)
    assert resultado["sucesso"]
    assert resultado["solucao_exata"] == esperado


@pytest.mark.parametrize(
    ("equacao", "alvo", "esperado"),
    [
        ("Q = m*c*T", "T", "[{T: Q/(c*m)}]"),
        ("S = S0 + v*t", "t", "[{t: (S - S0)/v}]"),
        ("N = 16*2^t", "t", "[{t: log(N/16)/log(2)}]"),
        ("C = 2*pi*r", "r", "[{r: C/(2*pi)}]"),
    ],
)
def test_letras_de_grandezas_fisicas_viram_variaveis(equacao, alvo, esperado):
    """Q, S, N e C colidiam com objetos internos do SymPy e quebravam o parser."""
    resultado = resolver_equacao(equacao, alvo)
    assert resultado["sucesso"], resultado.get("erro")
    assert resultado["solucao_exata"] == esperado


def test_equacao_com_dois_sinais_de_igual_da_erro_claro():
    resultado = resolver_equacao("x = 2 = 3")
    assert not resultado["sucesso"]
    assert "apenas um sinal" in resultado["erro"]


# ---------------------------------------------------------------- operar_calculo_simbolico
@pytest.mark.parametrize(
    ("expressao", "operacao", "parametro", "esperado"),
    [
        ("x^3*sin(x)", "derivada", "", "x**3*cos(x) + 3*x**2*sin(x)"),
        ("x^3", "derivada", "2", "6*x"),
        ("sin(x)/x", "limite", "0", "1"),
        ("1/x", "limite", "oo", "0"),
        ("x^2", "integral", "0, 3", "9"),
        ("x**2 - 1", "fatorar", "", "(x - 1)*(x + 1)"),
        ("(x+1)^2", "expandir", "", "x**2 + 2*x + 1"),
        ("log(8, 2)", "simplificar", "", "3"),
        ("abs(-3) + max(2, 5)", "simplificar", "", "8"),
        ("5!", "simplificar", "", "120"),
    ],
)
def test_operacoes_simbolicas(expressao, operacao, parametro, esperado):
    resultado = operar_calculo_simbolico(expressao, operacao=operacao, ponto_ou_limites=parametro)
    assert resultado["sucesso"], resultado.get("erro")
    assert resultado["solucao_exata"] == esperado


def test_integral_indefinida_mostra_constante():
    resultado = operar_calculo_simbolico("2*x", operacao="integral")
    assert resultado["solucao_exata"] == "x**2"
    assert resultado["solucao_latex"].endswith("+ C")


# ---------------------------------------------------------------- segurança do parser
@pytest.mark.parametrize(
    "malicioso",
    [
        "__import__('os').getcwd()",
        "x.__class__",
        "x.func",
        'sympify("1")',
        "S('x')",
        "lambda: 1",
        "[x for x in y]",
        "{1: 2}",
        "a\\b",
    ],
)
def test_parser_recusa_codigo_python(malicioso):
    """O parse_expr do SymPy usa eval: texto vindo do modelo não pode virar código."""
    resultado = operar_calculo_simbolico(malicioso)
    assert not resultado["sucesso"]
    assert "não permitido" in resultado["erro"]


def test_nomes_fora_da_lista_viram_variaveis_inofensivas():
    resultado = operar_calculo_simbolico("eval + open + exec")
    assert resultado["sucesso"]
    assert resultado["variaveis_detectadas"] == ["eval", "exec", "open"]


def test_parser_recusa_expressao_gigante():
    resultado = operar_calculo_simbolico("x+" * TAMANHO_MAXIMO_EXPRESSAO + "1")
    assert not resultado["sucesso"]
    assert "longa demais" in resultado["erro"]


# ---------------------------------------------------------------- verificar_resposta_aluno
@pytest.mark.parametrize(
    ("aluno", "esperada", "equivalente"),
    [
        ("10", "10", True),
        ("x = 2", "2", True),
        ("2 ou 3", "x = 2; x = 3", True),
        ("3, 2", "2 e 3", True),
        ("2", "2; 3", False),  # faltou uma solução
        ("3.14", "pi", True),  # arredondamento dentro de 1%
        ("3", "pi", False),
        ("2*x + 2 = 0", "x + 1 = 0", True),  # mesma equação multiplicada
        ("3*x^2", "3*x**2", True),
        ("2*x", "3*x", False),
    ],
)
def test_verificar_resposta_aluno(aluno, esperada, equivalente):
    resultado = verificar_resposta_aluno(aluno, esperada)
    assert resultado["sucesso"], resultado.get("erro")
    assert resultado["equivalente"] is equivalente


def test_tolerancia_zero_exige_valor_exato():
    assert not verificar_resposta_aluno("3.14", "pi", tolerancia_relativa=0)["equivalente"]


# ---------------------------------------------------------------- analisar_logica
@pytest.mark.parametrize(
    ("proposicao", "classificacao"),
    [
        ("(p -> q) & p -> q", "Tautologia"),  # modus ponens
        ("~(p & q) <-> (~p | ~q)", "Tautologia"),  # De Morgan
        ("p & ~p", "Contradição"),
        ("p -> q", "Contingência"),
        ("(p ∧ q) → p".replace("→", "->"), "Tautologia"),  # conectivos unicode
    ],
)
def test_analisar_logica(proposicao, classificacao):
    resultado = analisar_logica(proposicao)
    assert resultado["sucesso"], resultado.get("erro")
    assert resultado["classificacao"].startswith(classificacao)


def test_implicacao_associa_a_direita():
    # p -> (q -> p) é tautologia; (p -> q) -> p não é
    assert analisar_logica("p -> q -> p")["classificacao"].startswith("Tautologia")


@pytest.mark.parametrize("invalida", ["p & ", "p $ q", "(p & q", "a & b & c & d & e & f"])
def test_analisar_logica_rejeita_entrada_invalida(invalida):
    assert not analisar_logica(invalida)["sucesso"]
