import sys
import logging
import time
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
import pandas as pd
from playwright.sync_api import sync_playwright, Page

# Adiciona a raiz do repositório ao sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import (
    SIEG_BASE_URL, SIEG_USERNAME, SIEG_PASSWORD, DOWNLOADS_DIR,
    RELATORIOS_DIR, BROWSER_TIMEOUT, HEADLESS, LOGS_DIR
)
from src.utils.excel_processor import ExcelProcessor
from src.services.sieg_service import SiegService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOGS_DIR / "passo2_sieg.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("Passo2SIEG")


def obter_pastas_empresas() -> Path:
    """Retorna a pasta base de downloads onde estão salvas as empresas."""
    subpastas_downloads = [p for p in DOWNLOADS_DIR.iterdir() if p.is_dir()]
    
    # Se houver subpastas de filtros (ex: CPF_xxx, TODAS_EMPRESAS, FILTRO_xxx)
    pastas_filtro = [p for p in subpastas_downloads if p.name.startswith("CPF_") or p.name.startswith("TODAS_EMPRESAS") or p.name.startswith("FILTRO_")]

    if pastas_filtro:
        # Ordena da mais recente para a mais antiga
        pastas_filtro.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        
        print("\n" + "=" * 70)
        print("📌 PASTAS DISPONÍVEIS PARA PROCESSAR NO SIEG:")
        for idx, p in enumerate(pastas_filtro, start=1):
            print(f" {idx}. {p.name}")
        print("=" * 70 + "\n")
        
        escolha = input(f"Escolha a pasta (1-{len(pastas_filtro)}) ou aperte ENTER para a mais recente [{pastas_filtro[0].name}]: ").strip()
        if escolha.isdigit() and 1 <= int(escolha) <= len(pastas_filtro):
            return pastas_filtro[int(escolha) - 1]
        else:
            return pastas_filtro[0]
    
    return DOWNLOADS_DIR


