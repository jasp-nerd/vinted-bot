"""Build the landing site into site/dist/, which is what gets deployed.

    python3 site/build.py

Sources:
  site/templates/              Jinja layouts: base, home, install, agents, guide, guides index, text page, 404
  site/i18n/<lang>.json        every UI string, one file per language (en is the source of truth)
  site/content/guides/<lang>/  guides as Markdown with YAML front matter
  site/content/agents/         the reference on /agents/, one Markdown file per section
  site/assets/                 CSS, JS, fonts, images; CSS, JS, fonts and the icon sprite get a
                               content hash in their file name so they can be cached for a year
  site/static/                 files served from the root as they are (favicons, IndexNow key)
  ../llms.txt, CHANGELOG.md, docs/*.md   copied or rendered from the repo

Every page also gets a Markdown version next to it (index.md, see mdtwin.py), and llms-full.txt
holds everything an AI assistant needs in one file.

Needs jinja2, markdown and PyYAML (plus Pillow and fontTools when a social image needs redrawing).
If they aren't importable, the script re-runs itself with `uv run --with ...`, so a plain
`python3 site/build.py` works on any machine that has uv.
"""

from __future__ import annotations

import os
import sys

DEPS = ["jinja2", "markdown", "pyyaml", "pillow", "fonttools", "brotli"]
try:
    import fontTools  # noqa: F401
    import jinja2  # noqa: F401
    import markdown
    import PIL  # noqa: F401
    import yaml
except ImportError:
    if os.environ.get("VS_SITE_BUILD_REEXEC"):
        raise
    os.environ["VS_SITE_BUILD_REEXEC"] = "1"
    cmd = ["uv", "run", "--quiet", "--no-project"]
    for dep in DEPS:
        cmd += ["--with", dep]
    os.execvp("uv", [*cmd, "python", os.path.abspath(__file__), *sys.argv[1:]])

import datetime as dt
import hashlib
import html
import json
import re
import shutil
import subprocess
import tomllib
import urllib.parse
from pathlib import Path

import markdown
import markdown.extensions.toc
import yaml
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup, escape

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
DIST = SITE / "dist"
sys.path.insert(0, str(SITE))
import mdtwin
from siteconfig import (
    BASE_URL,
    GOOGLE_SITE_VERIFICATION,
    HOST,
    KO_FI,
    NAME,
    PYPI,
    REPO,
    REPO_BLOB,
    REPO_RAW,
    SPONSORS,
    UMAMI_SCRIPT,
    UMAMI_WEBSITE_ID,
    tracked,
)

# Language order on the site: English is the root and x-default.
LANG_ORDER = ["en", "fr", "de", "it", "es", "pl", "nl"]

# What people paste, under our own address so it's short enough to read. nginx redirects both
# scripts to the ones on GitHub, so they are never older than the repo.
SH = f"curl -LsSf {BASE_URL}/install.sh | sh"
COMMANDS = {
    "sh": SH,
    "sh_rm": f"{SH} -s -- --uninstall",
    "ps": f'powershell -ExecutionPolicy ByPass -c "irm {BASE_URL}/install.ps1 | iex"',
    "ps_rm": "powershell -ExecutionPolicy ByPass -c "
    f"'$env:VINTED_BOT_UNINSTALL=1; irm {BASE_URL}/install.ps1 | iex'",
    "linger": "sudo loginctl enable-linger $USER",
    "tunnel": "ssh -L 8000:localhost:8000 pi@raspberrypi.local",
    "docker": f"mkdir {NAME} && cd {NAME}\n"
    f"curl -fsSLO {REPO_RAW}/docker-compose.yml\n"
    "docker compose up -d",
}

# Where alerts can go, for the logo grid: the file in assets/logos, the name, and the colour
# its name takes in the headline (None: the brand is black, so the text colour).
PLACES = [
    ("discord", "Discord", "#5865f2"),
    ("telegram", "Telegram", "#229ed9"),
    ("ntfy", "ntfy", "#317f6f"),
    ("gmail", "email", "#ea4335"),
    ("slack", "Slack", "#e01e5a"),
    ("matrix", "Matrix", None),
    ("signal", "Signal", "#3b45fd"),
    ("mattermost", "Mattermost", "#1e6fd9"),
    ("homeassistant", "Home Assistant", "#18a4d6"),
    ("n8n", "n8n", "#ea4b71"),
    ("rss", "RSS", "#ee802f"),
    ("zapier", "Zapier", "#ff4f00"),
]

# The assistants that open with our instructions filled in. The first three are coding agents, which
# can install it themselves; their addresses open the app on the visitor's computer. Formats:
# learn.chatgpt.com/docs/reference/commands, code.claude.com/docs/en/deep-links and
# cursor.com/docs/reference/deeplinks. None of them sends anything before the person presses Enter.
AIS = [
    {"name": "Codex", "logo": "codex", "does": True, "url": "codex://new?prompt="},
    {"name": "Claude Code", "logo": "claude-code", "does": True, "url": "claude-cli://open?q="},
    {
        "name": "Cursor",
        "logo": "cursor",
        "does": True,
        "url": "cursor://anysphere.cursor-deeplink/prompt?text=",
    },
    {"name": "ChatGPT", "logo": "chatgpt", "does": False, "url": "https://chatgpt.com/?q="},
    {"name": "Claude", "logo": "claude", "does": False, "url": "https://claude.ai/new?q="},
]

