#!/usr/bin/env python3
"""
XfsNet documentation site generator.

Turns the Markdown pages in _src/pages into static HTML files in the site root
(ready for GitHub Pages). No framework, no Node.js: only Python 3.9+ with

    pip install markdown pygments

Usage (from the repository root):

    python _src/build.py

Edit the Markdown pages, run the script, commit the generated *.html files.
Navigation (sidebar order, sections) is defined in NAV below.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import markdown
from pygments.formatters import HtmlFormatter


class LangFormatter(HtmlFormatter):
    """Puts class="language-xxx" on <code> (newer Pygments versions no longer do it for Markdown)."""

    def __init__(self, **options):
        self.lang_str = options.get("lang_str", "")
        super().__init__(**options)

    def _wrap_code(self, inner):
        yield 0, f'<code class="{self.lang_str}">' if self.lang_str else "<code>"
        yield from inner
        yield 0, "</code>"

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "_src" / "pages"

SITE_NAME = "XfsNet"
SITE_URL = "https://xfsnet.dev"
REPO_URL = ""  # empty = GitHub icon shown without a link (source not public yet)
CONTACT_EMAIL = "info@xfsnet.dev"   # used as {{contact}} in the page sources and in the footer
KERNEL_NAME = "ChipKernel"   # EMV kernel product name; used as {{kernel}} in the page sources
KERNEL_SITE_URL = ""         # the kernel's own documentation site, once it exists
DOCS_EDIT_URL = None  # e.g. "https://github.com/<user>/<docs-repo>/edit/main/_src/pages/"

# (section title, [(slug, sidebar label), ...]); slug == markdown file name == html file name
NAV: list[tuple[str, list[tuple[str, str]]]] = [
    ("Getting Started", [
        ("introduction", "Introduction"),
        ("getting-started", "Quick Start"),
        ("architecture", "Architecture"),
    ]),
    ("Configuration", [
        ("configuration", "Hosting & Dependency Injection"),
        ("device-options", "Device Options"),
        ("versions", "Version Definition"),
    ]),
    ("Core Concepts", [
        ("commands", "XFS Commands"),
        ("ack-completion", "Ack & Completion"),
        ("events", "Events"),
        ("exceptions", "Exception Handling"),
        ("cancellation", "Cancellation"),
        ("threading", "Threading & Logging"),
    ]),
    ("Devices", [
        ("devices", "Overview"),
        ("device-pinpad", "PIN Pad (PIN)"),
        ("device-card-reader", "Card Reader (IDC)"),
        ("device-cash", "Cash Dispenser & Cash-In"),
        ("device-sensors", "Sensors & Indicators (SIU)"),
        ("device-printer", "Printer (PTR)"),
        ("device-barcode-text", "Barcode & Text Terminal"),
        ("device-vdm", "Vendor Dependent Mode (VDM)"),
        ("device-biometric-camera", "Biometric & Camera"),
    ]),
    ("EMV", [
        ("emv", "Overview"),
        ("emv-adapter", "XfsNet Adapter"),
        ("emv-transaction", "Transaction Walkthrough"),
    ]),
    ("Tools", [
        ("test-tool", "Test Tool (TestApi)"),
    ]),
    ("Project", [
        ("notes", "Roadmap & Notes"),
    ]),
]

FLAT = [(sec, slug, label) for sec, items in NAV for slug, label in items]

MD_EXTENSIONS = ["fenced_code", "codehilite", "md_in_html", "admonition", "tables", "toc", "attr_list", "def_list"]
MD_CONFIG = {
    "codehilite": {"guess_lang": False, "css_class": "highlight", "pygments_lang_class": True,
                   "pygments_formatter": LangFormatter},
    "toc": {"toc_depth": "2-3", "permalink": "#", "permalink_title": "Link to this section"},
}

ICONS = {
    "github": '<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>',
    "sun": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/><path stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M12 1.5v2.5M12 20v2.5M1.5 12H4M20 12h2.5M4.6 4.6l1.8 1.8M17.6 17.6l1.8 1.8M4.6 19.4l1.8-1.8M17.6 6.4l1.8-1.8"/></svg>',
    "moon": '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M20.5 14.5A8.5 8.5 0 019.5 3.5a8.5 8.5 0 1011 11z"/></svg>',
    "search": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M20 20l-4-4"/></svg>',
    "menu": '<svg viewBox="0 0 24 24" aria-hidden="true"><path stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M4 6h16M4 12h16M4 18h16"/></svg>',
}

LOGO = '<img src="{p}assets/img/logo.svg" alt="" width="28" height="28">'


# --------------------------------------------------------------------------- helpers

def read_page(slug: str) -> tuple[dict, str]:
    text = (PAGES / f"{slug}.md").read_text(encoding="utf-8")
    text = text.replace("{{kernel}}", KERNEL_NAME)
    text = text.replace("{{contact}}", f"[{CONTACT_EMAIL}](mailto:{CONTACT_EMAIL})")
    if KERNEL_SITE_URL:
        text = text.replace("{{kernel_site}}", f"[{KERNEL_NAME} documentation]({KERNEL_SITE_URL})")
    else:
        text = text.replace("{{kernel_site}}", f"the {KERNEL_NAME} documentation site (coming soon)")
    meta: dict[str, str] = {}
    if text.startswith("---"):
        _, fm, text = text.split("---", 2)
        for line in fm.strip().splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    return meta, text


_TYPE_RE = re.compile(r'<span class="n">([A-Z][A-Za-z0-9_]*)</span>(?=(<span class="p">[^<]*</span>|<span class="o">[^<]*</span>|<span class="w">[^<]*</span>)?)')


def enhance_csharp(body: str) -> str:
    """Pygments' C# lexer tags every identifier as 'n'. Colour PascalCase identifiers:
    followed by '(' or '<' -> method/generic name, otherwise -> type/member."""
    def repl(m: re.Match) -> str:
        nxt = m.group(2) or ""
        if nxt.startswith('<span class="p">(') or nxt.startswith('<span class="o">&lt;'):
            return f'<span class="nf">{m.group(1)}</span>'
        return f'<span class="nc">{m.group(1)}</span>'

    def per_block(block: re.Match) -> str:
        return _TYPE_RE.sub(repl, block.group(0))

    body = re.sub(r'<code class="language-csharp">.*?</code>', per_block, body, flags=re.S)
    # links between pages are written as "page.md" / "page.md#anchor" in the sources
    return re.sub(r'href="([a-z0-9-]+)\.md(#[^"]*)?"', lambda m: f'href="{m.group(1)}.html{m.group(2) or ""}"', body)


def strip_tags(s: str) -> str:
    s = re.sub(r"<(script|style|svg)[^>]*>.*?</\1>", " ", s, flags=re.S)   # diagrams are not indexed
    s = re.sub(r'<a class="headerlink"[^>]*>.*?</a>', "", s)
    s = re.sub(r"<(br|/p|/li|/td|/th|/tr|/h[1-6]|/pre|/div|/dt|/dd|/summary)\b[^>]*>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)   # inline tags (code highlighting spans) join without spaces
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


SECTION_TEXT_LIMIT = 4000   # characters of text kept per section in the search index


def search_entry(slug: str, title: str, section: str, body: str) -> dict:
    """Index entry for one page: the text before the first heading, then one record per h2/h3 section."""
    parts = re.split(r'(<h[23] id="[^"]+">.*?</h[23]>)', body, flags=re.S)
    intro = strip_tags(parts[0])[:SECTION_TEXT_LIMIT]
    sections = []
    for i in range(1, len(parts), 2):
        m = re.match(r'<h[23] id="([^"]+)">(.*?)</h[23]>', parts[i], flags=re.S)
        text = strip_tags(parts[i + 1]) if i + 1 < len(parts) else ""
        sections.append({"t": strip_tags(m.group(2)), "id": m.group(1), "x": text[:SECTION_TEXT_LIMIT]})
    return {"u": f"{slug}.html", "t": title, "s": section, "x": intro, "h": sections}


def head(title: str, description: str, prefix: str, canonical: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{canonical}">
<meta name="theme-color" content="#0b1220">
<link rel="canonical" href="{canonical}">
<link rel="icon" href="{prefix}assets/img/logo.svg" type="image/svg+xml">
<link rel="stylesheet" href="{prefix}assets/css/site.css">
<script>(function(){{try{{var t=localStorage.getItem('xfsnet-theme');if(!t)t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';document.documentElement.dataset.theme=t;}}catch(e){{}}}})();</script>
</head>
"""


