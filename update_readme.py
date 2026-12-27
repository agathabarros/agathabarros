import os
import requests

GITHUB_USER = "agathabarros"
TOPIC_FILTER = "portfolio"  # Tag que você coloca nos repos que quer no portfólio

NOTION_TOKEN = os.environ["NOTION_TOKEN"]
DATABASE_ID = os.environ["NOTION_DATABASE_ID"]

notion_headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json",
}

# 1. Busca seus repositórios públicos no GitHub com a tag "portfolio"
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

# 2. Atualiza o README.md do perfil do GitHub
lines = ["## 🚀 Featured Projects (Auto-synced)\n"]
for r in repos:
    name = r["name"].replace("-", " ").replace("_", " ").title()
    url = r["html_url"]
    desc = r.get("description") or "Data & Automation project."
    tags = [t for t in r.get("topics", []) if t != TOPIC_FILTER]
    tag_str = " · ".join(f"`{t}`" for t in tags[:4])
    lines.append(f"- **[{name}]({url})** {tag_str}  \n  {desc}")

if not repos:
    lines.append(f"*Add the `{TOPIC_FILTER}` topic to any public repository to show it here.*")

projects_md = "\n".join(lines)

with open("README.md", "r", encoding="utf-8") as f:
    readme = f.read()

start_marker = "<!-- PROJECTS:START -->"
end_marker = "<!-- PROJECTS:END -->"
before = readme.split(start_marker)[0]
after = readme.split(end_marker)[1]

with open("README.md", "w", encoding="utf-8") as f:
    f.write(f"{before}{start_marker}\n{projects_md}\n{end_marker}{after}")

# 3. Sincroniza os repositórios do GitHub -> Notion (sem duplicar)
notion_query = requests.post(
    f"https://api.notion.com/v1/databases/{DATABASE_ID}/query",
    headers=notion_headers,
    json={},
)
# 3. Sincroniza os repositórios do GitHub -> Notion (sem duplicar)
notion_query = requests.post(
    f"https://api.notion.com/v1/databases/{DATABASE_ID}/query",
    headers=notion_headers,
    json={},
)
if not notion_query.ok:
    print("ERRO NOTION:", notion_query.text)
notion_query.raise_for_status()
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

    properties = {
        "Title": {"title": [{"text": {"content": name}}]},
        "URL": {"url": repo_url},
        "Tipo": {"select": {"name": "Projeto"}},
    }
    if desc:
        properties["Resumo EN"] = {"rich_text": [{"text": {"content": desc}}]}

    if repo_url in existing_urls:
        page_id = existing_urls[repo_url]
        requests.patch(
            f"https://api.notion.com/v1/pages/{page_id}",
            headers=notion_headers,
            json={"properties": properties},
        ).raise_for_status()
    else:
        requests.post(
            "https://api.notion.com/v1/pages",
            headers=notion_headers,
            json={"parent": {"database_id": DATABASE_ID}, "properties": properties},
        ).raise_for_status()
            
