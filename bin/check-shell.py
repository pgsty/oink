#!/usr/bin/env python3
"""Verify the navigation, page-end, and feedback contracts."""

from __future__ import annotations

import os
import json
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser

from stylesheet_tokens import check_bundle_tokens
from test_site import fixture_config_args, run_hugo_process
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def check_sources() -> list[str]:
    errors: list[str] = []
    for layout in (ROOT / "layouts").rglob("baseof*.html"):
        if ".print." in layout.name:
            continue
        source = layout.read_text()
        require('partial "ribbons.html"' in source
                and 'partial "navbar.html"' in source
                and source.index('partial "ribbons.html"') < source.index('partial "navbar.html"'),
                f"{layout.relative_to(ROOT)} must place ribbons.html before navbar.html", errors)
        require('partial "language-suggest.html"' not in source and 'partial "version-banner.html"' not in source,
                f"{layout.relative_to(ROOT)} must route language/version banners through ribbons.html", errors)
    ribbons_source = (ROOT / "layouts/_partials/ribbons.html").read_text()
    require(all(f'partial "{name}"' in ribbons_source for name in ("announcement.html", "language-suggest.html", "version-banner.html"))
            and ribbons_source.index('partial "announcement.html"') < ribbons_source.index('partial "language-suggest.html"')
            < ribbons_source.index('partial "version-banner.html"'),
            "layouts/_partials/ribbons.html must order announcement, language-suggest, and version-banner", errors)
    root_entries = (ROOT / "layouts/_partials/shell/root-menu-entries.html").read_text()
    root_roots = (ROOT / "layouts/_partials/shell/root-menu-roots.html").read_text()
    root_menu = (ROOT / "layouts/_partials/shell/root-menu.html").read_text()
    generic_tree = (ROOT / "layouts/_partials/shell/sidebar-tree.html").read_text()
    docs_tree = (ROOT / "layouts/_partials/shell/docs-sidebar-tree.html").read_text()
    sidebar = (ROOT / "layouts/_partials/shell/sidebar.html").read_text()
    generic_node = (ROOT / "layouts/_partials/shell/sidebar-tree-node.html").read_text()
    docs_node = (ROOT / "layouts/_partials/shell/docs-sidebar-node.html").read_text()
    sidebar_node = (ROOT / "layouts/_partials/shell/sidebar-node.html").read_text()
    sidebar_nav = (ROOT / "assets/js/sidebar-nav.js").read_text()
    sidebar_state = (ROOT / "assets/js/sidebar-state.js").read_text()
    shell_js = (ROOT / "assets/js/docs-shell.js").read_text()
    scripts = (ROOT / "layouts/_partials/scripts.html").read_text()
    require(scripts.index('js/sidebar-state.js') < scripts.index('js/sidebar-nav.js'),
            "disclosure controller must load before cached-path hydration", errors)
    require("OinkSidebar.setExpanded" in sidebar_nav and "OinkSidebar.setExpanded" in shell_js
            and "oink:sidebar-disclosure" in sidebar_state
            and "function initTreeToggles" not in shell_js,
            "sidebar disclosure writers bypass their committed-state controller", errors)
    page_end = (ROOT / "layouts/_partials/page-end.html").read_text()
    annotation = (ROOT / "layouts/_partials/page-annotation.html").read_text()
    pager = (ROOT / "layouts/_partials/pager.html").read_text()
    pager_styles = (ROOT / "assets/css/td/pager.css").read_text()
    content_styles = (ROOT / "assets/css/td/content.css").read_text()
    comments_styles = (ROOT / "assets/css/td/giscus.css").read_text()
    blog_list = (ROOT / "layouts/blog/list.html").read_text()
    blog_presentation = (ROOT / "layouts/_partials/shell/blog-index-presentation.html").read_text()
    blog_state = (ROOT / "layouts/_partials/shell/blog-index-state.html").read_text()
    blog_card = (ROOT / "layouts/_partials/shell/blog-card.html").read_text()
    blog_styles = (ROOT / "assets/css/td/shell/blog.css").read_text()
    page_context_styles = (ROOT / "assets/css/td/shell/page-context.css").read_text()
    breadcrumb_state = (ROOT / "layouts/_partials/shell/breadcrumb-enabled.html").read_text()
    sidebar_panel = (ROOT / "layouts/_partials/shell/sidebar-panel.html").read_text()
    footer_line = (ROOT / "layouts/_partials/shell/footer-line.html").read_text()
    keyboard_help = (ROOT / "layouts/_partials/shell/keyboard-help.html").read_text()
    subnav = (ROOT / "layouts/_partials/shell/subnav.html").read_text()
    sidebar_styles = (ROOT / "assets/css/td/shell/sidebar.css").read_text()
    keyboard_styles = (ROOT / "assets/css/td/shell/kbd-nav.css").read_text()
    language_styles = (ROOT / "assets/css/td/language-selector.css").read_text()
    layout_styles = (ROOT / "assets/css/td/shell/layout.css").read_text()
    toc_styles = (ROOT / "assets/css/td/shell/toc.css").read_text()
    toc_aside = (ROOT / "layouts/_partials/shell/toc-aside.html").read_text()
    navbar_styles = (ROOT / "assets/css/td/site-navbar.css").read_text()
    footer_styles = (ROOT / "assets/css/td/footer.css").read_text()
    navbar_item = (ROOT / "layouts/_partials/navbar-item.html").read_text()
    navbar_groups = (ROOT / "layouts/_partials/navbar-group-items.html").read_text()
    taxonomy = (ROOT / "layouts/_partials/navbar-taxonomy-tags.html").read_text()
    feedback = (ROOT / "layouts/_partials/feedback.html").read_text()
    feedback_js = (ROOT / "assets/js/feedback.js").read_text()
    giscus = (ROOT / "layouts/_partials/giscus.html").read_text()
    keyboard = (ROOT / "assets/js/keyboard-nav.js").read_text()
    navbar = (ROOT / "layouts/_partials/navbar.html").read_text()
    version = (ROOT / "layouts/_partials/navbar-version-selector.html").read_text()
    icons = (ROOT / "layouts/_partials/shell/icon.html").read_text()
    actions_context = (ROOT / "layouts/_partials/actions/context.html").read_text()
    shell_tokens = (ROOT / "assets/css/td/shell/tokens.css").read_text()
    title_menu = (ROOT / "layouts/_partials/actions/title-menu.html").read_text()

    for marker in ("Home.Sections.ByWeight", 'Params.sidebar_root_for', "sidebar_root_menu"):
        require(marker in root_roots, f"root set lost {marker}", errors)
    require('partial "shell/sidebar-root.html"' in root_entries
            and 'partialCached "shell/root-menu-roots.html"' in root_entries,
            "root set lost page resolution or site-level caching", errors)
    require('eq (len $entries) 1' in root_menu and "td-shell-root--static" in root_menu,
            "one-root switcher is not a static link", errors)
    require("td-shell-tree__item--rootless" not in sidebar_node,
            "generic sidebar still removes its root row", errors)
    require('isset $s.Params "sidebar_root_link_self"' in sidebar_node
            and '"front matter sidebar_root_link_self must be a boolean' in sidebar_node
            and "$rootLinkSelf := true" in sidebar_node,
            "self-root links do not default to their own landing with an explicit legacy escape", errors)
    require('"node" (dict "page" $sidebarRootPage' in docs_tree,
            "explicit docs sidebar does not prepend a missing root row", errors)
    # check-reading.py exercises root inclusion and scoped explicit order in
    # rendered sidebars, pagers and navigation JSON (including custom URLs).
    require(all('data-td-sidebar-hydrate-active' in source and "d-none" not in source
                for source in (generic_tree, docs_tree)),
            "a cached sidebar is hidden until JavaScript instead of exposing a hydration marker", errors)
    require('$rootKey $language $compact $foldable $expandLevels $overflow' in sidebar
            and '$rootKey $language $foldable $overflow' in sidebar,
            "sidebar cache variants omit an output-affecting page setting", errors)
    require('$pageSpecific' in sidebar and '(not $pageSpecific)' in sidebar
            and 'eq .Type "book"' in sidebar and '"sidebar_headings"' in sidebar,
            "page-specific Book headings do not bypass the shared sidebar cache", errors)
    require(all('ui-param.html' not in source for source in
                (generic_tree, generic_node, docs_tree, docs_node, sidebar_node)),
            "a cached sidebar walker still resolves a page-effective setting per node", errors)
    require("hasAttribute('data-td-sidebar-hydrate-active')" in sidebar_nav
            and "removeAttribute('data-td-sidebar-hydrate-active')" in sidebar_nav
            and "classList.remove('td-shell-tree__item--hidden')" in sidebar_nav
            and "classList.contains('d-none')" not in sidebar_nav,
            "cached-sidebar hydration does not use its marker or reveal the active path", errors)

    require('partial "page-meta-lastmod.html"' in annotation,
            "annotation lost the legacy consumer override", errors)
    for template in (
        "layouts/_td-content.html",
        "layouts/docs/list.html",
        "layouts/book/list.html",
        "layouts/swagger/list.html",
        "layouts/blog/_td-content.html",
        "layouts/blog/list.html",
    ):
        require('partial "page-end.html"' in (ROOT / template).read_text(),
                f"{template} bypasses page-end", errors)

    # Two text links, title only: "← previous" at the start, "next →" at the
    # end, each capped at half the row and truncated with an ellipsis.
    require("td-pager__summary" not in pager and "td-pager__card" not in pager,
            "pager regressed to description cards", errors)
    require('class="td-pager__link td-pager__link--prev"' in pager
            and 'class="td-pager__link td-pager__link--next"' in pager
            and 'title="{{ .LinkTitle }}"' in pager
            and pager.count("td-pager__arrow") == 2,
            "pager links lost their arrow/title/full-title structure", errors)
    for key in ("ui_pager_prev", "ui_pager_next"):
        require('aria-label="{{ T "' + key + '" }} - {{ .LinkTitle }}"' in pager,
                f"{key} must announce the link title visible in the pager", errors)
    require(".td-page-end > .td-pager:first-child" in pager_styles,
            "a pager that opens the page end lost its separating rule", errors)
    # The prev/next placement must stay logical properties: the Playwright
    # geometry proof runs LTR only, so RTL correctness is guaranteed here, by
    # construction, not by measurement.
    require("margin-inline-end: auto" in pager_styles
            and "margin-inline-start: auto" in pager_styles
            and "margin-left" not in pager_styles
            and "margin-right" not in pager_styles,
            "pager edges are no longer placed with logical properties (RTL)", errors)
    require(".td-pager + .td-comments" in comments_styles,
            "pager-to-discussion spacing is no longer compact", errors)
    require("display: table" in content_styles and "margin-block-end: 1rem" in content_styles,
            "Markdown tables no longer fill their viewport or separate following prose", errors)
    require("not $.IsPage" in breadcrumb_state and ".IsHome" in breadcrumb_state,
            "top-level nodes no longer suppress their redundant breadcrumb", errors)
    require("td-shell-topline--actions-only" in page_context_styles
            and "height: 0" in page_context_styles
            and "td-shell-topline--actions-only" in (ROOT / "layouts/_partials/shell/article-topline.html").read_text(),
            "breadcrumb-free roots no longer lift their title while pinning actions", errors)
    require("flex-wrap: wrap" in page_context_styles and "overflow-wrap: anywhere" in page_context_styles
            and "calc(100vw - 2rem)" in page_context_styles
            and "width: max-content" in page_context_styles,
            "page context must reflow long breadcrumbs and keep the action menu within the viewport", errors)
    search_index = sidebar_panel.index('class="td-shell-iconbtn td-shell-sidebar__search"')
    collapse_index = sidebar_panel.index('class="td-shell-iconbtn td-shell-sidebar__collapse"')
    require(search_index < collapse_index,
            "desktop sidebar search no longer precedes the collapse action", errors)
    require("if and $navbar $localSearch" not in sidebar_panel,
            "desktop sidebar search is still coupled to navbar rendering", errors)
    require("td-shell-search-btn--drawer" in sidebar_panel
            and '<kbd>/</kbd>' in sidebar_panel,
            "mobile drawer no longer renders the full slash-hint search field", errors)
    require('"search" "subnav-search"' in subnav
            and '"menu" "subnav-menu"' in subnav
            and subnav.index('data-td-shell-search-open')
            < subnav.index('data-td-shell-drawer-open'),
            "navbar-off mobile bar lost its search-before-menu contract", errors)
    require('class="td-shell-subnav__menu"' in subnav
            and 'partial "navbar-entry-link.html"' in subnav,
            "navbar-off mobile bar lost its content-generated center menu", errors)
    footer_order = [
        footer_line.index('partial "navbar-role-selector.html"'),
        footer_line.index('partial "language-selector.html"'),
        footer_line.index('partial "navbar-version-selector.html"'),
        footer_line.index("td-shell-footline__theme"),
        footer_line.index('partial "shell/keyboard-help.html"'),
        footer_line.index("td-shell-footline__toggle"),
    ]
    require(footer_order == sorted(footer_order),
            "bottom bar order is not role/language/version/theme/help/collapse", errors)
    require("td-shell-sidebar__footer" not in sidebar_panel
            and "td-shell-sidebar__footer" not in sidebar_styles
            and 'aria-label="GitHub"' not in footer_line,
            "sidebar or bottom bar still carries the retired utility/GitHub dock", errors)
    divider_label = css_family(sidebar_styles, ".td-shell-tree__heading-label")
    require("padding-inline" in divider_label and "--td-shell-indent" in divider_label,
            "static sidebar labels must follow the navigation depth in both directions", errors)
    divider_weight = re.search(r"font-weight:\s*(\d+)", divider_label)
    require(divider_weight is not None and int(divider_weight.group(1)) % 100 == 0,
            "static sidebar labels need a named weight; an in-between one resolves to a different face per script", errors)
    divider_rest = re.search(r"padding-block:\s*([\d.]+)em;",
                             css_family(sidebar_styles, ".td-shell-tree__heading"))
    divider_lead = re.search(r"padding-block-start:\s*([\d.]+)em;",
                             css_family(sidebar_styles, ".td-shell-tree__item + .td-shell-tree__heading"))
    require(divider_rest is not None and divider_lead is not None
            and 0 < float(divider_rest.group(1)) < 1 < float(divider_lead.group(1)),
            "a divider after another row needs more than an em above it and a short gap below", errors)
    require(".td-shell-tree__list--2 > li:not(.td-shell-tree__heading)::before" in sidebar_styles
            and ".td-shell-tree__list--2::before" not in sidebar_styles,
            "the sidebar rail must break at a static label instead of running past it", errors)
    # The theme color's own docstring lists "the section's own mark in the root
    # switcher" among the surfaces it owns. The open list colours each root from
    # its own section; the closed trigger shows the root the reader is already
    # in, so it reads the page's accent rather than the brand link colour. It
    # must stay scoped to the trigger: setting it on the shared icon class would
    # give a colourless root the accent of whichever section happens to be open.
    require(".td-shell-root__trigger > .td-shell-root__icon" in sidebar_styles
            and re.search(r"\.td-shell-root__trigger > \.td-shell-root__icon \{\s*"
                          r"color: var\(--td-accent\);", sidebar_styles)
            and ".td-shell-root__item.td-section-tint .td-shell-root__icon" in sidebar_styles
            # Reverting or moving the rule is not the only way back to the bug:
            # a second `--td-accent` on the bare icon class would satisfy every
            # condition above and still paint a colourless root with whichever
            # section is open. The shared class must never name the accent.
            and "--td-accent" not in css_family(sidebar_styles, ".td-shell-root__icon"),
            "the closed root switcher stopped following the section's theme color, "
            "or its mark leaked onto every root in the open list", errors)
    # A selected row's ink follows the same accent its ground already does, and
    # it travels as a token so the row decides and the link reads -- no rule in
    # this file has to outrank another to say it. The root row is a place, not a
    # link to one: it keeps body colour like every other top-level row, and
    # carries the section's colour on its mark instead, matching the switcher
    # directly above it.
    require("--td-shell-row-selected-fg: var(--td-accent)" in sidebar_styles
            and "color: var(--td-shell-row-selected-fg)" in sidebar_styles
            and "color: var(--td-shell-primary);" not in css_family(sidebar_styles, ".td-shell-tree__row")
            and "--td-shell-row-selected-fg: var(--bs-body-color)" in css_family(sidebar_styles, ".td-shell-tree__row--root"),
            "the selected sidebar row stopped following the section's theme color, "
            "or the root row went back to reading as a link", errors)
    require("color: var(--td-accent)" in css_family(sidebar_styles, ".td-shell-tree__row--root"),
            "the root row's mark no longer carries the section's own color", errors)
    # Every other mark that answers "where am I" follows the section too: the
    # rail down an open branch, and the tick beside the root the reader is in.
    # `.td-shell-root__icon`'s own brand default is deliberate and stays -- it
    # is what a root with no color of its own shows in the open list.
    require("background: var(--td-accent)" in css_block(
                sidebar_styles, ".td-shell-tree__list--2 .td-shell-tree__row.td-shell-active::before {")
            and "color: var(--td-accent)" in css_family(sidebar_styles, ".td-shell-root__check"),
            "a sidebar selected-state mark went back to the brand color instead of "
            "the section's", errors)
    require('"icon" "shell"' in footer_line
            and '"mode" "list"' not in footer_line
            and ".td-shell-footline .td-language-selector--menu" in language_styles
            and "inset-inline-end: 0" in language_styles,
            "bottom-bar language control is expanded or no longer opens upward", errors)
    appearance = (ROOT / "layouts/_partials/shell/appearance-menu.html").read_text()
    require('shell/appearance-menu.html' in footer_line
            and 'type="radio"' in appearance and '<fieldset' in appearance
            and 'slice "light" "sun"' in appearance and 'slice "dark" "moon"' in appearance
            and 'slice "auto" "contrast"' in appearance,
            "bottom-bar Appearance control lost its native three-mode group", errors)
    # Hover previews the full 3-group sheet; clicking ? (or pressing ') opens
    # it as a centered modal dialog. The sheet is cached per language, reused
    # inside a hidden template on footerless pages, and dimmed per page at runtime.
    require('data-td-nav-hover-open' in keyboard_help
            and 'class="td-kbd-sequence"' in keyboard_help
            and 'data-td-close-label=' in keyboard_help
            and 'data-td-unavailable-label=' in keyboard_help
            and 'aria-keyshortcuts="\'"' in keyboard_help
            and 'td-shell-keyboard-help__body' in keyboard_help
            and '<template data-td-keyboard-help-source>' in keyboard_help
            and 'partialCached "shell/keyboard-help.html" (dict "page" . "mode" "sheet") .Site.Language.Lang' in keyboard_help
            and all(f'(dict "id" "{group}" "title" (T "ui_shortcut_group_{group}")' in keyboard_help
                    for group in ("navigation", "actions", "view"))
            and 'data-td-shortcut="{{ .id }}"' in keyboard_help,
            "bottom-bar shortcut help lost its full hover sheet or the cached three-group sheet", errors)
    require(".td-shell-keyboard-help__row.td-is-unavailable" in keyboard_styles
            and "repeat(auto-fit, minmax(16.5rem, 1fr))" in keyboard_styles
            and "td-shell-keyboard-dialog--split" not in keyboard_styles,
            "the shortcut sheet no longer dims unavailable rows or lays its groups out side by side", errors)
    # One icon system in the shell chrome: shell/icon.html dispenses Font Awesome
    # glyphs under role-named classes, version controls take theirs from it, and
    # the page action menu takes action icons from the registry rather than a
    # second hand-written mapping. Glyph choices themselves are not contract.
    require('<i class="td-shell-icon td-shell-icon--{{ $name }}' in icons and "<svg" not in icons
            and "--td-shell-icon-size" in shell_tokens,
            "shell/icon.html no longer dispenses a single Font Awesome icon system", errors)
    require('shell/icon.html' in version and 'shell/icon.html' in navbar
            and 'class="fa-' not in version and '<i class="fa-solid fa-code' not in navbar,
            "version controls no longer take their icon from the shell dispenser", errors)
    require(all(f"$byID.{action}.icon" in title_menu for action in (
                "copy_markdown", "view_markdown", "view_history", "edit_page",
                "create_child_page", "create_issue", "create_project_issue", "print_section"))
            and 'shell/icon.html" "copy"' not in title_menu,
            "page action menu no longer takes action icons from the registry", errors)
    # Repository actions, navbar repo link, and commit provenance share one
    # multi-forge resolver and validate every external URL via content/url.html.
    repo_endpoint = (ROOT / "layouts/_partials/actions/repo-endpoint.html").read_text()
    repo_template = (ROOT / "layouts/_partials/actions/repo-template.html").read_text()
    repo_links = (ROOT / "layouts/_partials/actions/repo-links.html").read_text()
    shell_config = (ROOT / "layouts/_partials/shell/config.html").read_text()
    annotation_items = (ROOT / "layouts/_partials/annotation-items.html").read_text()
    require(all('partial "content/url.html"' in partial for partial in (repo_endpoint, repo_template, repo_links))
            and 'partialCached "actions/repo-config.html"' in navbar
            and 'partialCached "actions/repo-site-config.html"' in shell_config
            and '$repo.label' in navbar
            and '$repo.iconKey' in navbar
            and '"/commit/%s"' not in annotation_items
            and 'partialCached "actions/page-urls.html"' in annotation_items
            and all(key in icons for key in ('"github"', '"gitlab"', '"gitee"', '"git"')),
            "multi-forge repository links bypassed the shared resolver, URL policy, or shell icon dispenser", errors)
    require("if not $hasToc" in toc_aside
            and "quickLinks" not in toc_aside
            and "td-shell-quick-theme" not in toc_aside
            and 'aria-label="GitHub"' not in toc_aside,
            "right TOC rail duplicated the sidebar utility controls", errors)
    alignment = "var(--td-shell-nav-h) + var(--td-shell-content-top, 2.5rem)"
    require(alignment in layout_styles and alignment in toc_styles,
            "collapsed rail controls no longer align with the article topline", errors)
    # The drawer scrim covers the phone viewport even while closed. Only the
    # open state may blur, and closing keeps the blur until the fade ends.
    closed_scrim = css_block(layout_styles, ".td-shell-drawer-backdrop {")
    open_scrim = css_block(layout_styles, "[data-td-shell-drawer='open'] .td-shell-drawer-backdrop {")
    require(not re.search(r"^\s*(?:-webkit-)?backdrop-filter:", closed_scrim, re.M)
            and "backdrop-filter 0s linear var(--td-motion-duration-slow)" in closed_scrim
            and "opacity: 0" in closed_scrim,
            "the closed drawer scrim keeps a full-viewport blur, or closing no longer holds it through the fade", errors)
    require("backdrop-filter: blur(4px)" in open_scrim
            and "-webkit-backdrop-filter: blur(4px)" in open_scrim
            and "transition-delay: 0s" in open_scrim,
            "the open drawer scrim lost its blur or delays it", errors)
    require("typeof IntersectionObserver === 'function'" in shell_js
            and "typeof ResizeObserver === 'function'" in shell_js,
            "the shell must finish startup when browser observers are unavailable", errors)
    require("box-sizing: border-box" in css_block(sidebar_styles, ".td-shell-sidebar__header-row .DocSearch-Button {")
            and "z-index:" in css_block(sidebar_styles, "[data-td-shell-drawer='open'] .DocSearch-Container {")
            and "DocSearch--active" in shell_js,
            "DocSearch must fit the sidebar and take focus above its drawer", errors)
    require(not re.search(r"\b(?:width|flex-basis)\s+var\(--td-motion-", toc_styles),
            "responsive TOC widths must not animate and make the article rebound during resizing", errors)
    fixed_toc = "\n".join(re.findall(r"^\s*\.td-shell-toc__panel \{[^{}]*\}", toc_styles, re.M))
    flow_toc = css_block(toc_styles, "  .td-shell-layout--toc-flow .td-shell-toc__panel {")
    require("inset-block-end: var(--td-shell-footer-offset, 0px)" in fixed_toc
            and "position: sticky" in flow_toc
            and "inset-block-end: auto" in flow_toc,
            "fixed TOC must avoid the visible footer while flow keeps its sticky boundary", errors)
    require("@media (min-width: 768px) and (hover: hover) and (pointer: fine)" in navbar_styles,
            "drawer-width viewports no longer disable auto-hide", errors)
    require("@media (max-width: 767.98px)" in navbar_styles
            and "html[data-td-kbd-zen] .td-navbar-autohide" in navbar_styles
            and "--td-shell-nav-h: 50px" in navbar_styles,
            "the phone tier no longer overrides every navbar hiding state", errors)
    require("html[data-td-kbd-zen] .td-shell-subnav" in keyboard_styles
            and "display: grid" in keyboard_styles,
            "navbar-off phone chrome can still disappear in reading mode", errors)
    require("grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr)" in navbar_styles
            and ".td-site-header .td-nav-menu-zone" in navbar_styles
            and "margin-inline-start: auto" not in navbar_styles,
            "compact navbar no longer true-centers its generated menu", errors)
    require("> .td-nav-version-menu" in navbar_styles
            and "> .td-nav-github" in navbar_styles
            and ".td-site-header .td-site-drawer-toggle {\n    display: inline-flex;\n  }"
            in navbar_styles,
            "phone navbar no longer reduces its utility edge to search and a drawer entry", errors)
    require(".td-nav-alt-site > span" in navbar_styles
            and ".td-nav-github .td-nav-count" in navbar_styles
            and "white-space: nowrap" in navbar_styles,
            "compact navbar labels can wrap or crowd the icon tier", errors)
    navbar_template = (ROOT / "layouts/_partials/navbar.html").read_text()
    navbar_script = (ROOT / "assets/js/navbar-menu.js").read_text()
    require("flex-wrap: nowrap" in navbar_styles
            and "data-td-nav-compact='icons'" in navbar_styles
            and "[data-td-nav-overflowed]" in navbar_styles
            and ".td-nav-overflow__panel" in navbar_styles
            and "data-td-nav-overflow" in navbar_template
            and 'T "ui_nav_more"' in navbar_template
            and "initNavbarOverflow" in navbar_script,
            "navbar no longer enforces single-line progressive icon collapse and overflow disclosure", errors)
    require("html:not([data-td-shell-sidebar='collapsed'])" in navbar_styles
            and "body.td-shell-chrome--navbar:has(#td-shell-sidebar)" in navbar_styles
            and "visibility: hidden" in navbar_styles,
            "the sidebar-covered navbar Home link can remain in the desktop focus order", errors)
    require(".td-navbar-autohide::before" in navbar_styles
            and "--td-navbar-reveal-inset: 64px" in navbar_styles
            and "--td-navbar-reveal-height: 60%" in navbar_styles
            and "pointer-events: none" in navbar_styles,
            "navbar reveal strip no longer reserves its corner exclusion zones", errors)
    autohide_tier = navbar_styles.split(
        "@media (min-width: 768px) and (hover: hover) and (pointer: fine)", 1
    )
    autohide_slice = autohide_tier[1].split("@media", 1)[0] if len(autohide_tier) == 2 else ""
    require("position: sticky" in autohide_slice
            and "opacity: 0" in autohide_slice
            and "--td-shell-nav-h: 0px" not in autohide_slice
            and "body.td-shell-chrome--hero > .td-navbar-autohide" in autohide_slice
            and "html:has(body.td-shell-chrome--navbar > .td-navbar-autohide)"
            not in navbar_styles,
            "the hidden navbar must keep its sticky slot, fade in place, and "
            "step aside on hero pages", errors)
    require('$taxonomyPage' in navbar_item and 'Kind "taxonomy"' in navbar_item
            and 'partialCached "navbar-taxonomy-tags.html"' in navbar_item
            and ".Site.LanguagePrefix" in navbar_item,
            "taxonomy entries are not promoted to navbar panels", errors)
    entry_link = (ROOT / "layouts/_partials/navbar-entry-link.html").read_text()
    require("the columns parameter is retired" in navbar_item
            and "td-nav-menu__panel--mega" not in navbar_item
            and "data-td-navbar-columns" not in navbar_item,
            "retired navbar columns must warn and keep the single column", errors)
    require("showDescription" not in entry_link
            and "td-navbar-entry__description" not in entry_link
            and "showDescription" not in navbar_groups,
            "navbar rows must stay one icon and one title, never a description", errors)
    require(".td-nav-menu__panel--mega" not in navbar_styles
            and ".td-navbar-entry__description" not in navbar_styles
            and "min-width: 230px" in navbar_styles,
            "single-column panel styles regressed toward the mega panel", errors)
    require(".ByCount" in taxonomy and "td-navbar-taxonomy-tag__count" in taxonomy,
            "taxonomy panel lost count-descending tag chips", errors)
    require("flex-wrap: wrap" in navbar_styles and "flex-wrap: wrap" in blog_styles,
            "navbar or right-rail taxonomy terms are no longer tag clouds", errors)
    require(".td-nav-menu__panel--taxonomy" in navbar_styles
            and "inset-inline: 16px" in navbar_styles,
            "compact taxonomy cloud is no longer constrained to the viewport", errors)
    require(".td-site-footer__column" in footer_styles and "padding-inline-start: 10px" in footer_styles,
            "fat-footer navigation columns lost their start padding", errors)
    require(all(marker in feedback for marker in (
                'data-td-feedback-choice="solved"',
                'data-td-feedback-choice="not_solved"',
                "data-td-feedback-reason",
                "data-td-feedback-change",
                'href="#td-comments"',
            )) and "textarea" not in feedback and "data-endpoint" not in feedback,
            "feedback is no longer the one-click structured contract", errors)
    require(all(marker in feedback_js for marker in (
                "docs_feedback",
                "page_path",
                "language",
                "refinement: true",
            )) and "fetch(" not in feedback_js and "message" not in feedback_js,
            "feedback runtime collects more than structured analytics", errors)
    require('id="td-comments"' in giscus,
            "detailed feedback no longer has a stable Giscus target", errors)
    require("if (key === 'x') return cycleLanguage(event);" in keyboard
            and "key === 'l' || key === 'x'" not in keyboard,
            "x alone no longer cycles the language", errors)
    require("if (hasReadingShortcuts() && key === 'z') {" in keyboard
            and "key === 'h' || key === 'z'" not in keyboard,
            "z alone no longer toggles Zen Mode", errors)
    require("if (key === 'l') return cycleBlogLayout(event);" in keyboard
            and "data-td-blog-index-toggle" in keyboard,
            "l no longer switches the blog index layout form", errors)
    require("if (key === ';') return cycleExpoMode(event);" in keyboard
            and "if (key === ',' || key === '<') return adjustExpoSize(event, -1);" in keyboard
            and "if (key === '.' || key === '>') return adjustExpoSize(event, 1);" in keyboard,
            "; or ,/< ./> no longer drive Expo album layout and size controls", errors)
    require("if (key === \"'\" && !event.repeat) return openHelp(event);" in keyboard
            and "data-td-keyboard-dialog" in keyboard,
            "' no longer toggles the shortcut help dialog", errors)
    require("if (key === 'h') return openHistory(event);" in keyboard
            and "if (key === 'g') return goHome(event);" in keyboard
            and "if (key === 'c') return cycleRole(event) || openPalette(event, true);" in keyboard
            and "if (key === 'v') return openCompare(event, 'version') || cycleChoice(event, 'switch_version');" in keyboard
            and "if (key === 'o') return toggleAll(event);" in keyboard
            and "if (key === '-') return adjustWidth(event, -1);" in keyboard,
            "H, G, C, V, O or -/= no longer reach history, home, roles, version Duo View, fold-all or the reading width", errors)
    require("if (key === 't') return cyclePreset(event);" in keyboard
            and "actions.run('switch_preset'" in keyboard,
            "t no longer steps through the offered presets", errors)
    require("if (key === 'y') return cycleTheme(event);" in keyboard
            and "['light', 'dark', 'auto']" in keyboard,
            "y no longer cycles light, dark, and system color modes", errors)
    # Blog form and width remain page-overridable parameters.
    require('partial "ui-param.html" (dict "page" . "key" "blog_index")' in blog_presentation
            and 'partial "ui-param.html" (dict "page" . "key" "blog_index_columns")' in blog_state,
            "blog index form or column count is not a ui-param with a front matter override", errors)
    require('"allowed" (slice "list" "cards" "table" "gallery")' in blog_presentation
            and '"key" "params.ui.blog_index"' in blog_presentation
            and '"fallback" "list"' in blog_presentation,
            "blog index form is not validated against its enum with a documented fallback", errors)

    # The switch renders every form and records the published default.
    gate = (ROOT / "layouts/_partials/shell/blog-index-toggle.html").read_text()
    title_menu_source = (ROOT / "layouts/_partials/actions/title-menu.html").read_text()
    prepaint = (ROOT / "layouts/_partials/shell/prepaint.html").read_text()
    shell_js = (ROOT / "assets/js/docs-shell.js").read_text()
    require('"key" "params.ui.blog_index_toggle"' in gate and '"fallback" false' in gate,
            "the index switch is not an opt-in parameter with a documented fallback", errors)
    require('eq $page.Kind "section"' in gate and "not $page.Layout" in gate,
            "the index switch is offered where blog/list.html does not render", errors)
    require('data-td-blog-form="cards"' in blog_list and 'data-td-blog-form="list"' in blog_list
            and 'data-td-blog-form="table"' in blog_list
            and 'data-td-blog-default="{{ $mode }}"' in blog_list
            and 'or (eq $mode "cards") $toggle' in blog_list
            and 'or (eq $mode "list") $toggle' in blog_list
            and 'or (eq $mode "table") $toggle' in blog_list
            and 'or (ne $mode "table") $toggle' in blog_list,
            "the index does not render every form for the switch, or lost its published default", errors)
    require("$tablePages = $blogPages.ByDate.Reverse" in blog_list
            and "$tablePages = $pager.Pages" not in blog_list
            and "PageGroups" not in blog_list,
            "table view must always list the complete unpaginated section, "
            "or the flat list regrew year groups", errors)
    require(title_menu_source.index("data-td-blog-index-toggle")
            < title_menu_source.index('title="RSS"'),
            "the index switch is no longer left of the feed button", errors)
    require("hidden" in title_menu_source.split("data-td-blog-index-toggle")[0].rsplit("<button", 1)[-1],
            "the index switch is not hidden until the runtime reveals it", errors)
    require("td-blog-index" in prepaint,
            "the reader's index form is not restored before the first paint", errors)
    require('data-td-blog-forms="all"' in blog_list
            and "{{ if $toggle }}" in blog_list,
            "the index no longer marks which forms it published", errors)
    reader_choice = [line for line in blog_styles.splitlines()
                     if line.startswith("html[data-td-blog-index=")
                     and ".td-blog-posts" in line]
    require(len(reader_choice) >= 4
            and all("[data-td-blog-forms='all']" in line for line in reader_choice),
            "a stored index form can hide the only form a section published", errors)
    require("data-td-blog-index-toggle" in shell_js and "toggle.hidden = false" in shell_js
            and "['list', 'cards', 'table', 'gallery']" in shell_js,
            "the shell runtime does not claim the index switch or lost its cycle order", errors)
    require('class="td-content-cards td-blog-cards"' in blog_list
            and "--td-card-columns:" in blog_list,
            "blog card index does not reuse the shared card grid", errors)
    require('.Fill "640x360 Center"' in blog_card
            and "reflect.IsImageResourceProcessable" in blog_card,
            "blog card does not put a processable lead image through Hugo", errors)
    require('target="_blank"' in blog_card and 'rel="noopener"' in blog_card
            and "fa-arrow-up-right-from-square" in blog_card,
            "blog card lost the external semantics of manual_link", errors)
    require("figcaption" not in blog_card and 'alt=""' in blog_card,
            "blog card carries a byline or names an image the title already names", errors)
    # A card reads the meta sentence -- date, author, word count, minutes --
    # then terms, then the description, in that order.
    require('"authors" false' not in blog_card,
            "the card meta line no longer names the author", errors)
    require('"length" false' not in blog_card,
            "the card meta line dropped the word count and minutes", errors)
    # Terms cover every taxonomy except authors, whom the sentence above the
    # badges already names.
    require('shell/blog-terms.html' in blog_card
            and '"exclude" (slice "authors")' in blog_card
            and "td-blog-card__tags" in blog_card,
            "the card no longer offers every taxonomy's terms minus authors", errors)
    require(0 <= blog_card.find('shell/blog-meta.html')
            < blog_card.find("td-blog-card__tags")
            < blog_card.find("td-blog-card__summary"),
            "the card order is no longer date, tags, description", errors)
    require(".Description | default" in blog_card,
            "the card summarises the body where the author wrote a description", errors)
    require('"key" "blog_index_size"' in blog_state
            and "$blogPages.ByDate.Reverse) $size" in blog_state,
            "the blog index no longer passes its own pager size, which Hugo ignores from a theme", errors)
    require("td-blog-cards" in blog_styles and "forced-colors: active" in blog_styles,
            "blog card styles lost the shared grid or forced-colours support", errors)

    # The legacy author string remains Markdown-capable.
    byline = (ROOT / "layouts/_partials/byline.html").read_text()
    article = (ROOT / "layouts/blog/_td-content.html").read_text()
    resolve = (ROOT / "layouts/_partials/authors-resolve.html").read_text()
    rss = (ROOT / "layouts/blog/rss.xml").read_text()
    chips = (ROOT / "layouts/_partials/taxonomy-terms-article-wrapper.html").read_text()
    label = (ROOT / "layouts/_partials/taxonomy-label.html").read_text()
    require('{{- partial "byline.html" (dict "page" .) }}' in article
            and "td-byline" not in article,
            "the blog article head no longer routes its byline through one renderer", errors)
    # The article head is title, description, one line of facts, then the
    # people: the date lives in the info line, so the byline carries none.
    info = (ROOT / "layouts/_partials/article-info.html").read_text()
    require('{{- partial "article-info.html" (dict "page" .) }}' in article
            and article.index('partial "article-info.html"')
            < article.index("</header>")
            < article.index('partial "byline.html"')
            < article.index('partial "series-strip.html"')
            < article.index('"lead"'),
            "the article head lost its info line, chips, byline, series, lead order", errors)
    require("<time" not in byline,
            "the byline repeats the date the info line already carries", errors)
    require('partial "reading-time-enabled.html"' in info
            and "post_word_count" in info and "post_read_original" in info,
            "the info line's length segments are not behind the reading_time switch", errors)
    require('partial "content/url.html"' in info
            and 'target="_blank" rel="noopener noreferrer"' in info,
            "the info line's original link bypasses the shared URL policy "
            "or its external-link attributes", errors)
    require('isset .Site.Taxonomies "authors"' in resolve
            and '.GetTerms "authors"' in resolve,
            "author resolution is not gated on the site's own taxonomy declaration", errors)
    body = resolve.split("*/ -}}", 1)[-1]
    require('ui-param.html' not in body and ".Params." not in body,
            "author resolution grew a theme parameter; the taxonomy is the whole switch", errors)
    explicit = chips.split("page_header -}}", 1)[-1].split("{{ else -}}", 1)[0]
    require('$reserved := slice "authors" "series"' in chips
            and chips.count("if not (in $reserved $taxo)") == 2
            and "$reserved" not in explicit,
            "the reserved plurals are not excluded from exactly the two default chip paths "
            "(an explicitly configured page_header must still render them)",
            errors)
    require('"author" "ui_author_title"' in label and '"authors" "ui_authors_title"' in label,
            "the taxonomy label dictionary lost its author entries", errors)
    # Taxonomy pages: both levels share one head, and the taxonomy page lays
    # its terms out as one-line cards -- glyph (an author's portrait), term,
    # page count -- with no description or newest-page line.
    tax_head = (ROOT / "layouts/_partials/shell/taxonomy-head.html").read_text()
    tax_cards = (ROOT / "layouts/_partials/shell/taxonomy-cards.html").read_text()
    for name in ("layouts/taxonomy.html", "layouts/blog/taxonomy.html"):
        tax = (ROOT / name).read_text()
        require('partial "shell/taxonomy-head.html" .' in tax
                and 'partial "shell/taxonomy-cards.html" .' in tax
                and tax.index("shell/taxonomy-head.html")
                < tax.index("content/render.html")
                < tax.index("shell/taxonomy-cards.html"),
                f"{name} lost the head, summary, term-cards order", errors)
        require("taxonomy-filter" not in tax and "td-shell-tags-filter" not in tax,
                f"{name} brought the filter chip row back", errors)
    for name in ("layouts/term.html", "layouts/blog/term.html"):
        term = (ROOT / name).read_text()
        require('partial "shell/taxonomy-head.html" .' in term
                and 'partial "authors-profile.html" .' in term
                and "td-blog-posts-list" in term,
                f"{name} lost the shared head, the author profile, or the row list", errors)
    # A term page can list every post of a tag. Its linked thumbnails are a
    # 250x125 frame, hidden below `md`: a cropped, lazy image costs a phone
    # nothing, while the original was fetched for a row nobody saw.
    row = (ROOT / "layouts/_partials/shell/blog-row.html").read_text()
    require('$media.resource.Fill "500x250"' in row
            and "and $media.processable (or (gt $media.width 500) (gt $media.height 250))" in row
            and 'width="250" height="125"' in row
            and 'loading="lazy" decoding="async"' in row
            and '<img src="{{ . }}"' not in row,
            "the linked blog-row thumbnail ships the original image again, or is no longer lazy", errors)
    require('"featured-image.html" (dict "p" $p "w" 250 "h" 125' in row,
            "the unlinked blog-row thumbnail left the shared cropped figure", errors)
    require('"kind" "taxonomy"' in tax_head
            and "td-taxonomy-head__kicker" in tax_head
            and "td-taxonomy-head__icon" in tax_head
            and 'eq .Kind "term"' in tax_head
            and 'partial "shell/breadcrumb-enabled.html"' in tax_head,
            "the taxonomy head no longer distinguishes the taxonomy tile from the "
            "breadcrumb-gated term kicker", errors)
    require(".ByCount" in tax_cards
            and '<a class="td-content-card td-taxonomy-card"' in tax_cards
            and '"kind" "term"' in tax_cards
            and "td-taxonomy-card__count" in tax_cards,
            "term cards are not most-used first, whole-card links with the term glyph "
            "and a page count", errors)
    require("Description" not in tax_cards and "ByDate" not in tax_cards
            and "Summary" not in tax_cards,
            "term cards grew a description or a newest-page line again", errors)
    require('if $isAuthors' in tax_cards and 'partial "authors-avatar.html"' in tax_cards
            and tax_cards.index("if $isAuthors") < tax_cards.index("authors-avatar.html"),
            "author cards no longer lead with the byline's portrait", errors)
    for name in ("layouts/_partials/shell/taxonomy-head.html", "layouts/_partials/shell/taxonomy-cards.html"):
        text = (ROOT / name).read_text()
        require('T "ui_taxonomy_pages" $count' in text,
                f"{name} does not localize the page count through Hugo plural rules", errors)
    # The rail on taxonomy and term pages leads with the switcher between
    # taxonomies; a taxonomy page scopes its clouds to the site and omits its
    # own, whose terms are the cards beside it.
    switcher = (ROOT / "layouts/_partials/shell/taxonomy-switcher.html").read_text()
    toc_aside = (ROOT / "layouts/_partials/shell/toc-aside.html").read_text()
    tax_root = (ROOT / "layouts/_partials/shell/taxonomy-root.html").read_text()
    clouds = (ROOT / "layouts/_partials/shell/taxonomy-terms-clouds.html").read_text()
    require('in (slice "taxonomy" "term") $p.Kind' in toc_aside
            and 'partial "shell/taxonomy-switcher.html" $p' in toc_aside
            and toc_aside.index("if $clouds") < toc_aside.index("taxonomy-switcher.html")
            < toc_aside.index("taxonomy-terms-clouds.html"),
            "the rail no longer leads taxonomy and term pages with the taxonomy switcher "
            "behind the toc_taxonomies switch", errors)
    require('"exclude" $exclude' in toc_aside and "$p.Site.Language.Lang $rootKey $exclude" in toc_aside
            and '$exclude := .exclude | default ""' in clouds
            and "if eq $plural $exclude" in clouds,
            "a taxonomy page's own cloud is no longer excluded, or the cache key lost "
            "language or exclusion", errors)
    require('if eq .Kind "taxonomy"' in tax_root and "$root = false" in tax_root,
            "taxonomy pages no longer scope their clouds to the whole site", errors)
    require("ui_taxonomies_title" in switcher and "td-shell-active" in switcher
            and 'gt (len $items) 1' in switcher and "td-shell-taxonomies__count" in switcher
            and "data-td-shell-tree-toggle" in switcher,
            "the taxonomy switcher lost its localized head, current marker, count, "
            "collapse, or single-taxonomy omission", errors)
    require("td-taxonomy-cards" in blog_styles and "auto-fill" in blog_styles
            and ".td-taxonomy-head__kicker" in blog_styles and ".td-shell-taxonomies" in blog_styles
            and "td-taxonomy-card__latest" not in blog_styles,
            "taxonomy page styles lost the auto-fill grid, the term kicker, or the "
            "switcher, or kept the retired newest-page line", errors)
    require('xmlns:dc="http://purl.org/dc/elements/1.1/"' in rss
            and "<dc:creator>" in rss
            and "managingEditor" in rss,
            "the blog feed lost per-item dc:creator or its site-level editor", errors)
    share_items = (ROOT / "layouts/_partials/share/items.html").read_text()
    share_bar = (ROOT / "layouts/_partials/share/bar.html").read_text()
    share_styles = (ROOT / "assets/css/td/share.css").read_text()
    order = [
        page_end.index('partial "share/bar.html"'),
        page_end.index('partial "feedback.html"'),
        page_end.index('partial "page-annotation.html"'),
        page_end.index('partial "pager.html"'),
        page_end.index('partial "comments.html"'),
    ]
    require(order == sorted(order), "page-end component order drifted", errors)

    # The share bar is the one page-end block that points outward, so its
    # service links, copy button, and locally generated QR image all stay in HTML.
    require('partial "share/items.html"' in share_bar,
            "share bar no longer renders the resolved descriptors", errors)
    require('$page.IsPage' in share_items and 'reflect.IsSlice' in share_items
            and 'warnf "invalid params.ui.share entry %q' in share_items
            and "dropping it" in share_items,
            "share targets are no longer a validated list on regular pages only", errors)
    for marker in ("<iframe", "<script", "<link", "resources.GetRemote"):
        require(marker.lower() not in (share_items + share_bar).lower(),
                f"share bar emits or fetches {marker}", errors)
    require(re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', share_items + share_bar)
            == ["{{ .qr.RelPermalink }}"],
            "share images must come from the local QR resource", errors)
    templates = re.findall(r'"template" "([^"]*)"', share_items)
    require(len(templates) == 15 and all(
                target.startswith(("https://", "mailto:")) for target in templates),
            "a share target is not a plain https/mailto intent link", errors)
    # Discord has no share-intent endpoint. Anything claiming to be one would be
    # a guess at a private scheme, so the absence is part of the contract.
    require('"discord"' not in share_items,
            "the share catalog gained a Discord target, which has no intent URL", errors)
    require('target="_blank" rel="noopener noreferrer"' in share_bar,
            "share links lost their external-link attributes", errors)
    require(share_bar.count('aria-label="{{ .label }}"') == 3
            and 'aria-hidden="true"' in share_bar,
            "share controls no longer name themselves for assistive technology", errors)
    # The row is glyphs alone: no visible heading, and the name it drops lives
    # on the group instead, so the bar is still announced as Share.
    require("td-share__label" not in share_bar and "<h2" not in share_bar
            and 'role="group" aria-label="{{ T "ui_share" }}"' in share_bar,
            "the share row grew a visible heading or lost its group name", errors)
    require('class="td-share d-print-none"' in share_bar
            and 'eq $format "html"' in share_bar,
            "share bar is no longer confined to the interactive HTML output", errors)
    require('data-td-action="{{ .action }}"' in share_bar
            and "data-td-page-context" in share_bar
            and "data-td-page-context-status" in share_bar,
            "share copy control is no longer a registry action with its own live region", errors)
    require("forced-colors" in share_styles and "padding-left" not in share_styles,
            "share controls lost forced-colors support or regressed to physical padding", errors)
    errors += check_featured_image_sources()
    errors.extend(check_series_sources())
    return errors


