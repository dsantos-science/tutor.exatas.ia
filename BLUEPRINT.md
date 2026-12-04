# Blueprint de Arquitetura — Professor de Exatas (Tutor IA)

Este documento descreve a arquitetura, as decisões de engenharia, o modelo pedagógico, o fluxo de dados e as medidas de segurança adotadas na elaboração do **Professor de Exatas** (`tutor.exatas.ia`).

---

## 1. Visão Geral e Filosofia do Projeto

O **Professor de Exatas** é um tutor interativo de **Matemática, Física, Lógica e Estatística** voltado para o ENEM, vestibulares de alta complexidade (FUVEST, UNICAMP, ITA/IME) e concursos públicos.

Em vez de atuar como um resolvedor automático que entrega gabaritos prontos — ou pior, depender de um modelo de linguagem para fazer contas "de cabeça" sujeitas a alucinações algébricas —, o projeto foi concebido sobre **dois pilares centrais**:

1. **Neuro-simbolismo (LLM + Motor Simbólico):**
   - O **Google Gemini** (`google-genai`) atua como o *cérebro pedagógico*: interpreta enunciados, conduz o diálogo socrático, gera questões inéditas no estilo de bancas e explica intuições.
   - O **SymPy** atua como o *oráculo matemático exato*: toda equação, sistema, derivada, integral, limite, tabela-verdade e verificação de resposta do aluno passa por ferramentas simbólicas via **Function Calling nativo**.
2. **Pedagogia Estruturada nos 5 Movimentos do Raciocínio:**
   - Todo problema é decomposto em etapas correspondentes aos movimentos:
     1. **Compreender** — identificar pedido, dados, condições ocultas e ruído.
     2. **Identificar** — reconhecer a lei, definição ou padrão que governa o problema.
     3. **Planejar** — traçar o caminho lógico antes de iniciar qualquer cálculo.
     4. **Executar** — aplicar o plano passo a passo, validado simbolicamente.
     5. **Verificar** — checar coerência dimensional, ordem de grandeza e substituição.

---

## 2. Arquitetura em Camadas

O código foi organizado com **dependência estritamente unidirecional (top-down)**: a camada de interface (`app.py` e `ui/`) consome os módulos da raiz, enquanto **nenhum módulo da raiz importa Streamlit ou `ui/`**. Essa separação permite testar toda a regra de negócio, o motor simbólico e o parser de estado sem subir interface gráfica.

```mermaid
flowchart TD
    subgraph Desktop["Empacotamento Nativo (Windows)"]
        VBS["Iniciar_Tutor.vbs\n(Launcher silencioso)"] --> JAN["janela.py\n(pywebview / Edge WebView2)"]
        JAN -->|sobe servidor local| APP
    end

    subgraph UI["Camada de Apresentação (Streamlit)"]
        APP["app.py\n(Orquestração do layout)"]
        BL["ui/barra_lateral.py\n(Conceitos, Método, Config)"]
        CT["ui/centro.py\n(Conversa, Progresso, Dicas, Resumo)"]
        AB["ui/abas.py\n(Trilha, Exercícios, Anteriores, Desempenho, Lab)"]
        PD["ui/painel_direito.py\n(Calculadora HTML/JS + Cálculos SymPy)"]
        CM["ui/comum.py + assets/\n(Componentes, CSS, Calculadora)"]
        APP --> BL & CT & AB & PD
        BL & CT & AB & PD --> CM
    end

    subgraph Orquestracao["Orquestração & Inteligência"]
        TUT["tutor.py\n(SDK google-genai + Modo Local)"]
        PRM["prompts/professor.md\n(Plano de aula / Contrato do LLM)"]
        REG["registro.py\n(Pós-processamento de respostas)"]
        TUT --> PRM
    end

    subgraph Dominio["Domínio Puro & Contratos"]
        APR["aprendizado.py\n(Etapas, Dicas, Estrelas, Métricas)"]
        TRI["trilha.py\n(30 conceitos em 6 níveis + 10 bancas)"]
        LEI["leitura.py\n(Destaques coloridos no enunciado)"]
        TIP["tipos.py\n(Contratos TypedDict)"]
    end

    subgraph Infra["Motor Simbólico & Persistência"]
        SYM["motor_simbolico.py\n(SymPy + Sandbox de Expressões)"]
        MEM["memoria.py\n(Gravação atômica em dados/*.json)"]
    end

    CT --> TUT & REG
    AB --> SYM & TRI & APR
    BL --> TUT & APR
    REG --> APR & TRI & MEM
    TUT --> SYM & LEI
    TRI --> MEM
    APR & REG & TUT & MEM --> TIP
```

