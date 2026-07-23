import sys
import logging
from pathlib import Path
from typing import List, Dict, Any
from playwright.sync_api import sync_playwright

# Adiciona a raiz do repositório ao sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import (
    HEADLESS, BROWSER_TIMEOUT, SIEG_BASE_URL, SIEG_USERNAME, SIEG_PASSWORD,
    SIGA_ACCESS_TOKEN, SIGA_REFRESH_TOKEN, LOGS_DIR
)
from src.utils.excel_processor import ExcelProcessor
from src.services.siga_service import SigaServiceAPI
from src.services.sieg_service import SiegService

# Configuração de logging no terminal e na pasta logs/
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOGS_DIR / "automacao_nfe.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("OrquestradorNFe")


def executar_pipeline():
    logger.info("=== INICIANDO FLUXO AUTOMATIZADO (SIGA API -> SIEG PLAYWRIGHT) ===")

    # 1. Obtenção dos Tokens do SIGA
    access_token = SIGA_ACCESS_TOKEN.strip()
    refresh_token = SIGA_REFRESH_TOKEN.strip()

    if not access_token:
        print("\n" + "=" * 70)
        print("📌 CONFIGURAÇÃO DO TOKEN DO SIGA:")
        print("Insira o access_token e refresh_token do SIGA para consultar via API.")
        print("=" * 70 + "\n")
        access_token_in = input("Cole o access_token do SIGA (ou aperte Enter se já configurado): ").strip()
        if access_token_in:
            access_token = access_token_in
        refresh_token_in = input("Cole o refresh_token do SIGA (para renovação automática a cada 30min): ").strip()
        if refresh_token_in:
            refresh_token = refresh_token_in

    siga_api = SigaServiceAPI(access_token=access_token, refresh_token=refresh_token)

    # 2. Busca lista de empresas no SIGA via API REST
    logger.info("Buscando empresas/contribuintes via API do SIGA...")
    empresas = siga_api.obter_contribuintes()

    if not empresas:
        logger.warning("Nenhuma empresa capturada via API automática. Verifique se o access_token é válido.")
        return

    logger.info(f"[OK] Total de {len(empresas)} empresas prontas para processamento.")
    relatorio_final = []

    # 3. Inicializa o Playwright APENAS para o SIEG
    logger.info("Iniciando Playwright para automação da interface do SIEG...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=HEADLESS, args=["--start-maximized"])
        context = browser.new_context(no_viewport=True, accept_downloads=True)
        page_sieg = context.new_page()

        # Efetua navegação e login no SIEG se necessário
        logger.info(f"Navegando para o SIEG: {SIEG_BASE_URL}")
        page_sieg.goto(SIEG_BASE_URL, timeout=BROWSER_TIMEOUT, wait_until="domcontentloaded")

        # Tenta preencher login no SIEG se houver campos de usuário/senha
        if SIEG_USERNAME and SIEG_PASSWORD:
            try:
                campo_user = page_sieg.query_selector("input[type='email'], input[name='email'], input[name='login']")
                campo_pass = page_sieg.query_selector("input[type='password'], input[name='senha']")
                if campo_user and campo_pass:
                    campo_user.fill(SIEG_USERNAME)
                    campo_pass.fill(SIEG_PASSWORD)
                    btn_login = page_sieg.query_selector("button[type='submit'], button:has-text('Entrar')")
                    if btn_login:
                        btn_login.click()
                        page_sieg.wait_for_timeout(3000)
            except Exception as e:
                logger.debug(f"Autologin no SIEG não disparado ou já logado: {e}")

        sieg_service = SiegService(page_sieg)

        # -------------------------------------------------------------
        # LOOP POR EMPRESA
        # -------------------------------------------------------------
        for idx, empresa in enumerate(empresas, start=1):
            cnpj = empresa["cnpj_digits"]
            razao = empresa["razao_social"]
            logger.info(f"\n--- [{idx}/{len(empresas)}] EMPRESA: {razao} (CNPJ: {cnpj}) ---")

            # 3.1 Busca das chaves NFe de Saída e Entrada diretamente na API REST v1 do SIGA
            chaves_unicas = siga_api.obter_chaves_nfe_empresa(empresa)
            logger.info(f"Total de chaves NFe encontradas para {razao}: {len(chaves_unicas)}")

            if not chaves_unicas:
                logger.info(f"Nenhuma chave NFe pendente para a empresa {razao}. Avançando...")
                relatorio_final.append({
                    "empresa": razao,
                    "cnpj": cnpj,
                    "chaves_encontradas": 0,
                    "status_sieg": "Sem chaves"
                })
                continue

            # 3.3 Automação no SIEG (Modal 'BAIXAR NF-E POR CHAVE DE ACESSO')
            logger.info(f"Enviando {len(chaves_unicas)} chaves ao SIEG...")

            modal_aberto = sieg_service.abrir_modulo_baixar_por_chave()
            if not modal_aberto:
                logger.error(f"Falha ao abrir modal no SIEG para a empresa {razao}.")
                relatorio_final.append({
                    "empresa": razao,
                    "cnpj": cnpj,
                    "chaves_encontradas": len(chaves_unicas),
                    "status_sieg": "Erro ao abrir modal"
                })
                continue

            cert_selecionado = sieg_service.selecionar_certificado_por_cnpj(cnpj)
            if not cert_selecionado:
                logger.warning(f"Certificado para CNPJ {cnpj} não encontrado no SIEG.")
                relatorio_final.append({
                    "empresa": razao,
                    "cnpj": cnpj,
                    "chaves_encontradas": len(chaves_unicas),
                    "status_sieg": "Certificado não encontrado"
                })
                continue

            sucesso_envio = sieg_service.enviar_chaves_nfe(chaves_unicas)
            relatorio_final.append({
                "empresa": razao,
                "cnpj": cnpj,
                "chaves_encontradas": len(chaves_unicas),
                "status_sieg": "Sucesso" if sucesso_envio else "Erro no envio"
            })

        # -------------------------------------------------------------
        # RESUMO FINAL
        # -------------------------------------------------------------
        logger.info("\n=== RESUMO DO PROCESSAMENTO ===")
        for item in relatorio_final:
            logger.info(f"Empresa: {item['empresa']} | CNPJ: {item['cnpj']} | Chaves: {item['chaves_encontradas']} | SIEG: {item['status_sieg']}")

        browser.close()
        logger.info("Processamento concluído com sucesso!")

if __name__ == "__main__":
    executar_pipeline()
