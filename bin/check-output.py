#!/usr/bin/env python3
"""Structural output checks for the theme fixture.

Over a fresh regression fixture by default, or an existing build passed
explicitly with ``--public``:
  1. HTML structure — every strict container element (div, section, nav, ul/ol, table
     parts, a, button, span, main, aside, header, footer, details, summary, figure,
     form, svg, dialog, template, headings, pre, code, blockquote) closes in order;
     void elements and elements with optional end tags are ignored.
  2. duplicate IDs — no id value appears twice on one page.
  3. runtime graph — every page references exactly one shared js/actions bundle,
     every non-print page additionally references the shared js/core shell bundle,
     optional first-party features use unique stable js/chunks/<capability> files,
     no legacy page-combination bundle or remote script appears, and the number
     of distinct capability chunks is reported.
  4. stylesheet graph — the stable Font Awesome distribution precedes the
     consumer-specific main stylesheet on every rendered page.
  5. output security — bin/check-output-security.py over the same build (the
     fixture opts into third-party embeds) plus a synthetic negative fixture that must
     be rejected.
  6. social cards — exactly one featured image reaches Open Graph, schema, and
     Twitter metadata, all three agree, twitter:card follows, and a local card
     URL names a file the build actually shipped.
  7. Markdown labels — the LLMS link and section-page heading follow the active
     language, including localized punctuation in Simplified Chinese.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from test_site import checker_fixture_public, run_hugo_process

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/site"
STRICT = {"div", "section", "article", "nav", "ul", "ol", "table", "thead", "tbody", "tfoot", "a", "button", "span",
          "main", "aside", "header", "footer", "details", "summary", "figure", "figcaption", "form", "select", "svg",
          "symbol", "template", "dialog", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "code", "blockquote", "label",
          "small", "strong", "em", "kbd", "dl", "fieldset", "legend", "picture", "video", "audio", "textarea", "script", "style", "noscript", "title"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr",
        "path", "circle", "rect", "line", "polyline", "polygon", "ellipse", "use", "stop"}


class Structure(HTMLParser):
    def __init__(self, rel: str):
        super().__init__(convert_charrefs=True)
        self.rel = rel
        self.stack: list[tuple[str, int]] = []
        self.ids: dict[str, int] = {}
        self.problems: list[str] = []
        self.chunks: list[str] = []
        self.legacy_bundles: list[str] = []
        self.cores: list[str] = []
        self.actions: list[str] = []
        self.base_stylesheets: list[str] = []
        self.action_lines: list[int] = []
        self.manifest_lines: list[int] = []
        self.remote: list[str] = []
        self.in_template = 0
        self.print_chrome: set[str] = set()
        self.theme_init = False

    def handle_starttag(self, tag: str, attrs_list) -> None:
        attrs = dict(attrs_list)
        classes = set((attrs.get("class") or "").split())
        if tag == "template":
            self.in_template += 1
        if tag == "html" and "data-td-theme-init" in attrs:
            self.theme_init = True
        if tag == "header" and "td-site-header" in classes:
            self.print_chrome.add("site header")
        if tag == "nav" and "td-site-nav" in classes:
            self.print_chrome.add("site navigation")
        if attrs.get("id") == "td-shell-search" or "data-td-shell-search-open" in attrs:
            self.print_chrome.add("search")
        if tag == "a" and any(name == "a" for name, _ in self.stack):
            self.problems.append(f"{self.rel}:{self.getpos()[0]}: nested <a> inside <a>")
        if tag in STRICT and tag not in VOID:
            self.stack.append((tag, self.getpos()[0]))
        ident = attrs.get("id")
        if ident and not self.in_template:
            self.ids[ident] = self.ids.get(ident, 0) + 1
        if tag == "script" and ident == "td-action-manifest":
            self.manifest_lines.append(self.getpos()[0])
        if tag == "script" and attrs.get("src"):
            src = attrs["src"]
            clean = src.split("?", 1)[0]
            if re.search(r"/js/actions(?:\.min\.[0-9a-f]{64})?\.js$", clean):
                self.actions.append(src)
                self.action_lines.append(self.getpos()[0])
            if re.search(r"/js/(?:core|chunks/language-core)(?:\.min\.[0-9a-f]{64})?\.js$", clean):
                self.cores.append(src)
            chunk_match = re.search(
                r"/js/chunks/([a-z0-9-]+?)(?:\.min\.[0-9a-f]{64})?\.js$",
                clean,
            )
            if chunk_match:
                self.chunks.append(chunk_match.group(1))
            if re.search(r"/js/page-[0-9a-f]{32}(?:\.min\.[0-9a-f]{64})?\.js$", clean):
                self.legacy_bundles.append(src)
            if src.startswith(("http://", "https://", "//")):
                self.remote.append(f"script {src[:60]}")
        if tag == "link" and "stylesheet" in (attrs.get("rel") or ""):
            href = attrs.get("href") or ""
            clean = href.split("?", 1)[0]
            if re.search(r"/css/(?:fontawesome|main)(?:\.min\.[0-9a-f]{64})?\.css$", clean):
                self.base_stylesheets.append(href)
            if href.startswith(("http://", "https://", "//")):
                self.remote.append(f"stylesheet {href[:60]}")

    def handle_startendtag(self, tag: str, attrs_list) -> None:
        # <foo/> — treat as open+close only for non-void tags
        attrs = dict(attrs_list)
        ident = attrs.get("id")
        if ident and not self.in_template:
            self.ids[ident] = self.ids.get(ident, 0) + 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "template" and self.in_template:
            self.in_template -= 1
        if tag not in STRICT or tag in VOID:
            return
        # pop to the matching open tag; anything skipped over was left open
        for depth in range(len(self.stack) - 1, -1, -1):
            if self.stack[depth][0] == tag:
                skipped = self.stack[depth + 1:]
                for name, line in skipped:
                    self.problems.append(f"{self.rel}:{line}: <{name}> not closed before </{tag}> (line {self.getpos()[0]})")
                del self.stack[depth:]
                return
        self.problems.append(f"{self.rel}:{self.getpos()[0]}: stray </{tag}>")

    def close_all(self) -> None:
        for name, line in self.stack:
            self.problems.append(f"{self.rel}:{line}: <{name}> never closed")


def check_html(public: Path) -> tuple[list[str], dict[str, int]]:
    errors: list[str] = []
    chunk_counts: dict[str, int] = {}
    pages = 0
    for path in sorted(public.rglob("*.html")):
        rel = path.relative_to(public).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        if "<body" not in text and "http-equiv=\"refresh\"" in text.replace("'", '"'):
            continue  # alias redirect stub
        pages += 1
        parser = Structure(rel)
        parser.feed(text)
        parser.close_all()
        errors += parser.problems[:20]
        is_print = "/_print/" in f"/{rel}"
        if is_print and parser.print_chrome:
            errors.append(f"{rel}: print output contains shell chrome: {', '.join(sorted(parser.print_chrome))}")
        if is_print and parser.theme_init:
            errors.append(f"{rel}: print output retains the interactive theme-init marker")
        for ident, n in parser.ids.items():
            if n > 1:
                errors.append(f"{rel}: duplicate id {ident!r} ({n}×)")
        if re.fullmatch(r"js/chunks/redoc-frame\.[0-9a-f]{64}\.html", rel):
            # An embedded API reader is a standalone document, not a shell.
            if parser.cores or parser.actions or parser.manifest_lines or parser.base_stylesheets:
                errors.append(f"{rel}: isolated ReDoc frame regained host chrome")
            if 'type="module"' not in text or 'name="robots" content="noindex"' not in text:
                errors.append(f"{rel}: isolated ReDoc frame lost its ESM/noindex contract")
            if len(parser.chunks) != 1 or not parser.chunks[0].startswith('redoc-frame'):
                errors.append(f"{rel}: isolated ReDoc frame must load exactly one initializer")
            for remote in parser.remote:
                errors.append(f"{rel}: remote asset {remote}")
            continue
        # Print omits the core bundle; every other page loads it exactly once.
        if len(parser.actions) != 1:
            errors.append(f"{rel}: expected exactly one actions bundle, found {len(parser.actions)}")
        if len(parser.manifest_lines) != 1:
            errors.append(f"{rel}: expected exactly one action manifest, found {len(parser.manifest_lines)}")
        elif parser.action_lines and parser.manifest_lines[0] >= parser.action_lines[0]:
            errors.append(
                f"{rel}: action manifest line {parser.manifest_lines[0]} must precede "
                f"the actions bundle at line {parser.action_lines[0]}"
            )
        expected_cores = 0 if is_print else 1
        if len(parser.cores) != expected_cores:
            errors.append(f"{rel}: expected {expected_cores} core bundle(s), found {len(parser.cores)}: {parser.cores[:3]}")
        if parser.legacy_bundles:
            errors.append(f"{rel}: legacy page-combination bundle survived: {parser.legacy_bundles[:3]}")
        if len(parser.chunks) != len(set(parser.chunks)):
            errors.append(f"{rel}: repeated runtime chunk(s): {parser.chunks}")
        stylesheet_roles = []
        for href in parser.base_stylesheets:
            match = re.search(r"/css/(fontawesome|main)(?:\.min\.[0-9a-f]{64})?\.css(?:\?.*)?$", href)
            if match:
                stylesheet_roles.append(match.group(1))
        if stylesheet_roles != ["fontawesome", "main"]:
            errors.append(
                f"{rel}: expected Font Awesome then main stylesheet, found "
                f"{stylesheet_roles}: {parser.base_stylesheets[:4]}"
            )
        for name in parser.chunks:
            chunk_counts[name] = chunk_counts.get(name, 0) + 1
        for r in parser.remote:
            errors.append(f"{rel}: remote asset {r}")
    if pages == 0:
        errors.append("no HTML pages found — build tests/site first")
    return errors, chunk_counts


def check_security(public: Path) -> list[str]:
    errors: list[str] = []
    result = subprocess.run([sys.executable, str(ROOT / "bin/check-output-security.py"), "--public", str(public), "--base-url", "https://example.org/", "--third-party"], capture_output=True, text=True)
    if result.returncode != 0:
        errors.append("check-output-security.py failed on the regression fixture:\n" + result.stdout.strip())
    bad = ROOT / "tests/fixtures/output-security/bad"
    result = subprocess.run([sys.executable, str(ROOT / "bin/check-output-security.py"), "--public", str(bad), "--base-url", "https://example.org/"], capture_output=True, text=True)
    if result.returncode == 0:
        errors.append("check-output-security.py accepted the negative fixture tests/fixtures/output-security/bad")
    else:
        for needle in ("javascript:", "inline event handler", "third-party host", "scheme data:", "protocol-relative"):
            if needle not in result.stdout:
                errors.append(f"check-output-security.py negative fixture did not report {needle!r}")
    return errors


OG_IMAGE = re.compile(r'<meta property="og:image" content="([^"]+)"')
JSON_LD_SCRIPT = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
LEGACY_MICRODATA = re.compile(r"<(?:html[^>]*\bitemscope\b|meta[^>]*\bitemprop=)", re.I)
TWITTER_CARD = re.compile(r'<meta name="twitter:card" content="([^"]+)"')
TWITTER_IMAGE = re.compile(r'<meta name="twitter:image" content="([^"]+)"')
BASE_URL = "https://example.org/"
HREFLANG = re.compile(r'<link rel="alternate" hreflang="[^"]*" href="([^"]+)">')
LANGUAGE_LINK = re.compile(r'<a class="td-language-selector__(?:trigger|item)" href="([^"]+)"')
ALLOWED_SCHEMA_TYPES = {"WebSite", "TechArticle", "BlogPosting", "ProfilePage", "CollectionPage", "WebPage"}


def json_ld_images(text: str) -> list[str]:
    images: list[str] = []
    for raw in JSON_LD_SCRIPT.findall(text):
        try:
            payload = json.loads(raw)
        except ValueError:
            continue
        graph = payload.get("@graph")
        if isinstance(graph, list) and graph and isinstance(graph[0], dict) and "image" in graph[0]:
            images.append(graph[0]["image"])
    return images


def check_social_cards(public: Path) -> list[str]:
    """The image a page shows is the image it shares.

    Hugo's opengraph, twitter_cards, and OINK's JSON-LD schema.html take their
    images from `_partials/_funcs/get-page-images.html`, which the theme
    overrides so the featured-image resolver decides for all three. Print, 404,
    ReDoc frames, and alias stubs must remain free of JSON-LD and microdata.
    """

    errors: list[str] = []
    carried = 0
    for page in sorted(public.rglob("*.html")):
        name = page.relative_to(public).as_posix()
        text = page.read_text(encoding="utf-8", errors="replace")
        if LEGACY_MICRODATA.search(text):
            errors.append(f"{name}: legacy HTML microdata (itemscope/itemprop) survived")
        is_redirect = "<body" not in text and 'http-equiv="refresh"' in text.replace("'", '"')
        is_redoc = bool(re.fullmatch(r"js/chunks/redoc-frame\.[0-9a-f]{64}\.html", name))
        is_print = "/_print/" in f"/{name}"
        is_404 = name.endswith("404.html")
        ld_blocks = JSON_LD_SCRIPT.findall(text)
        if is_redirect or is_redoc or is_print or is_404:
            if ld_blocks:
                errors.append(f"{name}: non-interactive or error document emitted JSON-LD structured data")
            expect_schema = False
        else:
            expect_schema = True
            if len(ld_blocks) != 1:
                errors.append(f"{name}: expected exactly one JSON-LD script block, found {len(ld_blocks)}")
            else:
                try:
                    payload = json.loads(ld_blocks[0])
                except ValueError as exc:
                    errors.append(f"{name}: invalid JSON-LD payload ({exc})")
                    payload = {}
                if payload:
                    if payload.get("@context") != "https://schema.org":
                        errors.append(f"{name}: unexpected JSON-LD @context {payload.get('@context')!r}")
                    graph = payload.get("@graph")
                    if not isinstance(graph, list) or not graph:
                        errors.append(f"{name}: JSON-LD @graph is missing or empty")
                    else:
                        primary = graph[0]
                        if primary.get("@type") not in ALLOWED_SCHEMA_TYPES:
                            errors.append(f"{name}: unexpected primary JSON-LD @type {primary.get('@type')!r}")
                        if not str(primary.get("url", "")).startswith(BASE_URL):
                            errors.append(f"{name}: primary JSON-LD url {primary.get('url')!r} is outside {BASE_URL}")
                        if not primary.get("inLanguage"):
                            errors.append(f"{name}: primary JSON-LD is missing inLanguage")
                        for extra in graph[1:]:
                            if extra.get("@type") != "BreadcrumbList":
                                errors.append(f"{name}: unexpected secondary JSON-LD @type {extra.get('@type')!r}")
                                continue
                            items = extra.get("itemListElement") or []
                            if len(items) < 2:
                                errors.append(f"{name}: BreadcrumbList has fewer than 2 items")
                            positions = [item.get("position") for item in items]
                            if positions != list(range(1, len(items) + 1)):
                                errors.append(f"{name}: BreadcrumbList positions {positions} are not sequential")
                            for item in items:
                                if not item.get("name") or not str(item.get("item", "")).startswith(BASE_URL):
                                    errors.append(f"{name}: invalid BreadcrumbList item {item!r}")

        images = OG_IMAGE.findall(text)
        schema = json_ld_images(text)
        card = TWITTER_CARD.search(text)
        twitter = TWITTER_IMAGE.findall(text)
        if not images:
            if schema:
                errors.append(f"{name}: JSON-LD image {schema[0]} without og:image")
            if twitter:
                errors.append(f"{name}: twitter:image {twitter[0]} without og:image")
            if card and card.group(1) != "summary":
                errors.append(f"{name}: no image but twitter:card is {card.group(1)!r}")
            continue
        carried += 1
        if len(images) != 1:
            errors.append(f"{name}: expected one representative og:image, found {len(images)}")
        if len(twitter) != 1:
            errors.append(f"{name}: expected one twitter:image, found {len(twitter)}")
        if expect_schema and schema != images:
            errors.append(f"{name}: JSON-LD images {schema} disagree with og:image {images}")
        if not twitter:
            errors.append(f"{name}: og:image {images[0]} never reached twitter:image")
        elif twitter[0] != images[0]:
            errors.append(f"{name}: twitter:image {twitter[0]} disagrees with og:image {images[0]}")
        if not card:
            errors.append(f"{name}: og:image {images[0]} without a twitter:card")
        elif card.group(1) != "summary_large_image":
            errors.append(f"{name}: og:image present but twitter:card is {card.group(1)!r}")
        for image in images:
            if not image.startswith(BASE_URL):
                errors.append(f"{name}: og:image {image} is not an absolute URL on the fixture host")
            elif not (public / image[len(BASE_URL):]).is_file():
                errors.append(f"{name}: og:image {image} names a file the build did not ship")
    if not carried:
        errors.append("no page carried og:image — the featured image never reached the social card")
    return errors


def check_language_links(public: Path) -> list[str]:
    """Switching language must not switch hosts.

    A language link is an ordinary internal link and is written relative, so a
    build served from anywhere other than its configured `baseURL` -- `public/`
    behind a local static server, a deploy preview, a LAN address -- switches
    the language in place instead of navigating to the configured domain. The
    absolute form is reserved for a site that gives a language its own
    `baseURL`, which the fixture site does not. `hreflang` alternates are the
    opposite case: they are canonical URLs and must stay absolute.
    """

    errors: list[str] = []
    switches = 0
    alternates = 0
    for page in sorted(public.rglob("*.html")):
        name = page.relative_to(public).as_posix()
        text = page.read_text(encoding="utf-8", errors="replace")
        for href in LANGUAGE_LINK.findall(text):
            switches += 1
            if not href.startswith("/"):
                errors.append(f"{name}: language link {href} is not relative to the serving host")
        for href in HREFLANG.findall(text):
            alternates += 1
            if not href.startswith(BASE_URL):
                errors.append(f"{name}: hreflang alternate {href} is not an absolute canonical URL")
    if not switches:
        errors.append("no page offered a language switch — the bilingual fixture lost its selector")
    if not alternates:
        errors.append("no page emitted an hreflang alternate")
    return errors


def check_markdown_localization(public: Path) -> list[str]:
    """Markdown-only shell labels must use the active page language."""

    errors: list[str] = []
    cases = (
        ("fixtures/callouts/index.md", "LLMS index:", "LLMS 索引："),
        ("docs/index.md", "Section pages:", "本节页面："),
        ("zh/fixtures/callouts/index.md", "LLMS 索引：", "LLMS index:"),
        ("zh/docs/index.md", "本节页面：", "Section pages:"),
    )
    for relative, expected, forbidden in cases:
        path = public / relative
        if not path.is_file():
            errors.append(f"{relative}: localized Markdown fixture output is missing")
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        if not any(line.startswith(expected) for line in lines):
            errors.append(f"{relative}: missing localized Markdown label {expected!r}")
        if any(line.startswith(forbidden) for line in lines):
            errors.append(f"{relative}: leaked Markdown label {forbidden!r} from another language")
    return errors


def check_featured_image_contract(hugo: str) -> list[str]:
    """Pin empty-list discovery, single-card metadata, and SVG resources."""

    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-output-featured-") as temp:
        site = Path(temp)

        def write(relative: str, body: str) -> None:
            path = site / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")

        write(
            "hugo.yaml",
            f"""baseURL: {BASE_URL}