---

## 3. Fluxo Completo de uma Interação

Abaixo está o ciclo de vida de uma mensagem enviada pelo aluno (seja um enunciado novo, uma resposta a uma etapa, um pedido de dica, o modo *Me teste* ou uma etapa da *Trilha*):

```mermaid
sequenceDiagram
    actor Aluno
    participant UI as ui/centro.py
    participant Tutor as tutor.py
    participant Gemini as Google Gemini API
    participant SymPy as motor_simbolico.py
    participant Reg as registro.py
    participant Disk as memoria.py (dados/)

    Aluno->>UI: Envia questão ou resposta
    UI->>Tutor: gerar_resposta_pedagogica(problema, historico, api_key, modelo)
    Tutor->>Tutor: Recorta últimas 40 msgs e reanexa blocos ```estado```
    Tutor->>Gemini: chats.create(SYSTEM_PROMPT, tools=FERRAMENTAS) + send_message

    loop Automatic Function Calling (máx. 12 chamadas)
        Gemini->>SymPy: resolver_equacao / operar_calculo_simbolico / analisar_logica / verificar_resposta_aluno
        SymPy->>SymPy: _validar_expressao + _parse (namespace sem builtins)
        SymPy-->>Gemini: Dicionário serializável (resultado + LaTeX)
        Note over Tutor,SymPy: Wrapper registra cada cálculo bem-sucedido para exibir na UI
    end

    Gemini-->>Tutor: Texto pedagógico + bloco ```estado {...}```
    Tutor->>Tutor: extrair_estado() (tolera LaTeX com barra simples) + _validar_estado()

    alt Erro de API ou resposta vazia
        Tutor-->>UI: RespostaTutor(erro=...)
        UI-->>Aluno: Exibe erro + botão "Tentar novamente" (nada é gravado no histórico)
    else Sucesso
        Tutor-->>UI: RespostaTutor(texto, calculos, estado, exercicio_proposto)
        UI->>Reg: registrar_resposta(historico, pergunta, resposta)
        Reg->>Disk: Gravação atômica em historico.json, exercicios.json e trilha.json
        Reg-->>UI: Lista de toasts (etapa concluída, exercício salvo, conceito dominado)
        UI->>UI: st.rerun() (centro processa antes das laterais)
        UI-->>Aluno: Renderiza leitura guiada, resposta, progresso, conceitos e painel SymPy
    end
```

---

## 4. Como Elaboramos Cada Módulo (Decisões de Engenharia)

### 4.1. Cérebro Pedagógico e Protocolo de Estado (`tutor.py` + `prompts/professor.md`)

- **O prompt é tratado como código:** todas as regras didáticas vivem em `prompts/professor.md`, facilitando revisão, versionamento e manutenção separada da lógica Python.
- **Estado estruturado acoplado à conversa:** toda resposta do modelo termina com um bloco ```` ```estado {...}``` ```` contendo matéria, lista de etapas, movimentos correspondentes, etapa atual, flag de conclusão, conceitos-chave (com fórmula em LaTeX), destaques do enunciado e eventuais exercícios propostos.
- **Resiliência a JSON com LaTeX:** LLMs frequentemente escrevem `\frac` ou `\theta` com barra simples dentro de JSON, o que colidiria com escapes JSON (`\f`, `\t`, `\n`). Criamos `_carregar_json_com_latex()` e a tabela `LATEX_AMBIGUOS` para dobrar apenas barras de comandos LaTeX sem quebrar quebras de linha (`\n`) ou escapes Unicode (`\uXXXX`).
- **Validação defensiva (`_validar_estado`):** todo campo vindo do modelo é sanitizado, limitado em quantidade e verificado contra listas permitidas (`MATERIAS`, `MOVIMENTOS`, `TIPOS_DESTAQUE`). Nenhum retorno malformado do LLM derruba a aplicação.
- **Controle de custo e estabilidade:**
  - `MAX_MENSAGENS_CONTEXTO = 40`: envia uma janela deslizante iniciando sempre em uma mensagem `"user"`, evitando crescimento ilimitado de tokens.
  - `MAX_CHAMADAS_FERRAMENTA = 12`: impede loops infinitos de *Function Calling*.
  - Cache de cliente HTTP (`@functools.lru_cache`) e descoberta dinâmica dos modelos liberados para a chave (`listar_modelos`), ordenados automaticamente (versão mais recente primeiro, estáveis antes de preview).
