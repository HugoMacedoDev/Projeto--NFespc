import time
import logging
import sys
import re
from pathlib import Path
from typing import List, Dict, Any
import pandas as pd
import requests

# Adiciona a raiz do repositório ao sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import SIGA_BASE_URL, SIGA_TOKEN_URL, DOWNLOADS_DIR, SIGA_ACCESS_TOKEN, SIGA_REFRESH_TOKEN, LOGS_DIR
from src.services.siga_service import SigaServiceAPI
from src.utils.excel_processor import ExcelProcessor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOGS_DIR / "passo1_siga.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("Passo1SIGA")

def executar_passo1():
    logger.info("=== PASSO 1: EXTRAÇÃO DE EMPRESAS E TABELAS DE NFE DO SIGA ===")

    print("\n" + "=" * 75)
    print("📌 FILTRO 1: EMPRESA (CPF / CNPJ / NOME)")
    print("Digite um CPF, CNPJ ou Nome da empresa, ou pressione ENTER para TODAS.")
    print("=" * 75)
    filtro_input = input(">>> Digite CPF/CNPJ/Nome (ou ENTER para todas): ").strip()
    cpf_digits = re.sub(r"\D", "", filtro_input)

    print("\n" + "=" * 75)
    print("📌 FILTRO 2: PERÍODO / TEMPO (MÊS/ANO OU DATA)")
    print("Exemplos: '2026-06' ou '06/2026' (Junho/2026), '2026' (Ano todo) ou ENTER para tudo.")
    print("=" * 75)
    filtro_tempo_input = input(">>> Digite o período/tempo (ou ENTER para todo o período): ").strip().strip("'\"")

    # Normaliza formato de mês/ano (ex: 06/2026 -> 2026-06)
    periodo_str = ""
    dat_ref_param = ""
    if filtro_tempo_input:
        match_mes_ano = re.match(r"^(\d{2})[/.-](\d{4})$", filtro_tempo_input)
        match_ano_mes = re.match(r"^(\d{4})[/.-](\d{2})$", filtro_tempo_input)
        match_ano = re.match(r"^(\d{4})$", filtro_tempo_input)

        if match_mes_ano:
            periodo_str = f"{match_mes_ano.group(2)}-{match_mes_ano.group(1)}"
            dat_ref_param = f"{periodo_str}-01"
        elif match_ano_mes:
            periodo_str = f"{match_ano_mes.group(1)}-{match_ano_mes.group(2)}"
            dat_ref_param = f"{periodo_str}-01"
        elif match_ano:
            periodo_str = match_ano.group(1)
            dat_ref_param = f"{periodo_str}-01-01"
        else:
            periodo_str = filtro_tempo_input

    # Define a pasta base de destino incluindo a identificação do período se filtrado
    sufixo_tempo = f"_PERIODO_{periodo_str}" if periodo_str else ""
    
    if cpf_digits:
        pasta_destino_base = DOWNLOADS_DIR / f"CPF_{cpf_digits}{sufixo_tempo}"
    elif filtro_input:
        filtro_clean = re.sub(r'[\\/*?:"<>|]', "", filtro_input).replace(" ", "_")
        pasta_destino_base = DOWNLOADS_DIR / f"FILTRO_{filtro_clean}{sufixo_tempo}"
    else:
        pasta_destino_base = DOWNLOADS_DIR / f"TODAS_EMPRESAS{sufixo_tempo}"

    pasta_destino_base.mkdir(parents=True, exist_ok=True)

    # 1. Carrega Tokens do .env / Config
    access_token = SIGA_ACCESS_TOKEN
    refresh_token = SIGA_REFRESH_TOKEN

    siga_api = SigaServiceAPI(access_token=access_token, refresh_token=refresh_token)

    # 2. Puxa todas as empresas do SIGA
    logger.info("Solicitando lista de empresas à API do SIGA...")
    todas_empresas = siga_api.obter_contribuintes()

    if not todas_empresas:
        logger.error("Nenhuma empresa capturada. Verifique se o token é válido.")
        return

    # Aplica o filtro por CPF / CNPJ / Nome se informado
    if filtro_input:
        empresas = []
        filtro_lower = filtro_input.lower()
        for emp in todas_empresas:
            raw_str = str(emp.get("raw_data", "")).lower()
            cnpj = emp["cnpj_digits"]
            razao = emp["razao_social"].lower()
            if cpf_digits in cnpj or cpf_digits in raw_str or filtro_lower in razao or filtro_lower in raw_str:
                empresas.append(emp)
        logger.info(f"[OK] Filtro de empresa aplicado '{filtro_input}': {len(empresas)} de {len(todas_empresas)} empresas encontradas.")
    else:
        empresas = todas_empresas
        logger.info(f"[OK] Total de {len(empresas)} empresas encontradas.")

    if not empresas:
        logger.warning(f"Nenhuma empresa corresponde ao filtro '{filtro_input}'.")
        return

    # 3. Exporta a lista de empresas filtradas para um CSV dentro da pasta do filtro
    df_empresas = pd.DataFrame([
        {
            "CNPJ_FORMATADO": emp["cnpj"],
            "CNPJ_APENAS_NUMEROS": emp["cnpj_digits"],
            "CGF": emp["cgf"],
            "RAZAO_SOCIAL": emp["razao_social"],
            "REGIME": emp.get("raw_data", {}).get("regime", ""),
            "SITUACAO": emp.get("raw_data", {}).get("situacao", "")
        }
        for emp in empresas
    ])

    path_csv_empresas = pasta_destino_base / "empresas_siga.csv"
    df_empresas.to_csv(path_csv_empresas, index=False, encoding="utf-8-sig", sep=";")
    logger.info(f"[SALVO] Tabela de empresas salva em: {path_csv_empresas.resolve()}")

    # 4. Puxa e baixa as tabelas de NFe organizando por pasta de empresa
    todas_chaves_registros = []

    for idx, emp in enumerate(empresas, start=1):
        cnpj_digits = emp["cnpj_digits"]
        razao = emp["razao_social"]

        # Nome de pasta seguro para o sistema de arquivos
        razao_limpa = re.sub(r'[\\/*?:"<>|]', "", razao).replace(" ", "_")[:40]
        pasta_empresa = pasta_destino_base / f"{cnpj_digits}_{razao_limpa}"
        pasta_empresa.mkdir(exist_ok=True)

        logger.info(f"\n[{idx}/{len(empresas)}] Criando pasta e processando NFe para: {razao} ({cnpj_digits})")
        logger.info(f"   [PASTA]: {pasta_empresa.relative_to(DOWNLOADS_DIR)}")

        chaves_empresa = []

        tipos_operacao = [
            ("EMISSOR", "SAIDA"),
            ("DESTINATARIO", "ENTRADA")
        ]

        for nome_tipo, codigo_tipo in tipos_operacao:
            url_nfe = f"{SIGA_BASE_URL}/api/v1/unidades/{cnpj_digits}/documentos-fiscais/nf-e?size=500&page=1&sort=datEmissao,asc&tipo-operacao={codigo_tipo}"
            if dat_ref_param:
                url_nfe += f"&dat-referencia={dat_ref_param}"

            logger.info(f"   -> Puxando tabela NFe [{nome_tipo}]...")

            try:
                res = siga_api.session.get(url_nfe, timeout=20)
                if res.status_code == 401 and siga_api.refresh_token:
                    if siga_api.renovar_token():
                        res = siga_api.session.get(url_nfe, timeout=20)

                if res.status_code == 200:
                    data_json = res.json()
                    lista_nfe = data_json.get("data", []) if isinstance(data_json, dict) else data_json

                    if isinstance(lista_nfe, list) and len(lista_nfe) > 0:
                        # Se houver filtro de tempo, filtra adicionalmente pela data de emissão/referência
                        if periodo_str:
                            lista_nfe_filtrada = []
                            for item_nfe in lista_nfe:
                                dt = str(item_nfe.get("datEmissao", "") or item_nfe.get("datReferencia", ""))
                                if periodo_str in dt:
                                    lista_nfe_filtrada.append(item_nfe)
                            lista_nfe = lista_nfe_filtrada

                    if isinstance(lista_nfe, list) and len(lista_nfe) > 0:
                        # Salva a tabela de NFe do tipo dentro da pasta da empresa
                        file_nfe_csv = pasta_empresa / f"nfe_{nome_tipo.lower()}.csv"
                        df_nfe_emp = pd.DataFrame(lista_nfe)
                        df_nfe_emp.to_csv(file_nfe_csv, index=False, encoding="utf-8-sig", sep=";")
                        logger.info(f"   [SALVO] Tabela NFe [{nome_tipo}]: {file_nfe_csv.name} ({len(lista_nfe)} notas)")

                        # Extrai as chaves de 44 dígitos dos registros filtrados
                        text_filtrado = str(lista_nfe)
                        chaves_encontradas = set(re.findall(r"\b\d{44}\b", text_filtrado))
                        for chave in sorted(list(chaves_encontradas)):
                            reg = {
                                "CNPJ": cnpj_digits,
                                "RAZAO_SOCIAL": razao,
                                "TIPO_OPERACAO": nome_tipo,
                                "CHAVE_NFE": chave
                            }
                            todas_chaves_registros.append(reg)
                            chaves_empresa.append(reg)
                    else:
                        logger.info(f"   [INFO] Nenhuma NFe encontrada para [{nome_tipo}] no período selecionado.")
                else:
                    logger.warning(f"   [AVISO] API retornou status HTTP {res.status_code} para NFe [{nome_tipo}].")

            except Exception as e:
                logger.error(f"   [ERRO] Falha ao puxar NFe [{nome_tipo}]: {e}")

        # Salva também um CSV individual de chaves na pasta da própria empresa
        if chaves_empresa:
            df_chaves_emp = pd.DataFrame(chaves_empresa)
            path_chaves_emp = pasta_empresa / "chaves_nfe.csv"
            df_chaves_emp.to_csv(path_chaves_emp, index=False, encoding="utf-8-sig", sep=";")
            
            # Salva também arquivo .txt apenas com as chaves (1 por linha)
            txt_chaves_emp = pasta_empresa / "chaves_nfe.txt"
            txt_chaves_emp.write_text("\n".join(df_chaves_emp["CHAVE_NFE"].unique()), encoding="utf-8")
            logger.info(f"   [OK] Total de {len(df_chaves_emp)} chaves salvas na pasta da empresa.")

    # 5. Salva todas as chaves extraídas num CSV consolidado geral
    df_chaves = pd.DataFrame(todas_chaves_registros)
    path_csv_chaves = pasta_destino_base / "chaves_nfe_todas_empresas.csv"
    df_chaves.to_csv(path_csv_chaves, index=False, encoding="utf-8-sig", sep=";")

    print("\n" + "=" * 75)
    print("PASSO 1 CONCLUIDO COM SUCESSO!")
    print(f"1. Diretorio de Destino: {pasta_destino_base.resolve()}")
    print(f"2. Empresas Processadas: {len(empresas)}")
    print(f"3. Chaves NFe Extraidas: {len(df_chaves)}")
    print("=" * 75 + "\n")

if __name__ == "__main__":
    executar_passo1()
