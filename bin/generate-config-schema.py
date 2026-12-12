#!/usr/bin/env python3
"""Generate the theme's configuration JSON Schemas.

The schemas under ``schema/`` are GENERATED artifacts, never edited by hand.
Their authorities are:

1. ``hugo.yaml`` -- the theme's declared defaults, with each key's comment
   block becoming its description; and
2. ``check-params.py``'s read-point scan -- the keys the templates actually
   consume, which is what keeps the schema honest about keys that carry no
   declared default; and
3. its explicit 1.x compatibility no-op list, whose keys remain accepted but
   deliberately have no template read point; and
4. ``preset-config.html`` -- available preset names for the preset/menu union.

``--check`` regenerates in memory and fails when the committed files drift,
which is what keeps this a projection of the existing authorities rather than
a second configuration authority. CI runs it beside the checkers.

The ``hugo.yaml`` reader is deliberately a small parser for the shape that
file actually uses inside ``params:`` -- nested maps, scalars, and inline
lists, two-space indents. Anything it does not understand is a hard error, so
outgrowing it breaks the drift check loudly instead of mis-generating.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schema"
GENERATOR = "bin/generate-config-schema.py"

KEY_LINE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):(?:\s+(.*?))?\s*$")

# Exclude retired options, menu-entry parameters and Hugo-owned front matter
# from OINK's editor completions. The generator checks that each exclusion
# still has a template read point.
FRONT_SCHEMA_EXCLUDES = {
    "release": "replaced by release_url; read only by the release/meta.html migration warning",
    "upstream_attribution": "renamed to the upstream_link companions; read only by the annotation-items.html migration warning",
    "downstream_modified": "renamed to upstream_modified; read only by the annotation-items.html migration warning",
    "columns": "navbar menu-entry parameter (navbar-item.html), not page front matter",
    "roles": "navbar menu-entry parameter (content/role-menus.html), not page front matter",
    "build": "Hugo controls which pages are listed and rendered",
    "aliases": "Hugo declares redirects for each permalinkable HTML output",
}


def strip_inline_comment(text: str) -> str:
    """Drop a trailing ``# comment`` that sits outside quotes.

    YAML starts an inline comment only at a ``#`` preceded by whitespace,
    which is also what keeps quoted values (``'#abc'``) and bare URL
    fragments (``.../page#anchor``) intact."""
    if text.lstrip().startswith("#"):
        raise SystemExit(f"generate-config-schema: a key with only a comment for a value is ambiguous: {text!r}")
    quote = ""
    for index, char in enumerate(text):
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "#" and index > 0 and text[index - 1] in " \t":
            return text[:index].rstrip()
    return text


def load_check_params():
    spec = importlib.util.spec_from_file_location("oink_check_params", ROOT / "bin/check-params.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load bin/check-params.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def split_items(inner: str) -> list[str]:
    """Split an inline list on its separating commas only.

    A plain ``inner.split(",")`` would cut ``['a, b', c]`` in half, and the
    drift gate could not catch it because it compares this parser against
    itself -- so the split tracks quote state, and an unterminated quote is a
    hard error rather than a silent misreading."""
    items: list[str] = []
    current = ""
    quote = ""
    for char in inner:
        if quote:
            current += char
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
            current += char
        elif char == ",":
            items.append(current)
            current = ""
        else:
            current += char
    if quote:
        raise SystemExit(f"generate-config-schema: unterminated quote in inline list: {inner!r}")
    items.append(current)
    return items


def parse_scalar(raw: str):
    """Parse the scalar subset hugo.yaml uses: booleans, numbers, quoted and
    bare strings, and inline lists of the same."""
    text = raw.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [parse_scalar(part) for part in split_items(inner)]
    if (text.startswith("'") and text.endswith("'")) or (text.startswith('"') and text.endswith('"')):
        return text[1:-1]
    if text in ("true", "false"):
        return text == "true"
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    return text


def parse_params(lines: list[str]) -> dict:
    """Parse hugo.yaml's params: section into (value, description) trees."""
    start = next(i for i, line in enumerate(lines) if line.rstrip() == "params:")
    tree: dict = {}
    stack: list[tuple[int, dict]] = []  # (key indent, container) per open level
    pending: tuple[int, dict] | None = None  # a just-opened map awaiting children
    comments: list[str] = []
    for line in lines[start + 1 :]:
        if not line.strip():
            comments = []
            continue
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if indent == 0:
            break  # end of the params table
        if stripped.startswith("#"):
            comments.append(stripped.lstrip("#").strip())
            continue
        match = KEY_LINE.match(line)
        if not match:
            raise SystemExit(f"generate-config-schema: unsupported hugo.yaml construct: {line.rstrip()!r}")
        if not stack:
            stack.append((indent, tree))
        elif pending is not None and indent > pending[0]:
            stack.append((indent, pending[1]))
        pending = None
        while stack and indent < stack[-1][0]:
            stack.pop()
        if not stack or indent != stack[-1][0]:
            raise SystemExit(f"generate-config-schema: unexpected indent: {line.rstrip()!r}")
        key, value = match.group(2), match.group(3)
        node = {"description": " ".join(comments)} if comments else {}
        comments = []
        stack[-1][1][key] = node
        if value is not None:
            value = strip_inline_comment(value).strip()
        if value is None or value == "":
            node["children"] = {}
            pending = (indent, node["children"])
        else:
            node["value"] = parse_scalar(value)
    return tree


def json_type(value) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, list):
        return "array"
    return "string"


def to_schema(tree: dict, path: str, shorthand_maps: set[str]) -> dict:
    properties = {}
    for key, node in tree.items():
        dotted = f"{path}.{key}" if path else key
        entry: dict = {}
        if node.get("description"):
            entry["description"] = node["description"]
        if "children" in node:
            entry.update(to_schema(node["children"], dotted, shorthand_maps))
            if dotted in shorthand_maps:
                # A shorthand-capable map also accepts a bare boolean.
                entry = {"type": ["boolean", "object"], **{k: v for k, v in entry.items() if k != "type"}}
        else:
            value = node["value"]
            entry["type"] = ["boolean", "object"] if dotted in shorthand_maps else json_type(value)
            entry["default"] = value
        properties[key] = entry
    return {"type": "object", "additionalProperties": True, "properties": properties}


def lookup(tree: dict, dotted: str):
    node = None
    children = tree
    for part in dotted.split("."):
        node = children.get(part)
        if node is None:
            return None
        children = node.get("children", {})
    return node


def build(check_params) -> dict[str, str]:
    lines = (ROOT / "hugo.yaml").read_text(encoding="utf-8").splitlines()
    tree = parse_params(lines)
    site_keys, page_keys, _ = check_params.scan_read_points()

    params_schema = to_schema(tree, "", set(check_params.BOOLEAN_SHORTHAND_MAPS))
    # Keys the templates read without a declared default still belong to the
    # authoring surface; surface them rather than pretending they don't exist.
    # Nested ones (ui.breadcrumb, plantuml.svg) matter as much as top-level
    # ones, so walk the dotted path and open each missing level on the way --
    # dropping them would leave the schema quietly incomplete, which is the
    # same failure as drifting from the authority.
    read_only_note = "Read by the theme's templates; no declared default."
    for key in sorted(k for k in site_keys if lookup(tree, k) is None):
        properties = params_schema["properties"]
        parts = key.split(".")
        for part in parts[:-1]:
            node = properties.setdefault(part, {})
            if "properties" not in node:
                node.setdefault("type", "object")
                node.setdefault("additionalProperties", True)
                node["properties"] = {}
            properties = node["properties"]
        properties.setdefault(parts[-1], {"description": read_only_note})

    # The resolver owns the available names. Derive this union from its slices,
    # rather than duplicating an enum in an authoring schema.
    resolver = (ROOT / "layouts/_partials/preset-config.html").read_text()
    presets = []
    for group in ("stable", "experimental"):
        names = re.search(r'\$' + group + r'\s*:=\s*slice((?:\s+"[a-z]+")+)', resolver)
        if not names:
            raise SystemExit(f"preset resolver has no {group}-name slice")
        presets.extend(re.findall(r'"([a-z]+)"', names[1]))
    ui = params_schema["properties"]["ui"]["properties"]
    # Book headings also accept an integer depth; the false default alone
    # must not make valid values such as sidebar_headings: 3 fail validation.
    ui["sidebar_headings"]["type"] = ["boolean", "integer"]
    ui["translation_notice"].pop("type", None)
    ui["translation_notice"]["anyOf"] = [{"const": False}, {"type": "string", "minLength": 1}]
    ui["language_suggest"].pop("type", None)
    ui["language_suggest"]["anyOf"] = [{"type": "boolean"}, {"const": "home"}]
    ui["version_banner"].pop("type", None)
    params_schema["properties"]["archived_version"]["type"] = "boolean"
    ui["version_banner"]["$ref"] = "#/definitions/versionBanner"
    ui["announcement"].pop("type", None)
    ui["announcement"]["$ref"] = "#/definitions/announcement"
    fields_ref = {"$ref": "#/definitions/announcementFields"}
    announcement_forms = [{"const": False}, {"type": "string"}]
    page_ribbons = {
        "announcement": {"$ref": "#/definitions/announcement"},
        "version_banner": {"$ref": "#/definitions/versionBanner"},
        "language_suggest": {"type": "boolean"},
    }
    page_params_ref = {"$ref": "#/definitions/ribbonPageParams"}
    cascade_entry = {"$ref": "#/definitions/ribbonCascadeEntry"}
    cascade = {"oneOf": [cascade_entry, {"type": "array", "items": cascade_entry}]}
    ribbon_definitions = {
        "versionBanner": {"anyOf": [{"type": "boolean"}, {"enum": ["archived", "all"]}]},
        "announcement": {"anyOf": [*announcement_forms, {"allOf": [fields_ref, {"required": ["text"]}]}]},
        "announcementFields": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "id": {"type": "string", "pattern": r"\S", "description": "Dismissal persistence key; defaults to a hash of text."},
                "text": {"type": "string", "pattern": r"\S", "description": "One line of text with optional emphasis, code and links."},
                "dismissible": {"type": "boolean", "default": False, "description": "Allow readers to dismiss this announcement in localStorage."},
                "tone": {"type": "string", "enum": ["neutral", "accent", "warning"], "default": "neutral", "description": "Visual accent tone drawn from the active preset."},
                "icon": {"type": "string", "pattern": r"^\s*(?:fa-(?:solid|regular|brands) fa-[a-z0-9-]+)?\s*$", "description": "Optional Font Awesome class pair (for example, fa-solid fa-bullhorn)."},
            },
        },
        "ribbonPageParams": {"type": "object", "properties": page_ribbons},
        "ribbonCascadeEntry": {"type": "object", "allOf": [page_params_ref], "properties": {"params": page_params_ref}},
    }
    ui["preset"]["enum"] = presets
    ui["preset_menu"].pop("type", None)
    ui["preset_menu"]["anyOf"] = [
        {"type": "boolean"},
        {"type": "array", "items": {"type": "string", "enum": presets}},
    ]
    ui["roles"] = {
        "description": "Per-role presentation, switcher visibility, and indexing policy keyed by Hugo role name.",
        "type": "object",
        "additionalProperties": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "label": {"type": "string", "minLength": 1, "description": "Localized display name for this space."},
                "icon": {"type": "string", "description": "Optional Font Awesome class pair (for example, fa-solid fa-lock)."},
                "listed": {"type": "boolean", "default": True, "description": "Include this space in public role switchers and choice commands."},
                "index": {"type": "boolean", "default": True, "description": "Allow search engines and sitemap.xml to index this space."},
            },
        },
    }
    roles_filter_prop = {
        "type": "array",
        "items": {"type": "string", "minLength": 1},
        "description": "Restrict this entry to the named Hugo roles.",
    }
    ui["page_context_menu"]["properties"]["links"]["items"] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["name", "url"],
        "properties": {
            "name": {"type": "string", "minLength": 1},
            "url": {"type": "string", "minLength": 1},
            "icon": {"type": "string"},
            "roles": roles_filter_prop,
        },
    }
    command = {
        "type": "object",
        "additionalProperties": False,
        "required": ["id"],
        "properties": {
            "id": {"type": "string", "minLength": 1},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "icon": {"type": "string"},
            "keywords": {"type": "array", "items": {"type": "string"}},
            "url": {"type": "string"},
            "action": {"type": "string"},
            "roles": roles_filter_prop,
        },
    }
    ui["command_palette"].update({
        "type": "object",
        "properties": {"commands": {"type": "array", "items": command}},
    })
    if "versions" in params_schema["properties"]:
        params_schema["properties"]["versions"]["type"] = "array"
        params_schema["properties"]["versions"]["items"] = {
            "type": "object",
            "additionalProperties": True,
            "properties": {
                "name": {"type": "string"},
                "version": {"type": "string"},
                "url": {"type": "string"},
                "kind": {"type": "string"},
                "roles": roles_filter_prop,
            },
        }
    video_resolver = (ROOT / "layouts/_partials/content/video-embeds.html").read_text()
    share_resolver = (ROOT / "layouts/_partials/share/items.html").read_text()
    share_ids = re.search(r'\$allowed\s*:=\s*slice((?:\s+"[a-z]+")+)', share_resolver)
    if not share_ids:
        raise SystemExit("share/items resolver has no allowed targets")
    ui["share"]["items"] = {"type": "string", "enum": re.findall(r'"([a-z]+)"', share_ids[1])}
    video_names = re.search(r'\$known\s*:=\s*slice((?:\s+"[a-z]+")+)', video_resolver)
    if not video_names:
        raise SystemExit("video-embeds resolver has no known-platform slice")
    params_schema["properties"]["video_embeds"]["items"] = {
        "type": "string",
        "enum": re.findall(r'"([a-z]+)"', video_names[1]),
    }
    map_resolver = (ROOT / "layouts/_partials/content/map-config.html").read_text()
    map_loading = re.search(r'in\s+\(slice((?:\s+"[a-z]+")+)\)\s+\$raw', map_resolver)
    if not map_loading:
        raise SystemExit("map-config resolver has no loading-mode slice")
    map_zoom = re.search(r'\(ge\s+\(int\s+\$raw\)\s+(\d+)\)\s+\(le\s+\(int\s+\$raw\)\s+(\d+)\)', map_resolver)
    if not map_zoom:
        raise SystemExit("map-config resolver has no max_zoom bounds")
    map_props = params_schema["properties"]["map"]["properties"]
    map_props["loading"]["enum"] = re.findall(r'"([a-z]+)"', map_loading[1])
    map_props["max_zoom"]["minimum"] = int(map_zoom[1])
    map_props["max_zoom"]["maximum"] = int(map_zoom[2])

    repo_resolver = (ROOT / "layouts/_partials/actions/repo-endpoint.html").read_text()
    repo_platforms = re.search(r'\$platforms\s*:=\s*slice((?:\s+"[a-z]+")+)', repo_resolver)
    if not repo_platforms:
        raise SystemExit("repo-endpoint partial has no platform slice")
    platform_enum = re.findall(r'"([a-z]+)"', repo_platforms[1])
    repo_node = params_schema["properties"]["repo"]
    repo_node["type"] = ["string", "object"]
    repo_node["additionalProperties"] = False
    repo_props = repo_node["properties"]
    repo_props["platform"]["enum"] = platform_enum
    repo_props["project_platform"]["enum"] = platform_enum
    repo_props["path_base"].pop("type", None)
    repo_props["path_base"]["anyOf"] = [
        {"type": "string"},
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["from"],
            "properties": {
                "from": {"type": "string", "minLength": 1},
                "to": {"type": "string"},
            },
        },
    ]
    params_schema["properties"]["path_base_for_github_subdir"]["anyOf"] = repo_props["path_base"]["anyOf"]
    urls_node = repo_props["urls"]
    urls_node["additionalProperties"] = False
    for action_name, action_schema in urls_node["properties"].items():
        action_schema.pop("type", None)
        action_schema["anyOf"] = [
            {"const": False},
            {"type": "string"},
        ]

    for key, reason in FRONT_SCHEMA_EXCLUDES.items():
        if key not in page_keys:
            raise SystemExit(
                f"generate-config-schema: FRONT_SCHEMA_EXCLUDES entry {key!r} is no longer read anywhere; "
                f"drop it ({reason})")

    front_properties: dict = {}
    page_schema_keys = set(page_keys) | check_params.COMPATIBILITY_NOOP_PAGE_KEYS
    for key in sorted(k for k in page_schema_keys if k.split(".", 1)[0] not in FRONT_SCHEMA_EXCLUDES):
        if "." in key:
            parts = key.split(".")
            props = front_properties
            for part in parts[:-1]:
                parent = props.setdefault(
                    part,
                    {"description": "Front matter key read by the theme's templates."},
                )
                parent.setdefault("additionalProperties", True)
                props = parent.setdefault("properties", {})
            leaf_node = lookup(tree, f"ui.{key}") or lookup(tree, key)
            leaf_entry: dict = {}
            if leaf_node is not None and leaf_node.get("description"):
                leaf_entry["description"] = leaf_node["description"]
            else:
                leaf_entry["description"] = "Front matter key read by the theme's templates."
            props.setdefault(parts[-1], leaf_entry)
            continue
        entry: dict = {}
        site_node = lookup(tree, f"ui.{key}") or lookup(tree, key)
        if site_node is not None:
            if site_node.get("description"):
                entry["description"] = site_node["description"]
            # Deliberately no type: several front matter keys accept a
            # bare-boolean opt-out beside their site type (share: false,
            # theme_color: false), and a wrong squiggle is worse than none.
        if not entry:
            entry["description"] = "Front matter key read by the theme's templates."
        if key in front_properties:
            front_properties[key].update(entry)
        else:
            front_properties[key] = entry
    for key, rule in page_ribbons.items():
        front_properties[key].update(rule)
    front_properties["cascade"] = cascade
    front_properties["params"] = page_params_ref
    front_properties["share"]["anyOf"] = [{"const": False}, {"type": "array", "items": ui["share"]["items"]}]
    front_properties["translation_notice"]["anyOf"] = ui["translation_notice"]["anyOf"]
    front_properties["repo"] = {
        "description": "Page repository URL or field overrides. Set false to hide repository links on this page.",
        "anyOf": [{"const": False}, {k: v for k, v in repo_node.items() if k != "description"}],
    }
    front_properties["path_base_for_github_subdir"]["anyOf"] = repo_props["path_base"]["anyOf"]
    front_schema = {"type": "object", "additionalProperties": True, "properties": front_properties}

    stamp = f"GENERATED by {GENERATOR} from hugo.yaml and check-params.py -- do not edit"
    def localized(ui_rules):
        params = {"type": "object", "properties": {
            "ui": {"type": "object", "properties": ui_rules},
            "archived_version": {"type": "boolean"},
        }}
        return {"type": "object", "additionalProperties": {"type": "object", "properties": {"params": params}}}

    # Only a global map can contribute text to a language's partial map.
    global_map = {"required": ["params"], "properties": {"params": {
        "required": ["ui"], "properties": {"ui": {"required": ["announcement"], "properties": {
            "announcement": {"type": "object", "required": ["text"]},
        }}},
    }}}
    site_document = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$comment": stamp,
        "title": "OINK site configuration (hugo.yaml)",
        "type": "object",
        "additionalProperties": True,
        "definitions": ribbon_definitions,
        "properties": {
            "params": {**params_schema, "description": "OINK theme parameters."},
            "cascade": cascade,
            "languages": localized({
                "language_suggest": {"anyOf": ui["language_suggest"]["anyOf"]},
                "version_banner": page_ribbons["version_banner"],
                "announcement": {"anyOf": [*announcement_forms, fields_ref]},
            }),
        },
        "if": global_map,
        "else": {"properties": {"languages": localized({"announcement": page_ribbons["announcement"]})}},
    }
    front_document = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$comment": stamp,
        "title": "OINK page front matter",
        "definitions": ribbon_definitions,
        **front_schema,
    }
    return {
        "site-params.schema.json": json.dumps(site_document, indent=2, ensure_ascii=False) + "\n",
        "front-matter.schema.json": json.dumps(front_document, indent=2, ensure_ascii=False) + "\n",
    }