def check_featured_image_sources() -> list[str]:
    """The article-level featured image: one caller set, one resolver, no runtime."""
    errors: list[str] = []
    mode = (ROOT / "layouts/_partials/featured-image-mode.html").read_text()
    article = (ROOT / "layouts/_partials/featured-image-article.html").read_text()
    styles = (ROOT / "assets/css/td/shell/featured.css").read_text()
    config = (ROOT / "hugo.yaml").read_text()

    require("featured_image: none" in config,
            "hugo.yaml no longer declares the params.ui.featured_image default", errors)
    require('partial "ui-param.html" (dict "page" . "key" "featured_image")' in mode,
            "featured_image no longer resolves through ui-param.html, so front matter cannot override it", errors)
    require('"allowed" (slice "none" "banner" "wash" "hero")' in mode
            and '"key" "params.ui.featured_image"' in mode
            and '"fallback" "none"' in mode,
            "an invalid featured_image mode no longer warns and falls back to none", errors)
    require('.Store.Get "tdOutputFormat"' in mode and '"html"' in mode,
            "the featured image is no longer guarded to HTML output", errors)
    require('partialCached "featured-image-resolve.html"' in mode
            and 'partialCached "featured-image-resolve.html"' in article,
            "the article image no longer comes from the shared resolver", errors)

    # One caller set. The partials render blog-family pages and nothing else;
    # a docs or Book page reaching them would make the parameter mean two
    # things. The blog baseof is in the set because the hero is the shell's
    # backdrop -- painted for single pages and section indexes alike --
    # rather than part of the content column.
    callers = {
        path.relative_to(ROOT).as_posix()
        for path in ROOT.glob("layouts/**/*.html")
        for name in ("featured-image-mode.html", "featured-image-article.html")
        if f'partial "{name}"' in path.read_text()
    }
    require(callers == {"layouts/blog/_td-content.html",
                        "layouts/blog/baseof.html"},
            f"the featured image is called from {sorted(callers)}, "
            "not the blog content template and the blog baseof", errors)
    td_content = (ROOT / "layouts/blog/_td-content.html").read_text()
    require(0 <= td_content.find('partial "featured-image-mode.html"')
            < td_content.find('partial "featured-image-article.html"')
            < td_content.find('partial "page-title.html"'),
            "the featured image no longer resolves and renders before the page title", errors)
    require('<div class="td-article-header td-article-header--wash">' in td_content
            and td_content.count('{{ if eq $featured "wash" }}') == 2,
            "the wash header wrapper is no longer emitted only in wash mode", errors)
    baseof = (ROOT / "layouts/blog/baseof.html").read_text()
    require('"mode" "hero"' in baseof
            and '{{ $hero := eq $featured "hero" -}}' in baseof
            and "td-shell-chrome--hero" in baseof
            and "and $navbar (not $hero)" in baseof,
            "the blog baseof no longer paints the hero as the height-free immersive backdrop", errors)
    require("td-shell-layout--hero" in baseof
            and "td-shell-layout--toc-flow" in baseof,
            "the blog baseof no longer emits the immersive layout modifiers", errors)
    # The immersive rail is parameters, not a shell: the clouds opt-out can
    # empty the rail entirely, and the flow style is a validated enum that is
    # deliberately independent of whether a page carries an image.
    rail = (ROOT / "layouts/_partials/shell/toc-aside.html").read_text()
    require('"key" "params.ui.toc_taxonomies"' in rail
            and "if or $hasToc $taxonomyHTML $backlinkSources" in rail,
            "the taxonomy clouds are no longer an opt-out that can empty the rail", errors)
    toc_style = (ROOT / "layouts/_partials/shell/toc-style.html").read_text()
    require('"allowed" (slice "fixed" "flow")' in toc_style
            and '"fallback" "fixed"' in toc_style
            and '"key" "params.ui.toc_style"' in toc_style,
            "toc_style is not a validated fixed|flow enum", errors)

    require('class="td-featured-banner"' in article and 'class="td-featured-wash"' in article
            and 'class="td-featured-hero"' in article,
            "the article featured image lost one of its three modes", errors)
    require(article.count('aria-hidden="true"') == 2,
            "the wash or the hero is no longer hidden from assistive technology", errors)
    require(article.count('alt=""') == 3 and "loading=" not in article,
            "the article featured image is no longer decorative, or defers its own LCP element", errors)
    require('.Fill "1600x900 Center webp"' in article and '.Resize "1200x webp q60"' in article
            and '.Resize "1800x webp q70"' in article
            and "reflect.IsImageResourceProcessable" in article,
            "the article featured image no longer crops what Hugo can process, "
            "or left the source format on the page's largest image", errors)
    require(article.count('fetchpriority="high"') == 3,
            "a featured-image mode no longer asks for its largest paint first", errors)
    require("hasImageZoom" not in article and "Store.Set" not in article
            and "Store.Set" not in mode,
            "the article featured image writes a Page Store flag", errors)

    require("--td-featured-wash-opacity" in styles and "aspect-ratio: 16 / 9" in styles
            and "--td-featured-hero-opacity" in styles,
            "the featured image styles lost an opacity token or the fixed banner frame", errors)
    require("@media (forced-colors: active)" in styles and "@media print" in styles
            and styles.count("display: none") >= 4,
            "the wash and the hero are not dropped in forced colors and in print", errors)
    # The overlay navbar cannot ask arbitrary artwork for text contrast: the
    # bar is solid through its control row, and the header-coloured scrim
    # fades out in a band below it so the wash never reaches the controls.
    require("background: var(--td-brand-header-bg);" in styles
            and "inset-block-start: 100%" in styles
            and styles.index("inset-block-start: 100%")
            > styles.index("background: var(--td-brand-header-bg);"),
            "the hero navbar lost its solid row or its below-bar scrim band", errors)
    require("margin-inline" in styles and "padding-inline" in styles
            and "margin-left" not in styles and "padding-left" not in styles,
            "the featured image styles use physical instead of logical properties", errors)
    return errors