title: Featured image fixture
theme: {ROOT.name}
disableKinds: [RSS, sitemap, taxonomy, term]
params:
  images: [/site-card.svg]
""",
        )
        write(
            "content/blog/_index.md",
            "---\ntitle: Blog\ntype: blog\ncascade:\n  type: blog\n---\n",
        )
        write(
            "content/blog/resource/index.md",
            "---\ntitle: Bundled raster\ndate: 2026-01-04\nimages: []\n---\n\nEmpty images still discovers the bundle.\n",
        )
        raster = site / "content/blog/resource/featured.webp"
        raster.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURE / "static/images/oink.webp", raster)
        write(
            "content/blog/vector/index.md",
            "---\ntitle: Bundled vector\ndate: 2026-01-03\nimages: [feature.svg]\n---\n\nAn SVG resource is framed without image processing.\n",
        )
        write(
            "content/blog/vector/feature.svg",
            '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="320"><rect width="640" height="320" fill="#2f6793"/></svg>\n',
        )
        write(
            "content/blog/empty.md",
            "---\ntitle: Empty configured image\ndate: 2026-01-02\nimages: []\n---\n\nNo bundle means no thumbnail.\n",
        )
        write(
            "content/blog/single.md",
            "---\ntitle: Single social image\ndate: 2026-01-01\nimages: [/first.svg, /second.svg]\n---\n\nOnly the first configured image is shared.\n",
        )
        for name, color in (("site-card", "#17385c"), ("first", "#2f6793"), ("second", "#d58b46")):
            write(
                f"static/{name}.svg",
                f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="320"><rect width="640" height="320" fill="{color}"/></svg>\n',
            )

        public = site / "public"
        result = run_hugo_process(
            [
                hugo,
                "--source",
                str(site),
                "--themesDir",
                str(ROOT.parent),
                "--destination",
                str(public),
                "--printPathWarnings",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return [f"featured-image fixture failed to build: {result.stdout}{result.stderr}"]

        expected = {
            "blog/resource/index.html": f"{BASE_URL}blog/resource/featured.webp",
            "blog/vector/index.html": f"{BASE_URL}blog/vector/feature.svg",
            "blog/empty/index.html": f"{BASE_URL}site-card.svg",
            "blog/single/index.html": f"{BASE_URL}first.svg",
        }
        for relative, image in expected.items():
            source = (public / relative).read_text(encoding="utf-8")
            actual = OG_IMAGE.findall(source)
            if actual != [image]:
                errors.append(f"{relative}: expected one og:image {image}, got {actual}")
            twitter = TWITTER_IMAGE.findall(source)
            if twitter != [image]:
                errors.append(f"{relative}: expected one twitter:image {image}, got {twitter}")
            schema = json_ld_images(source)
            if schema != [image]:
                errors.append(f"{relative}: expected one JSON-LD image {image}, got {schema}")

        listing = (public / "blog/index.html").read_text(encoding="utf-8")
        if re.search(r'/blog/resource/featured_hu_[0-9a-f]+\.webp', listing) is None:
            errors.append("blog list did not process the bundled raster discovered after images: []")
        if 'src="/blog/vector/feature.svg"' not in listing:
            errors.append("blog list did not render the non-processable SVG resource as-is")
        # The wrapper carries the published form as an attribute, so match the
        # opening tag rather than a closed one.
        posts_start = listing.find('<div class="td-blog-posts"')
        empty_link = listing.find('href="/blog/empty/"', posts_start)
        empty_start = listing.rfind('<li class="td-blog-posts-list__item">', 0, empty_link)
        empty_end = listing.find("</li>", empty_link)
        if min(empty_link, empty_start, empty_end) < 0:
            errors.append(
                "blog list is missing the empty-image fixture entry "
                f"(link={empty_link}, start={empty_start}, end={empty_end})"
            )
        elif "<img " in listing[empty_start:empty_end]:
            errors.append("images: [] without a bundle rendered the site social card as a thumbnail")
    return errors


THEME_COLOR_STYLE = re.compile(r"<style>[^<]*--td-accent[^<]*</style>")


def check_theme_color_contract(hugo: str) -> list[str]:
    """Pin the theme-color emission: exact derived palettes, no emission
    without configuration, no emission into print, and an invalid value
    dropped whole rather than repaired."""

    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-output-theme-color-") as temp:
        site = Path(temp)

        def write(relative: str, body: str) -> None:
            path = site / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")

        write(
            "hugo.yaml",
            f"""baseURL: {BASE_URL}
