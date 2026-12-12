#!/usr/bin/env python3
"""Validate the landing shell, sections, output matrix, and failures."""

from __future__ import annotations

import argparse
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from runtime_assets import chunk, combined_source, referenced_chunks
from test_site import fixture_config_args, run_hugo_process


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/site"
# Landing display surfaces that keep a dark canvas regardless of the site theme.
ALWAYS_DARK_SURFACES = ("td-landing-codeplate", "td-landing-preview__pane--source")


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run(
    hugo: str, source: Path, destination: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    command = [hugo, "--source", str(source), "--logLevel", "warn"]
    if source == FIXTURE:
        command.extend(fixture_config_args())
    if destination is not None:
        command.extend(["--destination", str(destination)])
    return run_hugo_process(
        command, cwd=ROOT, capture_output=True, text=True, check=False
    )


def check_example(public: Path) -> list[str]:
    errors: list[str] = []
    paths = {
        "home": public / "index.html",
        "html": public / "landing-demo/index.html",
        "print": public / "_print/landing-demo/index.html",
        "markdown": public / "landing-demo/index.md",
        "docs": public / "docs/index.html",
    }
    for name, path in paths.items():
        require(path.exists(), f"landing {name} fixture is missing", errors)
    if not all(path.exists() for path in paths.values()):
        return errors

    home_html = paths["home"].read_text(encoding="utf-8")
    html = paths["html"].read_text(encoding="utf-8")
    print_html = paths["print"].read_text(encoding="utf-8")
    markdown = paths["markdown"].read_text(encoding="utf-8")
    docs = paths["docs"].read_text(encoding="utf-8")

    cards_section = home_html.partition('<section id="cards"')[2].partition("</section>")[0]
    require('class="td-landing-card__head"' in cards_section and 'class="td-landing-card__heading"' in cards_section,
            "landing cards lost their compact header band", errors)
    require('<h3><a class="td-landing-card__link" href="https://commonmark.org/" target="_blank" rel="noopener noreferrer">Markdown-aware</a></h3>' in cards_section,
            "linked landing card did not bind its URL to the heading anchor", errors)
    require('<a href="https://commonmark.org/">links</a>' in cards_section,
            "landing card description lost its inline link", errors)
    require("<h3>Link-optional</h3>" in cards_section,
            "unlinked landing card did not stay a plain heading", errors)
    require(cards_section.find("<h3>") < cards_section.find('class="td-landing-card__meta"'),
            "landing card header must place the h3 title above the meta subtitle", errors)
    require("td-landing-card-link" not in cards_section,
            "landing cards still emitted a redundant bottom action link", errors)

    for marker in (
        'class="td-site-header',
        'data-td-landing',
        'class="td-site-footer',
        'data-td-github-stars>2.2k',
        'td-language-selector--menu td-nav-util td-site-nav__language"',
        'class="td-footer__copyright"',
        'class="td-shell-footline__center">Powered by <a href="https://oink.pgsty.com">Oink</a>',
        'data-td-shell-search-open',
        'data-td-theme-toggle',
        'data-td-landing-menu-toggle',
    ):
        require(marker in html, f"landing shell lost {marker}", errors)
    for marker in (
        'id="td-section-nav"',
        'class="td-shell-sidebar',
        'class="td-toc',
        'data-td-navbar-columns',
        'td-navbar-entry__description',
    ):
        require(marker not in html, f"landing shell unexpectedly contains {marker}", errors)

    section_markers = (
        'class="td-landing-hero',
        '--td-hero-title-size: 4.25rem',
        'data-td-count="2189"',
        '>2.2k</strong>',
        'class="td-landing-metric__source"',
        'data-td-theme-src-light="/icons/logo.svg"',
        'data-td-theme-src-dark="/icons/logo.svg#dark"',
        'td-landing-faq-list--flat',
        'class="td-landing-pricing-tier td-landing-pricing-tier--featured"',
        'aria-label="Included"',
        'aria-label="Not included"',
        'class="td-landing-command-box"',
        '<pre tabindex="0"><code class="language-bash">',
        'class="td-landing-landing-steps"',
        'class="td-landing-timeline"',
        'class="highlight"><pre tabindex="0" class="chroma"',
        'class="td-landing-preview" data-td-reveal',
        'aria-label="Markdown: guide.md"',
        'class="td-landing-preview__rendered td-content" aria-label="Rendered"',
        'class="td-callout td-callout--tip"',
        'data-td-tab="macOS"',
        'class="td-landing-case-study"',
        'class="td-landing-download-tabs"',
        'class="td-landing-marquee__pause"',
        'data-td-marquee-pause',
        'class="nav nav-tabs" role="tablist"',
        '--td-bar-width: 100.0000%',
        '--td-bar-width: 3.8839%',
        # The media contract, exercised three ways: a global-asset raster
        # gains its intrinsic dimensions, an explicit pair wins verbatim, and
        # a static file never pretends to carry metadata.
        '<img src="/media/content-primitives-global.png" alt="Asset raster" loading="lazy" width="64" height="40">',
        '<img src="/media/content-primitives-global.png" alt="Sized raster" loading="lazy" width="64" height="64">',
        '<img src="/media/content-primitives-static.svg" alt="Static vector" loading="lazy">',
    )
    for marker in section_markers:
        require(marker in html, f"landing section fixture lost {marker}", errors)

    require(
        html.count('class="td-landing-marquee__group"') == 4,
        "two-row marquee did not render one original and one duplicate per row",
        errors,
    )
    require(
        html.count('class="td-landing-marquee__group" aria-hidden="true"') == 2,
        "marquee duplicates are not consistently hidden from accessibility APIs",
        errors,
    )
    require(
        html.count('class="td-landing-marquee__group" aria-hidden="true" inert') == 2,
        "marquee duplicates are not removed from sequential focus",
        errors,
    )

    require(bool(referenced_chunks(public, html)), "landing runtime chunks are missing", errors)
    require(bool(referenced_chunks(public, docs)), "docs runtime chunks are missing", errors)
    require(chunk(public, html, "landing") is not None, "landing runtime was not bundled", errors)
    require(chunk(public, docs, "landing") is None, "docs page bundled the landing runtime", errors)
    source = combined_source(public, html)
    require("OinkLanding" in source, "landing runtime source is missing", errors)
    require("td-tabs:v1:" in source, "Preview tabs runtime was not bundled", errors)
    require("data-td-code-copy" in source, "Preview code runtime was not bundled", errors)

    for marker in (
        "td-landing-marquee--static",
        "Static pricing cards",
        "curl -fsSL https://example.org/install | bash",
        'class="td-landing-preview"',
        'aria-label="Markdown: guide.md"',
        'class="td-callout td-callout--tip"',
        "--td-bar-width: 3.8839%",
    ):
        require(marker in print_html, f"landing print output lost {marker}", errors)
    for marker in (
        "data-td-landing",
        "data-td-marquee",
        'aria-hidden="true"><article class="td-landing-logo-card"',
        "data-td-reveal",
        "data-td-count=",
        "data-td-copy-text",
        "data-theme-src",
        "OinkLanding",
    ):
        require(marker not in print_html, f"landing print output is interactive: {marker}", errors)

    for marker in (
        "## Any page can be a landing page",
        "[Read the docs](/docs/)",
        "- **2189** Stars",
        "[**PostgreSQL**](/docs/)",
        "[Documentation](/docs/)",
        "| Feature | Community | Professional |",
        "| --- | --- | --- |",
        "```yaml\nlayout: landing",
        "## What you write, what you get",
        "````markdown\n> [!TIP] Only Markdown",
        "## Install script",
        "- Decimal value: 43.5 units",
    ):
        require(marker in markdown, f"landing Markdown lost {marker}", errors)
    for marker in ("%!s(<nil>)", "data-td-", "td-landing-", "<section", "<button"):
        require(marker not in markdown, f"landing Markdown leaked {marker}", errors)
    return errors


def check_sources() -> list[str]:
    errors: list[str] = []
    section = (ROOT / "layouts/_partials/landing/section.html").read_text()
    field = (ROOT / "layouts/_partials/landing/field.html").read_text()
    scripts = (ROOT / "layouts/_partials/scripts.html").read_text()
    navbar = (ROOT / "layouts/_partials/navbar.html").read_text()
    styles = (ROOT / "assets/css/td/landing.css").read_text()
    runtime = (ROOT / "assets/js/landing.js").read_text()
    hero = (ROOT / "layouts/_partials/landing/sections/hero.html").read_text()
    preview = (ROOT / "layouts/_partials/landing/sections/preview.html").read_text()
    text_output = (ROOT / "layouts/_partials/landing/text.html").read_text()
    require(
        (ROOT / "layouts/baseof.landing.html").read_text()
        == (ROOT / "layouts/baseof.html").read_text(),
        "landing HTML base selector drifted from the shared base",
        errors,
    )
    require(
        (ROOT / "layouts/baseof.landing.print.html").read_text()
        == (ROOT / "layouts/baseof.print.html").read_text(),
        "landing print base selector drifted from the shared print base",
        errors,
    )

    registered = set(re.findall(r'"([a-z-]+)"\s+"landing/sections/', section))
    expected = {
        "hero", "metrics", "capabilities", "principles", "cards", "logo-wall",
        "gallery", "testimonials", "contributors", "faq", "markdown", "cta",
        "pricing", "pricing-compare", "command-box", "steps", "timeline",
        "code-plate", "preview", "case-study", "download", "bar-chart",
    }
    require(registered == expected, f"landing registry is {sorted(registered)}", errors)
    require('partial "landing/entry.html"' in section, "HTML dispatcher bypasses shared entry normalization", errors)
    require(
        'partial "content/render-block.html"' in preview
        and 'partial "content/register-derived.html"' in preview
        and "landing-preview-%s" in preview,
        "Preview does not use scoped rendering and shared runtime discovery",
        errors,
    )
    require(
        'slice "start" "center"' in hero
        and "hero.align center is a text-only layout" in hero
        and "td-landing-hero--center" in hero,
        "centered hero contract is incomplete",
        errors,
    )
    require('eq $type "preview"' in text_output and '````markdown' in text_output,
            "Preview Markdown fallback is missing", errors)
    require('printf "%s_%s" $key $lang' in field, "field helper lacks full language fallback", errors)
    require('printf "%s_%s" $key $primary' in field, "field helper lacks primary language fallback", errors)
    require("$hasLanding" in scripts and "js/landing.js" in scripts, "hasLanding assembly is incomplete", errors)
    require(
        '$landingSurface := not $drawerMode' in navbar,
        "the drawer entry must render on every navbar-only surface (including "
        "explicit Landing layouts)",
        errors,
    )
    navbar_styles = (ROOT / "assets/css/td/site-navbar.css").read_text()
    mid_tier = navbar_styles.split("@media (max-width: 991.98px)", 1)
    below_md = navbar_styles.split(
        "/* Below md the shell sidebar becomes a drawer", 1
    )
    require(
        len(mid_tier) == 2
        and len(below_md) == 2
        and ".td-site-drawer-toggle {\n  display: none;\n}" in mid_tier[0]
        and "td-site-drawer-toggle" not in mid_tier[1].split("@media", 1)[0]
        and ".td-site-drawer-toggle {\n    display: inline-flex;\n  }"
        in below_md[1]
        and "body:has([data-td-landing" not in navbar_styles,
        "the drawer entry belongs to the below-md tier only, beside search, "
        "leaving the centered link tree and the mid-tier utilities alone",
        errors,
    )
    for marker in (
        "@media (prefers-reduced-motion: reduce)",
        "@media (forced-colors: active)",
        "@media print",
        "[dir='rtl'] .td-landing-marquee",
        ".td-landing-marquee:has(.td-landing-marquee__pause input:checked) .td-landing-marquee__track",
        ".td-landing-preview",
        ".td-landing-hero--center",
    ):
        require(marker in styles, f"landing styles lack {marker}", errors)
    for marker in (
        "IntersectionObserver", "data-td-copy-text", "data-td-theme-src-light",
        "OinkSurfaceCoordinator", "register('mobile-menu'",
    ):
        require(marker in runtime, f"landing runtime lacks {marker}", errors)
    marquee = (ROOT / "layouts/_partials/landing/marquee.html").read_text()
    require('T "ui_marquee_pause"' in marquee, "marquee pause control is not localized", errors)
    require('aria-hidden="true" inert' in marquee, "marquee duplicate is not inert", errors)

    for name in ("cover", "feature", "lead", "link-down", "section"):
        require(not (ROOT / f"layouts/_shortcodes/blocks/{name}.html").exists(), f"blocks/{name} must stay deleted; layout: landing owns this surface", errors)
    # 1.0 removed the 0.x `home/**` adapter partials; the landing partials are
    # the only implementation.
    require(not (ROOT / "layouts/_partials/home").exists(), "layouts/_partials/home/ adapters must stay deleted", errors)
    require(not (ROOT / "layouts/_partials/home-data.html").exists(), "home-data.html adapter must stay deleted", errors)

    # Landing surfaces that are dark in both site themes have to declare that
    # locally. Without it the root Chroma palette -- emitted unscoped so code
    # stays readable on sites without dark mode, see `chroma.css` -- paints
    # light-mode token colours onto a permanently dark plate, which is how the
    # code plate reached 1.22:1 on punctuation before this check existed.
    for partial in sorted((ROOT / "layouts/_partials/landing").rglob("*.html")):
        body = partial.read_text()
        for tag in re.findall(r"<[a-z]+\b[^>]*>", body):
            classes = re.search(r'class="([^"]*)"', tag)
            if not classes:
                continue
            tokens = set(classes.group(1).split())
            surface = next((s for s in ALWAYS_DARK_SURFACES if s in tokens), None)
            if surface and 'data-bs-theme="dark"' not in tag:
                errors.append(
                    f"{partial.relative_to(ROOT)}: .{surface} is dark in both themes "
                    'but does not carry data-bs-theme="dark"'
                )
    return errors


def create_site(root: Path, landing_data: str, *, language: str = "en") -> None:
    (root / "themes").mkdir(parents=True)
    (root / "themes/oink").symlink_to(ROOT, target_is_directory=True)
    write(
        root / "hugo.yaml",
        f"""baseURL: https://example.org/
title: Landing fixture
theme: oink
defaultContentLanguage: {language}
languages:
  {language}:
    label: Fixture
    weight: 1
disableKinds: [home, RSS, sitemap, taxonomy, term]
outputs:
  page: [HTML]
params:
  offline_search: false
  ui:
    pager_types: []
""",
    )
    write(
        root / "content/test.md",
        "---\ntitle: Test landing\ntype: docs\nlayout: landing\nlanding: demo\n---\n",
    )
    if landing_data:
        write(root / "data/landing/demo.yaml", landing_data)


INVALID_CASES = (
    ("bad-metric-source", "sections: [{type: metrics, data: {items: [{label: Count, value: 1, source: invalid}]}}]\n", "source must be a map"),
    ("missing-features", "sections: [{type: pricing, data: {tiers: [{name: Basic, price: Free}]}}]\n", ""),
    ("missing-cells", "sections: [{type: pricing-compare, data: {tiers: [Free], groups: [{name: A, rows: [{name: B}]}]}}]\n", "cells must be an array"),
    ("string-items", "sections: [{type: cards, data: {items: [bad, {title: Good}]}}, {type: hero, data: {actions: [bad]}}, {type: pricing, data: {tiers: [bad, {name: Basic, price: Free}]}}]\n", "item must be a map"),
    ("missing-data", "", "was not found"),
    ("unknown-section", "sections: [not-a-section]\n", "unknown section type"),
    ("bad-visual", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual: {type: video}\n", "unsupported visual.type"),
    ("missing-alt", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual: {type: image, src: /bad.png}\n", "requires alt"),
    ("bad-faq", "sections:\n  - type: faq\n    data:\n      style: tabs\n      items: [{question: Q, answer: A}]\n", "faq.style must be accordion or flat"),
    ("bad-hero-title-size", "sections:\n  - type: hero\n    data:\n      title: Bad\n      title_size: calc(100vw)\n", "hero.title_size must be a CSS length in rem, em, or px"),
    ("bad-hero-align", "sections:\n  - type: hero\n    data: {title: Bad, align: right}\n", "hero.align must be start or center"),
    ("centered-hero-image", "sections:\n  - type: hero\n    data: {title: Bad, align: center, image: /icons/logo.svg}\n", "hero.align center is a text-only layout"),
    ("missing-preview-source", "sections:\n  - type: preview\n    data: {title: Bad}\n", "preview.source must not be empty"),
    ("bad-preview-source", "sections:\n  - type: preview\n    data: {title: Bad, source: [not, text]}\n", "preview.source must be a string"),
    ("bad-marquee", "sections:\n  - type: logo-wall\n    data:\n      layout: carousel\n      items: [{title: Logo}]\n", "layout must be grid or marquee"),
    ("bad-compare", "sections:\n  - type: pricing-compare\n    data:\n      tiers: [Free, Pro]\n      groups:\n        - name: Group\n          rows: [{name: Row, cells: [Y]}]\n", "has 1 cells for 2 tiers"),
    ("bad-bar", "sections:\n  - type: bar-chart\n    data:\n      items: [{label: Bad, value: nope}]\n", "value must be numeric"),
    # The hero style attribute goes through safeCSS, so its inputs are the
    # narrow grammars below; a bad value warns and drops that declaration
    # instead of smuggling CSS into the attribute.
    ("bad-hero-media", "sections:\n  - type: hero\n    data:\n      title: Bad\n      media: nope\n", "hero.media must be a map"),
    ("bad-hero-ratio", "sections:\n  - type: hero\n    data:\n      title: Bad\n      media:\n        ratio: '1fr; background-image: url(https://example.invalid/x)'\n", "hero.media.ratio must be two space-separated track sizes"),
    ("bad-hero-media-max", "sections:\n  - type: hero\n    data:\n      title: Bad\n      media:\n        max_width: '240px; color: red'\n", "is not a safe CSS length"),
    ("bad-capabilities-columns", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual:\n            type: components\n            columns: nope\n            items: [{title: A, icon: fa-solid fa-star}]\n", 'capabilities visual columns "nope" is not a whole number'),
    ("zero-capabilities-columns", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual:\n            type: components\n            columns: 0\n            items: [{title: A, icon: fa-solid fa-star}]\n", "capabilities visual columns must be at least 1"),
    ("bad-capabilities-rules", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual:\n            type: shell\n            rules: not-a-list\n", "rules must be an array"),
    ("bad-capabilities-rule-width", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual:\n            type: shell\n            rules: ['88%', 'nope']\n", "is not a CSS length"),
    ("capabilities-code-and-lines", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual:\n            type: code\n            lang: python\n            code: print(1)\n            lines: [{text: print(1)}]\n", "code visual requires exactly one of code or lines"),
    ("capabilities-code-empty", "sections:\n  - type: capabilities\n    data:\n      items:\n        - title: Bad\n          visual: {type: code, title: Empty}\n", "code visual requires exactly one of code or lines"),
    ("bad-marquee-rows", "sections:\n  - type: logo-wall\n    data:\n      layout: marquee\n      rows: nope\n      items: [{title: Logo}]\n", 'marquee rows "nope" is not a whole number'),
)


def check_invalid(hugo: str) -> list[str]:
    errors: list[str] = []
    for name, data, expected in INVALID_CASES:
        with tempfile.TemporaryDirectory(prefix=f"td-landing-components-landing-{name}-") as temp:
            site = Path(temp)
            create_site(site, data)
            page_source = site / "content/test.md"
            page_source.write_text(page_source.read_text().replace("title: Test landing\n", "title: Test landing\noutputs: [HTML, markdown]\n"))
            result = run(hugo, site)
            output = result.stdout + result.stderr
            # A malformed section warns and renders nothing while the rest of
            # the page survives with a visible diagnostic.
            require(expected in output, f"invalid landing case {name} did not report {expected!r}", errors)
            page = site / "public/test/index.html"
            require(result.returncode == 0,
                    f"invalid landing case {name} stopped the ordinary build", errors)
            require(page.is_file(), f"invalid landing case {name} emitted no safe page output", errors)
            if page.is_file():
                rendered = page.read_text(encoding="utf-8")
                if name.startswith("capabilities-code-"):
                    require("td-landing-codeplate" not in rendered and "<h3>Bad</h3>" in rendered,
                            f"{name} must drop only the invalid visual and keep its item", errors)
                if name == "bad-preview-source":
                    require("td-landing-preview-section" not in rendered,
                            "non-string preview.source still rendered its section", errors)
                    require("preview.source must not be empty" not in output,
                            "non-string preview.source fell through to the empty validator", errors)
                require("background-image: url(https://example.invalid/x)" not in rendered
                        and "240px; color: red" not in rendered,
                        f"invalid landing case {name} leaked unsafe CSS", errors)
    return errors


def check_localized_fields(hugo: str) -> list[str]:
    errors: list[str] = []
    data = """sections:
  - type: pricing
    data:
      tiers:
        - name: Base name
          name_zh: Primary name
          name_zh_cn: Full name
          price: Free
        - name: Base fallback
          price: Free
"""
    with tempfile.TemporaryDirectory(prefix="td-landing-components-landing-fields-") as temp:
        site = Path(temp)
        create_site(site, data, language="zh-cn")
        result = run(hugo, site)
        if result.returncode != 0:
            errors.append(f"localized field fixture failed: {result.stdout}{result.stderr}")
        else:
            source = (site / "public/test/index.html").read_text(encoding="utf-8")
            require("Full name" in source, "full language field did not win", errors)
            require("Base fallback" in source, "unsuffixed field fallback failed", errors)
            require("Primary name" not in source, "primary field overrode a full-language field", errors)
            for marker in ('id="td-section-nav"', 'class="td-shell-sidebar', 'class="td-toc'):
                require(marker not in source, f"typed landing fixture inherited article chrome: {marker}", errors)
    return errors


def check_layout_controls(hugo: str) -> list[str]:
    errors = []
    with tempfile.TemporaryDirectory(prefix="oink-landing-controls-") as temp:
        site = Path(temp)
        create_site(site, "")
        config = (site / "hugo.yaml").read_text().replace("offline_search: false", "offline_search: true")
        for layout in ("LANDING", "landing"):
            for content_type in ("docs", "custom"):
                name = f"{content_type}-{'upper' if layout.isupper() else 'lower'}"
                write(site / f"content/{name}.md", f"---\ntitle: Landing\ntype: {content_type}\nlayout: {layout}\n---\n")
        for enabled in (True, False):
            write(site / "hugo.yaml", config.replace("  ui:", f"  ui:\n    landing_search: {str(enabled).lower()}"))
            result = run(hugo, site)
            if result.returncode:
                return [f"Landing controls fixture failed: {result.stdout}{result.stderr}"]
            for source in (site / "content").glob("*-*.md"):
                html = (site / f"public/{source.stem}/index.html").read_text()
                require(" data-td-landing-menu-toggle" in html and " data-td-shell-drawer-open" not in html,
                        f"{source.stem}: wrong compact navbar drawer", errors)
                require(('class="td-nav-search-box"' in html) == enabled,
                        f"{source.stem}: did not honor landing_search={enabled}", errors)
    return errors


def check_link_boundaries(hugo: str) -> list[str]:
    errors: list[str] = []
    data = """sections:
  - type: hero
    data:
      title: Links
      actions:
        - {label: Anchor, url: '#install'}
        - {label: Docs, url: /docs/}
        - {label: Unsafe, url: 'javascript:alert(1)'}
  - type: cta
    data:
      actions:
        - {label: Query, url: '?view=all'}
        - {label: Unsafe CTA, url: 'javascript:alert(1)'}
  - type: cta
    data:
      label: Standalone
      url: /start/
  - type: metrics
    data:
      items:
        - {label: Count, value: 1, source: {label: Source, url: /data/}}
        - {label: Count, value: 2, source: {label: Unsafe source, url: 'javascript:alert(1)'}}
  - type: cards
    data:
      link_label: IgnoredButton
      items:
        - {title: HeaderOnly, meta: Compact, icon: fa-solid fa-bolt, url: /cards/}
        - {title: '[Inline](/inline/)', url: /fallback/}
        - {title: UnsafeCard, url: 'javascript:alert(1)'}
  - type: cards
    data:
      items:
        - {title: '  ', desc: '**安装文档**', url: /install/}
        - {text: 发行说明, url: /release/}
        - {url: /download/}
  - type: metrics
    data:
      items:
        - {label: 连接方法, value: 3, link_label: '  ', url: /guide/}
        - {label: 统计, value: 5, link_label: 查看数据, url: /stats/}
"""
    with tempfile.TemporaryDirectory(prefix="oink-landing-links-") as temp:
        site = Path(temp)
        create_site(site, data, language="zh")
        config = site / "hugo.yaml"
        config.write_text(config.read_text().replace("https://example.org/", "https://example.org/sub/") + "defaultContentLanguageInSubdir: true\n")
        page = site / "content/test.md"
        page.write_text(page.read_text().replace("title: Test landing\n", "title: Test landing\noutputs: [HTML, markdown]\n"))
        write(site / "content/docs/_index.md", "---\ntitle: Docs\noutputs: [HTML, LLMSFULL]\n---\n")
        write(site / "content/docs/landing.md", page.read_text())
        result = run(hugo, site)
        require(result.returncode == 0, f"landing link fixture failed: {result.stdout}{result.stderr}", errors)
        if result.returncode == 0:
            html = (site / "public/zh/test/index.html").read_text()
            markdown = (site / "public/zh/test/index.md").read_text()
            standalone = (site / "public/zh/docs/landing/index.md").read_text()
            bundle = (site / "public/zh/docs/llms-full.txt").read_text()
            require(standalone.strip() in bundle and "[Anchor](#install)" in standalone,
                    "the section bundle lost its Landing page's published Markdown", errors)
            for target in ("#install", "/sub/zh/docs/", "?view=all", "/sub/zh/start/", "/sub/zh/data/", "/sub/zh/cards/"):
                require(f'href="{target}"' in html, f"landing HTML changed link {target}", errors)
                require(f"]({target})" in markdown, f"landing Markdown changed link {target}", errors)
            for label in ("安装文档", "发行说明", "/sub/zh/download/", "连接方法"):
                require(f'<span class="visually-hidden">{label}</span>' in html,
                        f"landing link lost the accessible name {label}", errors)
            require(">查看数据" in html, "metric lost its explicit action label", errors)
            require(not re.search(r"<h3>\s*</h3>", html), "blank title produced an empty heading", errors)
            cards_html = html.partition('class="td-landing-card-grid"')[2].partition("</section>")[0]
            require("IgnoredButton" not in cards_html and "td-landing-card-link" not in cards_html,
                    "landing cards emitted a bottom button row despite whole-card links", errors)
            require("td-landing-card__description" not in cards_html,
                    "header-only landing cards emitted an empty description container", errors)
            require("<h3>UnsafeCard</h3>" in cards_html,
                    "landing card with unsafe URL did not fall back to a plain heading", errors)
            require(not re.search(r"<a\b[^>]*>(?:(?!</a\b).)*<a\b", cards_html, re.S),
                    "landing card nested an anchor inside another anchor", errors)
            for output in (html, markdown):
                require("javascript:" not in output and "ZgotmplZ" not in output, "landing leaked an unsafe URL", errors)
            main = re.search(r"<main\b[^>]*>(.*?)</main>", html, re.S)
            require(main is not None and 'href=""' not in main.group(1) and "]()" not in markdown,
                    "landing turned an invalid target into a link to the current page", errors)
            require("unsupported URL scheme" in result.stdout + result.stderr, "landing unsafe URL emitted no warning", errors)
    return errors


def check_centered_hero(hugo: str) -> list[str]:
    errors: list[str] = []
    data = """sections:
  - type: hero
    key: centered
    data:
      title: Centered hero
      align: center
      actions:
        - {label: Continue, url: /docs/}
"""
    with tempfile.TemporaryDirectory(prefix="oink-landing-centered-hero-") as temp:
        site = Path(temp)
        create_site(site, data)
        result = run(hugo, site)
        if result.returncode != 0:
            errors.append(f"centered hero fixture failed: {result.stdout}{result.stderr}")
        else:
            source = (site / "public/test/index.html").read_text(encoding="utf-8")
            require("td-landing-hero--center" in source, "centered hero class is missing", errors)
            require("td-landing-hero--with-media" not in source, "centered hero rendered media", errors)
            require("Centered hero" in source and "Continue" in source, "centered hero lost its content", errors)
    return errors


def check_hero_preload(hugo: str) -> list[str]:
    errors: list[str] = []
    data = """sections:
  - {type: metrics, enabled: false}
  - type: hero
    data:
      image: {light: images/day.webp, dark: images/night.webp}
      media: {hide_below: ' md '}
"""
    with tempfile.TemporaryDirectory(prefix="oink-hero-preload-") as temp:
        site = Path(temp)
        create_site(site, data)
        config = (site / "hugo.yaml").read_text().replace("https://example.org/", "https://example.org/sub/")
        config = config.replace("page: [HTML]", "page: [HTML, print]")
        for mode in ("light", "dual", "override"):
            write(site / "hugo.yaml", config + f"    dark_mode: {str(mode != 'light').lower()}\n")
            if mode == "override":
                write(site / "layouts/_partials/landing/sections/hero.html", "<h1>Custom hero</h1>")
            result = run(hugo, site)
            if result.returncode:
                return [f"{mode} Hero preload build failed: {result.stdout}{result.stderr}"]
            head = (site / "public/test/index.html").read_text().partition("</head>")[0]
            printed = (site / "public/_print/test/index.html").read_text().partition("</head>")[0]
            require("day.webp" not in printed and "night.webp" not in printed, "Print hinted a Hero image", errors)
            if mode == "override":
                require("day.webp" not in head and "night.webp" not in head,
                        "consumer Hero override scheduled stock artwork", errors)
            elif mode == "light":
                require('href="/sub/images/day.webp" fetchpriority="high" media="(min-width: 768px)"' in head
                        and "night.webp" not in head, "fixed light Hero hinted the wrong resource", errors)
            else:
                require("dataset.bsTheme" in head and all(image in head for image in
                        ("/sub/images/day.webp", "/sub/images/night.webp", "(min-width: 768px)")),
                        "switchable Hero lost its deployment prefix, saved mode or viewport gate", errors)
    return errors


def check_preview_scopes(hugo: str) -> list[str]:
    errors: list[str] = []
    source_body = """- [ ] Review the preview

![Logo](/icons/logo.svg)

```bash {tab="Shell"}
echo preview
```
"""
    indented = "\n".join(f"        {line}" if line else "" for line in source_body.splitlines())
    data = f"""sections:
  - type: preview
    key: first
    data:
      title: First preview
      source: |
{indented}
  - type: preview
    key: second
    data:
      title: Second preview
      source: |
{indented}
"""
    with tempfile.TemporaryDirectory(prefix="oink-landing-preview-") as temp:
        site = Path(temp)
        create_site(site, data)
        config = (site / "hugo.yaml").read_text(encoding="utf-8")
        write(site / "hugo.yaml", config.replace("    pager_types: []", "    pager_types: []\n    image_zoom: true"))
        result = run(hugo, site)
        if result.returncode != 0:
            errors.append(f"Preview scope fixture failed: {result.stdout}{result.stderr}")
            return errors

        source = (site / "public/test/index.html").read_text(encoding="utf-8")
        ids = re.findall(r'\sid="([^"]+)"', source)
        code_ids = re.findall(r'id="(td-code-[^"]+)" data-td-code(?:\s|>)', source)
        require(source.count('class="td-landing-preview"') == 2, "Preview fixture lost a section", errors)
        require(len(ids) == len(set(ids)), "multiple Preview sections emitted duplicate IDs", errors)
        require(
            len(code_ids) == 2 and len(set(code_ids)) == 2,
            f"Preview code IDs are not uniquely scoped: {code_ids}",
            errors,
        )
        require(any("landing-preview-first" in value for value in code_ids), "first Preview scope is missing", errors)
        require(any("landing-preview-second" in value for value in code_ids), "second Preview scope is missing", errors)
        require(source.count("data-td-image-zoom") >= 2, "Preview images were not registered for Zoom", errors)
        require("data-td-image-zoom-dialog" in source, "Preview did not emit the Zoom dialog", errors)

        public = site / "public"
        require(bool(referenced_chunks(public, source)), "Preview fixture has no runtime chunks", errors)
        runtime = combined_source(public, source)
        for marker in ('input[type="checkbox"]', "data-td-image-zoom-dialog", "td-tabs:v1:"):
            require(marker in runtime, f"Preview runtime chunks lack {marker}", errors)
    return errors


def check_metric_display(hugo: str) -> list[str]:
    errors: list[str] = []
    data = """sections:
  - type: metrics
    key: animated
    data:
      animate: true
      items:
        - {value: 2189, compact: true, label: Stars}
        - {value: 32, suffix: '+', label: Languages}
        - {value: '12.50', prefix: '$', suffix: '/day', label: Cost}
  - type: metrics
    key: static
    data:
      items:
        - {value: 2189, compact: true, label: Stars}
        - {value: 32, suffix: '+', label: Languages}
        - {value: '12.50', prefix: '$', suffix: '/day', label: Cost}
"""
    with tempfile.TemporaryDirectory(prefix="oink-landing-metrics-") as temp:
        site = Path(temp)
        create_site(site, data)
        result = run(hugo, site)
        if result.returncode != 0:
            return [f"metric display fixture failed: {result.stdout}{result.stderr}"]
        source = (site / "public/test/index.html").read_text(encoding="utf-8")
        for display in ("2.2k", "32+", "$12.50/day"):
            require(unescape(source).count(f">{display}</strong>") == 2,
                    f"static and animated metrics disagree on {display}", errors)
            require(f'data-td-count-display="{display}"' in unescape(source),
                    f"animated metric lost its final display {display}", errors)
    return errors


def check_code_focus(hugo: str) -> list[str]:
    """Both line renderers expose HTML keyboard focus without changing Print."""
    errors: list[str] = []
    data = """sections:
  - type: capabilities
    data:
      items:
        - title: Repository server
          visual:
            type: code
            title: Local HTTP server
            lines:
              - {prefix: '$ ', text: 'python3 -m http.server 8080 --bind 127.0.0.1 --directory /srv/repo'}
  - type: code-plate
    data:
      title: Repository server
      lines:
        - {prefix: '$ ', text: 'python3 -m http.server 8080 --bind 127.0.0.1 --directory /srv/repo'}
"""
    with tempfile.TemporaryDirectory(prefix="td-landing-code-focus-") as temp:
        site = Path(temp)
        create_site(site, data)
        config = (site / "hugo.yaml").read_text(encoding="utf-8")
        write(site / "hugo.yaml", config.replace("page: [HTML]", "page: [HTML, print]"))
        result = run(hugo, site)
        if result.returncode != 0:
            return [f"landing code focus fixture failed: {result.stdout}{result.stderr}"]
        for output, relative in (
            ("HTML", "test/index.html"),
            ("Print", "_print/test/index.html"),
        ):
            path = site / "public" / relative
            require(path.exists(), f"landing code focus {output} output is missing", errors)
            if not path.exists():
                continue
            tags = re.findall(r"<pre\b([^>]*)>", path.read_text(encoding="utf-8"))
            require(len(tags) == 2, f"landing code focus {output} lost a line renderer", errors)
            for index, tag in enumerate(tags, 1):
                if output == "HTML":
                    require('tabindex="0"' in tag,
                            f"landing code renderer {index} lacks HTML keyboard focus", errors)
                else:
                    require("tabindex=" not in tag,
                            f"landing code renderer {index} added a Print focus target", errors)
    return errors


def check_capabilities_highlight(hugo: str) -> list[str]:
    """Exercise highlighted source, invalid inputs and static Print in the same item list."""
    errors: list[str] = []
    data = """sections:
  - type: capabilities
    data:
      items:
        - title: Python
          visual:
            type: code
            title: Python
            lang: python
            code: |
              import pystac
              cat = pystac.Catalog.from_file("<catalog>")
        - title: Plain fallback
          visual: {type: code, code: "  a < b", lang: [python]}
        - title: Map input
          visual: {type: code, code: {foo: bar}}
        - title: Null input
          visual: {type: code, code: null}
        - title: Blank input
          visual: {type: code, code: "   "}
"""
    with tempfile.TemporaryDirectory(prefix="td-landing-capabilities-highlight-") as temp:
        site = Path(temp)
        create_site(site, data)
        config = site / "hugo.yaml"
        write(config, config.read_text().replace("page: [HTML]", "page: [HTML, print]"))
        result = run(hugo, site)
        if result.returncode != 0:
            return [f"capabilities highlight fixture failed: {result.stdout}{result.stderr}"]
        source = (site / "public/test/index.html").read_text(encoding="utf-8")
        module = source.partition('<article class="td-landing-module">')[2].partition("</article>")[0]
        require('class="chroma"' in module,
                "capabilities code visual with code was not highlighted", errors)
        require('data-lang="python"' in module or "language-python" in module,
                "capabilities code visual lost its language", errors)
        require('<span class="kn">import</span>' in module,
                "capabilities code visual lost its Chroma tokens", errors)
        diagnostics = result.stdout + result.stderr
        for item, message in ((2, "visual.lang must be a string"), (3, "visual.code must be a string"),
                              (4, "visual.code must be a string"), (5, "visual.code must not be blank")):
            require(f"capabilities item {item} {message}" in diagnostics,
                    f"capabilities item {item} lost its input diagnostic", errors)
        printed = (site / "public/_print/test/index.html").read_text(encoding="utf-8")
        for label, html in (("HTML", source), ("Print", printed)):
            require(html.count('class="td-landing-codeplate"') == 2 and
                    all(title in html for title in ("Map input", "Null input", "Blank input")),
                    f"{label} must keep the invalid items' text and omit their plates", errors)
            require("&lt;catalog&gt;" in html and "  a &lt; b" in html,
                    f"{label} lost escaped source or indentation", errors)
        require('<pre><code>import pystac' in printed and
                all("tabindex=" not in tag for tag in re.findall(r"<pre\b[^>]*>", printed)),
                "Print must preserve source without an interactive focus target", errors)
    return errors


def check_rss(hugo: str) -> list[str]:
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="td-landing-components-landing-rss-") as temp:
        site = Path(temp)
        create_site(site, "sections:\n  - type: preview\n    data: {title: Preview, source: echo secret}\n")
        config = (site / "hugo.yaml").read_text(encoding="utf-8")
        write(
            site / "hugo.yaml",
            config.replace("disableKinds: [home, RSS,", "disableKinds: [").replace(
                "page: [HTML]", "page: [HTML, RSS]\n  section: [HTML, RSS]\n  home: [HTML, RSS]"
            ),
        )
        page = (site / "content/test.md").read_text(encoding="utf-8")
        write(site / "content/test.md", page.replace("landing: demo\n", "landing: demo\noutputs: [HTML, RSS]\n"))
        write(site / "content/section/_index.md", page)
        write(site / "content/section/child.md", "---\ntitle: Feed child\n---\n\nOrdinary child summary.\n")
        write(site / "content/_index.md", "---\ntitle: Home\nlayout: landing\nlanding: demo\n---\n")
        write(site / "data/home/en.yaml", "sections:\n  - type: markdown\n    data: {body: Home landing secret}\n")
        result = run(hugo, site)
        if result.returncode != 0:
            errors.append(f"landing RSS fixture failed: {result.stdout}{result.stderr}")
        else:
            for route in ("", "test", "section"):
                output = site / "public" / route / "index.xml"
                require(output.is_file() and output.stat().st_size > 0,
                        f"{route or 'home'} advertises a missing or empty Landing RSS output", errors)
                if not output.is_file() or not output.stat().st_size:
                    continue
                source = output.read_text(encoding="utf-8")
                try:
                    feed = ET.fromstring(source)
                except ET.ParseError as exc:
                    errors.append(f"{route or 'home'} Landing RSS is not XML: {exc}")
                    continue
                require(feed.tag == "rss" and feed.find("channel") is not None,
                        f"{route or 'home'} Landing RSS is not a feed document", errors)
                html = unescape((output.parent / "index.html").read_text(encoding="utf-8"))
                url = "https://example.org/" + (route + "/" if route else "") + "index.xml"
                require(f'type="application/rss+xml" href="{url}"' in html,
                        f"{route or 'home'} feed does not match HTML head discovery", errors)
                require(f'href="{url}"' in source, f"{route or 'home'} feed self URL drifted", errors)
                for marker in ("echo secret", "Home landing secret", "td-landing-", "data-td-landing"):
                    require(marker not in source, f"landing RSS leaked {marker}", errors)
                if route == "section":
                    require("Ordinary child summary." in source,
                            "Landing section RSS lost its ordinary child summaries", errors)
    return errors


class LandingCodeParser(HTMLParser):
    """Check each copy control against its enclosing block, not just any ID."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, dict[str, str | None]]] = []
        self.ids: list[str] = []
        self.code_ids: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.append(values["id"])
        if "data-td-code" in values:
            self.code_ids.append(values.get("id", ""))
            if not any("td-content" in (item.get("class") or "").split() for _, item in self.stack):
                self.errors.append(f"code block lacks content styles: {values.get('id')}")
        if "data-td-code-copy" in values:
            root = next((item for _, item in reversed(self.stack) if "data-td-code" in item), {})
            if values.get("data-td-code-target") != root.get("id"):
                self.errors.append("copy control targets a different code root")
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append((tag, values))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break


def check_markdown_scopes(hugo: str) -> list[str]:
    """Every independently rendered body, repeated item and marquee copy is local."""
    errors: list[str] = []
    body = '```text {title="same.txt" collapse="2"}\none\ntwo\nthree\nfour\n```\n'
    sections = [
        {"type": "markdown", "key": key, "data": {"body": body}}
        for key in ("first", "second")
    ]
    for kind, field in (("cards", "desc"), ("faq", "answer"), ("steps", "desc"), ("timeline", "desc")):
        sections.append({"type": kind, "key": kind, "data": {"items": [
            {"title": "Item", "question": "Question", "date": "2026", field: body},
            {"title": "Item", "question": "Question", "date": "2026", field: body},
        ]}})
    for kind, field in (("gallery", "desc"), ("testimonials", "quote")):
        for layout in ("grid", "marquee"):
            sections.append({"type": kind, "key": f"{kind}-{layout}", "data": {
                "layout": layout, "rows": 2, "items": [{"title": "Item", field: body}],
            }})
    sections.append({"type": "case-study", "key": "case", "data": {
        "quote": body, "source": "Fixture", "stats": [{"value": "1", "label": "Fixture"}],
    }})
    with tempfile.TemporaryDirectory(prefix="oink-landing-markdown-scopes-") as temporary:
        site = Path(temporary)
        create_site(site, json.dumps({"sections": sections}))
        config = (site / "hugo.yaml").read_text().replace("page: [HTML]", "page: [HTML, PRINT]")
        write(site / "hugo.yaml", config)
        result = run(hugo, site)
        if result.returncode:
            return [f"Landing Markdown scope fixture failed: {result.stdout}{result.stderr}"]
        previous: dict[str, list[str]] = {}
        for route in ("test/index.html", "_print/test/index.html"):
            parser = LandingCodeParser()
            parser.feed((site / "public" / route).read_text())
            errors.extend(f"{route}: {error}" for error in parser.errors)
            require(len(parser.code_ids) >= 15, f"{route} lost Markdown bodies", errors)
            require(len(parser.ids) == len(set(parser.ids)), f"{route} contains repeated generated IDs", errors)
            previous[route] = parser.code_ids
        # The same source/output must keep the same IDs on a fresh Hugo render.
        repeated = run(hugo, site)
        require(repeated.returncode == 0, "repeated Landing build failed", errors)
        if repeated.returncode == 0:
            for route, expected in previous.items():
                parser = LandingCodeParser()
                parser.feed((site / "public" / route).read_text())
                require(parser.code_ids == expected, f"{route} code scopes depend on render order", errors)
        # Explicit IDs stay authored, but collisions across separate RenderString
        # invocations must emit diagnostics and keep the page usable.
        authored = body.replace('title="same.txt"', 'id="authored" title="same.txt"')
        write(site / "data/landing/demo.yaml", json.dumps({"sections": [
            {"type": "markdown", "key": key, "data": {"body": authored}} for key in ("first", "second")
        ]}))
        collision = run(hugo, site)
        require(collision.returncode == 0 and 'duplicate id "authored"' in collision.stdout + collision.stderr,
                "Landing kept duplicate explicit code IDs across independent bodies", errors)
        if collision.returncode == 0:
            for route in ("test/index.html", "_print/test/index.html"):
                parser = LandingCodeParser()
                parser.feed((site / "public" / route).read_text())
                require("authored" in parser.code_ids,
                        f"{route} lost the authored code ID while reporting its collision", errors)
    return errors


def check_capabilities_preset_buttons(hugo: str) -> list[str]:
    """Offered capability preset tiles become buttons in HTML and static spans in Print."""
    errors: list[str] = []
    data = """sections:
  - type: capabilities
    data:
      items:
        - title: Visual styles
          visual:
            type: components
            aria_label: Choose a style
            items:
              - { icon: fa-solid fa-file-lines, title: Paper, detail: default, preset: paper }
              - { icon: fa-solid fa-layer-group, title: Slate, detail: technical, preset: slate }
              - { icon: fa-solid fa-terminal, title: Terminal, detail: unoffered, preset: terminal }
              - { icon: fa-solid fa-file, title: Typo, detail: unknown, preset: papr }
"""
    with tempfile.TemporaryDirectory(prefix="td-landing-preset-board-") as temp:
        site = Path(temp)
        create_site(site, data)
        config = (site / "hugo.yaml").read_text(encoding="utf-8")
        config = config.replace("[home, RSS", "[RSS").replace(
            "page: [HTML]", "home: [HTML, print, markdown]\n  page: [HTML, print, markdown]"
        ).replace("    pager_types: []", "    pager_types: []\n    preset_menu: [paper, slate]")
        write(site / "hugo.yaml", config)
        write(site / "data/home/en.yaml", data)
        result = run(hugo, site)
        if result.returncode != 0:
            return [f"preset board fixture failed: {result.stdout}{result.stderr}"]
        html = (site / "public/test/index.html").read_text(encoding="utf-8")
        require('role="group" aria-label="Choose a style"' in html, "preset board lacks group role", errors)
        require('data-td-preset-select="paper" aria-pressed="true"' in html, "default preset button not pressed", errors)
        require('data-td-preset-select="slate" aria-pressed="false"' in html, "secondary offered preset button missing", errors)
        require('data-td-preset-select="terminal"' not in html, "unoffered preset rendered a live button", errors)
        require('<span><i class="fa-solid fa-terminal" aria-hidden="true"></i><b>Terminal</b><small>unoffered</small></span>' in html,
                "unoffered preset did not degrade to static span", errors)
        for path in ("test", ""):
            print_html = (site / "public/_print" / path / "index.html").read_text(encoding="utf-8")
            markdown = (site / "public" / path / "index.md").read_text(encoding="utf-8")
            require("data-td-preset-select" not in print_html and "<button" not in print_html,
                    f"/{path} preset board emitted buttons in Print", errors)
            require("data-td-preset-select" not in markdown and "<button" not in markdown,
                    f"/{path} preset board leaked markup into Markdown", errors)
            for label, detail in (("Paper", "default"), ("Slate", "technical"),
                                  ("Terminal", "unoffered"), ("Typo", "unknown")):
                require(f"<b>{label}</b><small>{detail}</small>" in print_html,
                        f"/{path} Print lost the {label} preset tile", errors)
                require(f"  - {label} — {detail}" in markdown.splitlines(),
                        f"/{path} Markdown lost the {label} preset tile", errors)
        log = result.stdout + result.stderr
        require(log.count('capabilities tile preset "papr" is not a preset') == 1,
                "unknown tile preset did not warn exactly once", errors)
        require('<span><i class="fa-solid fa-file" aria-hidden="true"></i><b>Typo</b><small>unknown</small></span>' in html,
                "unknown tile preset did not stay a static span", errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hugo", default="hugo")
    parser.add_argument("--public", type=Path)
    args = parser.parse_args()

    if args.public is None:
        with tempfile.TemporaryDirectory(prefix="td-landing-components-landing-example-") as temp:
            public = Path(temp) / "public"
            result = run(args.hugo, FIXTURE, public)
            if result.returncode != 0:
                print("landing fixture failed to build:")
                print(result.stdout + result.stderr)
                return 1
            errors = check_example(public)
    else:
        errors = check_example(args.public)
    errors += (
        check_sources()
        + check_invalid(args.hugo)
        + check_localized_fields(args.hugo)
        + check_layout_controls(args.hugo)
        + check_centered_hero(args.hugo)
        + check_hero_preload(args.hugo)
        + check_link_boundaries(args.hugo)
        + check_preview_scopes(args.hugo)
        + check_metric_display(args.hugo)
        + check_rss(args.hugo)
        + check_markdown_scopes(args.hugo)
        + check_code_focus(args.hugo)
        + check_capabilities_highlight(args.hugo)
        + check_capabilities_preset_buttons(args.hugo)
    )
    if errors:
        print("landing checks failed:")
        for error in errors:
            print(f"  {error}")
        return 1
    print("landing checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
