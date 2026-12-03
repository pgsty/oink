#!/usr/bin/env python3
"""Check site links and native version isolation. By default build the
three-version fixture and small single-version sites that hold one hazard
each: addresses that two pages claim, languages that publish different
editions, and Markdown published under a path of its own.

For an existing build pass --public DIR --version v4.1 [--version v3.2]
and its --base-url (including any deployment subpath). For a multihost build
select one language's publish directory and base URL at a time.
"""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.etree import ElementTree

from test_site import ROOT, run_hugo_process


FIXTURE = ROOT / "tests/versions"
VERSIONS = ("v4.2", "v4.1", "v3.2")
BASE = "https://versions.example.org/"
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class PageLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack = []
        self.links = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        menu = bool(self.stack and self.stack[-1][1]) or bool(
            {"td-version-menu", "td-nav-version-menu"}.intersection(attrs.get("class", "").split())
        )
        if tag not in VOID:
            self.stack.append((tag, menu))
        href = attrs.get("href")
        if tag == "meta" and attrs.get("http-equiv", "").lower() == "refresh":
            match = re.search(r"\burl\s*=\s*(.+)", attrs.get("content", ""), re.I)
            href = match[1].strip(" '\"") if match else None
        if href and tag in {"a", "area", "link", "meta"}:
            self.links.append((self.getpos()[0], href, attrs.get("data-td-link"), menu))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)


def scan(public: Path, versions: list[str], base: str) -> tuple[int, list[str]]:
    errors = []
    count = 0
    origin = urlsplit(base)
    pretty_pages = {file.parent.relative_to(public).as_posix() for file in public.rglob("index.html")}
    for version in versions:
        if not version or Path(version).name != version or version in {".", ".."}:
            raise ValueError(f"invalid version directory: {version!r}")
        files = sorted((public / version).rglob("*.html"))
        if not files:
            errors.append(f"{version}: no HTML pages under {public}")
        prefix = urlsplit(urljoin(base, f"{version}/")).path
        for file in files:
            count += 1
            source = file.relative_to(public).as_posix()
            current = urljoin(base, source.removesuffix("index.html"))
            parsed = PageLinks()
            parsed.feed(file.read_text(encoding="utf-8"))
            for line, href, state, menu in parsed.links:
                if menu or state in {"latest", "version", "missing"}:
                    continue
                target = urlsplit(urljoin(current, href))
                if target.scheme not in {"http", "https"} or target.netloc != origin.netloc:
                    continue
                if target.path == prefix.rstrip("/") or target.path.startswith(prefix):
                    continue
                # Shared assets have a file name. Machine page outputs and
                # pretty page URLs belong to the publishing version.
                path = Path(target.path)
                relative = target.path.removeprefix(origin.path).lstrip("/")
                if (not target.path.endswith("/") and path.suffix
                        and relative not in pretty_pages
                        and path.suffix.lower() not in {".html", ".htm", ".md"}
                        and path.name not in {"llms.txt", "llms-full.txt", "navigation.json", "index.xml"}):
                    continue
                errors.append(f"{source}:{line}: {href} leaves {prefix}")
    return count, errors