def css_family(styles: str, selector: str) -> str:
    """Every rule whose selector starts with ``selector``: the rule itself, its
    states and its descendants, but not a longer class name."""
    pattern = re.compile(r"^\s*" + re.escape(selector) + r"(?![\w-])[^{}]*\{[^{}]*\}", re.M)
    return "\n".join(match.group(0) for match in pattern.finditer(styles))


def css_block(styles: str, opener: str) -> str:
    """The source of one brace-balanced CSS block, opener included."""

    start = styles.find(opener)
    if start < 0:
        return ""
    depth = 0
    for index in range(start, len(styles)):
        if styles[index] == "{":
            depth += 1
        elif styles[index] == "}":
            depth -= 1
            if depth == 0:
                return styles[start:index + 1]
    return ""


def check_series_sources() -> list[str]:
    """The series strip is one placement, one resolver, and no runtime."""

    errors: list[str] = []
    strip = (ROOT / "layouts/_partials/series-strip.html").read_text()
    order = (ROOT / "layouts/_partials/series-pages.html").read_text()
    article = (ROOT / "layouts/blog/_td-content.html").read_text()
    wrapper = (ROOT / "layouts/_partials/taxonomy-terms-article-wrapper.html").read_text()
    print_styles = (ROOT / "assets/css/td/print.css").read_text()
    blog_styles = (ROOT / "assets/css/td/shell/blog.css").read_text()

    # The strip belongs between the article's metadata row and its first
    # paragraph: after the meta header closes, before the content renders.
    placement = [
        article.index("</header>"),
        article.index('partial "series-strip.html"'),
        article.index('partial "content/render.html"'),
    ]
    require(placement == sorted(placement),
            "the series strip is no longer between the article meta row and the content", errors)

    # One resolver decides reading order; the strip and both term templates read
    # it, so they can never disagree about which article is part 2.
    require('partial "series-pages.html"' in strip,
            "the series strip resolves its own order instead of reusing series-pages.html", errors)
    for template in ("layouts/blog/term.html", "layouts/term.html"):
        source = (ROOT / template).read_text()
        require('partial "series-pages.html"' in source
                and 'eq .Data.Plural "series"' in source
                and ".Pages.ByDate.Reverse" in source,
                f"{template} no longer switches a series term to reading order", errors)
    require('where $pages "Params.series_weight"' in order
            and ".GroupByParam" not in order,
            "series reading order stopped reading the taxonomy weight from .Params", errors)

    # Zero JavaScript: a disclosure, not a widget. No page-store flag, no
    # bundle member, no behaviour attribute for a runtime to bind to.
    require("<details" in strip and "<summary" in strip,
            "the series list is no longer a plain disclosure", errors)
    # The term link leads the strip and stays a sibling of the disclosure. It
    # must never move inside the summary: a focusable descendant of a summary
    # is a nested interactive control. The ghost span is what lets the summary
    # own the whole row without swallowing the link.
    require(strip.index('class="td-series-strip__name"') < strip.index("<details")
            and "<a " not in strip.split("<summary", 1)[1].split("</summary>", 1)[0]
            and 'class="td-series-strip__ghost"' in strip,
            "the series term link is no longer a sibling of the disclosure", errors)
    require("data-td-" not in strip and "<script" not in strip and "Store.Set" not in strip,
            "the series strip grew a runtime hook", errors)
    require('aria-current="page"' in strip,
            "the series list no longer marks the reader's own place", errors)
    # Print keeps the strip and opens the disclosure through the existing rule.
    require("details:not([open]) > :not(summary)" in print_styles,
            "print no longer expands closed disclosures, so the series list would print collapsed", errors)
    require("d-print-none" not in strip,
            "the series strip hides itself from print", errors)
    # Every rule of the strip and its parts, each with its body.
    block = "\n".join(
        match.group(0) for match in re.finditer(r"^[^{}\n][^{}]*\{[^{}]*\}", blog_styles, re.M)
        if ".td-series-strip" in match.group(0).split("{", 1)[0])
    require(bool(block), "the series strip lost its own styles", errors)
    require(not re.search(r"\b(?:margin|padding)-(?:left|right)\b", block)
            and not re.search(r"^\s*(?:left|right|width|height):", block, re.M),
            "the series strip uses physical instead of logical properties", errors)
    require("min-block-size: 44px" in block
            and "min-block-size: 42px" in block,
            "the series strip lost the minimum target size on its bar or its rows", errors)
    # The ordinal is drawn by the link and lives in one fixed square track,
    # which keeps titles aligned while giving every number the same shape.
    require("grid-template-columns: var(--td-series-ordinal)" in block
            and "content: counter(td-series)" in block
            and re.search(r"inline-size: var\(--td-series-ordinal\);\s*"
                          r"block-size: var\(--td-series-ordinal\);", block)
            and "place-items: center end" in block,
            "the series ordinals left their shared track, so long lists no longer align", errors)
    # A `hero` article paints its featured image behind this band, so the panel
    # is translucent over a blur; an opaque ground would punch a hole through the
    # picture. Browsers without the blur take the opaque card back, because 55%
    # over a photograph is not readable.
    require("backdrop-filter: blur" in block
            and "-webkit-backdrop-filter: blur" in block
            and "background: var(--td-shell-field)" in block
            and re.search(r"@supports not[^{]*\{[^@]*\.td-series-strip", blog_styles),
            "the series panel stopped being translucent over a blur, or lost the "
            "opaque fallback that keeps it readable without one", errors)
    # The list keeps DOM order and lets the available measure decide whether it
    # is one, two, or more equal columns; no template threshold should fork the
    # markup for a particular series length.
    require("td-series-strip__list--split" not in strip
            and "repeat(auto-fit" in block
            and re.search(r"minmax\(\d+rem,\s*1fr\)", block),
            "the series list is no longer one adaptive, DOM-ordered grid", errors)

    # Both taxonomies that carry a surface of their own stay out of the default
    # chips row; naming one in params.taxonomy.page_header still opts back in.
    require('$reserved := slice "authors" "series"' in wrapper
            and wrapper.count("in $reserved $taxo") == 2
            and "page_header" in wrapper,
            "the article chips row no longer reserves authors and series", errors)
    return errors