# The picture on each guide's card, by the guide's `key`: a colour (see .cover in site.css) and one
# to three tiles, each a logo, an icon or a photo from assets/img/demo.
COVERS = {
    "free-vs-paid": {"tone": "brand", "tiles": [("icon", "scale")]},
    "get-notified": {
        "tone": "tint",
        "tiles": [("logo", "discord"), ("logo", "telegram"), ("logo", "ntfy")],
    },
    "discord": {"tone": "stone", "tiles": [("logo", "discord"), ("icon", "bell")]},
    "telegram": {"tone": "tint", "tiles": [("logo", "telegram"), ("icon", "bell")]},
    "notifications-not-working": {"tone": "sun", "tiles": [("icon", "wrench")]},
    "bots-allowed": {"tone": "stone", "tiles": [("icon", "shield-check")]},
    "buyer-protection": {"tone": "tint", "tiles": [("icon", "receipt")]},
    "pokemon": {"tone": "sun", "tiles": [("icon", "cards")]},
    "reselling": {
        "tone": "stone",
        "tiles": [
            ("photo", "vintage-windbreaker"),
            ("photo", "leather-jacket"),
            ("photo", "chunky-sneakers"),
        ],
    },
    "what-is-a-bot": {"tone": "ink", "tiles": [("icon", "bot")]},
}

# robots.txt allows everyone; these are named so that a reader (or a cautious crawler) can see
# that AI search and assistants are welcome too.
AI_BOTS = [
    "OAI-SearchBot",
    "ChatGPT-User",
    "GPTBot",
    "Claude-SearchBot",
    "Claude-User",
    "ClaudeBot",
    "PerplexityBot",
    "Perplexity-User",
    "Google-Extended",
    "Applebot-Extended",
    "Meta-WebIndexer",
    "Meta-ExternalFetcher",
    "Meta-ExternalAgent",
    "MistralAI-Index",
    "MistralAI-User",
    "Amzn-SearchBot",
    "DuckAssistBot",
    "CCBot",
]

MONTHS = {
    "en": "January February March April May June July August September October November December",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre",
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    "pl": "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października listopada grudnia",
    "nl": "januari februari maart april mei juni juli augustus september oktober november december",
}

# English-only pages rendered from the repo's Markdown.
DOCS = {
    "troubleshooting": {
        "src": "docs/troubleshooting.md",
        "title": "Troubleshooting: Vinted alerts not arriving | vinted-bot",
        "description": "Fix vinted-bot when it stops finding listings or sending alerts: search status, 403 and 429 errors, Telegram, Discord, updates and logs.",
    },
    "self-hosting": {
        "src": "docs/self-hosting.md",
        "title": "Run a free Vinted bot 24/7: Pi, NAS, Docker, VPS | vinted-bot",
        "description": "Keep vinted-bot running all day on your computer, a Raspberry Pi, Docker, a NAS (Unraid, Synology, Umbrel, CasaOS) or a small VPS. Backups and updates.",
    },
    "legal": {
        "src": "docs/legal.md",
        "title": "Rules and risks of running a Vinted bot | vinted-bot",
        "description": "What Vinted's terms say about bots, what that means in practice, how vinted-bot stays a polite guest, and handling other people's data. Not legal advice.",
    },
}


# ───────────────────────── helpers ─────────────────────────


def prefix(lang: str) -> str:
    return "/" if lang == "en" else f"/{lang}/"


def absolute(path: str) -> str:
    return BASE_URL + path


def twin(path: str) -> str:
    """The Markdown version of the page at `path`."""
    return path + "index.md"


def money(amount: float, lang: str, decimals: int = 2) -> str:
    """Euros the way each language writes them: €22.00, 22,00 €, € 22,00."""
    n = f"{amount:.{decimals}f}"
    if lang == "en":
        return f"€{n}"
    n = n.replace(".", ",")
    return f"€\u00a0{n}" if lang == "nl" else f"{n}\u00a0€"


def fmt_date(value: str, lang: str) -> str:
    d = dt.date.fromisoformat(value)
    month = MONTHS[lang].split()[d.month - 1]
    if lang == "en":
        return f"{d.day} {month} {d.year}"
    if lang == "de":
        return f"{d.day}. {month} {d.year}"
    if lang == "es":
        return f"{d.day} de {month} de {d.year}"
    return f"{d.day} {month} {d.year}"


_git_dates: dict[str, str | None] = {}