def verify_documents(documents: dict[str, str]) -> None:
    """Regression tripwires for the two parser defects this generator had:
    inline comments bleeding into defaults, and legacy-only read points being
    advertised as front matter. These check the OUTPUT, so they hold even if
    the parser regresses in a new way that reproduces the same symptom."""
    site = json.loads(documents["site-params.schema.json"])
    front = json.loads(documents["front-matter.schema.json"])

    def walk(node, path=""):
        if isinstance(node, dict):
            default = node.get("default")
            if isinstance(default, str) and re.search(r"\s#\s", default):
                raise SystemExit(f"generate-config-schema: default at {path} still carries an inline comment: {default!r}")
            for key, value in node.items():
                walk(value, f"{path}/{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]")

    walk(site)
    params = site["properties"]["params"]["properties"]
    pins = (
        (("print", "toc"), bool),
        (("print", "section_break_wordcount"), int),
        (("ui", "blog_index_columns"), int),
        (("ui", "section_index_columns"), int),
    )
    for path, expected in pins:
        node = params
        for part in path[:-1]:
            node = node[part]["properties"]
        default = node[path[-1]].get("default")
        if not isinstance(default, expected) or (expected is int and isinstance(default, bool)):
            raise SystemExit(
                f"generate-config-schema: params.{'.'.join(path)} default should be {expected.__name__}, got {default!r}")

    front_keys = set(front["properties"])
    for key in FRONT_SCHEMA_EXCLUDES:
        if key in front_keys:
            raise SystemExit(f"generate-config-schema: excluded key {key!r} leaked into the front matter schema")
    if "release_url" not in front_keys:
        raise SystemExit("generate-config-schema: release_url disappeared from the front matter schema")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the committed schemas drift from the sources")
    args = parser.parse_args()
    documents = build(load_check_params())
    verify_documents(documents)
    if args.check:
        drift = []
        for name, body in documents.items():
            path = SCHEMA_DIR / name
            if not path.is_file():
                drift.append(f"{path} is missing")
            elif path.read_text(encoding="utf-8") != body:
                drift.append(f"{path} is stale")
        if drift:
            print("Config schema drift (regenerate with python3 " + GENERATOR + "):")
            for item in drift:
                print(f"  {item}")
            return 1
        print(f"Config schemas match their sources ({len(documents)} files)")
        return 0
    SCHEMA_DIR.mkdir(exist_ok=True)
    for name, body in documents.items():
        (SCHEMA_DIR / name).write_text(body, encoding="utf-8")
        print(f"wrote schema/{name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
