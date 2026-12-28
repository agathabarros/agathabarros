import os
import re
import requests

GITHUB_USER = "agathabarros"
TOPIC_FILTER = "portfolio"

NOTION_TOKEN = os.environ["NOTION_TOKEN"]
DATA_SOURCE_ID = "2447941d-c3d6-80c6-9756-000bacf10d38"  # Projetos e Cursos

notion_headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2025-09-03",
    "Content-Type": "application/json",
}

gh_headers = {
    "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
    "Accept": "application/vnd.github+json",
}

# Mapeamento: tag do GitHub -> (Título no README, Nome da Categoria no Notion)
PILLARS = {
    "analytics": ("### 📊 Data Analytics & BI", "Data Analytics"),
    "automation": ("### ⚙️ Automation & Data Products", "Automation"),
    "app": ("### 💻 Apps & Engineering", "Apps & Engineering"),
}


def fetch_repo_readme(repo_name):
    """Busca o README.md bruto de um repositório no GitHub."""
    headers = {**gh_headers, "Accept": "application/vnd.github.raw+json"}
    res = requests.get(
        f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/readme",
        headers=headers,
    )
    if res.status_code == 200:
        return res.text
    return ""


def clean_inline_md(text):
    """Remove formatações HTML/markdown simples para ficar limpo no Notion."""
    text = re.sub(r"<[^>]+>", "", text)  # remove tags HTML
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)  # remove imagens markdown
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)  # [texto](url) -> texto (url)
    text = re.sub(r"[*_`]", "", text)
    return text.strip()


def markdown_to_notion_blocks(md_text):
    """Converte um README em Markdown para blocos nativos do Notion."""
    blocks = [
        {
            "object": "block",
            "type": "callout",
            "callout": {
                "icon": {"type": "emoji", "emoji": "🔄"},
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": "README sincronizado automaticamente do GitHub. Edite no repositório para atualizar aqui."},
                    }
                ],
            },
        }
    ]

    if not md_text.strip():
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": [{"type": "text", "text": {"content": "Este repositório ainda não possui um README.md."}}]
            },
        })
        return blocks

    in_code_block = False
    code_lines = []

    for raw_line in md_text.splitlines():
        line = raw_line.rstrip()

        # Blocos de código ```
        if line.strip().startswith("```"):
            if in_code_block:
                code_content = "\n".join(code_lines)[:1950]
                if code_content.strip():
                    blocks.append({
                        "object": "block",
                        "type": "code",
                        "code": {
                            "language": "plain text",
                            "rich_text": [{"type": "text", "text": {"content": code_content}}],
                        },
                    })
                code_lines = []
                in_code_block = False
            else:
                in_code_block = True
            continue

        if in_code_block:
            code_lines.append(line)
            continue

        stripped = line.strip()
        if not stripped:
            continue

        # Divisor ---
        if stripped in ("---", "***", "___"):
            blocks.append({"object": "block", "type": "divider", "divider": {}})
            continue

        # Títulos (#, ##, ###)
        if stripped.startswith("### "):
            content = clean_inline_md(stripped[4:])[:1950]
            if content:
                blocks.append({
                    "object": "block",
                    "type": "heading_3",
                    "heading_3": {"rich_text": [{"type": "text", "text": {"content": content}}]},
                })
        elif stripped.startswith("## "):
            content = clean_inline_md(stripped[3:])[:1950]
            if content:
                blocks.append({
                    "object": "block",
                    "type": "heading_2",
                    "heading_2": {"rich_text": [{"type": "text", "text": {"content": content}}]},
                })
        elif stripped.startswith("# "):
            content = clean_inline_md(stripped[2:])[:1950]
            if content:
                blocks.append({
                    "object": "block",
                    "type": "heading_1",
                    "heading_1": {"rich_text": [{"type": "text", "text": {"content": content}}]},
                })
        # Listas com marcador (- ou *)
        elif stripped.startswith(("- ", "* ")):
            content = clean_inline_md(stripped[2:])[:1950]
            if content:
                blocks.append({
                    "object": "block",
                    "type": "bulleted_list_item",
                    "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": content}}]},
                })
        # Parágrafo comum
        else:
            content = clean_inline_md(stripped)[:1950]
            if content:
                blocks.append({
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {"rich_text": [{"type": "text", "text": {"content": content}}]},
                })

    return blocks


