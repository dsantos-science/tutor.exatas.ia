"""Leitura guiada da questão: marca no enunciado, com cores, o que se pede, os dados,
as condições escondidas e o ruído — para o aluno aprender a interpretar o problema.
"""

from html import escape

# tipo -> (rótulo, ícone), na ordem em que o aluno deve ler
TIPOS_DESTAQUE = {
    "pedido": ("O que se pede", "🟢"),
    "dado": ("Dados", "🔵"),
    "condicao": ("Condições escondidas", "🟡"),
    "ruido": ("Ruído (não precisa)", "⚪"),
}


def _posicoes(enunciado: str, destaques: list[dict]) -> list[tuple[int, int, dict]]:
    """Localiza os trechos (sem diferenciar maiúsculas) e resolve sobreposições.

    Os trechos longos são pintados primeiro e os curtos por cima: em
    "aceleração constante de 2 m/s²" (condição) com "2 m/s²" (dado) dentro,
    ficam as duas cores — a condição em volta e o dado no meio.
    """
    texto_min = enunciado.lower()
    encontrados = []
    for destaque in destaques:
        inicio = texto_min.find(destaque["trecho"].lower())
        if inicio >= 0:
            encontrados.append((inicio, inicio + len(destaque["trecho"]), destaque))

    marcas: list[dict | None] = [None] * len(enunciado)
    for inicio, fim, destaque in sorted(encontrados, key=lambda p: p[0] - p[1]):  # mais longo primeiro
        marcas[inicio:fim] = [destaque] * (fim - inicio)

    # Agrupa caracteres vizinhos com o mesmo destaque em trechos contínuos
    trechos: list[tuple[int, int, dict]] = []
    inicio = 0
    while inicio < len(marcas):
        marca, fim = marcas[inicio], inicio + 1
        while fim < len(marcas) and marcas[fim] is marca:
            fim += 1
        if marca is not None:
            trechos.append((inicio, fim, marca))
        inicio = fim
    return trechos


def enunciado_destacado_html(enunciado: str, destaques: list[dict]) -> str:
    """Enunciado em HTML com <mark> colorido em cada trecho-chave (nota no tooltip)."""
    partes, cursor = [], 0
    for inicio, fim, destaque in _posicoes(enunciado, destaques):
        partes.append(escape(enunciado[cursor:inicio]))
        nota = f' title="{escape(destaque["nota"])}"' if destaque["nota"] else ""
        partes.append(f'<mark class="dest dest-{destaque["tipo"]}"{nota}>{escape(enunciado[inicio:fim])}</mark>')
        cursor = fim
    partes.append(escape(enunciado[cursor:]))
    return "".join(partes).replace("\n", "<br>")


def legenda_html(destaques: list[dict]) -> str:
    """Grade com os trechos agrupados por tipo e a tradução de cada um para a matemática."""
    colunas = []
    for tipo, (rotulo, icone) in TIPOS_DESTAQUE.items():
        itens = [d for d in destaques if d["tipo"] == tipo]
        if not itens:
            continue
        linhas = "".join(
            f'<li><span class="dest dest-{tipo}">{escape(d["trecho"])}</span>'
            + (f' <span class="dest-seta">→</span> <code>{escape(d["nota"])}</code>' if d["nota"] else "")
            + "</li>"
            for d in itens
        )
        colunas.append(f'<div class="leg-col"><div class="leg-titulo">{icone} {rotulo}</div><ul>{linhas}</ul></div>')
    return f'<div class="leg-grade">{"".join(colunas)}</div>'
