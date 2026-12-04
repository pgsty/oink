#!/usr/bin/env python3
"""Verify the theme stylesheet: plain CSS layers that Hugo alone assembles.

The stylesheet is the files under assets/css/td/, concatenated in the order
layouts/_partials/css/layers.html lists. Nothing is compiled, so a site build
needs no tool but Hugo, and this checker builds its probe sites with an empty
PATH to prove it.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from test_site import ROOT, run_hugo_process


LAYERS = ROOT / "layouts/_partials/css/layers.html"
TD = ROOT / "assets/css/td"
# These are separate stylesheets, loaded only where their component is used.
STANDALONE = {"redoc"}
COMPILER_CALL = re.compile(r"\b(?:toCSS|css\.Sass|resources\.ToCSS|css\.PostCSS|resources\.PostCSS)\b")
RETIRED_HOOKS = ("_variables_project", "_variables_project_after_bs", "_styles_project")
PROJECT_CSS = ".oink-project-probe { width: 42px; }\n"
# css/project/*.css follows css/project.css in path order.
PROJECT = {
    "assets/css/project.css": PROJECT_CSS,
    "assets/css/project/b-second.css": ".oink-project-second { width: 2px; }\n",
    "assets/css/project/a-first.css": ".oink-project-first { width: 1px; }\n",
}
PROJECT_BUNDLE = PROJECT_CSS + "".join(PROJECT[name] for name in sorted(PROJECT)[1:])
PAGE_BUNDLES = ("expo", "landing-page", "experimental-presets", "compare")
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
# A site-owned shell asks for the smaller stylesheets by name.
SHELL = {
    "content/shell.md": "---\ntitle: Shell\nlayout: shellprobe\n---\n",
    "layouts/shellprobe.html": (
        "{{ range slice " + " ".join(f'"{name}"' for name in SHELL_BUNDLES) + " }}"
        '{{ with partial "css/bundle.html" . }}<link rel="stylesheet" href="{{ .RelPermalink }}">{{ end }}'
        '{{ end }}{{ with partial "css/bundle.html" "no-such-stylesheet" }}{{ .RelPermalink }}{{ end }}\n'
    ),
}


def layer_lists() -> dict[str, list[str]]:
    source = LAYERS.read_text(encoding="utf-8")
    return {name: re.findall(r'"([^"]+)"', body)
            for name, body in re.findall(r'^  "([a-z-]+)" \(slice\n(.*?)\n  \)', source, re.M | re.S)}


def layer_file(name: str) -> Path:
    return ROOT / "assets" / f"{name[1:]}.css" if name.startswith("/") else TD / f"{name}.css"


def check_sources() -> dict[str, list[str]]:
    """The layer lists and the files agree, and nothing needs a compiler."""

    stray = sorted(path.relative_to(ROOT).as_posix()
                   for suffix in ("*.scss", "*.sass", "*.less") for path in (ROOT / "assets").rglob(suffix))
    assert not stray, f"the stylesheet source is plain CSS; found {stray}"
    callers = [f"{path.relative_to(ROOT)}:{number}"
               for path in sorted((ROOT / "layouts").rglob("*.html"))
               for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
               if COMPILER_CALL.search(line)]
    assert not callers, f"layouts must not call a stylesheet compiler: {callers}"

    lists = layer_lists()
    expected_bundles = {"main", *PAGE_BUNDLES, *SHELL_BUNDLES}
    assert set(lists) == expected_bundles, f"unexpected stylesheets in layers.html: {sorted(lists)}"
    main = lists["main"]
    theme_layer_names = set(main) | {layer for name in PAGE_BUNDLES for layer in lists[name]}
    for name, layers in lists.items():
        assert len(layers) == len(set(layers)), f"{name} lists a layer twice"
        missing = [layer for layer in layers if not layer_file(layer).is_file()]
        assert not missing, f"{name} lists layers that do not exist: {missing}"
        if name in PAGE_BUNDLES:
            overlap = (set(layers) & set(main)) - {"charset"}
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
    return lists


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
    for name, content in {**SITE, **files}.items():
        path = site / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    command = [hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
               "--destination", str(site / "public"), "--cacheDir", str(site / "cache"),
               "--ignoreCache", "--noBuildLock", "--logLevel", "warn",
               "--environment", environment]
    result = run_hugo_process(command, env=env, text=True, capture_output=True)
    output = result.stdout + result.stderr
    if result.returncode:
        raise SystemExit(output)
    return site / "public", [line for line in output.splitlines()
                             if re.match(r"^(WARN|ERROR)\b", line)]


def stylesheet_links(page: str) -> list[str]:
    return re.findall(r'<link href="?([^" >]+\.css)"? rel="?stylesheet', page)


def check_bundle_tokens(public: Path) -> None:
    """Verify every published theme bundle is self-contained with respect to `main`.

    `main` must resolve every bare `var(--td-*)` from `main` itself (or a template /
    JS writer), and each optional bundle must resolve every bare `var(--td-*)` from
    `main` plus that bundle alone -- never from another optional bundle.
    """

    written = ""
    for folder in ("layouts", "assets/js"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in {".html", ".js"}:
                written += path.read_text(encoding="utf-8", errors="ignore")

    def read_tokens(prefix: str) -> tuple[set[str], set[str]]:
        matches = sorted((public / "css").glob(f"{prefix}.min.*.css"))
        assert len(matches) == 1, f"expected one minified bundle for {prefix}, got {matches}"
        css = matches[0].read_text(encoding="utf-8")
        defined = set(re.findall(r"(--td-[a-z0-9-]+)\s*:", css))
        bare = set(re.findall(r"var\(\s*(--td-[a-z0-9-]+)\s*\)", css))
        return defined, bare

    main_defined, main_bare = read_tokens("main")
    main_dangling = [token for token in sorted(main_bare - main_defined) if token not in written]
    assert not main_dangling, f"main bundle reads undefined --td-* tokens: {main_dangling}"
    for name in PAGE_BUNDLES:
        defined, bare = read_tokens(name)
        dangling = [token for token in sorted(bare - (main_defined | defined)) if token not in written]
        assert not dangling, f"optional bundle {name} reads undefined --td-* tokens: {dangling}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--hugo", default="hugo", help="Hugo that builds the probe sites")
    args = parser.parse_args()
    hugo = shutil.which(args.hugo)
    if not hugo:
        raise SystemExit(f"Hugo executable not found: {args.hugo}")
    lists = check_sources()
    version = subprocess.run([hugo, "version"], text=True, capture_output=True).stdout.split()[1]

    built: list[Path] = []
    try:
        # Development publishes core and needed optional layers as they are, in order.
        public, diagnostics = build(hugo, PROJECT, "development")
        built.append(public.parent)
        assert not diagnostics, "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        for name in ("main", "expo", "landing-page"):
            expected = "".join(layer_file(layer).read_text(encoding="utf-8") for layer in lists[name])
            actual = (public / f"css/{name}.css").read_text(encoding="utf-8")
            assert actual == expected, f"css/{name}.css is not its layers in their listed order"
        assert not (public / "css/experimental-presets.css").exists(), \
            "default Paper site must not publish experimental-presets.css"
        assert not (public / "css/compare.css").exists(), \
            "site with compare: false must not publish compare.css"
        assert (public / "css/redoc.css").read_bytes() == (TD / "redoc.css").read_bytes()
        main_css = (public / "css/main.css").read_text(encoding="utf-8")
        assert re.search(r"\[data-bs-theme=['\"]?dark['\"]?\] \.chroma", main_css), \
            "dark Chroma palette is missing"
        published = (public / "css/project.css").read_text(encoding="utf-8")
        assert [line for line in published.splitlines() if line] == PROJECT_BUNDLE.splitlines(), \
            f"project.css and project/*.css were not published in order: {published!r}"

        # Ordinary reading pages load only core main + project; optional layout bundles
        # appear only on their surfaces, always before project.css.
        docs_page = (public / "docs/api/index.html").read_text(encoding="utf-8")
        assert stylesheet_links(docs_page)[:3] == ["/css/fontawesome.css", "/css/main.css", "/css/project.css"], \
            f"docs stylesheets are missing or out of order: {stylesheet_links(docs_page)}"
        assert re.search(r'href="[^"]*/css/redoc\.css"', docs_page), "ReDoc stylesheet was not linked"
        for rel in ("blog/post/index.html", "_print/docs/index.html", "_print/blog/index.html"):
            links = stylesheet_links((public / rel).read_text(encoding="utf-8"))
            assert links == ["/css/fontawesome.css", "/css/main.css", "/css/project.css"], \
                f"{rel} loaded unexpected optional stylesheets: {links}"
        for rel in ("index.html", "promo/index.html"):
            links = stylesheet_links((public / rel).read_text(encoding="utf-8"))
            assert links == ["/css/fontawesome.css", "/css/main.css", "/css/landing-page.css", "/css/project.css"], \
                f"{rel} landing stylesheet order is wrong: {links}"
        for rel in ("expo/index.html", "blog/index.html"):
            links = stylesheet_links((public / rel).read_text(encoding="utf-8"))
            assert links == ["/css/fontawesome.css", "/css/main.css", "/css/expo.css", "/css/project.css"], \
                f"{rel} expo/gallery stylesheet order is wrong: {links}"

        # Stable-only preset_menu (`true` -> paper + slate) must still skip experimental-presets.
        stable_menu = {"hugo.yaml": SITE["hugo.yaml"] + "params:\n  ui:\n    preset_menu: true\n"}
        public, diagnostics = build(hugo, stable_menu, "development")
        built.append(public.parent)
        assert not diagnostics, "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        assert not (public / "css/experimental-presets.css").exists(), \
            "stable preset_menu: true must not publish experimental-presets.css"

        # Enabling experimental presets and Duo View loads them in exact cascade order:
        # main -> expo/landing-page -> experimental-presets -> compare -> project.
        full_features = {
            **PROJECT,
            "hugo.yaml": SITE["hugo.yaml"] + (
                "params:\n"
                "  ui:\n"
                "    preset: paper\n"
                "    preset_menu: [paper, slate, github, ink, news, terminal]\n"
                "    compare: true\n"
            ),
        }
        public, diagnostics = build(hugo, full_features, "development")
        built.append(public.parent)
        assert not diagnostics, "unexpected build diagnostics:\n" + "\n".join(diagnostics)
        for name in ("experimental-presets", "compare"):
            expected = "".join(layer_file(layer).read_text(encoding="utf-8") for layer in lists[name])
            actual = (public / f"css/{name}.css").read_text(encoding="utf-8")
            assert actual == expected, f"css/{name}.css is not its layers in their listed order"
        assert stylesheet_links((public / "docs/api/index.html").read_text(encoding="utf-8"))[:5] == [
            "/css/fontawesome.css", "/css/main.css", "/css/experimental-presets.css",
            "/css/compare.css", "/css/project.css",
        ]
        assert stylesheet_links((public / "index.html").read_text(encoding="utf-8")) == [
            "/css/fontawesome.css", "/css/main.css", "/css/landing-page.css",
            "/css/experimental-presets.css", "/css/compare.css", "/css/project.css",
        ]
        assert stylesheet_links((public / "expo/index.html").read_text(encoding="utf-8")) == [
            "/css/fontawesome.css", "/css/main.css", "/css/expo.css",
            "/css/experimental-presets.css", "/css/compare.css", "/css/project.css",
        ]
        assert stylesheet_links((public / "_print/docs/index.html").read_text(encoding="utf-8")) == [
            "/css/fontawesome.css", "/css/main.css", "/css/experimental-presets.css",
            "/css/project.css",
        ], "Print output must not load compare.css"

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
            for pattern in patterns:
                assert re.search(rf'href="?{pattern}"? [^>]*integrity="?sha256-', page), \
                    f"production stylesheet is not fingerprinted with integrity on {rel}: {pattern}"
        assert ".oink-project-probe{width:42px}" in next(
            (public / "css").glob("project.min.*.css")).read_text(encoding="utf-8")
        check_bundle_tokens(public)

        # A site-owned shell gets the smaller stylesheets by name; an unknown
        # name warns. Retired SCSS hooks warn once by name even across mixed
        # LTR and RTL directions, and reach no output.
        retired = {f"assets/scss/{name}.scss": f".oink-retired-{index} {{ color: $primary; }}\n"
                   for index, name in enumerate(RETIRED_HOOKS)}
        multidir = {
            "hugo.yaml": SITE["hugo.yaml"] + (
                "defaultContentLanguage: en\n"
                "languages:\n"
                "  en:\n"
                "    direction: ltr\n"
                "    weight: 1\n"
                "  ar:\n"
                "    direction: rtl\n"
                "    weight: 2\n"
            ),
            "content/_index.ar.md": "---\ntitle: RTL\n---\n",
        }
        public, diagnostics = build(hugo, {**retired, **SHELL, **multidir}, "development")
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
        for name in SHELL_BUNDLES:
            assert f"/css/{name}.css" in shell, f"{name} stylesheet was not published for a site-owned shell"
            assert (public / f"css/{name}.css").read_text(encoding="utf-8") == \
                "".join(layer_file(layer).read_text(encoding="utf-8") for layer in lists[name]), \
                f"css/{name}.css is not its layers in their listed order"
        assert (TD / "version-selector.css").read_text() in (public / "css/chrome.css").read_text(), \
            "a site-owned navbar lacks the version disclosure stylesheet"
        rtl_links = stylesheet_links((public / "ar/index.html").read_text(encoding="utf-8"))
        assert rtl_links == [
            "/css/fontawesome.css", "/css/main.css", "/css/landing-page.css",
            "/third_party/bootstrap/dist/css/bootstrap.rtl.oink.min.css",
        ], f"RTL stylesheet order is wrong: {rtl_links}"
        page = (public / "docs/api/index.html").read_text(encoding="utf-8")
        assert stylesheet_links(page)[:2] == ["/css/fontawesome.css", "/css/main.css"]
        assert not any("oink-retired" in path.read_text(encoding="utf-8", errors="ignore")
                       for path in public.rglob("*.css")), "a retired SCSS hook reached the output"
    finally:
        for site in built:
            shutil.rmtree(site, ignore_errors=True)

    print(f"Stylesheet checks passed: {len(lists['main'])} core + {len(PAGE_BUNDLES)} optional + "
          f"{len(SHELL_BUNDLES)} shell plain CSS bundles, no compiler call, cascade order, "
          f"project.css hook, RTL order, retired SCSS hook warnings; sites built with Hugo {version} "
          f"and an empty PATH")


if __name__ == "__main__":
    main()
