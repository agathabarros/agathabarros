import os
import requests

NOTION_TOKEN = os.environ["NOTION_TOKEN"]
HUB_PAGE_ID = os.environ["NOTION_HUB_ID"].strip()

notion_headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json",
}

# Foto do seu README e capa minimalista azul claro (mar)
PROFILE_PHOTO = "https://github.com/agathabarros/agathabarros/assets/101367759/3674c3a4-addf-4eab-8482-f13213dafc71"
OCEAN_COVER = "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=1600&q=80"

PT_PORTFOLIO_URL = "https://app.notion.com/p/Meu-portf-lio-completo-2977941dc3d6809c8503f1f55075b236"
EN_PORTFOLIO_URL = "https://app.notion.com/p/Explore-my-full-portfolio-2977941dc3d680cba60ee8dc9d693c08"


def text_obj(content, bold=False, color="default", link=None):
    obj = {
        "type": "text",
        "text": {"content": content},
        "annotations": {"bold": bold, "color": color},
    }
    if link:
        obj["text"]["link"] = {"url": link}
    return obj


def update_hub_header():
    """Aplica capa azul claro (mar) e ícone minimalista na página do Hub."""
    payload = {
        "icon": {"type": "emoji", "emoji": "🌊"},
        "cover": {"type": "external", "external": {"url": OCEAN_COVER}},
    }
    res = requests.patch(
        f"https://api.notion.com/v1/pages/{HUB_PAGE_ID}",
        headers=notion_headers,
        json=payload,
    )
    if not res.ok:
        print("ERRO HEADER:", res.text)
    res.raise_for_status()
    print("Capa e ícone do Portfolio Hub atualizados!")


def clear_old_layout():
    """Remove blocos antigos de layout, preservando galerias e subpáginas."""
    res = requests.get(
        f"https://api.notion.com/v1/blocks/{HUB_PAGE_ID}/children?page_size=100",
        headers=notion_headers,
    )
    res.raise_for_status()

    protected = ("child_database", "child_page", "synced_block")
    for b in res.json().get("results", []):
        if b.get("type") in protected:
            continue
        requests.delete(
            f"https://api.notion.com/v1/blocks/{b['id']}",
            headers=notion_headers,
        )


