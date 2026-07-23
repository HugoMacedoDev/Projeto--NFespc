# Automação SIGA (Sefaz-CE) -> SIEG

Automação desenvolvida em **Python** utilizando **Playwright** e **Pandas** para capturar relatórios de NFe de Saída e Entrada no portal **SIGA (Sefaz-CE)** e enviar automaticamente as chaves de acesso para o sistema **SIEG**.

---

## 🛠️ Requisitos

- Python 3.8+ instalado.
- Playwright instalado com os navegadores do Chromium.

---

## 🚀 Como Instalar e Executar

1. **Instale as dependências Python**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Instale os navegadores do Playwright**:
   ```bash
   python -m playwright install
   ```

3. **Configuração (Opcional)**:
   Copie `.env.example` para `.env` e preencha suas credenciais caso deseje autenticação automática, ou deixe em branco para realizar o login manualmente no navegador que abrirá.

4. **Execute o Script Principal**:
   ```bash
   python main.py
   ```

---

## 📂 Estrutura dos Arquivos

- [main.py](file:///c:/Users/hugom/Github/nfe/main.py): Script orquestrador do fluxo.
- [siga_service.py](file:///c:/Users/hugom/Github/nfe/siga_service.py): Captura empresas e baixa planilhas NFe do SIGA.
- [excel_processor.py](file:///c:/Users/hugom/Github/nfe/excel_processor.py): Extrai e valida chaves NFe de 44 dígitos (.xlsx / .csv).
- [sieg_service.py](file:///c:/Users/hugom/Github/nfe/sieg_service.py): Automatiza o modal "BAIXAR NF-E POR CHAVE DE ACESSO" no SIEG.
- [config.py](file:///c:/Users/hugom/Github/nfe/config.py): URLs, caminhos de diretório e seletores da interface.
