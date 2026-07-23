import requests
import json
import re

env_file = ".env"
with open(env_file, "r", encoding="utf-8") as f:
    text = f.read()

refresh_match = re.search(r"SIGA_REFRESH_TOKEN=(.*)", text)
refresh_token = refresh_match.group(1).strip() if refresh_match else ""

url_token = "https://sso.sefaz.ce.gov.br/auth/realms/sefaz-ad-realm/protocol/openid-connect/token"
payload = {
    "grant_type": "refresh_token",
    "client_id": "painelind-frontend",
    "refresh_token": refresh_token
}
r_tok = requests.post(url_token, data=payload, headers={"Content-Type": "application/x-www-form-urlencoded"})
access_token = r_tok.json()["access_token"]

headers = {
    "Authorization": f"Bearer {access_token}",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://siga.sefaz.ce.gov.br",
    "Referer": "https://siga.sefaz.ce.gov.br/ui/selecao_contribuinte/contribuinte"
}

url = "https://siga.sefaz.ce.gov.br/api/v1/unidades-resumo-malha?size=10"
r = requests.get(url, headers=headers, timeout=10)
data = r.json().get("data", [])

print("Chaves disponíveis no JSON de empresa:")
if data:
    for k in data[0].keys():
        print(f" - {k}: {data[0][k]}")