def topbar(prefix: str, active: str, with_menu: bool) -> str:
    def link(href: str, label: str, key: str) -> str:
        cls = ' class="active"' if key == active else ""
        return f'<a href="{prefix}{href}"{cls}>{label}</a>'

    github = (f'<a class="icon-btn" href="{REPO_URL}" aria-label="GitHub repository" target="_blank" rel="noopener">{ICONS["github"]}</a>'
              if REPO_URL else f'<a class="icon-btn" aria-label="GitHub repository (coming soon)" title="Source code coming soon">{ICONS["github"]}</a>')
    menu = (f'<button class="icon-btn menu-btn" id="menu-btn" aria-label="Open navigation">{ICONS["menu"]}</button>'
            if with_menu else "")
    return f"""<header class="topbar">
  <div class="topbar-inner">
    {menu}
    <a class="brand" href="{prefix}index.html">{LOGO.format(p=prefix)}<span>Xfs<b>Net</b></span></a>
    <nav class="topnav">
      {link("introduction.html", "Docs", "docs")}
      {link("devices.html", "Devices", "devices")}
      {link("emv.html", "EMV", "emv")}
      {link("test-tool.html", "Test Tool", "tools")}
    </nav>
    <div class="topbar-actions">
      <button class="search-btn" id="search-btn" aria-label="Search">{ICONS["search"]}<span>Search docs…</span><kbd>Ctrl K</kbd></button>
      {github}
      <button class="icon-btn" id="theme-btn" aria-label="Toggle dark mode"><span class="sun">{ICONS["sun"]}</span><span class="moon">{ICONS["moon"]}</span></button>
    </div>
  </div>
</header>
"""