- **Falha de API não polui o histórico:** erros de cota (429), chave inválida (400/401/403), modelo indisponível (404) ou instabilidade (5xx) são traduzidos para linguagem amigável e mantidos fora do histórico persistido, oferecendo botão de reenvio.
- **Modo Local (offline / sem API key):** quando não há chave configurada, o aplicativo degrada graciosamente para `_responder_localmente()`, resolvendo equações, operações de cálculo e proposições lógicas diretamente via SymPy.

### 4.2. Motor Simbólico e Defesa contra Injeção (`motor_simbolico.py`)

O módulo expõe **4 ferramentas puras** ao Gemini (registradas via `FERRAMENTAS`):

| Ferramenta | Finalidade |
| --- | --- |
| `resolver_equacao` | Resolve equações algébricas ou sistemas separados por `;`, gerando LaTeX com `\begin{cases}` quando aplicável. |
| `operar_calculo_simbolico` | Executa derivadas (inclusive de ordem superior), integrais indefinidas/definidas, limites, fatoração, expansão e simplificação. |
| `verificar_resposta_aluno` | Compara equivalência simbólica e numérica (com tolerância relativa configurável, padrão 1%) entre conjuntos de respostas do aluno e do gabarito. |
| `analisar_logica` | Parser recursivo descendente próprio para proposições (`~`, `&`, `|`, `->`, `<->`), gera tabela-verdade em LaTeX (até 5 proposições), simplifica a expressão e classifica em tautologia, contradição ou contingência. |

**Segurança no parsing matemático:** como o `parse_expr` do SymPy utiliza `eval` internamente e recebe expressões derivadas de enunciados colados pelo usuário ou gerados pelo LLM, implementamos defesa em camadas:
- Limite rígido de tamanho (`TAMANHO_MAXIMO_EXPRESSAO = 1000`).
- Bloqueio prévio via regex (`_PADRAO_PROIBIDO`) contra dunders (`__`), aspas, barras invertidas, acesso a atributos (`obj.attr`), colchetes/chaves, `lambda` e delimitadores de código Python.
- Avaliação em `_NAMESPACE_SEGURO` restrito a funções matemáticas explícitas, com `"__builtins__": {}` e cópia defensiva a cada execução. Isso também evita colisões de grandezas físicas (`Q`, `S`, `N`, `C`, `beta`) com objetos internos do SymPy.

### 4.3. Regras Pedagógicas Puras (`aprendizado.py`, `trilha.py`, `leitura.py`, `registro.py`, `tipos.py`)

