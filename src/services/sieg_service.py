import logging
import time
from typing import List, Optional
from playwright.sync_api import Page, ElementHandle
from src.config import SIEG_BASE_URL, BROWSER_TIMEOUT
from src.utils.excel_processor import ExcelProcessor

logger = logging.getLogger(__name__)

class SiegService:
    """
    Serviço de Automação do SIEG via Playwright.
    Abre o modal 'BAIXAR NF-E POR CHAVE DE ACESSO', pesquisa o certificado pelo CNPJ
    e envia o lote de chaves extraídas.
    """

    def __init__(self, page: Page):
        self.page = page

    def abrir_modulo_baixar_por_chave(self) -> bool:
        """Abre ou reutiliza o modal 'BAIXAR NF-E POR CHAVE DE ACESSO' no SIEG."""
        logger.info("Verificando se o modal 'BAIXAR NF-E POR CHAVE DE ACESSO' está aberto no SIEG...")

        try:
            # 1. Se o modal de resumo ('#modalResumeAddKey') estiver cobrindo a tela, fecha ele primeiro!
            resumo_modal = self.page.query_selector("#modalResumeAddKey")
            if resumo_modal and resumo_modal.is_visible():
                logger.info("Fechando popup de resumo ('#modalResumeAddKey') pendente...")
                btn_fechar_resumo = self.page.query_selector("#modalResumeAddKey button:has-text('Fechar'), #modalResumeAddKey button[data-dismiss='modal'], #modalResumeAddKey .close")
                if btn_fechar_resumo and btn_fechar_resumo.is_visible():
                    btn_fechar_resumo.click(timeout=2000)
                else:
                    self.page.keyboard.press("Escape")
                self.page.wait_for_timeout(500)

            # 2. Se o modal principal de adição (#modalAddKey ou textarea) já estiver visível, reutiliza!
            textarea_existente = self.page.query_selector("#modalAddKey textarea, textarea")
            if textarea_existente and textarea_existente.is_visible():
                logger.info("Modal 'BAIXAR NF-E POR CHAVE' já está aberto na tela!")
                return True

            # 3. Caso contrário, clica na opção do painel lateral para abrir o modal
            locators = [
                self.page.get_by_text("BAIXAR NF-E POR CHAVE DE ACESSO", exact=False),
                self.page.locator("*:has-text('BAIXAR NF-E POR CHAVE DE ACESSO')"),
                self.page.locator("div.card:has-text('BAIXAR NF-E POR CHAVE')")
            ]

            target_locator = None
            for loc in locators:
                if loc.count() > 0 and loc.first.is_visible():
                    target_locator = loc.first
                    break

            if target_locator:
                target_locator.click()
                self.page.wait_for_selector("textarea, select", timeout=10000)
                logger.info("Modal 'BAIXAR NF-E POR CHAVE DE ACESSO' aberto com sucesso!")
                return True
            else:
                logger.error("Elemento 'BAIXAR NF-E POR CHAVE DE ACESSO' não foi localizado no painel do SIEG.")
                return False

        except Exception as e:
            logger.error(f"Erro ao abrir módulo de baixar por chave no SIEG: {e}")
            return False

    def selecionar_certificado_por_cnpj(self, cnpj_empresa: str) -> bool:
        """
        Encontra e seleciona no dropdown a opção que corresponde ao CNPJ da empresa.
        Retorna True se encontrou e selecionou o certificado.
        Retorna False se o CNPJ não tiver certificado cadastrado no SIEG.
        """
        cnpj_digits = ExcelProcessor.clean_cnpj(cnpj_empresa)
        logger.info(f"Procurando certificado no SIEG para o CNPJ: {cnpj_digits}...")

        try:
            # Localiza o elemento <select> dentro do modal
            select_element = self.page.query_selector("select")
            if not select_element:
                logger.error("Campo <select> de certificados não foi localizado no modal.")
                return False

            options = select_element.query_selector_all("option")
            target_value: Optional[str] = None
            target_text: Optional[str] = None

            for option in options:
                text = option.inner_text().strip()
                val = option.get_attribute("value") or text
                text_digits = ExcelProcessor.clean_cnpj(text)
                val_digits = ExcelProcessor.clean_cnpj(val)

                # Verifica se os dígitos do CNPJ da empresa estão presentes na opção ou valor do certificado
                if cnpj_digits in text_digits or cnpj_digits in val_digits:
                    target_value = val
                    target_text = text
                    break

            if target_value and target_text:
                select_element.select_option(value=target_value)
                logger.info(f"✅ Certificado selecionado no SIEG: {target_text}")
                return True
            else:
                logger.warning(f"⚠️ Certificado para CNPJ {cnpj_digits} NÃO FOI ENCONTRADO na lista do SIEG!")
                return False

        except Exception as e:
            logger.error(f"Erro ao selecionar certificado no SIEG: {e}")
            return False

    def enviar_chaves_nfe(self, chaves: List[str]) -> bool:
        """
        Preenche as chaves de acesso na caixa de texto e clica no botão '+ Adicionar'.
        """
        if not chaves:
            logger.warning("Nenhuma chave para enviar ao SIEG.")
            return False

        logger.info(f"Enviando {len(chaves)} chaves NFe para o SIEG...")

        try:
            textarea = self.page.query_selector("textarea")
            if not textarea:
                logger.error("Campo de texto (textarea) para colar chaves não foi encontrado.")
                return False

            # Limpa o campo e preenche com todas as chaves (uma por linha)
            textarea.fill("")
            conteudo_chaves = "\n".join(chaves)
            textarea.fill(conteudo_chaves)
            time.sleep(0.5)

            # Procura o botão + Adicionar pelo ID exato #btnAddKeys (conforme DevTools do SIEG)
            locators_btn = [
                self.page.locator("#btnAddKeys"),
                self.page.locator("a#btnAddKeys"),
                self.page.locator("#divButtonsAddKeys a:has-text('Adicionar')"),
                self.page.locator("a:has-text('Adicionar')"),
                self.page.locator("button:has-text('Adicionar')")
            ]

            btn_target = None
            for loc in locators_btn:
                try:
                    count = loc.count()
                    for i in range(count):
                        el = loc.nth(i)
                        if el.is_visible():
                            btn_target = el
                            break
                    if btn_target:
                        break
                except Exception:
                    pass

            if btn_target:
                btn_target.click()
                logger.info("Botão '+ Adicionar' (#btnAddKeys) clicado! Aguardando popup de confirmação...")
                self.page.wait_for_timeout(2000)

                # Aguarda e clica no botão 'Fechar' do modal 'Resumo Geral' (#modalResumeAddKey)
                try:
                    self.page.wait_for_selector("#modalResumeAddKey button", timeout=5000)
                    
                    locators_fechar = [
                        self.page.locator("#modalResumeAddKey button:has-text('Fechar')"),
                        self.page.locator("#modalResumeAddKey button[data-dismiss='modal']"),
                        self.page.locator("#modalResumeAddKey .close"),
                        self.page.locator("button:has-text('Fechar')")
                    ]

                    btn_f_target = None
                    for loc_f in locators_fechar:
                        if loc_f.count() > 0 and loc_f.first.is_visible():
                            btn_f_target = loc_f.first
                            break

                    if btn_f_target:
                        btn_f_target.click(timeout=3000)
                        logger.info("Botão 'Fechar' do resumo (#modalResumeAddKey) clicado com sucesso!")
                    else:
                        self.page.keyboard.press("Escape")
                except Exception as e:
                    logger.debug(f"Aviso ao fechar modal de resumo: {e}")
                    self.page.keyboard.press("Escape")

                self.page.wait_for_timeout(1000)
                return True
            else:
                # Tenta forçar clique por JS no botão do modal se não encontrar via locator
                logger.warning("Tentando localizar o botão + Adicionar via JavaScript...")
                js_click = self.page.evaluate("""
                    () => {
                        const btn = document.getElementById('btnAddKeys') || Array.from(document.querySelectorAll('a, button')).find(b => b.textContent.includes('Adicionar'));
                        if (btn) {
                            btn.click();
                            return true;
                        }
                        return false;
                    }
                """)
                if js_click:
                    logger.info("Botão '+ Adicionar' clicado via JavaScript!")
                    self.page.wait_for_timeout(2000)
                    try:
                        self.page.keyboard.press("Escape")
                    except Exception:
                        pass
                    return True

                logger.error("Botão '+ Adicionar' não foi encontrado no modal.")
                return False

        except Exception as e:
            logger.error(f"Erro ao enviar chaves ao SIEG: {e}")
            return False
