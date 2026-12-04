"""Cérebro pedagógico: Gemini com Function Calling (SDK google-genai) ou modo local com SymPy."""

import functools
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors, types

from leitura import TIPOS_DESTAQUE
from motor_simbolico import (
    FERRAMENTAS,
    analisar_logica,
    operar_calculo_simbolico,
    resolver_equacao,
)
from tipos import ConceitoChave, Destaque, Estado, ExercicioProposto, Mensagem

log = logging.getLogger(__name__)

# O prompt fica num arquivo próprio para ser revisado e versionado como texto
SYSTEM_PROMPT = Path(__file__).with_name("prompts").joinpath("professor.md").read_text(encoding="utf-8")

# Usada só se não for possível consultar a lista de modelos da chave
MODELOS_PADRAO = ["gemini-flash-latest", "gemini-2.5-flash", "gemini-2.5-pro"]

# Modelos de chat: 'gemini-<versão>-flash|pro...' (ex: gemini-3.5-flash, gemini-3.1-pro-preview)
PADRAO_MODELO_CHAT = re.compile(r"^gemini-(\d+(?:\.\d+)?)-(flash|pro)(.*)$")

# Apelidos que sempre apontam para a versão estável mais nova
APELIDOS_MODELO = ("gemini-flash-latest", "gemini-pro-latest")

# Variantes especializadas que não servem para o chat com ferramentas
TERMOS_EXCLUIDOS = ("tts", "image", "embedding", "audio", "live", "transcribe", "computer-use")

# Quantas mensagens anteriores vão como contexto ao modelo. O histórico em disco cresce sem
# limite; mandar tudo a cada pergunta deixaria as respostas cada vez mais lentas e caras.
MAX_MENSAGENS_CONTEXTO = 40

# Limite de chamadas de ferramenta por resposta (evita laços de Function Calling)
MAX_CHAMADAS_FERRAMENTA = 12

# Palavra-chave no texto do usuário -> operação do motor simbólico (modo local)
PALAVRAS_OPERACAO = [
    ("derivada", "derivada"),
    ("derive", "derivada"),
    ("integral", "integral"),
    ("integre", "integral"),
    ("limite", "limite"),
    ("fatore", "fatorar"),
    ("simplifique", "simplificar"),
]

DICA_API = (
    "*💡 Dica: Insira sua chave da API do Gemini na barra lateral para ativar o "
    "aprendizado guiado por etapas com Function Calling automático.*"
)

MATERIAS = ("Matemática", "Física", "Lógica", "Estatística")

# Movimentos do método de raciocínio, na ordem em que são treinados (ver prompts/professor.md)
MOVIMENTOS = ("Compreender", "Identificar", "Planejar", "Executar", "Verificar")

# Níveis do botão de dica, do mais leve ao mais forte (ver prompts/professor.md)
NIVEIS_DICA = ["pergunta-guia", "fórmula", "passo resolvido"]

# Bloco ```estado {...}``` no fim da resposta (aceita ```json por tolerância)
PADRAO_ESTADO = re.compile(r"```(?:estado|json)\s*(\{.*?\})\s*```", re.DOTALL)


@dataclass
class RespostaTutor:
    texto: str
    calculos: list[dict[str, Any]] = field(default_factory=list)
    estado: Estado | None = None  # None = mensagem sem etapas
    exercicio_proposto: ExercicioProposto | None = None
    # Preenchido quando a API falhou: a resposta não deve entrar no histórico
    erro: str | None = None


# ==========================================
# ESTADO DAS ETAPAS
# ==========================================
def _lista_de_textos(bruto: dict, chave: str, limite: int = 3) -> list[str]:
    valor = bruto.get(chave) or []
    return [str(v).strip() for v in valor if str(v).strip()][:limite] if isinstance(valor, list) else []


def _validar_estado(bruto: dict) -> Estado | None:
    """Normaliza o bloco de estado do modelo: nada que ele escreva derruba o app."""
    etapas = [str(e).strip() for e in bruto.get("etapas", []) if str(e).strip()]
    if not etapas:
        return None
    try:
        atual = int(bruto.get("etapa_atual", 1))
    except (TypeError, ValueError):
        atual = 1

    movimentos = [str(m).strip() for m in bruto.get("movimentos") or []]
    if len(movimentos) != len(etapas) or not all(m in MOVIMENTOS for m in movimentos):
        movimentos = []

    conceitos_chave: list[ConceitoChave] = [
        {
            "nome": str(item["nome"]).strip(),
            "formula": str(item.get("formula") or "").strip(),
            "resumo": str(item.get("resumo") or "").strip(),
        }
        for item in bruto.get("conceitos_chave") or []
        if isinstance(item, dict) and str(item.get("nome", "")).strip()
    ]

    destaques: list[Destaque] = []
    for item in bruto.get("destaques") or []:
        if not isinstance(item, dict):
            continue
        trecho, tipo = str(item.get("trecho") or "").strip(), str(item.get("tipo") or "").strip()
        if trecho and tipo in TIPOS_DESTAQUE:
            destaques.append({"trecho": trecho, "tipo": tipo, "nota": str(item.get("nota") or "").strip()[:80]})

    materia = str(bruto.get("materia") or "").strip()
    return {
        "destaques": destaques[:12],
        "materia": materia if materia in MATERIAS else "",
        "etapas": etapas,
        "movimentos": movimentos,
        "etapa_atual": min(max(atual, 1), len(etapas)),
        "concluido": bool(bruto.get("concluido", False)),
        "conceitos_chave": conceitos_chave[:4],
        "conceitos": _lista_de_textos(bruto, "conceitos"),
        "revisar": _lista_de_textos(bruto, "revisar"),
    }