- **Contratos explícitos (`tipos.py`):** todas as estruturas persistidas (`Mensagem`, `Estado`, `ConceitoChave`, `Destaque`, `Exercicio`, `MarcaTrilha`, `ExercicioProposto`) são tipadas com `TypedDict` e verificadas pelo `mypy`.
- **Agrupamento e métricas (`aprendizado.py`):** funções puras segmentam o histórico em problemas, contam dicas e erros por etapa, atribuem notas de 1 a 3 estrelas (`estrelas()`), identificam o movimento de raciocínio mais fraco do aluno na aba *Desempenho* e ajustam automaticamente a dificuldade no modo **Me teste** (`dificuldade_adaptativa()`).
- **Dicas progressivas em 3 níveis:** `pergunta-guia` → `fórmula` → `passo resolvido` (exigindo explicação com as próprias palavras antes de avançar).
- **Trilha estruturada (`trilha.py`):** currículo completo com **30 conceitos em 6 níveis** (Fundamentos, Álgebra, Funções, Geometria/Trigonometria, Contagem/Probabilidade/Estatística e Avançado). Cada conceito segue o fluxo **Aula interativa (Intuição → Construção → Checagem)** seguida de **Questão inédita no estilo de 10 bancas** (ENEM, FUVEST, UNICAMP, ITA/IME, Cebraspe, FGV, Vunesp, FCC, OBMEP ou geral).
- **Leitura guiada colorida (`leitura.py`):** destaca trechos exatos no enunciado em 4 categorias (`pedido`, `dado`, `condicao`, `ruido`) com algoritmo de pintura por sobreposição (trechos longos primeiro, curtos por cima) e `html.escape` sistemático contra XSS.
- **Orquestração pós-resposta (`registro.py`):** centraliza a atualização conjunta do histórico, banco de exercícios (diferenciando origem `"aluno"` vs `"professor"`, retomadas e pendências) e progresso da trilha.

### 4.4. Persistência Atômica e Proteção dos Dados do Aluno (`memoria.py`)

- **Gravação atômica:** `gravar_json()` escreve primeiro em um arquivo `.tmp` e executa `temporario.replace(arquivo)`, impedindo arquivos truncados em caso de fechamento abrupto.
- **Recuperação segura de corrupção:** se um JSON em `dados/` estiver corrompido, `ler_json()` renomeia o original para `*.corrompido-YYYYMMDD-HHMMSS.json` em vez de sobrescrevê-lo.
- **Isolamento de ambiente:** a variável `TUTOR_DADOS` permite redirecionar a pasta de persistência (usada automaticamente pela suíte de testes para nunca tocar nos dados reais do aluno).

### 4.5. Interface e Experiência Desktop (`app.py`, `ui/`, `assets/`, `janela.py`, `Iniciar_Tutor.vbs`)

- **Layout em 3 colunas + barra lateral (`app.py`):**
  - *Barra lateral:* conceitos-chave do problema atual em LaTeX, painel visual dos 5 movimentos e configurações de chave/modelo.
  - *Centro (processado primeiro):* leitura guiada, foco na interação atual, barra de progresso, dicas e resumo de conclusão — processado antes das laterais para que todas as colunas já reflitam o novo estado no mesmo ciclo.
  - *Esquerda (5 abas):* `Trilha`, `Exercícios`, `Anteriores`, `Desempenho` e `Lab` (sandbox direto do SymPy).
  - *Direita:* calculadora científica client-side (`assets/calculadora.html`, roda em HTML/JS puro sem disparar rerun do Streamlit) e lista detalhada dos cálculos do SymPy em LaTeX da resposta atual.
- **App nativo para Windows (`Iniciar_Tutor.vbs` → `janela.py`):** abre o aplicativo via `pywebview` (Edge WebView2) em janela maximizada com ícone personalizado e tela de carregamento (`assets/carregando.html`), iniciando o Streamlit em `localhost:8510` sem console visível e encerrando o processo filho automaticamente ao fechar a janela.

---

## 5. Segurança e Gestão da Chave de API (Repositório Público)

Como este repositório é **público**, a chave da API do Google Gemini (`GEMINI_API_KEY`) **nunca é versionada** no Git.

### Como a chave é carregada em tempo de execução
Em `ui/barra_lateral.py` (`chave_salva()`), o aplicativo procura a chave nesta ordem:
1. Arquivo local `.streamlit/secrets.toml` (`st.secrets.get("GEMINI_API_KEY")`).
2. Variável de ambiente `GEMINI_API_KEY`.
3. Entrada manual no campo de senha da barra lateral (mantida apenas na sessão).

