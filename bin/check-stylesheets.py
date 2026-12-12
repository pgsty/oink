#!/usr/bin/env python3
"""Verify the theme stylesheet: plain CSS layers that Hugo alone assembles.

The stylesheet is the files under assets/css/td/, concatenated in the order
layouts/_partials/css/layers.html lists. Nothing is compiled, so a site build
needs no tool but Hugo, and this checker builds its probe sites with an empty
PATH to prove it.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
from itertools import product
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from stylesheet_tokens import check_bundle_tokens
from test_site import ROOT, run_hugo_process


TD = ROOT / "assets/css/td"
# These are separate stylesheets, loaded only where their component is used.
STANDALONE = {"redoc"}
# Skip template literals and comments, which may themselves contain a closing delimiter.
GO_LITERAL = r"""`[^`]*`|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|/\*.*?\*/"""
TEMPLATE_ACTION = re.compile(r"{{((?:" + GO_LITERAL + r"|(?:(?!}}).))*?)}}", re.S)
COMPILER_TOKEN = re.compile(
    GO_LITERAL + r"|(?P<call>\b(?:toCSS|postCSS|css\.(?:Build|Sass|PostCSS)|resources\.(?:ToCSS|PostCSS))\b)", re.S
)
RETIRED_HOOKS = ("_variables_project", "_variables_project_after_bs", "_styles_project")
PROJECT_CSS = ".oink-project-probe { width: 42px; }\n"
# css/project/*.css follows css/project.css in path order.
PROJECT = {
    "assets/css/project.css": PROJECT_CSS,
    "assets/css/project/b-second.css": ".oink-project-second { width: 2px; }\n",
    "assets/css/project/a-first.css": ".oink-project-first { width: 1px; }\n",
}
PROJECT_BUNDLE = PROJECT_CSS + "".join(PROJECT[name] for name in sorted(PROJECT)[1:])
PAGE_BUNDLES = {
    "expo": ["charset", "expo", "shell/blog-gallery"],
    "landing-page": ["charset", "landing"],
    "experimental-presets": ["charset", "experimental-presets"],
    "compare": ["charset", "shell/compare-entry", "document-compare"],
}
SHELL_BUNDLES = ("chrome", "landing", "search", "compare")
SITE = {
    "hugo.yaml": """baseURL: https://example.org/
title: Stylesheet regression
theme: oink
disableKinds: [taxonomy, term, RSS, sitemap]
outputs:
  section: [HTML, print]
markup:
  highlight:
    noClasses: false
""",
    "content/_index.md": "---\ntitle: Stylesheet regression\n---\n",
    "content/promo.md": "---\ntitle: Promo\nlayout: landing\nsections:\n  - type: markdown\n    data:\n      body: Promo.\n---\n",
    "content/docs/_index.md": "---\ntitle: Docs\n---\n",
    "content/docs/api.md": (
        '---\ntitle: API\n---\n\n{{< redoc "/spec.yaml" >}}\n'
        '\n```go\nfunc main() {}\n```\n'
    ),
    "content/blog/_index.md": "---\ntitle: Blog\n---\n",
    "content/blog/post.md": "---\ntitle: Post\ndate: 2026-10-01\n---\n\nBody.\n",
    "content/expo/_index.md": "---\ntitle: Expo\ntype: expo\n---\n",
    "static/spec.yaml": "openapi: 3.0.0\ninfo: {title: Probe, version: '1'}\npaths: {}\n",
}
# Exercise Hugo's actual template lookup, including a Blog list mounted on a different type.
CUSTOM = {
    "content/layers.md": "---\ntitle: Layers\nlayout: layerprobe\n---\n",
    "layouts/layerprobe.html": '{{- partial "css/layers.html" . | jsonify | safeHTML -}}',
    "content/promo.md": SITE["content/promo.md"].replace("layout: landing", "layout: Landing\noutputs: [HTML, print]"),
    "content/upper.md": SITE["content/promo.md"].replace("layout: landing", "layout: LANDING\noutputs: [HTML, print]"),
    "content/blog/switch/_index.md": "---\ntitle: Switch\nblog_index_toggle: true\n---\n",
    "content/blog/switch/post.md": SITE["content/blog/post.md"],
    "content/blog/empty/_index.md": "---\ntitle: Empty\nblog_index: gallery\n---\n",
    "content/journal/_index.md": "---\ntitle: Journal\nblog_index: gallery\nblog_index_size: 1\n---\n",
    "content/journal/post.md": SITE["content/blog/post.md"],
    "content/journal/other.md": SITE["content/blog/post.md"],
    "layouts/journal/list.html": (ROOT / "layouts/blog/list.html").read_text(encoding="utf-8"),
    "content/embedded.md": SITE["content/promo.md"].replace("layout: landing", "layout: embedded\noutputs: [HTML, print]"),
    "content/direct/_index.md": "---\ntitle: Direct head CSS\ntype: expo\nlayout: direct\noutputs: [HTML, print]\n---\n",
    "layouts/direct.html": '<head>{{ partial "head-css.html" . }}</head>',
    "layouts/direct.print.html": '<head>{{ partial "head-css.html" . }}</head>',
}
for fmt, suffix in (("html", "html"), ("print", "print.html")):
    CUSTOM[f"layouts/embedded.{suffix}"] = (
        '{{ .Store.Set "tdStyleLayout/' + fmt + '" "landing" }}<head>{{ partial "head-css.html" . }}</head>'
        '{{ partial "landing/render.html" (dict "page" . "data" (partial "landing/data.html" .)) }}'
    )
# A site-owned shell asks for the smaller stylesheets by name.
SHELL = {
    "content/shell.md": "---\ntitle: Shell\nlayout: shellprobe\n---\n",
    "layouts/shellprobe.html": (
        "{{ range slice " + " ".join(f'"{name}"' for name in SHELL_BUNDLES) + " }}"
        '{{ with partial "css/bundle.html" . }}<link rel="stylesheet" href="{{ .RelPermalink }}">{{ end }}'
        '{{ end }}{{ with partial "css/bundle.html" "no-such-stylesheet" }}{{ .RelPermalink }}{{ end }}\n'
    ),
}


def layer_file(name: str) -> Path:
    return ROOT / "assets" / f"{name[1:]}.css" if name.startswith("/") else TD / f"{name}.css"


def check_sources(lists: dict[str, list[str]]) -> None:
    """The layer lists and the files agree, and nothing needs a compiler."""

    stray = sorted(path.relative_to(ROOT).as_posix()
                   for suffix in ("*.scss", "*.sass", "*.less") for path in (ROOT / "assets").rglob(suffix))
    assert not stray, f"the stylesheet source is plain CSS; found {stray}"
    callers = []
    for path in (ROOT / "layouts").rglob("*"):
        if not path.is_file():
            continue
        source = path.read_text(encoding="utf-8")
        for action in TEMPLATE_ACTION.finditer(source):
            for token in COMPILER_TOKEN.finditer(action[1]):
                if token.lastgroup == "call":
                    line = source.count("\n", 0, action.start(1) + token.start()) + 1
                    callers.append(f"{path.relative_to(ROOT)}:{line}")
    assert not callers, f"layouts must not call a stylesheet compiler: {callers}"

    expected_bundles = {"main", *PAGE_BUNDLES, *SHELL_BUNDLES}
    assert set(lists) == expected_bundles, f"unexpected stylesheets in layers.html: {sorted(lists)}"
    main = lists["main"]
    assert len(main) == 120, f"expected 120 core layers, got {len(main)}"
    bootstrap = {p.relative_to(TD).with_suffix("").as_posix() for p in (TD / "bootstrap").rglob("*.css")}
    assert len(bootstrap) == 52 and bootstrap <= set(main), f"missing Bootstrap layers in main: {bootstrap - set(main)}"
    for name, expected in PAGE_BUNDLES.items():
        assert lists[name] == expected, f"{name} must contain {expected}, got {lists[name]}"
    theme_layer_names = set(main) | {layer for name in PAGE_BUNDLES for layer in lists[name]}
    for name, layers in lists.items():
        assert len(layers) == len(set(layers)), f"{name} lists a layer twice"
        missing = [layer for layer in layers if not layer_file(layer).is_file()]
        assert not missing, f"{name} lists layers that do not exist: {missing}"
        if name in PAGE_BUNDLES:
            overlap = (set(layers) & set(main)) - ({"charset", "shell/compare-entry"} if name == "compare" else {"charset"})
            assert not overlap, f"optional bundle {name} duplicates layers already in main: {sorted(overlap)}"
        if name in SHELL_BUNDLES:
            # A site-owned shell bundle reuses the theme's layers; it has no source of its own.
            assert set(layers) <= theme_layer_names, f"{name} lists layers that no theme bundle loads"
    listed = {layer_file(layer) for layer in theme_layer_names}
    orphans = sorted(path.relative_to(ROOT).as_posix() for path in TD.rglob("*.css")
                     if path not in listed and path.relative_to(TD).with_suffix("").as_posix() not in STANDALONE)
    assert not orphans, f"layers no stylesheet loads: {orphans}"
    for path in sorted(listed | {TD / f"{name}.css" for name in STANDALONE}):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"^\s*//", text, re.M) and "@import" not in text and "@use" not in text, \
            f"{path.relative_to(ROOT)} is not plain CSS that concatenates"
        assert text.count("{") == text.count("}"), f"{path.relative_to(ROOT)} has unbalanced braces"


def build(hugo: str, files: dict[str, str], environment: str) -> tuple[Path, list[str]]:
    """Build one probe site with no other program reachable; return output and diagnostics."""

    site = Path(tempfile.mkdtemp(prefix="oink-css-"))
    tools = site / "tools"
    tools.mkdir()
    # A fresh PATH and fresh resources keep an installed tool or a cached
    # asset from standing in for the theme's own files.
    env = os.environ.copy()
    env.update(PATH=str(tools), GOWORK="off", HUGO_MODULE_WORKSPACE="off",
               HUGO_RESOURCEDIR=str(site / "resources"))
    env.pop("HUGO_MODULE_REPLACEMENTS", None)
    for name, content in {**SITE, **CUSTOM, **files}.items():
        path = site / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    command = [hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
               "--destination", str(site / "public"), "--cacheDir", str(site / "cache"),
               "--ignoreCache", "--noBuildLock", "--logLevel", "warn",
               "--environment", environment]
    if environment == "production":
        command.append("--minify")
    result = run_hugo_process(command, env=env, text=True, capture_output=True)
    output = result.stdout + result.stderr
    if result.returncode:
        shutil.rmtree(site)
        raise SystemExit(output)
    return site / "public", [line for line in output.splitlines()
                             if re.match(r"^(WARN|ERROR)\b", line)]


class Stylesheets(HTMLParser):
    def __init__(self, page: str, *, include_templates: bool = False):
        super().__init__()
        self.links = []
        self.include_templates = include_templates
        self.template_depth = 0
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "template":
            self.template_depth += 1
        if self.template_depth and not self.include_templates:
            return
        link = dict(attrs)
        if tag == "link" and "stylesheet" in link.get("rel", "").lower().split():
            self.links.append(link)

    def handle_endtag(self, tag):
        if tag == "template":
            self.template_depth -= 1


def stylesheet_links(page: str) -> list[str]:
    return [link["href"] for link in Stylesheets(page).links]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--hugo", default="hugo", help="Hugo that builds the probe sites")
    args = parser.parse_args()
    hugo = shutil.which(args.hugo)
    if not hugo:
        raise SystemExit(f"Hugo executable not found: {args.hugo}")
    hugo_version = subprocess.run([hugo, "version"], text=True, capture_output=True).stdout.split()[1]

    built: list[Path] = []
    try:
        # Development publishes core and needed optional layers as they are, in order.
        public, diagnostics = build(hugo, PROJECT, "development")
        built.append(public.parent)
        assert not diagnostics, "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        lists = json.loads((public / "layers/index.html").read_text(encoding="utf-8"))
        check_sources(lists)
        for name in ("main", "expo", "landing-page"):
            expected = "".join(layer_file(layer).read_text(encoding="utf-8") for layer in lists[name])
            actual = (public / f"css/{name}.css").read_text(encoding="utf-8")
            assert actual == expected, f"css/{name}.css is not its layers in their listed order"
        assert not (public / "css/experimental-presets.css").exists(), \
            "default Paper site must not publish experimental-presets.css"
        assert not (public / "css/compare.css").exists(), \
            "site with compare: false must not publish compare.css"
        assert (public / "css/redoc.css").read_bytes() == (TD / "redoc.css").read_bytes()
        icons = (public / "css/fontawesome.css").read_text(encoding="utf-8")
        assert re.findall(r"font-display:\s*([\w-]+)", icons) == ["swap"] * 3, \
            "published Font Awesome faces must use font-display: swap"
        main_css = (public / "css/main.css").read_text(encoding="utf-8")
        assert re.search(r"\[data-bs-theme=['\"]?dark['\"]?\] \.chroma", main_css), \
            "dark Chroma palette is missing"
        published = (public / "css/project.css").read_text(encoding="utf-8")
        assert [line for line in published.splitlines() if line] == PROJECT_BUNDLE.splitlines(), \
            f"project.css and project/*.css were not published in order: {published!r}"

        # Ordinary reading pages load only core main + project; optional layout bundles
        # appear only on their surfaces, always before project.css.
        docs_page = (public / "docs/api/index.html").read_text(encoding="utf-8")
        assert stylesheet_links(docs_page) == ["/css/fontawesome.css", "/css/main.css", "/css/project.css", "/css/redoc.css"], \
            f"docs stylesheets are missing or out of order: {stylesheet_links(docs_page)}"
        for rel in ("blog/index.html", "blog/empty/index.html", "blog/post/index.html", "_print/docs/index.html", "_print/blog/index.html"):
            links = stylesheet_links((public / rel).read_text(encoding="utf-8"))
            assert links == ["/css/fontawesome.css", "/css/main.css", "/css/project.css"], \
                f"{rel} loaded unexpected optional stylesheets: {links}"
        for rel in ("index.html", "promo/index.html", "upper/index.html", "embedded/index.html",
                    "_print/promo/index.html", "_print/upper/index.html", "_print/embedded/index.html"):
            links = stylesheet_links((public / rel).read_text(encoding="utf-8"))
            assert links == ["/css/fontawesome.css", "/css/main.css", "/css/landing-page.css", "/css/project.css"], \
                f"{rel} landing stylesheet order is wrong: {links}"
        for rel in ("expo/index.html", "direct/index.html", "blog/switch/index.html", "journal/index.html", "journal/page/2/index.html"):
            links = stylesheet_links((public / rel).read_text(encoding="utf-8"))
            assert links == ["/css/fontawesome.css", "/css/main.css", "/css/expo.css", "/css/project.css"], \
                f"{rel} expo/gallery stylesheet order is wrong: {links}"

        for rel in ("blog/switch/index.html", "journal/index.html", "journal/page/2/index.html"):
            assert 'class="td-blog-gallery"' in (public / rel).read_text(), f"{rel} did not render the gallery"
        for rel in ("blog/index.html", "blog/empty/index.html"):
            assert 'class="td-blog-gallery"' not in (public / rel).read_text()
        for rel in ("embedded/index.html", "_print/embedded/index.html"):
            assert 'class="td-landing-landing' in (public / rel).read_text()

        # Stable-only preset_menu (`true` -> paper + slate) must still skip experimental-presets.
        stable_menu = {"hugo.yaml": SITE["hugo.yaml"] + "params:\n  ui:\n    preset_menu: true\n"}
        public, diagnostics = build(hugo, stable_menu, "development")
        built.append(public.parent)
        assert not diagnostics, "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        assert not (public / "css/experimental-presets.css").exists(), \
            "stable preset_menu: true must not publish experimental-presets.css"

        # Enabling experimental presets and Duo View reserves this cascade order:
        # main -> expo/landing-page -> experimental-presets -> compare -> project.
        full_features = {
            **PROJECT,
            "hugo.yaml": SITE["hugo.yaml"] + (
                "params:\n"
                "  ui:\n"
                "    preset: paper\n"
                "    preset_menu: [paper, slate, github, ink, news, terminal]\n"
                "    compare: true\n"
                "outputFormats:\n  print:\n    mediaType: text/html\n    path: _print\n    notAlternative: true\n"
            ),
        }
        public, diagnostics = build(hugo, full_features, "development")
        built.append(public.parent)
        assert not diagnostics, "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        for name in ("experimental-presets", "compare"):
            expected = "".join(layer_file(layer).read_text(encoding="utf-8") for layer in lists[name])
            actual = (public / f"css/{name}.css").read_text(encoding="utf-8")
            assert actual == expected, f"css/{name}.css is not its layers in their listed order"
        assert stylesheet_links((public / "docs/api/index.html").read_text(encoding="utf-8")) == [
            "/css/fontawesome.css", "/css/main.css", "/css/experimental-presets.css",
            "/css/project.css", "/css/redoc.css",
        ]
        assert stylesheet_links((public / "index.html").read_text(encoding="utf-8")) == [
            "/css/fontawesome.css", "/css/main.css", "/css/landing-page.css",
            "/css/experimental-presets.css", "/css/project.css",
        ]
        assert stylesheet_links((public / "expo/index.html").read_text(encoding="utf-8")) == [
            "/css/fontawesome.css", "/css/main.css", "/css/expo.css",
            "/css/experimental-presets.css", "/css/project.css",
        ]
        assert stylesheet_links((public / "_print/docs/index.html").read_text(encoding="utf-8")) == [
            "/css/fontawesome.css", "/css/main.css", "/css/experimental-presets.css",
            "/css/project.css",
        ], "Print output must not load compare.css"

        assert stylesheet_links((public / "_print/direct/index.html").read_text()) == [
            "/css/fontawesome.css", "/css/main.css", "/css/experimental-presets.css", "/css/project.css",
        ], "standalone Print must omit the HTML Expo and comparison stylesheets"

        for rel in ("docs/api/index.html", "index.html", "expo/index.html"):
            page = (public / rel).read_text()
            slot = re.search(r'<template data-td-compare-style>\s*<link href="/css/compare.css"', page)
            assert slot and slot.start() < page.index('href="/css/project.css"'), \
                f"{rel} must keep an inert Duo View stylesheet before project overrides"
        assert "data-td-compare-style" not in (public / "_print/docs/index.html").read_text()
        expo_home, diagnostics = build(hugo, {"content/_index.md": "---\ntitle: Albums\ntype: expo\n---\n"}, "development")
        built.append(expo_home.parent)
        home = (expo_home / "index.html").read_text()
        assert not diagnostics and "td-expo-content" in home and "/css/expo.css" in stylesheet_links(home)
        assert "/css/landing-page.css" not in stylesheet_links(home), "Expo home used the Landing bundle"

        # Production minifies, fingerprints and protects core and every optional bundle.
        prod_files = {
            "assets/css/project/only.css": PROJECT_CSS,
            "hugo.yaml": full_features["hugo.yaml"],
        }
        public, diagnostics = build(hugo, prod_files, "production")
        built.append(public.parent)
        assert not diagnostics, "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        for rel, patterns in (
            ("docs/api/index.html", (r"/css/main\.min\.[0-9a-f]{64}\.css",
                                     r"/css/experimental-presets\.min\.[0-9a-f]{64}\.css",
                                     r"/css/compare\.min\.[0-9a-f]{64}\.css",
                                     r"/css/project\.min\.[0-9a-f]{64}\.css",
                                     r"/css/redoc\.min\.[0-9a-f]{64}\.css")),
            ("index.html", (r"/css/landing-page\.min\.[0-9a-f]{64}\.css",)),
            ("expo/index.html", (r"/css/expo\.min\.[0-9a-f]{64}\.css",)),
        ):
            page = (public / rel).read_text(encoding="utf-8")
            links = Stylesheets(page, include_templates=True).links
            for pattern in patterns:
                matched = [link for link in links if re.fullmatch(pattern, link["href"])]
                assert len(matched) == 1, f"{rel} must link one stylesheet matching {pattern}"
                link = matched[0]
                digest = hashlib.sha256((public / link["href"].lstrip("/")).read_bytes()).digest()
                assert link.get("integrity") == "sha256-" + base64.b64encode(digest).decode(), \
                    f"incorrect stylesheet integrity on {rel}: {link}"
                assert link.get("crossorigin") == "anonymous", f"missing crossorigin on {rel}: {link}"
        assert ".oink-project-probe{width:42px}" in next(
            (public / "css").glob("project.min.*.css")).read_text(encoding="utf-8")
        token_errors = check_bundle_tokens(public, ("main", *PAGE_BUNDLES))
        assert not token_errors, "\n".join(token_errors)

        # A site-owned shell gets the smaller stylesheets by name; an unknown
        # name warns. Retired SCSS hooks warn once by name even across mixed
        # LTR and RTL directions, and reach no output.
        retired = {f"assets/scss/{name}.scss": f".oink-retired-{index} {{ color: $primary; }}\n"
                   for index, name in enumerate(RETIRED_HOOKS)}
        multidir = {
            "hugo.yaml": SITE["hugo.yaml"].replace("example.org/", "example.org/guide/") + """
defaultContentRole: guest
defaultContentVersion: v2.0
roles:
  guest: {weight: 1}
  member: {weight: 2}
versions:
  v2.0: {weight: 1}
  v1.0: {weight: 2}
languages:
  en:
    weight: 1
    params: {ui: {compare: true, preset: ink}}
  ar:
    weight: 2
    direction: rtl
    params: {ui: {compare: false, preset: paper}}
cascade:
  - target:
      path: /matrix
      sites: {matrix: {roles: [member], versions: [v1.0]}}
    layout: landing
""",
            "content/matrix.md": SITE["content/promo.md"].replace(
                "layout: landing", 'sites: {matrix: {languages: "**", roles: "**", versions: "**"}}\noutputs: [HTML, print]'
            ),
            "content/_index.ar.md": "---\ntitle: RTL\n---\n",
        }
        public, diagnostics = build(hugo, {**PROJECT, **retired, **SHELL, **multidir}, "development")
        built.append(public.parent)
        for name in RETIRED_HOOKS:
            matching = [line for line in diagnostics
                        if f"assets/scss/{name}.scss is ignored" in line
                        and "assets/css/project.css" in line]
            assert len(matching) == 1, f"expected one warning for {name}.scss: {diagnostics}"
        unknown = [line for line in diagnostics if "unknown stylesheet" in line and "no-such-stylesheet" in line]
        assert len(unknown) == 1, f"an unknown stylesheet name did not warn once: {diagnostics}"
        assert len(diagnostics) == len(RETIRED_HOOKS) + 1, \
            "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        shell = (public / "shell/index.html").read_text(encoding="utf-8")
        assert stylesheet_links(shell) == [f"/guide/css/{name}.css" for name in SHELL_BUNDLES]
        for name in SHELL_BUNDLES:
            assert (public / f"css/{name}.css").read_text(encoding="utf-8") == \
                "".join(layer_file(layer).read_text(encoding="utf-8") for layer in lists[name]), \
                f"css/{name}.css is not its layers in their listed order"
        assert (TD / "version-selector.css").read_text() in (public / "css/chrome.css").read_text(), \
            "a site-owned navbar lacks the version disclosure stylesheet"
        for role, version, lang, output in product(("", "member"), ("", "v1.0"), ("", "ar"), ("", "_print")):
            rel = Path(role, version, lang, output, "matrix/index.html")
            expected = ["fontawesome", "main"]
            if role and version:
                expected.append("landing-page")
            if not lang:
                expected.append("experimental-presets")
            expected.append("project")
            links = [f"/guide/css/{name}.css" for name in expected]
            if lang == "ar":
                links.append("/guide/third_party/bootstrap/dist/css/bootstrap.rtl.oink.min.css")
            actual = stylesheet_links((public / rel).read_text())
            assert actual == links, f"{rel}: expected {links}, got {actual}"
        assert not any("oink-retired" in path.read_text(encoding="utf-8", errors="ignore")
                       for path in public.rglob("*.css")), "a retired SCSS hook reached the output"
    finally:
        for site in built:
            shutil.rmtree(site, ignore_errors=True)

    print(f"Stylesheet checks passed: {len(lists['main'])} core + {len(PAGE_BUNDLES)} optional + "
          f"{len(SHELL_BUNDLES)} shell plain CSS bundles, no compiler call, cascade order, "
          f"project.css hook, RTL order, retired SCSS hook warnings; sites built with Hugo {hugo_version} "
          f"and an empty PATH")


if __name__ == "__main__":
    main()
