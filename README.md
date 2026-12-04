# Professor de Exatas

Tutor de Matemática, Física, Lógica e Estatística (ENEM, vestibulares, concursos). Em vez de entregar
a resposta, conduz o aluno pelos 5 movimentos do raciocínio: compreender, identificar, planejar,
executar e verificar. O Gemini conduz a conversa e todo cálculo é conferido pelo SymPy.

## Como usar

- **Dia a dia:** dois cliques em `Iniciar_Tutor.vbs` (abre numa janela própria, sem terminal).
- **Pelo terminal:** `streamlit run app.py`
- **Chave do Gemini:** copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e preencha
  `GEMINI_API_KEY = "..."` (nunca versionado; protegido pelo `.gitignore`). Sem chave, o app
  funciona em modo local, só com o SymPy.

> 📐 **Blueprint completo:** para ver diagramas de arquitetura, fluxo de Function Calling, decisões de segurança e como o sistema foi elaborado, consulte [BLUEPRINT.md](BLUEPRINT.md).

## Instalação

```bash
pip install -r requirements.txt        # para usar
pip install -r requirements-dev.txt    # para desenvolver (inclui pytest, ruff e mypy)
```

## Arquitetura

```
app.py               Ponto de entrada: só monta o layout
ui/                  Interface Streamlit, um módulo por região da tela
  centro.py            conversa, dicas, resumo, "Me teste"
  barra_lateral.py     conceitos, método e configurações
  abas.py              Trilha, Exercícios, Anteriores, Desempenho, Lab
  painel_direito.py    calculadora e cálculos da resposta
  comum.py             componentes e constantes visuais compartilhados

tutor.py             Conversa com o Gemini (SDK google-genai) e modo local
prompts/professor.md Prompt do sistema: o "plano de aula" do tutor
motor_simbolico.py   Ferramentas SymPy chamadas pelo Gemini (Function Calling)
registro.py          O que acontece após cada resposta: histórico, exercícios, trilha
aprendizado.py       Regras puras sobre o histórico: problemas, etapas, dicas, desempenho
trilha.py            Trilha de conceitos (aula → questão de banca) e seu progresso
leitura.py           Leitura guiada: destaques coloridos no enunciado
memoria.py           Persistência em JSON na pasta dados/
tipos.py             Contratos de dados (TypedDicts) das mensagens, estado e exercícios
janela.py            Janela nativa do Windows (pywebview) que sobe o servidor
```

A dependência vai sempre de cima para baixo: `ui/` usa os módulos da raiz; os módulos da raiz
**nunca** importam Streamlit nem `ui/`. É isso que permite testá-los sem interface.

## Desenvolvimento

```bash
python -m pytest            # testes (inclui testes de fumaça da interface com AppTest)
python -m ruff check .      # lint
python -m ruff format .     # formatação
python -m mypy .            # tipagem
```

Os testes gravam numa pasta temporária, nunca em `dados/`. Para apontar o app para outra pasta
de dados, use a variável de ambiente `TUTOR_DADOS`.

## Diretrizes de engenharia

1. **Regra de negócio fora da interface.** Toda decisão (quando um problema começa, quantas dicas
   restam, o que gravar) mora num módulo da raiz, sem Streamlit, e ganha teste. A `ui/` só desenha
   e repassa cliques.
2. **Todo texto do modelo é entrada não confiável.** O Gemini lê enunciados colados pelo aluno, que
   podem conter instruções maliciosas. Por isso:
   - expressões só chegam ao SymPy por `motor_simbolico._parse`, que recusa código Python e avalia
     num namespace sem builtins. Nunca chame `sympify`/`parse_expr`/`eval` direto com texto externo;
   - o bloco de estado passa por `tutor._validar_estado` antes de ser usado;
   - texto externo só entra em `html(...)` depois de `html.escape`.
3. **Falha da API não vira conversa.** Erros do Gemini aparecem com opção de tentar de novo e não
   são gravados no histórico nem enviados de volta ao modelo.
4. **Dados do aluno são sagrados.** Gravação sempre por `memoria.gravar_json` (atômica). JSON
   corrompido é preservado numa cópia, nunca sobrescrito.
5. **Contratos explícitos.** Um campo novo numa mensagem ou no estado entra primeiro em `tipos.py`
   (e, se vier do modelo, no prompt e em `_validar_estado`).
6. **O prompt é código.** Mudanças em `prompts/professor.md` mudam o comportamento do app: revise
   com o mesmo cuidado e confira o formato do bloco de estado.
7. **Antes de concluir uma mudança:** `pytest`, `ruff check`, `ruff format` e `mypy` sem erros.
   Bug corrigido ganha um teste que falharia antes da correção.
