#!/usr/bin/env python3
"""Keep OINK text fonts behind defined semantic typography roles."""

from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
TD_ROOT = ROOT / "assets" / "css" / "td"
LAYOUT_ROOT = ROOT / "layouts"
FAMILIES = ("Chakra Petch", "IBM Plex Mono", "IBM Plex Sans")
# Inter is matched only as a quoted family literal: the bare word is ordinary
# English ("interactive", "internal") in comments and selectors.
FAMILY_PATTERN = re.compile(
    "|".join(map(re.escape, FAMILIES)) + r"""|['"]Inter['"]""", re.IGNORECASE
)
REVERSE_PATTERN = re.compile(r"--bs-[\w-]+\s*:\s*var\(--td-")
FAMILY_NAME_ALLOWLIST = {
    TD_ROOT / "brand.css",  # Local @font-face declarations.
    TD_ROOT / "tokens-typography.css",  # Public role defaults.
}
PUBLIC_ROLES = (
    "ui-font-family",
    "body-font-family",
    "heading-font-family",
    "code-font-family",
    "display-font-family",
    "meta-font-family",
    "brand-font-family",
    "print-font-family",
)
FONT_FAMILY_DECLARATION = re.compile(
    r"(?<![-\w])font-family\s*:\s*(?P<value>[^;]+);"
)
SEMANTIC_VALUE = re.compile(
    r"^var\(--td-[\w-]*font-family(?:\s*,[^)]*)?\)(?:\s*!important)?$"
)
LITERAL_DECLARATION_ALLOWLIST = {
    # 'OINK Kai', 'OINK Kai Synth', 'OINK Fangsong' and metric fallbacks are local()-only aliases.
    TD_ROOT / "brand.css": {"'Chakra Petch'", "'IBM Plex Mono'", "'IBM Plex Sans Fallback'", "'Inter Fallback'", "'OINK Kai'", "'OINK Kai Synth'", "'OINK Fangsong'"},
    TD_ROOT / "landing.css": {"Georgia, serif"},  # Decorative quote glyph.
}
SPECIAL_DECLARATION_VALUES = {
    "inherit",
    "var(--term-font-family)",  # asciinema-player's own font token.
}