# Comandos LaTeX que começam com letras que também são escapes de JSON (\n, \t, \r, \b, \f)
LATEX_AMBIGUOS = {
    "neq", "ne", "nabla", "nu", "not", "neg", "ni", "notin", "nexists", "nleq", "ngeq", "nmid", "newline",
    "theta", "tau", "times", "text", "textbf", "textit", "textrm", "tan", "tfrac", "tilde", "to", "top",
    "triangle", "therefore", "tag", "rho", "right", "rightarrow", "rangle", "rceil", "rfloor", "rm",
    "rbrace", "beta", "bar", "binom", "boldsymbol", "bf", "bigcup", "bigcap", "bot", "because", "begin",
    "big", "bigl", "bigr", "bmod", "bullet", "backslash", "frac", "forall", "flat",
}  # fmt: skip


def _dobrar_barra_latex(correspondencia: re.Match) -> str:
    """Decide se '\\x...' é um comando LaTeX (dobra a barra) ou um escape de JSON (mantém)."""
    palavra = correspondencia.group(1)
    if palavra[:1] in "ntrbf" and palavra not in LATEX_AMBIGUOS:
        return correspondencia.group(0)  # \n, \t... de verdade (quebra de linha etc.)
    if palavra[:1] == "u" and re.fullmatch(r"u[0-9a-fA-F]{4}.*", palavra):
        return correspondencia.group(0)  # é (caractere unicode do JSON)
    return "\\\\" + palavra  # \frac, \sqrt, \cdot... -> \\frac


def _carregar_json_com_latex(texto: str) -> Any:
    """Lê o JSON do bloco de estado tolerando LaTeX com barra simples (ex: \\frac em vez de \\\\frac).

    Só a barra de comandos LaTeX é dobrada: '\\frac' e '\\theta' seriam lidos como os escapes
    de JSON '\\f' e '\\t', enquanto '\\n' (quebra de linha no enunciado) precisa continuar escape.
    """
    corrigido = re.sub(r"(?<!\\)\\([A-Za-z][A-Za-z0-9]*)", _dobrar_barra_latex, texto)
    try:
        return json.loads(corrigido)
    except json.JSONDecodeError:
        return json.loads(texto)


def extrair_estado(texto: str) -> tuple[str, Estado | None, ExercicioProposto | None]:
    """Remove o bloco de estado do texto e devolve (texto_limpo, estado, exercicio_proposto)."""
    estado = proposto = None
    for correspondencia in PADRAO_ESTADO.finditer(texto):
        try:
            bruto = _carregar_json_com_latex(correspondencia.group(1))
        except json.JSONDecodeError:
            log.warning("Bloco de estado com JSON inválido ignorado")
            continue
        if isinstance(bruto, dict) and "etapas" in bruto:
            estado = _validar_estado(bruto)
            texto = texto.replace(correspondencia.group(0), "")
            # Lido à parte: um exercício pode ser proposto numa resposta sem etapas
            enunciado = str(bruto.get("exercicio_proposto") or "").strip()
            if enunciado:
                materia = str(bruto.get("materia") or "").strip()
                proposto = {"enunciado": enunciado, "materia": materia if materia in MATERIAS else ""}
    return texto.strip(), estado, proposto  # type: ignore[return-value]


def montar_pedido_dica(estado: Estado, nivel: int) -> Mensagem:
    """Pedido de dica do nível `nivel` (1 a 3) para a etapa atual."""
    nome_nivel = NIVEIS_DICA[nivel - 1]
    etapa = estado["etapas"][estado["etapa_atual"] - 1]
    return {
        "role": "user",
        "content": (
            f"[PEDIDO DE DICA — nível {nivel} de {len(NIVEIS_DICA)} ({nome_nivel}) "
            f"para a etapa {estado['etapa_atual']}: '{etapa}']"
        ),
        "exibir": f"💡 Pedi uma dica — nível {nivel} de {len(NIVEIS_DICA)}: {nome_nivel}",
        "dica": nivel,
    }