def search_modal() -> str:
    return f"""<div class="search-modal" id="search-modal" hidden>
  <div class="search-backdrop" data-close></div>
  <div class="search-panel" role="dialog" aria-label="Search documentation">
    <div class="search-input">{ICONS["search"]}<input id="search-input" type="search" placeholder="Search the documentation…" autocomplete="off" spellcheck="false"><kbd data-close>Esc</kbd></div>
    <ul class="search-results" id="search-results"></ul>
  </div>
</div>
"""


def sidebar(current: str) -> str:
    out = ['<aside class="sidebar" id="sidebar"><nav>']
    for sec, items in NAV:
        out.append(f'<div class="nav-group"><div class="nav-title">{sec}</div><ul>')
        for slug, label in items:
            cls = ' class="active"' if slug == current else ""
            out.append(f'<li><a href="{slug}.html"{cls}>{html.escape(label)}</a></li>')
        out.append("</ul></div>")
    out.append("</nav></aside>")
    return "".join(out)


def toc_html(tokens: list[dict]) -> str:
    if not tokens:
        return ""
    items = []
    for t in tokens:  # h2 level
        sub = "".join(f'<li class="l3"><a href="#{c["id"]}">{c["name"]}</a></li>' for c in t.get("children", []))
        items.append(f'<li><a href="#{t["id"]}">{t["name"]}</a></li>{sub}')
    return f'<div class="toc-inner"><div class="toc-title">On this page</div><ul id="toc-list">{"".join(items)}</ul></div>'


def footer(prefix: str) -> str:
    return f"""<footer class="site-footer">
  <div>XfsNet — a .NET native CEN/XFS library. Not affiliated with CEN or any ATM vendor.</div>
  <div>{f'<a href="{REPO_URL}" target="_blank" rel="noopener">GitHub</a> · ' if REPO_URL else ''}<a href="{prefix}introduction.html">Documentation</a> · <a href="{prefix}notes.html">Roadmap &amp; Notes</a> · <a href="mailto:{CONTACT_EMAIL}">Contact</a></div>
</footer>"""


def scripts(prefix: str) -> str:
    return f'<script src="{prefix}assets/search-index.js"></script>\n<script src="{prefix}assets/js/site.js"></script>\n'


# --------------------------------------------------------------------------- pages

