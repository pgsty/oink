"""Action configuration, fixture builds and rendered manifest for shell checks."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
from typing import Any

from navigation_fixture import SITE_FIXTURE_PATH, config_text, run_hugo


def action_config(subpath: bool, offline_search: bool = True) -> str:
    config = config_text("flat", offline_search, subpath)
    config = config.replace(
        "  github_project_repo: https://github.com/pgsty/oink\n",
        "  github_project_repo: https://github.com/acme/project\n"
        "  github_repo: https://github.com/acme/docs\n"
        "  github_branch: release\n"
        "  github_subdir: website\n"
        "  version_menu: Version v1\n"
        "  version: v1\n"
        "  version_menu_pagelinks: true\n"
        "  versions:\n"
        "    - name: Version 1\n"
        "      version: v1\n"
        "      url: https://v1.example.com\n"
        "    - name: ---\n"
        "    - name: Future\n"
        "      version: v2\n",
    )
    config = config.replace(
        "    feedback:\n      enable: false\n",
        "    dark_mode:\n"
        "      show_menu: true\n"
        "    page_context_menu:\n"
        "      assistant_links: true\n"
        "    feedback:\n      enable: false\n",
    )
    en_commands = (
        "    params:\n"
        "      ui:\n"
        "        command_palette:\n"
        "          commands:\n"
        "            - id: status\n"
        "              title: Service status\n"
        "              description: Current service health\n"
        "              url: https://status.example.com/\n"
        "              icon: fa-solid fa-signal\n"
        "              keywords: [uptime, incident]\n"
        "            - id: print_now\n"
        "              title: Print now\n"
        "              action: print\n"
        "              keywords: [paper]\n"
        "            - id: theme_now\n"
        "              title: Choose theme\n"
        "              action: switch_theme\n"
        "            - id: language_now\n"
        "              title: Choose language\n"
        "              action: switch_language\n"
        "            - id: version_now\n"
        "              title: Choose version\n"
        "              action: switch_version\n"
        "            - id: escaped\n"
        "              title: '</script><script>alert(1)</script>'\n"
        "              url: /safe/\n"
    )
    zh_commands = (
        "    params:\n"
        "      ui:\n"
        "        command_palette:\n"
        "          commands:\n"
        "            - id: print_now\n"
        "              title: 立即打印\n"
        "              keywords: [纸张]\n"
        "            - id: status\n"
        "              title: 服务状态\n"
        "              description: 当前服务健康状态\n"
        "              keywords: [可用性, 事故]\n"
    )
    config = config.replace("    weight: 1\n  zh:\n", "    weight: 1\n" + en_commands + "  zh:\n")
    config = config.replace("    weight: 2\nmenus:\n", "    weight: 2\n" + zh_commands + "menus:\n")
    return config


def build_action_site(
    workspace: Path,
    name: str,
    config: str,
    page_front_matter: str = "",
) -> tuple[Path, str]:
    site = workspace / f"site-{name}"
    output = workspace / f"public-{name}"
    shutil.copytree(SITE_FIXTURE_PATH, site)
    (site / "hugo.yaml").write_text(config, encoding="utf-8")
    if page_front_matter:
        page = site / "content" / "docs" / "guides" / "tutorial.md"
        source = page.read_text(encoding="utf-8")
        marker = "\n---\n\n"
        if marker not in source:
            raise RuntimeError("action fixture has no closing front matter marker")
        page.write_text(
            source.replace(
                marker,
                f"\n{page_front_matter.rstrip()}\n---\n\n",
                1,
            ),
            encoding="utf-8",
        )
    log = run_hugo(site, output, workspace / "cache")
    return output, log


def manifest_from(html: str) -> dict[str, Any]:
    match = re.search(
        r'<script type="application/json" id="td-action-manifest">(.*?)</script>',
        html,
        re.DOTALL,
    )
    if match is None:
        raise RuntimeError("page omitted the action manifest")
    payload = match.group(1)
    if "</script" in payload.lower():
        raise RuntimeError("manifest contains an executable closing tag")
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise RuntimeError("manifest is not a JSON object")
    return value
