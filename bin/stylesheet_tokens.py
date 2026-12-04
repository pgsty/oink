"""Check bare theme custom properties against the styles available on one page."""

import re
from pathlib import Path

from test_site import ROOT

TOKEN = r"(--td-[a-zA-Z0-9_-]+)"
DECLARATION = re.compile(r"(?<![\w-])" + TOKEN + r"\s*:")
BARE_READ = re.compile(r"var\(\s*" + TOKEN + r"\s*\)")
SET_PROPERTY = re.compile(r"\.setProperty\s*\(\s*(['\"])" + TOKEN + r"\1\s*,")


# Preserve quoted attributes and script strings when skipping source comments.
SOURCE_TOKEN = re.compile(
    r"""(?P<literal>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|/\*.*?\*/|//[^\n]*|<!--.*?-->""", re.S
)


def check_bundle_tokens(public: Path, required: tuple[str, ...] = ("main",)) -> list[str]:
    """Each optional stylesheet can use itself, main and template/runtime writers."""
    writers = set()
    for folder, suffix in (("layouts", "*.html"), ("assets/js", "*.js")):
        for path in (ROOT / folder).rglob(suffix):
            source = path.read_text(encoding="utf-8")
            source = SOURCE_TOKEN.sub(lambda token: token["literal"] or " ", source)
            writers.update(DECLARATION.findall(source))
            writers.update(token for _, token in SET_PROPERTY.findall(source))

    sheets = {}
    for path in sorted((public / "css").glob("*.min.*.css")):
        name = path.name.split(".min.", 1)[0]
        if name != "fontawesome":
            sheets.setdefault(name, []).append(path)

    errors = []
    for name in dict.fromkeys(("main", *required, *sheets)):
        paths = sheets.get(name, [])
        if len(paths) != 1:
            errors.append(f"expected one minified {name} stylesheet, found {len(paths)}")
            continue
        css = paths[0].read_text(encoding="utf-8")
        definitions = set(DECLARATION.findall(css))
        if name == "main":
            writers.update(definitions)
        missing = sorted(set(BARE_READ.findall(css)) - definitions - writers)
        if missing:
            errors.append(f"{name} reads undefined custom properties: {', '.join(missing)}")
    return errors