def build_example(hugo: str) -> list[str]:
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-") as temporary:
        public = Path(temporary) / "public"
        env = os.environ.copy()
        env.update({
            "HUGO_ENABLEGITINFO": "true",
            # The regression fixture sets the boolean shorthand `ui.feedback: false`;
            # the override flips that scalar.
            "HUGO_PARAMS_UI_FEEDBACK": "true",
        })
        result = run_hugo_process(
            [hugo, "--source", str(ROOT / "tests/site"), "--themesDir", str(ROOT.parent),
             "--destination", str(public), *fixture_config_args()],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            return ["fixture failed to build:\n" + result.stdout + result.stderr]
        errors.extend(check_bundle_tokens(public))
        page = public / "fixtures/content-primitives/index.html"
        require(page.is_file(), "feedback fixture page is missing", errors)
        if page.is_file():
            source = page.read_text()
            for marker in (
                'data-td-page-path="/fixtures/content-primitives/"',
                'data-td-language="en"',
                'data-td-feedback-choice="solved"',
                'data-td-feedback-choice="not_solved"',
                'data-td-feedback-reason="missing_info"',
                "data-td-feedback-result",
                "data-td-feedback-change",
                "data-td-page-annotation",
                "data-td-pager",
            ):
                require(marker in source, f"rendered page lacks {marker}", errors)
            require("data-td-feedback-message" not in source
                    and "data-td-feedback-submit" not in source
                    and "data-endpoint=" not in source,
                    "rendered feedback still exposes a form or endpoint", errors)
            rendered_order = [
                source.find("data-td-feedback"),
                source.find("data-td-page-annotation"),
                source.find("data-td-pager"),
            ]
            require(
                all(index >= 0 for index in rendered_order)
                and rendered_order == sorted(rendered_order),
                "rendered feedback/annotation/pager order drifted",
                errors,
            )
            scripts = re.findall(r'<script\b[^>]*\bsrc="([^"]+\.js)"', source)
            bundles = []
            for script in scripts:
                relative = re.sub(r"^https?://[^/]+", "", script).split("?", 1)[0]
                asset = public / relative.lstrip("/")
                if asset.is_file():
                    bundles.append(asset.read_text())
            require(any("OinkFeedback" in bundle for bundle in bundles),
                    "feedback runtime is absent from the rendered bundle", errors)
            tree_start = source.find('id="td-sidebar-menu"')
            tree_end = source.find("</nav>", tree_start)
            tree = source[tree_start:tree_end]
            first_tree_link = re.search(
                r'<a href="([^"]+)"[^>]*\bclass="td-shell-tree__link(?: active)?"',
                tree,
            )
            require(first_tree_link is not None and first_tree_link.group(1) == "/fixtures/",
                    "rendered tree does not start with its root landing", errors)
            require('class="td-shell-sidebar__brand-row"' in source,
                    "rendered sidebar lost its identity row", errors)
            require('class="td-shell-iconbtn td-shell-sidebar__search"' in source
                    and 'class="td-shell-sidebar__footer"' not in source,
                    "rendered sidebar kept its utility dock or lost its search action", errors)
            footline = source.find('class="td-shell-footline d-print-none"')
            require(footline >= 0
                    and source.find("td-shell-footline__language", footline) >= 0
                    and source.find('td-shell-footline__theme', footline) >= 0
                    and source.find('class="td-shell-keyboard td-nav-hover-menu"', footline) >= 0,
                    "rendered bottom bar lost its language/theme/help controls", errors)
            require('class="td-breadcrumbs' in source,
                    "nested documentation page lost its breadcrumb", errors)
            require('class="td-shell-root__item' in source and 'href="/blog/"' in source,
                    "rendered root switcher is not global", errors)

        blog = public / "blog/index.html"
        require(blog.is_file(), "blog root fixture is missing", errors)
        if blog.is_file():
            blog_source = blog.read_text()
            require('data-td-pager-next' not in blog_source,
                    "blog list incorrectly pages into its first article", errors)
            require('data-td-page-annotation' in blog_source,
                    "blog root bypasses the page-end annotation", errors)
            require('class="td-breadcrumbs' not in blog_source
                    and 'data-td-page-actions' in blog_source
                    and 'td-shell-topline--actions-only' in blog_source,
                    "blog root did not hide its breadcrumb while retaining actions", errors)
            require('td-byline' not in blog_source,
                    "the card index grew a byline it has no room for: image, title, "
                    "room for", errors)

        # The 0.4 string byline, rendered against a site that *does* declare the
        # taxonomy. Compared as an exact block, tabs included: the whole point
        # of the fixture is that this markup cannot drift.
        legacy = public / "blog/legacy-byline/index.html"
        require(legacy.is_file(), "legacy byline fixture page is missing", errors)
        if legacy.is_file():
            legacy_source = legacy.read_text()
            require(
                '\t<div class="td-byline mb-4">\n'
                '\t\t<b><a href="https://vonng.com">Ruohang Feng</a> '
                '(<a href="https://github.com/Vonng">@Vonng</a>) | '
                '<a href="https://vonng.com/wechat">WeChat</a></b>\n'
                '\t</div>' in legacy_source,
                "the 0.4 `author` string byline changed shape", errors)
            require("td-byline--authors" not in legacy_source,
                    "a page with no `authors` fell into the taxonomy byline", errors)

        # The info line's link to the original, from the same upstream_link the
        # annotation attributes; a page that names no upstream renders none.
        syndicated = public / "blog/upstream-info/index.html"
        require(syndicated.is_file(), "the syndicated info-line fixture is missing", errors)
        if syndicated.is_file():
            syndicated_source = syndicated.read_text()
            require('<a class="td-article-info__original" '
                    'href="https://example.org/original/" '
                    'target="_blank" rel="noopener noreferrer">' in syndicated_source
                    and "An upstream essay" in syndicated_source,
                    "upstream_link no longer renders both the info-line link "
                    "and the annotation attribution", errors)

        article = public / "blog/typography/index.html"
        require(article.is_file(), "authors byline fixture page is missing", errors)
        if article.is_file():
            article_source = article.read_text()
            # `authors: [oink, vonng]` -- GetTerms keeps the front matter
            # sequence, so the project author bylines first because the page
            # says so, not because of any sort.
            order = [article_source.find('href="/authors/oink/"'),
                     article_source.find('href="/authors/vonng/"')]
            require(all(index >= 0 for index in order) and order == sorted(order),
                    "the article byline does not follow the front matter author order", errors)
            require("taxo-authors" not in article_source,
                    "the reserved `authors` plural still renders a generic chip row", errors)

        # The avatar contract has two branches. Both public authors carry a
        # bundled portrait -- the person a processable JPEG, the project the
        # theme's own SVG mark -- and the initial fallback is pinned by the
        # fixture-only no-portrait author below.
        for slug, label in (("vonng", "Ruohang Feng"), ("oink", "Oink")):
            portrait = public / f"authors/{slug}/index.html"
            require(portrait.is_file(), f"author profile page is missing: {slug}", errors)
            if portrait.is_file():
                portrait_source = portrait.read_text()
                require(f'<h1 class="td-author-profile__name">{label}</h1>' in portrait_source
                        and 'class="td-author-profile__avatar"' in portrait_source
                        and "td-author-profile__avatar--placeholder" not in portrait_source
                        and 'class="td-blog-posts-list' in portrait_source,
                        f"the {slug} term page is not a portrait profile above its archive", errors)

        fallback = public / "authors/no-portrait/index.html"
        require(fallback.is_file(), "the no-portrait fixture profile is missing", errors)
        if fallback.is_file():
            fallback_source = fallback.read_text()
            require('td-author-profile__avatar--placeholder' in fallback_source,
                    "a profile without images lost the initial fallback", errors)

        feed = public / "blog/index.xml"
        require(feed.is_file(), "blog feed fixture is missing", errors)
        if feed.is_file():
            feed_source = feed.read_text()
            require('xmlns:dc="http://purl.org/dc/elements/1.1/"' in feed_source
                    and "<dc:creator>Ruohang Feng</dc:creator>" in feed_source
                    and "<dc:creator>Oink</dc:creator>" in feed_source,
                    "the blog feed lost its per-item dc:creator", errors)

        docs = public / "docs/index.html"
        require(docs.is_file(), "docs root fixture is missing", errors)
        if docs.is_file():
            docs_source = docs.read_text()
            require('class="td-breadcrumbs' not in docs_source
                    and 'data-td-page-actions' in docs_source
                    and 'td-shell-topline--actions-only' in docs_source,
                    "docs root did not hide its breadcrumb while retaining actions", errors)

        boots = []
        for prefix, tag, label, url, name, action, message in (
            ("", "zh-CN", "语言建议", "/zh/", "简体中文", "阅读简体中文版", "本页也有简体中文版。"),
            ("zh/", "en-US", "Language suggestion", "/", "English", "Read in English", "Also available in English."),
        ):
            html = (public / prefix / "index.html").read_text()
            template = re.search(r'<template data-td-language-suggest="([^"]+)">(.+?)</template><script>(.+?)</script>', html, re.S)
            require(bool(template and template[1] == tag and f'aria-label="{label}"' in template[2]
                         and 'td-ribbon td-ribbon--language' in template[2]
                         and f'href="{url}"' in template[2] and 'data-nosnippet' in template[2]),
                    f"{prefix}home did not render the peer's localized notice and real link", errors)
            require(bool(template) and '<header class="td-site-header' in html
                    and template.start() < html.index('<header class="td-site-header'),
                    f"{prefix}home did not render the language suggestion ribbon above the navbar", errors)
            if template:
                body = re.search(r'<div class="td-ribbon__body" data-nosnippet>(.*?)</div>', template[2], re.S)
                links = re.findall(r'<a\b([^>]*)>(.*?)</a>', body[1], re.S) if body else []
                require(len(links) == 1 and links[0][1] == name
                        and f'hreflang="{tag}"' in links[0][0] and 'data-td-language-action' in links[0][0]
                        and f'aria-label="{action}"' in links[0][0]
                        and re.sub(r'<[^>]+>', '', body[1]) == message,
                        f"{prefix}home must link the native name once with the localized reading action", errors)
                boots.append(template[3])
        require(len(boots) == 2 and boots[0] == boots[1], "localized pages need identical CSP script bytes", errors)
        if docs.is_file():
            require('data-td-language-suggest=' not in docs_source,
                    "language_suggest: home leaked suggestion template onto interior docs page", errors)
        errors += check_featured_image_output(public)
        errors += check_immersive_output(public)
    return errors


def build_footer_utilities_fixture(hugo: str) -> list[str]:
    """The slim footer owns the icon dock and the sidebar owns none of it."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-footer-") as temporary:
        root = Path(temporary)
        source = root / "site"
        public = root / "public"
        (source / "content/docs").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Footer utilities fixture
theme: {ROOT.name}
defaultContentLanguage: en
disableKinds: [RSS, sitemap, taxonomy, term]
params:
  offline_search: false
  version: v1
  version_menu: Version 1
  versions:
    - {{name: Version 1, version: v1, url: https://v1.example.org}}
    - {{name: Version 2, version: v2, url: https://v2.example.org}}
  ui:
    footer_style: slim
    dark_mode: true
    shell_types: [docs]
languages:
  en:
    label: English
    locale: en-US
    weight: 1
  zh:
    label: 简体中文
    locale: zh-CN
    weight: 2
""",
            encoding="utf-8",
        )
        (source / "content/docs/_index.md").write_text(
            "---\ntitle: Docs\ntype: docs\n---\n\nBody.\n", encoding="utf-8"
        )
        (source / "content/docs/_index.zh.md").write_text(
            "---\ntitle: 文档\ntype: docs\n---\n\n正文。\n", encoding="utf-8"
        )

        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(public)],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            return ["footer utilities fixture failed to build:\n" + result.stdout + result.stderr]

        output = public / "docs/index.html"
        require(output.is_file(), "footer utilities fixture page is missing", errors)
        if not output.is_file():
            return errors
        html = output.read_text(encoding="utf-8")
        require('class="td-shell-sidebar__footer"' not in html,
                "rendered sidebar still owns a utility dock", errors)
        start = html.find('class="td-shell-footline d-print-none"')
        end = html.find("</footer>", start)
        footline = html[start:end]
        markers = [
            "td-shell-footline__language",
            "td-shell-footline__version",
            "td-shell-footline__theme",
            "td-shell-keyboard td-nav-hover-menu",
        ]
        order = [footline.find(marker) for marker in markers]
        require(start >= 0 and end >= 0 and all(index >= 0 for index in order)
                and order == sorted(order),
                "rendered slim footer order is not language/version/theme/help", errors)
        language_link = re.search(r'<a class="td-language-selector__trigger"([^>]*)>(.*?)</a>',
                                  footline[order[0]:order[1]], re.S)
        require(language_link and 'hreflang="zh-CN"' in language_link[1]
                and 'aria-label=' not in language_link[1] and 'Switch language:' in language_link[2]
                and '<bdi lang="zh-CN" dir="ltr">简体中文</bdi>' in language_link[2],
                "footer language link must expose a host-language prompt and a native target name", errors)
        version_tags: list[tuple[str, dict]] = []

        class VersionTags(HTMLParser):
            def handle_starttag(self, tag, attrs):
                version_tags.append((tag, dict(attrs)))

        VersionTags().feed(footline[order[1]:order[2]])
        menu = next((attrs for _, attrs in version_tags if "data-td-version-menu" in attrs), {})
        trigger = next((attrs for tag, attrs in version_tags if tag == "button"), {})
        lists = [attrs.get("class", "").split() for tag, attrs in version_tags if tag == "ul"]
        links = [attrs for tag, attrs in version_tags if tag == "a"]
        classes = {name for _, attrs in version_tags for name in attrs.get("class", "").split()}
        require("data-td-nav-hover" in menu and "td-version-menu--up" in menu.get("class", "").split()
                and {"data-td-nav-hover-trigger", "data-td-nav-hover-open"} <= trigger.keys()
                and trigger.get("aria-expanded") == "false" and trigger.get("aria-label") == "Version 1"
                and "td-shell-icon--code-branch" in classes and "td-version-menu__title-text" not in classes,
                "rendered footer version disclosure lost its name, behavior or compact trigger", errors)
        require(len(lists) == 1 and "td-version-menu__list" in lists[0] and "dropdown-menu" not in classes
                and any(link.get("aria-current") == "page" for link in links)
                and any(link.get("href", "").rstrip("/") == "https://v2.example.org" for link in links),
                "rendered version list lost its active or alternative link, or exposes a Bootstrap hook", errors)
        require('aria-label="GitHub"' not in footline
                and "td-shell-footline__toggle" not in footline,
                "slim footer gained GitHub or the fat-footer chevron", errors)
    return errors