title: Theme color fixture
theme: {ROOT.name}
disableKinds: [RSS, sitemap, taxonomy, term]
outputs:
  section: [HTML, print]
""",
        )
        write("content/docs/_index.md", "---\ntitle: Docs\n---\n\nDefault palette.\n")
        # An explicit light/dark pair is emitted verbatim with derived hovers.
        write(
            "content/pair/_index.md",
            "---\ntitle: Pair\ncascade:\n  theme_color: '#7c3aed'\n  theme_color_dark: '#a78bfa'\n---\n\nBoth palettes written.\n",
        )
        write("content/pair/page.md", "---\ntitle: Pair page\n---\n\nInherits both.\n")
        # A light-only section derives its dark palette toward white.
        write(
            "content/solo/_index.md",
            "---\ntitle: Solo\ncascade:\n  theme_color: '#7c3aed'\n---\n\nDark derives.\n",
        )
        write(
            "content/solo/own.md",
            "---\ntitle: Own\ntheme_color: '#0f766e'\n---\n\nPage override, full derived palette.\n",
        )
        # The bare-boolean idiom: false opts a page out of the section's
        # color, inherited dark half included, without a word -- this file
        # is checked in the rendered build output.
        write(
            "content/solo/optout.md",
            "---\ntitle: Optout\ntheme_color: false\n---\n\nDeliberately plain.\n",
        )
        # A dark corporate navy: the first +32% step still reads under 4.5:1
        # on the dark canvas, so the derivation walks to +36% -- the
        # derive-to-target contract, not a fixed constant.
        write(
            "content/deep/_index.md",
            "---\ntitle: Deep\ncascade:\n  theme_color: '#1e3a8a'\n---\n\nNavy walks a step further.\n",
        )

        public = site / "public"
        command = [hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
                   "--destination", str(public), "--printPathWarnings"]
        result = run_hugo_process(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return [f"theme-color fixture failed to build: {result.stdout}{result.stderr}"]

        # A theme color drives accent GROUNDS only. The Bootstrap link family
        # is deliberately absent: prose links, external URLs and inline code
        # keep the brand palette in every section.
        light_7c = (":root,[data-bs-theme=light]{--td-accent:#7c3aed;"
                    "--td-accent-rgb:124,58,237;--td-accent-hover:#8c52ef}")
        expected = {
            "pair/page/index.html": "<style>" + light_7c
            + "[data-bs-theme=dark]{--td-accent:#a78bfa;--td-accent-rgb:167,139,250;"
              "--td-accent-hover:#baa5fb}</style>",
            "solo/index.html": "<style>" + light_7c
            + "[data-bs-theme=dark]{--td-accent:#a679f3;--td-accent-rgb:166,121,243;"
              "--td-accent-hover:#ba96f6}</style>",
            "solo/own/index.html": "<style>:root,[data-bs-theme=light]{--td-accent:#0f766e;"
            "--td-accent-rgb:15,118,110;--td-accent-hover:#2c867f}"
            "[data-bs-theme=dark]{--td-accent:#5ca29c;--td-accent-rgb:92,162,156;"
            "--td-accent-hover:#80b6b2}</style>",
            "deep/index.html": "<style>:root,[data-bs-theme=light]{--td-accent:#1e3a8a;"
            "--td-accent-rgb:30,58,138;--td-accent-hover:#395298}"
            # The hover's blue channel lands on an exact .5 and Hugo's
            # math.Round goes away from zero: 180 + round(75*0.22) = 197.
            "[data-bs-theme=dark]{--td-accent:#6f81b4;--td-accent-rgb:111,129,180;"
            "--td-accent-hover:#8f9dc5}</style>",
        }
        for relative, style in expected.items():
            source = (public / relative).read_text(encoding="utf-8")
            found = THEME_COLOR_STYLE.findall(source)
            if found != [style]:
                errors.append(f"{relative}: expected the exact theme-color style block, got {found}")
        for relative in ("docs/index.html", "solo/optout/index.html", "_print/solo/index.html"):
            if "--td-accent:#" in (public / relative).read_text(encoding="utf-8"):
                errors.append(f"{relative}: emitted theme-color tokens it must not carry")
        generic_print = (public / "_print/solo/index.html").read_text(encoding="utf-8")
        parsed_print = Structure("_print/solo/index.html")
        parsed_print.feed(generic_print)
        if parsed_print.print_chrome or parsed_print.theme_init:
            errors.append("generic print output contains shell chrome or theme initialization")

        # An invalid value warns, builds, and emits nothing -- never a
        # repaired or partial style block. A low-contrast value warns too,
        # but ships: the contrast check is advisory, not a validity gate.
        write("content/solo/bad.md",
              "---\ntitle: Bad\ntheme_color: 'url(x);}html{--x:'\n---\n\nDropped whole.\n")
        write("content/solo/loud.md",
              "---\ntitle: Loud\ntheme_color: '#ffff00'\n---\n\nWarned, kept.\n")
        # The light color is the key. A dark color alone, or one beside an
        # invalid light value, must not leak a dark-only block: the page is
        # colored in both modes or in neither, and the head block and the
        # root switcher read the same answer.
        write("content/dusk/_index.md",
              "---\ntitle: Dusk\ncascade:\n  theme_color_dark: '#a78bfa'\n---\n\nUnpaired dark.\n")
        write("content/solo/mixed.md",
              "---\ntitle: Mixed\ntheme_color: tomato\ntheme_color_dark: '#a78bfa'\n---\n\nInvalid light, valid dark.\n")
        write("content/solo/zero.md",
              "---\ntitle: Zero\ntheme_color: 0\n---\n\nA number is a mistake, said out loud.\n")
        result = run_hugo_process([hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
                                 "--destination", str(public), "--logLevel", "warn"],
                                capture_output=True, text=True, check=False)
        output = result.stdout + result.stderr
        if result.returncode != 0:
            errors.append(f"an invalid theme_color stopped the build instead of warning: {output[-400:]}")
        if "is not a #rgb or #rrggbb hex color" not in output:
            errors.append(f"an invalid theme_color did not warn with the hex shape: {output[-400:]}")
        bad = (public / "solo/bad/index.html").read_text(encoding="utf-8")
        if "url(x)" in bad:
            errors.append("an invalid theme_color leaked into the emitted output")
        # The page's own key shadows the cascade in Hugo's params merge, so
        # dropping the invalid value leaves the default palette -- no block
        # at all, never a repaired or partial one.
        if THEME_COLOR_STYLE.findall(bad):
            errors.append("an invalid page theme_color still emitted a style block")
        if "AA body text needs 4.5:1" not in output:
            errors.append(f"a low-contrast theme_color did not warn with the AA reading: {output[-400:]}")
        loud = (public / "solo/loud/index.html").read_text(encoding="utf-8")
        if "--td-accent:#ffff00" not in loud:
            errors.append("a low-contrast theme_color was dropped; the contrast warning is advisory and must ship the color")
        if 'theme_color "0"' not in output:
            errors.append(f"a numeric theme_color was swallowed instead of warned: {output[-400:]}")
        if THEME_COLOR_STYLE.findall((public / "solo/zero/index.html").read_text(encoding="utf-8")):
            errors.append("a numeric theme_color still emitted a style block")
        if "has no theme_color to pair with" not in output:
            errors.append(f"an unpaired theme_color_dark did not warn: {output[-400:]}")
        for relative, case in (("dusk/index.html", "an unpaired theme_color_dark"),
                               ("solo/mixed/index.html", "a theme_color_dark beside an invalid theme_color")):
            if THEME_COLOR_STYLE.findall((public / relative).read_text(encoding="utf-8")):
                errors.append(f"{case} leaked a dark-only style block")
    return errors


def check_config_image_policy(hugo: str) -> list[str]:
    """Configured shell images must reach the same URL policy as content."""

    errors: list[str] = []
    cases = (
        (
            "wordmark",
            {"HUGOxPARAMSxWORDMARK": "//evil.example/wordmark.svg"},
            "wordmark must not use a protocol-relative URL",
        ),
        (
            "logo-without-footer",
            {
                "HUGOxPARAMSxLOGO": "//evil.example/logo.svg",
                "HUGOxPARAMSxUIxFOOTER_STYLE": "none",
            },
            "logo must not use a protocol-relative URL",
        ),
        (
            "site-social-card",
            {"HUGOxPARAMSxIMAGES": "javascript:alert(1)"},
            "unsupported images scheme",
        ),
    )
    for name, overrides, expected in cases:
        with tempfile.TemporaryDirectory(prefix=f"oink-output-{name}-") as temp:
            environment = {**os.environ, **overrides}
            result = run_hugo_process(
                [
                    hugo,
                    "--source",
                    str(FIXTURE),
                    "--destination",
                    str(Path(temp) / "public"),
                    "--logLevel",
                    "warn",
                ],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            output = result.stdout + result.stderr
            # The URL validator warns and drops the value rather than stopping
            # the build; refusing to emit it is the protection. What must hold
            # is that the problem is named and safe output is preserved.
            if expected not in output:
                errors.append(f"configured image case {name} did not report {expected!r}: {output[-400:]}")
            if result.returncode != 0:
                errors.append(f"configured image case {name} stopped the ordinary build: {output[-400:]}")
            home = Path(temp) / "public/index.html"
            if not home.is_file():
                errors.append(f"configured image case {name} emitted no safe home output")
            if name == "site-social-card":
                metadata = home.read_text(encoding="utf-8") if home.is_file() else ""
                if OG_IMAGE.findall(metadata) or json_ld_images(metadata) or TWITTER_IMAGE.findall(metadata):
                    errors.append("an invalid site social card still reached page metadata")
    return errors


def check_featured_image_sources(hugo: str) -> list[str]:
    """Explicit same-valued images win; source-free resolved images stay usable."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-featured-sources-") as temp:
        site = Path(temp)
        def write(relative: str, body: str) -> None:
            path = site / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        write("hugo.yaml", f"""baseURL: https://example.org/
title: Featured source fixture
theme: {ROOT.name}
disableKinds: [RSS, sitemap, taxonomy, term]
cascade:
  - params:
      images: [/first.svg]
    target:
      path: /blog/site/**
""")
        write("layouts/index.html", "ok")
        write("layouts/blog/list.html", "ok")
        write("layouts/blog/single.html", '{{ (partial "featured-image-resolve.html" .).media.src }}')
        write("content/blog/_index.md", "---\ntitle: Blog\nimages: [/first.svg]\n---\n")
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>'
        write("static/first.svg", svg)
        cases = {
            "yaml": '---\ntitle: YAML\nimages: [/first.svg]\n---\nBody\n',
            "toml": '+++\ntitle = "TOML"\n[params]\nimages = ["/first.svg"]\n+++\nBody\n',
            "json": '{"title":"JSON","params":{"images":["/first.svg"]}}\nBody\n',
            "empty": '---\ntitle: Empty\nimages: []\n---\nBody\n',
            "bom": '\ufeff---\ntitle: BOM\nparams:\n  images: [/first.svg]\n---\nBody\n',
            "inherited": '---\ntitle: Inherited\n---\nBody\n',
            "same": '---\ntitle: Same inherited and authored\nimages: [/first.svg]\n---\nBody\n',
            "site/inherited": '---\ntitle: Site inherited\n---\nBody\n',
        }
        write("content/blog/group/_index.md", "---\ntitle: Group\ncascade:\n  - params:\n      images: [/first.svg]\n    target:\n      kind: page\n---\n")
        expected = {}
        for name, source in cases.items():
            path = f"blog/group/{name}" if name in ("inherited", "same") else f"blog/{name}"
            write(f"content/{path}/index.md", source)
            write(f"content/{path}/featured.svg", svg)
            expected[path] = f"/{path}/featured.svg" if name in ("empty", "inherited", "site/inherited") else "/first.svg"
        write("content/blog/_content.gotmpl", """{{ .AddPage (dict "path" "adapter" "title" "Adapter" "params" (dict "images" (slice "/first.svg"))) }}
{{ .AddResource (dict "path" "adapter/featured.svg" "content" (dict "mediaType" "image/svg+xml" "value" `<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>`)) }}""")
        expected["blog/adapter"] = "/first.svg"
        result = run_hugo_process([hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
                                   "--destination", str(site / "public")],
                                  cwd=ROOT, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return [f"featured source fixture failed: {result.stdout}{result.stderr}"]
        for path, source in expected.items():
            actual = (site / "public" / path / "index.html").read_text().strip()
            if actual != source:
                errors.append(f"{path}: expected featured source {source}, got {actual}")
    return errors


def check_seo_boundaries(hugo: str) -> list[str]:
    """Pin pagination, x-default, noindex single-source-of-truth, and JSON-LD escaping."""
    errors: list[str] = []
    canonical = re.compile(r'<link rel="canonical" href="([^"]+)">')
    alternate = re.compile(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">')
    robots_re = re.compile(r'<meta name="robots" content="([^"]+)">')
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}

    with tempfile.TemporaryDirectory(prefix="oink-seo-boundaries-") as temp:
        site = Path(temp)
        def write(relative: str, body: str) -> None:
            path = site / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        write("hugo.yaml", f"""baseURL: https://example.org/manual/
title: SEO boundaries
theme: {ROOT.name}
defaultContentLanguage: en
outputs:
  home: [HTML, LLMS]
  section: [HTML, RSS, print, markdown]
  page: [HTML, print, markdown]
languages:
  en:
    weight: 1
    locale: en-US
  zh:
    weight: 2
    locale: zh-CN
params:
  ui:
    blog_index_size: 1
""")
        for mode, toggle in (("list", False), ("cards", False), ("table", False), ("table-toggle", True)):
            fm = f"title: {mode}\ntype: blog\nblog_index: {mode.split('-')[0]}\nblog_index_toggle: {str(toggle).lower()}\n"
            for suffix in ("", ".zh"):
                write(f"content/{mode}/_index{suffix}.md", f"---\n{fm}---\n")
                for num in (1, 2):
                    write(f"content/{mode}/post-{num}{suffix}.md",
                          f"---\ntitle: Post {num}\ndate: 2026-01-0{num}\n---\nContent.\n")
        write("content/list/untranslated.md", "---\ntitle: No translation\ndate: 2026-01-03\n---\nEnglish only.\n")
        write("content/docs/_index.md", "---\ntitle: Docs\ntype: docs\ncascade:\n  type: docs\n---\n")
        write("content/docs/_index.zh.md", "---\ntitle: 文档\ntype: docs\ncascade:\n  type: docs\n---\n")
        for suffix in ("", ".zh"):
            write(f"content/docs/quiet{suffix}.md", "---\ntitle: Quiet\nlanguage_suggest: false\n---\n")
        write("content/docs/half-hidden.md", "---\ntitle: Public English\n---\nIndexed in English.\n")
        write("content/docs/half-hidden.zh.md", "---\ntitle: 隐藏中文\nnoindex: true\n---\nExcluded in Chinese.\n")
        write("content/docs/escape.md",
              "---\ntitle: 'Quote </script> & <T>'\n"
              "description: 'Safe `> [!NOTE]` & \"quoted\" text'\n"
              "author: [Alice, Bob]\n---\nBody.\n")
        write("content/docs/landing-child.md", "---\ntitle: Nested Landing\nlayout: landing\n---\nLanding body.\n")
        write("content/private/_index.md", "---\ntitle: Private\ntype: docs\ncascade:\n  type: docs\n  noindex: true\n---\n")
        write("content/private/secret.md", "---\ntitle: Secret\n---\nCascaded noindex.\n")
        write("content/private/public-note.md", "---\ntitle: Public Note\nnoindex: false\n---\nExplicit opt-in.\n")
        write("content/docs/bad-flag.md", "---\ntitle: Bad Flag\nnoindex: maybe\n---\nInvalid boolean.\n")

        result = run_hugo_process([hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
                                   "--destination", str(site / "public"), "--logLevel", "warn"],
                                  cwd=ROOT, capture_output=True, text=True, check=False)
        log = result.stdout + result.stderr
        if result.returncode != 0:
            return [f"SEO boundary fixture failed: {log}"]
        if 'params.ui.noindex must be true or false; got "maybe"' not in log or "/docs/bad-flag" not in log:
            errors.append(f"invalid front matter noindex did not warn with the page path: {log[-400:]}")
        public = site / "public"
        for prefix in ("", "zh/"):
            for mode in ("list", "cards", "table-toggle"):
                relative = f"{prefix}{mode}/page/2/"
                html = (public / relative / "index.html").read_text()
                expected = f"https://example.org/manual/{relative}"
                if canonical.findall(html) != [expected]:
                    errors.append(f"{relative}: canonical is not this paginator URL")
                if alternate.findall(html):
                    errors.append(f"{relative}: pagination guessed translation boundaries")
            if (public / prefix / "table/page/2/index.html").exists():
                errors.append("standalone table acquired pagination from the SEO head")
        lone = (public / "list/untranslated/index.html").read_text()
        if alternate.findall(lone) != [("en-US", "https://example.org/manual/list/untranslated/")]:
            errors.append(f"untranslated page emitted unexpected alternates: {alternate.findall(lone)}")
        if 'href="/manual/zh/"' not in lone:
            errors.append("untranslated page lost the language switcher's home fallback")

        marker = '<template data-td-language-suggest='
        if marker in lone:
            errors.append("language suggestion used the language-home fallback")
        for prefix in ("", "zh/"):
            for path in ("docs/quiet/index.html", "list/page/2/index.html", "list/post-1/index.md", "list/index.xml"):
                if marker in (public / prefix / path).read_text():
                    errors.append(f"{prefix}{path}: language suggestion crossed its output boundary")
        if marker not in (public / "docs/half-hidden/index.html").read_text():
            errors.append("readable noindex translation was omitted from language suggestions")
        for file in public.rglob("*.html"):
            if "_print" in file.parts and marker in file.read_text():
                errors.append(f"{file.relative_to(public)}: language suggestion leaked into Print")

        expected_alternates = {
            ("en-US", "https://example.org/manual/list/post-1/"),
            ("zh-CN", "https://example.org/manual/zh/list/post-1/"),
            ("x-default", "https://example.org/manual/list/post-1/"),
        }
        for rel in ("list/post-1/index.html", "zh/list/post-1/index.html"):
            if set(alternate.findall((public / rel).read_text())) != expected_alternates:
                errors.append(f"{rel}: translated pages lost reciprocal hreflang + x-default")

        en_sitemap = ElementTree.parse(public / "en/sitemap.xml")
        zh_sitemap = ElementTree.parse(public / "zh/sitemap.xml")
        en_urls = {u.findtext("s:loc", namespaces=ns): u for u in en_sitemap.findall("s:url", ns)}
        zh_urls = {u.findtext("s:loc", namespaces=ns): u for u in zh_sitemap.findall("s:url", ns)}
        post_node = en_urls.get("https://example.org/manual/list/post-1/")
        if post_node is None:
            errors.append("en/sitemap.xml omitted list/post-1/")
        else:
            xhtml_links = {(link.attrib["hreflang"], link.attrib["href"]) for link in post_node.findall("x:link", ns)}
            if xhtml_links != expected_alternates:
                errors.append(f"en/sitemap.xml xhtml:link alternates drifted: {xhtml_links}")

        # Single source of truth for page/cascade noindex across robots, sitemap, and hreflang:
        zh_hidden = (public / "zh/docs/half-hidden/index.html").read_text()
        en_visible = (public / "docs/half-hidden/index.html").read_text()
        if robots_re.findall(zh_hidden) != ["noindex, follow"]:
            errors.append(f"zh/docs/half-hidden: expected noindex, follow, got {robots_re.findall(zh_hidden)}")
        if alternate.findall(zh_hidden):
            errors.append(f"zh/docs/half-hidden: noindex page emitted hreflang {alternate.findall(zh_hidden)}")
        if "https://example.org/manual/zh/docs/half-hidden/" in zh_urls:
            errors.append("zh/sitemap.xml included a noindex page")
        if alternate.findall(en_visible) != [("en-US", "https://example.org/manual/docs/half-hidden/")]:
            errors.append(f"docs/half-hidden: linked to a noindex translation in hreflang: {alternate.findall(en_visible)}")
        if 'href="/manual/zh/docs/half-hidden/"' not in en_visible:
            errors.append("docs/half-hidden: reader language switcher lost the published Chinese page")
        half_node = en_urls.get("https://example.org/manual/docs/half-hidden/")
        if half_node is None or half_node.findall("x:link", ns):
            errors.append("en/sitemap.xml either omitted docs/half-hidden or linked its noindex Chinese peer")

        secret_html = (public / "private/secret/index.html").read_text()
        optin_html = (public / "private/public-note/index.html").read_text()
        bad_html = (public / "docs/bad-flag/index.html").read_text()
        if robots_re.findall(secret_html) != ["noindex, follow"] or "https://example.org/manual/private/secret/" in en_urls:
            errors.append("cascaded noindex did not exclude private/secret from robots and sitemap")
        if robots_re.findall(optin_html) != ["index, follow"] or "https://example.org/manual/private/public-note/" not in en_urls:
            errors.append("front matter noindex: false did not opt private/public-note back into indexing")
        if robots_re.findall(bad_html) != ["index, follow"]:
            errors.append("invalid noindex did not fall back to index, follow")
        if robots_re.findall((public / "404.html").read_text()) != ["noindex, nofollow"]:
            errors.append("404.html did not emit noindex, nofollow")
        if canonical.findall((public / "404.html").read_text()):
            errors.append("404.html emitted a canonical URL")

        # JSON-LD script-breakout escaping and non-interactive output isolation:
        escape_html = (public / "docs/escape/index.html").read_text()
        raw_ld = JSON_LD_SCRIPT.findall(escape_html)
        if len(raw_ld) != 1 or "</script" in raw_ld[0]:
            errors.append("docs/escape: JSON-LD failed to escape </script breakout sequence")
        else:
            parsed_ld = json.loads(raw_ld[0])
            article = parsed_ld["@graph"][0]
            crumbs = parsed_ld["@graph"][1]
            if (article.get("@type") != "TechArticle"
                    or article.get("headline") != "Quote </script> & <T>"
                    or article.get("description") != 'Safe `> [!NOTE]` & "quoted" text'
                    or article.get("author") != [{"@type": "Person", "name": "Alice"}, {"@type": "Person", "name": "Bob"}]):
                errors.append(f"docs/escape: JSON-LD distorted escaped text or author list: {article}")
            if crumbs.get("@type") != "BreadcrumbList" or len(crumbs.get("itemListElement", [])) != 2:
                errors.append(f"docs/escape: missing 2-item BreadcrumbList: {crumbs}")
        landing_ld = JSON_LD_SCRIPT.findall((public / "docs/landing-child/index.html").read_text())
        if len(landing_ld) != 1 or json.loads(landing_ld[0]).get("@graph", [{}])[0].get("@type") != "WebPage" or len(json.loads(landing_ld[0]).get("@graph", [])) != 1:
            errors.append(f"docs/landing-child: layout: landing emitted unexpected @graph or invisible BreadcrumbList: {landing_ld}")
        for non_interactive in ("_print/docs/escape/index.html", "docs/escape/index.md", "docs/index.xml", "llms.txt"):
            if "application/ld+json" in (public / non_interactive).read_text():
                errors.append(f"{non_interactive}: non-interactive output polluted by JSON-LD")

    # Subdir default language & missing-default-language fallback for x-default:
    with tempfile.TemporaryDirectory(prefix="oink-seo-subdir-") as temp:
        site = Path(temp)
        def write(relative: str, body: str) -> None:
            path = site / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        write("hugo.yaml", f"""baseURL: https://example.org/manual/
title: Subdir SEO
theme: {ROOT.name}
defaultContentLanguage: en
defaultContentLanguageInSubdir: true
params:
  ui:
    language_suggest: false
languages:
  en: {{weight: 1, locale: en-US}}
  fr: {{weight: 2, locale: fr-FR}}
  de: {{weight: 3, locale: de-DE}}
""")
        for lang in ("en", "fr", "de"):
            write(f"content/docs/_index.{lang}.md", "---\ntitle: Docs\n---\n")
            write(f"content/docs/all.{lang}.md", "---\ntitle: All\nlanguage_suggest: true\n---\n")
        for lang in ("fr", "de"):
            write(f"content/docs/eu-only.{lang}.md", "---\ntitle: EU Only\n---\n")
        result = run_hugo_process([hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
                                   "--destination", str(site / "public")],
                                  cwd=ROOT, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return [f"Subdir SEO fixture failed: {result.stdout}{result.stderr}"]
        public = site / "public"
        for lang in ("en", "fr", "de"):
            html = (public / f"{lang}/docs/all/index.html").read_text()
            if 'data-td-language-suggest=' in html or 'js/chunks/language-core' in html:
                errors.append(f"{lang}/docs/all: page setting overrode the site-wide language suggestion opt-out")
            alts = dict(alternate.findall(html))
            if alts.get("x-default") != "https://example.org/manual/en/docs/all/":
                errors.append(f"{lang}/docs/all: x-default under defaultContentLanguageInSubdir was {alts.get('x-default')!r}")
        for lang in ("fr", "de"):
            alts = dict(alternate.findall((public / f"{lang}/docs/eu-only/index.html").read_text()))
            if alts.get("x-default") != "https://example.org/manual/fr/docs/eu-only/" or "en-US" in alts:
                errors.append(f"{lang}/docs/eu-only: missing-default-language x-default fallback failed: {alts}")
    return errors


def self_test() -> list[str]:
    """The structure parser must catch what it claims to catch."""
    errors: list[str] = []
    bad = Structure("self-test.html")
    bad.feed('<div id="a"><section><span id="a">x</div><a href="/a"><a href="/b">nested</a></a><p>optional end tags are fine<script src="https://cdn.example.net/x.js"></script>')
    bad.close_all()
    text = " ".join(bad.problems) + " " + " ".join(bad.remote)
    if "<section> not closed" not in text and "<span> not closed" not in text:
        errors.append("self-test: unclosed elements were not reported")
    if "nested <a> inside <a>" not in text:
        errors.append("self-test: nested <a> was not reported")
    if bad.ids.get("a") != 2:
        errors.append("self-test: duplicate ids were not counted")
    if not bad.remote:
        errors.append("self-test: remote script was not reported")
    return errors


def check_merge_markers(public: Path) -> list[str]:
    """No unresolved merge marker reached the rendered output.

    A conflict marker left in a template is not a template error: Hugo emits it
    as literal text, every string-presence assertion still passes, and a golden
    refreshed afterwards enshrines it. Only the product shows the damage, so
    the guard belongs here. Authored content is safe from the match -- Goldmark
    escapes `<` in prose and in fenced code -- so a raw marker at the start of a
    line in the output came from a template.
    """

    errors: list[str] = []
    # Leading whitespace is kept by Hugo, so the marker is rarely at column 0.
    # Only the two markers that carry a ref are matched: a bare `=======` is a
    # plausible line of authored ASCII art, and two of the three are enough to
    # catch any real conflict.
    pattern = re.compile(r"^[ \t]*(?:<{7}|>{7}) \S", re.M)
    for path in sorted(public.rglob("*")):
        if not path.is_file() or path.suffix not in (".html", ".xml", ".txt", ".md", ".json"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            snippet = text[match.start():match.start() + 40].splitlines()[0]
            errors.append(
                f"{path.relative_to(public).as_posix()}:{line}: "
                f"unresolved merge marker in the output ({snippet!r})")
    return errors[:20]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--public", type=Path)
    parser.add_argument("--hugo", default="hugo")
    args = parser.parse_args()
    public, result = checker_fixture_public(args.public, args.hugo)
    if result is not None and result.returncode != 0:
        print("Strict regression fixture failed to build:")
        print(result.stdout + result.stderr)
        return 1
    errors = self_test()
    html_errors, chunks = check_html(public)
    errors += html_errors
    errors += check_merge_markers(public)
    errors += check_security(public)
    errors += check_social_cards(public)
    errors += check_language_links(public)
    errors += check_seo_boundaries(args.hugo)
    errors += check_markdown_localization(public)
    errors += check_featured_image_contract(args.hugo)
    errors += check_featured_image_sources(args.hugo)
    errors += check_theme_color_contract(args.hugo)
    errors += check_config_image_policy(args.hugo)
    if errors:
        print("Output checks failed:")
        for error in errors:
            print(f"  {error}")
        return 1
    print(f"Output checks passed ({len(chunks)} stable runtime chunks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
