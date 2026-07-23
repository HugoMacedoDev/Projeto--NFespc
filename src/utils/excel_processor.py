import re
import logging
from pathlib import Path
from typing import List, Set
import pandas as pd

logger = logging.getLogger(__name__)

class ExcelProcessor:
    """Processa planilhas (.xlsx, .xls, .csv) baixadas do SIGA para extrair chaves de NFe."""

    @staticmethod
    def clean_cnpj(cnpj_raw: str) -> str:
        """Remove pontuação de CNPJ deixando apenas os números."""
        if not cnpj_raw:
            return ""
        return re.sub(r"\D", "", str(cnpj_raw))

    @staticmethod
    def extract_nfe_keys_from_file(file_path: Path) -> List[str]:
        """
        Lê um arquivo Excel ou CSV e encontra todas as chaves de acesso NFe (44 dígitos numéricos).
        Retorna uma lista de chaves únicas e ordenadas.
        """
        if not file_path.exists():
            logger.error(f"Arquivo não encontrado: {file_path}")
            return []

        chaves_encontradas: Set[str] = set()

        try:
            # Tenta carregar como Excel ou CSV
            if file_path.suffix.lower() in [".xlsx", ".xls"]:
                excel_file = pd.ExcelFile(file_path)
                for sheet_name in excel_file.sheet_names:
                    df = pd.read_excel(excel_file, sheet_name=sheet_name, dtype=str)
                    keys = ExcelProcessor._find_keys_in_dataframe(df)
                    chaves_encontradas.update(keys)
            elif file_path.suffix.lower() == ".csv":
                try:
                    df = pd.read_csv(file_path, dtype=str, sep=None, engine='python')
                except Exception:
                    df = pd.read_csv(file_path, dtype=str, sep=";")
                keys = ExcelProcessor._find_keys_in_dataframe(df)
                chaves_encontradas.update(keys)
            else:
                logger.warning(f"Formato não suportado para extração de chaves: {file_path.suffix}")

        except Exception as e:
            logger.error(f"Erro ao processar arquivo {file_path.name}: {e}")

        result = sorted(list(chaves_encontradas))
        logger.info(f"Extraídas {len(result)} chaves únicas de NFe do arquivo {file_path.name}")
        return result

    @staticmethod
    def _find_keys_in_dataframe(df: pd.DataFrame) -> Set[str]:
        """Varre todo o dataframe procurando sequências numéricas de exatamente 44 dígitos."""
        chaves = set()
        regex_chave = re.compile(r"\b\d{44}\b")

        for col in df.columns:
            # Verifica se o próprio nome da coluna contém uma chave
            matches_col = regex_chave.findall(str(col))
            chaves.update(matches_col)

            # Varre as células da coluna
            series_str = df[col].astype(str).fillna("")
            for cell_value in series_str:
                cell_clean = re.sub(r"\s+", "", cell_value)
                matches = regex_chave.findall(cell_clean)
                for match in matches:
                    chaves.add(match)

        return chaves