def last_changed(*paths: Path) -> str:
    """The real date a set of source files last changed: the git commit date, or today for
    files with uncommitted edits."""
    best = "2026-08-16"
    for p in paths:
        key = str(p)
        if key not in _git_dates:
            rel = p.relative_to(ROOT)
            dirty = subprocess.run(
                ["git", "status", "--porcelain", "--", str(rel)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            ).stdout.strip()
            if dirty:
                _git_dates[key] = dt.date.today().isoformat()
            else:
                out = subprocess.run(
                    ["git", "log", "-1", "--format=%cs", "--", str(rel)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                _git_dates[key] = out or dt.date.today().isoformat()
        best = max(best, _git_dates[key] or best)
    return best


def trusted(obj, plain=False):
    """i18n strings are ours and may hold inline HTML; mark them safe, except the ones that
    are plain text by nature (meta tags, the AI prompt)."""
    if isinstance(obj, dict):
        return {k: trusted(v, plain or k in {"meta", "prompt"}) for k, v in obj.items()}
    if isinstance(obj, list):
        return [trusted(v, plain) for v in obj]
    if isinstance(obj, str):
        return obj if plain else Markup(obj.replace("<br>", " <br>"))
    return obj


def summary(description: str) -> str:
    """A guide's description without the opening that repeats its title for search engines:
    "Are Vinted bots allowed? What the terms say" or "Vinted alerts: how to set them up"."""
    rest = re.sub(r"^.{0,90}?\s?[?:] (?=.{40})", "", description)
    return rest[0].upper() + rest[1:]


def load_i18n() -> dict[str, dict]:
    out = {}
    for lang in LANG_ORDER:
        f = SITE / "i18n" / f"{lang}.json"
        if not f.exists():
            print(f"  ! no strings for {lang}, skipping that language")
            continue
        raw = (
            f.read_text("utf-8")
            .replace("{p}", prefix(lang))
            # Only the About page's "How it's paid for" uses these, inside HTML.
            .replace("{kofi}", tracked(KO_FI, "about").replace("&", "&amp;"))
            .replace("{sponsors}", tracked(SPONSORS, "about").replace("&", "&amp;"))
        )
        out[lang] = json.loads(raw)

    # Every language must have exactly the keys (and list lengths) English has.
    def shape(o):
        if isinstance(o, dict):
            return {k: shape(v) for k, v in o.items()}
        if isinstance(o, list):
            return [shape(v) for v in o]
        return type(o).__name__

    for lang, d in out.items():
        if shape(d) != shape(out["en"]):
            raise SystemExit(f"site/i18n/{lang}.json doesn't have the same keys as en.json")
    return out


# ───────────────────────── assets ─────────────────────────


class Assets:
    """Copies site/assets into dist and gives CSS, JS, fonts and the icon sprite a content
    hash in their names, so nginx can cache them for a year."""

    HASHED = (
        "css/site.css",
        "js/site.js",
        "icons.svg",
        "fonts/Gabarito-latin.woff2",
        "fonts/Gabarito-latin-ext.woff2",
        "fonts/Inter-latin.woff2",
        "fonts/Inter-latin-ext.woff2",
    )

    def __init__(self):
        self.map: dict[str, str] = {}

    def build(self):
        src = SITE / "assets"
        dst = DIST / "assets"
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".DS_Store"))
        # Fonts first, so the CSS can point at their hashed names.
        for rel in sorted(self.HASHED, key=lambda r: not r.startswith("fonts/")):
            path = dst / rel
            data = path.read_bytes()
            if rel == "css/site.css":
                text = data.decode("utf-8")
                for frel, fhashed in self.map.items():
                    if frel.startswith("fonts/"):
                        text = text.replace(f"../{frel}", "../" + fhashed.removeprefix("/assets/"))
                data = text.encode("utf-8")
            digest = hashlib.sha256(data).hexdigest()[:10]
            hashed = path.with_name(f"{path.stem}.{digest}{path.suffix}")
            hashed.write_bytes(data)
            path.unlink()
            self.map[rel] = "/assets/" + str(hashed.relative_to(dst))

    def __call__(self, rel: str) -> str:
        return self.map.get(rel, "/assets/" + rel)


class Logos:
    """`logo('discord')` in a template draws a logo; base.html prints the ones a page used once,
    as symbols, so a logo shown five times costs its paths once."""

    def __init__(self):
        self.used: dict[str, str] = {}

    def __call__(self, name: str, size: int = 20) -> Markup:
        if name not in self.used:
            svg = (SITE / "assets/logos" / f"{name}.svg").read_text("utf-8").strip()
            svg = svg.replace(' xmlns="http://www.w3.org/2000/svg"', "")
            self.used[name] = re.sub(r"^<svg", f'<symbol id="l-{name}"', svg).replace(
                "</svg>", "</symbol>"
            )
        return Markup(
            f'<svg class="logo" width="{size}" height="{size}" aria-hidden="true">'
            f'<use href="#l-{name}"></use></svg>'
        )

    def sprite(self) -> Markup:
        symbols = "".join(self.used.values())
        return Markup(f'<svg class="sprite" aria-hidden="true">{symbols}</svg>' if symbols else "")


# ───────────────────────── Markdown ─────────────────────────


def md_renderer() -> markdown.Markdown:
    return markdown.Markdown(
        extensions=["extra", "toc", "sane_lists"],
        extension_configs={
            "toc": {"slugify": markdown.extensions.toc.slugify_unicode, "toc_depth": "2-3"}
        },
    )


def contents(md: markdown.Markdown) -> list[dict]:
    """The headings of the text `md` just converted, for the "On this page" list."""
    return [{"id": tok["id"], "name": Markup(tok["name"])} for tok in md.toc_tokens]


def split_front_matter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        raise ValueError("missing front matter")
    meta = yaml.safe_load(m.group(1)) or {}
    return meta, m.group(2)


# ───────────────────────── the site ─────────────────────────


class Site:
    def __init__(self):
        self.i18n = load_i18n()
        self.langs = list(self.i18n)
        self.t = {lang: trusted(d) for lang, d in self.i18n.items()}
        self.version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
        self.assets = Assets()
        self.pages: list[dict] = []
        self.guides: dict[str, list[dict]] = {}  # lang -> guides, newest first
        self.agent_docs = self.load_agent_docs()
        self.env = Environment(loader=FileSystemLoader(SITE / "templates"), autoescape=True)
        self.env.filters["a"] = lambda s: escape(str(s))
        self.env.filters["q"] = lambda s: urllib.parse.quote(str(s), safe="")
        self.env.globals["zip"] = zip
        self.env.globals.update(
            name=NAME,
            repo=REPO,
            repo_raw=REPO_RAW,
            repo_blob=REPO_BLOB,
            cmd=COMMANDS,
            places=PLACES,
            ais=AIS,
            covers=COVERS,
            money=money,
            kofi_footer=tracked(KO_FI, "footer"),
            base_url=BASE_URL,
            host=HOST,
            umami_script=UMAMI_SCRIPT,
            umami_website_id=UMAMI_WEBSITE_ID,
            google_site_verification=GOOGLE_SITE_VERIFICATION,
        )

    # ── content discovery ──

    @staticmethod
    def load_agent_docs() -> list[dict]:
        docs = []
        for slug in ("setup", "install", "cli", "data"):
            meta, body = split_front_matter(
                (SITE / "content/agents" / f"{slug}.md").read_text("utf-8")
            )
            for key, value in (("base", BASE_URL), ("raw", REPO_RAW), ("blob", REPO_BLOB)):
                body = body.replace("{{" + key + "}}", value)
            docs.append({"slug": slug, "body": body.strip(), **meta})
        return docs

    def load_guides(self, content_dir: Path):
        by_lang: dict[str, list[dict]] = {}
        for lang in self.langs:
            folder = content_dir / lang
            if not folder.is_dir():
                continue
            for f in sorted(folder.glob("*.md")):
                meta, body = split_front_matter(f.read_text("utf-8"))
                for field in ("title", "description", "slug", "key", "date", "updated"):
                    if not meta.get(field):
                        raise SystemExit(f"{f}: front matter needs '{field}'")
                date, updated = str(meta["date"]), str(meta["updated"])
                g = {
                    "lang": lang,
                    "file": f,
                    "body": body,
                    "title": meta["title"],
                    "description": meta["description"],
                    "summary": summary(meta["description"]),
                    "slug": meta["slug"],
                    "key": meta["key"],
                    "date": date,
                    "updated": updated,
                    "date_h": fmt_date(date, lang),
                    "updated_h": fmt_date(updated, lang),
                    "keywords": meta.get("keywords") or [],
                    "faq": meta.get("faq") or [],
                    "seo_title": meta.get("seo_title"),
                    "path": f"{prefix(lang)}guides/{meta['slug']}/",
                }
                if len(g["description"]) > 160:
                    print(f"  ! {f.name}: description is {len(g['description'])} chars")
                by_lang.setdefault(lang, []).append(g)
        for lang, items in by_lang.items():
            items.sort(key=lambda g: (g["date"], g["updated"]), reverse=True)
        self.guides = by_lang
        self.by_key: dict[str, dict[str, dict]] = {}
        self.by_slug: dict[str, list[dict]] = {}
        for items in by_lang.values():
            for g in items:
                self.by_key.setdefault(g["key"], {})[g["lang"]] = g
                self.by_slug.setdefault(g["slug"], []).append(g)

    @staticmethod
    def guide_title(g: dict) -> str:
        """The <title>: front matter `seo_title` if given, else the guide's title, with the
        brand added when there's room and a trailing "(...)" dropped when it's too long."""
        title = g.get("seo_title") or g["title"]
        if len(title) > 62 and title.endswith(")") and " (" in title:
            title = title[: title.rindex(" (")]
        return f"{title} | {NAME}" if len(title) <= 44 else title

    def guide_link(self, lang: str, slug: str) -> str | None:
        """Where /guides/<slug>/ should point on a page in `lang`: that language's version of
        the guide if there is one, else the guide as written."""
        candidates = self.by_slug.get(slug)
        if not candidates:
            return None
        for g in candidates:
            if g["lang"] == lang:
                return g["path"]
        key = candidates[0]["key"]
        versions = self.by_key[key]
        if lang in versions:
            return versions[lang]["path"]
        return (versions.get("en") or candidates[0])["path"]

    def localized(self, href: str, lang: str, source: str) -> str:
        """A link as written in a guide, pointed at the version in the page's own language."""
        pfx = prefix(lang)
        guides = f"{pfx}guides/" if self.guides.get(lang) else "/guides/"
        gm = re.match(r"^/(?:[a-z]{2}/)?guides/([^/#?]+)/?(#.*)?$", href)
        if gm:
            target = self.guide_link(lang, gm.group(1))
            if target is None:
                print(
                    f"  ! {source}: links to a guide that doesn't exist yet ({href}); "
                    f"pointing it at the guides list for now"
                )
                return guides
            return target + (gm.group(2) or "")
        if re.match(r"^/(?:[a-z]{2}/)?guides/?$", href):
            return guides
        if href in ("/", "") or href.startswith(("/#", "/about/")):
            return pfx + href.lstrip("/")
        return href

    def rewrite_links(self, body_html: str, lang: str, source: str) -> str:
        def fix(m: re.Match) -> str:
            return (
                f'{m.group(1)}="{escape(self.localized(html.unescape(m.group(2)), lang, source))}"'
            )

        return re.sub(r'(href)="([^"]*)"', fix, body_html)

    # ── page model ──

    def add(self, **page):
        page.setdefault("noindex", False)
        page.setdefault("alternates", {page["lang"]: page["path"]})
        self.pages.append(page)

    def collect(self):
        for lang in self.langs:
            t = self.i18n[lang]
            home_alts = {l: prefix(l) for l in self.langs}
            self.add(
                kind="home",
                lang=lang,
                path=prefix(lang),
                alternates=home_alts,
                title=t["meta"]["title"],
                description=t["meta"]["description"],
                og_title=t["meta"]["og_title"],
                og_description=t["meta"]["og_description"],
                sources=[SITE / "templates/home.html", SITE / f"i18n/{lang}.json"],
            )
            self.add(
                kind="install",
                lang=lang,
                path=f"{prefix(lang)}install/",
                alternates={l: f"{prefix(l)}install/" for l in self.langs},
                title=t["install_page"]["title"],
                description=t["install_page"]["desc"],
                sources=[SITE / "templates/install.html", SITE / f"i18n/{lang}.json"],
            )
            self.add(
                kind="about",
                lang=lang,
                path=f"{prefix(lang)}about/",
                alternates={l: f"{prefix(l)}about/" for l in self.langs},
                title=t["about"]["title"],
                description=t["about"]["description"],
                sources=[SITE / "templates/page.html", SITE / f"i18n/{lang}.json"],
            )
            self.add(
                kind="404",
                lang=lang,
                path=f"{prefix(lang)}404.html",
                noindex=True,
                title=t["notfound"]["title"],
                description=t["notfound"]["text"],
                sources=[],
            )

        idx_alts = {l: f"{prefix(l)}guides/" for l in self.langs if self.guides.get(l)}
        for lang in self.langs:
            items = self.guides.get(lang)
            if not items:
                continue
            t = self.i18n[lang]
            self.add(
                kind="guides",
                lang=lang,
                path=f"{prefix(lang)}guides/",
                alternates=idx_alts,
                title=t["guides"]["title"],
                description=t["guides"]["description"],
                lastmod=max(g["updated"] for g in items),
                section="guides",
                sources=[SITE / f"i18n/{lang}.json"],
            )
            for g in items:
                alts = {l: v["path"] for l, v in self.by_key[g["key"]].items()}
                self.add(
                    kind="guide",
                    lang=lang,
                    path=g["path"],
                    alternates=alts,
                    guide=g,
                    title=self.guide_title(g),
                    description=g["description"],
                    og_type="article",
                    lastmod=g["updated"],
                    section="guides",
                    sources=[],
                )

        self.add(
            kind="agents",
            lang="en",
            path="/agents/",
            title="vinted-bot for AI agents: llms.txt, CLI, webhook and RSS",
            description="Everything an AI assistant or script needs to install vinted-bot, add Vinted searches and read the finds: a setup prompt, the command line, a signed webhook and RSS.",
            sources=[SITE / "templates/agents.html", *(SITE / "content/agents").glob("*.md")],
        )
        for slug, d in DOCS.items():
            self.add(
                kind="doc",
                lang="en",
                path=f"/docs/{slug}/",
                doc_slug=slug,
                title=d["title"],
                description=d["description"],
                sources=[ROOT / d["src"]],
            )
        self.add(
            kind="changelog",
            lang="en",
            path="/changelog/",
            title="What's new in vinted-bot: changelog",
            description="Every vinted-bot release, newest first: what changed, what was fixed, and what to know before you update.",
            sources=[ROOT / "CHANGELOG.md"],
        )

    # ── JSON-LD ──

    def person(self):
        return {
            "@type": "Person",
            "@id": f"{BASE_URL}/#author",
            "name": "jasp-nerd",
            "url": absolute("/about/"),
            "sameAs": ["https://github.com/jasp-nerd"],
        }

    def jsonld(self, page, t, og_image):
        lang = page["lang"]
        url = absolute(page["path"])
        website = {
            "@type": "WebSite",
            "@id": f"{BASE_URL}/#website",
            "url": BASE_URL + "/",
            "name": NAME,
            "description": self.i18n["en"]["meta"]["site_description"],
            "inLanguage": self.langs,
            "publisher": {"@id": f"{BASE_URL}/#author"},
        }
        graph = [website, self.person()]

        def crumbs_ld(crumbs):
            return {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": i + 1,
                        "name": c["name"],
                        "item": absolute(c["path"]),
                    }
                    for i, c in enumerate(crumbs)
                ],
            }

        if page["kind"] == "home":
            graph.append(
                {
                    "@type": "SoftwareApplication",
                    "@id": f"{BASE_URL}/#app",
                    "name": NAME,
                    "description": t["meta"]["app_description"],
                    "url": url,
                    "inLanguage": lang,
                    "applicationCategory": "UtilitiesApplication",
                    "operatingSystem": "Windows, macOS, Linux",
                    "softwareVersion": self.version,
                    "downloadUrl": PYPI,
                    "installUrl": url + "install/",
                    "license": "https://opensource.org/licenses/MIT",
                    "isAccessibleForFree": True,
                    "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
                    "screenshot": absolute("/assets/shots/finds.webp"),
                    "image": og_image,
                    "author": {"@id": f"{BASE_URL}/#author"},
                    "publisher": {"@id": f"{BASE_URL}/#author"},
                    "sameAs": [REPO, PYPI],
                }
            )
            graph.append(
                {
                    "@type": "WebPage",
                    "@id": url + "#webpage",
                    "url": url,
                    "name": page["title"],
                    "inLanguage": lang,
                    "isPartOf": {"@id": f"{BASE_URL}/#website"},
                    "about": {"@id": f"{BASE_URL}/#app"},
                }
            )
        elif page["kind"] == "guide":
            g = page["guide"]
            graph.append(
                {
                    "@type": "Article",
                    "@id": url + "#article",
                    "headline": g["title"],
                    "description": g["description"],
                    "inLanguage": lang,
                    "url": url,
                    "mainEntityOfPage": url,
                    "datePublished": g["date"],
                    "dateModified": g["updated"],
                    "image": og_image,
                    "keywords": ", ".join(g["keywords"]),
                    "author": {"@id": f"{BASE_URL}/#author"},
                    "publisher": {"@id": f"{BASE_URL}/#author"},
                    "about": {
                        "@type": "SoftwareApplication",
                        "@id": f"{BASE_URL}/#app",
                        "name": NAME,
                    },
                }
            )
            graph.append(crumbs_ld(page["crumbs"]))
        elif page["kind"] == "about":
            graph.append(
                {
                    "@type": "AboutPage",
                    "url": url,
                    "name": page["title"],
                    "inLanguage": lang,
                    "mainEntity": {"@id": f"{BASE_URL}/#author"},
                }
            )
            graph.append(crumbs_ld(page["crumbs"]))
        elif page["kind"] == "guides":
            graph.append(
                {"@type": "CollectionPage", "url": url, "name": page["title"], "inLanguage": lang}
            )
            graph.append(crumbs_ld(page["crumbs"]))
        else:
            graph.append(
                {
                    "@type": "WebPage",
                    "url": url,
                    "name": page["title"],
                    "inLanguage": lang,
                    "dateModified": page.get("lastmod"),
                }
            )
            graph.append(crumbs_ld(page["crumbs"]))
        data = {"@context": "https://schema.org", "@graph": graph}
        # Safe inside <script>: no "</" can close the tag early.
        return Markup(json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/"))

    # ── rendering ──

    def hreflang(self, page):
        if page["noindex"]:
            return []
        alts = page["alternates"]
        out = [{"hreflang": l, "url": absolute(alts[l])} for l in self.langs if l in alts]
        default = alts.get("en") or page["path"]
        out.append({"hreflang": "x-default", "url": absolute(default)})
        return out

    def render(self, page):
        lang = page["lang"]
        t_raw, t = self.i18n[lang], self.t[lang]
        alts = page["alternates"]
        guides_url = f"{prefix(lang)}guides/" if self.guides.get(lang) else None
        switcher = [
            {
                "lang": l,
                "name": self.i18n[l]["meta"]["name"],
                "href": alts.get(l) if (l in alts and page["kind"] != "404") else prefix(l),
                "current": l == lang,
            }
            for l in self.langs
        ]
        og_lang = lang if (SITE / "assets/og" / f"{lang}.jpg").exists() else "en"
        og_image = absolute(f"/assets/og/{og_lang}.jpg")
        home = {"name": t_raw["common"]["home"], "path": prefix(lang)}
        ctx = {
            "t": t,
            "lang": lang,
            "prefix": prefix(lang),
            "icons": self.assets("icons.svg"),
            "asset": self.assets,
            "switcher": switcher,
            "guides_url": guides_url,
            "home_anchor": "" if page["kind"] == "home" else prefix(lang),
            "crumbs": None,
            "words": Markup(
                json.dumps(
                    {
                        **{
                            k: t_raw["common"][k]
                            for k in ("copied", "copy_fail", "copied_sr", "copy_fail_sr")
                        },
                        "get_for": t_raw["hero"]["get_for"],
                        "send": t_raw["hero"]["phone_btn"],
                        "sent": t_raw["hero"]["phone_done"],
                    },
                    ensure_ascii=False,
                ).replace("</", "<\\/")
            ),
        }
        kind = page["kind"]

        if kind == "home":
            ctx["versus_url"] = self.by_key["free-vs-paid"][lang]["path"]
            text = mdtwin.home(t_raw, COMMANDS, self.version)
            template = "home.html"
        elif kind == "install":
            ctx["crumbs"] = [home, {"name": t_raw["install_page"]["h1"], "path": page["path"]}]
            text = mdtwin.install_page(t_raw, COMMANDS)
            template = "install.html"
        elif kind == "agents":
            ctx["crumbs"] = [home, {"name": t_raw["common"]["nav_agents"], "path": page["path"]}]
            ctx["sections"] = [
                dict(d, html=Markup(md_renderer().convert(d["body"]))) for d in self.agent_docs
            ]
            text = mdtwin.agents(self.agent_docs)
            template = "agents.html"
        elif kind == "guide":
            g = page["guide"]
            ctx["crumbs"] = [
                home,
                {"name": t_raw["guides"]["h1"], "path": f"{prefix(lang)}guides/"},
                {"name": g["title"], "path": g["path"]},
            ]
            md = md_renderer()
            body = g["body"]
            has_cta = "{{install}}" in body
            body = body.replace("{{install}}", "\n\n<!--INSTALL-CTA-->\n\n")
            body_html = md.convert(body)
            body_html = self.rewrite_links(body_html, lang, g["file"].name)
            if has_cta:
                cta = self.env.get_template("_install_cta.html").render(ctx)
                body_html = body_html.replace("<!--INSTALL-CTA-->", cta)
            gctx = dict(
                g,
                html=Markup(body_html),
                has_cta=has_cta,
                toc=contents(md),
            )
            gctx["faq"] = [
                {
                    "q": f["q"],
                    "a": Markup(
                        self.rewrite_links(
                            markdown.markdown(str(f["a"])).removeprefix("<p>").removesuffix("</p>"),
                            lang,
                            g["file"].name,
                        )
                    ),
                }
                for f in g["faq"]
            ]
            ctx["g"] = gctx
            others = [o for o in self.guides[lang] if o is not g]
            ctx["related"] = others[:3]
            text = mdtwin.guide(
                g,
                t_raw,
                absolute(f"{prefix(lang)}install/"),
                lambda href: self.localized(href, lang, g["slug"]),
            )
            template = "guide.html"
        elif kind == "guides":
            ctx["crumbs"] = [home, {"name": t_raw["guides"]["h1"], "path": page["path"]}]
            # The guide most people come for leads the page.
            ctx["guides"] = sorted(self.guides[lang], key=lambda g: g["key"] != "free-vs-paid")
            text = mdtwin.guides_index(t_raw, ctx["guides"])
            template = "guides_index.html"
        elif kind == "about":
            ctx["crumbs"] = [home, {"name": t_raw["about"]["h1"], "path": page["path"]}]
            body = "".join(f"<h2>{s['h']}</h2>{s['body']}" for s in t_raw["about"]["sections"])
            ctx["doc"] = {
                "h1": t["about"]["h1"],
                "lead": t["about"]["lead"],
                "html": Markup(body),
                "cta": True,
                "meta": None,
            }
            text = mdtwin.about(t_raw)
            template = "page.html"
        elif kind in ("doc", "changelog"):
            ctx["crumbs"] = [
                home,
                {"name": page["title"].split(" | ")[0].split(":")[0], "path": page["path"]},
            ]
            ctx["doc"] = self.render_markdown_page(page)
            ctx["crumbs"][-1]["name"] = ctx["doc"]["h1"]
            text = ctx["doc"]["md"]
            template = "page.html"
        else:  # 404
            text = None
            template = "404.html"

        page["crumbs"] = ctx["crumbs"]
        page["hreflang"] = self.hreflang(page)
        page["url"] = absolute(page["path"])
        page["og_image"] = og_image
        page["og_locale_alternates"] = [
            self.i18n[l]["meta"]["locale"] for l in self.langs if l != lang and l in alts
        ]
        if kind == "guide":
            page["article"] = {"date": page["guide"]["date"], "updated": page["guide"]["updated"]}
        page.setdefault("lastmod", last_changed(*page["sources"]) if page["sources"] else None)
        page["jsonld"] = None if page["noindex"] else self.jsonld(page, t_raw, og_image)
        page["md"] = twin(page["path"]) if text else None
        ctx["page"] = page
        ctx["logo"] = Logos()
        out = self.env.get_template(template).render(ctx)
        dest = DIST / page["path"].lstrip("/")
        if page["path"].endswith("/"):
            dest = dest / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(out, "utf-8")
        if text:
            page["text"] = mdtwin.with_head(page, text)
            dest.with_name("index.md").write_text(page["text"], "utf-8")

    def render_markdown_page(self, page):
        if page["kind"] == "changelog":
            text = (ROOT / "CHANGELOG.md").read_text("utf-8")
            text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
            # Drop the title and the note to maintainers above the first release.
            text = text[text.index("\n## ") :]
            # The release on PyPI is cut from "Unreleased" before CHANGELOG.md gets its heading;
            # show it under the version people actually install.
            if f"## [{self.version}]" not in text:
                text = text.replace("\n## [Unreleased]", f"\n## {self.version}", 1)
            md = md_renderer()
            body = md.convert(text)
            body = self.rewrite_doc_links(body, "CHANGELOG.md")
            return {
                "h1": "What's new",
                "lead": Markup(
                    "Every release of vinted-bot, newest first. To update, run the install command again "
                    '(see <a href="/install/">install</a>), or follow the <a href="/docs/self-hosting/#updating">update notes</a>.'
                ),
                "html": Markup(body),
                "md": f"# What's new\n\n{self.absolute_doc_links(text, 'CHANGELOG.md')}",
                "cta": False,
                "meta": Markup(
                    f'Current version: {self.version}. Also on <a href="{REPO}/releases">GitHub releases</a>.'
                ),
            }
        d = DOCS[page["doc_slug"]]
        text = (ROOT / d["src"]).read_text("utf-8")
        m = re.match(r"#\s+(.+)\n", text)
        h1 = m.group(1).strip() if m else page["title"]
        text = text[m.end() :] if m else text
        md = md_renderer()
        body = self.rewrite_doc_links(md.convert(text), d["src"])
        meta = Markup(
            f"Last changed {fmt_date(page.get('lastmod') or last_changed(*page['sources']), 'en')}. "
            f'<a href="{REPO_BLOB}/{d["src"]}">Source on GitHub</a>.'
        )
        return {
            "h1": h1,
            "lead": None,
            "html": Markup(body),
            "cta": True,
            "meta": meta,
            "toc": contents(md),
            "md": f"# {h1}\n\n{self.absolute_doc_links(text, d['src'])}",
        }

    @staticmethod
    def doc_link(href: str, src: str, image: bool = False) -> str:
        """Where a relative link in one of the repo's Markdown files points on the site."""
        if re.match(r"^[a-z]+:|^#|^/", href):
            return href
        path, _, frag = href.partition("#")
        target = os.path.normpath(Path(src).parent / path)
        frag = f"#{frag}" if frag else ""
        slug = Path(target).stem
        if target.startswith("docs/") and slug in DOCS:
            return f"/docs/{slug}/{frag}"
        if target == "CHANGELOG.md":
            return f"/changelog/{frag}"
        if target == "llms.txt":
            return "/llms.txt"
        return f"{REPO_RAW}/{target}" if image else f"{REPO_BLOB}/{target}{frag}"

    def rewrite_doc_links(self, body_html: str, src: str) -> str:
        def fix(m: re.Match) -> str:
            href = self.doc_link(html.unescape(m.group(2)), src, image=m.group(1) == "src")
            return f'{m.group(1)}="{escape(href)}"'

        return re.sub(r'(href|src)="([^"]*)"', fix, body_html)

    def absolute_doc_links(self, text: str, src: str) -> str:
        def fix(m: re.Match) -> str:
            return f"]({self.doc_link(m.group(1), src)}"

        return mdtwin.absolute_links(re.sub(r"\]\(([^)\s]+)", fix, text))

    # ── root files ──

    def write_root_files(self):
        static = SITE / "static"
        if static.is_dir():
            for f in static.iterdir():
                if f.is_file() and f.name != ".DS_Store":
                    shutil.copyfile(f, DIST / f.name)
        by_kind = {
            kind: [p for p in self.pages if p["kind"] == kind and p["lang"] == "en"]
            for kind in ("home", "install", "agents", "guide", "doc")
        }
        llms = mdtwin.absolute_links((ROOT / "llms.txt").read_text("utf-8")).rstrip()

        def entry(p: dict) -> str:
            title = p["title"].removesuffix(f" | {NAME}")
            return f"- [{title}]({absolute(p['md'])}): {p['description']}"

        index = "\n".join(
            [
                "## This website as Markdown",
                "",
                f"Everything below in one file: {BASE_URL}/llms-full.txt",
                "",
                *(entry(p) for kind in ("home", "install", "agents") for p in by_kind[kind]),
                *(
                    f"- [{d['title']}]({BASE_URL}/agents/{d['slug']}.md): {d['description']}"
                    for d in self.agent_docs
                ),
                "",
                "## Help pages",
                "",
                *(entry(p) for p in by_kind["doc"]),
                "",
                "## Guides",
                "",
                *(entry(p) for p in by_kind["guide"]),
                "",
                "## Guides in other languages",
                "",
                *(
                    f"- [{self.i18n[lang]['meta']['name']}]({absolute(twin(prefix(lang) + 'guides/'))})"
                    for lang in self.langs
                    if lang != "en" and self.guides.get(lang)
                ),
            ]
        )
        (DIST / "llms.txt").write_text(f"{llms}\n\n{index}\n", "utf-8")
        # The guide for assistants first, then every English page; the home page repeats the
        # install steps the guide already has, so it stays out.
        everything = [
            llms,
            *(p["text"] for kind in ("agents", "doc", "guide") for p in by_kind[kind]),
        ]
        (DIST / "llms-full.txt").write_text("\n\n---\n\n".join(everything) + "\n", "utf-8")
        (DIST / "agents.md").write_text(by_kind["agents"][0]["text"], "utf-8")
        for d in self.agent_docs:
            (DIST / "agents" / f"{d['slug']}.md").write_text(
                f"# {d['title']}\n\n{d['body']}\n", "utf-8"
            )
        agents = "\n".join(f"User-agent: {bot}" for bot in ("*", *AI_BOTS))
        (DIST / "robots.txt").write_text(
            f"{agents}\nContent-Signal: search=yes, ai-input=yes, ai-train=yes\nAllow: /\n\n"
            f"Sitemap: {BASE_URL}/sitemap.xml\n",
            "utf-8",
        )

    def write_sitemap(self):
        out = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">',
        ]
        for page in self.pages:
            if page["noindex"]:
                continue
            out.append("  <url>")
            out.append(f"    <loc>{escape(page['url'])}</loc>")
            if page.get("lastmod"):
                out.append(f"    <lastmod>{page['lastmod']}</lastmod>")
            if len(page["hreflang"]) > 2:  # more than itself + x-default
                for alt in page["hreflang"]:
                    out.append(
                        f'    <xhtml:link rel="alternate" hreflang="{alt["hreflang"]}" href="{escape(alt["url"])}"/>'
                    )
            out.append("  </url>")
        out.append("</urlset>")
        (DIST / "sitemap.xml").write_text("\n".join(out) + "\n", "utf-8")

    def build(self, content_dir: Path):
        if DIST.exists():
            shutil.rmtree(DIST)
        DIST.mkdir()
        self.load_guides(content_dir)
        self.assets.build()
        import make_og

        make_og.ensure(self.i18n, SITE / "assets/og", DIST / "assets/og")
        self.collect()
        for page in self.pages:
            self.render(page)
        self.write_root_files()
        self.write_sitemap()
        indexable = sum(not p["noindex"] for p in self.pages)
        print(
            f"built {len(self.pages)} pages ({indexable} indexable) in {len(self.langs)} languages "
            f"into {DIST.relative_to(ROOT)}/"
        )


def main():
    content = SITE / "content" / "guides"
    if "--content" in sys.argv:  # build against another guides folder, e.g. for testing
        content = Path(sys.argv[sys.argv.index("--content") + 1]).resolve()
    Site().build(content)


if __name__ == "__main__":
    main()