def build_doc(idx: int, search: list) -> None:
    sec, slug, label = FLAT[idx]
    meta, text = read_page(slug)
    md = markdown.Markdown(extensions=MD_EXTENSIONS, extension_configs=MD_CONFIG)
    body = enhance_csharp(md.convert(text))
    title = meta.get("title", label)
    desc = meta.get("description", f"{title} — XfsNet documentation")

    prev_html = next_html = ""
    if idx > 0:
        ps, pslug, plabel = FLAT[idx - 1]
        prev_html = f'<a class="pager prev" href="{pslug}.html"><span>Previous</span><b>{html.escape(plabel)}</b></a>'
    if idx < len(FLAT) - 1:
        ns, nslug, nlabel = FLAT[idx + 1]
        next_html = f'<a class="pager next" href="{nslug}.html"><span>Next</span><b>{html.escape(nlabel)}</b></a>'
    edit = (f'<a class="edit-link" href="{DOCS_EDIT_URL}{slug}.md" target="_blank" rel="noopener">Edit this page</a>'
            if DOCS_EDIT_URL else "")

    active = {"Devices": "devices", "Tools": "tools", "EMV": "emv"}.get(sec, "docs")
    page = (head(f"{title} | {SITE_NAME}", desc, "", f"{SITE_URL}/{slug}.html")
            + '<body class="doc-page">\n'
            + topbar("", active, True)
            + '<div class="layout">\n'
            + sidebar(slug)
            + '<main class="content" id="content"><article class="doc">\n'
            + f'<div class="eyebrow">{html.escape(sec)}</div>\n<h1>{html.escape(title)}</h1>\n'
            + (f'<p class="lead">{html.escape(meta["lead"])}</p>\n' if "lead" in meta else "")
            + body
            + f'\n<div class="doc-footer">{edit}</div><nav class="pagers">{prev_html}{next_html}</nav>\n'
            + "</article>" + footer("") + "</main>\n"
            + f'<aside class="toc" id="toc">{toc_html(md.toc_tokens[0].get("children", []) if md.toc_tokens and md.toc_tokens[0]["level"] == 1 else md.toc_tokens)}</aside>\n'
            + "</div>\n<div class=\"sidebar-backdrop\" id=\"sidebar-backdrop\"></div>\n"
            + search_modal() + scripts("") + "</body>\n</html>\n")
    (ROOT / f"{slug}.html").write_text(page, encoding="utf-8")

    search.append(search_entry(slug, title, sec, body))


def build_index() -> None:
    meta, text = read_page("index")
    md = markdown.Markdown(extensions=MD_EXTENSIONS, extension_configs=MD_CONFIG)
    body = enhance_csharp(md.convert(text))
    page = (head(f"{SITE_NAME} — CEN/XFS for .NET", meta.get("description", ""), "", f"{SITE_URL}/")
            + '<body class="home-page">\n' + topbar("", "", False)
            + f'<main class="home">{body}</main>\n' + footer("") + search_modal() + scripts("") + "</body>\n</html>\n")
    (ROOT / "index.html").write_text(page, encoding="utf-8")


def build_404() -> None:
    # 404.html may be served for any nested path, so it uses absolute (/) asset links.
    p = "/"
    page = (head(f"Page not found | {SITE_NAME}", "Page not found", p, f"{SITE_URL}/404.html")
            + '<body class="home-page">\n' + topbar(p, "", False)
            + f'<main class="home"><section class="notfound"><div class="code404">404</div><h1>Page not found</h1>'
              f'<p>The page you are looking for does not exist or has moved.</p>'
              f'<p><a class="btn primary" href="{p}index.html">Home</a> <a class="btn" href="{p}introduction.html">Documentation</a></p></section></main>\n'
            + footer(p) + search_modal() + scripts(p) + "</body>\n</html>\n")
    (ROOT / "404.html").write_text(page, encoding="utf-8")



def main() -> int:
    missing = [slug for _, slug, _ in FLAT if not (PAGES / f"{slug}.md").exists()]
    if missing:
        print("Missing pages:", ", ".join(missing))
        return 1
    search: list = []
    for i in range(len(FLAT)):
        build_doc(i, search)
    build_index()
    build_404()
    (ROOT / "assets" / "search-index.js").write_text(
        "window.XFSNET_SEARCH=" + json.dumps(search, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"Built {len(FLAT) + 2} pages into {ROOT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
