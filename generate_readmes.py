import os
import base64
import requests

GITHUB_USER = "agathabarros"
TOPIC_FILTER = "portfolio"
GH_PAT = os.environ["GH_PAT"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

gh_headers = {
    "Authorization": f"Bearer {GH_PAT}",
    "Accept": "application/vnd.github+json",
}

ALLOWED_EXTS = (".py", ".sql", ".c", ".h", ".js", ".html", ".css", ".ipynb", ".txt", ".md")


def get_readme_info(repo_name):
    """Retorna (conteudo, sha) do README atual, se existir."""
    res = requests.get(
        f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/readme",
        headers=gh_headers,
    )
    if res.status_code == 200:
        data = res.json()
        content = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
        return content, data["sha"]
    return "", None


def get_repo_context(repo_name):
    """Lista arquivos do repositório e lê trechos dos principais códigos."""
    res = requests.get(
        f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/contents",
        headers=gh_headers,
    )
    if not res.ok:
        return "No files found."

    items = res.json()
    file_list = [f"- {item['name']} ({item['type']})" for item in items]
    snippets = []

    for item in items:
        if item["type"] == "file" and item["name"].lower().endswith(ALLOWED_EXTS):
            if item["name"].lower() == "readme.md":
                continue
            dl_url = item.get("download_url")
            if dl_url and len(snippets) < 4:
                file_res = requests.get(dl_url, timeout=15)
                if file_res.ok:
                    snippets.append(f"### File: {item['name']}\n```\n{file_res.text[:2000]}\n```")

    return "Files:\n" + "\n".join(file_list) + "\n\n" + "\n\n".join(snippets)


def generate_readme_with_gemini(repo, context):
    """Chama a API do Gemini para gerar um README de portfólio em inglês."""
    prompt = f"""You are a Senior Data & Analytics Engineer writing a concise, recruiter-ready GitHub README.md in English.
Repository Name: {repo['name']}
Description: {repo.get('description') or 'Not provided'}
Topics: {', '.join(repo.get('topics', []))}

Repository content:
{context}

Write a clean Markdown README with:
1. # Project Title + 1-2 sentence executive summary.
2. ## Problem & Objective
3. ## Solution & Architecture (based strictly on the files/code provided, do not invent fake metrics).
4. ## Tech Stack
5. ## Project Structure
6. ## How to Run

Return ONLY the raw Markdown content, without wrapping it in ```markdown fences."""

    url = f"[https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=](https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=){GEMINI_API_KEY}"
    res = requests.post(
        url,
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=60,
    )
    res.raise_for_status()
    return res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()


def commit_readme(repo_name, content, sha=None):
    url = f"[https://api.github.com/repos/](https://api.github.com/repos/){GITHUB_USER}/{repo_name}/contents/README.md"
    payload = {
        "message": "docs: generate initial README with AI",
        "content": base64.b64encode(content.encode("utf-8")).decode("utf-8"),
    }
    if sha:
        payload["sha"] = sha
    resp = requests.put(url, headers=gh_headers, json=payload)
    resp.raise_for_status()


# Busca repositórios públicos com a tag "portfolio"
gh_res = requests.get(
    f"[https://api.github.com/users/](https://api.github.com/users/){GITHUB_USER}/repos?per_page=100&sort=updated",
    headers=gh_headers,
)
gh_res.raise_for_status()

repos = [
    r for r in gh_res.json()
    if TOPIC_FILTER in r.get("topics", []) and not r.get("fork")
]

for r in repos:
    name = r["name"]
    current_readme, sha = get_readme_info(name)

    if len(current_readme.strip()) >= 150:
        print(f"Pulando '{name}': já possui README completo.")
        continue

    print(f"Gerando README para '{name}'...")
    context = get_repo_context(name)
    new_readme = generate_readme_with_gemini(r, context)
    commit_readme(name, new_readme, sha)
    print(f"README criado com sucesso em '{name}'!")