def check_fixture(public: Path, base: str, redirect: bool = True) -> None:
    def read(path):
        return (public / path).read_text(encoding="utf-8")

    def expect(condition, message):
        if not condition:
            raise ValueError(message)

    deployment = urlsplit(base).path.rstrip("/")
    latest = deployment + "/zh"
    for version in VERSIONS:
        root = "" if version == VERSIONS[0] else "/" + version
        zh = f"{deployment}{root}/zh"
        en = deployment + root
        folder = (root + "/zh").strip("/")
        source = read(f"{folder}/docs/links/index.html")
        markdown = read(f"{folder}/docs/links/index.md")
        expect(('fa-box-archive td-page-notice__icon' in source) == (version != VERSIONS[0]),
               f"{folder}: archive cascade must respect its path and version")
        for locale in (root, root + "/zh"):
            docs = public / locale.lstrip("/") / "docs"
            bundle = (docs / "llms-full.txt").read_text(encoding="utf-8")
            body = (docs / "links/index.md").read_text(encoding="utf-8").strip()
            pointer = urljoin(base, (locale + "/docs/links/index.md").lstrip("/"))
            expect(f"Source: {pointer}\n================\n\n{body}\n" in bundle,
                   f"{locale}/docs: full text must match this edition's Markdown")
        expected = {
            "local": zh + "/docs/install/", "anchor": zh + "/docs/install/?tab=hba#hba",
            "relative": zh + "/docs/install/", "self": zh + "/docs/links/#hba",
            "english": en + "/docs/install/", "chinese": zh + "/docs/install/",
            "other": deployment + "/v3.2/zh/docs/install/", "both": deployment + "/v3.2/docs/install/",
            "reversed": deployment + "/v3.2/docs/install/", "home": zh + "/",
            "static": deployment + "/favicon.svg", "relative-file": "files/report%20one.txt",
            "external": "https://example.net/",
            "fallback": latest + "/blog/", "bundle": deployment + "/docs/links/notes.txt",
            "global": deployment + "/sample.txt", "missing": "/nowhere/",
            "explicit-miss": "/v3.2/docs/vault/", "titled": zh + "/docs/install/",
            # Published routes that are not page paths, and Markdown that
            # only a list-aware reading tells apart from indented code.
            "alias": zh + "/docs/setup/", "print": zh + "/_print/docs/",
            # An alias keeps its address in the site that publishes it. The
            # version's own alias comes before a page of the default version.
            "alias-version": deployment + "/v3.2/zh/docs/setup/", "alias-latest": latest + "/docs/safe/",
            "alias-over-latest": (zh if version == "v3.2" else latest) + "/docs/next/",
            "url-relative": zh + "/docs/install/", "markdown-output": zh + "/docs/install/index.md",
            "markdown-english": en + "/docs/install/index.md",
            "markdown-version": deployment + "/v3.2/zh/docs/install/index.md",
            "nested-four": zh + "/docs/install/", "item-paragraph": zh + "/docs/install/",
            "quoted": zh + "/docs/install/", "definition": zh + "/docs/install/",
            "definition-paragraph": zh + "/docs/install/",
        }
        for label, url in expected.items():
            anchor = re.search(r'<a href="([^"]*)"([^>]*)>' + label + r'</a>', source)
            expect(anchor and anchor[1] == url, f"{folder} HTML {label}: expected {url}")
            marker = ("missing" if label in {"missing", "explicit-miss"} else
                      "latest" if label in {"fallback", "alias-latest"} and root else
                      "latest" if label == "alias-over-latest" and version == "v4.1" else
                      "version" if label in {"other", "both", "reversed", "markdown-version", "alias-version"}
                      and version != "v3.2" else "")
            expect((re.findall(r'data-td-link="([^"]*)"', anchor[2]) == ([marker] if marker else [])),
                   f"{folder} {label}: incorrect cross-version marker")
            md_url = "#hba" if label == "self" else url
            title = ' "install guide"' if label == "titled" else ""
            expect(f"[{label}]({md_url}{title})" in markdown, f"{folder} Markdown {label}: expected {md_url}")
        for label in ("inline", "double-tick", "after-escape-code", "multiline", "fenced", "tilde",
                      "list-code", "indented-code", "quote-code"):
            expect(f"[{label}](/docs/install/)" in markdown, f"{folder} rewrote code: {label}")
        expect(f'<a href="{zh}/docs/install/" title="Install">reference</a>' in source
               and f'[install-ref]: {zh}/docs/install/ "Install"' in markdown
               and "[^note]: /docs/install/" in markdown, f"{folder}: reference definition or footnote")
        # A definition is rewritten inside a quote, never inside a code span,
        # and never for a label that an image uses.
        expect(f"> [quote-ref]: {zh}/docs/install/" in markdown and "[span-reference]: /docs/install/" in markdown
               and "[picture]: /docs/install/" in markdown, f"{folder}: reference definitions outside prose")
        # Goldmark decides what is a link. The export rewrites exactly those.
        authored = (FIXTURE / "shared/docs/links/index.zh.md").read_text(encoding="utf-8")
        anchors = {label: href for href, label in re.findall(r'<a href="([^"]*)"[^>]*>([a-z][a-z0-9-]*)</a>', source)}
        exported = dict(re.findall(r'\[([a-z][a-z0-9-]*)\]\(<?([^\s)>]+)', markdown))
        for label, written in re.findall(r'\[([a-z][a-z0-9-]*)\]\(<?([^\s)>]+)', authored):
            if label == "self":
                continue
            wanted = anchors.get(label, written)
            expect(exported.get(label) == wanted,
                   f"{folder} Markdown {label}: HTML {'links to' if label in anchors else 'keeps code'} {wanted}, export has {exported.get(label)}")
        for label in ("outside", "after-span", "after-unpaired", "after-escape", "after-multiline"):
            expect(f'[{label}]({zh}/docs/install/)' in markdown, f"{folder}: link next to inline code")
        download_url = f"https://downloads.example.org/{version}/manual-{version}.zip"
        expect(f'href="{download_url}"' in source and f"[ReleaseDownload]({download_url})" in markdown,
               f"{folder}: download identity or default tag")
        for label, url in (("BadgeBlog", latest + "/blog/"), ("CardInstall", zh + "/docs/install/"),
                           ("BadgeLatest", latest + "/docs/install/"), ("CardLatest", latest + "/docs/install/")):
            expect(re.search(r'href="' + re.escape(url) + r'"[^>]*>' + label + '</a>', source),
                   f"{folder}: {label} shortcode href")
            md_label = f"**{label}**" if label.startswith("Badge") else label
            expect(f"[{md_label}]({url})" in markdown, f"{folder}: {label} shortcode Markdown")
        tags = PageLinks()
        tags.feed(source)
        menu = {a["data-td-navbar-label"]: a.get("href") for t, a in tags.tags if "data-td-navbar-label" in a}
        for name, url in (("MenuInstall", zh + "/docs/install/"), ("MenuBlogRef", latest + "/blog/"),
                          ("MenuBlogURL", latest + "/blog/")):
            expect(menu.get(name) == url, f"{folder}: {name} menu href")
        alternate = [a["href"] for t, a in tags.tags if t == "link" and "hreflang" in a]
        expect(alternate == [urljoin(base, path + "/docs/links/") for path in (en, zh)], f"{folder}: hreflang {alternate}")
        data = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', source, re.S)[1])
        actions = {a["id"]: a["options"] for a in data["actions"]}
        options = actions["switch_version"]
        expect([o["id"] for o in options if o["active"]] == [version], f"{folder}: current version")
        expect([o["url"] for o in options] == [deployment + prefix + "/zh/docs/links/" for prefix in ("", "/v4.1", "/v3.2")]
               + ["https://archive.example.org/v2.7/zh/docs/links/"], f"{folder}: version targets")
        expect([o["url"] for o in actions["switch_language"]] == [en + "/docs/links/", zh + "/docs/links/"],
               f"{folder}: language commands")
        expect(data["commands"][0]["url"] == zh + "/docs/install/", f"{folder}: configured command")
        expect([o["url"] for o in data["quickLinks"]] == [zh + "/docs/install/", latest + "/blog/"], f"{folder}: quick links")
        for lang in ("en", "zh"):
            site = root + ("/zh" if lang == "zh" else "")
            page = read((site + "/docs/install/index.html").lstrip("/"))
            index_url = re.search(r'data-td-index-src="([^"]+)"', page)[1]
            key = (version + "." if root else "") + lang
            expect(Path(index_url).name.startswith(f"offline-search-index.{key}."), f"{site}: index name {index_url}")
            index = json.loads(read(Path(index_url).name))
            titles = {doc["title"] for doc in index}
            expect(("Latest install" if not root else "Shared install") in titles, f"{site}: wrong installation page")
            expect(("Latest vault" in titles) == (not root), f"{site}: search leaked vault")
            expect(all(doc["ref"].startswith(deployment + site + "/") for doc in index), f"{site}: search ref")
            expect("td-page-notice--primary" in page if root else "td-page-notice--primary" not in page, f"{site}: version notice")
            expect(('fa-box-archive td-page-notice__icon' in page) == (version == "v3.2"), f"{site}: archive status")
            home = read((site + "/index.html").lstrip("/"))
            if root and redirect:
                expect(f'content="0; url={deployment}{site}/docs/"' in home, f"{site}: home redirect")
            else:
                expect('http-equiv="refresh"' not in home and f'href="{deployment}{site}/docs/install/"' in home,
                       f"{site}: landing links")
        llms = read(f"{folder}/llms.txt")
        expect(llms.count("## Site locales") == 1 and "## Site versions" in llms
               and all(f"- [{v}](" in llms for v in VERSIONS), f"{folder}: LLMS peers")
    vault = read("zh/docs/vault/index.html")
    expect(re.search(r'data-td-version-home[^>]*href="' + re.escape(deployment) + '/v4.1/zh/"', vault),
           "absent version counterpart must link to its home")
    retired = read("v3.2/zh/docs/retired/index.html")
    expect(f'href="{latest}/" data-td-link="latest"' in retired, "archived-only page needs latest home")
    expect(f'href="{latest}/docs/vault/" data-td-link="latest">Relative vault' in retired,
           "relative default-version lookup from an archived-only page")
    untranslated = read("v4.1/docs/english-only/index.html")
    data = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', untranslated, re.S)[1])
    langs = next(a["options"] for a in data["actions"] if a["id"] == "switch_language")
    expect(langs[1]["url"] == deployment + "/v4.1/zh/", "missing translation left its version")


