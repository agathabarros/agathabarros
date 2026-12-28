import os
import time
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


def get_file_info(repo_name, file_path):
    """Retorna (conteudo, sha) de um arquivo no repo, ou ('', None) se não existir."""
    res = requests.get(
        f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/contents/{file_path}",
        headers=gh_headers,
    )
    if res.status_code == 200:
        data = res.json()
        content = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
        return content, data["sha"]
    return "", None


def commit_file(repo_name, file_path, content, message, sha=None):
    url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/contents/{file_path}"
    payload = {
        "message": message,
        "content": base64.b64encode(content.encode("utf-8")).decode("utf-8"),
    }
    if sha:
        payload["sha"] = sha
    resp = requests.put(url, headers=gh_headers, json=payload)
    resp.raise_for_status()


GEMINI_MODEL = None


def get_available_model():
    """Consulta a API e escolhe automaticamente um modelo de TEXTO disponível."""
    global GEMINI_MODEL
    if GEMINI_MODEL:
        return GEMINI_MODEL

    res = requests.get(
        f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_API_KEY}",
        timeout=30,
    )
    if not res.ok:
        print("ERRO AO LISTAR MODELOS:", res.text)
    res.raise_for_status()

    # Ignora modelos de áudio, imagem, embedding ou uso específico
    blocked = ("tts", "audio", "image", "vision", "embedding", "aqa", "robotics", "computer")
    valid = [
        m["name"] for m in res.json().get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
        and not any(b in m["name"].lower() for b in blocked)
    ]

    for preferred in ("flash-lite", "flash", "pro"):
        for name in valid:
            if preferred in name.lower():
                GEMINI_MODEL = name
                print(f"Usando modelo Gemini: {GEMINI_MODEL}")
                return GEMINI_MODEL

    if valid:
        GEMINI_MODEL = valid[0]
        print(f"Usando modelo Gemini: {GEMINI_MODEL}")
        return GEMINI_MODEL

    raise RuntimeError("Nenhum modelo de texto compatível encontrado.")


def call_gemini(prompt, max_retries=4):
    model_name = get_available_model()
    url = f"https://generativelanguage.googleapis.com/v1beta/{model_name}:generateContent?key={GEMINI_API_KEY}"

    for attempt in range(1, max_retries + 1):
        try:
            res = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=90,
            )
        except requests.exceptions.RequestException as e:
            if attempt < max_retries:
                wait = attempt * 10
                print(f"Timeout/erro de conexão ({e}). Tentando em {wait}s ({attempt}/{max_retries})...")
                time.sleep(wait)
                continue
            raise

        if res.ok:
            return res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

        if res.status_code in (429, 500, 503) and attempt < max_retries:
            wait = attempt * 10
            print(f"Gemini ocupado (HTTP {res.status_code}). Tentando em {wait}s ({attempt}/{max_retries})...")
            time.sleep(wait)
            continue

        print("ERRO GEMINI:", res.text)
        res.raise_for_status()

def detect_language(text):
    """Detecta PT vs EN localmente sem consumir chamada da API."""
    sample = f" {text[:1500].lower()} "
    pt_markers = (" para ", " com ", " dados ", " projeto ", " análise ", " como ", " não ", "ção", "ões", " objetivo ")
    hits = sum(1 for m in pt_markers if m in sample)
    return "PT" if hits >= 2 else "EN"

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
            if item["name"].lower().startswith("readme"):
                continue
            dl_url = item.get("download_url")
            if dl_url and len(snippets) < 4:
                file_res = requests.get(dl_url, timeout=15)
                if file_res.ok:
                    snippets.append(f"### File: {item['name']}\n```\n{file_res.text[:2000]}\n```")

    return "Files:\n" + "\n".join(file_list) + "\n\n" + "\n\n".join(snippets)

def generate_readme_en(repo, context):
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
    return call_gemini(prompt)