def sync_page_body(page_id, md_text):
    """Insere o README do GitHub apenas se a página no Notion estiver vazia."""
    children_res = requests.get(
        f"https://api.notion.com/v1/blocks/{page_id}/children?page_size=10",
        headers=notion_headers,
    )
    if children_res.ok:
        existing_blocks = children_res.json().get("results", [])
        # Ignora se a página já tiver qualquer bloco que não seja um parágrafo em branco
        has_content = any(
            not (b.get("type") == "paragraph" and not b.get("paragraph", {}).get("rich_text"))
            for b in existing_blocks
        )
        if has_content:
            print(f"Página {page_id} já tem conteúdo no Notion. Pulando README...")
            return

    # Se estiver vazia, insere o README do GitHub em lotes de até 100 blocos
    new_blocks = markdown_to_notion_blocks(md_text)
    for i in range(0, len(new_blocks), 100):
        batch = new_blocks[i : i + 100]
        resp = requests.patch(
            f"https://api.notion.com/v1/blocks/{page_id}/children",
            headers=notion_headers,
            json={"children": batch},
        )
        if not resp.ok:
            print(f"ERRO BLOCOS NOTION ({page_id}):", resp.text)
        resp.raise_for_status()


# 1. Busca repositórios públicos no GitHub com a tag "portfolio"
gh_res = requests.get(
    f"https://api.github.com/users/{GITHUB_USER}/repos?per_page=100&sort=updated",
    headers=gh_headers,
)
gh_res.raise_for_status()

repos = [
    r for r in gh_res.json()
    if TOPIC_FILTER in r.get("topics", []) and not r.get("fork")
]

# 2. Agrupa os repositórios por pilar para o README.md do perfil
grouped = {key: [] for key in PILLARS}
grouped["other"] = []

for r in repos:
    topics = set(r.get("topics", []))
    matched = False
    for key in PILLARS:
        if key in topics:
            grouped[key].append(r)
            matched = True
            break
    if not matched:
        grouped["other"].append(r)

lines = ["## 🚀 Featured Projects (Auto-synced)\n"]

def format_repo(r):
    name = r["name"].replace("-", " ").replace("_", " ").title()
    url = r["html_url"]
    desc = r.get("description") or "Data & Automation project."
    ignore = {TOPIC_FILTER, *PILLARS.keys()}
    tags = [t for t in r.get("topics", []) if t not in ignore]
    tag_str = " · ".join(f"`{t}`" for t in tags[:4])
    return f"- **[{name}]({url})** {tag_str}  \n  {desc}"

for key, (heading, _) in PILLARS.items():
    if grouped[key]:
        lines.append(heading)
        for r in grouped[key]:
            lines.append(format_repo(r))
        lines.append("")

if grouped["other"]:
    lines.append("### 📌 Other Projects")
    for r in grouped["other"]:
        lines.append(format_repo(r))
    lines.append("")

if not repos:
    lines.append(f"*Add the `{TOPIC_FILTER}` topic to any public repository to show it here.*")

projects_md = "\n".join(lines).strip()

with open("README.md", "r", encoding="utf-8") as f:
    readme = f.read()

start_marker = "<!-- PROJECTS:START -->"
end_marker = "<!-- PROJECTS:END -->"
before = readme.split(start_marker)[0]
after = readme.split(end_marker)[1]

with open("README.md", "w", encoding="utf-8") as f:
    f.write(f"{before}{start_marker}\n{projects_md}\n{end_marker}{after}")

# 3. Sincroniza GitHub -> Notion (propriedades + corpo do README)
notion_query = requests.post(
    f"https://api.notion.com/v1/data_sources/{DATA_SOURCE_ID}/query",
    headers=notion_headers,
    json={},
)
if not notion_query.ok:
    print("ERRO NOTION QUERY:", notion_query.text)
notion_query.raise_for_status()

existing_urls = {}
for page in notion_query.json().get("results", []):
    url = page.get("properties", {}).get("URL", {}).get("url")
    if url:
        existing_urls[url.rstrip("/")] = page["id"]

for r in repos:
    repo_url = r["html_url"].rstrip("/")
    name = r["name"].replace("-", " ").replace("_", " ").title()
    desc = r.get("description") or ""
    topics = set(r.get("topics", []))

    categories = [
        {"name": notion_cat}
        for key, (_, notion_cat) in PILLARS.items()
        if key in topics
    ]

    properties = {
        "Title": {"title": [{"text": {"content": name}}]},
        "URL": {"url": repo_url},
        "Tipo": {"select": {"name": "Projeto"}},
    }
    if desc:
        properties["Resumo EN"] = {"rich_text": [{"text": {"content": desc}}]}
    if categories:
        properties["Categoria"] = {"multi_select": categories}

    if repo_url in existing_urls:
        page_id = existing_urls[repo_url]
        resp = requests.patch(
            f"https://api.notion.com/v1/pages/{page_id}",
            headers=notion_headers,
            json={"properties": properties},
        )
    else:
        resp = requests.post(
            "https://api.notion.com/v1/pages",
            headers=notion_headers,
            json={
                "parent": {"type": "data_source_id", "data_source_id": DATA_SOURCE_ID},
                "properties": properties,
            },
        )

    if not resp.ok:
        print(f"ERRO NOTION ({name}):", resp.text)
    resp.raise_for_status()

    # Atualiza o corpo da página no Notion com o README.md do repositório
    page_id = resp.json()["id"]
    readme_md = fetch_repo_readme(r["name"])
    sync_page_body(page_id, readme_md)
