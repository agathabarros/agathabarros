import os
import re
import unicodedata
import base64
import requests

GITHUB_USER = "agathabarros"
GH_PAT = os.environ["GH_PAT"]
NOTION_TOKEN = os.environ["NOTION_TOKEN"]
DATA_SOURCE_ID = "2447941d-c3d6-80c6-9756-000bacf10d38"

gh_headers = {
    "Authorization": f"Bearer {GH_PAT}",
    "Accept": "application/vnd.github+json",
}

notion_headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2025-09-03",
    "Content-Type": "application/json",
}

CATEGORY_TO_TAG = {
    "Data Analytics": "analytics",
    "Automation": "automation",
    "Apps & Engineering": "app",
}

def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    return re.sub(r"[\s_-]+", "-", text)[:80]

def get_select_or_status(prop):
    if not prop:
        return ""
    ptype = prop.get("type")
    if ptype in ("select", "status") and prop.get(ptype):
        return prop[ptype].get("name", "")
    return ""

# 1. Busca projetos no Notion
res = requests.post(
    f"https://api.notion.com/v1/data_sources/{DATA_SOURCE_ID}/query",
    headers=notion_headers,
    json={},
)
res.raise_for_status()

for page in res.json().get("results", []):
    props = page.get("properties", {})

    tipo = get_select_or_status(props.get("Tipo"))
    status = get_select_or_status(props.get("status"))
    criar_gh = props.get("Criar no GitHub", {}).get("checkbox", False)
    current_url = props.get("URL", {}).get("url") or ""

    # Só cria se: for Projeto, Concluído, marcado no checkbox e ainda sem link do GitHub
    if tipo != "Projeto" or "Concluído" not in status or not criar_gh or "github.com" in current_url:
        continue

    title_list = props.get("Title", {}).get("title", [])
    title = title_list[0]["plain_text"].strip() if title_list else ""
    if not title:
        continue

    desc_list = props.get("Resumo EN", {}).get("rich_text", [])
    desc = desc_list[0]["plain_text"].strip() if desc_list else f"{title} — Data & Automation project."

    categories = [c["name"] for c in props.get("Categoria", {}).get("multi_select", [])]
    repo_name = slugify(title)

    # 2. Cria o repositório público no GitHub
    create_resp = requests.post(
        "https://api.github.com/user/repos",
        headers=gh_headers,
        json={
            "name": repo_name,
            "description": desc,
            "private": False,
            "auto_init": False,
        },
    )
    if create_resp.status_code == 422:
        print(f"Repositório '{repo_name}' já existe no GitHub. Pulando criação...")
        repo_url = f"https://github.com/{GITHUB_USER}/{repo_name}"
    else:
        create_resp.raise_for_status()
        repo_url = create_resp.json()["html_url"]
        print(f"Criado: {repo_url}")

        # 3. Cria um README.md inicial estruturado no novo repo
        readme_content = f"""# {title}

{desc}

## Overview
- **Category:** {", ".join(categories) if categories else "Data & Automation"}
- **Status:** Completed

## Problem & Solution
*(Add context, methodology, and business impact here.)*

## Tech Stack
- Python / SQL / BI
"""
        encoded = base64.b64encode(readme_content.encode("utf-8")).decode("utf-8")
        requests.put(
            f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/contents/README.md",
            headers=gh_headers,
            json={
                "message": "docs: initial README from Notion",
                "content": encoded,
            },
        ).raise_for_status()

    # 4. Adiciona os topics (portfolio + pilar)
    topics = ["portfolio"]
    for cat in categories:
        if cat in CATEGORY_TO_TAG:
            topics.append(CATEGORY_TO_TAG[cat])

    requests.put(
        f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/topics",
        headers=gh_headers,
        json={"names": list(set(topics))},
    ).raise_for_status()

    # 5. Atualiza o Notion com o link do novo repo e desmarca o checkbox
    requests.patch(
        f"https://api.notion.com/v1/pages/{page['id']}",
        headers=notion_headers,
        json={
            "properties": {
                "URL": {"url": repo_url},
                "Criar no GitHub": {"checkbox": False},
            }
        },
    ).raise_for_status()
    print(f"Notion atualizado para '{title}' -> {repo_url}")
