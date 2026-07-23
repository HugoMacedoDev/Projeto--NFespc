from playwright.sync_api import sync_playwright
import time

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()

    page.goto("https://app.sieg.com")
    print("Aguardando você logar no SIEG se necessário...")
    time.sleep(5)

    # Verifica se o modal está aberto
    modal = page.query_selector("#modalAddKey, div.modal")
    if modal:
        print("Modal localizado!")
        buttons = page.query_selector_all("#modalAddKey button, #modalAddKey input, button")
        for idx, btn in enumerate(buttons):
            try:
                txt = btn.inner_text().strip()
                val = btn.get_attribute("value") or ""
                cls = btn.get_attribute("class") or ""
                print(f"Botão {idx}: Texto='{txt}' | Value='{val}' | Class='{cls}'")
            except Exception as e:
                pass
    browser.close()