### Camadas de proteção contra vazamento
O arquivo `.gitignore` bloqueia explicitamente:
- `.streamlit/secrets.toml` e `**/secrets.toml` (qualquer arquivo de segredos em qualquer subpasta)
- `.env`, `.env.*`, `*.pem`, `*.key`
- `dados/` (histórico de estudos, banco de exercícios, logs do servidor e cache/cookies do WebView)
- `*.log`, `*.bak`, `*.tmp` e caches do Python/ferramentas

### Como configurar ao clonar o projeto
1. Copie o modelo `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml`:
   ```bash
   cp .streamlit/secrets.toml.example .streamlit/secrets.toml
   ```
2. Insira sua própria chave obtida no Google AI Studio:
   ```toml
   GEMINI_API_KEY = "sua-chave-aqui"
   ```
3. Alternativamente, defina a variável de ambiente `GEMINI_API_KEY` ou rode o app sem chave no **Modo Local (SymPy)**.

---

## 6. Qualidade, Testes e Verificação

O projeto mantém uma suíte automatizada e verificações estáticas configuradas em `pyproject.toml`:

| Verificação | Comando | Cobertura |
| --- | --- | --- |
| Testes unitários e de fumaça UI | `python -m pytest` | **94 testes** cobrindo motor simbólico (incluindo tentativas de injeção de código), parser de estado/LaTeX, regras de aprendizado, trilha, leitura guiada, persistência atômica, registro e fumaça da UI via `AppTest` do Streamlit. |
| Lint e formatação | `python -m ruff check .` | Regras `E`, `W`, `F`, `B`, `I`, `UP`, `SIM`, `RUF` para Python 3.12+. |
| Tipagem estática | `python -m mypy .` | Validação dos 16 módulos-fonte com `check_untyped_defs = true` e `TypedDict`s em `tipos.py`. |

---

## 7. Mapa de Arquivos do Repositório

```text
tutor.exatas.ia/
├── app.py                        # Ponto de entrada Streamlit (montagem do layout)
├── janela.py                     # Wrapper desktop nativo (pywebview + ciclo de vida do servidor)
├── Iniciar_Tutor.vbs             # Atalho silencioso para abrir o app no Windows
├── tutor.py                      # Integração Gemini (Function Calling), estado e modo local
├── motor_simbolico.py            # Ferramentas SymPy + sandbox de expressões + parser lógico
├── aprendizado.py                # Regras puras sobre histórico, etapas, dicas e desempenho
├── registro.py                   # Orquestração pós-resposta (histórico, exercícios, trilha)
├── trilha.py                     # Currículo de 30 conceitos (6 níveis) e progresso por banca
├── leitura.py                    # Leitura guiada: marcação colorida e legenda em HTML seguro
├── memoria.py                    # Persistência atômica em JSON e recuperação de corrupção
├── tipos.py                      # Contratos de dados (TypedDict)
├── prompts/
│   └── professor.md              # Prompt do sistema (metodologia pedagógica e bloco de estado)
├── ui/
│   ├── barra_lateral.py          # Conceitos-chave, 5 movimentos e configurações
│   ├── centro.py                 # Chat focado, leitura guiada, dicas, resumo e "Me teste"
│   ├── abas.py                   # Trilha, Exercícios, Anteriores, Desempenho e Lab SymPy
│   ├── painel_direito.py         # Calculadora científica e painel de cálculos LaTeX
│   └── comum.py                  # Componentes e constantes visuais compartilhadas
├── assets/
│   ├── style.css                 # Tema escuro estilizado
│   ├── calculadora.html          # Calculadora científica client-side (HTML/CSS/JS)
│   ├── carregando.html           # Splash screen da janela nativa
│   └── icone.ico                 # Ícone do aplicativo Windows
├── .streamlit/
│   ├── config.toml               # Tema escuro e configurações headless do Streamlit
│   └── secrets.toml.example      # Modelo seguro de configuração da GEMINI_API_KEY
├── tests/                        # Suíte pytest (94 testes unitários e AppTest)
├── BLUEPRINT.md                  # Este documento de arquitetura
├── README.md                     # Guia rápido de uso e engenharia
├── pyproject.toml                # Configuração de ruff, pytest e mypy
├── requirements.txt              # Dependências de execução
└── requirements-dev.txt          # Dependências de desenvolvimento
```