def check_featured_image_output(public: Path) -> list[str]:
    """banner and wash render in HTML only, and only where they are asked for."""
    errors: list[str] = []
    surfaces = {
        "banner": public / "blog/featured-banner/index.html",
        "wash": public / "blog/featured-wash/index.html",
    }
    for mode, path in surfaces.items():
        require(path.is_file(), f"the {mode} featured-image fixture is missing", errors)
    if not all(path.is_file() for path in surfaces.values()):
        return errors

    banner = surfaces["banner"].read_text()
    wash = surfaces["wash"].read_text()
    require('<figure class="td-featured-banner">' in banner
            and 'alt="" width="1600" height="900"' in banner
            and "td-featured-banner__byline" in banner,
            "the banner fixture lost its framed decorative figure or its resource byline", errors)
    require(re.search(r'<figure class="td-featured-banner">\s*<img src="[^"]*_hu[^"]*\.webp"[^>]*fetchpriority="high"', banner),
            "the banner fixture's bundled PNG was not cropped to a prioritized WebP", errors)
    require("td-featured-wash" not in banner and "td-article-header--wash" not in banner,
            "the banner fixture also rendered a wash", errors)
    require(banner.find("td-featured-banner") < banner.find("td-page-heading"),
            "the banner does not precede the article title", errors)
    require('<div class="td-article-header td-article-header--wash">' in wash
            and '<div class="td-featured-wash" aria-hidden="true">' in wash
            and wash.find("td-featured-wash") < wash.find("td-page-heading"),
            "the wash fixture lost its hidden header layer", errors)
    require("td-featured-banner" not in wash,
            "the wash fixture also rendered a banner", errors)

    # An article that names no mode is exactly what it was before the feature.
    plain = public / "blog/typography/index.html"
    require(plain.is_file(), "the unset-parameter blog fixture is missing", errors)
    if plain.is_file():
        plain_source = plain.read_text()
        require("td-featured-" not in plain_source and "td-article-header" not in plain_source,
                "an article that sets no mode still renders a featured image", errors)

    # Print reaches the article through its own template and carries neither.
    for mode in surfaces:
        printed = public / f"_print/blog/featured-{mode}/index.html"
        require(printed.is_file(), f"the {mode} print surface is missing", errors)
        if printed.is_file():
            printed_source = printed.read_text()
            require("td-featured-" not in printed_source and "td-article-header" not in printed_source,
                    f"the {mode} print surface carries the article featured image", errors)
    return errors


def check_immersive_output(public: Path) -> list[str]:
    """The immersive blog recipe: hero opening, overlay navbar, bare rail."""
    errors: list[str] = []
    surfaces = {
        "hero": public / "blog/immersive-hero/index.html",
        "plain": public / "blog/immersive-plain/index.html",
    }
    for name, path in surfaces.items():
        require(path.is_file(), f"the immersive {name} fixture is missing", errors)
    if not all(path.is_file() for path in surfaces.values()):
        return errors

    hero = surfaces["hero"].read_text()
    plain = surfaces["plain"].read_text()

    # `featured_image: hero` paints the shell's own backdrop, before the main
    # column and processed by Hugo where it can be.
    require("td-shell-chrome--hero" in hero
            and '<div class="td-featured-hero" aria-hidden="true">' in hero
            and re.search(r'class="td-featured-hero"[^>]*><img src="[^"]*_hu[^"]*\.webp"', hero),
            "the immersive hero fixture lost its processed full-bleed backdrop", errors)
    require(hero.find("td-featured-hero") < hero.find("td-shell-main"),
            "the hero is no longer the shell's backdrop before the main column", errors)
    require("td-featured-banner" not in hero and "td-featured-wash" not in hero,
            "the immersive hero fixture also rendered a banner or a wash", errors)
    require("td-shell-layout--hero" in hero,
            "a hero page no longer reserves the breathing space above the opening", errors)
    # Over a hero the navbar is the transparent overlay: it renders, but the
    # body must not reserve height for a bar that scrolls away.
    require('class="td-site-header' in hero and "td-shell-chrome--navbar" not in hero,
            "the navbar over a hero is no longer the height-free overlay", errors)

    # No image, same recipe: the ordinary opening returns, the navbar goes
    # back to its sticky self, and the other keys hold on their own.
    require("td-shell-chrome--hero" not in plain and "td-featured-" not in plain
            and "td-shell-layout--hero" not in plain
            and "td-article-header" not in plain,
            "a recipe page with no image still renders a hero", errors)
    require('class="td-site-header' in plain and "td-shell-chrome--navbar" in plain,
            "a recipe page with no hero lost its ordinary sticky navbar", errors)
    for source_name, source in (("hero", hero), ("plain", plain)):
        require('id="td-shell-sidebar"' not in source
                and "td-shell-drawer-backdrop" not in source,
                f"the immersive {source_name} fixture grew a sidebar", errors)
        require("td-shell-tags-cloud" not in source,
                f"the immersive {source_name} fixture's rail carries taxonomy clouds", errors)
        require('class="td-breadcrumbs' not in source
                and "td-shell-topline--actions-only" in source,
                f"the immersive {source_name} fixture regrew a breadcrumb "
                "over the blog shell's breadcrumb-free default", errors)
        require("td-shell-layout--toc-flow" in source
                and 'id="td-shell-aside-toc"' in source,
                f"the immersive {source_name} fixture lost its flow outline rail", errors)
        require("data-td-page-annotation" in source and "td-share" in source,
                f"the immersive {source_name} fixture bypasses the page end", errors)

    # The same recipe on a section index: the releases list opens under its
    # own hero, with neither sidebar nor clouds beside it.
    index = public / "blog/release/index.html"
    require(index.is_file(), "the immersive release index is missing", errors)
    if index.is_file():
        index_source = index.read_text()
        require("td-shell-chrome--hero" in index_source
                and "td-featured-hero" in index_source
                and 'id="td-shell-sidebar"' not in index_source
                and "td-shell-tags-cloud" not in index_source,
                "the release index no longer opens its list under the immersive hero", errors)

    # Print reaches these pages through their own template: no hero markers.
    for name in surfaces:
        printed = public / f"_print/blog/immersive-{name}/index.html"
        require(printed.is_file(), f"the immersive {name} print surface is missing", errors)
        if printed.is_file():
            printed_source = printed.read_text()
            require("td-featured-" not in printed_source
                    and "td-shell-chrome--hero" not in printed_source,
                    f"the immersive {name} print surface carries the hero", errors)
    return errors


def build_self_root_fixture(hugo: str) -> list[str]:
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-self-root-") as temporary:
        root = Path(temporary)
        source = root / "site"
        public = root / "public"
        (source / "content/docs/manual").mkdir(parents=True)
        (source / "content/docs/legacy").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Self-root fixture
theme: {ROOT.name}
disableKinds: [RSS, sitemap, taxonomy, term]
params:
  offline_search: false
  ui:
    shell_types: [docs]
    sidebar_root_menu: true
""",
            encoding="utf-8",
        )
        (source / "content/docs/_index.md").write_text(
            "---\ntitle: Docs\ntype: docs\ncascade:\n  type: docs\n---\n",
            encoding="utf-8",
        )
        (source / "content/docs/manual/_index.md").write_text(
            "---\ntitle: Manual\nsidebar_root_for: self\n---\n\nManual root.\n",
            encoding="utf-8",
        )
        (source / "content/docs/manual/start.md").write_text(
            "---\ntitle: Start\n---\n\nStart.\n",
            encoding="utf-8",
        )
        (source / "content/docs/legacy/_index.md").write_text(
            "---\ntitle: Legacy\nsidebar_root_for: self\nsidebar_root_link_self: false\n---\n\nLegacy root.\n",
            encoding="utf-8",
        )
        (source / "content/docs/legacy/start.md").write_text(
            "---\ntitle: Legacy start\n---\n\nLegacy start.\n",
            encoding="utf-8",
        )
        for name in ("left", "right"):
            group = source / "content/docs" / name
            group.mkdir()
            (group / "_index.md").write_text(f"---\ntitle: {name}\nbuild: {{render: never}}\nsidebar_root_for: children\n---\n")
            for weight in (1, 2):
                (group / f"{weight}.md").write_text(f"---\ntitle: Chapter {weight}\nweight: {weight}\n---\n")

        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(public)],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            return ["self-root fixture failed to build:\n" + result.stdout + result.stderr]
        for name in ("left", "right"):
            for chapter, relation, peer in ((1, "next", 2), (2, "prev", 1)):
                html = (public / f"docs/{name}/{chapter}/index.html").read_text()
                require(f'<link rel="{relation}" href="/docs/{name}/{peer}/"' in html,
                        f"{name}/{chapter}: pager lost the sequence of its unpublished root", errors)

        cases = {
            "manual": "/docs/manual/",
            "legacy": "/docs/",
        }
        for name, expected in cases.items():
            output = public / f"docs/{name}/start/index.html"
            require(output.is_file(), f"{name} self-root fixture page is missing", errors)
            if not output.is_file():
                continue
            html = output.read_text(encoding="utf-8")
            require('<aside class="td-shell-toc ' not in html
                    and 'data-td-shell-right-toggle' not in html,
                    f"{name} rendered an empty rail or its controls without headings, terms, or backlinks", errors)
            tree_start = html.find('id="td-sidebar-menu"')
            tree_end = html.find("</nav>", tree_start)
            first = re.search(
                r'<a href="([^"]+)"[^>]*\bclass="td-shell-tree__link(?: active)?"',
                html[tree_start:tree_end],
            )
            require(first is not None and first.group(1) == expected,
                    f"{name} self-root first link is not {expected}", errors)
            if name == "manual":
                prev = re.search(r'<a class="td-pager__link td-pager__link--prev" href="([^"]+)"', html)
                require(prev is not None and prev.group(1) == expected,
                        "default self-root pager does not return to its own landing", errors)
    return errors


def build_root_menu_visibility(hugo: str) -> list[str]:
    """Explicit false applies to both root sources, with a current-root fallback."""
    errors: list[str] = []

    class RootLinks(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self.links: list[str] = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            classes = attrs.get("class", "").split()
            if tag == "a" and any(name in classes for name in
                                  ("td-shell-root__item", "td-shell-root__trigger")):
                self.links.append(attrs.get("href", ""))

    with tempfile.TemporaryDirectory(prefix="oink-root-menu-") as temporary:
        source = Path(temporary) / "site"
        public = Path(temporary) / "public"
        source.mkdir()
        (source / "hugo.yaml").write_text(f"""baseURL: https://example.org/sub/
title: Root menu visibility
theme: {ROOT.name}
defaultContentLanguage: en
languages:
  en:
    locale: en-US
  zh:
    locale: zh-CN
disableKinds: [RSS, sitemap, taxonomy, term]
params:
  offline_search: false
  ui:
    sidebar_root_menu: true
""", encoding="utf-8")
        (source / "layouts").mkdir()
        (source / "layouts/home.html").write_text(
            '<html><body>{{ partial "shell/root-menu.html" . }}</body></html>', encoding="utf-8")
        pages = {
            "docs/_index": "title: Docs\ntype: docs\nweight: 1\ncascade:\n  type: docs",
            "docs/page": "title: Page",
            "hidden/_index": "title: Hidden\ntype: docs\nsidebar_root_for: self\nsidebar_root_menu: false",
            "hidden/page": "title: Hidden page\ntype: docs",
            "docs/nested/_index": "title: Nested\nsidebar_root_for: self\nsidebar_root_menu: false",
            "docs/nested/page": "title: Nested page",
            "visible/_index": "title: Visible\ntype: docs\nweight: 2\nsidebar_root_for: self\nsidebar_root_menu: true",
            "docs/default/_index": "title: Default\nsidebar_root_for: self",
        }
        for name, frontmatter in pages.items():
            for suffix in (".md", ".zh.md"):
                path = source / "content" / (name + suffix)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"---\n{frontmatter}\n---\n\nContent.\n", encoding="utf-8")

        for all_hidden in (False, True):
            if all_hidden:
                for path in (source / "content").rglob("_index*.md"):
                    frontmatter = path.read_text().replace("sidebar_root_menu: true", "sidebar_root_menu: false")
                    if "sidebar_root_menu:" not in frontmatter:
                        frontmatter = frontmatter.replace("---\n", "---\nsidebar_root_menu: false\n", 1)
                    path.write_text(frontmatter, encoding="utf-8")
            result = run_hugo_process(
                [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                 "--destination", str(public)],
                cwd=ROOT, text=True, capture_output=True)
            if result.returncode:
                return ["root visibility fixture failed:\n" + result.stdout + result.stderr]
            for language in ("", "zh/"):
                prefix = "/sub/" + language
                for page, current in (("docs/page", "docs/"), ("hidden/page", "hidden/"),
                                      ("docs/nested/page", "docs/nested/")):
                    html = (public / language / page / "index.html").read_text()
                    parser = RootLinks()
                    parser.feed(html)
                    expected = ([prefix + current] if all_hidden else
                                [prefix + name for name in ("docs/", "visible/", "docs/default/")])
                    if not all_hidden and prefix + current not in expected:
                        expected.append(prefix + current)
                    require(parser.links == expected,
                            f"{language}{page} roots {parser.links} != {expected}", errors)
                    require(('td-shell-root--static' in html) == all_hidden,
                            f"{language}{page} one-root switcher did not become a static link", errors)
                if all_hidden:
                    home = (public / language / "index.html").read_text()
                    require('td-shell-root' not in home,
                            f"{language} zero-entry root switcher emitted a control", errors)
    return errors


def build_featured_image_rejection(hugo: str) -> list[str]:
    """An unknown mode warns and uses the safe `none` fallback."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-featured-") as temporary:
        root = Path(temporary)
        source = root / "site"
        (source / "content/blog").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Featured image fixture
theme: {ROOT.name}
disableKinds: [RSS, sitemap, taxonomy, term]
params:
  images: [/card.png]
  offline_search: false
  ui:
    featured_image: sideways
""",
            encoding="utf-8",
        )
        (source / "content/blog/_index.md").write_text(
            "---\ntitle: Blog\ntype: blog\ncascade:\n  type: blog\n  images: [/card.png]\n---\n",
            encoding="utf-8",
        )
        (source / "content/blog/post.md").write_text(
            "---\ntitle: Post\ndate: 2026-01-01\n---\n\nPost.\n",
            encoding="utf-8",
        )
        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(root / "public"), "--logLevel", "warn"],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        output = result.stdout + result.stderr
        require(result.returncode == 0,
                f"an invalid params.ui.featured_image stopped the build instead of warning: {output[-400:]}", errors)
        require("invalid params.ui.featured_image" in output
                and "none | banner | wash | hero" in output
                and "none" in output,
                f"the featured_image warning does not name the allowed modes and the fallback: {output[-400:]}", errors)
    return errors


def build_navbar_menu_columns(hugo: str) -> list[str]:
    """The retired columns parameter warns and keeps the single column."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-navbar-") as temporary:
        root = Path(temporary)
        source = root / "site"
        (source / "content/docs").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Navbar menu fixture
theme: {ROOT.name}
disableKinds: [RSS, sitemap, taxonomy, term]
params:
  offline_search: false
menus:
  main:
    - identifier: docs
      name: Docs
      pageRef: /docs
      weight: 10
      params:
        columns: 2
    - identifier: docs-child
      parent: docs
      name: Child
      pageRef: /docs/child
      weight: 10
      params:
        icon: fa-solid fa-book
        description: A retained mega-menu description
""",
            encoding="utf-8",
        )
        (source / "content/docs/_index.md").write_text(
            "---\ntitle: Docs\n---\n", encoding="utf-8")
        (source / "content/docs/child.md").write_text(
            "---\ntitle: Child\ndate: 2026-01-01\n---\n\nChild.\n", encoding="utf-8")
        loose = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(root / "public")],
            cwd=ROOT, text=True, capture_output=True,
        )
        output = loose.stdout + loose.stderr
        require(loose.returncode == 0
                and "the columns parameter is retired" in output,
                f"retired menu columns must warn and keep building: {output[-400:]}", errors)
        home = root / "public/index.html"
        if home.is_file():
            html = home.read_text(encoding="utf-8")
            require("td-nav-menu__panel--mega" not in html
                    and "data-td-navbar-columns" not in html
                    and "td-navbar-entry__description" not in html
                    and "A retained mega-menu description" not in html
                    and 'class="td-nav-menu__panel"' in html,
                    "retired columns changed the single-column panel rendering", errors)
    return errors


def solid_png(width: int, height: int) -> bytes:
    """A valid one-colour PNG of the given size, without an imaging library."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" + b"\x2a\x6f\x97" * width
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height, 9))
            + chunk(b"IEND", b""))


