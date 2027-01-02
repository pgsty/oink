#!/usr/bin/env python3
"""Build and verify local-search metadata, ranking, and budgets."""

from __future__ import annotations

import gzip
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import unquote
from urllib.request import urlopen

from navigation_fixture import FIXTURE_ROOT, LANGUAGES, copy_fixture_site, run_hugo
from test_site import ROOT, run_hugo_process, theme_warnings


CONTRACT_PATH = FIXTURE_ROOT / "contract.json"
NEW_FIELDS = {"root", "section", "type", "keywords", "boost", "breadcrumb", "icon"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def index_path(output: Path, lang: str) -> Path:
    candidates = sorted(output.glob(f"offline-search-index.{lang}*.json"))
    require(
        len(candidates) == 1,
        f"expected one {lang} index, found {[path.name for path in candidates]}",
    )
    return candidates[0]


def by_suffix(documents: list[dict[str, Any]], suffix: str) -> dict[str, Any]:
    matches = [doc for doc in documents if doc.get("ref", "").endswith(suffix)]
    require(len(matches) == 1, f"expected one index entry ending in {suffix}")
    return matches[0]


def compact_payload(documents: list[dict[str, Any]]) -> bytes:
    return json.dumps(
        documents, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def validate_language(
    documents: list[dict[str, Any]],
    lang: str,
    deployment_prefix: str,
    required_fields: set[str],
) -> None:
    require(documents, f"{lang} index is empty")
    other = "zh" if lang == "en" else "en"
    for doc in documents:
        ref = doc.get("ref", "")
        require(ref.startswith(deployment_prefix + lang + "/"), f"unsafe {lang} ref: {ref}")
        require(f"/{other}/" not in ref, f"{lang} index contains {other} ref: {ref}")
        require(required_fields <= set(doc), f"{ref} is missing index fields")
        require(isinstance(doc["keywords"], list), f"{ref} keywords are not an array")
        require(isinstance(doc["breadcrumb"], list), f"{ref} breadcrumb is not an array")
        require(
            isinstance(doc["boost"], (int, float)) and doc["boost"] > 0,
            f"{ref} has an invalid emitted boost",
        )

    for suffix in ("/docs/excluded-canonical/", "/docs/guides/nav-active/"):
        require(
            not any(doc["ref"].endswith(suffix) for doc in documents),
            f"{lang} index retained search_exclude fixture {suffix}",
        )

    tutorial = by_suffix(documents, "/docs/guides/tutorial/")
    advanced = by_suffix(documents, "/docs/guides/advanced/")
    reference = by_suffix(documents, "/docs/reference/")
    post = by_suffix(documents, "/blog/post/")

    expected = {
        "en": {
            "tutorial_title": "First Tutorial",
            "tutorial_keywords": ["postgresql", "pgboost"],
            "advanced_keywords": ["pgboost"],
            "reference_keywords": ["postgres"],
            "tutorial_breadcrumb": ["Docs", "Guides", "First Tutorial"],
            "reference_breadcrumb": ["Docs", "Reference"],
            "blog_breadcrumb": ["Blog", "Release Post"],
        },
        "zh": {
            "tutorial_title": "第一个教程",
            "tutorial_keywords": ["数据库别名", "增强词"],
            "advanced_keywords": ["增强词"],
            "reference_keywords": ["数据库别名"],
            "tutorial_breadcrumb": ["文档", "指南", "第一个教程"],
            "reference_breadcrumb": ["文档", "参考"],
            "blog_breadcrumb": ["博客", "发布文章"],
        },
    }[lang]

    require(tutorial["title"] == expected["tutorial_title"], f"{lang} tutorial changed")
    require(tutorial["keywords"] == expected["tutorial_keywords"], f"{lang} keyword array changed")
    require(advanced["keywords"] == expected["advanced_keywords"], f"{lang} advanced keywords changed")
    require(reference["keywords"] == expected["reference_keywords"], f"{lang} scalar keyword was not normalized")
    require(tutorial["boost"] == 1.5, f"{lang} cascade boost was not inherited")
    require(advanced["boost"] == 3, f"{lang} explicit boost did not override cascade")
    require(reference["boost"] == 1, f"{lang} invalid boost did not fall back")
    require(tutorial["breadcrumb"] == expected["tutorial_breadcrumb"], f"{lang} tutorial breadcrumb changed")
    require(reference["breadcrumb"] == expected["reference_breadcrumb"], f"{lang} reference breadcrumb changed")
    require(post["breadcrumb"] == expected["blog_breadcrumb"], f"{lang} blog breadcrumb changed")
    require(
        (tutorial["root"], tutorial["section"], tutorial["type"])
        == ("docs", "guides", "docs"),
        f"{lang} docs root/section/type fallback changed",
    )
    require(
        (post["root"], post["section"], post["type"])
        == ("blog", "blog", "blog"),
        f"{lang} blog root/section/type fallback changed",
    )
    require(tutorial["icon"] == "fa-solid fa-rocket", f"{lang} page icon fallback changed")


class Headings(HTMLParser):
    """Collect the anchors local search may open: headings and search entries."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.entries: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        value = attributes.get("id")
        if not value:
            return
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.ids.append(value)
        elif (attributes.get("data-td-search-entry") or "").strip():
            self.ids.append(value)
            self.entries[value] = " ".join(attributes["data-td-search-entry"].split())


def validate_sections(documents: list[dict[str, Any]], output: Path, prefix: str) -> None:
    for doc in documents:
        sections = doc.get("sections", [])
        if not sections:
            continue
        relative = unquote(doc["ref"][len(prefix):])
        parser = Headings()
        parser.feed((output / relative / "index.html").read_text())
        offsets = []
        for section in sections:
            require(section["id"] in parser.ids, f"invented heading anchor: {doc['ref']}#{section['id']}")
            entry = parser.entries.get(section["id"])
            require(entry is None or entry == section["title"],
                    f"search entry title changed: {doc['ref']}#{section['id']}")
            if "start" in section:
                offsets.append(section["start"])
                body = doc["body"].encode()[section["start"]:].decode()
                # A heading opens its own text; an entry may be named differently.
                require(entry is not None or body.startswith(section["title"]),
                        f"invalid UTF-8 section offset: {doc['ref']}")
        require(offsets == sorted(offsets), f"section offsets out of document order: {doc['ref']}")


def write_section_probe(site: Path) -> None:
    shortcode = site / "layouts" / "_shortcodes" / "search-headings.html"
    shortcode.parent.mkdir(parents=True, exist_ok=True)
    shortcode.write_text(
        '<h3 id="real-id" data-id="not-an-anchor" aria-label="a > b id=\'fake\'">Real  heading</h3>\n'
        "<h3 id='single-quote'>Single quote</h3>\n"
        '<script>const hidden = "<h3 id=\'phantom\'>Hidden</h3>";</script>\n'
        '<p title="<H2 ID=decoy>attribute</H2> <span id=ghost data-td-search-entry=Ghost>">Visible prose.</p>\n'
        '<!-- <h2 id=comment-heading>Hidden heading</h2> -->\n'
        '<textarea><h2 id=sample>Literal markup</h2></textarea>\n'
        '<textarea title=hint>Literal <b id=sample-entry data-td-search-entry=Label>label</b></textarea>\n'
        # Any element may name itself a search entry; it needs an id and a title.
        '<p id="custom-entry" data-td-search-entry="Custom &amp;  entry">probe_custom_text follows.</p>\n'
        '<dt DaTa-Td-SeArCh-EnTrY=WorkMem TITLE="id=other > data-td-search-entry=decoy" ID=work-mem>Working memory.</dt>\n'
        '<h2 id=storage>存储 <span id=storage-alias data-td-search-entry=StorageAlias>engine</span></h2>\n'
        '<h3 data-td-search-entry="Alias" id=runtime><span id=runtime-alias '
        'data-td-search-entry=\'Run &amp; time\'>Post</span>greSQL</h3>\n'
        '<h4 id=inline>pg<span data-td-search-entry=Catalog id=catalog>_catalog</span></h4>\n'
        '<p data-td-search-entry="No anchor">Not addressable.</p>\n'
        '<p id="untitled" data-td-search-entry="">No title.</p>\n'
        '<script>const decoy = "<p id=\'phantom-entry\' data-td-search-entry=\'Hidden\'></p>";</script>\n',
        encoding="utf-8")
    for suffix, title in (("", "Search probe"), (".zh", "搜索探针")):
        (site / "content" / "docs" / f"search-probe{suffix}.md").write_text(
            f'---\ntitle: "{title}"\noutputs: [HTML, Print, Markdown]\n---\n\n简介 😀 before headings.\n\n'
            '# 顶层标题\n\nPostgreSQL 物理备份。\n\n'
            '## Repeat\n\nshared_buffers controls cache.\n\n'
            '## Repeat\n\npg_basebackup -D /pg/data --checkpoint=fast\n\n'
            '### A & B `technical-name` {#stable-id}\n\n连接池 超时。\n\n'
            '###### 深层标题\n\nLast section.\n\n'
            '### Special & heading {id="特殊&id"}\n\n--special-option\n\n'
            '## 重复标题\n\nFirst Chinese section.\n\n'
            '## 重复标题\n\nSecond Chinese section.\n\n'
            '{{< search-headings >}}\n\n'
            '```filetree {title="Search output probe"}\n- docs/\n  - search.md # Local search\n```\n\n'
            '{{< fields >}}\n'
            '{{< field name="work_mem" type="integer" id="guc-work-mem" >}}\nBase memory for one sort.\n{{< /field >}}\n'
            '{{< field name="maintenance_work_mem" type="integer" >}}\nMemory for maintenance.\n{{< /field >}}\n'
            '{{< field name="clash" id="guc-work-mem" >}}\nAn id another field already uses.\n{{< /field >}}\n'
            '{{< /fields >}}\n', encoding="utf-8")


def write_large_page(site: Path) -> None:
    """Add one English page that pushes the index past the single-file budget."""
    paragraph = "Filler sentence for the split-index probe. " * 12
    filler = (paragraph + "\n\n") * 150
    parts = "".join(f"## Part {number}\n\n{filler}" for number in range(30))
    (site / "content" / "docs" / "search-large.md").write_text(
        '---\ntitle: "Large page"\n---\n\nIntroduction.\n\n' + parts
        + "## Last part\n\nneedle_in_last_part closes the page.\n",
        encoding="utf-8")


def validate_split(workspace: Path, budget: dict[str, int]) -> str:
    """A large index publishes page text separately; a small one stays whole."""
    site = workspace / "site-split"
    output = workspace / "public-split"
    copy_fixture_site(site, "flat", True, subpath=True)
    write_section_probe(site)
    write_large_page(site)
    run_hugo(site, output, workspace / "cache-split")
    require(not list(output.glob("offline-search-source*")),
            "the unsplit index source was published")

    index_file = index_path(output, "en")
    documents = json.loads(index_file.read_text(encoding="utf-8"))
    require(all("body" not in doc for doc in documents), "split index kept page text")
    payload = index_file.read_bytes()
    require(len(payload) <= budget["uncompressed_bytes"]
            and len(gzip.compress(payload, mtime=0)) <= budget["gzip_bytes"],
            "split navigation index exceeds the budget")
    body_files = sorted(output.glob("offline-search-body.en*.json"))
    require(len(body_files) == 1, f"expected one en body file, found {body_files}")
    entries = json.loads(body_files[0].read_text(encoding="utf-8"))
    require(isinstance(entries, list) and entries
            and all(set(entry) == {"ref", "body"} for entry in entries),
            "page-text file is not a list of ref/body entries")
    bodies = {entry["ref"]: entry["body"] for entry in entries}
    require(len(bodies) == len(entries) and set(bodies) <= {doc["ref"] for doc in documents},
            "page-text entries do not match index documents")
    merged = [dict(doc, body=bodies[doc["ref"]]) if doc["ref"] in bodies else doc
              for doc in documents]
    validate_sections(merged, output, "/preview/")
    large = by_suffix(merged, "/docs/search-large/")
    last = large["sections"][-1]
    require(last["title"] == "Last part"
            and "needle_in_last_part" in large["body"].encode()[last["start"]:].decode(),
            "section offsets no longer address the separated page text")

    html = (output / "en" / "docs" / "guides" / "tutorial" / "index.html").read_text(encoding="utf-8")
    require(f'data-td-index-src="/preview/{index_file.name}"' in html
            and f'data-td-body-src="/preview/{body_files[0].name}"' in html
            and f'data-td-body-bytes="{body_files[0].stat().st_size}"' in html
            and "data-td-t-body-load=" in html and "data-td-t-body-loading=" in html,
            "dialog does not announce the separated page text and its size")

    # The other language stays within the budget and therefore in one file.
    require(not list(output.glob("offline-search-body.zh*.json")), "a small index was split")
    chinese = json.loads(index_path(output, "zh").read_text(encoding="utf-8"))
    require(any("body" in doc for doc in chinese), "an unsplit index lost its page text")
    html = (output / "zh" / "docs" / "guides" / "tutorial" / "index.html").read_text(encoding="utf-8")
    require("data-td-body-src" not in html and "data-td-t-body-load" not in html,
            "an unsplit index announced separate page text")

    behavior = subprocess.run(
        ["node", str(ROOT / "tests" / "js" / "search-engine.test.js"),
         str(index_file), str(index_path(output, "zh"))],
        cwd=ROOT, capture_output=True, check=False, text=True)
    require(behavior.returncode == 0,
            "ranking on a split index failed:\n" + (behavior.stdout + behavior.stderr).strip())
    return (f"split/en: {len(payload)} B index + {body_files[0].stat().st_size} B page text")


def validate_overrides_and_defer(workspace: Path) -> None:
    """Verify deferred dialog wiring, custom index/metadata overrides, and fallback."""
    # 1. Consumer override of assets/json/offline-search-index.json (> 2 MiB) still splits.
    custom_site = workspace / "site-custom-index"
    custom_output = workspace / "public-custom-index"
    copy_fixture_site(custom_site, "flat", True, subpath=False)
    override_index = custom_site / "assets/json/offline-search-index.json"
    override_index.parent.mkdir(parents=True, exist_ok=True)
    override_index.write_text(
        '{{- $pad := strings.Repeat 2200000 "x" -}}\n'
        '{{- $docs := slice (dict "ref" "/en/docs/guides/tutorial/" "title" "Custom" "custom" true "language" .Site.Current.Language.Lang "body" $pad) -}}\n'
        '{{- $docs | jsonify -}}\n',
        encoding="utf-8",
    )
    log_custom = run_hugo(custom_site, custom_output, workspace / "cache-custom-index")
    require(
        "invalid search_boost" not in log_custom,
        f"overridden index template triggered stock pre-extraction warnings: {log_custom}",
    )
    require(not list(custom_output.glob("offline-search-source*")),
            "custom index override published offline-search-source")
    en_docs = json.loads(index_path(custom_output, "en").read_text(encoding="utf-8"))
    require(
        len(en_docs) == 1 and en_docs[0].get("custom") is True and "body" not in en_docs[0],
        f"custom index override did not preserve fields or split body: {en_docs}",
    )
    for lang in LANGUAGES:
        record, = json.loads(index_path(custom_output, lang).read_bytes())
        require(record["language"] == lang, f"custom index ran in the wrong site for {lang}")
    body_files = sorted(custom_output.glob("offline-search-body.en*.json"))
    require(len(body_files) == 1, f"custom index override did not publish split body: {body_files}")
    bodies = json.loads(body_files[0].read_text(encoding="utf-8"))
    require(
        len(bodies) == 1 and len(bodies[0]["body"]) == 2200000,
        "custom index override lost split body content",
    )

    # 2. Custom metadata key before "body" + layout bypassing content/render.html.
    meta_site = workspace / "site-custom-meta"
    meta_output = workspace / "public-custom-meta"
    copy_fixture_site(meta_site, "flat", True, subpath=False)
    custom_meta = meta_site / "layouts/_partials/search/metadata.html"
    custom_meta.parent.mkdir(parents=True, exist_ok=True)
    custom_meta.write_text(
        '{{- return (dict "author" "probe-author" "root" "docs" "section" "docs" "type" "docs" '
        '"currentLanguage" .Site.Current.Language.Lang "keywords" (slice) "boost" 1.0 "breadcrumb" (slice "Docs") "icon" "fa-solid fa-book") -}}\n',
        encoding="utf-8",
    )
    bypass_layout = meta_site / "layouts/docs/bypass.html"
    bypass_layout.parent.mkdir(parents=True, exist_ok=True)
    bypass_layout.write_text(
        '{{ define "main" }}<div class="bypass">{{ (.Markup "consumer-html").Render.Content }}</div>{{ end }}\n',
        encoding="utf-8",
    )
    (bypass_layout.parent / "bypass.print.html").write_text('''
        {{ .Store.Set "tdOutputFormat" "print" }}{{ .Content }}
        {{ $source := resources.Get "json/offline-search-index.json"
            | resources.ExecuteAsTemplate "search-from-print.json" . }}
        <a data-bytes="{{ len $source.Content }}" href="{{ $source.RelPermalink }}">Index</a>
        <p>Restored {{ .Store.Get "tdOutputFormat" }}</p>''', encoding="utf-8")
    tight_sc = meta_site / "layouts/_shortcodes/tight-heading.html"
    tight_sc.parent.mkdir(parents=True, exist_ok=True)
    tight_sc.write_text(
        '<p>TightBefore</p><h3 id="tight-head"><span id="tight-entry" '
        'data-td-search-entry="TightEntry">Tight</span>Body</h3>'
        '<dIv>甲😀</diV><!-- gap --><DIV><span id="block" data-td-search-entry="Block">乙</span></DIV>',
        encoding="utf-8",
    )
    (tight_sc.parent / "scope-probe.html").write_text(
        '{{ if eq hugo.Context.MarkupScope "td-search-html" }}'
        '<span data-search-caller="{{ .Page.Store.Get "tdOutputFormat" }}">scope-{{ .Page.Store.Get "tdOutputFormat" }}</span>'
        '{{ end }}', encoding="utf-8")
    (meta_site / "content/docs/bypass.md").write_text(
        '---\ntitle: "Bypass Page"\nlayout: bypass\noutputs: [HTML, Print, Markdown]\n---\n\n## Direct Heading\n\nbypass_needle_token\n\n{{< scope-probe >}} {{< tight-heading >}}\n'
        '{{< fields >}}\n{{< field name="work_mem" id="work-mem" >}}\nMemory.\n{{< /field >}}\n{{< /fields >}}\n',
        encoding="utf-8",
    )
    run_hugo(meta_site, meta_output, workspace / "cache-custom-meta")
    meta_docs = json.loads(index_path(meta_output, "en").read_text(encoding="utf-8"))
    bypass = by_suffix(meta_docs, "/docs/bypass/")
    starts = {s["id"]: s["start"] for s in bypass.get("sections", []) if "start" in s}
    bbytes = bypass.get("body", "").encode()
    require(
        bypass.get("author") == "probe-author" and bypass["currentLanguage"] == "en"
        and "bypass_needle_token" in bypass.get("body", "")
        and "direct-heading" in starts
        and "tight-head" in starts and starts["tight-head"] == starts.get("tight-entry")
        and bbytes[starts["tight-head"]:].startswith(b"TightBody")
        and b"TightBefore TightBody" in bbytes
        and "work-mem" in starts and 'id="work-mem"' in (meta_output / "en/docs/bypass/index.html").read_text()
        and "甲😀 乙".encode() in bbytes and bbytes[starts["block"]:].startswith("乙".encode()),
        f"custom metadata, tight heading offset, or bypass fallback failed: {bypass}",
    )
    print_entry = by_suffix(json.loads((meta_output / "search-from-print.json").read_bytes()), "/docs/bypass/")
    print_ids = [entry["id"] for entry in print_entry["sections"]]
    require("work-mem" in print_ids, f"search from Print lost the HTML field anchor: {print_ids}")
    require("scope-print" in print_entry["body"], "indexing from Print overwrote the caller’s page format")
    require("Restored print" in (meta_output / "en/_print/docs/bypass/index.html").read_text(),
            "search from Print leaked its HTML flag")



def write_probe(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_probe(site: Path, **config: Any) -> None:
    settings = {
        "baseURL": "https://example.org/", "theme": ROOT.name,
        "disableKinds": ["RSS", "sitemap", "taxonomy", "term", "404"],
        "params": {"offline_search": True}, **config,
    }
    write_probe(site / "hugo.json", json.dumps(settings))
    write_probe(site / "content/docs/one.md", "---\ntitle: One\n---\nFirst page.\n")


def validate_dialog_callers(workspace: Path) -> None:
    relative = workspace / "relative"
    build_probe(relative, relativeURLs=True)
    run_hugo(relative, relative / "public", workspace / "cache-relative")
    page = (relative / "public/docs/one/index.html").read_text()
    match = re.search(r'data-td-index-src="([^"]+)"', page)
    require(match and match[1].startswith("../../") and
            (relative / "public/docs/one" / match[1]).is_file(),
            "relativeURLs search index must resolve from the nested document")
    site, output = workspace / "callers", workspace / "callers-public"
    build_probe(site, languages={"en": {"weight": 1}, "zh": {"weight": 2, "params": {
        "offline_search_max_results": 37}}})
    write_probe(site / "content/docs/one.zh.md", "---\ntitle: 中文\n---\n中文正文。\n")
    write_probe(site / "layouts/_partials/consumer.html", '{{ partial "shell/search-dialog.html" . }}')
    write_probe(site / "layouts/home.html", '''
        {{ range hugo.Sites }}{{ if ne .Language.Lang $.Language.Lang }}{{ with .GetPage "/docs/one" }}
          {{ partialCached "consumer.html" . .Path $.Language.Lang }}
        {{ end }}{{ end }}{{ end }}''')
    write_probe(site / "layouts/docs/single.html", '''
        {{ $data := dict "page" . }}
        {{ with (templates.Defer (dict "data" $data)) }}{{ partial "scripts.html" .page }}{{ end }}''')
    for policy in ("local", "never"):
        write_probe(site / f"content/docs/{policy}.md",
                    f"---\ntitle: Hidden\nbuild: {{list: {policy}}}\nsearch_boost: BAD_HIDDEN\n---\nHidden.\n")
    log = run_hugo(site, output, workspace / "cache-callers")
    home = (output / "index.html").read_text()
    require('data-td-max-results="37"' in home and 'offline-search-index.zh.' in home
            and 'data-td-t-empty="No results found"' in home, "foreign Page or caller translation lost")
    one = (output / "docs/one/index.html").read_text()
    require(one.count('id="td-shell-search"') == 1 and "__hdeferred/" not in one,
            "nested consumer Defer lost the search dialog")
    require("BAD_HIDDEN" not in log and len(json.loads(index_path(output, "en").read_bytes())) == 1,
            "a locally listed or unlisted page participated in search")

    # Only home is rendered. Indexing initializes the ordinary HTML page's
    # flag, which a concurrent reader layout (e.g. featured-image-mode) owns.
    config = json.loads((site / "hugo.json").read_text())
    config.update(renderSegments=["home"], segments={"home": {"includes": [{"kind": "home"}]}})
    write_probe(site / "hugo.json", json.dumps(config))
    write_probe(site / "layouts/home.html", '''
        {{ .Store.Set "tdOutputFormat" "html" }}
        {{ if eq .Language.Lang "en" }}
          {{ $res := partial "search/index-resources.html" . }}
        {{ else }}
          {{ $res := resources.Get "json/offline-search-index.json" | resources.ExecuteAsTemplate "source-check.json" . }}
          {{ len $res.Content }}
        {{ end }}
        {{ with .Site.GetPage "/docs/one" }}<p>Reader format {{ .Store.Get "tdOutputFormat" }}</p>{{ end }}''')
    partial_output = workspace / "home-only"
    run_hugo(site, partial_output, workspace / "cache-home-only")
    require(not (partial_output / "docs/one/index.html").exists()
            and all("Reader format html" in (partial_output / name).read_text()
                    for name in ("index.html", "zh/index.html")),
            "index assembly removed an HTML worker's output-format flag")
    del config["renderSegments"]
    write_probe(site / "hugo.json", json.dumps(config))

    # Collect statistics on ordinary theme pages, with no custom dialog to seed the IDs.
    for layout in ("home.html", "docs/single.html"):
        (site / "layouts" / layout).unlink()
    config = json.loads((site / "hugo.json").read_text())
    config.update(build={"buildStats": {"enable": True}}, minify={"minifyOutput": True})
    write_probe(site / "hugo.json", json.dumps(config))
    run_hugo(site, output, workspace / "cache-stats")
    elements = json.loads((site / "hugo_stats.json").read_bytes())["htmlElements"]
    require("td-shell-search" in elements["ids"] and "td-shell-search__scope-option" in elements["classes"],
            "buildStats missed the minified search dialog")

    config["params"]["offline_search_index"] = ["bad"]
    write_probe(site / "hugo.json", json.dumps(config))
    for layout in ("home", "docs/single", "docs/list", "section"):
        write_probe(site / f"layouts/{layout}.html", '{{ partial "content/render.html" . }}')
    output = workspace / "no-dialog-public"
    log = run_hugo(site, output, workspace / "cache-no-dialog")
    require("offline_search_index" not in log and not list(output.rglob("offline-search-index*.json")),
            "a shell without a dialog evaluated index options")


def validate_exact_threshold(workspace: Path) -> None:
    site = workspace / "threshold"
    build_probe(site, params={"offline_search": True, "offline_search_index": "heading"})
    empty_bodies = {"MissingValue": None, "EmptyString": "", "Zero": 0, "False": False,
                    "EmptyArray": [], "EmptyObject": {}}
    for title, value in empty_bodies.items():
        write_probe(site / f"content/docs/{title.lower()}.md",
                    f"---\ntitle: {json.dumps(title)}\nvalue: {json.dumps(value)}\n---\nAn empty body.\n")
    write_probe(site / "layouts/_partials/search/metadata.html", '''
        {{ if ne .Title "One" }}{{ return (dict "body" .Params.value) }}{{ end }}
        {{ return (dict "alpha" (slice) "extra" (dict) "seq" 9007199254740993
             "body" (print "漢😀<&" (strings.Repeat (int (.Params.pad | default 0)) "x"))) }}''')

    def encoded(value: Any) -> bytes:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        return text.replace("<", "\\u003c").replace("&", "\\u0026").encode()

    base_size = 0
    for size in (0, 2097151, 2097152, 2097153):
        pad = max(0, size - base_size)
        write_probe(site / "content/docs/one.md", f"---\ntitle: One\npad: {pad}\n---\nFirst page.\n")
        output = workspace / f"threshold-{size}"
        run_hugo(site, output, workspace / "cache-threshold")
        payload = index_path(output, "en").read_bytes()
        documents = json.loads(payload)
        require({doc["title"] for doc in documents} == {"One", *empty_bodies}, "threshold fixture lost pages")
        bodies = {**empty_bodies, "One": "漢😀<&" + "x" * pad}
        full = [dict(doc, body=bodies[doc["title"]]) for doc in documents]
        body_files = list(output.glob("offline-search-body.en*.json"))
        if size == 0:
            base_size = len(encoded(full))
        one = by_suffix(documents, "/docs/one/")
        require(len(encoded(full)) == (size or base_size) and one["seq"] == 9007199254740993,
                "lost JSON precision or counted characters instead of serialized bytes")
        if size <= 2097152:
            require(not body_files and payload == encoded(full), f"wrong single-file output at {size}")
        else:
            require(all("body" not in doc for doc in documents) and payload == encoded(documents)
                    and len(body_files) == 1
                    and body_files[0].read_bytes() == encoded([{"ref": one["ref"], "body": bodies["One"]}]),
                    "over-budget custom metadata body did not split losslessly")


def stop_hugo(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def validate_index_reuse(workspace: Path) -> None:
    """Force eviction inside and between requests, without a large corpus or a timing threshold."""
    site = workspace / "eviction"
    output = site / "public"
    build_probe(site, build={"buildStats": {"enable": True}},
                params={"offline_search": True, "offline_search_index": "content"})
    names = ("one", "two", "three", "four")
    for name in names:
        write_probe(site / f"content/docs/{name}.md", f"---\ntitle: {name}\n---\nOriginal text.\n")
    # Exceed Hugo's 1,000-entry partial cache even when only one worker runs.
    write_probe(site / "layouts/_partials/fill.html", "{{ return true }}")
    fill = '''{{ range seq 1100 }}{{ $unused := partialCached "fill.html" . $.Path . }}{{ end }}'''
    write_probe(site / "layouts/home.html", "Home")
    write_probe(site / "layouts/docs/list.html", "List")
    write_probe(site / "layouts/docs/single.html", fill + '{{ partial "shell/search-dialog.html" . }}')
    # Only one record uses this asset. Edits must invalidate every dialog.
    extra = site / "assets/extra.txt"
    write_probe(extra, "OriginalSuffix")
    sections = site / "layouts/_partials/search/sections.html"
    section_template = fill.replace("$.Path", "$.page.Path") + '''
        {{ $body := plainify .content }}
        {{ if eq .page.Title "two" }}
          {{ $body = print $body (resources.Get "extra.txt").Content }}
        {{ end }}
        {{ return (dict "headings" (slice) "body" $body) }}'''
    write_probe(sections, section_template)
    asset = site / "assets/keywords.txt"
    write_probe(asset, "FirstKeyword")
    write_probe(site / "layouts/_partials/hooks/search-keywords-extra.html",
                '{{ return (slice (resources.Get "keywords.txt").Content) }}')

    command = ["hugo", "--source", str(site), "--themesDir", str(ROOT.parent), "--noBuildLock",
               "--environment", "production", "--destination"]
    env = dict(os.environ, GOMAXPROCS="2", HUGO_NUMWORKERMULTIPLIER="1")
    result = run_hugo_process(command + [str(output), "--templateMetrics"], env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    require(result.returncode == 0, result.stdout)
    for partial, count in (("build-index", 1), ("page-entry", len(names))):
        calls = re.findall(rf"(\d+)\s+_partials/search/{partial}\.html\s*$", result.stdout, re.M)
        require(calls == [str(count)], f"search/{partial} counts {calls}, expected {count}")
    require(not list(output.rglob("offline-search-build*")), "published a private search build artifact")

    def current(text: str, keyword: str) -> str:
        sources = set()
        for name in names:
            html = (output / "docs" / name / "index.html").read_text()
            match = re.search(r'data-td-index-src="([^"]+)"', html)
            if not match:
                return ""
            sources.add(match[1])
        if len(sources) != 1:
            return ""
        src = sources.pop()
        docs = json.loads((output / src.lstrip("/")).read_bytes())
        if (len(docs) == len(names) and text in by_suffix(docs, "/docs/two/")["body"]
                and all(keyword in doc["keywords"] for doc in docs)):
            return src
        return ""

    require(current("Original text", "FirstKeyword"), "not all pages use the same complete index")
    # --watch is not hugo.IsServer. Do not depend on project cacheBusters.
    output = workspace / "watch-output"
    log = workspace / "watch.log"
    with log.open("w") as stream:
        watcher = subprocess.Popen(command + [str(output), "--watch", "--poll", "100ms"], env=env,
                                   stdout=stream, stderr=subprocess.STDOUT)
        try:
            def wait_for(text: str, keyword: str) -> str:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and watcher.poll() is None:
                    try:
                        src = current(text, keyword)
                        if src and "Watching for changes" in log.read_text():
                            return src
                    except (OSError, json.JSONDecodeError):
                        pass
                    time.sleep(0.1)
                raise RuntimeError(f"stale index after {text}/{keyword}:\n{log.read_text()[-1600:]}")

            sources = {wait_for("Original text", "FirstKeyword")}
            time.sleep(0.4)
            write_probe(site / "content/docs/two.md", "---\ntitle: two\n---\nEdited text.\n")
            sources.add(wait_for("Edited text", "FirstKeyword"))
            write_probe(asset, "NextKeyword")
            sources.add(wait_for("Edited text", "NextKeyword"))
            write_probe(extra, "NextSuffix")
            sources.add(wait_for("NextSuffix", "NextKeyword"))
            write_probe(sections, section_template.replace('print $body', 'print "TemplateEdit" $body'))
            sources.add(wait_for("TemplateEdit", "NextKeyword"))
            require(len(sources) == 5, "search fingerprint did not follow edits")
        finally:
            stop_hugo(watcher)


def validate_server_dependency(workspace: Path) -> None:
    site = workspace / "serve"
    build_probe(site, build={"cacheBusters": [{"source": "[.]md$", "target": "offline-search"}]})
    write_probe(site / "content/docs/one.md", "---\ntitle: One\n---\n{{< related-title >}}\n")
    write_probe(site / "content/docs/download.md",
                "---\ntitle: Download\noutputs: [HTML, print, markdown, RSS]\n---\n{{< download \"probe\" >}}\n")
    write_probe(site / "data/download/probe.yaml",
                "version: 1.0.0\nchannels:\n  - id: local\n    kind: rolling\n    title: DownloadMarker\n"
                "    steps:\n      - code: echo DownloadStepMarker\n        lang: sh\n")
    linked = site / "content/docs/two.md"
    write_probe(linked, "---\ntitle: BeforeEdit\n---\nLinked page.\n")
    write_probe(site / "layouts/_shortcodes/related-title.html", '{{ (.Page.Site.GetPage "/docs/two").Title }}')
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    log = workspace / "search-server.log"
    with log.open("w") as stream:
        server = subprocess.Popen(["hugo", "server", "--source", str(site), "--themesDir", str(ROOT.parent),
                                   "--noBuildLock", "--bind", "127.0.0.1", "--port", str(port), "--poll", "100ms"],
                                  stdout=stream, stderr=subprocess.STDOUT)
        try:
            for title in ("BeforeEdit", "AfterEdit"):
                if title == "AfterEdit":
                    write_probe(linked, "---\ntitle: AfterEdit\n---\nLinked page.\n")
                deadline = time.monotonic() + 25
                while time.monotonic() < deadline and server.poll() is None:
                    try:
                        with urlopen(url + "/docs/one/", timeout=2) as response:
                            html = response.read().decode()
                        src = re.search(r'data-td-index-src="([^"]+)"', html)
                        if src and title in html:
                            with urlopen(url + src[1], timeout=2) as response:
                                index = json.load(response)
                            doc = by_suffix(index, "/docs/one/")
                            download = by_suffix(index, "/docs/download/")
                            if title in doc["body"] and "DownloadStepMarker" in download["body"]:
                                break
                    except (URLError, TimeoutError, json.JSONDecodeError):
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError(f"server page and index did not reach {title}:\n{log.read_text()}")
        finally:
            stop_hugo(server)


def main() -> int:
    reports: list[str] = []
    built_indexes: dict[str, dict[str, Path]] = {}
    try:
        contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
        required_fields = set(contract["search"]["index_fields"])
        budget = contract["search"]["size_budget"]
        with tempfile.TemporaryDirectory(prefix="oink-search-") as temp:
            workspace = Path(temp)
            for deployment, subpath, prefix in (
                ("root", False, "/"),
                ("subpath", True, "/preview/"),
            ):
                built_indexes[deployment] = {}
                site = workspace / f"site-{deployment}"
                output = workspace / f"public-{deployment}"
                copy_fixture_site(site, "flat", True, subpath=subpath)
                write_section_probe(site)
                log = run_hugo(site, output, workspace / "cache")
                warnings = theme_warnings(log)
                expected_warnings = ("invalid search_boost", "data-td-search-entry element needs an id",
                                     'id "guc-work-mem" is already used')
                require(
                    all(any(text in line for line in warnings) for text in expected_warnings)
                    and all(any(text in line for text in expected_warnings) for line in warnings),
                    f"{deployment} build did not emit only the expected warnings: {warnings}",
                )

                for lang in LANGUAGES:
                    path = index_path(output, lang)
                    built_indexes[deployment][lang] = path
                    payload = path.read_bytes()
                    documents = json.loads(payload)
                    require(isinstance(documents, list), f"{lang} index is not an array")
                    validate_language(documents, lang, prefix, required_fields)
                    validate_sections(documents, output, prefix)
                    require(not list(output.glob("offline-search-body.*")),
                            f"{deployment} index within the budget was split")
                    home_rel = "" if lang == "en" else f"{lang}/"
                    home_html = (output / home_rel / "index.html").read_text()
                    require('data-td-search-scope-row' not in home_html,
                            f"{lang} home page rendered a self-referential section scope radio")
                    for suffix in ("/docs/guides/tutorial/", "/blog/post/"):
                        doc = by_suffix(documents, suffix)
                        html = (output / doc["ref"][len(prefix):] / "index.html").read_text()
                        scopes = re.findall(r'<input\b[^>]*name="td-search-scope"[^>]*>', html)
                        require(len(scopes) == 2 and 'role="radiogroup"' in html
                                and 'aria-labelledby="td-search-scope-label"' in html
                                and 'value=""' in scopes[0] and 'checked' in scopes[0]
                                and f'value="{doc["root"]}"' in scopes[1],
                                f"{doc['ref']} inherited another root's cached search dialog")
                    probe = by_suffix(documents, "/docs/search-probe/")
                    probe_html = (output / probe["ref"][len(prefix):] / "index.html").read_text()
                    require('class="td-filetree' in probe_html and 'class="td-filetree-source"' not in probe_html,
                            "search traversal rendered RSS source inside an HTML page")
                    ids = [section["id"] for section in probe["sections"]]
                    require(ids == ["顶层标题", "repeat", "repeat-1", "stable-id", "深层标题", "特殊&id", "重复标题", "重复标题-1", "real-id", "single-quote",
                                    "custom-entry", "work-mem", "storage", "storage-alias", "runtime", "runtime-alias",
                                    "inline", "catalog", "guc-work-mem", "field-maintenance_work_mem", "field-clash"],
                            f"{lang} duplicate/Unicode/explicit/deep headings or search entries changed: {ids}")
                    titles = {section["id"]: section["title"] for section in probe["sections"]}
                    require(titles["custom-entry"] == "Custom & entry" and titles["guc-work-mem"] == "work_mem"
                            and titles["field-maintenance_work_mem"] == "maintenance_work_mem",
                            f"{lang} search entry titles changed: {titles}")
                    require("work_mem" not in probe["headings"] and "Custom" not in probe["headings"],
                            f"{lang} headings field lists search entries")
                    require(titles["work-mem"] == "WorkMem" and titles["storage-alias"] == "StorageAlias"
                            and titles["runtime-alias"] == "Run & time"
                            and titles["storage"] == "存储 engine" and titles["runtime"] == "PostgreSQL"
                            and titles["inline"] == "pg_catalog"
                            and "存储 engine PostgreSQL pg_catalog" in probe["headings"]
                            and "StorageAlias" not in probe["headings"],
                            f"{lang} lost an unquoted entry or nested heading title")
                    starts = {section["id"]: section["start"] for section in probe["sections"]}
                    body = probe["body"].encode()
                    require(body[starts["storage"]:starts["storage-alias"]].decode() == "存储 "
                            and starts["runtime"] == starts["runtime-alias"]
                            and body[starts["inline"]:starts["catalog"]] == b"pg"
                            and body[starts["catalog"]:].startswith(b"_catalog"),
                            f"{lang} nested entry offsets do not address the rendered text")
                    custom = probe["body"].encode()[next(s["start"] for s in probe["sections"] if s["id"] == "custom-entry"):].decode()
                    require(custom.startswith("probe_custom_text"), f"{lang} entry offset does not open its text")
                    raw_size = len(payload)
                    gzip_size = len(gzip.compress(payload, mtime=0))
                    require(raw_size <= budget["uncompressed_bytes"], f"{lang} raw index exceeds budget")
                    require(gzip_size <= budget["gzip_bytes"], f"{lang} gzip index exceeds budget")

                    baseline = [
                        {key: value for key, value in doc.items() if key not in NEW_FIELDS}
                        for doc in documents
                    ]
                    baseline_payload = compact_payload(baseline)
                    baseline_gzip = len(gzip.compress(baseline_payload, mtime=0))
                    full_payload = compact_payload(documents)
                    full_gzip = len(gzip.compress(full_payload, mtime=0))
                    reports.append(
                        f"{deployment}/{lang}: {raw_size} B raw "
                        f"(+{len(full_payload) - len(baseline_payload)} metadata), "
                        f"{gzip_size} B gzip (+{full_gzip - baseline_gzip})"
                    )

            for deployment, indexes in built_indexes.items():
                behavior = subprocess.run(
                    [
                        "node",
                        str(ROOT / "tests" / "js" / "search-engine.test.js"),
                        str(indexes["en"]),
                        str(indexes["zh"]),
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    check=False,
                    text=True,
                )
                require(
                    behavior.returncode == 0,
                    f"{deployment} search ranking behavior test failed:\n"
                    + (behavior.stdout + behavior.stderr).strip(),
                )

            reports.append(validate_split(workspace, budget))
            validate_overrides_and_defer(workspace)
            validate_dialog_callers(workspace)
            validate_exact_threshold(workspace)
            validate_index_reuse(workspace)
            validate_server_dependency(workspace)

            # Scope reductions must retain only the promised searchable fields.
            for scope in ("title", "heading", "summary"):
                site = workspace / f"scope-{scope}"
                output = workspace / f"public-{scope}"
                copy_fixture_site(site, "flat", True, subpath=True)
                write_section_probe(site)
                config_path = site / "hugo.yaml"
                config_path.write_text(config_path.read_text().replace(
                    "params:\n", f"params:\n  offline_search_index: {scope}\n", 1))
                run_hugo(site, output, workspace / f"cache-{scope}")
                for lang in LANGUAGES:
                    documents = json.loads(index_path(output, lang).read_text())
                    validate_sections(documents, output, "/preview/")
                    probe = by_suffix(documents, "/docs/search-probe/")
                    require("body" not in probe, f"{scope} leaked full text")
                    require(bool(probe.get("sections")) == (scope != "title"), f"{scope} section scope")
                    require(all("start" not in section for section in probe.get("sections", [])),
                            f"{scope} emitted offsets without bodies")

            invalid_site = workspace / "site-algolia-invalid"
            invalid_output = workspace / "public-algolia-invalid"
            copy_fixture_site(invalid_site, "flat", False, subpath=False)
            config = (invalid_site / "hugo.yaml").read_text(encoding="utf-8")
            config = config.replace(
                "params:\n",
                "params:\n  search:\n    algolia:\n      appId: incomplete\n",
                1,
            )
            (invalid_site / "hugo.yaml").write_text(config, encoding="utf-8")
            log = run_hugo(
                invalid_site, invalid_output, workspace / "cache-algolia-invalid"
            )
            require(
                "params.search.algolia requires explicit appId, apiKey, and indexName" in log,
                "incomplete Algolia configuration did not warn",
            )
            rendered = "\n".join(
                path.read_text(encoding="utf-8")
                for path in invalid_output.rglob("*.html")
            )
            require(
                "td-docsearch" not in rendered
                and not (invalid_output / "third_party/docsearch").exists(),
                "incomplete Algolia configuration still emitted DocSearch markup or assets",
            )
            valid_site = workspace / "site-algolia-valid"
            valid_output = workspace / "public-algolia-valid"
            copy_fixture_site(valid_site, "flat", False, subpath=False)
            config_path = valid_site / "hugo.yaml"
            config_path.write_text(config_path.read_text().replace("params:\n",
                "params:\n  search:\n    algolia:\n      appId: TESTAPP\n      apiKey: public-search-key\n      indexName: docs-index\n", 1))
            run_hugo(valid_site, valid_output, workspace / "cache-algolia-valid")
            rendered = "\n".join(path.read_text() for path in valid_output.rglob("*.html"))
            require(re.search(r'indices:\s*\["docs-index"\]', rendered) is not None,
                    "DocSearch 5 did not receive the configured index through indices")
            require("buttonAriaLabel:" in rendered and "buttonText:" in rendered
                    and "placeholder:" in rendered, "DocSearch lost its localized trigger and prompt")
        palette = (ROOT / "assets" / "js" / "command-palette.js").read_text(encoding="utf-8")
        require(
            "searchApi.group(results)" in palette
            and "td-shell-search__group-label" in palette,
            "Palette does not render normalized result groups",
        )
    except (OSError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"search check failed: {exc}", file=sys.stderr)
        return 1

    print("search metadata and ranking checks passed")
    for report in reports:
        print(f"  {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