def _anexar_estado(texto: str, estado: Estado | None) -> str:
    """Devolve o bloco de estado ao texto, para o modelo lembrar em que etapa estava."""
    if not estado:
        return texto
    return f"{texto}\n\n```estado\n{json.dumps(estado, ensure_ascii=False)}\n```"


# ==========================================
# MODO GEMINI (Function Calling nativo)
# ==========================================
@functools.lru_cache(maxsize=4)
def _cliente(api_key: str) -> genai.Client:
    """Um cliente por chave, reaproveitado entre as perguntas (conexões HTTP mantidas)."""
    return genai.Client(api_key=api_key)


def _ordem_modelo(nome: str) -> tuple:
    """Versão mais nova primeiro; dentro da versão: flash, pro, lite; estáveis antes de preview."""
    versao, familia, resto = PADRAO_MODELO_CHAT.match(nome).groups()  # type: ignore[union-attr]
    return (-float(versao), "preview" in resto, "lite" in resto, familia != "flash", resto)


def filtrar_modelos_chat(nomes: list[str]) -> list[str]:
    """Só modelos de chat que aceitam ferramentas, do mais indicado ao menos."""
    modelos = sorted(
        (n for n in nomes if PADRAO_MODELO_CHAT.match(n) and not any(t in n for t in TERMOS_EXCLUIDOS)),
        key=_ordem_modelo,
    )
    return modelos + [a for a in APELIDOS_MODELO if a in nomes]


def listar_modelos(api_key: str) -> list[str]:
    """Lista os modelos Gemini de chat liberados para a chave, do mais indicado ao menos.

    Retorna `MODELOS_PADRAO` se a consulta falhar ou não houver chave.
    """
    api_key = (api_key or "").strip()
    if not api_key:
        return MODELOS_PADRAO
    try:
        nomes = [
            (m.name or "").removeprefix("models/")
            for m in _cliente(api_key).models.list()
            if "generateContent" in (m.supported_actions or [])
        ]
    except Exception:
        log.warning("Não foi possível listar os modelos da chave", exc_info=True)
        return MODELOS_PADRAO
    return filtrar_modelos_chat(nomes) or MODELOS_PADRAO


def _ferramentas_com_registro(registro: list) -> list:
    """Envolve as ferramentas para registrar cada cálculo bem-sucedido em `registro`.

    `functools.wraps` preserva nome, docstring e assinatura, que o SDK do Gemini
    usa para gerar a declaração da função.
    """

    def registrar(funcao):
        @functools.wraps(funcao)
        def wrapper(*args, **kwargs):
            resultado = funcao(*args, **kwargs)
            if resultado.get("sucesso"):
                registro.append(resultado)
            return resultado

        return wrapper

    return [registrar(f) for f in FERRAMENTAS]


def recortar_historico(historico: list[Mensagem], limite: int = MAX_MENSAGENS_CONTEXTO) -> list[Mensagem]:
    """Últimas `limite` mensagens, começando sempre numa pergunta do aluno."""
    recorte = historico[-limite:] if limite > 0 else []
    if recorte and recorte[0]["role"] != "user":
        recorte = recorte[1:]
    return recorte


def _converter_historico(historico: list[Mensagem]) -> list[types.Content | types.ContentDict]:
    """Converte o histórico do app para o formato do SDK do Gemini."""
    convertido: list[types.Content | types.ContentDict] = []
    for msg in recortar_historico(historico):
        if msg["role"] == "user":
            texto, papel = msg["content"], "user"
        else:
            texto, papel = _anexar_estado(msg["content"], msg.get("estado")), "model"
        convertido.append(types.Content(role=papel, parts=[types.Part.from_text(text=texto)]))
    return convertido


def _mensagem_de_erro(erro: Exception) -> str:
    """Explica a falha da API em linguagem do aluno (o detalhe técnico fica no log)."""
    if isinstance(erro, errors.APIError):
        if erro.code == 429:
            return "Limite de uso da API do Gemini atingido. Espere um minuto ou escolha outro modelo."
        if erro.code in (400, 401, 403) and "key" in str(erro).lower():
            return "A chave da API do Gemini foi recusada. Confira a chave nas Configurações."
        if erro.code == 404:
            return "Este modelo não está disponível para a sua chave. Escolha outro nas Configurações."
        if erro.code >= 500:
            return "O serviço do Gemini está instável no momento. Tente novamente em instantes."
        return f"A API do Gemini recusou o pedido ({erro.code}): {erro.message}"
    return f"Falha ao falar com o Gemini: {erro}"