def build_term_thumbnails(hugo: str) -> list[str]:
    """A term row crops a large bundled cover and defers every thumbnail."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-thumbnails-") as temporary:
        root = Path(temporary)
        source = root / "site"
        (source / "content/blog").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"baseURL: https://example.org/\ntitle: Thumbnail fixture\ntheme: {ROOT.name}\n"
            "disableKinds: [RSS, sitemap]\n",
            encoding="utf-8",
        )
        (source / "content/blog/_index.md").write_text("---\ntitle: Blog\n---\n", encoding="utf-8")
        for name, size in (("large", (1200, 600)), ("small", (64, 40))):
            bundle = source / "content/blog" / name
            bundle.mkdir()
            (bundle / "index.md").write_text(
                f"---\ntitle: {name}\ndate: 2026-01-0{1 + len(name) % 2}\ntags: [probe]\n---\n\nBody.\n",
                encoding="utf-8",
            )
            (bundle / "featured.png").write_bytes(solid_png(*size))
        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(root / "public")],
            cwd=ROOT, text=True, capture_output=True,
        )
        require(result.returncode == 0,
                "thumbnail fixture failed: " + (result.stdout + result.stderr)[-800:], errors)
        term = root / "public/tags/probe/index.html"
        if result.returncode or not term.is_file():
            require(term.is_file(), "thumbnail fixture rendered no term page", errors)
            return errors
        images = dict(re.findall(
            r'<a href="/blog/(large|small)/"[^>]*>\s*(<img [^>]*>)', term.read_text()))
        require(set(images) == {"large", "small"},
                f"the term page lost a linked row thumbnail: {sorted(images)}", errors)
        for name, tag in images.items():
            require('width="250" height="125"' in tag
                    and 'loading="lazy"' in tag and 'decoding="async"' in tag,
                    f"the {name} term thumbnail lost its frame or is fetched eagerly", errors)
        large = re.search(r'src="(/blog/large/featured_hu_[^"]+\.png)"', images.get("large", ""))
        require(large is not None,
                "a cover larger than the row frame reaches the term page as the original", errors)
        if large:
            data = (root / "public" / large.group(1).lstrip("/")).read_bytes()
            require(data[16:24] == (500).to_bytes(4, "big") + (250).to_bytes(4, "big"),
                    "the cropped term thumbnail is not the 500x250 frame", errors)
        require('src="/blog/small/featured.png"' in images.get("small", ""),
                "a cover no larger than the row frame was enlarged instead of kept", errors)
    return errors


class SidebarRows(HTMLParser):
    """Every sidebar row of a page: its link, list depth and state classes."""

    def __init__(self) -> None:
        super().__init__()
        self.depths: list[int] = []
        self.open: list[dict] = []
        self.rows: list[dict] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = (values.get("class") or "").split()
        if tag == "ul":
            depth = next((int(name.rsplit("--", 1)[1]) for name in classes
                          if name.startswith("td-shell-tree__list--")), None)
            self.depths.append(-1 if depth is None else depth)
        elif tag == "li" and "td-shell-tree__item" in classes:
            row = {"depth": self.depths[-1] if self.depths else -1, "href": None,
                   "hidden": "td-shell-tree__item--hidden" in classes,
                   "path": "td-active-path" in classes, "active": False, "current": False}
            self.open.append(row)
            self.rows.append(row)
        elif tag == "li":
            self.open.append({"href": ""})
        elif tag == "a" and "td-shell-tree__link" in classes and self.open and self.open[-1]["href"] is None:
            self.open[-1].update(href=values.get("href") or "", active="active" in classes,
                                 current=values.get("aria-current") == "page")

    def handle_endtag(self, tag: str) -> None:
        if tag == "ul" and self.depths:
            self.depths.pop()
        elif tag == "li" and self.open:
            self.open.pop()


def build_sidebar_branch_cache(hugo: str) -> list[str]:
    """A cached branch never carries one page's state into another page.

    Branches the current page is not in are rendered once and reused. Each
    row's state is recomputed here from the URLs alone, for every page, with
    hiding switched on and one page that expands a level further.
    """
    errors: list[str] = []
    walker = (ROOT / "layouts/_partials/shell/sidebar-tree-node.html").read_text()
    require('partialCached "shell/sidebar-tree-node.html" $child' in walker
            and "if or $shouldDelayActive (eq $p .) ($p.IsDescendant .)" in walker,
            "the content-tree walker renders every branch on every page again", errors)
    with tempfile.TemporaryDirectory(prefix="oink-shell-sidebar-cache-") as temporary:
        root = Path(temporary)
        source = root / "site"
        (source / "content").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"baseURL: https://example.org/\ntitle: Sidebar fixture\ntheme: {ROOT.name}\n"
            "disableKinds: [RSS, sitemap, taxonomy, term]\n"
            "params:\n  ui:\n    sidebar_menu_foldable: false\n    sidebar_menu_compact: true\n"
            "    sidebar_expand_levels: 0\n",
            encoding="utf-8",
        )
        deeper = "/docs/b/y/y1/"
        pages = ["/docs/"]
        for section, groups in (("a", ("x", "z")), ("b", ("y",))):
            pages.append(f"/docs/{section}/")
            pages += [f"/docs/{section}/{section}{n}/" for n in (1, 2)]
            for group in groups:
                pages.append(f"/docs/{section}/{group}/")
                pages += [f"/docs/{section}/{group}/{group}{n}/" for n in (1, 2)]
        for url in pages:
            leaf = url.strip("/").count("/") == 3 or re.fullmatch(r"/docs/[ab]/[ab]\d/", url)
            target = source / "content" / (url.strip("/") + (".md" if leaf else "/_index.md"))
            target.parent.mkdir(parents=True, exist_ok=True)
            extra = "sidebar_expand_levels: 2\n" if url == deeper else ""
            target.write_text(f"---\ntitle: {url}\n{extra}---\n\nBody.\n", encoding="utf-8")
        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(root / "public")],
            cwd=ROOT, text=True, capture_output=True,
        )
        require(result.returncode == 0,
                "sidebar cache fixture failed: " + (result.stdout + result.stderr)[-800:], errors)
        if result.returncode:
            return errors

        def parent(url: str) -> str:
            return url.rstrip("/").rsplit("/", 1)[0] + "/"

        checked = 0
        for page in pages:
            parser = SidebarRows()
            parser.feed((root / "public" / page.strip("/") / "index.html").read_text())
            rows = [row for row in parser.rows if row["href"] in pages]
            require({row["href"] for row in rows} == set(pages),
                    f"{page} lost sidebar rows: {sorted(set(pages) - {row['href'] for row in rows})}", errors)
            shown_levels = 3 if page == deeper else 1
            for row in rows:
                node = row["href"]
                on_path = page == node or page.startswith(node)
                near = (parent(node) == parent(page) or parent(node) == page
                        or (page != parent(node) and page.startswith(parent(node))))
                expected = {
                    "active": page == node, "current": page == node, "path": on_path,
                    "hidden": not (row["depth"] < shown_levels or on_path or near),
                }
                actual = {key: row[key] for key in expected}
                checked += 1
                if actual != expected:
                    errors.append(f"on {page} the sidebar row {node} is {actual}, expected {expected}")
                    break
        require(checked == len(pages) ** 2 or errors,
                f"the sidebar cache probe compared {checked} rows, not every row of every page", errors)
    return errors


def build_drawer_ownership(hugo: str) -> list[str]:
    """Landing and 404 pages must not advertise an absent reading sidebar."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-drawers-") as temporary:
        root = Path(temporary)
        source = root / "site"
        (source / "content").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"baseURL: https://example.org/\ntitle: Drawer fixture\ntheme: {ROOT.name}\n"
            "disableKinds: [RSS, sitemap, taxonomy, term]\n",
            encoding="utf-8",
        )
        for route, kind, layout in [
            ("_index", "book", "landing"),
            ("book-landing", "book", "landing"),
            ("docs-landing", "docs", "landing"),
            ("chapter", "book", ""),
        ]:
            (source / "content" / f"{route}.md").write_text(
                f"---\ntitle: {route}\ntype: {kind}\nlayout: {layout}\n"
                + ("cascade:\n  type: docs\n" if route == "_index" else "")
                +
                "sections:\n  - type: markdown\n    content: Drawer fixture.\n---\n\nContent.\n",
                encoding="utf-8",
            )
        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(root / "public")],
            cwd=ROOT, text=True, capture_output=True,
        )
        require(result.returncode == 0,
                "drawer fixture failed: " + (result.stdout + result.stderr)[-800:], errors)
        if result.returncode:
            return errors
        for route in ("", "book-landing/", "docs-landing/"):
            html = (root / "public" / route / "index.html").read_text()
            require("data-td-landing-menu-toggle" in html
                    and "data-td-shell-drawer-open" not in html
                    and 'id="td-shell-sidebar"' not in html,
                    f"{route or 'home'} exposes a shell drawer outside its Landing layout", errors)
        chapter = (root / "public/chapter/index.html").read_text()
        require("data-td-shell-drawer-open" in chapter
                and 'id="td-shell-sidebar"' in chapter
                and "data-td-landing-menu-toggle" not in chapter,
                "ordinary Book chapter lost its sole sidebar drawer", errors)
        not_found = (root / "public/404.html").read_text()
        require('class="td-404"' in not_found and "td-site-header" in not_found
                and "td-shell-sidebar" not in not_found
                and "data-td-shell-drawer-open" not in not_found,
                "stock 404 inherited a nonexistent sidebar from the Docs cascade", errors)
        (source / "layouts").mkdir()
        (source / "layouts/index.html").write_text(
            '{{ define "main" }}<h1>Custom homepage</h1>{{ end }}', encoding="utf-8",
        )
        (source / "content/_index.md").write_text("---\ntitle: Custom homepage\n---\n", encoding="utf-8")
        custom = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(root / "public")],
            cwd=ROOT, text=True, capture_output=True,
        )
        require(custom.returncode == 0,
                "custom homepage fixture failed: " + (custom.stdout + custom.stderr)[-800:], errors)
        if custom.returncode == 0:
            home = (root / "public/index.html").read_text()
            require("Custom homepage</h1>" in home and "data-td-landing-menu-toggle" in home
                    and "js/chunks/landing" in home,
                    "custom homepage drawer omitted its Landing runtime", errors)
    return errors


def build_shell_overrides(hugo: str) -> list[str]:
    """Consumer overrides can use breadcrumb state and the synchronous core APIs."""
    errors: list[str] = []
    shell_types = ("docs", "book", "swagger", "blog")
    with tempfile.TemporaryDirectory(prefix="oink-shell-topline-") as temporary:
        site = Path(temporary)
        partials = site / "layouts/_partials"
        (partials / "shell").mkdir(parents=True)
        (partials / "actions").mkdir()
        (partials / "hooks").mkdir()
        (partials / "script-resource.html").write_text(
            '{{ $js := .members | resources.Concat .target }}<script defer src="{{ $js.RelPermalink }}"></script>',
            encoding="utf-8",
        )
        (partials / "footer-data.html").write_text(
            '{{ return (dict "brand" (dict "name" .Path "logo" "/logo.svg")) }}', encoding="utf-8",
        )
        (partials / "navbar-entry-link.html").write_text(
            '<a data-menu-page="{{ .page.Path }}" href="{{ .entry.URL }}">{{ .entry.Name }}</a>',
            encoding="utf-8",
        )
        (partials / "hooks/body-end.html").write_text(
            '<script id="sidebar-restore">window.OinkSidebar.ready.then(() => {});</script>',
            encoding="utf-8",
        )
        (partials / "shell/breadcrumb-enabled.html").write_text(
            '{{ .Store.Set "breadcrumbPage" .RelPermalink }}{{ return false }}',
            encoding="utf-8",
        )
        (partials / "actions/title-menu.html").write_text(
            '{{ $page := . }}{{ if reflect.IsMap . }}{{ $page = .page }}{{ end }}'
            '<span data-breadcrumb-page="{{ $page.Store.Get "breadcrumbPage" }}" '
            'data-menu-map="{{ reflect.IsMap . }}"></span>',
            encoding="utf-8",
        )
        (site / "hugo.yaml").write_text(
            f"baseURL: https://example.org/\ntitle: Topline fixture\ntheme: {ROOT.name}\n"
            "params: {copyright: {authors: '[Credits](#credits)'}}\n"
            "menus:\n  main:\n    - {name: Manual, url: /docs/probe/}\n"
            "disableKinds: [RSS, sitemap, taxonomy, term]\n",
            encoding="utf-8",
        )
        for kind in shell_types:
            section = site / "content" / kind
            section.mkdir(parents=True)
            (section / "probe.md").write_text("---\ntitle: Probe\n---\n\n## Credits\n", encoding="utf-8")

        result = run_hugo_process(
            [hugo, "--source", str(site), "--themesDir", str(ROOT.parent)],
            cwd=ROOT, text=True, capture_output=True,
        )
        if result.returncode:
            return ["shell override fixture failed to build:\n" + result.stdout + result.stderr]
        html = (site / "public/docs/probe/index.html").read_text(encoding="utf-8")
        require('data-td-language-suggest=' not in html and 'js/chunks/language-core' not in html,
                "single-language site emitted the language suggestion", errors)
        before_hook, hook, _ = html.partition('<script id="sidebar-restore">')
        require(bool(hook) and '<script defer src="/js/chunks/keyboard.js"' in before_hook,
                "fixture did not apply the site chunk override and body-end hook", errors)
        for bundle in ("actions", "core"):
            tag = re.search(rf'<script\b[^>]*\bsrc="/js/{bundle}\.[^"]*"[^>]*>', before_hook)
            require(tag is not None and not re.search(r'\s(?:defer|async|type="module")(?=[\s=>])', tag.group()),
                    f"{bundle} must execute before the site's body-end hook", errors)
        for kind in shell_types:
            html = (site / "public" / kind / "probe/index.html").read_text(encoding="utf-8")
            require(f'data-menu-page="/{kind}/probe"' in html and
                    f'<span>/{kind}/probe</span>' in html,
                    f"{kind} navbar or fat footer lost the current page in a consumer override", errors)
            require(f'data-breadcrumb-page="/{kind}/probe/"' in html,
                    f"{kind} title menu did not observe the breadcrumb override's Page Store value", errors)
            require(f'href="/{kind}/probe/#credits">Credits</a>' in html,
                    f"{kind} footer copyright resolved Markdown outside the reader page", errors)
            expected_map = "true" if kind == "blog" else "false"
            require(f'data-menu-map="{expected_map}"' in html,
                    f"{kind} title menu override received the wrong context", errors)
    return errors