def build_site(site: Path, temp: Path, hugo: str) -> str:
    result = run_hugo_process([hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
                               "--destination", str(site / "public"), "--cacheDir", str(temp / "cache"),
                               "--noBuildLock"], capture_output=True, text=True)
    log = result.stdout + result.stderr
    if result.returncode:
        raise ValueError(log)
    return log


def check_plain(temp: Path, hugo: str) -> None:
    """One version and one language. A published address keeps its address:
    an alias and a relative URL resolve without being replaced by another
    page, even when a slug publishes a different page there. Only a route
    written from the root names a Markdown output. A dead link names its
    page only when that page's source holds it, and nothing else."""
    site = temp / "plain"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    (site / "hugo.yaml").write_text(
        "baseURL: https://plain.example.org/\ntheme: oink\n"
        "outputs: {section: [HTML, markdown], page: [HTML, markdown]}\n"
        "params:\n  footer_center_info: '[Center](/no-center/)'\n"
        "  ui:\n    command_palette:\n      commands: [{id: bare, title: Bare, url: docs/index.md}]\n")
    (docs / "_index.md").write_text("---\ntitle: Docs\n---\n")
    (docs / "guide.md").write_text("---\ntitle: Guide\naliases: [/docs/old-guide/]\n---\n")
    # The alias of one page and the slug of another claim the same address,
    # and a slug moves a page away from the address its file name suggests.
    (docs / "claimant.md").write_text("---\ntitle: Claimant\naliases: [/docs/landing/]\n---\n")
    (docs / "owner.md").write_text("---\ntitle: Owner\nslug: landing\n---\n")
    (docs / "path.md").write_text("---\ntitle: Moved\nslug: moved\n---\n")
    (docs / "target.md").write_text("---\ntitle: Destination\nslug: path\n---\n")
    (docs / "links.md").write_text(
        "---\ntitle: Links\n---\n"
        "[alias](/docs/old-guide/) [relative](../guide/) [dead](/docs/nope/) "
        "[output](/docs/index.md) [source](index.md) [claimed](/docs/landing/) [browser](../path/)\n\n"
        "A\x00B is kept beside [sibling](guide.md).\n")
    log = build_site(site, temp, hugo)
    missing = sorted(line.split("WARN", 1)[-1].strip() for line in log.splitlines() if "unresolved site link" in line)
    if missing != ['unresolved site link "/docs/nope/" in docs/links.md', 'unresolved site link "/no-center/"']:
        raise ValueError(f"plain site: unexpected missing-link diagnostics: {missing}")
    page = (site / "public/docs/links/index.html").read_text(encoding="utf-8")
    for anchor in ('<a href="/docs/old-guide/">alias</a>', '<a href="/docs/guide/">relative</a>',
                   '<a href="/docs/nope/">dead</a>', '<a href="/docs/index.md">output</a>',
                   '<a href="/docs/">source</a>', '<a href="/docs/landing/">claimed</a>',
                   '<a href="/docs/path/">browser</a>'):
        if anchor not in page:
            raise ValueError(f"plain site: expected {anchor}")
    for address, title in (("docs/landing", "Owner"), ("docs/path", "Destination")):
        if f"<title>{title}" not in (site / "public" / address / "index.html").read_text(encoding="utf-8"):
            raise ValueError(f"plain site: {address} should publish {title}")
    commands = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', page, re.S)[1])["commands"]
    if [command["url"] for command in commands] != ["/docs/"]:
        raise ValueError(f"plain site: a configured path without a leading slash is a page: {commands}")
    exported = (site / "public/docs/links/index.md").read_text(encoding="utf-8")
    if "A\x00B is kept beside [sibling](/docs/guide/)." not in exported:
        raise ValueError("plain site: the export must rewrite the link and keep every other byte")