def build_hub_blocks():
    return [
        # 1. HERO (2 colunas: Foto à esquerda | Apresentação + Callout azul à direita)
        {
            "object": "block",
            "type": "column_list",
            "column_list": {
                "children": [
                    {
                        "object": "block",
                        "type": "column",
                        "column": {
                            "children": [
                                {
                                    "object": "block",
                                    "type": "image",
                                    "image": {"type": "external", "external": {"url": PROFILE_PHOTO}},
                                }
                            ]
                        },
                    },
                    {
                        "object": "block",
                        "type": "column",
                        "column": {
                            "children": [
                                {
                                    "object": "block",
                                    "type": "heading_1",
                                    "heading_1": {"rich_text": [text_obj("Ágatha Barros", bold=True)]},
                                },
                                {
                                    "object": "block",
                                    "type": "paragraph",
                                    "paragraph": {
                                        "rich_text": [
                                            text_obj(
                                                "Marketing Data Analyst  •  Analytics, Automation & Cloud Data Products",
                                                color="gray",
                                            )
                                        ]
                                    },
                                },
                                {
                                    "object": "block",
                                    "type": "callout",
                                    "callout": {
                                        "icon": {"type": "emoji", "emoji": "✨"},
                                        "color": "blue_background",
                                        "rich_text": [
                                            text_obj(
                                                "Transformando dados brutos em pipelines automatizados, dashboards claros e decisões estratégicas.\n"
                                            ),
                                            text_obj("LinkedIn", bold=True, color="blue", link="https://www.linkedin.com/in/agathabarros"),
                                            text_obj("  ·  ", color="gray"),
                                            text_obj("GitHub", bold=True, color="blue", link="https://github.com/agathabarros"),
                                            text_obj("  ·  ", color="gray"),
                                            text_obj("Email", bold=True, color="blue", link="mailto:agathabarros@gmail.com"),
                                        ],
                                    },
                                },
                            ]
                        },
                    },
                ]
            },
        },
        {"object": "block", "type": "divider", "divider": {}},
        # 2. NAVEGAÇÃO BILÍNGUE (2 colunas com títulos corrigidos)
        {
            "object": "block",
            "type": "column_list",
            "column_list": {
                "children": [
                    {
                        "object": "block",
                        "type": "column",
                        "column": {
                            "children": [
                                {
                                    "object": "block",
                                    "type": "callout",
                                    "callout": {
                                        "icon": {"type": "emoji", "emoji": "🇧🇷"},
                                        "color": "blue_background",
                                        "rich_text": [
                                            text_obj("Português — Analista de Dados & Martech\n", bold=True),
                                            text_obj("→ Acessar portfólio completo e Sobre mim", color="blue", link=PT_PORTFOLIO_URL),
                                        ],
                                    },
                                }
                            ]
                        },
                    },
                    {
                        "object": "block",
                        "type": "column",
                        "column": {
                            "children": [
                                {
                                    "object": "block",
                                    "type": "callout",
                                    "callout": {
                                        "icon": {"type": "emoji", "emoji": "🇺🇸"},
                                        "color": "gray_background",
                                        "rich_text": [
                                            text_obj("English — Marketing Data Analyst\n", bold=True),
                                            text_obj("→ Explore full portfolio & About me", color="blue", link=EN_PORTFOLIO_URL),
                                        ],
                                    },
                                }
                            ]
                        },
                    },
                ]
            },
        },
        {"object": "block", "type": "divider", "divider": {}},
        # 3. TECH STACK (3 colunas limpas)
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {"rich_text": [text_obj("Tech Stack", bold=True)]},
        },
        {
            "object": "block",
            "type": "column_list",
            "column_list": {
                "children": [
                    {
                        "object": "block",
                        "type": "column",
                        "column": {
                            "children": [
                                {
                                    "object": "block",
                                    "type": "callout",
                                    "callout": {
                                        "icon": {"type": "emoji", "emoji": "📊"},
                                        "color": "blue_background",
                                        "rich_text": [
                                            text_obj("Data & Languages\n", bold=True),
                                            text_obj("Python (Pandas, NumPy, SciPy)\nSQL & DuckDB\nGoogle Apps Script", color="gray"),
                                        ],
                                    },
                                }
                            ]
                        },
                    },
                    {
                        "object": "block",
                        "type": "column",
                        "column": {
                            "children": [
                                {
                                    "object": "block",
                                    "type": "callout",
                                    "callout": {
                                        "icon": {"type": "emoji", "emoji": "☁️"},
                                        "color": "blue_background",
                                        "rich_text": [
                                            text_obj("Cloud & Automation\n", bold=True),
                                            text_obj("AWS (Athena, SageMaker, QuickSight)\nGoogle BigQuery\nGitHub Actions & Notion API", color="gray"),
                                        ],
                                    },
                                }
                            ]
                        },
                    },
                    {
                        "object": "block",
                        "type": "column",
                        "column": {
                            "children": [
                                {
                                    "object": "block",
                                    "type": "callout",
                                    "callout": {
                                        "icon": {"type": "emoji", "emoji": "📈"},
                                        "color": "blue_background",
                                        "rich_text": [
                                            text_obj("BI & Visualization\n", bold=True),
                                            text_obj("Power BI\nLooker Studio\nTableau & Amazon QuickSight", color="gray"),
                                        ],
                                    },
                                }
                            ]
                        },
                    },
                ]
            },
        },
    ]


if __name__ == "__main__":
    update_hub_header()
    clear_old_layout()
    blocks = build_hub_blocks()
    res = requests.patch(
        f"https://api.notion.com/v1/blocks/{HUB_PAGE_ID}/children",
        headers=notion_headers,
        json={"children": blocks},
    )
    if not res.ok:
        print("ERRO LAYOUT:", res.text)
    res.raise_for_status()
    print("Novo layout azul claro do Portfolio Hub aplicado com sucesso!")