def build_blog_index_forms(hugo: str) -> list[str]:
    """Compare all four published forms and the paged reader toggle."""

    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-blog-index-") as temporary:
        root = Path(temporary)
        rows_overlay = root / "rows.yaml"
        rows_overlay.write_text(
            "params:\n  ui:\n    blog_index: list\n    blog_index_toggle: false\n",
            encoding="utf-8",
        )
        overlay = root / "cards.yaml"
        overlay.write_text(
            "params:\n  ui:\n    blog_index: cards\n    blog_index_columns: 4\n"
            "    blog_index_toggle: false\n",
            encoding="utf-8",
        )
        table_overlay = root / "table.yaml"
        table_overlay.write_text(
            "params:\n  ui:\n    blog_index: table\n    blog_index_toggle: false\n",
            encoding="utf-8",
        )
        toggle_overlay = root / "toggle.yaml"
        toggle_overlay.write_text(
            "params:\n  ui:\n    blog_index: list\n    blog_index_size: 2\n"
            "    blog_index_toggle: true\n",
            encoding="utf-8",
        )
        gallery_overlay = root / "gallery.yaml"
        gallery_overlay.write_text(
            "params:\n  ui:\n    blog_index: gallery\n    blog_index_toggle: false\n"
            "    blog_gallery:\n      mode: seamless\n      size: 280\n",
            encoding="utf-8",
        )
        invalid_gallery = root / "invalid-gallery.yaml"
        invalid_gallery.write_text(
            "params:\n  ui:\n    blog_index: gallery\n    blog_index_toggle: false\n"
            "    blog_gallery:\n      mode: invalid\n      size: 999\n",
            encoding="utf-8",
        )
        rendered: dict[str, str] = {}
        for name, extra in (("rows", (rows_overlay,)), ("cards", (overlay,)),
                            ("table", (table_overlay,)), ("toggle", (toggle_overlay,)),
                            ("gallery", (gallery_overlay,)), ("invalid-gallery", (invalid_gallery,))):
            public = root / name
            result = run_hugo_process(
                [hugo, "--source", str(ROOT / "tests/site"), "--themesDir", str(ROOT.parent),
                 "--destination", str(public), *fixture_config_args(*extra)],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )
            if result.returncode:
                return [f"blog index {name} form failed to build:\n" + result.stdout + result.stderr]
            index = public / "blog/oink/index.html"
            if not index.is_file():
                return [f"blog index {name} form did not render blog/oink/index.html"]
            rendered[name] = index.read_text(encoding="utf-8")
            if name == "invalid-gallery":
                require("blog_gallery.mode" in result.stdout + result.stderr
                        and "blog_gallery.size" in result.stdout + result.stderr,
                        "invalid gallery settings did not warn", errors)

        rows, cards = rendered["rows"], rendered["cards"]
        row_links = re.findall(
            r'<li class="td-blog-posts-list__item">.*?<a href="([^"]+)"', rows, re.S)
        card_links = re.findall(
            r'<article class="td-content-card td-blog-card">.*?'
            r'<a class="td-content-card__title" href="([^"]+)"', cards, re.S)
        require(len(row_links) > 1, "the blog fixture no longer has posts to compare", errors)
        require(row_links == card_links,
                f"the cards index does not list the posts the row index lists: {row_links} vs {card_links}",
                errors)
        # The list is one flat run: no year headings in either form, in the
        # order the metadata line's own dates already tell. (The footer's own
        # bare <h2> column titles are not the posts region's.)
        year_heading = re.compile(r"<h2>[^<]*20\d\d</h2>")
        require(not year_heading.search(rows) and not year_heading.search(cards),
                "an index form regrew year headings", errors)
        require('class="td-content-cards td-blog-cards"' in cards
                and 'style="--td-card-columns: 4"' in cards,
                "the cards index does not reuse the shared grid at the configured width", errors)
        require("td-blog-posts-list__item" not in cards, "the cards index still renders rows", errors)
        require("td-blog-card" not in rows, "the row index leaked the card form", errors)
        require(('td-blog-posts__pagination' in rows) == ('td-blog-posts__pagination' in cards),
                "the two index forms disagree about pagination", errors)
        require('src=""' not in cards, "the cards index emitted an empty image source", errors)

        gallery = rendered["gallery"]
        gallery_pattern = r'<a class="td-blog-gallery__link" href="([^"]+)"'
        require(re.findall(gallery_pattern, gallery) == row_links,
                "gallery changed the page selection or its ordering", errors)
        require(not re.search(r'<a class="td-blog-gallery__link"[^>]*\baria-label=', gallery)
                and 'class="td-blog-gallery__caption"' in gallery,
                "gallery links must take their names from their caption text", errors)
        require('data-td-mode="seamless" data-td-size="280"' in gallery
                and 'js/chunks/blog-gallery.' in gallery
                and 'data-td-expo-viewer' not in gallery,
                "gallery lost its settings/runtime or gained a photo viewer", errors)
        require('data-td-mode="wall" data-td-size="240"' in rendered["invalid-gallery"],
                "invalid gallery settings did not use safe defaults", errors)
        require('td-blog-posts-list__item' not in gallery and 'class="td-content-cards td-blog-cards"' not in gallery,
                "standalone gallery leaked another form", errors)

        # A standalone table remains an unpaginated archive.
        table = rendered["table"]
        table_links = re.findall(
            r'<td class="td-blog-table__title"><a href="([^"]+)"', table)
        require(table_links == row_links,
                f"the table index does not list the posts the row index lists: {table_links}",
                errors)
        require("td-blog-posts__paged" not in table
                and "td-blog-posts__pagination" not in table
                and not year_heading.search(table),
                "the table form still carries year groups or pagination", errors)
        require('class="td-blog-table"' in table and "td-badge" in table,
                "the table form lost its structure or its tag badges", errors)
        require(not (root / "table/blog/oink/page").exists(),
                "a table-only index still generated pager pages", errors)

        # Only an index carrying every form answers to the stored choice; the
        # attribute is written from localStorage on every shell page, so an
        # index published in one form must be immune to it.
        require(all('data-td-blog-forms="all"' not in rendered[name]
                    for name in ("rows", "cards", "table", "gallery")),
                "a single-form index claims to carry every form", errors)
        require('data-td-blog-forms="all"' in rendered["toggle"],
                "the toggle index does not mark that it carries every form", errors)

        # Toggle mode paginates list, cards, and gallery; table stays a complete unpaginated archive.
        toggle = rendered["toggle"]
        toggle_rows = re.findall(
            r'<li class="td-blog-posts-list__item">.*?<a href="([^"]+)"', toggle, re.S)
        toggle_cards = re.findall(
            r'<article class="td-content-card td-blog-card">.*?'
            r'<a class="td-content-card__title" href="([^"]+)"', toggle, re.S)
        toggle_table = re.findall(
            r'<td class="td-blog-table__title"><a href="([^"]+)"', toggle)
        require(toggle_rows == toggle_cards == re.findall(gallery_pattern, toggle),
                "paged toggle forms do not share the first pager slice", errors)
        require(toggle_table == row_links,
                f"toggle table truncated the archive instead of listing all posts: {toggle_table} vs {row_links}",
                errors)
        second_path = root / "toggle/blog/oink/page/2/index.html"
        require(second_path.is_file(), "toggle fixture did not generate a second page", errors)
        if second_path.is_file():
            second = second_path.read_text(encoding="utf-8")
            require('<link rel="prev" href="/blog/oink/">' in second,
                    "blog pagination head points into the article chain", errors)
            require('data-td-pager-next' not in second and 'role="button"' not in
                    second.split('td-blog-posts__pagination', 1)[-1].split('</nav>', 1)[0],
                    "blog list leaked article navigation or button roles", errors)
            second_rows = re.findall(
                r'<li class="td-blog-posts-list__item">.*?<a href="([^"]+)"', second, re.S)
            second_table = re.findall(
                r'<td class="td-blog-table__title"><a href="([^"]+)"', second)
            require(second_rows == re.findall(gallery_pattern, second),
                    "paged toggle forms do not share the second pager slice", errors)
            require(second_table == row_links,
                    "toggle table on page two no longer lists the complete archive", errors)
    return errors


def build_blog_card_fixture(hugo: str) -> list[str]:
    """A card processes a bundled image, links out, and survives having none."""

    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-blog-card-") as temporary:
        root = Path(temporary)
        source = root / "site"
        public = root / "public"
        (source / "content/blog/bundled").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Blog card fixture
theme: {ROOT.name}
disableKinds: [RSS, sitemap, taxonomy, term]
params:
  offline_search: false
  ui:
    blog_index: cards
    blog_index_toggle: true