def check_language_peers(temp: Path, hugo: str) -> None:
    """Languages are peers even when their home pages are not translations
    of each other, as when each language publishes a different edition."""
    site = temp / "editions"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    (site / "hugo.yaml").write_text("baseURL: https://editions.example.org/\ntheme: oink\n"
                                    "defaultContentLanguage: en\n"
                                    "languages:\n  en: {weight: 1}\n  zh: {weight: 2}\n")
    (site / "content/_index.md").write_text("---\ntitle: Second edition\ntranslationKey: second\n---\n")
    (site / "content/_index.zh.md").write_text("---\ntitle: First edition\ntranslationKey: first\n---\n")
    for name in ("_index.md", "_index.zh.md"):
        (docs / name).write_text("---\ntitle: Docs\n---\n")
    (docs / "page.md").write_text("---\ntitle: Page\n---\n")
    build_site(site, temp, hugo)
    for path, target in (("docs/index.html", "/zh/docs/"), ("docs/page/index.html", "/zh/")):
        page = (site / "public" / path).read_text(encoding="utf-8")
        actions = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', page, re.S)[1])["actions"]
        languages = [option["url"] for action in actions if action["id"] == "switch_language" for option in action["options"]]
        if languages != ["/" + path.removesuffix("index.html"), target]:
            raise ValueError(f"editions {path}: language menu lost a language: {languages}")
    head = (site / "public/docs/index.html").read_text(encoding="utf-8")
    if 'hreflang="zh" href="https://editions.example.org/zh/docs/"' not in head:
        raise ValueError("editions: a translated section lost its hreflang")


