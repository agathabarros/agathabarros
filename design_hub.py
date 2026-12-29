import os
import requests

NOTION_TOKEN = os.environ["NOTION_TOKEN"]
HUB_PAGE_ID = os.environ["NOTION_HUB_ID"].strip()

notion_headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json",
}

# Gradiente abstrato minimalista em tons de azul claro (profissional e limpo)
MINIMAL_BLUE_COVER = "https://images.unsplash.com/photo-1557682250-33bd709cbe85?auto=format&fit=crop&w=1600&q=80"

payload = {
    "icon": {"type": "emoji", "emoji": "🔹"},
    "cover": {"type": "external", "external": {"url": MINIMAL_BLUE_COVER}},
}

res = requests.patch(
    f"https://api.notion.com/v1/pages/{HUB_PAGE_ID}",
    headers=notion_headers,
    json=payload,
)
if not res.ok:
    print("ERRO HEADER:", res.text)
res.raise_for_status()
print("Capa minimalista azul claro aplicada com sucesso (nenhum conteúdo foi apagado)!")
