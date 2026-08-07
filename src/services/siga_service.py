import time
import logging
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
import requests

from src.config import SIGA_BASE_URL, SIGA_TOKEN_URL, DOWNLOADS_DIR, BASE_DIR
from src.utils.excel_processor import ExcelProcessor

logger = logging.getLogger(__name__)

class SigaServiceAPI:
    """
    Serviço 100% via API REST (requests) para o SIGA (Sefaz-CE).
    Utiliza as rotas exatas v1 da API:
    - Lista empresas: /api/v1/unidades-resumo
    - Busca NFes: /api/v1/unidades/{cnpj}/documentos-fiscais/nf-e
    - Renovação automática via Keycloak OAuth refresh_token
    """

    CLIENT_ID = "painelind-frontend"

    def __init__(self, access_token: str, refresh_token: Optional[str] = None):
        self.access_token = access_token.strip()
        self.refresh_token = refresh_token.strip() if refresh_token else ""
        self.token_expiry_time = time.time() + 280
        self.session = requests.Session()
        self._atualizar_headers()

    def _atualizar_headers(self):
        """Atualiza os cabeçalhos padrão com o Bearer token atual."""
        self.session.headers.update({
            "Authorization": f"Bearer {self.access_token}",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Origin": SIGA_BASE_URL,
            "Referer": f"{SIGA_BASE_URL}/"
        })

    def renovar_token_se_necessario(self) -> bool:
        """Renova o token se estiver expirado ou perto de expirar."""
        if time.time() >= self.token_expiry_time and self.refresh_token:
            return self.renovar_token()
        return True

    def renovar_token(self) -> bool:
        """Efetua requisição POST no Keycloak do SEFAZ-CE para renovar o access_token."""
        if not self.refresh_token:
            logger.warning("Nenhum refresh_token disponível para renovação automática.")
            return False

        logger.info("Renovando access_token do SIGA via Keycloak...")
        payload = {
            "grant_type": "refresh_token",
            "client_id": self.CLIENT_ID,
            "refresh_token": self.refresh_token
        }
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "Mozilla/5.0"
        }

        try:
            response = requests.post(SIGA_TOKEN_URL, data=payload, headers=headers, timeout=15)
            if response.status_code == 200:
                data = response.json()
                self.access_token = data.get("access_token", self.access_token)
                self.refresh_token = data.get("refresh_token", self.refresh_token)
                expires_in = data.get("expires_in", 300)
                self.token_expiry_time = time.time() + (expires_in - 20)
                self._atualizar_headers()
                logger.info(f"[OK] Token renovado no Keycloak! Novo vencimento em {expires_in}s.")
                return True
            else:
                logger.error(f"Erro ao renovar token (HTTP {response.status_code}): {response.text}")
                return self.solicitar_novo_token_no_terminal()
        except Exception as e:
            logger.error(f"Exceção na renovação do token: {e}")
            return self.solicitar_novo_token_no_terminal()

    @staticmethod
    def extrair_jwt_tokens(texto: str) -> Dict[str, str]:
        """
        Extrai tokens JWT (que começam com eyJ...) de qualquer texto ou JSON colado pelo usuário.
        Limpa automaticamente aspas (", '), vírgulas (,), dois pontos (:), espaços e palavras como 'Bearer'.
        """
        if not texto:
            return {"access_token": "", "refresh_token": ""}

        # Busca por padrões de Token JWT (começam com eyJ e possuem 3 partes separadas por ponto)
        pattern = r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
        jwts = re.findall(pattern, texto)

        access_token = jwts[0] if len(jwts) >= 1 else ""
        refresh_token = jwts[1] if len(jwts) >= 2 else ""

        # Fallback de limpeza caso o token não siga a estrutura exata do regex
        if not access_token:
            clean = texto.strip()
            # Remove palavras e caracteres comuns de devtools
            clean = re.sub(r'^(access_token|refresh_token|Bearer|["\':,\s])+', '', clean, flags=re.IGNORECASE)
            clean = re.sub(r'["\':,\s]+$', '', clean)
            access_token = clean

        return {"access_token": access_token, "refresh_token": refresh_token}

    def solicitar_novo_token_no_terminal(self) -> bool:
        """
        Exibe mensagem clara no terminal solicitando que o usuário cole o novo token ou JSON do SIGA.
        Atualiza as variáveis e salva o novo token no arquivo .env.
        """
        print("\n" + "=" * 75)
        print("[ALERTA DE AUTENTICACAO] O access_token e o refresh_token do SIGA expiraram ou sao invalidos!")
        print("Para continuar:")
        print("1. Abra o DevTools (F12) no navegador onde o SIGA esta aberto.")
        print("2. Na aba Network, procure a resposta do '/token' e copie a linha ou o JSON.")
        print("   (Nao se preocupe com aspas \", virgulas , ou formatacao, o sistema limpa sozinho!)")
        print("=" * 75 + "\n")

        entrada = input(">>> Cole aqui o access_token, refresh_token ou o JSON do DevTools e aperte ENTER:\n").strip()

        if not entrada:
            logger.error("Nenhum token fornecido.")
            return False

        tokens = self.extrair_jwt_tokens(entrada)
        new_access = tokens["access_token"]
        new_refresh = tokens["refresh_token"]

        # Se só colou o access_token e não tinha refresh_token no texto
        if new_access and not new_refresh:
            print("\n>>> (Opcional) Cole agora o REFRESH_TOKEN do SIGA:")
            entrada_refresh = input(">>> REFRESH_TOKEN (ou de ENTER para pular): ").strip()
            if entrada_refresh:
                parsed_refresh = self.extrair_jwt_tokens(entrada_refresh)
                new_refresh = parsed_refresh["access_token"] or entrada_refresh

        if new_access:
            self.access_token = new_access
            if new_refresh:
                self.refresh_token = new_refresh
            self.token_expiry_time = time.time() + 280
            self._atualizar_headers()
            self._salvar_tokens_no_env(self.access_token, self.refresh_token)
            logger.info("[OK] Novos tokens higienizados, configurados e salvos no .env!")
            return True

        return False

    def _salvar_tokens_no_env(self, access_token: str, refresh_token: str):
        """Atualiza o arquivo .env com os novos tokens."""
        env_path = BASE_DIR / ".env"
        try:
            if env_path.exists():
                content = env_path.read_text(encoding="utf-8")
                # Atualiza access token
                if "SIGA_ACCESS_TOKEN=" in content:
                    content = re.sub(r"SIGA_ACCESS_TOKEN=.*", f"SIGA_ACCESS_TOKEN={access_token}", content)
                else:
                    content += f"\nSIGA_ACCESS_TOKEN={access_token}"

                # Atualiza refresh token
                if refresh_token:
                    if "SIGA_REFRESH_TOKEN=" in content:
                        content = re.sub(r"SIGA_REFRESH_TOKEN=.*", f"SIGA_REFRESH_TOKEN={refresh_token}", content)
                    else:
                        content += f"\nSIGA_REFRESH_TOKEN={refresh_token}"

                env_path.write_text(content, encoding="utf-8")
                logger.info("Arquivo .env atualizado com o novo token.")
        except Exception as e:
            logger.debug(f"Não foi possível salvar novos tokens no .env: {e}")

    def obter_contribuintes(self) -> List[Dict[str, Any]]:
        """
        Obtém a lista de empresas (contribuintes) do SIGA chamando os endpoints REST do backend.
        """
        self.renovar_token_se_necessario()

        endpoints = [
            f"{SIGA_BASE_URL}/api/v1/unidades-resumo-malha?size=2000",
            f"{SIGA_BASE_URL}/api/v1/unidades-resumo-malha?sort=nomRazaoSocial,asc&size=2000",
            f"{SIGA_BASE_URL}/api/v1/unidades-resumo-malha"
        ]

        empresas: List[Dict[str, Any]] = []

        for url in endpoints:
            logger.info(f"Consultando lista de contribuintes em: {url}...")
            try:
                res = self.session.get(url, timeout=15)
                logger.info(f"Resposta de {url} -> Status HTTP: {res.status_code}")

                if res.status_code == 401 and self.refresh_token:
                    if self.renovar_token():
                        res = self.session.get(url, timeout=15)
                        logger.info(f"Após renovação -> Status HTTP: {res.status_code}")

                if res.status_code == 200:
                    data = res.json()
                    # Extrai lista de itens do campo 'data' ou do proprio objeto
                    if isinstance(data, dict):
                        lista_raw = data.get("data", data.get("content", []))
                    elif isinstance(data, list):
                        lista_raw = data
                    else:
                        lista_raw = []

                    for item in lista_raw:
                        if isinstance(item, dict):
                            cnpj = str(item.get("cnpj") or item.get("numCnpj") or item.get("cnpjContribuinte") or item.get("numCnpjCgf") or item.get("numCnpjFormatado") or "")
                            cgf = str(item.get("cgf") or item.get("numCgf") or "")
                            razao = str(item.get("razaoSocial") or item.get("nomRazaoSocial") or item.get("nome") or item.get("nomContribuinte") or "")

                            cnpj_clean = ExcelProcessor.clean_cnpj(cnpj)
                            if cnpj_clean and len(cnpj_clean) == 14:
                                empresas.append({
                                    "cnpj": cnpj,
                                    "cnpj_digits": cnpj_clean,
                                    "cgf": cgf,
                                    "razao_social": razao or cnpj,
                                    "raw_data": item
                                })

                    if empresas:
                        # Remove duplicadas por CNPJ
                        vistos = set()
                        empresas_unicas = []
                        for emp in empresas:
                            if emp["cnpj_digits"] not in vistos:
                                vistos.add(emp["cnpj_digits"])
                                empresas_unicas.append(emp)
                        logger.info(f"[OK] {len(empresas_unicas)} empresas capturadas da API v1 do SIGA!")
                        return empresas_unicas
            except Exception as e:
                logger.debug(f"Erro ao consultar {url}: {e}")

        # Se tentou todos os endpoints e não encontrou empresas, solicita novo token no terminal
        logger.warning("Nenhum endpoint retornou empresas com o token atual.")
        if self.solicitar_novo_token_no_terminal():
            logger.info("Re-tentando busca de empresas com o novo token...")
            return self.obter_contribuintes()

        return empresas

    @staticmethod
    def is_nfe_autorizada(item: dict) -> bool:
        """
        Verifica se a NF-e possui status AUTORIZADA.
        Retorna True para codResultadoProcessamento == 100/150 ou resultadoProcessamento contendo 'AUTORIZAD'.
        """
        if not isinstance(item, dict):
            return False
        resultado = str(item.get("resultadoProcessamento", "")).upper()
        codigo = str(item.get("codResultadoProcessamento", "")).strip()
        return "AUTORIZAD" in resultado or codigo in ["100", "150"]

    def obter_chaves_nfe_empresa(self, empresa: Dict[str, Any]) -> List[str]:
        """
        Consulta as NFes de Entrada e Saída da empresa diretamente na API REST v1 do SIGA.
        Retorna a lista de chaves de 44 dígitos apenas das NF-es autorizadas.
        """
        self.renovar_token_se_necessario()

        cnpj_digits = empresa["cnpj_digits"]
        razao = empresa["razao_social"]
        logger.info(f"Buscando NFes na API para {razao} ({cnpj_digits})...")

        chaves_encontradas = set()
        regex_chave = re.compile(r"\b\d{44}\b")
        tipos_operacao = ["SAIDA", "ENTRADA"]

        for tipo in tipos_operacao:
            page = 0
            lista_nfe_todas_paginas = []
            while True:
                url = f"{SIGA_BASE_URL}/api/v1/unidades/{cnpj_digits}/documentos-fiscais/nf-e?size=500&page={page}&sort=datEmissao,asc&tipo-operacao={tipo}"
                logger.info(f"Requisitando NFe de {tipo} (página {page}): {url}")

                try:
                    res = self.session.get(url, timeout=20)
                    if res.status_code == 401 and self.refresh_token:
                        if self.renovar_token():
                            res = self.session.get(url, timeout=20)

                    if res.status_code == 200:
                        data_json = res.json()
                        lista_page = data_json.get("data", []) if isinstance(data_json, dict) else (data_json if isinstance(data_json, list) else [])

                        if not isinstance(lista_page, list) or len(lista_page) == 0:
                            break

                        lista_nfe_todas_paginas.extend(lista_page)
                        if len(lista_page) < 500:
                            break
                        page += 1
                    else:
                        logger.warning(f"NFe {tipo} retornou status HTTP {res.status_code} para {cnpj_digits} na página {page}")
                        break

                except Exception as e:
                    logger.error(f"Erro ao consultar NFe {tipo} para {cnpj_digits} na página {page}: {e}")
                    break

            chaves_tipo = set()
            for item in lista_nfe_todas_paginas:
                if isinstance(item, dict) and self.is_nfe_autorizada(item):
                    chave = item.get("chaveAcesso") or item.get("chave")
                    if not chave:
                        matches = regex_chave.findall(str(item))
                        if matches:
                            chave = matches[0]
                    if chave and len(chave) == 44:
                        chaves_tipo.add(chave)

            chaves_encontradas.update(chaves_tipo)
            logger.info(f"NFe {tipo}: {len(chaves_tipo)} chaves AUTORIZADAS encontradas (de {len(lista_nfe_todas_paginas)} notas no total).")

        result = sorted(list(chaves_encontradas))
        logger.info(f"Total para {razao}: {len(result)} chaves NFe autorizadas de 44 dígitos.")
        return result
