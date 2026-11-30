#!/usr/bin/env python3
"""Build and verify Command Palette modes, data, and runtime gates."""

from __future__ import annotations

from html import unescape
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from action_fixture import action_config, build_action_site, manifest_from
from navigation_fixture import LANGUAGES
from runtime_assets import required_chunk_sources
from test_site import ROOT, theme_warnings




def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    try:
        with tempfile.TemporaryDirectory(prefix="oink-palette-") as temporary:
            workspace = Path(temporary)
            for deployment, subpath, prefix in (
                ("root", False, "/"),
                ("subpath", True, "/preview/"),
            ):
                output, log = build_action_site(
                    workspace,
                    f"palette-{deployment}",
                    action_config(subpath),
                )
                require(
                    all("invalid search_boost" in line for line in theme_warnings(log)),
                    f"{deployment} Palette fixture emitted an unrelated warning",
                )
                for lang in LANGUAGES:
                    html = (output / lang / "docs" / "guides" / "tutorial" / "index.html").read_text(
                        encoding="utf-8"
                    )
                    manifest = manifest_from(html)
                    quick = manifest.get("quickLinks")
                    require(isinstance(quick, list) and len(quick) == 2, f"{deployment}/{lang} quick links changed")
                    require(
                        [entry["id"] for entry in quick] == ["quick_docs", "quick_blog"],
                        f"{deployment}/{lang} quick links stopped following Hugo Menu order",
                    )
                    require(
                        quick[0]["url"] == f"{prefix}{lang}/docs/"
                        and quick[1]["url"] == f"{prefix}{lang}/blog/",
                        f"{deployment}/{lang} quick links are not deployment safe",
                    )
                    require(
                        manifest.get("rootOrder", [])[:3] == ["docs", "blog", "project"],
                        f"{deployment}/{lang} page group order changed",
                    )
                    require(
                        all(token in html for token in (
                            'role="combobox"', 'role="listbox"',
                            'data-td-t-quick-links=', 'data-td-t-page-actions=',
                            'data-td-t-preferences=', 'data-td-t-commands=',
                            'data-td-t-no-commands=', 'enterkeyhint="go"',
                        )),
                        f"{deployment}/{lang} Palette markup or localization is incomplete",
                    )
                    close = re.search(
                        r'<button\b(?=[^>]*data-td-shell-search-close)[^>]*'
                        r'aria-label="([^"]+)"[^>]*>\s*<kbd>([^<]+)</kbd>', html,
                    )
                    require(
                        close is not None
                        and unescape(close.group(2)).casefold() in unescape(close.group(1)).casefold(),
                        f"{deployment}/{lang} Palette close name omits its visible key label",
                    )
                    bundles = required_chunk_sources(output, html)
                    require(
                        any("OinkPaletteModel" in bundle for bundle in bundles),
                        f"{deployment}/{lang} referenced bundle omitted the result model",
                    )
                    require(
                        any("OinkCommandPalette =" in bundle for bundle in bundles),
                        f"{deployment}/{lang} referenced bundle omitted the controller",
                    )
                    require(any("registerSearchTail" in bundle for bundle in bundles),
                            f"{deployment}/{lang} Palette omitted the search-tail API")
                    require(
                        "lunr" not in html.lower()
                        and not any("lunr" in bundle.lower() for bundle in bundles),
                        f"{deployment}/{lang} page still loads the retired Lunr runtime",
                    )

            output, _ = build_action_site(
                workspace,
                "palette-off",
                action_config(True, offline_search=False),
            )
            html = (output / "en" / "docs" / "guides" / "tutorial" / "index.html").read_text(
                encoding="utf-8"
            )
            require('id="td-shell-search"' not in html, "search-off page emitted Palette markup")
            for bundle in required_chunk_sources(output, html):
                require("OinkPaletteModel =" not in bundle, "search-off page loaded Palette model")
                # keyboard-nav.js may *reference* the palette global as a
                # consumer; only the controller's own definition is barred.
                require(
                    "OinkCommandPalette =" not in bundle,
                    "search-off page loaded Palette controller",
                )

        for script in (
            "clipboard.test.js",
            "palette-model.test.js",
            "command-palette.test.js",
        ):
            result = subprocess.run(
                ["node", str(ROOT / "tests" / "js" / script)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            require(
                result.returncode == 0,
                f"{script} failed:\n" + (result.stdout + result.stderr).strip(),
            )

        source = (ROOT / "assets" / "js" / "command-palette.js").read_text(encoding="utf-8")
        require(
            "if (normalQuery(input.value)) ensureIndex();" in source
            and "event.isComposing || composing || event.keyCode === 229" in source
            and "registry.safeUrl" in source,
            "Palette lost lazy index, IME, or URL protection",
        )
        # The document-level handler: Escape yields only to a live composition
        # (or Safari's trailing 229 keydown), the shortcuts to any composition.
        require(
            "if (event.isComposing || (event.keyCode === 229 && Date.now() - compositionEndedAt < 100)) return;" in source
            and "if (event.isComposing || composing) return;" in source
            and "compositionEndedAt = Date.now();" in source,
            "Palette lost the IME guards on its document-level Escape and shortcut handler",
        )
        # Focus returns without reopening a hover menu around the opener.
        require(
            "OinkSurfaceCoordinator.restoreFocus(focusTarget)" in source,
            "Palette restores focus without the hover-menu guard",
        )
        require("@docs" not in source and "@blog" not in source, "Palette gained a v1-excluded scope")
        require(
            not re.search(r"sendBeacon|analytics|telemetry|XMLHttpRequest", source, re.IGNORECASE),
            "Palette introduced telemetry",
        )
    except (OSError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Command Palette check failed: {exc}", file=sys.stderr)
        return 1

    print("Command Palette checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
