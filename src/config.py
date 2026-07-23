import os
from pathlib import Path
from dotenv import load_dotenv

# Carrega variáveis de ambiente de um arquivo .env na raiz do projeto se existir
load_dotenv()

# Caminhos base da aplicação
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOWNLOADS_DIR = DATA_DIR / "downloads"
RELATORIOS_DIR = DATA_DIR / "relatorios"
LOGS_DIR = BASE_DIR / "logs"

# Cria diretórios essenciais caso não existam
DATA_DIR.mkdir(exist_ok=True)
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
RELATORIOS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# SIGA - URLs e Configurações de API
SIGA_BASE_URL = os.getenv("SIGA_BASE_URL", "https://siga.sefaz.ce.gov.br")
SIGA_API_URL = os.getenv("SIGA_API_URL", f"{SIGA_BASE_URL}/api")
SIGA_TOKEN_URL = os.getenv("SIGA_TOKEN_URL", "https://sso.sefaz.ce.gov.br/auth/realms/sefaz-ad-realm/protocol/openid-connect/token")
SIGA_ACCESS_TOKEN = os.getenv("SIGA_ACCESS_TOKEN", "")
SIGA_REFRESH_TOKEN = os.getenv("SIGA_REFRESH_TOKEN", "")

# SIEG - URLs e Configurações
SIEG_BASE_URL = os.getenv("SIEG_BASE_URL", "https://app.sieg.com")
SIEG_USERNAME = os.getenv("SIEG_USERNAME", "")
SIEG_PASSWORD = os.getenv("SIEG_PASSWORD", "")

# Configurações do Playwright
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"
BROWSER_TIMEOUT = int(os.getenv("BROWSER_TIMEOUT", "30000")) # ms

# Seletores do SIEG
SIEG_SELECTORS = {
    "menu_baixar_por_chave": "text=BAIXAR NF-E POR CHAVE DE ACESSO",
    "modal_certificados_dropdown": "select:has-option('- Certificados Cadastrados -')",
    "modal_certificados_options": "option",
    "text_area_chaves": "textarea",
    "btn_adicionar": "button:has-text('+ Adicionar'), button:has-text('Adicionar')",
    "btn_cancelar": "button:has-text('Cancelar')",
    "tabela_clientes": "table",
}
