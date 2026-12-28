import os
import re
import unicodedata
import base64
from urllib.parse import urlparse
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


def rich_text_to_md(rich_text_list):
    parts = []
    for rt in rich_text_list:
        text = rt.get("plain_text", "")
        href = rt.get("href")
        ann = rt.get("annotations", {})
        if ann.get("code"):
            text = f"`{text}`"
        if ann.get("bold"):
            text = f"**{text}**"
        if ann.get("italic"):
            text = f"*{text}*"
        if href:
            text = f"[{text}]({href})"
        parts.append(text)
    return "".join(parts)


def upload_to_github(repo_name, file_path, content_bytes, message):
    """Cria ou atualiza um arquivo no repositório do GitHub."""
    url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/contents/{file_path}"
    payload = {
        "message": message,
        "content": base64.b64encode(content_bytes).decode("utf-8"),
    }
    # Se o arquivo já existe, pega o SHA para poder atualizar
    check = requests.get(url, headers=gh_headers)
    if check.status_code == 200:
        payload["sha"] = check.json()["sha"]

    resp = requests.put(url, headers=gh_headers, json=payload)
    resp.raise_for_status()


def fetch_all_blocks(block_id, depth=0):
    """Busca todos os blocos da página recursivamente, mantendo o nível de indentação."""
    blocks = []
    cursor = None
    while True:
        url = f"https://api.notion.com/v1/blocks/{block_id}/children?page_size=100"
        if cursor:
            url += f"&start_cursor={cursor}"
        res = requests.get(url, headers=notion_headers)
        res.raise_for_status()
        data = res.json()
        for b in data.get("results", []):
            b["_depth"] = depth
            blocks.append(b)
            if b.get("has_children") and b.get("type") not in ("child_page", "child_database"):
                blocks.extend(fetch_all_blocks(b["id"], depth + 1))
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return blocks


def extract_notion_content(page_id, repo_name):
    """Converte blocos do Notion em Markdown e sobe imagens/arquivos para assets/."""
    blocks = fetch_all_blocks(page_id)
    md_lines = []
    asset_count = 0

    for b in blocks:
        btype = b.get("type")
        data = b.get(btype, {})
        indent = "  " * b.get("_depth", 0)

        if btype == "heading_1":
            md_lines.append(f"# {rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "heading_2":
            md_lines.append(f"## {rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "heading_3":
            md_lines.append(f"### {rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "toggle":
            md_lines.append(f"### ▸ {rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "paragraph":
            txt = rich_text_to_md(data.get("rich_text", []))
            if txt.strip():
                md_lines.append(f"{indent}{txt}\n")
        elif btype == "bulleted_list_item":
            md_lines.append(f"{indent}- {rich_text_to_md(data.get('rich_text', []))}")
        elif btype == "numbered_list_item":
            md_lines.append(f"{indent}1. {rich_text_to_md(data.get('rich_text', []))}")
        elif btype == "quote":
            md_lines.append(f"> {rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "callout":
            md_lines.append(f"> 💡 {rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "divider":
            md_lines.append("---\n")
        elif btype == "code":
            lang = data.get("language", "")
            code_txt = "".join(rt.get("plain_text", "") for rt in data.get("rich_text", []))
            md_lines.append(f"```{lang}\n{code_txt}\n```\n")
        elif btype in ("image", "file", "pdf"):
            file_type = data.get("type")
            file_url = data.get(file_type, {}).get("url") if file_type else None
            if not file_url:
                continue
            try:
                dl = requests.get(file_url, timeout=30)
                dl.raise_for_status()
                asset_count += 1
                path_name = os.path.basename(urlparse(file_url).path)
                ext = os.path.splitext(path_name)[1] or (".png" if btype == "image" else ".pdf")
                filename = f"asset_{asset_count}{ext}"
                gh_path = f"assets/{filename}"
                upload_to_github(repo_name, gh_path, dl.content, f"assets: add {filename} from Notion")
                if btype == "image":
                    md_lines.append(f"![{filename}]({gh_path})\n")
                else:
                    md_lines.append(f"📎 [{filename}]({gh_path})\n")
            except Exception as e:
                print(f"Aviso: não foi possível baixar {btype}: {e}")
        elif btype in ("embed", "bookmark", "link_preview"):
            link_url = data.get("url")
            if link_url:
                label = "Google Sheets / Drive Template" if "google.com" in link_url else "External Link"
                md_lines.append(f"🔗 [{label}]({link_url})\n")
        else:
            print(f"Bloco ignorado ({btype})")

    return "\n".join(md_lines).strip()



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

    # Só roda se: for Projeto, Concluído e marcado no checkbox "Criar no GitHub"
    if tipo != "Projeto" or "Concluído" not in status or not criar_gh:
        continue

    title_list = props.get("Title", {}).get("title", [])
    title = title_list[0]["plain_text"].strip() if title_list else ""
    if not title:
        continue

    desc_list = props.get("Resumo EN", {}).get("rich_text", [])
    desc = desc_list[0]["plain_text"].strip() if desc_list else f"{title} — Data & Automation project."
    categories = [c["name"] for c in props.get("Categoria", {}).get("multi_select", [])]
    repo_name = slugify(title)

    # 2. Cria o repositório público no GitHub (ou usa o existente se já foi criado)
    create_resp = requests.post(
        "https://api.github.com/user/repos",
        headers=gh_headers,
        json={"name": repo_name, "description": desc, "private": False, "auto_init": False},
    )
    if create_resp.status_code == 422:
        repo_url = f"https://github.com/{GITHUB_USER}/{repo_name}"
        print(f"Repositório '{repo_name}' já existe. Atualizando README e assets...")
    else:
        create_resp.raise_for_status()
        repo_url = create_resp.json()["html_url"]
        print(f"Criado: {repo_url}")

    # 3. Extrai conteúdo real da página do Notion (texto, imagens, arquivos, embeds)
    notion_body_md = extract_notion_content(page["id"], repo_name)
    readme_content = f"# {title}\n\n{desc}\n\n---\n\n{notion_body_md}\n"
    upload_to_github(
        repo_name,
        "README.md",
        readme_content.encode("utf-8"),
        "docs: sync full README and assets from Notion",
    )

    # 4. Atualiza topics (portfolio + pilar)
    topics = ["portfolio"]
    for cat in categories:
        if cat in CATEGORY_TO_TAG:
            topics.append(CATEGORY_TO_TAG[cat])

    requests.put(
        f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/topics",
        headers=gh_headers,
        json={"names": list(set(topics))},
    ).raise_for_status()

    # 5. Salva o link no Notion e desmarca o checkbox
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
    print(f"Finalizado: '{title}' -> {repo_url}")
