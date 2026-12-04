#!/usr/bin/env python3
"""Check runtime isolation and transient-surface wiring."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    try:
        search_enabled = read("layouts/_partials/shell/search-enabled.html")
        head = read("layouts/_partials/head.html")
        scripts = read("layouts/_partials/scripts.html")
        content = read("layouts/_partials/content/render.html")
        derived = read("layouts/_partials/content/register-derived.html")
        search_input = read("layouts/_partials/search-input.html")
        docs_shell = read("assets/js/docs-shell.js")
        palette = read("assets/js/command-palette.js")
        coordinator = read("assets/js/surface-coordinator.js")
        base = read("assets/js/base.js")
        clipboard = read("assets/js/clipboard.js")
        clipboard_consumers = "".join(
            read(path)
            for path in (
                "assets/js/action-registry.js",
                "assets/js/asset-list.js",
                "assets/js/code-block.js",
                "assets/js/landing.js",
            )
        )

        # The predicate must combine the site opt-in, the shell surface, and a
        # print exclusion, reading the active format from the tdOutputFormat
        # page-store key that every baseof template sets.
        resolves_format = '"tdOutputFormat"' in search_enabled
        require(
            '.Site.Params.offline_search' in search_enabled
            and '.Site.Params.offline_search_on_serve' in search_enabled
            and 'content/site-empty.html' in search_enabled
            and 'hugo.IsServer' in search_enabled
            and 'printf "%T" $serveSearch' in search_enabled
            and 'partial "shell/chrome-enabled.html"' in search_enabled
            and resolves_format
            and '(ne $format "print")' in search_enabled,
            "search-enabled.html is not the complete build/surface capability predicate",
        )
        require(
            "search-enabled.html" not in head and "lunr" not in head.lower(),
            "head.html loads a search runtime; the Palette chunk owns all of it",
        )
        require(
            '$outputFormat := lower (.Store.Get "tdOutputFormat"' in head
            and 'and hugo.IsProduction (eq $outputFormat "html")' in head,
            "Google Analytics is not excluded from Print and machine outputs",
        )
        require(
            '{{ if $localSearch -}}' in scripts
            and all(
                f'resources.Get "js/{name}.js"' in scripts
                for name in ("search-engine", "palette-model", "command-palette")
            ),
            "Palette controller is not gated by the canonical capability",
        )
        require(
            scripts.index('resources.Get "js/clipboard.js"')
            < scripts.index('resources.Get "js/action-registry.js"')
            and "global.OinkClipboard = api" in clipboard
            and "OinkClipboard" in clipboard_consumers
            and "execCommand" not in clipboard_consumers,
            "clipboard implementation is duplicated or loaded after its consumers",
        )
        require(
            'resources.Get "js/offline-search.js"' not in scripts,
            "legacy offline-search runtime remains in the shared bundle",
        )
        require(
            "scroll_spy" not in scripts
            and "scrollspy" not in scripts
            and not (ROOT / "assets/js/scrollspy-patch.js").exists(),
            "the scroll_spy compatibility no-op still emits a runtime",
        )
        require(
            "function initToc()" in docs_shell
            and "new IntersectionObserver(" in docs_shell
            and "trackCursor()" in docs_shell,
            "the normal shell runtime no longer owns active-outline tracking",
        )
        require(
            'partial "content/register-derived.html"' in content
            and '.Store.Set "hasAuthoredA11y" true' in derived
            and 'type="checkbox"' in derived
            and "\\bfa-" in derived
            and '.Page.Store.Get "hasAuthoredA11y"' in scripts
            and 'resources.Get "js/authored-a11y.js"' in scripts,
            "authored accessibility repair is not isolated to pages that need it",
        )
        require(
            'partial "shell/search-enabled.html"' in search_input
            and "data-td-shell-search-open" in search_input
            and "data-offline-search" not in search_input,
            "legacy search-input partial does not delegate to the Palette",
        )
        google_search = read("assets/js/search.js")
        require(
            "$hasGoogleSearch" in scripts
            and '"js/chunks/google-search.js"' in scripts
            and "google-search-%s" not in scripts
            and "data-td-search-page" in search_input
            and "data-td-search-page" in google_search,
            "Google Programmable Search chunk is not static and DOM-driven",
        )
        require(
            "function initSearch()" not in docs_shell
            and "td-shell-search" not in docs_shell,
            "search controller remains coupled to docs-shell.js",
        )
        require(
            "function initSearch(" in palette
            and "searchApi.create" in palette
            and "searchApi.group" in palette
            and "metaKey || event.ctrlKey" in palette
            and "tabTrap(panel, isOpen)" in palette,
            "extracted Palette lost search or keyboard behavior",
        )
        require(
            all(
                token in coordinator
                for token in ("register", "closeOthers", "closeAll", "keepNames")
            ),
            "surface coordinator API is incomplete",
        )
        # Every version menu is a hover popover, registered as a theme menu.
        for surface in (
            "palette",
            "drawer",
            "root-menu",
            "language-menu-",
            "theme-menu-",
        ):
            require(
                surface in palette + docs_shell + base,
                f"surface coordinator is missing {surface}",
            )
        # The theme styles with Bootstrap and runs none of its scripts: a
        # dropdown, tab or collapse hook in a layout would do nothing, and no
        # `shown.bs.tab` or other `*.bs.*` event is ever sent.
        library_hook = re.compile(
            r"(?i:\bdata-bs-(?!theme(?:-value)?(?![\w-]))[\w-]+)"
            r"|\bbootstrap\.[A-Z]\w+|window\.bootstrap\b|third_party/bootstrap/dist/js"
            r"|\w\.bs\.[a-z]"
        )
        callers = sorted(
            f"{path.relative_to(ROOT)}:{number}"
            for folder, pattern in (("layouts", "*.html"), ("assets/js", "*.js"))
            for path in (ROOT / folder).rglob(pattern)
            if "third_party" not in path.parts
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if library_hook.search(line)
        )
        require(not callers, f"Bootstrap's script is not loaded, but something still asks for it: {callers}")
        require(
            not re.search(r"\x1b|\r", palette + coordinator),
            "runtime source contains terminal/control characters",
        )
        require(
            "closest('#td-shell-sidebar')" in palette
            and "data-td-shell-drawer-open" in palette,
            "Palette does not promote a hidden drawer opener",
        )
        behavior = subprocess.run(
            ["node", "--test", "tests/js/surfaces.test.js", "tests/js/landing.test.js"],
            cwd=ROOT,
            capture_output=True,
            check=False,
            text=True,
        )
        require(
            behavior.returncode == 0,
            "runtime behavior test failed:\n"
            + (behavior.stdout + behavior.stderr).strip(),
        )
    except (OSError, RuntimeError) as exc:
        print(f"runtime check failed: {exc}", file=sys.stderr)
        return 1
    print("runtime isolation checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