def check_published_translations(temp: Path, hugo: str) -> None:
    """Cross editions and hosts using the addresses Hugo actually writes."""
    site = temp / "published"
    docs = site / "shared/docs"
    archive = site / "archive/docs"
    docs.mkdir(parents=True)
    archive.mkdir(parents=True)
    (site / "hugo.yaml").write_text(
        "theme: oink\ndefaultContentLanguage: en\ndefaultContentVersion: v2\n"
        "versions: {v2: {weight: 1}, v1: {weight: 2}}\nlanguages:\n"
        "  en: {baseURL: 'https://en.example.org/site/', weight: 1}\n"
        "  zh: {baseURL: 'https://zh.example.org/manual/', weight: 2}\n"
        "outputs: {home: [HTML, LLMS, NAVJSON], page: [HTML, markdown, print]}\n"
        "params: {offline_search: true, ui: {translation_notice: zh}}\n"
        "module:\n  mounts:\n"
        "    - {source: archive, target: content, sites: {matrix: {versions: [v1]}}}\n"
        "    - {source: shared, target: content, sites: {matrix: {versions: [v1, v2]}}}\n")
    for lang in ("en", "zh"):
        (docs / f"_index.{lang}.md").write_text("---\ntitle: Manual\noutputs: [HTML, LLMSFULL]\n---\n")
    slug = quote("指南")
    body = ("[peer](/zh/docs/指南/?q=1#anchor)\n\n"
            f"[encoded](/zh/docs/{slug}/index.md)\n\n"
            "[print](/zh/_print/docs/指南/)\n\n[relative](../guide/)\n")
    (docs / "source.en.md").write_text("---\ntitle: Topic\nslug: guide\n---\n")
    (docs / "source.zh.md").write_text("---\ntitle: 中文\nslug: 指南\nlastmod: 2024-06-01\n"
                                      "sitemap: {priority: 0, changefreq: weekly}\n---\n正文。\n")
    (docs / "reader.en.md").write_text("---\ntitle: Reader\n---\n" + body)
    (docs / "reader.zh.md").write_text("---\ntitle: 读者\nsitemap: {disable: true}\n---\n")
    for name, policy in (("link", "build: {render: link}"), ("raw", "outputs: [markdown]")):
        (docs / f"{name}.en.md").write_text("---\ntitle: English peer\n---\nText.\n")
        (docs / f"{name}.zh.md").write_text("---\ntitle: 中文页面\n---\n正文。\n")
        (archive / f"{name}.zh.md").write_text(f"---\ntitle: Old {name}\n{policy}\n---\nArchived text.\n")
    log = build_site(site, temp, hugo)
    if "unresolved site link" in log:
        raise ValueError(f"published page address reported missing:\n{log}")
    public = site / "public"
    for edition in ("", "v1/"):
        target = f"https://zh.example.org/manual/{edition}"
        docs_en = public / "en" / edition / "docs"
        html = (docs_en / "reader/index.html").read_text()
        md = (docs_en / "reader/index.md").read_text()
        for label, href in (("peer", f"{target}docs/{slug}/?q=1#anchor"),
                            ("encoded", f"{target}docs/{slug}/index.md"),
                            ("print", f"{target}_print/docs/{slug}/"),
                            ("relative", f"/site/{edition}docs/guide/")):
            if f'href="{href}">{label}</a>' not in html or f"[{label}]({href})" not in md:
                raise ValueError(f"published {edition}{label}: expected {href} in HTML and Markdown")
    for name in ("link", "raw"):
        page = (public / f"en/v1/docs/{name}/index.html").read_text()
        tags = PageLinks()
        tags.feed(page)
        alternates = [a["hreflang"] for tag, a in tags.tags if tag == "link" and "hreflang" in a]
        if alternates != ["en"] or 'td-page-meta__translation' in page:
            raise ValueError(f"{name}: an unpublished HTML peer is advertised as a translation")
        actions = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', page, re.S)[1])["actions"]
        options = next(a["options"] for a in actions if a["id"] == "switch_language")
        if options[1]["url"] != "https://zh.example.org/manual/v1/":
            raise ValueError(f"{name}: language switch should open the archived Chinese home")
        current = (public / f"zh/docs/{name}/index.html").read_text()
        if not re.search(r'data-td-version-home[^>]*href="/manual/v1/"', current):
            raise ValueError(f"{name}: version switch should open the archived Chinese home")
        if 'aria-label="版本"' not in current or '"title":"版本"' not in current:
            raise ValueError("the version controls should use the page language")
    published = public / "zh/v1"
    indexed = json.loads(next((public / "zh").glob("offline-search-index.v1.zh.*.json")).read_text())
    titles = {record["title"] for record in indexed}
    if "中文" not in titles or titles.intersection({"Old raw", "Old link"}):
        raise ValueError("reader search must list published HTML documents")
    for path in ("llms.txt", "docs/llms-full.txt", "navigation.json"):
        text = (published / path).read_text()
        if "/v1/docs/link/index.md" in text or "/v1/docs/raw/index.md" not in text:
            raise ValueError(f"{path}: expose the Markdown document only when Hugo wrote it")

    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
    zh = ElementTree.parse(published / "sitemap.xml")
    prefix = "https://zh.example.org/manual/v1/docs/"
    urls = {u.findtext("s:loc", namespaces=ns): u for u in zh.findall("s:url", ns)}
    if prefix + "link/" in urls or prefix + "reader/" in urls or prefix + "raw/index.md" not in urls:
        raise ValueError("sitemap: list published URLs and honour the page-level opt-out")
    guide = urls[prefix + slug + "/"]
    if (guide.findtext("s:priority", namespaces=ns) != "0" or guide.findtext("s:changefreq", namespaces=ns) != "weekly"
            or not guide.findtext("s:lastmod", namespaces=ns).startswith("2024-06-01")):
        raise ValueError("sitemap: preserve Hugo's priority, change frequency and last modification")
    en = ElementTree.parse(public / "en/v1/sitemap.xml")
    alternates = {tag.attrib["href"] for tag in en.findall(".//x:link", ns)}
    if prefix + slug + "/" not in alternates or any(prefix + p in alternates for p in ("link/", "raw/index.md", "reader/")):
        raise ValueError("sitemap: alternate languages must lead to published, indexable HTML")

    # The Chinese edition still has HTML articles when its home publishes only Markdown.
    (site / "archive/_index.zh.md").write_text("---\ntitle: Archive\noutputs: [markdown]\n---\n")
    build_site(site, temp, hugo)
    for rel, action_id, expected in (("en/v1/docs/raw", "switch_language", ["en"]),
                                    ("zh/docs/raw", "switch_version", ["v2"]),
                                    ("en/v1/docs/guide", "switch_language", ["en", "zh"])):
        html = (public / rel / "index.html").read_text()
        actions = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', html, re.S)[1])["actions"]
        options = next(a["options"] for a in actions if a["id"] == action_id)
        if [o["id"] for o in options] != expected:
            raise ValueError(f"{rel}: only offer {action_id} destinations with an HTML peer or home")