""",
            encoding="utf-8",
        )
        (source / "content/blog/_index.md").write_text(
            "---\ntitle: Blog\ntype: blog\ncascade:\n  type: blog\n---\n", encoding="utf-8")
        (source / "content/blog/bundled/index.md").write_text(
            "---\ntitle: Bundled\ndate: 2026-08-13\n"
            "description: Bundle description takes precedence.\n"
            "summary: This summary must not replace the description.\n"
            "---\n\nA post with its image beside it.\n",
            encoding="utf-8")
        shutil.copyfile(
            ROOT / "tests/site/content/fixtures/lists/shot-a.png",
            source / "content/blog/bundled/featured.png",
        )
        (source / "content/blog/external.md").write_text(
            "---\ntitle: External\ndate: 2026-08-12\n"
            "summary: A post that lives somewhere else.\n"
            "manual_link: https://example.net/post/\n---\n\nBody.\n",
            encoding="utf-8")
        (source / "content/blog/plain.md").write_text(
            "---\ntitle: Plain\ndate: 2026-08-11\n---\n\nA post with no image at all.\n",
            encoding="utf-8")
        # The other way to have no image: a section cascades one and a page
        # turns it off. `images` is Hugo's key at every level, so an empty
        # list is the only opt-out a page has.
        (source / "content/blog/cleared").mkdir()
        (source / "content/blog/cleared/_index.md").write_text(
            "---\ntitle: Cleared\ncascade:\n  images: [/images/cascaded.png]\n---\n",
            encoding="utf-8")
        (source / "content/blog/cleared/post.md").write_text(
            "---\ntitle: Opted out\ndate: 2026-08-10\nimages: []\n---\n\nA post that turned its inherited image off.\n",
            encoding="utf-8")

        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(public)],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            return ["blog card fixture failed to build:\n" + result.stdout + result.stderr]
        index = public / "blog/index.html"
        if not index.is_file():
            return ["blog card fixture did not render blog/index.html"]

        cards = [
            item.split("</article>", 1)[0]
            for item in index.read_text(encoding="utf-8").split(
                '<article class="td-content-card td-blog-card">')[1:]
        ]
        require(len(cards) == 4, f"the card fixture rendered {len(cards)} cards, not 4", errors)
        by_title = {
            match.group(1): card
            for card in cards
            if (match := re.search(r'class="td-content-card__title"[^>]*>([^<]+)<', card))
        }
        require(set(by_title) == {"Bundled", "External", "Plain", "Opted out"},
                f"the card fixture titles drifted: {sorted(by_title)}", errors)

        bundled = by_title.get("Bundled", "")
        require("Bundle description takes precedence." in bundled
                and "This summary must not replace" not in bundled,
                "the authored description lost precedence over summary", errors)
        # Hugo names a processed image differently across the supported
        # versions; what has to hold is that the card points at one, not at
        # the original the row form still emits.
        processed = re.search(r'<img class="td-blog-card__image" src="([^"]+)"', bundled)
        require(processed is not None
                and "_hu" in processed.group(1)
                and 'width="640" height="360"' in bundled,
                f"a bundled lead image is not cropped to 16:9 by Hugo: {bundled[:200]}", errors)

        external = by_title.get("External", "")
        require('href="https://example.net/post/"' in external
                and 'target="_blank"' in external
                and 'rel="noopener"' in external
                and "fa-arrow-up-right-from-square" in external,
                "the external card lost its target, rel, or affordance", errors)
        require("A post that lives somewhere else." in external,
                "the external card lost its authored summary fallback", errors)

        rows = [
            item.split("</li>", 1)[0]
            for item in index.read_text(encoding="utf-8").split(
                '<li class="td-blog-posts-list__item">')[1:]
        ]
        external_row = next((row for row in rows if ">External<" in row), "")
        require('href="https://example.net/post/"' in external_row
                and 'target="_blank"' in external_row
                and 'rel="noopener"' in external_row
                and "A post that lives somewhere else." in external_row,
                "the external list row drifted from the card link or summary contract", errors)

        plain = by_title.get("Plain", "")
        require("<img" not in plain, "a post with no image still renders an image slot", errors)
        require("A post with no image at all." in plain,
                "a card without an image lost its summary too", errors)

        cleared = by_title.get("Opted out", "")
        require("<img" not in cleared and "cascaded.png" not in cleared,
                "`images: []` no longer turns off an inherited lead image", errors)

        galleries = index.read_text(encoding="utf-8").split('data-gallery-item')[1:]
        require(len(galleries) == 4, "gallery dropped a post without a cover", errors)
        gallery_html = index.read_text(encoding="utf-8").split('data-gallery-grid>', 1)[1].split('</section>', 1)[0]
        require('href="https://example.net/post/"' in gallery_html
                and 'rel="noopener noreferrer"' in gallery_html,
                "gallery lost external manual_link semantics", errors)
        require("A post that lives somewhere else." in gallery_html,
                "gallery lost the authored summary fallback", errors)
        require(gallery_html.count('is-missing') == 3 and gallery_html.count('<img ') == 1,
                "gallery missing-cover fallback or images: [] drifted", errors)
        require('loading="lazy"' in gallery_html and 'alt=""' in gallery_html
                and 'width="' in gallery_html and 'height="' in gallery_html,
                "gallery lost lazy loading or known image dimensions", errors)
    return errors


def build_share_fixture(hugo: str) -> list[str]:
    """The share bar, end to end, on a site that opts every target in.

    One assertion per URL shape, because the shapes are what a platform's own
    documentation dictates and what a typo in the catalog would silently break:
    `url`+`text`, `url` alone, a `mailto:` whose subject precedes its body, one
    merged "Title URL" string, Pinterest's pin with its `media` image, and an
    assistant prompt naming the permalink.

    A build carrying every share target still passes the product-level trust
    check without --third-party. The QR resource stays on the site's origin.
    """

    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-shell-share-") as temporary:
        root = Path(temporary)
        source = root / "site"
        public = root / "public"
        (source / "content/blog").mkdir(parents=True)
        (source / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Share fixture
theme: {ROOT.name}
disableKinds: [sitemap, taxonomy, term]
outputs:
  page: [HTML, markdown, print]
params:
  offline_search: false
  ui:
    feedback: true
    share: [x, bluesky, mastodon, facebook, linkedin, reddit, hackernews,
            telegram, whatsapp, line, pinterest, weibo, chatgpt, claude,
            email, qr, copy]
""",
            encoding="utf-8",
        )
        (source / "content/blog/_index.md").write_text(
            "---\ntitle: Blog\ncascade:\n  type: blog\n---\n\nList.\n",
            encoding="utf-8",
        )
        (source / "content/blog/shared.md").write_text(
            "---\ntitle: Shared & titled\ndate: 2026-08-19\n---\n\nBody.\n",
            encoding="utf-8",
        )
        (source / "content/blog/quiet.md").write_text(
            "---\ntitle: Quiet\ndate: 2026-08-18\nshare: false\n---\n\nBody.\n",
            encoding="utf-8",
        )
        (source / "content/blog/pinned.md").write_text(
            "---\ntitle: Pinned\ndate: 2026-08-17\n"
            "images: [/images/pin.png]\nshare: [pinterest]\n---\n\nBody.\n",
            encoding="utf-8",
        )
        # Encode a literal expected URL separately. A query-escaped URL or the
        # path alone produces different PNG bytes even if the rendered link is right.
        oracle = source / "layouts/_partials/hooks/body-end.html"
        oracle.parent.mkdir(parents=True)
        oracle.write_text(
            '{{ if .IsHome }}{{ with images.QR "https://example.org/blog/shared/" '
            '(dict "targetDir" "qr-reference" "scale" 5) }}'
            '{{ $publish := .RelPermalink }}{{ end }}{{ end }}', encoding="utf-8",
        )
        result = run_hugo_process(
            [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
             "--destination", str(public)],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            return ["share fixture failed to build:\n" + result.stdout + result.stderr]

        shared = (public / "blog/shared/index.html").read_text(encoding="utf-8")
        for marker in (
            'class="td-share d-print-none"',
            'href="https://x.com/intent/post?url=https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F'
            '&amp;text=Shared%20%26%20titled"',
            'href="mailto:?subject=Shared%20%26%20titled'
            '&amp;body=https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F"',
            'href="https://www.facebook.com/sharer/sharer.php'
            '?u=https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F"',
            'href="https://bsky.app/intent/compose?text=Shared%20%26%20titled'
            '%20https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F"',
            'href="https://wa.me/?text=Shared%20%26%20titled'
            '%20https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F"',
            'href="https://share.joinmastodon.org/#text=Shared%20%26%20titled'
            '%20https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F"',
            'href="https://social-plugins.line.me/lineit/share'
            '?url=https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F'
            '&amp;text=Shared%20%26%20titled"',
            'href="https://claude.ai/new?q=Read%20from'
            '%20https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F'
            '%20so%20I%20can%20ask%20questions%20about%20it."',
            'data-td-action="copy_link" data-td-url="https://example.org/blog/shared/"',
        ):
            require(marker in shared, f"share fixture page lacks {marker}", errors)
        require(shared.count('class="td-share__item td-share__item--') == 17,
                "share fixture page did not render one control per target", errors)
        panel = re.search(r'popovertarget="([^"]+)"', shared)
        require(panel is not None and f'id="{panel[1]}" popover="auto"' in shared,
                "QR button does not control its local popover", errors)
        require('class="td-share__qr-copy" hidden data-td-action="copy_link" '
                'data-td-url="https://example.org/blog/shared/"' in shared,
                "QR copy control does not use the shared permalink action", errors)
        figure = re.search(r'<figure class="td-share__qr-panel"[^>]*>(.*?)</figure>', shared, re.S)
        require(figure is not None and figure[1].count("<button ") == 1 and "<a " not in figure[1]
                and '<span class="td-share__qr-url" dir="ltr">https://example.org/blog/shared/</span>'
                in figure[1].replace("<wbr>", ""),
                "QR caption must expose one copy action and the exact readable address", errors)
        published = list((public / "images/qr").glob("*.png"))
        reference = list((public / "qr-reference").glob("*.png"))
        require(len(published) == len(reference) == 1 and
                published[0].read_bytes() == reference[0].read_bytes() and
                f'src="/images/qr/{published[0].name}"' in shared,
                "QR panel must publish the PNG for the exact page permalink", errors)
        # A page with no representative image leaves `media` off rather than
        # sending Pinterest an empty one.
        require('?url=https%3A%2F%2Fexample.org%2Fblog%2Fshared%2F'
                '&amp;description=Shared%20%26%20titled"' in shared,
                "Pinterest gained an empty media parameter", errors)

        pinned = (public / "blog/pinned/index.html").read_text(encoding="utf-8")
        require('href="https://www.pinterest.com/pin/create/button/'
                '?url=https%3A%2F%2Fexample.org%2Fblog%2Fpinned%2F'
                '&amp;description=Pinned'
                '&amp;media=https%3A%2F%2Fexample.org%2Fimages%2Fpin.png"' in pinned,
                "a pin no longer carries the page's own representative image", errors)
        rendered_order = [
            shared.find("data-td-share"),
            shared.find("data-td-feedback"),
            shared.find("data-td-page-annotation"),
            shared.find("data-td-pager"),
        ]
        require(all(index >= 0 for index in rendered_order)
                and rendered_order == sorted(rendered_order),
                "rendered share/feedback/annotation/pager order drifted", errors)

        quiet = (public / "blog/quiet/index.html").read_text(encoding="utf-8")
        require("td-share" not in quiet, "share: false still rendered a bar", errors)
        for kind, relative in (("list", "blog/index.html"), ("home", "index.html")):
            page = (public / relative).read_text(encoding="utf-8")
            require("td-share" not in page, f"share bar leaked onto the {kind} page", errors)
        for path in ("blog/index.xml", "blog/shared/index.md", "_print/blog/shared/index.html"):
            output = (public / path).read_text(encoding="utf-8")
            require("td-share" not in output and "/images/qr/" not in output,
                    f"share controls or QR image leaked into {path}", errors)

        trust = subprocess.run(
            [sys.executable, str(ROOT / "bin/check-output-security.py"),
             "--public", str(public), "--base-url", "https://example.org/"],
            capture_output=True,
            text=True,
            check=False,
        )
        require(trust.returncode == 0,
                "a site with every share target on no longer passes the trust check "
                "without --third-party:\n" + trust.stdout.strip(), errors)

        (source / "content/blog/qr-only.md").write_text(
            "---\ntitle: Scan\nshare: [qr]\n---\n\nBody.\n", encoding="utf-8",
        )
        for base, warning in (("/guide/", "absolute HTTP(S) baseURL"),
                              ("https://example.org/" + "p" * 3000 + "/", "cannot encode the permalink")):
            result = run_hugo_process(
                [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                 "--baseURL", base, "--destination", str(public)],
                cwd=ROOT, text=True, capture_output=True,
            )
            require(result.returncode == 0 and warning in result.stdout + result.stderr,
                    f"unusable QR address should warn about {warning} and build", errors)
            shared = (public / "blog/shared/index.html").read_text(encoding="utf-8")
            only = public / "blog/qr-only/index.html"
            require("popovertarget=" not in shared and 'data-td-action="copy_link" data-td-url=' in shared
                    and only.is_file() and "data-td-share" not in only.read_text(encoding="utf-8"),
                    "an unusable QR address left an empty bar or removed other share controls", errors)
    return errors


def build_content_end_fixture(hugo: str) -> list[str]:
    """Site overrides run once, outside the body used by search and static outputs."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-content-end-") as tmp:
        site = Path(tmp)
        (site / "hugo.yaml").write_text(f"""baseURL: https://example.org/
title: Hooks
theme: {ROOT.name}
languages:
  en: {{weight: 1}}
  zh: {{weight: 2}}
params:
  offline_search: true
  offline_search_index: content
outputs:
  home: [HTML, LLMS, NAVJSON]
  section: [HTML, markdown, print, RSS, LLMSFULL]
  page: [HTML, markdown]
""")
        hooks = site / "layouts/_partials/hooks"
        hooks.mkdir(parents=True)
        (site / "layouts/_td-content-after-header.html").write_text("<aside>BeforeProbe</aside>")
        (hooks / "content-end.html").write_text(
            '<aside>EndProbe {{ .Language.Lang }} {{ .Title }}</aside>')
        (site / "content").mkdir()
        for suffix, kind in (("", "docs"), (".zh", "book")):
            (site / f"content/_index{suffix}.md").write_text(
                f"---\ntitle: {kind}-home\ntype: {kind}\n---\n\nBodyProbe.\n")
        for kind in ("docs", "book", "blog", "swagger"):
            section = site / "content" / kind
            section.mkdir(parents=True)
            for lang in ("", ".zh"):
                for file in ("_index", "article"):
                    (section / f"{file}{lang}.md").write_text(
                        f"---\ntitle: {kind}-{file}\n---\n\nBodyProbe.\n")
        public = site / "public"
        result = run_hugo_process(
            [hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
             "--destination", str(public), "--printPathWarnings"],
            cwd=ROOT, capture_output=True, text=True)
        if result.returncode:
            return ["content-end fixture failed: " + result.stdout + result.stderr]
        for prefix, lang, home_type in (("", "en", "docs"), ("zh/", "zh", "book")):
            home = (public / prefix / "index.html").read_text()
            require(home.count(f"EndProbe {lang} {home_type}-home") == 1,
                    f"{home_type} Home must run the content-end hook once", errors)
            for kind in ("docs", "book", "blog", "swagger"):
                for leaf in ("", "article/"):
                    rel = f"{prefix}{kind}/{leaf}index.html"
                    html = (public / rel).read_text()
                    if kind == "swagger" or (kind == "blog" and not leaf):
                        require("EndProbe" not in html, f"{rel}: unexpected content-end", errors)
                        continue
                    title = f"{kind}-" + ("article" if leaf else "_index")
                    markers = ["BeforeProbe", "BodyProbe", f"EndProbe {lang} {title}"]
                    if not leaf:
                        markers.append('class="td-section-index ')
                    markers.append('class="td-page-end"')
                    body = html.partition('<div class="td-content">')[2].partition("</main>")[0]
                    indexes = [body.find(m) for m in markers]
                    require(html.count("EndProbe") == 1 and body.count("BodyProbe") == 1
                            and min(indexes) >= 0 and indexes == sorted(indexes),
                            f"{rel}: expected one body and ordered hooks, got {indexes}", errors)
        for pattern in ("*.md", "*.xml", "llms*.txt", "navigation.json", "offline-search-index*.json",
                        "_print/**/index.html"):
            files = list(public.rglob(pattern))
            require(bool(files), f"missing content-end isolation sample {pattern}", errors)
            for file in files:
                require("EndProbe" not in file.read_text(),
                        f"content-end leaked into {file.relative_to(public)}", errors)
    return errors


def build_ribbons_fixture(hugo: str) -> list[str]:
    """Top ribbons default off, opt in cleanly, stay above the navbar, and omit from non-HTML."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-ribbons-") as temporary:
        root = Path(temporary)

        # 1. Defaults: all three top ribbons stay completely off on a bilingual multi-version site.
        quiet = root / "quiet"
        for rel in ("content/_index.md", "content/_index.zh.md",
                    "content/docs/guide.md", "content/docs/guide.zh.md",
                    "content/v1/docs/old.md", "content/v1/docs/old.zh.md"):
            p = quiet / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            extra = "version_status: archived\n" if "v1/" in rel else ""
            p.write_text(f"---\ntitle: Page\n{extra}---\nBody.\n", encoding="utf-8")
        (quiet / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Quiet ribbons
theme: {ROOT.name}
defaultContentLanguage: en
defaultContentVersion: v2
versions:
  v2: {{weight: 1}}
  v1: {{weight: 2}}
languages:
  en: {{weight: 1, locale: en-US}}
  zh: {{weight: 2, locale: zh-CN}}
module:
  mounts:
    - {{source: content, target: content, files: ['! v1/**'], sites: {{matrix: {{versions: [v2]}}}}}}
    - {{source: content/v1, target: content, sites: {{matrix: {{versions: [v1]}}}}}}
""",
            encoding="utf-8",
        )
        res = run_hugo_process(
            [hugo, "--source", str(quiet), "--themesDir", str(ROOT.parent), "--destination", str(quiet / "public")],
            cwd=ROOT, text=True, capture_output=True,
        )
        if res.returncode:
            return ["quiet ribbons fixture failed:\n" + res.stdout + res.stderr]
        for rel in ("index.html", "docs/guide/index.html", "v1/docs/old/index.html"):
            html = (quiet / "public" / rel).read_text(encoding="utf-8")
            require("td-ribbons" not in html and "data-td-language-suggest=" not in html
                    and "td-ribbon--version" not in html and "td-ribbon--announcement" not in html,
                    f"default-off ribbons leaked markup onto {rel}", errors)

        # 2. Opt-in: announcement (map + page override), language_suggest: home, version_banner: archived.
        active = root / "active"
        literals = {
            "shortcode": "Use `{{< review-example >}}`.",
            "raw": "Press <kbd data-example='key'>Enter</kbd>.",
            "mixed": "Use `List<T>` and <em>raw markup</em>.",
            "unclosed": "Unclosed `code and <em>raw markup</em>.",
            "escaped": r"Escaped \` and <em>raw markup</em> \`.",
            "block": "# Release notes",
            "multiline": "First line\n- Second line",
            "image": "![Example](/cover.png)",
            "reference": "[guide]: /docs/guide/",
            "math": r"Use \(x + y\).",
        }
        for rel, fm in (
            ("content/_index.md", "title: Home"),
            ("content/_index.zh.md", "title: 首页"),
            ("content/_index.de.md", "title: Startseite"),
            ("content/_index.fr.md", "title: Accueil"),
            ("content/docs/_index.md", "title: Docs\ncascade:\n  - target: {path: /docs/child}\n    params: {language_suggest: true, announcement: {text: Inherited notice}}"),
            ("content/docs/child.md", "title: Child"),
            ("content/docs/child.zh.md", "title: 子页"),
            ("content/docs/guide.md", "title: Guide\ntype: docs"),
            ("content/docs/guide.zh.md", "title: 指南\ntype: docs"),
            ("content/docs/quiet.md", "title: Quiet\ntype: docs\nannouncement: false\nlanguage_suggest: true"),
            ("content/docs/quiet.zh.md", "title: 安静\ntype: docs\nannouncement: false"),
            ("content/inherited/_index.md", "title: Section\ncascade: {params: {announcement: {text: Notice, tone: neon}}}"),
            ("content/inherited/first.md", "title: First"),
            ("content/inherited/second.md", "title: Second"),
            ("content/v1/docs/_index.md", "title: Archive\noutputs: [HTML, print, markdown, RSS, LLMSFULL]"),
            ("content/v1/docs/archived.md", "title: Archived\ntype: docs\nversion_status: archived\nlanguage_suggest: true"),
            ("content/v1/docs/archived.zh.md", "title: 归档\ntype: docs\nversion_status: archived\nlanguage_suggest: true"),
            ("content/v1/docs/suppressed.md", "title: Suppressed\ntype: docs\nversion_status: archived\nversion_banner: false"),
            ("content/v1/docs/ordinary.md", "title: Ordinary\ntype: docs"),
            ("content/v1/docs/guide.md", "title: Guide\ntype: docs"),
            ("content/v1/docs/guide.zh.md", "title: 指南\ntype: docs"),
        ):
            p = active / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"---\n{fm}\n---\nBody.\n", encoding="utf-8")
        for name, literal in literals.items():
            (active / f"content/docs/{name}.md").write_text(
                f"---\ntitle: Literal\nannouncement: {json.dumps(literal)}\n---\nBody.\n")
        (active / "i18n").mkdir()
        (active / "i18n/zh-cn.yaml").write_text(
            'language_suggest_message: "{{ .Language }} <译文> & 原文"\n'
            'language_suggest_action: \'阅读 "{{ .Language }}"\'\n')
        (active / "i18n/en.yaml").write_text('language_suggest_message: "Missing placeholder"\n')
        (active / "i18n/de.yaml").write_text(
            'language_suggest_message: "{{ .Language }} und {{ .Language }}"\n'
            'language_suggest_action: "{{ .Language }} oder {{ .Language }}"\n')
        (active / "i18n/fr.yaml").write_text('language_suggest_action: "Lire la traduction"\n')
        (active / "hugo.yaml").write_text(
            f"""baseURL: https://example.org/
title: Active ribbons
markup:
  goldmark:
    renderer: {{unsafe: true}}
theme: {ROOT.name}
defaultContentLanguage: en
defaultContentVersion: v2
outputs:
  home: [HTML, LLMS]
  page: [HTML, print, markdown]
  section: [HTML, print, markdown, RSS]
versions:
  v2: {{weight: 1}}
  v1: {{weight: 2}}
languages:
  en: {{weight: 1, locale: en-US, label: English}}
  de: {{weight: 3, locale: de-DE, label: Deutsch}}
  fr: {{weight: 4, locale: fr-FR, label: "   "}}
  zh:
    weight: 2
    locale: zh-CN
    label: "中文 & <简体>"
    params:
      ui:
        announcement: {{tone: warning}}
params:
  ui:
    language_suggest: home
    version_banner: archived
    announcement:
      id: rel-19
      text: "RibbonOnlyMarker **Read** *the* `guide` `2 < 3` `List<T>` ``curl <url>`` [here](/docs/guide/)."
      dismissible: true
      tone: accent
      icon: fa-solid fa-bullhorn
module:
  mounts:
    - {{source: content, target: content, files: ['! v1/**'], sites: {{matrix: {{versions: [v2]}}}}}}
    - {{source: content/v1, target: content, sites: {{matrix: {{versions: [v1]}}}}}}
""",
            encoding="utf-8",
        )
        res = run_hugo_process(
            [hugo, "--source", str(active), "--themesDir", str(ROOT.parent), "--destination", str(active / "public")],
            cwd=ROOT, text=True, capture_output=True,
        )
        if res.returncode:
            return ["active ribbons fixture failed:\n" + res.stdout + res.stderr]
        pub = active / "public"
        home = (pub / "index.html").read_text(encoding="utf-8")
        require('class="td-ribbons"' in home and '<header class="td-site-header' in home
                and home.index('class="td-ribbons"') < home.index('<header class="td-site-header'),
                "home did not render td-ribbons before navbar", errors)
        require('td-ribbon--announcement td-ribbon--tone-accent' in home
                and 'data-td-announcement="rel-19"' in home
                and 'fa-solid fa-bullhorn td-ribbon__icon' in home
                and 'href="/docs/guide/"' in home
                and '<strong>Read</strong> <em>the</em> <code>guide</code> <code>2 &lt; 3</code>' in home
                and '<code>List&lt;T&gt;</code> <code>curl &lt;url&gt;</code> <a href="/docs/guide/"' in home
                and 'displaying literal text: "RibbonOnlyMarker' not in res.stdout + res.stderr
                and 'data-td-announcement-close' in home
                and 'data-td-language-suggest="zh-CN"' in home,
                "home missed announcement or language ribbon attributes", errors)

        guide = (pub / "docs/guide/index.html").read_text(encoding="utf-8")
        require('class="td-ribbons td-ribbons--sidebar"' in guide
                and 'td-ribbon--announcement' in guide
                and 'data-td-language-suggest=' not in guide
                and 'js/chunks/language-core' in guide,
                "docs guide under language_suggest: home should keep announcement + preference tracker without suggestion template", errors)

        zh_home = (pub / "zh/index.html").read_text()
        require('aria-label="阅读 &#34;中文 &amp; &lt;简体&gt;&#34;">中文 &amp; &lt;简体&gt;</a>'
                '<span aria-hidden="true"> &lt;译文&gt; &amp; 原文</span>' in home,
                "the suggestion must follow the site's word order and escape the name, action and copy", errors)
        for key, tag in (("message", "en-US"), ("message", "de-DE"), ("action", "de-DE"), ("action", "fr-FR")):
            require(f"language_suggest_{key} for {tag}" in res.stdout + res.stderr,
                    f"{tag}: missing or repeated language placeholder in {key} must warn", errors)
        require('Missing placeholder' not in zh_home and 'aria-label="Read in English">English</a></div>' in zh_home,
                "an invalid message must preserve the link and valid action", errors)
        require('data-nosnippet><a href="/de/" hreflang="de-DE" data-td-language-action>Deutsch</a></div>' in home,
                "repeated placeholders should leave only the native name as the link and accessible name", errors)
        require('Aussi disponible en </span><a href="/fr/" hreflang="fr-FR" data-td-language-action>fr</a>' in home
                and 'hreflang="fr-FR" dir="ltr">fr</a>' in home,
                "a blank label must fall back to the language key in the menu and suggestion, preserving valid copy", errors)
        require("td-ribbon--tone-warning" in zh_home and 'data-td-announcement="rel-19"' in zh_home
                and "RibbonOnlyMarker" in zh_home, "localized announcement did not inherit global fields", errors)
        child = (pub / "docs/child/index.html").read_text()
        require("Inherited notice" in child and "RibbonOnlyMarker" not in child
                and "data-td-language-suggest=" in child, "targeted cascade did not override ribbon policies", errors)
        for start in ('data-td-announcement="rel-19"><script>', '</template><script>'):
            def boot(html):
                return html.partition(start)[2].partition("</script>")[0]
            require(boot(home) and boot(home) == boot(zh_home),
                    f"EN/ZH inline boot bytes differ or are absent after {start}", errors)
        quiet_page = (pub / "docs/quiet/index.html").read_text(encoding="utf-8")
        require('td-ribbon--announcement' not in quiet_page and 'data-td-language-suggest="zh-CN"' in quiet_page,
                "page overrides (announcement: false, language_suggest: true) did not take effect", errors)

        archived_page = (pub / "v1/docs/archived/index.html").read_text(encoding="utf-8")
        suppressed_page = (pub / "v1/docs/suppressed/index.html").read_text(encoding="utf-8")
        ordinary_page = (pub / "v1/docs/ordinary/index.html").read_text(encoding="utf-8")
        require('td-ribbon--version td-ribbon--archived' in archived_page
                and 'fa-box-archive td-ribbon__icon' in archived_page,
                "version_banner: archived did not emit archived ribbon", errors)
        require('td-ribbon--version' not in suppressed_page,
                "version_banner: false page override failed to suppress archived ribbon", errors)
        require('td-ribbon--version' not in ordinary_page,
                "version_banner: archived unexpectedly rendered ribbon on unarchived non-default version", errors)

        from html import unescape
        for name, literal in literals.items():
            html = (pub / f"docs/{name}/index.html").read_text()
            body = re.search(r'<div class="td-ribbon__body">(.*?)</div>', html, re.S)
            require(body and "<" not in body[1] and unescape(body[1]) == literal
                    and f"at /docs/{name}" in res.stdout + res.stderr,
                    f"{name}: unsupported announcement should warn and display as literal text", errors)
        for name in ("first", "second"):
            diagnostic = f'invalid announcement.tone "neon" at /inherited/{name} '
            html = (pub / f"inherited/{name}/index.html").read_text()
            require((res.stdout + res.stderr).count(diagnostic) == 1 and "td-ribbon--tone-neutral" in html,
                    f"{name}: invalid cascade should name the effective page and use the neutral tone", errors)
        for locale in ("", "zh/"):
            html = (pub / f"v1/{locale}docs/archived/index.html").read_text()
            require(all(mark in html for mark in ("RibbonOnlyMarker", "data-td-language-suggest=",
                                                  "td-ribbon--archived", 'role="note"')),
                    f"{locale}archive did not exercise all three ribbons", errors)
        for rel, marker in (
            ("v1/_print/docs/archived/index.html", "Body."),
            ("v1/docs/archived/index.md", "Body."),
            ("v1/docs/index.xml", "Archived"),
            ("v1/llms.txt", "Archived"),
            ("v1/docs/llms-full.txt", "Body."),
        ):
            output = pub / rel
            text = output.read_text() if output.is_file() else ""
            require(marker in text and not any(token in text for token in
                    ("RibbonOnlyMarker", "td-ribbon", "data-td-language-suggest", "td-announcement:")),
                    f"{rel}: expected representative content without ribbon markup, copy or boots", errors)
    return errors


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--hugo", default="hugo")
    args = parser.parse_args()
    errors = (check_sources() + build_example(args.hugo) + build_footer_utilities_fixture(args.hugo)
              + build_self_root_fixture(args.hugo)
              + build_root_menu_visibility(args.hugo)
              + build_featured_image_rejection(args.hugo)
              + build_navbar_menu_columns(args.hugo) + build_drawer_ownership(args.hugo)
              + build_term_thumbnails(args.hugo) + build_sidebar_branch_cache(args.hugo)
              + build_shell_overrides(args.hugo)
              + build_blog_index_forms(args.hugo) + build_blog_card_fixture(args.hugo)
              + build_share_fixture(args.hugo) + build_ribbons_fixture(args.hugo)
              + build_content_end_fixture(args.hugo))
    if errors:
        print("shell and page-end checks failed:")
        for error in errors:
            print(f"  {error}")
        return 1
    print("navigation and page-end checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