def executar_passo2():
    logger.info("=== PASSO 2: ENVIO DE CHAVES NFE DE SAÍDA PARA O SIEG ===")

    pasta_base = obter_pastas_empresas()
    logger.info(f"Pasta selecionada para processamento: {pasta_base.resolve()}")

    # Localiza todas as subpastas de empresas no formato CNPJ_Razao (ex: 00057733000162_...)
    pastas_empresas = [p for p in pasta_base.iterdir() if p.is_dir() and re.search(r"^\d{14}_", p.name)]

    if not pastas_empresas:
        # Tenta buscar recursivamente em subpastas dentro da pasta_base ou DOWNLOADS_DIR
        for sub in pasta_base.glob("**/*"):
            if sub.is_dir() and re.search(r"^\d{14}_", sub.name):
                pastas_empresas.append(sub)

    if not pastas_empresas:
        for sub in DOWNLOADS_DIR.glob("**/*"):
            if sub.is_dir() and re.search(r"^\d{14}_", sub.name):
                pastas_empresas.append(sub)

    # Remove duplicatas preservando a ordem
    vistos = set()
    pastas_unicas = []
    for p in pastas_empresas:
        if p.name not in vistos:
            vistos.add(p.name)
            pastas_unicas.append(p)
    pastas_empresas = pastas_unicas

    if not pastas_empresas:
        logger.error("Nenhuma pasta de empresa encontrada com arquivos de NFe.")
        return

    logger.info(f"Localizadas {len(pastas_empresas)} pastas de empresas para verificar no SIEG.")

    # Arquivo para registrar empresas sem certificado no SIEG (salvo em data/relatorios/)
    path_nao_encontradas = RELATORIOS_DIR / "empresas_nao_encontradas_sieg.txt"
    if not path_nao_encontradas.exists():
        path_nao_encontradas.write_text("CNPJ;RAZAO_SOCIAL;MOTIVO\n", encoding="utf-8")

    with sync_playwright() as p:
        logger.info("Iniciando navegador Chrome para o SIEG...")
        browser = p.chromium.launch(headless=HEADLESS, args=["--start-maximized"])
        context = browser.new_context(no_viewport=True, accept_downloads=True)
        page = context.new_page()

        logger.info(f"Navegando para o SIEG: {SIEG_BASE_URL}")
        page.goto(SIEG_BASE_URL, timeout=BROWSER_TIMEOUT, wait_until="domcontentloaded")

        # Tenta autologin se houver credenciais
        if SIEG_USERNAME and SIEG_PASSWORD:
            try:
                campo_user = page.query_selector("input[type='email'], input[name='email'], input[name='login']")
                campo_pass = page.query_selector("input[type='password'], input[name='senha']")
                if campo_user and campo_pass:
                    campo_user.fill(SIEG_USERNAME)
                    campo_pass.fill(SIEG_PASSWORD)
                    btn_login = page.query_selector("button[type='submit'], button:has-text('Entrar')")
                    if btn_login:
                        btn_login.click()
                        page.wait_for_timeout(3000)
            except Exception as e:
                logger.debug(f"Autologin SIEG: {e}")

        # Se ainda não estiver no painel do SIEG, aguarda login manual do usuário
        if "app.sieg.com" in page.url and page.query_selector("input[type='password']"):
            print("\n" + "=" * 70)
            print("📌 LOGIN NO SIEG NECESSÁRIO:")
            print("Efetue o login no SIEG na janela do navegador aberta.")
            print("=" * 70 + "\n")
            input(">>> Pressione ENTER no terminal assim que estiver logado no painel do SIEG... ")

        sieg_service = SiegService(page)
        relatorio_sieg = []

        # Loop por cada pasta de empresa
        for idx, pasta in enumerate(pastas_empresas, start=1):
            match_cnpj = re.match(r"^(\d{14})_(.*)", pasta.name)
            cnpj_digits = match_cnpj.group(1) if match_cnpj else pasta.name[:14]
            razao_social = match_cnpj.group(2).replace("_", " ") if match_cnpj else pasta.name

            logger.info(f"\n[{idx}/{len(pastas_empresas)}] Verificando empresa: {razao_social} ({cnpj_digits})")

            # 1. Carrega chaves de NFe de Saída (Emissor) da empresa
            chaves_saida = []
            
            # Tenta carregar do nfe_emissor.csv
            file_emissor = pasta / "nfe_emissor.csv"
            file_chaves = pasta / "chaves_nfe.csv"

            if file_emissor.exists():
                try:
                    df = pd.read_csv(file_emissor, dtype=str, sep=";")
                    chaves_saida = ExcelProcessor.extract_nfe_keys_from_file(file_emissor)
                except Exception as e:
                    logger.debug(f"Erro ao ler {file_emissor}: {e}")

            if not chaves_saida and file_chaves.exists():
                try:
                    df = pd.read_csv(file_chaves, dtype=str, sep=";")
                    if "TIPO_OPERACAO" in df.columns:
                        df_saida = df[df["TIPO_OPERACAO"] == "EMISSOR"]
                        chaves_saida = df_saida["CHAVE_NFE"].dropna().unique().tolist()
                    else:
                        chaves_saida = df["CHAVE_NFE"].dropna().unique().tolist()
                except Exception as e:
                    logger.debug(f"Erro ao ler {file_chaves}: {e}")

            if not chaves_saida:
                logger.info(f"   ℹ️ Nenhuma chave de NFe de Saída encontrada para {razao_social}.")
                relatorio_sieg.append({
                    "CNPJ": cnpj_digits,
                    "RAZAO": razao_social,
                    "STATUS": "Sem chaves de saída",
                    "TOTAL_CHAVES": 0
                })
                continue

            logger.info(f"   🔑 Encontradas {len(chaves_saida)} chaves de NFe de Saída.")

            # 2. Divide as chaves em lotes de no máximo 500 chaves (limite do SIEG é 800)
            TAMANHO_LOTE = 500
            lotes_chaves = [chaves_saida[i:i + TAMANHO_LOTE] for i in range(0, len(chaves_saida), TAMANHO_LOTE)]
            
            logger.info(f"   📦 Dividido em {len(lotes_chaves)} lote(s) de até {TAMANHO_LOTE} chaves.")

            lotes_com_sucesso = 0
            for idx_lote, lote in enumerate(lotes_chaves, start=1):
                logger.info(f"   -> Processando Lote [{idx_lote}/{len(lotes_chaves)}] com {len(lote)} chaves...")

                # Abre o modal 'BAIXAR NF-E POR CHAVE DE ACESSO' no SIEG
                modal_aberto = sieg_service.abrir_modulo_baixar_por_chave()
                if not modal_aberto:
                    logger.error(f"   ❌ Não foi possível abrir o modal no SIEG para o lote {idx_lote}.")
                    break

                # Pesquisa e seleciona o certificado da empresa no dropdown
                cert_encontrado = sieg_service.selecionar_certificado_por_cnpj(cnpj_digits)

                if not cert_encontrado:
                    logger.warning(f"   ⚠️ CERTIFICADO NÃO ENCONTRADO NO SIEG: {razao_social} ({cnpj_digits})")
                    
                    # Registra no arquivo de empresas não encontradas
                    with open(path_nao_encontradas, "a", encoding="utf-8") as f:
                        f.write(f"{cnpj_digits};{razao_social};Certificado nao cadastrado no SIEG\n")
                    
                    logger.info(f"   📝 Registrado em '{path_nao_encontradas.resolve()}'")

                    # Fecha o modal de forma segura (cancelar ou tecla ESC)
                    try:
                        btn_cancel = page.query_selector("button:has-text('Cancelar')")
                        if btn_cancel and btn_cancel.is_visible():
                            btn_cancel.click(timeout=2000)
                        else:
                            page.keyboard.press("Escape")
                    except Exception:
                        page.keyboard.press("Escape")
                    
                    page.wait_for_timeout(500)
                    break

                # Cola as chaves do lote no campo de texto, clica em + Adicionar e fecha a confirmação
                sucesso_lote = sieg_service.enviar_chaves_nfe(lote)
                if sucesso_lote:
                    lotes_com_sucesso += 1
                
                time.sleep(1)

            relatorio_sieg.append({
                "CNPJ": cnpj_digits,
                "RAZAO": razao_social,
                "STATUS": f"Sucesso ({lotes_com_sucesso}/{len(lotes_chaves)} lotes)",
                "TOTAL_CHAVES": len(chaves_saida)
            })

        # Resumo final do Passo 2
        print("\n" + "=" * 75)
        print("PASSO 2 CONCLUIDO COM SUCESSO!")
        print(f"Empresas Sem Certificado no SIEG salvas em: {path_nao_encontradas.resolve()}")
        print("=" * 75 + "\n")

        browser.close()

if __name__ == "__main__":
    executar_passo2()