def check_role_editions(temp: Path, hugo: str) -> None:
    """Resolve documented pages, generated files and notices in each role's matrix."""
    site = temp / "roles"
    for layer in ("shared", "archive", "latest"):
        (site / layer / "docs").mkdir(parents=True)
    (site / "hugo.yaml").write_text("""baseURL: https://roles.example.org/manual/
theme: oink
defaultContentVersion: v2
defaultContentVersionInSubdir: true
defaultContentLanguageInSubdir: true
defaultContentRole: reader
versions: {v2: {weight: 1}, v1: {weight: 2}}
languages: {en: {weight: 1}, zh: {weight: 2}}
roles: {reader: {weight: 1}, editor: {weight: 2}}
outputs: {home: [HTML, LLMS, NAVJSON], section: [HTML, RSS], page: [HTML, markdown]}
params:
  version_menu_pagelinks: true
  versions: [{version: old, url: 'https://archive.example.org/old/'}]
module:
  mounts:
    - {source: latest, target: content, sites: {matrix: {versions: [v2], roles: [reader, editor]}}}
    - {source: archive, target: content, sites: {matrix: {versions: [v1], roles: [reader, editor]}}}
    - {source: shared, target: content, sites: {matrix: {versions: [v1, v2], roles: [reader, editor]}}}
""")
    inputs = {
        "link": "/docs/hidden/", "never": "/manual/docs/never/?q=1#here", "selected": "/en/docs/hidden/",
        "explicit": "/v1/docs/hidden/", "absent": "/docs/gone/", "relative": "../gone/",
        "raw": "/docs/raw/", "index": "/llms.txt", "feed": "/v1/docs/index.xml?q=1",
        "peer-index": "/v2/navigation.json", "static": "/favicon.svg", "alias-miss": "/v1/docs/former/",
        "unlisted": "/v1/docs/private/index.xml", "deployed-role": "/manual/editor/v2/en/navigation.json",
    }
    body = "\n\n".join(f"[{label}]({value})" for label, value in inputs.items())
    (site / "archive/docs/reader.en.md").write_text("---\ntitle: Reader\n---\n" + body)
    (site / "latest/_index.zh.md").write_text("---\ntitle: Current\noutputs: [markdown]\n---\n")
    for name, policy in (("hidden", "build: {render: link}"), ("never", "build: {render: never}"),
                         ("gone", "build: {render: link}\naliases: [/docs/former/]"), ("raw", "outputs: [markdown]")):
        (site / f"archive/docs/{name}.md").write_text(f"---\ntitle: {name}\n{policy}\n---\n")
    (site / "archive/docs/private").mkdir()
    (site / "archive/docs/private/_index.md").write_text("---\ntitle: Private\nbuild: {list: never}\n---\n")
    for name in ("hidden", "never"):
        (site / f"latest/docs/{name}.md").write_text(f"---\ntitle: Current {name}\n---\n")
    for name, status in (("archived", "version_status: archived"), ("ordinary", "")):
        (site / f"archive/docs/{name}.zh.md").write_text(f"---\ntitle: {name}\n{status}\n---\n")
    log = build_site(site, temp, hugo)
    for role in ("", "editor/"):
        edition = f"/manual/{role}v1/en/"
        latest = f"/manual/{role}v2/en/"
        expected = {
            "link": (latest + "docs/hidden/", "latest"), "never": (latest + "docs/never/?q=1#here", "latest"),
            "selected": (latest + "docs/hidden/", "latest"), "explicit": (inputs["explicit"], "missing"),
            "absent": (inputs["absent"], "missing"), "relative": (inputs["relative"], "missing"),
            "raw": (edition + "docs/raw/index.md", ""), "index": (edition + "llms.txt", ""),
            "feed": (edition + "docs/index.xml?q=1", ""), "peer-index": (latest + "navigation.json", "version"),
            "static": ("/manual/favicon.svg", ""), "alias-miss": (inputs["alias-miss"], "missing"),
            "unlisted": (edition + "docs/private/index.xml", ""),
        }
        if role:
            expected["deployed-role"] = (latest + "navigation.json", "version")
        public = site / "public"
        docs = public / role / "v1/en/docs"
        html = (docs / "reader/index.html").read_text()
        md = (docs / "reader/index.md").read_text()
        for label, (href, marker) in expected.items():
            attr = f' data-td-link="{marker}"' if marker else ""
            if f'<a href="{href}"{attr}>{label}</a>' not in html or f"[{label}]({href})" not in md:
                raise ValueError(f"{role}v1/en {label}: expected {href} ({marker}) in HTML and Markdown")
            if marker == "missing":
                if f'unresolved site link "{inputs[label]}" in docs/reader.en.md' not in log:
                    raise ValueError(f"{role}v1/en {label}: missing diagnostic")
            elif label != "static":
                target = urlsplit(href).path.removeprefix("/manual/")
                if not (public / (target + "index.html" if target.endswith("/") else target)).is_file():
                    raise ValueError(f"{href}: linked output does not exist")
        if (docs / "former/index.html").exists():
            raise ValueError(f"{role}v1/en: the unpublished alias fixture unexpectedly wrote a redirect")
        nav = (docs.parent / "navigation.json").read_text()
        if "docs/gone/" in nav or "docs/hidden/" in nav or "docs/raw/index.md" not in nav:
            raise ValueError(f"{role}v1/en: navigation must list only published documents")
        external = f'https://archive.example.org/old/{role}en/docs/reader/'
        if f'href="{external}"' not in html:
            raise ValueError(f"{role}v1/en: external archive menu should open {external}")
        for name, icon in (("archived", "fa-box-archive"), ("ordinary", "fa-code-branch")):
            page = (public / role / f"v1/zh/docs/{name}/index.html").read_text()
            banner = re.search(r'<div class="td-page-notice td-page-notice--primary"[^>]*>(.*?)</div>', page, re.S)
            if not banner or icon not in banner[1] or "v1" not in banner[1] or "<a " in banner[1]:
                raise ValueError(f"{role}v1/zh/{name}: expected the localized notice without a latest HTML link")
            if ("归档快照" if name == "archived" else "v2") not in banner[1]:
                raise ValueError(f"{role}v1/zh/{name}: wrong notice text")


