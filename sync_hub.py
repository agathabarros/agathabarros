import os
import re
import time
import requests

NOTION_TOKEN = os.environ["NOTION_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
ABOUT_PT_ID = os.environ.get("NOTION_ABOUT_PT_ID", "").strip()
ABOUT_EN_ID = os.environ.get("NOTION_ABOUT_EN_ID", "").strip()

notion_headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json",
}

GEMINI_MODEL = None


def get_available_model():
    global GEMINI_MODEL
    if GEMINI_MODEL:
        return GEMINI_MODEL

    res = requests.get(
        f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_API_KEY}",
        timeout=30,
    )
    res.raise_for_status()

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

    GEMINI_MODEL = valid[0]
    return GEMINI_MODEL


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
                print(f"Timeout ({e}). Tentando em {wait}s ({attempt}/{max_retries})...")
                time.sleep(wait)
                continue
            raise

        if res.ok:
            return res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

        if res.status_code in (429, 500, 503) and attempt < max_retries:
            wait = attempt * 10
            print(f"Gemini ocupado (HTTP {res.status_code}). Tentando em {wait}s...")
            time.sleep(wait)
            continue

        print("ERRO GEMINI:", res.text)
        res.raise_for_status()


def read_clean_readme():
    """Lê o README.md removendo a lista auto-sincronizada de projetos e tags HTML."""
    with open("README.md", "r", encoding="utf-8") as f:
        text = f.read()

    # Remove o bloco de projetos (já existe na Galeria do Notion)
    text = re.sub(r"<!-- PROJECTS:START -->.*?<!-- PROJECTS:END -->", "", text, flags=re.DOTALL)
    # Remove tags HTML simples (ex: <img>, <p>, <a>)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def generate_about_markdown(readme_text, lang):
    target = "Brazilian Portuguese" if lang == "PT" else "English"
    prompt = f"""Based strictly on the GitHub profile README below, write a clean, engaging "About Me" portfolio page in {target}.

Rules:
- Use ONLY simple Markdown: ## headings, paragraphs, - bullet points, **bold**, and --- dividers.
- Include 3 clear sections:
  1. Short introduction (who I am, current focus in Marketing Data Analytics, Automation & Cloud Data Products).
  2. Tech Stack (organized by category in clean bullet points).
  3. Experience & Background Highlights (keep real metrics and roles from the README).
- Do NOT invent facts, metrics, or links not present in the source.
- Return ONLY the raw Markdown, without ```markdown fences.

Source README:
{readme_text}"""
    return call_gemini(prompt)


def parse_rich_text(line):
    """Converte **negrito** e `código` simples para o formato rich_text do Notion."""
    tokens = re.split(r"(\*\*.*?\*\*|`.*?`)", line)
    rich_text = []
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            rich_text.append({
                "type": "text",
                "text": {"content": tok[2:-2]},
                "annotations": {"bold": True},
            })
        elif tok.startswith("`") and tok.endswith("`"):
            rich_text.append({
                "type": "text",
                "text": {"content": tok[1:-1]},
                "annotations": {"code": True},
            })
        else:
            rich_text.append({"type": "text", "text": {"content": tok}})
    return rich_text or [{"type": "text", "text": {"content": line}}]


def markdown_to_notion_blocks(md_text):
    blocks = []
    for raw_line in md_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line == "---":
            blocks.append({"object": "block", "type": "divider", "divider": {}})
        elif line.startswith("### "):
            blocks.append({
                "object": "block",
                "type": "heading_3",
                "heading_3": {"rich_text": parse_rich_text(line[4:])},
            })
        elif line.startswith("## "):
            blocks.append({
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": parse_rich_text(line[3:])},
            })
        elif line.startswith("# "):
            blocks.append({
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": parse_rich_text(line[2:])},
            })
        elif line.startswith(("- ", "* ")):
            blocks.append({
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": parse_rich_text(line[2:])},
            })
        else:
            blocks.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": parse_rich_text(line)},
            })
    return blocks[:100]


def replace_page_content(page_id, blocks, label):
    """Limpa apenas os blocos de texto antigos e preserva galerias, subpáginas, colunas e imagens."""
    res = requests.get(
        f"https://api.notion.com/v1/blocks/{page_id}/children?page_size=100",
        headers=notion_headers,
    )
    res.raise_for_status()

    # Blocos protegidos: o script NUNCA apaga imagens, galerias, subpáginas ou colunas
    protected = ("image", "child_database", "child_page", "column_list", "synced_block")
    for b in res.json().get("results", []):
        if b.get("type") in protected:
            continue
        requests.delete(
            f"https://api.notion.com/v1/blocks/{b['id']}",
            headers=notion_headers,
        )

    patch = requests.patch(
        f"https://api.notion.com/v1/blocks/{page_id}/children",
        headers=notion_headers,
        json={"children": blocks},
    )
    if not patch.ok:
        print(f"ERRO NOTION ({label}):", patch.text)
    patch.raise_for_status()
    print(f"[{label}] Página atualizada com sucesso ({len(blocks)} blocos)!")


if __name__ == "__main__":
    readme_text = read_clean_readme()

    if ABOUT_PT_ID:
        print("Gerando 'Sobre mim' em Português...")
        md_pt = generate_about_markdown(readme_text, "PT")
        replace_page_content(ABOUT_PT_ID, markdown_to_notion_blocks(md_pt), "Sobre mim (PT)")

    if ABOUT_EN_ID:
        print("Gerando 'About me' em Inglês...")
        md_en = generate_about_markdown(readme_text, "EN")
        replace_page_content(ABOUT_EN_ID, markdown_to_notion_blocks(md_en), "About me (EN)")
