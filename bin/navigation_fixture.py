"""Build the bilingual navigation fixture used by shell and search checks."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

from test_site import ROOT, run_hugo_process


FIXTURE_ROOT = ROOT / "tests/fixtures/navigation"
SITE_FIXTURE_PATH = FIXTURE_ROOT / "site"
LANGUAGES = ("en", "zh")
VARIANTS = ("flat", "nested", "deep")


class ContractError(RuntimeError):
    """A deterministic contract or characterization failure."""


def config_text(
    variant: str, offline_search: bool, subpath: bool = True
) -> str:
    if variant not in VARIANTS:
        raise ContractError(f"unknown fixture variant: {variant}")

    lines = [
        (
            "baseURL: https://example.org/preview/"
            if subpath
            else "baseURL: https://example.org/"
        ),
        "title: Contract Fixture",
        f"theme: {ROOT.name}",
        "defaultContentLanguage: en",
        "defaultContentLanguageInSubdir: true",
        "disableKinds: [RSS, sitemap, taxonomy, term]",
        "params:",
        f"  offline_search: {'true' if offline_search else 'false'}",
        "  github_project_repo: https://github.com/pgsty/oink",
        "  ui:",
        "    shell_types: [docs, blog, swagger]",
        "    docs_section: docs",
        "    blog_section: blog",
        "    feedback:",
        "      enable: false",
        "languages:",
        "  en:",
        "    label: English",
        "    locale: en-US",
        "    weight: 1",
        "  zh:",
        "    label: 简体中文",
        "    locale: zh-CN",
        "    weight: 2",
        "menus:",
        "  main:",
        "    - identifier: docs",
        "      name: Docs",
        "      pageRef: /docs",
        "      weight: 10",
    ]
    if variant == "flat":
        lines.extend(
            [
                "    - identifier: blog",
                "      name: Blog",
                "      pageRef: /blog",
                "      weight: 20",
                "    - identifier: project",
                "      name: Project",
                "      pageRef: /project",
                "      weight: 30",
                "    - identifier: status",
                "      name: Status",
                "      url: https://status.example.com/",
                "      weight: 40",
                "      params:",
                "        icon: fa-solid fa-signal",
            ]
        )
    else:
        lines.extend(
            [
                # The retired columns parameter stays configured here as the
                # strict negative case: it must warn and keep one column.
                "      params:",
                "        columns: 2",
                "    - identifier: guides",
                "      parent: docs",
                "      name: Guides",
                "      pageRef: /docs/guides",
                "      weight: 10",
                "      params:",
                "        icon: fa-solid fa-route",
                "        description: Task-oriented tutorials",
                "    - identifier: tutorial",
                "      parent: docs",
                "      name: First Tutorial",
                "      pageRef: /docs/guides/tutorial",
                "      weight: 15",
                "    - identifier: reference",
                "      parent: docs",
                "      name: Reference",
                "      pageRef: /docs/reference",
                "      weight: 20",
                "    - identifier: blog",
                "      name: Blog",
                "      pageRef: /blog",
                "      weight: 20",
                "    - identifier: project",
                "      name: Project",
                "      pageRef: /project",
                "      weight: 30",
                "    - identifier: status",
                "      name: Status",
                "      url: https://status.example.com/",
                "      weight: 40",
                "      params:",
                "        icon: fa-solid fa-signal",
            ]
        )
        if variant == "deep":
            lines.extend(
                [
                    "    - identifier: advanced",
                    "      parent: tutorial",
                    "      name: Advanced Topic",
                    "      pageRef: /docs/guides/advanced",
                    "      weight: 10",
                ]
            )
    return "\n".join(lines) + "\n"


def copy_fixture_site(
    target: Path, variant: str, offline_search: bool, subpath: bool = True
) -> None:
    shutil.copytree(SITE_FIXTURE_PATH, target)
    (target / "hugo.yaml").write_text(
        config_text(variant, offline_search, subpath), encoding="utf-8"
    )


def run_hugo(site: Path, output: Path, cache: Path) -> str:
    command = [
        "hugo",
        "--source",
        str(site),
        "--themesDir",
        str(ROOT.parent),
        "--destination",
        str(output),
        "--cacheDir",
        str(cache),
        "--cleanDestinationDir",
        "--printPathWarnings",
    ]
    environment = dict(os.environ)
    environment["HUGO_ENVIRONMENT"] = "development"
    result = run_hugo_process(
        command,
        cwd=site,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    if result.returncode:
        raise ContractError(
            f"Hugo fixture build failed ({site.name}):\n{result.stdout.rstrip()}"
        )
    return result.stdout
