import os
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

# Mapeamento: Categoria do GitHub -> (Título no README, Nome da Categoria no Notion)
PILLARS = {
    "analytics": ("### 📊 Data Analytics & BI", "Data Analytics"),
    "automation": ("### ⚙️ Automation & Data Products", "Automation"),
    "app": ("### 💻 Apps & Engineering", "Apps & Engineering"),
}

# 1. Busca repositórios públicos no GitHub com a tag "portfolio"
gh_headers = {
    "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
    "Accept": "application/vnd.github+json",
}
gh_res = requests.get(
    f"https://api.github.com/users/{GITHUB_USER}/repos?per_page=100&sort=updated",
    headers=gh_headers,
)
gh_res.raise_for_status()

repos = [
    r for r in gh_res.json()
    if TOPIC_FILTER in r.get("topics", []) and not r.get("fork")
]

# 2. Agrupa os repositórios por pilar para o README.md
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

# 3. Sincroniza GitHub -> Notion (sem duplicar e com Categoria)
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