def main() -> int:
    errors: list[str] = []
    sources: dict[Path, str] = {}
    for path in sorted(TD_ROOT.rglob("*.css")):
        if TD_ROOT / "bootstrap" in path.parents:
            continue        # Bootstrap declares its own base tokens.
        source = path.read_text()
        sources[path] = source
        for number, line in enumerate(source.splitlines(), 1):
            if path not in FAMILY_NAME_ALLOWLIST and FAMILY_PATTERN.search(line):
                errors.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")

        for match in REVERSE_PATTERN.finditer(source):
            number = source.count("\n", 0, match.start()) + 1
            errors.append(
                f"{path.relative_to(ROOT)}:{number}: Bootstrap tokens must "
                "not reference OINK semantic tokens"
            )

        for match in FONT_FAMILY_DECLARATION.finditer(source):
            value = " ".join(match.group("value").split())
            allowed_literals = LITERAL_DECLARATION_ALLOWLIST.get(path, set())
            if (
                value in SPECIAL_DECLARATION_VALUES
                or value in allowed_literals
                or SEMANTIC_VALUE.fullmatch(value)
            ):
                continue
            number = source.count("\n", 0, match.start()) + 1
            errors.append(
                f"{path.relative_to(ROOT)}:{number}: font-family must use a "
                f"defined semantic role (found {value})"
            )

    for path in sorted(LAYOUT_ROOT.rglob("*.html")):
        source = path.read_text()
        if FAMILY_PATTERN.search(source):
            errors.append(
                f"{path.relative_to(ROOT)}: bundled text faces belong in "
                "typography role defaults, not layouts"
            )
        if re.search(r"<html(?:\s|>)", source, re.IGNORECASE):
            for attribute in ("data-td-typography=", "data-td-preset=", "data-td-site-preset="):
                if attribute not in source:
                    errors.append(
                        f"{path.relative_to(ROOT)}: root layout missing "
                        f"{attribute.removesuffix('=')}"
                    )
    attrs_source = (LAYOUT_ROOT / "_partials" / "shell" / "document-attrs.html").read_text()
    for attribute in ("data-td-typography=", "data-td-preset=", "data-td-site-preset="):
        if attribute not in attrs_source:
            errors.append(
                f"layouts/_partials/shell/document-attrs.html: shared root "
                f"attributes missing {attribute.removesuffix('=')}"
            )

    token_path = TD_ROOT / "tokens-typography.css"
    token_source = sources[token_path]
    for role in PUBLIC_ROLES:
        token = f"--td-{role}"
        count = len(re.findall(rf"{re.escape(token)}\s*:", token_source))
        if count == 0:
            errors.append(f"{token_path.relative_to(ROOT)}: missing {token}")

    # `params.ui.fonts` is the same role set reached from configuration. The
    # partial must name exactly the roles the stylesheet defines, or a site
    # could set a key that emits a custom property nothing reads -- and it must
    # render after the stylesheet, because `:root` there and
    # `[data-td-typography='system']` here carry the same specificity, so
    # source order is the whole mechanism.
    roles_path = LAYOUT_ROOT / "_partials" / "font-roles.html"
    if not roles_path.exists():
        errors.append("layouts/_partials/font-roles.html: missing config-side role resolver")
    else:
        roles_source = roles_path.read_text()
        declared = re.search(r"\$roles\s*:=\s*slice\s+(?P<list>(?:\"[a-z]+\"\s*)+)", roles_source)
        if not declared:
            errors.append(f"{roles_path.relative_to(ROOT)}: no $roles slice to compare with the stylesheet")
        else:
            configured = tuple(re.findall(r'"([a-z]+)"', declared.group("list")))
            expected = tuple(role.removesuffix("-font-family") for role in PUBLIC_ROLES)
            if set(configured) != set(expected):
                errors.append(
                    f"{roles_path.relative_to(ROOT)}: params.ui.fonts roles "
                    f"{sorted(configured)} do not match the stylesheet roles "
                    f"{sorted(expected)}"
                )
        head_source = (LAYOUT_ROOT / "_partials" / "head.html").read_text()
        css_at = head_source.find("head-css.html")
        roles_at = head_source.find("font-roles.html")
        if roles_at < 0:
            errors.append("layouts/_partials/head.html: font-roles.html is never rendered")
        elif css_at < 0 or roles_at < css_at:
            errors.append(
                "layouts/_partials/head.html: font-roles.html must render after "
                "head-css.html or the preset outranks the authored face"
            )

    all_source = "\n".join(sources.values())
    definitions = set(re.findall(r"--(td-[\w-]*font-family)\s*:", all_source))
    references = set(re.findall(r"var\(--(td-[\w-]*font-family)", all_source))
    for token in sorted(references - definitions):
        errors.append(f"undefined typography token --{token}")

    role_seeds = (
        ("--td-code-font-family", "var(--bs-font-monospace)"),
        ("--td-print-font-family", "var(--td-body-font-family)"),
    )
    for token, variable in role_seeds:
        if token not in token_source or variable not in token_source:
            errors.append(
                f"{token_path.relative_to(ROOT)}: {token} must preserve {variable}"
            )

    system_match = re.search(
        r"\[data-td-typography='system'\]\s*\{(?P<body>.*?)\n\}",
        token_source,
        re.DOTALL,
    )
    system_requirements = (
        "--bs-font-monospace:",
        "--td-display-font-family:",
        "--td-meta-font-family:",
        "--td-brand-font-family:",
        "--td-print-font-family:",
    )
    if not system_match:
        errors.append(f"{token_path.relative_to(ROOT)}: missing system preset")
    else:
        system_source = system_match.group("body")
        if FAMILY_PATTERN.search(system_source):
            errors.append(
                f"{token_path.relative_to(ROOT)}: system preset must not "
                "reference bundled text faces"
            )
        for requirement in system_requirements:
            if requirement not in system_source:
                errors.append(
                    f"{token_path.relative_to(ROOT)}: system preset missing "
                    f"{requirement.removesuffix(':')}"
                )

    # Visual presets restate font roles in this file only, on the bare
    # `[data-td-preset='X']` selector (0,1,0) and before the system block:
    # `typography: system` must win in every preset, and `params.ui.fonts`
    # (inline `:root`, later in the document) must win over both.
    preset_blocks = list(re.finditer(
        r"^(?P<selector>\[data-td-preset='[a-z]+'\][^{\n]*)\{", token_source, re.MULTILINE
    ))
    system_at = token_source.find("[data-td-typography='system']")
    if not preset_blocks:
        errors.append(f"{token_path.relative_to(ROOT)}: missing visual preset font roles")
    for block in preset_blocks:
        selector = block.group("selector").strip()
        if not re.fullmatch(r"\[data-td-preset='[a-z]+'\]", selector):
            errors.append(
                f"{token_path.relative_to(ROOT)}: preset font roles must use the bare "
                f"(0,1,0) selector, found {selector}"
            )
        if system_at >= 0 and block.start() > system_at:
            errors.append(
                f"{token_path.relative_to(ROOT)}: {selector} must precede the system "
                "block so typography: system still wins"
            )
    presets_path = TD_ROOT / "presets.css"
    if presets_path in sources and re.search(r"--td-[\w-]*font-family\s*:", sources[presets_path]):
        errors.append(
            f"{presets_path.relative_to(ROOT)}: font roles belong in "
            "tokens-typography.css, before the system block"
        )

    if errors:
        print("Typography token check failed:", file=sys.stderr)
        for error in errors:
            print(f"  {error}", file=sys.stderr)
        return 1

    print("Typography token check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