def check_prefixed_output(temp: Path, hugo: str) -> None:
    """An output is named by its whole published address. With Markdown
    published under a path of its own, only that address is the output."""
    site = temp / "prefixed"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    base = "/my%20manual/" + quote("书") + "/"
    (site / "hugo.yaml").write_text(f"baseURL: https://prefixed.example.org{base}\ntheme: oink\n"
                                    "outputFormats: {markdown: {path: _raw}, alternate: {mediaType: text/html, "
                                    "path: mirror, permalinkable: true}}\n"
                                    "outputs: {home: [markdown, LLMS], section: [HTML, markdown], "
                                    "page: [HTML, markdown, alternate]}\n")
    layouts = site / "layouts"
    layouts.mkdir()
    # The same logical URL follows Hugo's current permalinkable output.
    (layouts / "page.alternate.html").write_text(
        '{{ range slice "/docs/guide/" "/en/docs/guide/" }}'
        '{{ (partial "content/site-link.html" (dict "page" $ "value" .)).href }}{{ "\\n" }}{{ end }}')
    (docs / "_index.md").write_text("---\ntitle: Docs\n---\n")
    (docs / "hidden.md").write_text("---\ntitle: Link only\nbuild: {render: link}\n---\n")
    (docs / "guide.md").write_text("---\ntitle: Guide\n---\n")
    (docs / "links.md").write_text("---\ntitle: Links\n---\n"
                                   "[published](/_raw/docs/guide/index.md) [source](/docs/guide/index.md) "
                                   "[logical](/docs/guide/) [selected](/en/docs/guide/)\n")
    build_site(site, temp, hugo)
    public = site / "public"
    html = (public / "docs/links/index.html").read_text()
    md = (public / "_raw/docs/links/index.md").read_text()
    for label, path in (("published", "_raw/docs/guide/index.md"), ("source", "docs/guide/"), ("logical", "docs/guide/"),
                        ("selected", "docs/guide/")):
        href = base + path
        anchor = re.search(rf'<a href="([^"]+)"[^>]*>{label}</a>', html)
        link = re.search(rf"\[{label}\]\(([^ )]+)\)", md)
        if not anchor or not link or any(unquote(m[1]) != unquote(href) for m in (anchor, link)):
            raise ValueError(f"prefixed site: {label} must link to {href} in both HTML and Markdown")
        if not (public / (path + "index.html" if path.endswith("/") else path)).is_file():
            raise ValueError(f"prefixed site: {label} points to an unwritten file")
    if "[Link only]" in (public / "_raw/docs/index.md").read_text():
        raise ValueError("prefixed site: the section Markdown lists an unwritten child")
    for file, label, path in (("_raw/docs/links/index.md", "llms.txt", "llms.txt"),
                              ("_raw/docs/index.md", "Guide", "docs/guide/"),
                              ("llms.txt", "Home page", "_raw/index.md")):
        match = re.search(rf"\[{re.escape(label)}\]\(([^ )]+)\)", (public / file).read_text())
        if not match or unquote(urlsplit(match[1]).path) != unquote(base + path):
            raise ValueError(f"{file}: invalid Markdown destination for {label}")
    mirror = (public / "mirror/docs/links/index.html").read_text().splitlines()
    if [unquote(line) for line in mirror] != [unquote(base + "mirror/docs/guide/")] * 2:
        raise ValueError(f"prefixed site: alternate output linked to {mirror}")


