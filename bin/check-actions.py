#!/usr/bin/env python3
"""Build and verify action descriptors, registry, and command safety."""

from __future__ import annotations

import html as html_module
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from action_fixture import action_config, build_action_site, manifest_from
from navigation_fixture import LANGUAGES, SITE_FIXTURE_PATH, config_text
from test_site import ROOT, TEST_SITE, fixture_config, run_hugo_process, theme_warnings


# Order is part of the contract: the title menu renders these in sequence, so
# this list is also the reading order a visitor sees. The choice trio mirrors
# the order of the role, language, version and appearance controls.
BUILTINS = [
    "copy_markdown",
    "copy_link",
    "open_chatgpt",
    "open_claude",
    "view_markdown",
    "view_history",
    "edit_page",
    "create_child_page",
    "create_issue",
    "create_project_issue",
    "print_section",
    "print",
    "switch_role",
    "switch_language",
    "switch_version",
    "switch_preset",
    "switch_theme",
    "open_github",
    "browse_history",
]
ACTION_FIELDS = {
    "id",
    "title",
    "description",
    "icon",
    "keywords",
    "kind",
    "available",
    "disabledReason",
    "url",
    "target",
    "placements",
    "options",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def validate_assistant_off(output: Path, label: str) -> None:
    html = (
        output / "en" / "docs" / "guides" / "tutorial" / "index.html"
    ).read_text(encoding="utf-8")
    actions = map_by_id(manifest_from(html)["actions"])
    for action_id in ("open_chatgpt", "open_claude"):
        action = actions[action_id]
        require(
            action["available"] is False
            and action["url"] == ""
            and action["placements"] == {"page": False, "palette": False},
            f"{label} still exposes {action_id}",
        )
        require(
            f'data-td-action="{action_id}"' not in html,
            f"{label} still renders {action_id}",
        )
    require(
        'data-td-action="copy_markdown"' in html,
        f"{label} removed unrelated page actions",
    )


def validate_external_mount_actions() -> None:
    """A mounted source outside WorkingDir must not leak its absolute path."""

    with tempfile.TemporaryDirectory(prefix="oink-external-actions-") as temp:
        public = Path(temp) / "public"
        result = run_hugo_process(
            [
                "hugo",
                "--source",
                str(TEST_SITE),
                "--themesDir",
                str(ROOT.parent),
                "--destination",
                str(public),
                "--config",
                fixture_config(ROOT / "tests/fixtures/external-actions.yml"),
                "--printPathWarnings",
                "--quiet",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        require(
            result.returncode == 0,
            "external-mount action fixture failed:\n" + result.stdout + result.stderr,
        )
        html = (public / "blog/external-mount/index.html").read_text(encoding="utf-8")
    actions = map_by_id(manifest_from(html)["actions"])
    for action_id in ("view_history", "edit_page", "create_child_page"):
        require(
            actions[action_id]["available"] is False
            and actions[action_id]["url"] == "",
            f"external mount still exposes {action_id}: {actions[action_id]['url']}",
        )
    require(
        actions["create_issue"]["available"] is True
        and actions["create_issue"]["url"].startswith(
            "https://github.com/pgsty/oink/issues/new?"
        ),
        "external mount lost its repository issue action",
    )
    for marker in ("/Users/", "/home/runner/", "/private/tmp/", "/var/folders/"):
        require(marker not in html, f"external mount leaked machine path {marker}")


def validate_source_paths(workspace: Path) -> None:
    """Exercise source resolution on all hosts and real mounted page URLs."""

    site = workspace / "source-paths"
    mounted = (workspace / "mounted-sources").resolve()
    for directory in (site / "content", site / "layouts", site / "assets", mounted):
        directory.mkdir(parents=True)
    cases = [
        ("local", "/site/content/page.md", "/site", "", "content/page.md"),
        ("sibling", "/site-other/page.md", "/site", "", ""),
        ("local-map", "/site/content/page.md", "/site", {"from": "^content/", "to": "docs/"}, "docs/page.md"),
        ("string-map", "/shared/page.md", "/site", "^/shared/", "page.md"),
        ("windows-local", r"C:\site\content\page.md", r"C:\site", "", "content/page.md"),
        ("windows-external", r"D:\shared\page.md", r"C:\site", "", ""),
        ("windows-map", r"D:\shared\page.md", r"C:\site", {"from": "^D:/shared/", "to": "docs/"}, "docs/page.md"),
        ("unc-local", r"\\server\site\content\page.md", r"\\server\site", "", "content/page.md"),
        ("unc-external", r"\\server\shared\page.md", r"\\server\site", "", ""),
        ("leading-space", "/shared/ two.md", "/site", "^/shared/", " two.md"),
        ("mapped-separators", "/shared/page.md", "/site", {"from": "^/shared/", "to": "docs\\"}, "docs/page.md"),
        ("clean-relative", "/shared/page.md", "/site", {"from": "^/shared/", "to": "docs/../content/"}, "content/page.md"),
    ]
    for name, replacement in (
        ("absolute", "/private/build/page.md"),
        ("drive", r"C:\private\page.md"),
        ("drive-relative", "C:page.md"),
        ("unc", r"\\server\share\page.md"),
        ("parent", "../page.md"),
        ("bare-parent", ".."),
        ("nested-parent", "docs/../../page.md"),
        ("empty", ""),
        ("dot", "."),
    ):
        cases.append((name, "/shared/page.md", "/site", {"from": "^.*$", "to": replacement}, ""))
    (site / "assets/source-cases.json").write_text(json.dumps([
        {"name": name, "filename": filename, "workingDir": working_dir, "pathBase": mapping}
        for name, filename, working_dir, mapping, _expected in cases
    ]), encoding="utf-8")

    prefix = "^" + re.escape(mounted.resolve().as_posix() + "/")
    mounted_cases = {
        "unmapped": (None, ""),
        "mapped": ({"from": prefix, "to": "shared/"}, "shared/mapped.md"),
        "identity": ({"from": prefix, "to": mounted.resolve().as_posix() + "/"}, ""),
        "no-match": ({"from": "^NEVER/", "to": "shared/"}, ""),
    }
    for name, replacement in (("absolute", "/private/"), ("parent", "../"),
                              ("drive", "C:\\private\\"), ("unc", "\\\\server\\share\\")):
        mounted_cases[name] = ({"from": prefix, "to": replacement}, "")
    for name, replacement in (("empty", ""), ("dot", ".")):
        mounted_cases[name] = ({"from": "^.*$", "to": replacement}, "")
    for name, (mapping, _expected) in mounted_cases.items():
        front_matter: dict[str, Any] = {"title": name}
        if mapping is not None:
            front_matter["path_base_for_github_subdir"] = mapping
        (mounted / f"{name}.md").write_text(json.dumps(front_matter) + "\n\nBody.\n", encoding="utf-8")
    (site / "content/local.md").write_text('---\ntitle: local\n---\n\nBody.\n', encoding="utf-8")
    (site / "hugo.json").write_text(json.dumps({
        "baseURL": "https://example.test/",
        "theme": "oink",
        "disableKinds": ["taxonomy", "term", "RSS", "sitemap", "robotsTXT", "404"],
        "params": {"github_repo": "https://github.com/acme/docs", "github_branch": "release",
                   "github_subdir": "website", "github_project_repo": "https://github.com/acme/project"},
        "module": {"mounts": [{"source": "content", "target": "content"},
                               {"source": str(mounted), "target": "content/mounted"}]},
    }), encoding="utf-8")
    (site / "layouts/home.html").write_text(
        '{{ $paths := dict }}{{ range (resources.Get "source-cases.json" | transform.Unmarshal) }}'
        '{{ $paths = merge $paths (dict .name (partial "actions/source-path.html" .)) }}{{ end }}'
        '{{ $pages := dict }}{{ range .Site.RegularPages }}'
        '{{ $pages = merge $pages (dict .Title (partial "actions/page-urls.html" .)) }}{{ end }}'
        '{{ dict "paths" $paths "pages" $pages | jsonify | safeHTML }}', encoding="utf-8")
    (site / "layouts/single.html").write_text('{{ .Title }}', encoding="utf-8")
    (site / "layouts/list.html").write_text('{{ .Title }}', encoding="utf-8")
    public = workspace / "source-paths-public"
    result = run_hugo_process(
        ["hugo", "--source", str(site), "--themesDir", str(ROOT.parent),
         "--destination", str(public), "--cacheDir", str(workspace / "source-paths-cache")], text=True, capture_output=True, check=False,
    )
    require(result.returncode == 0, "source-path fixture failed:\n" + result.stdout + result.stderr)
    output = json.loads((public / "index.html").read_text(encoding="utf-8"))
    for name, _filename, _working_dir, _mapping, expected in cases:
        require(output["paths"][name] == expected,
                f"{name}: expected source path {expected!r}, found {output['paths'][name]!r}")
    expected_pages = {name: expected for name, (_mapping, expected) in mounted_cases.items()}
    expected_pages["local"] = "content/local.md"
    for name, source in expected_pages.items():
        urls = output["pages"][name]
        repo_path = "release/website/" + source if source else ""
        require(urls["repoPath"] == repo_path, f"{name} published an invalid repository path: {urls}")
        for key, route in (("edit", "edit"), ("history", "commits")):
            expected = f"https://github.com/acme/docs/{route}/{repo_path}" if source else ""
            require(urls[key] == expected, f"{name} published an invalid {key} action: {urls[key]}")
        child_prefix = f"https://github.com/acme/docs/new/{repo_path.rsplit('/', 1)[0]}?"
        require(urls["createChild"].startswith(child_prefix) if source else urls["createChild"] == "",
                f"{name} published an invalid create-child action: {urls['createChild']}")
        require(urls["createIssue"] == f"https://github.com/acme/docs/issues/new?title={name}",
                f"{name} lost its docs issue action")
        require(urls["createProjectIssue"] == "https://github.com/acme/project/issues/new",
                f"{name} lost its project issue action")


def validate_dependency_history(workspace: Path) -> None:
    """Dependencies inside WorkingDir must not borrow the project's history."""
    site = (workspace / "dependency-history").resolve()
    for source, slug in (("content", "local"), ("skins/extra/content", "classic"),
                         ("library/content", "module"), ("library-other", "sibling")):
        folder = site / source
        folder.mkdir(parents=True)
        (folder / f"{slug}.md").write_text(f"---\ntitle: {slug}\n---\n")
    (site / "hugo.yaml").write_text("""baseURL: https://example.org/
themesDir: skins
disableKinds: [taxonomy, term, RSS, sitemap, "404"]
params:
  github_repo: https://github.com/example/docs
module:
  imports:
    - {path: extra}
    - {path: github.com/example/library}
    - {path: github.com/pgsty/oink}
  mounts:
    - {source: content, target: content}
    - {source: library-other, target: content/other}
""")
    (site / "layouts").mkdir()
    (site / "layouts/home.html").write_text(
        '{{ $urls := dict }}{{ range .Site.RegularPages }}'
        '{{ $urls = merge $urls (dict .Title (partial "actions/page-urls.html" .).downstreamHistory) }}'
        '{{ end }}{{ $urls | jsonify | safeHTML }}')
    (site / "layouts/page.html").write_text('{{ .Title }}')
    env = dict(os.environ, GOWORK="off", HUGO_MODULE_WORKSPACE="off", GOPROXY="off",
               HUGO_MODULE_REPLACEMENTS=f"github.com/pgsty/oink -> {ROOT},github.com/example/library -> {site / 'library'}")
    result = run_hugo_process(["hugo", "--source", str(site)], text=True, capture_output=True, env=env)
    require(result.returncode == 0, f"dependency source fixture failed: {result.stdout}{result.stderr}")
    history = json.loads((site / "public/index.html").read_text())
    require({slug: bool(url) for slug, url in history.items()} ==
            {"local": True, "sibling": True, "classic": False, "module": False},
            f"incorrect project history for dependency or local mount: {history}")


def map_by_id(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {record["id"]: record for record in records}


def attribute(html: str, action_id: str, name: str) -> str:
    match = re.search(
        rf'<a\b(?=[^>]*\bdata-td-action="{re.escape(action_id)}")([^>]*)>',
        html,
    )
    require(match is not None, f"missing anchor for {action_id}")
    value = re.search(rf'\b{name}="([^"]*)"', match.group(1))
    require(value is not None, f"{action_id} anchor omitted {name}")
    return html_module.unescape(value.group(1))


def validate_manifest(
    manifest: dict[str, Any], lang: str, prefix: str
) -> None:
    require(manifest.get("version") == 1, "manifest version changed")
    require(manifest.get("language") == lang, f"{lang} manifest language changed")
    require(
        manifest.get("home") == f"{prefix}{lang}/",
        f"{lang} manifest home is not the subpath-safe language home: {manifest.get('home')}",
    )
    actions = manifest.get("actions")
    require(isinstance(actions, list), f"{lang} actions are not an array")
    require([action.get("id") for action in actions] == BUILTINS, f"{lang} built-in order changed")
    for action in actions:
        require(ACTION_FIELDS <= set(action), f"{lang}/{action.get('id')} descriptor is incomplete")
        require(isinstance(action["available"], bool), f"{lang}/{action['id']} availability is not boolean")
        require(isinstance(action["keywords"], list), f"{lang}/{action['id']} keywords are not an array")
        require(isinstance(action["options"], list), f"{lang}/{action['id']} options are not an array")
        if not action["available"]:
            require(action["disabledReason"], f"{lang}/{action['id']} lacks an unavailable reason")

    by_id = map_by_id(actions)
    expected_assistant_icons = {
        "open_chatgpt": "fa-brands fa-openai",
        "open_claude": "fa-brands fa-claude",
    }
    for action_id, expected_icon in expected_assistant_icons.items():
        require(
            by_id[action_id]["icon"] == expected_icon,
            f"{lang}/{action_id} does not use the Font Awesome icon",
        )
    require(
        by_id["browse_history"]["available"] is True
        and by_id["browse_history"]["kind"] == "invoke"
        and by_id["browse_history"]["placements"] == {"page": False, "palette": True},
        f"{lang}/browse_history is not a Palette-only command beside the keyboard runtime",
    )
    markdown = f"{prefix}{lang}/docs/guides/tutorial/index.md"
    require(by_id["copy_markdown"]["url"] == markdown, f"{lang} copy URL is not subpath safe")
    require(by_id["view_markdown"]["url"] == markdown, f"{lang} view URL diverges from copy")
    require(by_id["copy_markdown"]["available"] is True, f"{lang} copy is unavailable")
    for action_id, host in (
        ("open_chatgpt", "chatgpt.com"),
        ("open_claude", "claude.ai"),
    ):
        require(
            by_id[action_id].get("promptTemplate", "").count("%s") == 1,
            f"{lang}/{action_id} omitted its runtime URL placeholder",
        )
        require(
            by_id[action_id]["url"].startswith(f"https://{host}/"),
            f"{lang}/{action_id} fallback URL changed",
        )
    require(
        by_id["edit_page"]["url"]
        == "https://github.com/acme/docs/edit/release/website/content/docs/guides/tutorial."
        + ("zh.md" if lang == "zh" else "md"),
        f"{lang} edit URL changed: {by_id['edit_page']['url']}",
    )
    require(
        by_id["view_history"]["url"]
        == "https://github.com/acme/docs/commits/release/website/content/docs/guides/tutorial."
        + ("zh.md" if lang == "zh" else "md"),
        f"{lang} history URL changed: {by_id['view_history']['url']}",
    )
    expected_title = "First+Tutorial" if lang == "en" else "%E7%AC%AC%E4%B8%80%E4%B8%AA%E6%95%99%E7%A8%8B"
    require(
        by_id["create_issue"]["url"]
        == f"https://github.com/acme/docs/issues/new?title={expected_title}",
        f"{lang} issue URL encoding changed: {by_id['create_issue']['url']}",
    )
    require(by_id["open_github"]["url"] == "https://github.com/acme/project", f"{lang} project URL changed")
    require(by_id["switch_theme"]["available"] is True, f"{lang} theme action unavailable")
    require(
        [option["id"] for option in by_id["switch_theme"]["options"]]
        == ["auto", "light", "dark"],
        f"{lang} theme choices changed",
    )
    language_options = by_id["switch_language"]["options"]
    require(len(language_options) == 2, f"{lang} language options changed")
    require(
        all(prefix in option["url"] for option in language_options),
        f"{lang} language target lost deployment prefix",
    )
    require(
        by_id["switch_role"]["available"] is False
        and by_id["switch_role"]["placements"] == {"page": False, "palette": False},
        f"{lang} single-role site should hide switch_role from Palette placements",
    )
    versions = by_id["switch_version"]["options"]
    require([option["id"] for option in versions] == ["v1", "v2"], f"{lang} version options changed")
    require(versions[0]["active"] is True and versions[0]["available"] is True, f"{lang} active version changed")
    require(versions[0]["url"] == f"https://v1.example.com/{lang}/docs/guides/tutorial/",
            f"{lang} version URL retained the source deployment prefix: {versions[0]['url']}")
    require(versions[1]["available"] is False and versions[1]["disabledReason"], f"{lang} disabled version lacks reason")

    commands = map_by_id(manifest.get("commands", []))
    require(
        set(commands)
        == {
            "status",
            "print_now",
            "theme_now",
            "language_now",
            "version_now",
            "escaped",
        },
        f"{lang} command merge changed",
    )
    require(commands["status"]["kind"] == "url", f"{lang} URL command kind changed")
    require(commands["status"]["url"] == "https://status.example.com/", f"{lang} status URL fallback changed")
    require(
        commands["escaped"]["url"] == f"{prefix}{lang}/safe/",
        f"{lang} internal command URL is not language/subpath safe: {commands['escaped']['url']}",
    )
    require(commands["print_now"]["action"] == "print", f"{lang} built-in command changed")
    require(
        commands["theme_now"]["action"] == "switch_theme"
        and commands["language_now"]["action"] == "switch_language"
        and commands["version_now"]["action"] == "switch_version",
        f"{lang} choice command aliases changed",
    )
    if lang == "en":
        require(commands["status"]["title"] == "Service status", "EN title changed")
    else:
        require(commands["status"]["title"] == "服务状态", "ZH title did not localize by ID")
        require(commands["status"]["keywords"] == ["可用性", "事故"], "ZH keywords did not localize")
        require(commands["print_now"]["title"] == "立即打印", "out-of-order ZH merge failed")


def run_invalid_build(
    workspace: Path,
    name: str,
    command_yaml: str,
    expected: str,
) -> None:
    site = workspace / f"invalid-{name}"
    output = workspace / f"invalid-public-{name}"
    shutil.copytree(SITE_FIXTURE_PATH, site)
    config = config_text("flat", True, True)
    addition = (
        "    params:\n"
        "      ui:\n"
        "        command_palette:\n"
        "          commands:\n"
        + command_yaml
    )
    config = config.replace("    weight: 1\n  zh:\n", "    weight: 1\n" + addition + "  zh:\n")
    (site / "hugo.yaml").write_text(config, encoding="utf-8")
    result = run_hugo_process(
        [
            "hugo",
            "--source",
            str(site),
            "--themesDir",
            str(ROOT.parent),
            "--destination",
            str(output),
            "--cacheDir",
            str(workspace / "cache-invalid"),
        ],
        cwd=site,
        env={**os.environ, "HUGO_ENVIRONMENT": "development"},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    # Every invalid command warns and is dropped, unsafe URLs included: the
    # protection is refusing to emit the row, not stopping the build. A build
    # that dies takes every page of the site down with it over one bad config
    # entry. The checker verifies the warning and safe output directly.
    require(expected in result.stdout, f"invalid {name} build missed {expected!r}:\n{result.stdout}")
    require(result.returncode == 0,
            f"invalid {name} command stopped the build instead of warning:\n{result.stdout}")
    require(
        (output / "en/docs/guides/tutorial/index.html").is_file(),
        f"invalid {name} command emitted no safe page output",
    )
    if "unsafe URL" in expected:
        # The dropped URL must not reach any rendered page -- that is the
        # whole point of refusing it.
        leaked = [
            path
            for path in output.rglob("*")
            if path.is_file() and "javascript:alert" in path.read_text(errors="ignore")
        ]
        require(not leaked, f"invalid {name} command leaked its unsafe URL into {leaked[:3]}")


def validate_custom_url_policy(workspace: Path) -> None:
    """params.ui.page_context_menu.links and params.url_latest_version reach an
    href, so both run through the shared URL policy: a bad entry warns and is
    dropped, never repaired, and its value reaches no rendered page. A build
    that dies takes the whole site down over one config line, so the drop is a
    warning; the checker verifies the dropped output directly."""
    base = action_config(True)
    marker = "    page_context_menu:\n      assistant_links: true\n"
    require(marker in base, "action config lost the page_context_menu block")

    mixed = base.replace(marker, marker.rstrip("\n") + "\n"
        "      links:\n"
        "        - name: Handbook\n"
        "          url: https://handbook.example.com/\n"
        "        - name: Danger\n"
        "          url: 'javascript:alert(1)'\n"
        "        - name: 42\n"
        "          url: https://numeric-name.example.com/\n"
        "        - name: BadUrl\n"
        "          url: [not, a, string]\n"
        "        - name: '   '\n"
        "          url: https://blank-name.example.com/\n")
    site = workspace / "site-custom-links"
    output, log = build_action_site(workspace, "custom-links", mixed)
    html = (output / "en" / "docs" / "guides" / "tutorial" / "index.html").read_text(encoding="utf-8")
    require('href="https://handbook.example.com/"' in html and "Handbook" in html,
            "a valid custom link was not rendered")
    for dropped in ("javascript:alert(1)", "numeric-name.example.com",
                    "blank-name.example.com", "not,a,string"):
        leaked = [p for p in output.rglob("*") if p.is_file() and dropped in p.read_text(errors="ignore")]
        require(not leaked, f"a dropped custom link leaked {dropped!r} into {leaked[:2]}")
    for expected in ("unsupported", "name must be a string", "non-empty name", "needs a string url"):
        require(expected in log, f"custom-link policy did not warn with {expected!r}:\n{log}")
    # One separator precedes the acting group, one precedes the custom links;
    # the valid Handbook link is what earns the second.
    require(html.count("td-page-actions__separator") == 2,
            "the custom-link separator is missing when a valid link survives")

    all_bad = base.replace(marker, marker.rstrip("\n") + "\n"
        "      links:\n"
        "        - name: Danger\n"
        "          url: 'javascript:alert(1)'\n")
    output_bad, _ = build_action_site(workspace, "custom-links-all-bad", all_bad)
    html_bad = (output_bad / "en" / "docs" / "guides" / "tutorial" / "index.html").read_text(encoding="utf-8")
    require(html_bad.count("td-page-actions__separator") == 1,
            "the custom-link separator rendered with no valid link to precede")

    not_array = base.replace(marker, marker.rstrip("\n") + "\n      links: nope\n")
    _, log_na = build_action_site(workspace, "custom-links-not-array", not_array)
    require("links must be an array" in log_na,
            f"a non-array links value did not warn:\n{log_na}")

    archived = base.replace(
        "  version: v1\n",
        "  version: v1\n  archived_version: true\n"
        "  url_latest_version: 'https://example.org/\"onmouseover=alert(1)>'\n",
        1,
    )
    site_arch = workspace / "site-archived"
    output_arch, log_arch = build_action_site(workspace, "archived", archived)
    banner_pages = [p for p in output_arch.rglob("index.html")
                    if "td-ribbon--version" in p.read_text(errors="ignore")]
    require(banner_pages, "the archived-version banner never rendered")
    for page in banner_pages:
        text = page.read_text(errors="ignore")
        require("onmouseover=alert(1)>" not in text,
                f"the archived-version URL broke out of its attribute in {page}")
    # The archive ribbon carries the archive glyph and heads every HTML page.
    docs_home = (output_arch / "en/docs/index.html").read_text(errors="ignore")
    require('<aside class="td-ribbon td-ribbon--version td-ribbon--archived" aria-label="Version">' in docs_home
            and '<p class="td-ribbon__body" role="note">' in docs_home
            and '<i class="fa-solid fa-box-archive td-ribbon__icon" aria-hidden="true"></i>' in docs_home,
            "the archived-version banner lost its note role or decorative icon")

    bad, diagnostics = build_action_site(workspace, "archived-string", archived.replace(
        "archived_version: true", "archived_version: 'false'"))
    require("params.archived_version must be true or false" in diagnostics
            and "td-ribbon--version" not in (bad / "en/docs/index.html").read_text(),
            "a quoted false must warn and omit the legacy archive notice")
    suppressed, _ = build_action_site(workspace, "archived-suppressed", archived
                                      + "\ncascade:\n  params:\n    version_banner: false\n")
    require("td-ribbon--version" not in (suppressed / "en/docs/index.html").read_text(),
            "a page or cascade opt-out must also suppress the legacy notice")

    # The banner's sentence names the archived version. Without one it warns
    # once and leaves the banner out instead of drawing an empty band.
    unversioned = base.replace(
        "  version: v1\n",
        "  archived_version: true\n",
        1,
    )
    output_bare, log_bare = build_action_site(workspace, "archived-unversioned", unversioned)
    require(log_bare.count("params.archived_version is true but params.version is empty") == 1,
            f"an archived site without params.version did not warn exactly once:\n{log_bare[-800:]}")
    require(not [p for p in output_bare.rglob("index.html")
                 if "fa-box-archive" in p.read_text(errors="ignore")],
            "an archived site without params.version still rendered a banner")


def validate_multi_forge_actions(workspace: Path) -> None:
    """Verify GitLab, Gitea/Forgejo, Gitee, GitCode, custom URL templates,
    opt-outs, mixed hosts, path escaping, URL security, and multi-version
    branch/mount resolution."""

    def build_site(
        name: str,
        config_dict: dict[str, Any],
        pages: dict[str, str],
        extra_dirs: dict[Path, dict[str, str]] | None = None,
    ) -> tuple[Path, str]:
        site = workspace / f"forge-{name}"
        public = workspace / f"forge-public-{name}"
        (site / "content").mkdir(parents=True, exist_ok=True)
        for rel, body in pages.items():
            target = site / "content" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
        for mount_dir, files in (extra_dirs or {}).items():
            mount_dir.mkdir(parents=True, exist_ok=True)
            for rel, body in files.items():
                target = mount_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body, encoding="utf-8")
        (site / "hugo.json").write_text(json.dumps(config_dict), encoding="utf-8")
        result = run_hugo_process(
            [
                "hugo",
                "--source",
                str(site),
                "--themesDir",
                str(ROOT.parent),
                "--destination",
                str(public),
                "--cacheDir",
                str(workspace / f"forge-cache-{name}"),
                "--logLevel",
                "warn",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        log = result.stdout + result.stderr
        require(result.returncode == 0, f"forge {name} failed to build:\n{log}")
        return public, log

    base_config: dict[str, Any] = {
        "baseURL": "https://example.test/",
        "title": "Forge Test",
        "theme": "oink",
        "disableKinds": ["taxonomy", "term", "RSS", "sitemap", "robotsTXT", "404"],
    }
    docs_pages = {
        "docs/_index.md": "---\ntitle: Docs\ntype: docs\n---\n\nSection.\n",
        "docs/guide/page.md": "---\ntitle: Hello World\ntype: docs\n---\n\nBody.\n",
        "docs/guide/my page.md": "---\ntitle: Spaced Page\ntype: docs\n---\n\nBody.\n",
    }

    # 1. Auto-inferred and self-hosted forge matrix
    forge_cases = [
        (
            "gitlab-public",
            {
                "repo": {
                    "url": "https://gitlab.com/acme/docs/",
                    "project_url": "https://gitlab.com/acme/app",
                    "branch": "main",
                    "subdir": "site",
                }
            },
            {
                "edit": "https://gitlab.com/acme/docs/-/edit/main/site/content/docs/guide/page.md",
                "history": "https://gitlab.com/acme/docs/-/commits/main/site/content/docs/guide/page.md",
                "child": "",
                "issue": "https://gitlab.com/acme/docs/-/issues/new?issue%5Btitle%5D=Hello+World",
                "project_issue": "https://gitlab.com/acme/app/-/issues/new",
                "open_url": "https://gitlab.com/acme/app",
                "open_title": "GitLab",
                "open_icon": "fa-brands fa-gitlab",
                "nav_icon": "td-shell-icon--gitlab fa-brands fa-gitlab",
                "spaced_edit": "https://gitlab.com/acme/docs/-/edit/main/site/content/docs/guide/my%20page.md",
            },
        ),
        (
            "gitlab-jihulab",
            {
                "repo": "https://jihulab.com/acme/docs",
                "github_branch": "release/1.8",
            },
            {
                "edit": "https://jihulab.com/acme/docs/-/edit/release%2F1.8/content/docs/guide/page.md",
                "history": "https://jihulab.com/acme/docs/-/commits/release%2F1.8/content/docs/guide/page.md",
                "child": "",
                "issue": "https://jihulab.com/acme/docs/-/issues/new?issue%5Btitle%5D=Hello+World",
                "project_issue": "",
                "open_url": "https://jihulab.com/acme/docs",
                "open_title": "GitLab",
                "open_icon": "fa-brands fa-gitlab",
                "nav_icon": "td-shell-icon--gitlab fa-brands fa-gitlab",
                "spaced_edit": "https://jihulab.com/acme/docs/-/edit/release%2F1.8/content/docs/guide/my%20page.md",
            },
        ),
        (
            "gitlab-selfhosted-same-host-project",
            {
                "repo": {
                    "url": "https://git.corp.example/team/docs",
                    "project_url": "https://git.corp.example/team/product",
                    "platform": "gitlab",
                    "label": "Corp Git",
                }
            },
            {
                "edit": "https://git.corp.example/team/docs/-/edit/main/content/docs/guide/page.md",
                "history": "https://git.corp.example/team/docs/-/commits/main/content/docs/guide/page.md",
                "child": "",
                "issue": "https://git.corp.example/team/docs/-/issues/new?issue%5Btitle%5D=Hello+World",
                "project_issue": "https://git.corp.example/team/product/-/issues/new",
                "open_url": "https://git.corp.example/team/product",
                "open_title": "Corp Git",
                "open_icon": "fa-brands fa-gitlab",
                "nav_icon": "td-shell-icon--gitlab fa-brands fa-gitlab",
                "spaced_edit": "https://git.corp.example/team/docs/-/edit/main/content/docs/guide/my%20page.md",
            },
        ),
        (
            "gitea-selfhosted",
            {
                "repo": {
                    "url": "https://git.internal.example/org/docs",
                    "project_url": "https://git.internal.example/org/core",
                    "platform": "gitea",
                    "branch": "develop",
                }
            },
            {
                "edit": "https://git.internal.example/org/docs/_edit/develop/content/docs/guide/page.md",
                "history": "https://git.internal.example/org/docs/commits/branch/develop/content/docs/guide/page.md",
                "child": "https://git.internal.example/org/docs/_new/develop/content/docs/guide",
                "issue": "https://git.internal.example/org/docs/issues/new?title=Hello+World",
                "project_issue": "https://git.internal.example/org/core/issues/new",
                "open_url": "https://git.internal.example/org/core",
                "open_title": "Gitea",
                "open_icon": "fa-brands fa-git-alt",
                "nav_icon": "td-shell-icon--git fa-brands fa-git-alt",
                "spaced_edit": "https://git.internal.example/org/docs/_edit/develop/content/docs/guide/my%20page.md",
            },
        ),
        (
            "forgejo-codeberg",
            {
                "repo": {
                    "url": "https://codeberg.org/acme/docs",
                }
            },
            {
                "edit": "https://codeberg.org/acme/docs/_edit/main/content/docs/guide/page.md",
                "history": "https://codeberg.org/acme/docs/commits/branch/main/content/docs/guide/page.md",
                "child": "https://codeberg.org/acme/docs/_new/main/content/docs/guide",
                "issue": "https://codeberg.org/acme/docs/issues/new?title=Hello+World",
                "project_issue": "",
                "open_url": "https://codeberg.org/acme/docs",
                "open_title": "Forgejo",
                "open_icon": "fa-brands fa-git-alt",
                "nav_icon": "td-shell-icon--git fa-brands fa-git-alt",
                "spaced_edit": "https://codeberg.org/acme/docs/_edit/main/content/docs/guide/my%20page.md",
            },
        ),
        (
            "gitee-auto",
            {
                "repo": {
                    "url": "https://gitee.com/acme/docs",
                    "project_url": "https://gitee.com/acme/app",
                    "branch": "master",
                }
            },
            {
                "edit": "https://gitee.com/acme/docs/edit/master/content/docs/guide/page.md",
                "history": "https://gitee.com/acme/docs/commits/master/content/docs/guide/page.md",
                "child": "",
                "issue": "https://gitee.com/acme/docs/issues/new",
                "project_issue": "https://gitee.com/acme/app/issues/new",
                "open_url": "https://gitee.com/acme/app",
                "open_title": "Gitee",
                "open_icon": "fa-brands fa-gitee",
                "nav_icon": "td-shell-icon--gitee fa-brands fa-gitee",
                "spaced_edit": "https://gitee.com/acme/docs/edit/master/content/docs/guide/my%20page.md",
            },
        ),
        (
            "gitcode-auto",
            {
                "repo": {
                    "url": "https://gitcode.com/acme/docs",
                    "project_url": "https://gitcode.com/acme/app",
                }
            },
            {
                "edit": "https://gitcode.com/acme/docs/edit/main/content/docs/guide/page.md",
                "history": "https://gitcode.com/acme/docs/commits/main/content/docs/guide/page.md",
                "child": "",
                "issue": "https://gitcode.com/acme/docs/issues/new?title=Hello+World",
                "project_issue": "https://gitcode.com/acme/app/issues/new",
                "open_url": "https://gitcode.com/acme/app",
                "open_title": "GitCode",
                "open_icon": "fa-brands fa-git-alt",
                "nav_icon": "td-shell-icon--git fa-brands fa-git-alt",
                "spaced_edit": "https://gitcode.com/acme/docs/edit/main/content/docs/guide/my%20page.md",
            },
        ),
        (
            "mixed-gitlab-docs-github-project",
            {
                "repo": {
                    "url": "https://git.corp.example/acme/docs",
                    "platform": "gitlab",
                    "project_url": "https://github.com/acme/product",
                }
            },
            {
                "edit": "https://git.corp.example/acme/docs/-/edit/main/content/docs/guide/page.md",
                "history": "https://git.corp.example/acme/docs/-/commits/main/content/docs/guide/page.md",
                "child": "",
                "issue": "https://git.corp.example/acme/docs/-/issues/new?issue%5Btitle%5D=Hello+World",
                "project_issue": "https://github.com/acme/product/issues/new",
                "open_url": "https://github.com/acme/product",
                "open_title": "GitHub",
                "open_icon": "fa-brands fa-github",
                "nav_icon": "td-shell-icon--github fa-brands fa-github",
                "spaced_edit": "https://git.corp.example/acme/docs/-/edit/main/content/docs/guide/my%20page.md",
            },
        ),
        (
            "custom-bitbucket-templates",
            {
                "repo": {
                    "url": "https://bitbucket.org/acme/docs",
                    "platform": "custom",
                    "branch": "main",
                    "urls": {
                        "edit": "{repo}/src/{branch}/{path}?mode=edit",
                        "history": "{repo}/history-node/{branch}/{path}",
                        "create_issue": "{repo}/issues/new?title={title}",
                    },
                }
            },
            {
                "edit": "https://bitbucket.org/acme/docs/src/main/content/docs/guide/page.md?mode=edit",
                "history": "https://bitbucket.org/acme/docs/history-node/main/content/docs/guide/page.md",
                "child": "",
                "issue": "https://bitbucket.org/acme/docs/issues/new?title=Hello+World",
                "project_issue": "",
                "open_url": "https://bitbucket.org/acme/docs",
                "open_title": "Repository",
                "open_icon": "fa-brands fa-git-alt",
                "nav_icon": "td-shell-icon--git fa-brands fa-git-alt",
                "spaced_edit": "https://bitbucket.org/acme/docs/src/main/content/docs/guide/my%20page.md?mode=edit",
            },
        ),
    ]

    for name, params, expected in forge_cases:
        public, log = build_site(name, {**base_config, "params": params}, docs_pages)
        require(not theme_warnings(log), f"forge {name} emitted unexpected warning:\n{log}")
        html = (public / "docs/guide/page/index.html").read_text(encoding="utf-8")
        by_id = map_by_id(manifest_from(html)["actions"])
        require(by_id["edit_page"]["url"] == expected["edit"],
                f"{name} edit URL mismatch: {by_id['edit_page']['url']}")
        require(by_id["view_history"]["url"] == expected["history"],
                f"{name} history URL mismatch: {by_id['view_history']['url']}")
        require(by_id["create_child_page"]["url"] == expected["child"]
                and by_id["create_child_page"]["available"] is bool(expected["child"]),
                f"{name} create_child mismatch: {by_id['create_child_page']}")
        if not expected["child"]:
            require('data-td-action="create_child_page"' not in html,
                    f"{name} rendered an unsupported create_child_page link")
        require(by_id["create_issue"]["url"] == expected["issue"],
                f"{name} create_issue mismatch: {by_id['create_issue']['url']}")
        require(by_id["create_project_issue"]["url"] == expected["project_issue"],
                f"{name} create_project_issue mismatch: {by_id['create_project_issue']['url']}")
        require(
            by_id["open_github"]["url"] == expected["open_url"]
            and by_id["open_github"]["title"] == expected["open_title"]
            and by_id["open_github"]["icon"] == expected["open_icon"],
            f"{name} open_github metadata mismatch: {by_id['open_github']}",
        )
        require(
            f'title="{expected["open_title"]}" aria-label="{expected["open_title"]}"' in html
            and expected["nav_icon"] in html,
            f"{name} navbar repository button did not match {expected['open_title']} / {expected['nav_icon']}",
        )
        spaced_html = (public / "docs/guide/my-page/index.html").read_text(encoding="utf-8")
        spaced_actions = map_by_id(manifest_from(spaced_html)["actions"])
        require(spaced_actions["edit_page"]["url"] == expected["spaced_edit"],
                f"{name} did not percent-encode spaced filename: {spaced_actions['edit_page']['url']}")

    legacy, log = build_site("legacy-enterprise", {
        **base_config, "params": {"github_repo": "https://git.corp.example/team/docs/", "github_branch": "fix]42",
                                  "ui": {"github_stars": 321}},
    }, {**docs_pages, "docs/字 样.md": "---\ntitle: Legacy file\nslug: legacy-file\n---\n",
        "docs/other.md": "---\ntitle: Other\nrepo: https://github.com/other/docs\n---\n",
        "docs/switch.md": "---\ntitle: Alias\ngithub_repo: https://gitlab.com/alias/docs\n---\n"})
    require(not theme_warnings(log), f"legacy settings warned:\n{log}")

    def page_actions(public: Path, slug: str) -> dict:
        return map_by_id(manifest_from((public / "docs" / slug / "index.html").read_text())["actions"])

    legacy_file = page_actions(legacy, "legacy-file")
    require(legacy_file["edit_page"]["url"] == "https://git.corp.example/team/docs//edit/fix]42/content/docs/字 样.md"
            and legacy_file["open_github"]["url"] == "https://git.corp.example/team/docs/",
            "legacy GitHub URL or source filename changed in the manifest")
    require("data-td-github-stars" in (legacy / "docs/legacy-file/index.html").read_text()
            and "data-td-github-stars" not in (legacy / "docs/other/index.html").read_text(),
            "the site's star count appeared on a different GitHub repository")
    alias = page_actions(legacy, "switch")
    require(alias["edit_page"]["url"] == "https://gitlab.com/alias/docs/edit/fix]42/content/docs/switch.md"
            and alias["open_github"]["url"] == legacy_file["open_github"]["url"],
            "a legacy page override changed GitHub routing or the site repository button")

    # Test substitutions with real filenames and titles, including an empty root directory.
    templates = {
        "url": "https://git.corp.example/team/docs", "platform": "gitlab",
        "project_url": "https://git.corp.example/team/app", "path_base": "^content/docs/", "branch": "release/1.8",
        "urls": {"edit": "{repo}/editor?file={path}&dir={dir}&title={title}",
                 "history": "{repo}/tickets/{branch}/{title}", "create_child": False},
    }
    pages = {
        "docs/A+B & C.md": "---\ntitle: 'A B {repo}'\nslug: query\n---\n",
        "docs/remote.md": "---\ntitle: Copy\nrepo: https://codeberg.org/other/book\n---\n",
        "docs/braces.md": "---\ntitle: Plain\nrepo: 'https://git.corp.example/team/{title}'\n---\n",
        "docs/unmapped.md": ("---\ntitle: Unmapped\nrepo:\n  path_base: {from: '^.*$', to: ''}\n"
                             "  urls: {edit: 'https://git.corp.example/edit'}\n---\n"),
        "docs/no-repos.md": ("---\ntitle: No repositories\nrepo:\n  url: ''\n  project_url: ''\n"
                             "  urls: {create_issue: 'https://example.org/docs', create_project_issue: 'https://example.org/product'}\n---\n"),
        "docs/reset.md": "---\ntitle: Reset\nrepo:\n  urls:\n    edit: ''\n---\n",
    }
    custom, log = build_site("route-inheritance", {**base_config, "params": {"repo": templates}}, pages)
    require(not theme_warnings(log), f"template inheritance warned:\n{log}")
    actions = page_actions(custom, "query")
    query = parse_qs(urlsplit(actions["edit_page"]["url"]).query, keep_blank_values=True)
    require(query == {"file": ["A+B & C.md"], "dir": [""], "title": ["A B {repo}"]}
            and actions["view_history"]["url"].endswith("/tickets/release%2F1.8/A%20B%20%7Brepo%7D"),
            f"template values were split, re-expanded or escaped in the wrong context: {query}")
    remote = page_actions(custom, "remote")
    require(remote["edit_page"]["url"] == "https://codeberg.org/other/book/_edit/release/1.8/remote.md"
            and remote["create_child_page"]["available"] is False
            and remote["create_project_issue"]["url"] == "https://git.corp.example/team/app/-/issues/new",
            "moving the content repository reused a stale template, enabled a disabled action or lost the product platform")
    require(page_actions(custom, "reset")["edit_page"]["url"].endswith("/-/edit/release%2F1.8/reset.md"),
            "a blank page route did not restore the platform default")

    require(page_actions(custom, "braces")["edit_page"]["url"].startswith("https://git.corp.example/team/%7Btitle%7D/editor?"),
            "a literal in the base repository URL was re-expanded as a template")
    require(not page_actions(custom, "unmapped")["edit_page"]["available"],
            "a fixed editor URL bypassed source-path requirements")
    no_repos = page_actions(custom, "no-repos")
    require(not any(no_repos[action]["available"] for action in ("create_issue", "create_project_issue", "open_github")),
            "clearing repository URLs left a fixed issue or home action available")

    # 2. Opt-outs (repo.urls.create_child: false, front matter repo: false,
    #    and cross-host cascade switching platform cleanly)
    opt_pages = {
        "docs/_index.md": "---\ntitle: Docs\ntype: docs\n---\n\nSection.\n",
        "docs/no-child.md": "---\ntitle: No Child\ntype: docs\nrepo:\n  urls:\n    create_child: false\n---\n\nBody.\n",
        "docs/opt-out.md": "---\ntitle: Opt Out\ntype: docs\nrepo: false\n---\n\nBody.\n",
        "docs/upstream/_index.md": (
            "---\ntitle: Upstream\ntype: docs\ncascade:\n"
            "  github_repo: https://github.com/upstream/docs\n"
            "  github_subdir: manual\n"
            "  path_base_for_github_subdir: ^content/docs/upstream/\n---\n\nSection.\n"
        ),
        "docs/upstream/item.md": "---\ntitle: Upstream Item\ntype: docs\n---\n\nBody.\n",
    }
    public, log = build_site(
        "optouts-and-cascade",
        {
            **base_config,
            "params": {
                "repo": {
                    "url": "https://git.corp.example/acme/docs",
                    "platform": "gitlab",
                }
            },
        },
        opt_pages,
    )
    require(not theme_warnings(log), f"opt-out/cascade site warned:\n{log}")
    opt_out_html = (public / "docs/opt-out/index.html").read_text(encoding="utf-8")
    opt_out_actions = map_by_id(manifest_from(opt_out_html)["actions"])
    for action_id in ("edit_page", "view_history", "create_child_page", "create_issue", "create_project_issue", "open_github"):
        require(opt_out_actions[action_id]["available"] is False and opt_out_actions[action_id]["url"] == "",
                f"repo: false leaked {action_id}: {opt_out_actions[action_id]}")
    require('class="td-nav-github"' not in opt_out_html and 'class="td-site-nav__menu-link" href="https://git.corp.example' not in opt_out_html,
            "repo: false left the desktop or mobile repository button visible")
    upstream_html = (public / "docs/upstream/item/index.html").read_text(encoding="utf-8")
    upstream_actions = map_by_id(manifest_from(upstream_html)["actions"])
    require(
        upstream_actions["edit_page"]["url"] == "https://github.com/upstream/docs/edit/main/manual/item.md"
        and upstream_actions["create_child_page"]["available"] is True,
        f"upstream GitHub cascade inherited site GitLab platform: {upstream_actions['edit_page']}",
    )

    # Disabling create_child on GitHub omits it everywhere without CSS hacks.
    public_gh_nochild, log_gh_nochild = build_site(
        "github-disable-child",
        {
            **base_config,
            "params": {
                "github_repo": "https://github.com/acme/docs",
                "repo": {"urls": {"create_child": False}},
            },
        },
        docs_pages,
    )
    require(not theme_warnings(log_gh_nochild), f"github-disable-child warned:\n{log_gh_nochild}")
    gh_nochild_html = (public_gh_nochild / "docs/guide/page/index.html").read_text(encoding="utf-8")
    gh_nochild_actions = map_by_id(manifest_from(gh_nochild_html)["actions"])
    require(
        gh_nochild_actions["edit_page"]["url"] == "https://github.com/acme/docs/edit/main/content/docs/guide/page.md"
        and gh_nochild_actions["create_child_page"]["available"] is False
        and 'data-td-action="create_child_page"' not in gh_nochild_html,
        "repo.urls.create_child: false did not disable create_child_page cleanly",
    )

    # 3. Unrecognized self-hosted host under repo.url warns once, keeps home
    #    link, and omits all guessed routes (no 404 dead links).
    public_unknown, log_unknown = build_site(
        "unknown-selfhosted",
        {**base_config, "params": {"repo": {"url": "https://git.mystery.example/acme/docs"}}},
        docs_pages,
    )
    require(log_unknown.count("cannot infer repository platform from host") == 1,
            f"unrecognized host should warn once:\n{log_unknown}")
    unknown_html = (public_unknown / "docs/guide/page/index.html").read_text(encoding="utf-8")
    unknown_actions = map_by_id(manifest_from(unknown_html)["actions"])
    require(unknown_actions["open_github"]["url"] == "https://git.mystery.example/acme/docs",
            "unrecognized host dropped the valid repository home link")
    for action_id in ("edit_page", "view_history", "create_child_page", "create_issue"):
        require(unknown_actions[action_id]["available"] is False and unknown_actions[action_id]["url"] == "",
                f"unrecognized host guessed {action_id}: {unknown_actions[action_id]}")

    # 4. Unsafe repository URLs and templates must warn and never leak.
    public_bad, log_bad = build_site(
        "unsafe-repo-urls",
        {
            **base_config,
            "params": {
                "repo": {
                    "url": "javascript:alert(1)",
                    "project_url": "//evil.example/repo",
                    "urls": {"edit": "javascript:alert(2)"},
                }
            },
        },
        docs_pages,
    )
    require("unsupported" in log_bad and "protocol-relative" in log_bad,
            f"unsafe repo config did not warn:\n{log_bad}")
    for marker in ("javascript:alert", "//evil.example/repo"):
        leaked = [p for p in public_bad.rglob("*") if p.is_file() and marker in p.read_text(errors="ignore")]
        require(not leaked, f"unsafe repository URL leaked {marker!r} into {leaked[:2]}")

    # 5. Native multi-version site with version-specific branches and mounted
    #    external subdirectories on GitLab.
    ext_v2 = (workspace / "mv-src-v2").resolve()
    ext_v1 = (workspace / "mv-src-v1").resolve()
    mv_config = {
        **base_config,
        "defaultContentVersion": "v2",
        "versions": {"v2": {"weight": 1}, "v1": {"weight": 2}},
        "module": {
            "mounts": [
                {"source": str(ext_v2), "target": "content", "sites": {"matrix": {"versions": ["v2"]}}},
                {"source": str(ext_v1), "target": "content", "sites": {"matrix": {"versions": ["v1"]}}},
            ]
        },
        "params": {
            "repo": {
                "url": "https://git.corp.example/acme/docs",
                "platform": "gitlab",
                "branch": "main",
                "subdir": "docs",
            }
        },
        "cascade": [
            {
                "target": {"sites": {"matrix": {"versions": ["v2"]}}},
                "params": {"repo": {"path_base": "^" + re.escape(ext_v2.as_posix() + "/")}},
            },
            {
                "target": {"sites": {"matrix": {"versions": ["v1"]}}},
                "params": {
                    "repo": {
                        "branch": "release/1.x",
                        "subdir": "legacy-docs",
                        "path_base": "^" + re.escape(ext_v1.as_posix() + "/"),
                    }
                },
            },
        ],
    }
    mv_files = {
        "docs/_index.md": "---\ntitle: Docs\ntype: docs\n---\n\nSection.\n",
        "docs/install.md": "---\ntitle: Install\ntype: docs\n---\n\nBody.\n",
    }
    public_mv, log_mv = build_site("multiversion", mv_config, {}, extra_dirs={ext_v2: mv_files, ext_v1: mv_files})
    require(not theme_warnings(log_mv), f"multi-version forge site warned:\n{log_mv}")
    v2_actions = map_by_id(manifest_from((public_mv / "docs/install/index.html").read_text(encoding="utf-8"))["actions"])
    v1_actions = map_by_id(manifest_from((public_mv / "v1/docs/install/index.html").read_text(encoding="utf-8"))["actions"])
    require(
        v2_actions["edit_page"]["url"] == "https://git.corp.example/acme/docs/-/edit/main/docs/docs/install.md"
        and v2_actions["view_history"]["url"] == "https://git.corp.example/acme/docs/-/commits/main/docs/docs/install.md",
        f"v2 multi-version URLs wrong: {v2_actions['edit_page']['url']} | {v2_actions['view_history']['url']}",
    )
    require(
        v1_actions["edit_page"]["url"] == "https://git.corp.example/acme/docs/-/edit/release%2F1.x/legacy-docs/docs/install.md"
        and v1_actions["view_history"]["url"] == "https://git.corp.example/acme/docs/-/commits/release%2F1.x/legacy-docs/docs/install.md"
        and v1_actions["create_child_page"]["available"] is False,
        f"v1 multi-version URLs wrong: {v1_actions['edit_page']['url']} | {v1_actions['view_history']['url']}",
    )


def main() -> int:
    try:
        validate_external_mount_actions()
        with tempfile.TemporaryDirectory(prefix="oink-actions-") as temp:
            workspace = Path(temp)
            validate_source_paths(workspace)
            validate_dependency_history(workspace)
            validate_multi_forge_actions(workspace)
            for deployment, subpath, prefix in (
                ("root", False, "/"),
                ("subpath", True, "/preview/"),
            ):
                output, log = build_action_site(
                    workspace,
                    deployment,
                    action_config(subpath),
                )
                require(
                    all("invalid search_boost" in line for line in theme_warnings(log)),
                    f"{deployment} action fixture emitted an unrelated warning",
                )
                stylesheets = sorted((output / "css").glob("*.css"))
                require(stylesheets, f"{deployment} emitted no compiled stylesheet")
                compiled_css = "\n".join(
                    path.read_text(encoding="utf-8") for path in stylesheets
                )
                require(
                    ".fa-openai" in compiled_css and ".fa-claude" in compiled_css,
                    f"{deployment} stylesheet omitted Font Awesome assistant icons",
                )
                for lang in LANGUAGES:
                    path = output / lang / "docs" / "guides" / "tutorial" / "index.html"
                    html = path.read_text(encoding="utf-8")
                    manifest = manifest_from(html)
                    validate_manifest(manifest, lang, prefix)
                    # The split button renders copy_markdown twice on purpose:
                    # once as the primary half, once as the first menu row.
                    # One partial owns both, so the URL-divergence hazard the
                    # old exactly-once rule guarded against cannot recur. Every
                    # other page-placed action renders once when available;
                    # `print` has no page placement at all (readers use ⌘P).
                    page_placed = map_by_id(manifest_from(html)["actions"])
                    for action_id in (
                        "copy_markdown",
                        "open_chatgpt",
                        "open_claude",
                        "view_markdown",
                        "view_history",
                        "edit_page",
                        "create_child_page",
                        "create_issue",
                        "create_project_issue",
                        "print_section",
                    ):
                        descriptor = page_placed[action_id]
                        expected = 0
                        if descriptor["available"] and descriptor["placements"]["page"]:
                            expected = 2 if action_id == "copy_markdown" else 1
                        require(
                            html.count(f'data-td-action="{action_id}"') == expected,
                            f"{deployment}/{lang} page action {action_id} is missing or duplicated",
                        )
                    require(
                        html.count('data-td-action="print"') == 0,
                        f"{deployment}/{lang} print action must not render on the page",
                    )
                    # copy_link is Palette-only: it renders on a page only
                    # where the share bar puts it, and this fixture has none.
                    require(
                        html.count('data-td-action="copy_link"') == 0,
                        f"{deployment}/{lang} copy_link action must not render without a share bar",
                    )
                    require(
                        page_placed["copy_link"]["url"].startswith("https://")
                        and page_placed["copy_link"]["url"].endswith(
                            f"{prefix}{lang}/docs/guides/tutorial/"
                        )
                        and page_placed["copy_link"]["placements"]
                        == {"page": False, "palette": True},
                        f"{deployment}/{lang} copy_link does not carry the page permalink for the Palette: "
                        + page_placed["copy_link"]["url"],
                    )
                    require(
                        html.count("data-td-page-actions-toggle") == 1,
                        f"{deployment}/{lang} title menu toggle is missing or duplicated",
                    )
                    require(
                        'id="td-shell-aside-actions"' not in html,
                        f"{deployment}/{lang} retired TOC-rail action group reappeared",
                    )
                    require("data-td-page-copy " not in html, "legacy copy controller remains")
                    require("data-td-page-print" not in html, "legacy print controller remains")
                    require("</script><script>alert(1)</script>" not in html, "command title escaped inert JSON")
                    by_id = map_by_id(manifest["actions"])
                    for action_id in ("open_chatgpt", "open_claude"):
                        require(
                            html.count(
                                f'<i class="{by_id[action_id]["icon"]}" aria-hidden="true"></i>'
                            )
                            == 1,
                            f"{deployment}/{lang} {action_id} icon is missing or duplicated",
                        )
                    for action_id in (
                        "open_chatgpt",
                        "open_claude",
                        "view_markdown",
                        "view_history",
                        "edit_page",
                        "create_child_page",
                        "create_issue",
                        "create_project_issue",
                    ):
                        if not by_id[action_id]["available"]:
                            continue
                        require(
                            attribute(html, action_id, "href") == by_id[action_id]["url"],
                            f"{deployment}/{lang} no-JS {action_id} link diverges from descriptor",
                        )
                        require(
                            attribute(html, action_id, "target") == "_blank",
                            f"{deployment}/{lang} {action_id} no longer opens externally",
                        )
                        require(
                            "noopener" in attribute(html, action_id, "rel").split(),
                            f"{deployment}/{lang} {action_id} lost opener protection",
                        )
                    # Print-entire-section stays a same-tab link.
                    if by_id["print_section"]["available"]:
                        require(
                            attribute(html, "print_section", "href")
                            == by_id["print_section"]["url"],
                            f"{deployment}/{lang} print_section link diverges from descriptor",
                        )

                    reference = (
                        output / lang / "docs" / "reference" / "index.html"
                    ).read_text(encoding="utf-8")
                    reference_actions = map_by_id(manifest_from(reference)["actions"])
                    require(
                        reference_actions["copy_markdown"]["available"] is False
                        and reference_actions["view_markdown"]["available"] is False,
                        f"{deployment}/{lang} page without Markdown advertises Markdown actions",
                    )
                    # Without a Markdown output the primary half is dropped and
                    # the caret degrades to a labeled dropdown-only button.
                    require(
                        reference.count('data-td-action="copy_markdown"') == 0,
                        f"{deployment}/{lang} page without Markdown renders a copy control",
                    )
                    require(
                        "data-td-page-actions-toggle" in reference,
                        f"{deployment}/{lang} page without Markdown lost the actions menu",
                    )

                bundles = sorted(
                    list((output / "js").glob("actions*.js"))
                    + list((output / "js").glob("core*.js"))
                    + list((output / "js/chunks").glob("*.js"))
                )
                require(bundles, f"{deployment} emitted no theme bundle")
                require(
                    any("OinkActionRegistry" in bundle.read_text(encoding="utf-8") for bundle in bundles),
                    f"{deployment} omitted the registry runtime",
                )
                require(
                    any("data-td-action" in bundle.read_text(encoding="utf-8") for bundle in bundles),
                    f"{deployment} omitted the page-action controller",
                )

                print_html = (output / "en" / "_print" / "docs" / "index.html").read_text(
                    encoding="utf-8"
                )
                print_manifest = manifest_from(print_html)
                require(
                    map_by_id(print_manifest["actions"])["print"]["available"] is True,
                    f"{deployment} print output omitted executable print data",
                )
                require(
                    print_html.count('data-td-action="print"') >= 1,
                    f"{deployment} print output lost its print control",
                )

            output, _ = build_action_site(
                workspace,
                "search-off",
                action_config(True, offline_search=False),
            )
            html = (output / "en" / "docs" / "guides" / "tutorial" / "index.html").read_text(encoding="utf-8")
            require("td-action-manifest" in html, "search-off page omitted action data")
            require('id="td-shell-search"' not in html, "search-off page gained Palette markup")
            search_off_bundles = [
                bundle.read_text(encoding="utf-8")
                for bundle in sorted(
                    list((output / "js").glob("actions*.js"))
                    + list((output / "js").glob("core*.js"))
                    + list((output / "js/chunks").glob("*.js"))
                )
            ]
            require(
                any("OinkActionRegistry" in source for source in search_off_bundles),
                "search-off page omitted the action registry runtime",
            )
            require(
                any("data-td-action" in source for source in search_off_bundles),
                "search-off page omitted the page-action controller",
            )

            assistant_off_config = action_config(True).replace(
                "      assistant_links: true\n",
                "      assistant_links: false\n",
            )
            output, _ = build_action_site(
                workspace,
                "assistant-off",
                assistant_off_config,
            )
            validate_assistant_off(output, "site assistant opt-out")

            output, _ = build_action_site(
                workspace,
                "assistant-page-cannot-opt-in",
                assistant_off_config,
                "page_context_menu:\n  assistant_links: true",
            )
            validate_assistant_off(
                output,
                "page assistant override without site opt-in",
            )

            output, _ = build_action_site(
                workspace,
                "assistant-page-opt-out",
                action_config(True),
                "page_context_menu:\n  assistant_links: false",
            )
            validate_assistant_off(output, "page assistant opt-out")

            invalid_cases = {
                "unknown": (
                    "            - id: bad\n              action: not_real\n",
                    'references unsupported action "not_real"',
                ),
                "both": (
                    "            - id: bad\n              action: print\n              url: /bad/\n",
                    "must define exactly one of url or action",
                ),
                "callback": (
                    "            - id: bad\n              url: /bad/\n              callback: alert\n",
                    'uses unsupported key "callback"',
                ),
                "javascript": (
                    "            - id: bad\n              url: 'javascript:alert(1)'\n",
                    "uses unsafe URL",
                ),
                "data": (
                    "            - id: bad\n              url: 'data:text/html,boom'\n",
                    "uses unsafe URL",
                ),
                "protocol-relative": (
                    "            - id: bad\n              url: //evil.example/x\n",
                    "uses unsafe URL",
                ),
                "duplicate": (
                    "            - id: bad\n              url: /one/\n"
                    "            - id: bad\n              url: /two/\n",
                    'duplicate command id "bad"',
                ),
                "reserved": (
                    "            - id: print\n              url: /bad/\n",
                    'is reserved by a built-in action',
                ),
                "numeric-title": (
                    "            - id: bad\n              title: 42\n              url: /bad/\n",
                    'field "title" must be a string',
                ),
                "map-icon": (
                    "            - id: bad\n              icon: {class: bad}\n              url: /bad/\n",
                    'field "icon" must be a string',
                ),
                "scalar-keywords": (
                    "            - id: bad\n              keywords: bad\n              url: /bad/\n",
                    'field "keywords" must be an array of strings',
                ),
                "mixed-keywords": (
                    "            - id: bad\n              keywords: [good, 42]\n              url: /bad/\n",
                    'field "keywords" must be an array of strings',
                ),
            }
            for name, (yaml, expected) in invalid_cases.items():
                run_invalid_build(
                    workspace,
                    name,
                    yaml,
                    expected,
                )

            validate_custom_url_policy(workspace)

        for script in (
            "action-registry.test.js",
            "page-actions.test.js",
            "dark-mode.test.js",
        ):
            behavior = subprocess.run(
                ["node", str(ROOT / "tests" / "js" / script)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            require(
                behavior.returncode == 0,
                f"{script} failed:\n" + (behavior.stdout + behavior.stderr).strip(),
            )

        docs_shell = (ROOT / "assets" / "js" / "docs-shell.js").read_text(encoding="utf-8")
        dark_mode = (ROOT / "assets" / "js" / "dark-mode.js").read_text(encoding="utf-8")
        require("fetchMarkdown" not in docs_shell, "Markdown executor remains duplicated in docs-shell")
        require(
            "registerExecutor('switch_theme'" in dark_mode
            and "apply(button.getAttribute('data-bs-theme-value'))" in dark_mode,
            "theme controls and registry do not share the same apply executor",
        )
    except (OSError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"action registry check failed: {exc}", file=sys.stderr)
        return 1

    print("action registry and command manifest checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
