"""Line-oriented Markdown scanner: front matter, fences, shortcode tags.

The scanner never interprets Markdown beyond what the migrations need:

* front matter (``---`` / ``+++`` / JSON) is left untouched;
* fenced code (backtick or tilde, length >= 3, any indentation, inside list
  items included) is tracked so text inside a fence is never rewritten;
* shortcode tags (``{{< … >}}`` / ``{{% … %}}``) are parsed with their ordered
  parameters and matched to their closing tags with a per-name stack.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
import json
import re
from typing import Iterator


FENCE_OPEN_RE = re.compile(
    r"^(?P<indent>(?:[ \t]*(?:>|[-+*][ \t]+|\d{1,9}[.)][ \t]+))*[ \t]*)"
    r"(?P<fence>`{3,}|~{3,})(?P<info>.*)$"
)
FRONT_MATTER_DELIMS = ("---", "+++")
LIST_MARKER = re.compile(r"^[ \t]*(?P<quote>(?:>[ \t]*)*)\{\.(?P<name>gallery|filetree)\}[ \t]*$")
QUOTED_LIST_REASON = "quoted list marker requires manual migration"

# Goldmark HTML block tags consume through the next blank line. Verbatim tags
# and comments have explicit terminators and may contain blank lines.
HTML_BLOCK_TAGS = frozenset("""
    address article aside base basefont blockquote body caption center col colgroup dd details
    dialog dir div dl dt fieldset figcaption figure footer form frame frameset h1 h2 h3 h4 h5 h6
    head header hr html iframe legend li link main menu menuitem meta nav noframes ol optgroup
    option p param search section summary table tbody td tfoot th thead title tr track ul