def check_multihost(public: Path, hosts: dict[str, str]) -> None:
    for lang, base in hosts.items():
        folder = public / lang / "v4.1"
        source = (folder / "docs/links/index.html").read_text()
        markdown = (folder / "docs/links/index.md").read_text()
        prefix = urlsplit(base).path + "v4.1/"
        tags = PageLinks()
        tags.feed(source)
        alternates = {a["hreflang"]: a["href"] for tag, a in tags.tags if tag == "link" and "hreflang" in a}
        expected = {code: urljoin(host, "v4.1/docs/links/") for code, host in hosts.items()}
        if alternates != expected:
            raise ValueError(f"{lang}: multihost hreflang {alternates}")
        if not any(a.get("data-td-index-src", "").startswith(urlsplit(base).path + f"offline-search-index.v4.1.{lang}.")
                   for _, a in tags.tags):
            raise ValueError(f"{lang}: multihost search index")
        if f'content="0; url={prefix}docs/"' not in (folder / "index.html").read_text():
            raise ValueError(f"{lang}: multihost redirect")
        links = {"local" if lang == "zh" else "Install": prefix + "docs/install/"}
        if lang == "zh":
            links.update(english=urljoin(hosts["en"], "v4.1/docs/install/"),
                         fallback=urljoin(urlsplit(base).path, "blog/"))
            if f'<a href="{expected["en"]}">原文</a>' not in source:
                raise ValueError("translation notice must point to the authoritative host")
        for label, href in links.items():
            if not re.search(r'href="' + re.escape(href) + r'"[^>]*>' + label + r'</a>', source) or f"[{label}]({href})" not in markdown:
                raise ValueError(f"{lang}: multihost {label} link should be {href}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, help="scan an existing publish directory")
    parser.add_argument("--base-url", default=BASE)
    parser.add_argument("--version", action="append", help="non-default version directory, repeatable")
    parser.add_argument("--hugo", default="hugo")
    args = parser.parse_args()
    base = args.base_url.rstrip("/") + "/"
    if args.public:
        versions = args.version or sorted(d.name for d in args.public.iterdir() if d.is_dir() and re.fullmatch(r"v\d[\w.-]*", d.name))
        if not versions:
            parser.error("no version directories found; specify --version")
        count, errors = scan(args.public, versions, base)
    else:
        with tempfile.TemporaryDirectory(prefix="oink-versions-") as directory:
            temp = Path(directory)
            def build(name, url=None, overlay=""):
                config = str(FIXTURE / "hugo.yaml")
                if overlay:
                    override = temp / f"{name}.yaml"
                    override.write_text(overlay)
                    config += "," + str(override)
                dest = temp / name
                cmd = [args.hugo, "--source", str(FIXTURE), "--themesDir", str(ROOT.parent),
                       "--config", config, "--destination", str(dest), "--cacheDir", str(temp / "cache"), "--noBuildLock"]
                if url:
                    cmd.extend(("--baseURL", url))
                result = run_hugo_process(cmd, capture_output=True, text=True)
                return result.returncode, result.stdout + result.stderr, dest

            errors = []
            count = 0
            for name, url, extra in (("root", base, ""), ("subpath", base + "manual/", "params:\n  version_home: ''\n")):
                status, log, public = build(name, url, extra)
                if status:
                    raise ValueError(log)
                missing = [line for line in log.splitlines() if "unresolved site link" in line]
                # A configured link is rendered on every page and reported once per
                # site, as the template the site configured.
                configured = sorted(line.split("WARN", 1)[-1].strip() for line in missing if "/tracker/" in line)
                if configured != sorted(f'unresolved site link "/tracker/?t={{title}}" in params.ui.page_context_menu.links [{version} {lang}]'
                                        for version in VERSIONS for lang in ("en", "zh")):
                    raise ValueError(f"{name}: a configured link must be reported once per site: {configured}")
                missing = [line for line in missing if "/tracker/" not in line]
                if len(missing) != 6 or any('"/nowhere/"' not in line and '"/v3.2/docs/vault/"' not in line for line in missing):
                    raise ValueError(f"{name}: unexpected missing-link diagnostics: {missing}")
                # Each names its page and the version and language that differ.
                scopes = [re.search(r" in docs/links/index\.zh\.md \[([^\]]+)\]$", line.strip()) for line in missing]
                if sorted(scope[1] for scope in scopes if scope) != sorted(f"{version} zh" for version in VERSIONS * 2):
                    raise ValueError(f"{name}: missing-link diagnostics must name their source: {missing}")
                check_fixture(public, url, redirect=not extra)
                checked, leaks = scan(public, list(VERSIONS[1:]), url)
                count += checked
                errors.extend(leaks)
            # A raw link to the default version must make the scanner fail.
            probe = public / "v4.1/escape.html"
            probe.write_text('<a href="/manual/docs/install/">escaped link</a>')
            _, leaks = scan(public, ["v4.1"], url)
            if not any("escape.html" in item for item in leaks):
                raise ValueError("raw HTML link escaped the scanner")

            status, log, public = build("invalid-home", base, "params:\n  version_home: /absent/\n")
            if status or "must name an HTML page" not in log or 'http-equiv="refresh"' in (public / "v4.1/index.html").read_text():
                raise ValueError("an unresolved version_home must warn and render the original home")

            hosts = {"en": "https://en.example.org/site/", "zh": "https://zh.example.org/manual/"}
            overlay = "languages:\n" + "".join(f"  {lang}: {{baseURL: '{host}'}}\n" for lang, host in hosts.items())
            status, log, public = build("multihost", overlay=overlay)
            if status:
                raise ValueError(log)
            check_multihost(public, hosts)
            for lang, host in hosts.items():
                checked, leaks = scan(public / lang, list(VERSIONS[1:]), host)
                count += checked
                errors.extend(leaks)

            check_plain(temp, args.hugo)
            check_language_peers(temp, args.hugo)
            check_published_translations(temp, args.hugo)
            check_role_editions(temp, args.hugo)
            check_prefixed_output(temp, args.hugo)

            # The Markdown home still locates this version and its aliases.
            status, log, public = build("no-home", base, "outputs:\n  home: [markdown, LLMS]\n")
            page = (public / "v4.1/zh/docs/links/index.html").read_text(encoding="utf-8")
            if status or '<a href="/v4.1/zh/docs/setup/">alias</a>' not in page:
                raise ValueError("an alias must keep its edition when the home publishes Markdown")

            for mode in ("ignore", "error"):
                status, log, _ = build(mode, base, f"params:\n  links: {{missing: {mode}}}\n")
                if bool(status) != (mode == "error") or ("unresolved site link" in log) != (mode == "error"):
                    raise ValueError(f"missing={mode}: unexpected build result:\n{log}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Version links passed ({count} HTML files scanned)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