def _responder_com_gemini(problema: str, historico: list[Mensagem], api_key: str, nome_modelo: str) -> RespostaTutor:
    calculos: list = []
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=_ferramentas_com_registro(calculos),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=MAX_CHAMADAS_FERRAMENTA),
    )
    try:
        chat = _cliente(api_key).chats.create(model=nome_modelo, config=config, history=_converter_historico(historico))
        texto_bruto = chat.send_message(problema).text or ""
    except Exception as e:
        log.exception("Erro na chamada ao Gemini (modelo %s)", nome_modelo)
        return RespostaTutor("", calculos, erro=_mensagem_de_erro(e))

    if not texto_bruto.strip():
        return RespostaTutor("", calculos, erro="O Gemini devolveu uma resposta vazia. Tente novamente.")
    texto, estado, proposto = extrair_estado(texto_bruto)
    return RespostaTutor(texto, calculos, estado, proposto)


# ==========================================
# MODO LOCAL (sem chave de API)
# ==========================================
def _responder_localmente(problema: str) -> RespostaTutor:
    # Proposição lógica (ex: '(p -> q) & p -> q'): só letras, parênteses e conectivos
    if re.search(r"->|[~&|¬∧∨]", problema) and re.fullmatch(r"[\sA-Za-z_()~&|<>=!¬∧∨-]+", problema):
        res = analisar_logica(problema)
        if res["sucesso"]:
            texto = (
                "### Análise Lógica (Modo Local SymPy)\n"
                f"A proposição é uma **{res['classificacao']}**. A tabela-verdade está no painel de cálculos.\n\n"
                "🧠 **Raciocínio:** em que linha da tabela a proposição seria falsa? "
                "Se nenhuma, ela é uma tautologia — e um argumento escrito assim é **válido**.\n\n" + DICA_API
            )
            return RespostaTutor(texto, [res])

    if "=" in problema:
        res = resolver_equacao(problema)
        if res["sucesso"]:
            variaveis = ", ".join(res["variaveis_detectadas"])
            texto = (
                "### Análise Axiomática (Modo Local SymPy)\n"
                f"Identifiquei um problema algébrico nas variáveis **{variaveis}**.\n\n"
                "1. **Princípio Fundamental**: Conservação da igualdade algébrica (operações equivalentes "
                "em ambos os membros preservam o conjunto-solução).\n"
                "2. **Validação pelo Motor Simbólico**: O resultado exato calculado pelo SymPy para "
                f"`{res['variavel_resolvida']}` está no painel de cálculos.\n"
                "3. **Reflexão Socrática**: Qual foi a primeira operação inversa que você aplicaria para "
                "isolar a incógnita principal antes de chegar a esse resultado?\n\n" + DICA_API
            )
            return RespostaTutor(texto, [res])

    if ":" in problema:
        texto_lower = problema.lower()
        expressao = problema.split(":", 1)[1].strip()
        for palavra, operacao in PALAVRAS_OPERACAO:
            if palavra not in texto_lower:
                continue
            res = operar_calculo_simbolico(expressao, operacao=operacao)
            if res["sucesso"]:
                texto = (
                    f"### {res['tipo']} (Modo Local SymPy)\n"
                    "O motor simbólico processou a expressão informada. Observe a representação em LaTeX "
                    "no painel de cálculos e me diga: qual regra fundamental de derivação, integração ou "
                    "álgebra justifica essa transformação?"
                )
                return RespostaTutor(texto, [res])

    texto = (
        "**Análise da Questão (Modo Local):**\n"
        f"Compreendi o problema proposto: *{problema}*.\n\n"
        "Para ativar o **aprendizado guiado por etapas** com o Gemini, insira sua `GEMINI_API_KEY` na barra "
        "lateral. Mesmo sem a chave, você já pode enviar qualquer equação (ex: `x^2 - 5*x + 6 = 0` ou sistemas "
        "como `x + y = 10; 2*x - y = 5`) ou usar a aba **🧪 Lab**!"
    )
    return RespostaTutor(texto)


# ==========================================
# PONTO DE ENTRADA
# ==========================================
def gerar_resposta_pedagogica(
    problema: str,
    historico: list[Mensagem],
    api_key: str = "",
    nome_modelo: str = MODELOS_PADRAO[0],
) -> RespostaTutor:
    """Gera a resposta do tutor, os cálculos simbólicos executados e o estado das etapas.

    Args:
        problema: Mensagem atual do estudante.
        historico: Mensagens anteriores (sem incluir `problema`).
        api_key: Chave do Gemini; se vazia, usa o modo local com SymPy.
        nome_modelo: Modelo Gemini a utilizar.
    """
    api_key = (api_key or "").strip()
    if api_key:
        return _responder_com_gemini(problema, historico, api_key, nome_modelo)
    return _responder_localmente(problema)
