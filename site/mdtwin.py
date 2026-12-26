"""The Markdown version of every page, for AI assistants and anyone who'd rather read text.

Each page at /path/ has a twin at /path/index.md, written from the same strings and sources as
the HTML, so the two can't say different things. build.py calls `render` once per page.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable
from urllib.parse import urljoin

from siteconfig import BASE_URL, NAME, PYPI, REPO, REPO_BLOB, REPO_RAW


def md(value) -> str:
    """The inline HTML our strings use (p, strong, a, code, br, mark) as Markdown."""
    s = str(value)
    s = re.sub(r"\s*<br\s*/?>\s*", " ", s)
    s = re.sub(r"</?mark>", "", s)
    s = re.sub(r"<strong>(.*?)</strong>", r"**\1**", s, flags=re.S)
    s = re.sub(r"<code>(.*?)</code>", r"`\1`", s, flags=re.S)
    s = re.sub(
        r'<a [^>]*?href="([^"]*)"[^>]*>(.*?)</a>',
        lambda m: f"[{m.group(2)}]({urljoin(BASE_URL + '/', m.group(1))})",
        s,
        flags=re.S,
    )
    s = re.sub(r"</p>\s*<p>", "\n\n", s)
    s = re.sub(r"</?p>", "", s)
    if left := re.search(r"</?[a-z][^>`]*>", re.sub(r"`[^`]*`", "", s)):
        raise ValueError(f"no Markdown for {left.group(0)} in: {s[:80]}")
    return html.unescape(s).strip()


def absolute_links(text: str) -> str:
    """Site-relative Markdown links, made absolute so they work outside the site."""
    return re.sub(r"\]\((/[^)\s]*)", lambda m: f"]({BASE_URL}{m.group(1)}", text)


def table(rows: list[list[str]]) -> str:
    head, *body = [[c.replace("|", "\\|") for c in r] for r in rows]
    return "\n".join(f"| {' | '.join(r)} |" for r in [head, ["---"] * len(head), *body])


def block(code: str) -> str:
    return f"```\n{code}\n```"


def numbered(steps: list[str]) -> str:
    out = []
    for i, step in enumerate(steps, 1):
        first, *rest = step.split("\n")
        out.append("\n".join([f"{i}. {first}", *(f"   {line}" if line else "" for line in rest)]))
    return "\n".join(out)


def install(t: dict, cmd: dict, level: int = 3) -> str:
    """The install steps for every kind of computer."""
    i = {k: md(v) for k, v in t["install"].items()}
    h = "#" * level

    def steps(opened: str, how: str, code: str, dashboard: str) -> str:
        return numbered(
            [
                f"**{opened}.** {how}",
                f"**{i['paste_h']}.** {i['paste']}\n\n{block(code)}",
                f"**{dashboard}.** {i['open_dashboard']}",
            ]
        )

    def remove(code: str) -> str:
        return f"{i['update_text']}\n\n{block(code)}"

    return "\n\n".join(
        [
            f"{h} {i['os_windows']}",
            steps(i["win_h"], i["win_1"], cmd["ps"], i["dash_h"]),
            f"{i['win_bg']} {i['win_3']}",
            i["win_fine"],
            remove(cmd["ps_rm"]),
            f"{h} {i['os_mac']}",
            steps(i["mac_h"], i["mac_1"], cmd["sh"], i["dash_h"]),
            i["mac_3"],
            remove(cmd["sh_rm"]),
            f"{h} {i['os_linux']}",
            steps(i["linux_h"], i["linux_1"], cmd["sh"], i["dash_h"]),
            i["linux_pi"],
            f"{i['linux_2']}\n\n{block(cmd['linger'])}",
            f"{i['linux_3']}\n\n{block(cmd['tunnel'])}",
            i["python_fine"],
            f"{h} {i['os_docker']}",
            steps(i["docker_h"], i["docker_1"], cmd["docker"], i["dash_go"]),
            i["docker_fine"],
            f"{h} {i['os_nas']}",
            "\n".join(
                f"- {s}"
                for s in (
                    i["nas_unraid"],
                    i["nas_umbrel"],
                    f"{i['nas_casa']} {REPO_RAW}/deploy/casaos/docker-compose.yml",
                    i["nas_synology"],
                )
            ),
            i["nas_fine"],
            f"{h} {i['aside_title']}",
            i["aside_text"],
        ]
    )


def verdict(value: str | bool, t: dict) -> str:
    """A cell of the comparison: a tick or a cross on the page, a word here."""
    if isinstance(value, bool):
        return t["common"]["yes" if value else "no"]
    return md(value)


def home(t: dict, cmd: dict, version: str) -> str:
    cells = t["cells"]
    parts = [
        f"# {md(t['hero']['h1'])}",
        md(t["hero"]["lead"]),
        md(t["meta"]["app_description"]),
        f"- {md(t['footer']['source'])}: {REPO}\n- PyPI: {PYPI}\n- Version: {version}",
        f"## {md(t['how']['title'])}",
        md(t["how"]["lead"]),
        numbered([f"**{md(s['title'])}.** {md(s['text'])}" for s in t["how"]["steps"]]),
        f"## {md(t['features']['title'])}",
        md(t["features"]["lead"]),
        "\n".join(f"- **{md(f['title'])}:** {md(f['text'])}" for f in t["features"]["items"]),
        f"- **{md(cells['m3h'])}:** {md(cells['m3t'])}",
        f"## {md(t['health']['title'])}",
        md(t["health"]["lead"]),
        f"## {md(t['compare']['title'])}",
        md(t["compare"]["lead"]),
        table(
            [
                ["", NAME, md(t["compare"]["col_paid"])],
                *(
                    [md(r["q"]), verdict(r["us"], t), verdict(r["them"], t)]
                    for r in t["compare"]["rows"]
                ),
            ]
        ),
        md(t["compare"]["note"]),
        f"## {md(t['install_page']['h1'])}",
        install(t, cmd),
        f"## {md(t['faq']['title'])}",
        *(f"### {md(q['q'])}\n\n{md(q['a'])}" for q in t["faq"]["items"]),
        md(t["footer"]["legal_1"]),
    ]
    return "\n\n".join(parts)


def install_page(t: dict, cmd: dict) -> str:
    p = t["install_page"]
    return "\n\n".join(
        [
            f"# {md(p['h1'])}",
            md(p["lead"]),
            install(t, cmd, 2),
            f"## {md(p['next_title'])}",
            numbered([f"**{md(s['h'])}.** {md(s['t'])}" for s in p["next"]]),
            f"## {md(p['on_title'])}",
            "\n".join(f"- **{md(s['h'])}:** {md(s['t'])}" for s in p["on"]),
        ]
    )


def guide(g: dict, t: dict, install_url: str, localized: Callable[[str], str]) -> str:
    def text(body: str) -> str:
        body = re.sub(r"\]\((/[^)\s]*)", lambda m: f"]({localized(m.group(1))}", body)
        return absolute_links(body).strip()

    cta = f"[{md(t['install_cta']['button'])}]({install_url})"
    parts = [
        f"# {g['title']}",
        g["description"],
        f"{md(t['common']['updated'])}: {g['updated']}",
        text(g["body"].replace("{{install}}", cta)),
    ]
    if g["faq"]:
        parts.append(f"## {md(t['guides']['faq'])}")
        parts += [f"### {f['q']}\n\n{text(str(f['a']))}" for f in g["faq"]]
    return "\n\n".join(parts)


def guides_index(t: dict, guides: list[dict]) -> str:
    lines = [f"- [{g['title']}]({BASE_URL}{g['path']}index.md): {g['description']}" for g in guides]
    return "\n\n".join([f"# {md(t['guides']['h1'])}", md(t["guides"]["lead"]), "\n".join(lines)])


def about(t: dict) -> str:
    a = t["about"]
    return "\n\n".join(
        [f"# {md(a['h1'])}", md(a["lead"])]
        + [f"## {md(s['h'])}\n\n{md(s['body'])}" for s in a["sections"]]
    )


def agents(sections: list[dict]) -> str:
    """The overview in /agents.md: what there is to read, then all of it."""
    parts = [
        f"# {NAME} for AI agents",
        f"{NAME} is a free, open-source app that watches Vinted searches and sends new listings to "
        "Discord, Telegram, ntfy, email, a webhook or RSS. It runs on the user's own computer, "
        "needs no Vinted account, and never buys or messages for anyone.",
        *(f"## {s['title']}\n\n{s['body']}" for s in sections),
        "## Files to read",
        "\n".join(
            [
                f"- [llms.txt]({BASE_URL}/llms.txt): the complete setup guide for helping a person "
                "install and use it",
                f"- [llms-full.txt]({BASE_URL}/llms-full.txt): that guide, this page, the docs and "
                "the English guides in one file",
                *(
                    f"- [{s['title']}]({BASE_URL}/agents/{s['slug']}.md): {s['description']}"
                    for s in sections
                ),
                f"- [Configuration]({REPO_BLOB}/docs/configuration.md): every setting",
                "- Any page on this site as Markdown: add `index.md` to its address, or ask for "
                "`Accept: text/markdown`",
            ]
        ),
    ]
    return "\n\n".join(parts)


def with_head(page: dict, text: str) -> str:
    """The twin's own address and language, then the page."""
    return (
        "---\n"
        f"title: {json.dumps(page['title'], ensure_ascii=False)}\n"
        f"url: {page['url']}\n"
        f"language: {page['lang']}\n"
        "---\n\n"
        f"{text.strip()}\n"
    )