def translate_readme(content, target_lang):
    lang_name = "English" if target_lang == "EN" else "Brazilian Portuguese"
    prompt = f"""Translate the following GitHub README.md into natural, professional {lang_name}.
Rules:
- Keep ALL Markdown formatting, headings, badges, links, and image paths (like assets/...) EXACTLY intact.
- Do NOT translate code inside code blocks (```...```), file names, or variable/SQL identifiers.
- Remove any existing language switcher line at the very top (e.g., "🇺🇸 English | 🇧🇷 Português").
- Return ONLY the raw translated Markdown, without wrapping it in ```markdown fences.

README:
{content}"""
    return call_gemini(prompt)


def prepend_switcher(content, switcher_line, check_filename):
    """Adiciona o link de idioma no topo apenas se ainda não existir."""
    if check_filename in content[:300]:
        return content
    return f"{switcher_line}\n\n{content}"


# 1. Busca repositórios públicos com a tag "portfolio"
gh_res = requests.get(
    f"https://api.github.com/users/{GITHUB_USER}/repos?per_page=100&sort=updated",
    headers=gh_headers,
)
gh_res.raise_for_status()

repos = [
    r for r in gh_res.json()
    if TOPIC_FILTER in r.get("topics", []) and not r.get("fork")
]

for r in repos:
    name = r["name"]
    readme, readme_sha = get_file_info(name, "README.md")

    # Caso 1: Repositório sem README (ou muito curto) -> gera EN + traduz para PT
    if len(readme.strip()) < 150:
        print(f"[{name}] Sem README completo. Gerando em EN e PT-BR...")
        context = get_repo_context(name)
        en_content = generate_readme_en(r, context)
        pt_content = translate_readme(en_content, "PT")

        en_final = prepend_switcher(en_content, "🇺🇸 English | [🇧🇷 Português](README.pt-br.md)", "README.pt-br.md")
        pt_final = prepend_switcher(pt_content, "[🇺🇸 English](README.md) | 🇧🇷 Português", "README.md")

        commit_file(name, "README.md", en_final, "docs: generate English README with AI", readme_sha)
        _, pt_sha = get_file_info(name, "README.pt-br.md")
        commit_file(name, "README.pt-br.md", pt_final, "docs: generate Portuguese README with AI", pt_sha)
        print(f"[{name}] README.md (EN) e README.pt-br.md criados!")
        continue

    # Caso 2: Já tem README -> detecta idioma e cria a tradução que falta
    lang = detect_language(readme)
    if lang == "PT":
        en_existing, _ = get_file_info(name, "README.en.md")
        if en_existing.strip():
            print(f"[{name}] Já possui README em PT e EN. Pulando...")
            continue

        print(f"[{name}] README em Português detectado. Criando README.en.md...")
        en_content = translate_readme(readme, "EN")
        en_final = prepend_switcher(en_content, "[🇧🇷 Português](README.md) | 🇺🇸 English", "README.md")
        pt_updated = prepend_switcher(readme, "🇧🇷 Português | [🇺🇸 English](README.en.md)", "README.en.md")

        commit_file(name, "README.en.md", en_final, "docs: add English README translation")
        if pt_updated != readme:
            commit_file(name, "README.md", pt_updated, "docs: add English language link to README", readme_sha)
        print(f"[{name}] README.en.md criado com sucesso!")

    else:  # EN
        pt_existing, _ = get_file_info(name, "README.pt-br.md")
        if pt_existing.strip():
            print(f"[{name}] Já possui README em EN e PT-BR. Pulando...")
            continue

        print(f"[{name}] README em Inglês detectado. Criando README.pt-br.md...")
        pt_content = translate_readme(readme, "PT")
        pt_final = prepend_switcher(pt_content, "[🇺🇸 English](README.md) | 🇧🇷 Português", "README.md")
        en_updated = prepend_switcher(readme, "🇺🇸 English | [🇧🇷 Português](README.pt-br.md)", "README.pt-br.md")

        commit_file(name, "README.pt-br.md", pt_final, "docs: add Portuguese README translation")
        if en_updated != readme:
            commit_file(name, "README.md", en_updated, "docs: add Portuguese language link to README", readme_sha)
        print(f"[{name}] README.pt-br.md criado com sucesso!")