""".split())


def html_block_end(lines: list[str], start: int, *, after_break: bool) -> int:
    """Exclusive end of a raw HTML block, or start if this line opens none."""
    # A list item's content starts after its bullet. When the item ends, its
    # raw block ends too, even when there is no closing tag.
    opening = re.match(r"^((?:[ \t]*>[ \t]?)*)( *)(?:(?:[-+*]|\d{1,9}[.)]) +)*(?=<)", lines[start])
    if not opening:
        return start
    text = lines[start][opening.end():].rstrip()
    quote_prefix, spaces = opening.groups()
    width = opening.end() - len(quote_prefix)
    list_item = width > len(spaces)
    indent = width if list_item or width >= 4 else 0
    quote = re.compile(r"^(?:[ \t]*>[ \t]?){" + str(quote_prefix.count(">")) + "}") if quote_prefix else None
    tag = re.match(r"</?([a-zA-Z][a-zA-Z0-9-]*)(?=[\s>/]|$)", text)
    name = tag[1].lower() if tag else ""
    if text.startswith("<!--"):
        closer = "-->"
    elif text.startswith("<![CDATA["):
        closer = "]]>"
    elif text.startswith("<?"):
        closer = "?>"
    elif re.match(r"<![A-Z]", text):
        closer = ">"
    elif not text.startswith("</") and name in {"pre", "script", "style", "textarea"}:
        closer = f"</{name}>"
    else:
        standalone = tag and (after_break or list_item) and re.fullmatch(r"</?[\w-]+(?:\s+[^<>]*)?/?>", text)
        if name not in HTML_BLOCK_TAGS and not standalone:
            return start
        closer = ""
    for end in range(start, len(lines)):
        line = lines[end]
        if quote:
            prefix = quote.match(line)
            if not prefix:
                return end
            line = line[prefix.end():]
        if end > start and line.strip() and len(line) - len(line.lstrip(" ")) < indent:
            return end
        if closer:
            if closer in line.lower():
                return end + 1
        elif not line.strip():
            return end
    return len(lines)


# Leaf shortcodes that never have a closing tag even without a trailing `/`.
LEAF_SHORTCODES = frozenset(
    {
        "filetree/file",
        "gallery/image",
        "readfile",
        "include",
        "param",
        "_param",
        "badge",
        "kbd",
        "book-toc",
        "book-figures",
        "book-tables",
        "book-equations",
        "book-examples",
        "iframe",
        "contributors",
        "asciinema",
        "download",
        "release-card",
        "release-assets",
        "netlify",
        "td/site-build-info/netlify",
        "field-ref",
    }
)


class ScanError(ValueError):
    """Raised for malformed input the scanner refuses to guess about."""


@dataclass
class Param:
    name: str | None  # None for positional parameters
    value: str
    raw: str  # original token text


@dataclass
class Tag:
    """One shortcode tag occurrence."""

    delim: str  # '<' or '%'
    name: str
    closing: bool
    self_closing: bool
    params: list[Param]
    line: int  # 0-based line index
    start: int  # column of '{{'
    end: int  # column after '}}'
    raw: str

    def get(self, name: str, default: str | None = None) -> str | None:
        for param in self.params:
            if param.name == name:
                return param.value
        return default

    def has(self, name: str) -> bool:
        return any(param.name == name for param in self.params)

    def positional(self) -> list[str]:
        return [param.value for param in self.params if param.name is None]

    def is_named(self) -> bool:
        return any(param.name is not None for param in self.params)


def parse_params(text: str) -> list[Param]:
    """Parse the parameter section of a shortcode tag preserving order.

    Accepts ``name=value`` and positional values; values may be double-quoted
    (backslash escapes), single-quoted, backtick raw strings, or bare tokens.
    """

    params: list[Param] = []
    pos = 0
    length = len(text)
    while pos < length:
        char = text[pos]
        if char.isspace():
            pos += 1
            continue
        start = pos
        name: str | None = None
        match = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*\s*=").match(text, pos)
        if match:
            name = match.group(0)[:-1].strip()
            pos = match.end()
            while pos < length and text[pos].isspace():
                pos += 1
        if pos >= length:
            if name is not None:
                params.append(Param(name, "", text[start:pos]))
            break
        quote = text[pos]
        if quote == '"':
            value_chars: list[str] = []
            pos += 1
            while pos < length and text[pos] != '"':
                if text[pos] == "\\" and pos + 1 < length:
                    nxt = text[pos + 1]
                    if nxt in '"\\':
                        value_chars.append(nxt)
                    elif nxt == "n":
                        value_chars.append("\n")
                    elif nxt == "t":
                        value_chars.append("\t")
                    else:
                        value_chars.append("\\" + nxt)
                    pos += 2
                    continue
                value_chars.append(text[pos])
                pos += 1
            if pos >= length:
                raise ScanError("unterminated double-quoted parameter")
            pos += 1
            value = "".join(value_chars)
        elif quote == "'":
            end = text.find("'", pos + 1)
            if end == -1:
                raise ScanError("unterminated single-quoted parameter")
            value = text[pos + 1 : end]
            pos = end + 1
        elif quote == "`":
            end = text.find("`", pos + 1)
            if end == -1:
                raise ScanError("unterminated raw parameter")
            value = text[pos + 1 : end]
            pos = end + 1
        else:
            end = pos
            while end < length and not text[end].isspace():
                end += 1
            value = text[pos:end]
            pos = end
        params.append(Param(name, value, text[start:pos]))
    return params


def quote(value: str) -> str:
    """Hugo-compatible double-quoted string with deterministic escaping."""

    return json.dumps(value, ensure_ascii=False)


def render_tag(delim: str, name: str, params: list[tuple[str, str]], *, closing: bool = False, self_closing: bool = False) -> str:
    close_delim = ">" if delim == "<" else "%"
    if closing:
        return "{{" + delim + " /" + name + " " + close_delim + "}}"
    rendered = " ".join(f"{key}={quote(value)}" if not _is_bare_literal(value) else f"{key}={value}" for key, value in params)
    body = name + ((" " + rendered) if rendered else "")
    suffix = " /" if self_closing else " "
    return "{{" + delim + " " + body + suffix + close_delim + "}}"


def _is_bare_literal(value: str) -> bool:
    return value in ("true", "false") or bool(re.fullmatch(r"-?[0-9]+", value))


def find_tag(text: str, pos: int) -> tuple[int, int, str] | None:
    """Locate the next shortcode tag at/after ``pos``.

    Returns ``(start, end, delim)`` where ``end`` is the index after ``}}``.
    Quotes inside the tag are honoured so ``>`` in a quoted value does not end
    the tag.
    """

    while True:
        start = text.find("{{", pos)
        if start == -1:
            return None
        if start + 2 >= len(text) or text[start + 2] not in "<%":
            pos = start + 2
            continue
        delim = text[start + 2]
        close_delim = ">" if delim == "<" else "%"
        index = start + 3
        length = len(text)
        while index < length:
            char = text[index]
            if char == '"':
                index += 1
                while index < length and text[index] != '"':
                    index += 2 if text[index] == "\\" else 1
                index += 1
                continue
            if char == "'":
                index = text.find("'", index + 1)
                if index == -1:
                    return None
                index += 1
                continue
            if char == "`":
                index = text.find("`", index + 1)
                if index == -1:
                    return None
                index += 1
                continue
            if char == close_delim and text.startswith("}}", index + 1):
                return start, index + 3, delim
            if char == "\n":
                break  # tags do not span lines in this corpus
            index += 1
        pos = start + 2


TAG_HEAD_RE = re.compile(r"\{\{([<%])\s*(/?)\s*([A-Za-z_][A-Za-z0-9_./-]*)")


def parse_tag_text(raw: str, line: int, start: int, end: int) -> Tag | None:
    match = TAG_HEAD_RE.match(raw)
    if not match:
        return None
    delim, closing, name = match.groups()
    inner = raw[match.end() : -3]
    self_closing = False
    stripped = inner.rstrip()
    if stripped.endswith("/"):
        self_closing = True
        stripped = stripped[:-1]
    params = parse_params(stripped) if not closing else []
    return Tag(delim, name, bool(closing), self_closing, params, line, start, end, raw)


@dataclass
class Fence:
    start: int  # line index of the opening fence
    end: int  # line index of the closing fence (== start when unterminated at EOF -> len-1)
    indent: str
    marker: str
    info: str


@dataclass
class Document:
    """A Markdown source split into lines with fence and front-matter maps."""

    text: str
    lines: list[str] = field(default_factory=list)
    newline: str = "\n"
    trailing_newline: bool = True
    front_matter_end: int = 0  # first content line index
    fences: list[Fence] = field(default_factory=list)
    in_fence: list[bool] = field(default_factory=list)  # per line, True for fence body AND fence markers

    @classmethod
    def parse(cls, text: str) -> "Document":
        newline = "\r\n" if "\r\n" in text else "\n"
        normalised = text.replace("\r\n", "\n")
        trailing = normalised.endswith("\n")
        lines = normalised.split("\n")
        if trailing:
            lines = lines[:-1]
        doc = cls(text=text, lines=lines, newline=newline, trailing_newline=trailing)
        doc._scan()
        return doc

    # -- scanning ---------------------------------------------------------
    def _scan(self) -> None:
        self.front_matter_end = self._front_matter_end()
        self.fences = []
        self.in_fence = [False] * len(self.lines)
        index = self.front_matter_end
        while index < len(self.lines):
            fence = self._opening_fence(index)
            if fence is None:
                index += 1
                continue
            self.fences.append(fence)
            for pos in range(index, fence.end + 1):
                self.in_fence[pos] = True
            index = fence.end + 1

    def _opening_fence(self, start: int) -> Fence | None:
        match = FENCE_OPEN_RE.match(self.lines[start])
        if not match or (match["fence"][0] == "`" and "`" in match["info"]):
            return None
        marker, indent = match["fence"], match["indent"]
        # Extra quote prefixes inside a fence are literal code.
        closer = re.compile(r"^(?:[ \t]*>){" + str(indent.count(">")) + r"}[ \t]*"
                            + re.escape(marker[0]) + "{" + str(len(marker)) + ",}[ \t]*$")
        end = start + 1
        while end < len(self.lines) and not closer.match(self.lines[end]):
            end += 1
        return Fence(start, min(end, len(self.lines) - 1), indent, marker, match["info"].strip())

    def _front_matter_end(self) -> int:
        if not self.lines:
            return 0
        first = self.lines[0].strip()
        if first in FRONT_MATTER_DELIMS:
            for index in range(1, len(self.lines)):
                if self.lines[index].strip() == first:
                    return index + 1
            return 0
        if first == "{" or re.match(r'^\{\s*"', first):
            source = "\n".join(self.lines)
            try:
                value, end = json.JSONDecoder().raw_decode(source)
            except json.JSONDecodeError as exc:
                raise ScanError(f"invalid JSON front matter: {exc}") from exc
            if not isinstance(value, dict):
                raise ScanError("JSON front matter must be an object")
            return source[:end].count("\n") + 1
        return 0

    # -- helpers ----------------------------------------------------------
    @cached_property
    def list_literal_blocks(self) -> dict[int, int]:
        """Map literal Markdown rows to their opener. Hugo shortcodes have separate rules."""
        blocks = {}
        index = self.front_matter_end
        while index < len(self.lines):
            previous = self.lines[index - 1] if index > self.front_matter_end else ""
            after_break = (not previous.strip() or index - 1 in blocks
                           or bool(re.match(r"^ {0,3}#{1,6}(?:\s|$)", previous)))
            end = html_block_end(self.lines, index, after_break=after_break)
            if end == index:
                fence = self._opening_fence(index)
                if not fence:
                    index += 1
                    continue
                end = fence.end + 1
            for line in range(index, end):
                blocks[line] = index
            index = end
        return blocks

    def rescan(self) -> None:
        """Rebuild the fence/front-matter maps after ``lines`` was mutated."""
        self.__dict__.pop("list_literal_blocks", None)

        self._scan()

    def render(self) -> str:
        result = self.newline.join(self.lines)
        if self.trailing_newline:
            result += self.newline
        return result

    def fence_at(self, line: int) -> Fence | None:
        for fence in self.fences:
            if fence.start <= line <= fence.end:
                return fence
        return None

    def iter_tags(self, names: set[str] | None = None) -> Iterator[Tag]:
        """Yield shortcode tags outside fences and front matter, in order."""

        for index in range(self.front_matter_end, len(self.lines)):
            if self.in_fence[index]:
                continue
            line = self.lines[index]
            pos = 0
            while True:
                found = find_tag(line, pos)
                if not found:
                    break
                start, end, _ = found
                tag = parse_tag_text(line[start:end], index, start, end)
                pos = end
                if tag is None:
                    continue
                if names is None or tag.name in names:
                    yield tag

    def find_close(self, open_tag: Tag) -> Tag | None:
        """Find the closing tag matching ``open_tag`` (same name, nesting-aware)."""

        depth = 0
        for tag in self.iter_tags({open_tag.name}):
            if (tag.line, tag.start) <= (open_tag.line, open_tag.start):
                continue
            if tag.closing:
                if depth == 0:
                    return tag
                depth -= 1
            elif not tag.self_closing and tag.name not in LEAF_SHORTCODES:
                depth += 1
        return None

    def tag_alone(self, tag: Tag) -> bool:
        """True when the tag is the only content on its line (whitespace aside)."""

        line = self.lines[tag.line]
        return not line[: tag.start].strip() and not line[tag.end :].strip()

    def indent_of(self, line: int) -> str:
        text = self.lines[line]
        return text[: len(text) - len(text.lstrip(" \t"))]


def is_block_start(line: str) -> bool:
    """Lines that start a Markdown block (never lazy continuation of a quote)."""

    stripped = line.lstrip()
    if not stripped:
        return True
    return bool(re.match(r"([-*+]\s|\d+[.)]\s|#{1,6}\s|```|~~~|>|\{\{|<[A-Za-z/!]|\||\{[.#a-zA-Z])", stripped))
