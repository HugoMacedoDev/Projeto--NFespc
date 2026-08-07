# 🚀 Automação SIGA (Sefaz-CE) ➔ SIEG

Automação em **Python** utilizando **API REST (SIGA)**, **Playwright (SIEG)** e **Pandas** para consultar relatórios de NF-e (Saída/Emissor e Entrada/Destinatário) no portal **SIGA (Sefaz-CE)** e enviar automaticamente as chaves de acesso de 44 dígitos para o sistema **SIEG**.

---

## ⚡ Funcionalidades Principais

- 🔄 **Integração via API REST com o SIGA (Sefaz-CE)**:
  - Autenticação e renovação automática de Token Bearer OAuth2 (`access_token` / `refresh_token`).
  - Consulta rápida de contribuintes/empresas vinculadas.
  - Filtros flexíveis por **Empresa** (CPF, CNPJ ou Razão Social) e por **Período/Data** (ex: `06/2026`, `2026-06` ou `2026`).
  - Extração de chaves NF-e de Saída (Emissor) e Entrada (Destinatário).
- 📦 **Organização Automática de Dados**:
  - Salva planilhas detalhadas em CSV (`UTF-8-SIG`) separando empresas em subpastas estruturadas na pasta `data/downloads/`.
  - Exportação consolidada de relatórios na pasta `data/relatorios/`.
- 🤖 **Automação Web no SIEG com Playwright**:
  - Navegação automática e autologin na plataforma SIEG.
  - Abertura do modal *"BAIXAR NF-E POR CHAVE DE ACESSO"*.
  - Seleção automática do certificado digital correspondente ao **CNPJ** da empresa.
  - Envio seguro de chaves divididas em lotes otimizados (de até 500 chaves por envio).
  - Registro automático de empresas pendentes/sem certificado no arquivo `data/relatorios/empresas_nao_encontradas_sieg.txt`.

---

## 🛠️ Requisitos Prévios

- **Python 3.8+** instalado.
- **Navegador Chromium** (para Playwright).
- Token de Acesso ao portal SIGA (ou credenciais cadastradas no `.env`).

---

## 💻 Instalação

1. **Clone o repositório ou baixe os arquivos**:
   ```bash
   git clone <URL_DO_REPOSITORIO>
   cd nfe
   ```

2. **Instale as dependências do Python**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Instale os navegadores do Playwright**:
   ```bash
   python -m playwright install chromium
   ```

4. **Configuração de Variáveis de Ambiente (`.env`)**:
   Copie o arquivo `.env.example` para `.env` e preencha as suas credenciais:
   ```bash
   cp .env.example .env
   ```
   No arquivo `.env`, ajuste as credenciais do SIGA e do SIEG conforme necessário:
   ```env
   # Credenciais / Tokens do SIGA (Sefaz-CE)
   SIGA_ACCESS_TOKEN=seu_access_token
   SIGA_REFRESH_TOKEN=seu_refresh_token

   # Credenciais do SIEG
   SIEG_BASE_URL=https://app.sieg.com
   SIEG_USERNAME=seu_usuario_sieg
   SIEG_PASSWORD=sua_senha_sieg

   # Configurações do Navegador
   HEADLESS=false
   BROWSER_TIMEOUT=30000
   ```

---

## 🚀 Como Executar

Você pode executar o projeto de duas formas: no **Modo Completo (Pipeline Único)** ou no **Modo em 2 Passos (Recomendado para inspeção/controle)**.

### Opção 1: Modo Completo (Orquestrador Único)
Executa a busca no SIGA e o envio no SIEG em uma única etapa encadeada.

```bash
python scripts/main.py
```

---

### Opção 2: Modo em 2 Passos (Passo a Passo)

#### 🔹 **Passo 1: Extração e Filtro no SIGA**
Consulta as empresas e extrai as chaves de NF-e via API do SIGA. Permite filtrar por empresa e período diretamente no terminal.




```bash
python scripts/passo1_siga.py
```
> **Saída:** Cria a estrutura de arquivos na pasta `data/downloads/` organizando tabelas CSV por empresa e período.

#### 🔹 **Passo 2: Envio em Lote para o SIEG**
Lê os arquivos baixados pelo Passo 1, seleciona as pastas de empresas e envia as chaves de Saída para o SIEG via automação web.

```bash
python scripts/passo2_sieg.py
```
> **Saída:** Transmite as chaves de acesso ao SIEG e grava `data/relatorios/empresas_nao_encontradas_sieg.txt` caso alguma empresa não possua certificado ativo cadastrado no SIEG.

---

## 📂 Estrutura do Projeto

```
nfe/
├── src/                               # Código fonte modular da aplicação
│   ├── __init__.py
│   ├── config.py                      # Configurações globais e mapeamento de caminhos
│   ├── services/                      # Integrações com APIs externas e plataformas Web
│   │   ├── __init__.py
│   │   ├── siga_service.py            # API REST do SIGA (Sefaz-CE) + OAuth2 Refresh
│   │   └── sieg_service.py            # Automação Web no SIEG com Playwright
│   └── utils/                         # Utilitários e manipuladores de dados
│       ├── __init__.py
│       └── excel_processor.py         # Extração e validação de chaves NFe (44 dígitos)
│
├── scripts/                           # PONTOS DE ENTRADA / SCRIPTS EXECUTÁVEIS
│   ├── main.py                        # Orquestrador do fluxo completo (SIGA -> SIEG)
│   ├── passo1_siga.py                 # Script Passo 1 (Download e Filtro no SIGA)
│   └── passo2_sieg.py                 # Script Passo 2 (Envio em lote para o SIEG)
│
├── data/                              # DADOS DE ENTRADA E SAÍDA DO SISTEMA
│   ├── downloads/                     # Subpastas de downloads organizadas por empresa/período
│   └── relatorios/                    # Relatórios gerados (ex: empresas_nao_encontradas_sieg.txt)
│
├── logs/                              # LOGS DE EXECUÇÃO CENTRALIZADOS
│   ├── automacao_nfe.log
│   ├── passo1_siga.log
│   └── passo2_sieg.log
│
├── tests/                             # TESTES E SCRIPTS DE TESTE/SCRATCH
│   ├── test_api.py
│   └── test_sieg_modal.py
│
├── .env.example                       # Modelo de variáveis de ambiente
├── .gitignore                         # Regras para ignorar dados sensíveis, logs e planilhas
├── requirements.txt                   # Dependências do projeto
└── README.md                          # Documentação do projeto
```

---

## 🔒 Segurança e Privacidade

O projeto conta com regras estritas no [.gitignore](file:///c:/Users/hugom/Github/nfe/.gitignore) para prevenir o vazamento acidental de credenciais e dados empresariais:
- **Ignorados pelo Git**: `.env`, diretório `logs/`, pasta de dados `data/`, relatórios e scripts temporários `tests/`.
- Nunca envie credenciais ou planilhas de clientes para o repositório remoto.

---

## 📝 Licença e Uso

Desenvolvido para automação fiscal e contábil.
