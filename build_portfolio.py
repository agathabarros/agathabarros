import json
import os
import requests

GITHUB_USERNAME = os.environ.get("GITHUB_USERNAME", "agathabarros")
GITHUB_TOKEN = os.environ.get("GH_TOKEN", "")
TOPIC_FILTER = "portfolio"

PILLARS = {"analytics", "automation", "app"}

headers = {"Accept": "application/vnd.github+json"}
if GITHUB_TOKEN:
    headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"


def format_title(repo_name: str) -> str:
    """Transforma nomes-com-hifen ou underscore em título legível."""
    return repo_name.replace("-", " ").replace("_", " ").title()


def fetch_portfolio_repos():
    url = f"https://api.github.com/users/{GITHUB_USERNAME}/repos?per_page=100&sort=updated"
    res = requests.get(url, headers=headers, timeout=30)
    res.raise_for_status()
    repos = res.json()

    projects = []
    for repo in repos:
        if repo.get("fork"):
            continue

        topics = [t.lower() for t in repo.get("topics", [])]
        if TOPIC_FILTER not in topics:
            continue

        # Define o pilar principal
        pillar = "analytics"
        for p in ("analytics", "automation", "app"):
            if p in topics:
                pillar = p
                break

        # Tags extras viram Tech Stack
        ignore_tags = {TOPIC_FILTER, *PILLARS}
        tech_stack = [t for t in topics if t not in ignore_tags]

        projects.append({
            "name": format_title(repo["name"]),
            "repo_name": repo["name"],
            "url": repo["html_url"],
            "homepage": repo.get("homepage") or "",
            "description": repo.get("description") or "Data & Automation project.",
            "pillar": pillar,
            "tech_stack": tech_stack,
            "stars": repo.get("stargazers_count", 0),
            "language": repo.get("language") or "",
            "updated_at": repo.get("pushed_at", repo.get("updated_at", "")),
        })

    # Ordena do mais recentemente atualizado para o mais antigo
    projects.sort(key=lambda x: x["updated_at"], reverse=True)
    return projects


def main():
    projects = fetch_portfolio_repos()
    output_path = "projects.json"

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(projects, f, ensure_ascii=False, indent=2)

    print(f"✅ {output_path} atualizado com {len(projects)} projetos!")


if __name__ == "__main__":
    main()
