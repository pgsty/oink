"""Transformation base types shared by every migration module."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
import re

from .scanner import Document, LIST_MARKER, QUOTED_LIST_REASON, is_block_start


LIST_ITEM = re.compile(r"^(?P<indent>[ \t]*)(?P<bullet>[-*+])[ \t]+(?P<text>\S.*)$")


@dataclass
class MarkedList:
    """Inclusive source span, fence indentation and (relative depth, text) rows."""

    start: int
    marker: int
    indent: str
    rows: list[tuple[int, str]]


@dataclass
class _ListLevel:
    first: int  # index of the first row of this list
    bullet: str
    content_column: int  # where children of the current item may start


@dataclass
class Finding:
    """One thing a transformation refused to rewrite (or wants a human to see)."""

    path: str
    line: int  # 1-based
    kind: str  # transformation key
    reason: str
    source: str = ""


@dataclass
class Result:
    text: str
    counts: Counter = field(default_factory=Counter)  # e.g. {"alert": 3, "alert.title": 1}
    findings: list[Finding] = field(default_factory=list)
    changed: bool = False


class Transformation:
    """Rewrite one family of legacy forms in one file.

    ``run`` returns a Result; ``find`` (used by ``report``) is ``run`` without
    the rewrite, i.e. counts + findings only. Subclasses implement ``_apply``.
    """

    key = "base"
    description = ""
    residual_patterns: tuple[str, ...] = ()  # regexes marking leftovers for `check`

    def run(self, path: str, text: str) -> Result:
        result = Result(text=text)
        for _ in range(64):  # innermost-first families iterate until stable
            before = result.text
            result.findings = []  # only the final (stable) pass keeps line-accurate findings
            doc = Document.parse(result.text)
            self._apply(path, doc, result)
            if result.text == before:
                break
        result.changed = result.text != text
        return result

    def find(self, path: str, text: str) -> Result:
        result = self.run(path, text)
        return Result(text=text, counts=result.counts, findings=result.findings, changed=False)

    # subclasses override
    def _apply(self, path: str, doc: Document, result: Result) -> None:  # pragma: no cover - abstract
        raise NotImplementedError

    # helpers -----------------------------------------------------------------
    @staticmethod
    def note(result: Result, path: str, line: int, kind: str, reason: str, source: str = "") -> None:
        finding = Finding(path, line + 1, kind, reason, source[:200])
        for existing in result.findings:
            if (existing.path, existing.line, existing.kind, existing.reason) == (finding.path, finding.line, finding.kind, finding.reason):
                return
        result.findings.append(finding)

    def marked_lists(
        self, path: str, doc: Document, result: Result,
    ) -> Iterator[MarkedList]:
        """Visit markers bottom-up so replacing a list preserves earlier source offsets."""
        marker_text = "{." + self.key + "}"
        for marker in reversed(range(doc.front_matter_end, len(doc.lines))):
            match = LIST_MARKER.fullmatch(doc.lines[marker])
            if not match or match["name"] != self.key or marker in doc.list_literal_blocks:
                continue
            if match["quote"]:
                self.note(result, path, marker, self.key, QUOTED_LIST_REASON, doc.lines[marker])
                continue
            block = _marked_list(doc, marker)
            if isinstance(block, MarkedList):
                yield block
            else:
                self.note(result, path, marker, self.key, f"{marker_text} {block}", doc.lines[marker])

    def replace_marked_list(self, doc: Document, block: MarkedList, lines: list[str]) -> None:
        self.replace_lines(doc, block.start, block.marker, lines)
        # A blank around an indented fence can make its enclosing list loose.
        if not block.indent:
            ensure_blank_around(doc, block.start, block.start + len(lines) - 1)

    @staticmethod
    def replace_lines(doc: Document, start: int, end: int, new_lines: list[str]) -> None:
        """Replace lines[start:end+1] with new_lines (in place on doc.lines)."""

        doc.lines[start : end + 1] = new_lines
        doc.rescan()


def _marked_list(doc: Document, marker: int) -> MarkedList | str:
    """Recognize single-line bullet items; inspect blanks but never rewrite a loose list."""
    matches = []
    line = marker - 1
    while line >= doc.front_matter_end and line not in doc.list_literal_blocks:
        match = LIST_ITEM.match(doc.lines[line])
        if match:
            matches.append((line, match))
        elif doc.lines[line].strip() or not matches:
            break
        line -= 1
    if not matches:
        return "marker without a list above it"
    matches.reverse()
    if _list_before_gap(doc, line, nested=bool(matches[0][1]["indent"])):
        return "list may continue an earlier item or multi-line child block"

    # A bullet before the current item's content column starts a sibling.
    # At that level a different bullet starts a separate list.
    levels: list[_ListLevel] = []
    rows = []
    for index, (_, match) in enumerate(matches):
        content = match.start("text")
        if "\t" in match.string[:content]:
            return "list uses tabs for bullet indentation or padding"
        indent = len(match["indent"])
        if re.fullmatch(r"([-*])(?:[ \t]*\1){2,}", match.string.strip()):
            return "list boundary may be a thematic break"
        if re.match(r"(?:[-*+]|[0-9]{1,9}[.)])(?:[ \t]|$)", match["text"]):
            return "list item starts another list on the same line"
        sibling = None
        while levels and indent < levels[-1].content_column:
            sibling = levels.pop()
        parent_column = levels[-1].content_column if levels else 0
        if indent >= parent_column + 4 or content - indent > 5:
            return "list may contain indented code"
        first = sibling.first if sibling and sibling.bullet == match["bullet"] else index
        levels.append(_ListLevel(first, match["bullet"], content))
        rows.append((len(levels) - 1, match["text"]))

    marker_prefix = doc.indent_of(marker)
    if "\t" in marker_prefix:
        return "marker indentation contains a tab"
    marker_indent = len(marker_prefix)
    depth = sum(level.content_column <= marker_indent for level in levels)
    parent_column = levels[depth - 1].content_column if depth else 0
    if depth == len(levels) or marker_indent >= parent_column + 4:
        return "marker indentation has no matching list"
    first = levels[depth].first
    start, root = matches[first]
    # Only blanks outside the selected source span are safe to skip.
    if marker - start != len(rows) - first:
        return "list contains a blank or continuation line"
    return MarkedList(start, marker, root["indent"],
                      [(level - depth, text) for level, text in rows[first:]])


def _list_before_gap(doc: Document, line: int, *, nested: bool) -> bool:
    """Could the rows below this gap be the tail of a loose or continued list?"""
    while line >= doc.front_matter_end:
        line = doc.list_literal_blocks.get(line, line)
        text = doc.lines[line]
        if LIST_ITEM.match(text) or text.strip() in {"-", "*", "+"}:
            return True
        if nested and re.match(r"^[ \t]*[0-9]{1,9}[.)](?:[ \t]|$)", text):
            return True  # an indented bullet could belong to this ordered item
        if text.strip() and not doc.indent_of(line):
            # A pipe or inline HTML can start a lazy continuation. Stop only
            # at a fresh paragraph or an identifiable top-level block.
            if line == doc.front_matter_end or not doc.lines[line - 1].strip():
                return False
            if line in doc.list_literal_blocks or (text.startswith(("#", ">")) and is_block_start(text)):
                return False
            if re.fullmatch(r"\{[.#][\w-]+\}[ \t]*", text):
                return False
        line -= 1
    return False


def slugify(value: str) -> str:
    """Slug for tab values / groups: ``^[a-z0-9][a-z0-9_-]*$`` or empty."""

    slug = value.strip().lower()
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"[^a-z0-9_-]", "", slug)
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", slug or ""):
        return ""
    return slug


def quote_attr_value(value: str) -> str:
    """Goldmark/Hugo fence attribute value: bare booleans and integers, quoted otherwise."""

    if value in ("true", "false") or re.fullmatch(r"-?[0-9]+", value):
        return value
    return '"' + value.replace('"', "'") + '"'


def dedent_lines(lines: list[str], indent: str) -> list[str]:
    """Strip ``indent`` from lines that carry it; leave less-indented lines alone."""

    result = []
    for line in lines:
        if indent and line.startswith(indent):
            result.append(line[len(indent) :])
        elif indent and line.strip() and len(line) - len(line.lstrip(" \t")) < len(indent):
            result.append(line.lstrip(" \t"))
        else:
            result.append(line)
    return result


QUOTE_PREFIX_RE = re.compile(r"^(?:[ \t]*>)*[ \t]*")


def strip_prefix(line: str, prefix: str) -> str:
    """Remove ``prefix`` (indentation and/or ``>`` markers) from ``line``.

    Exact prefix first; otherwise the same number of ``>`` markers (blank
    quote lines are written ``>`` without the trailing space); otherwise the
    leading whitespace only.
    """

    if not prefix:
        return line
    if line.startswith(prefix):
        return line[len(prefix) :]
    quotes = prefix.count(">")
    if quotes:
        match = re.match(r"^(?:[ \t]*>){%d}[ \t]?" % quotes, line)
        if match:
            return line[match.end() :]
        return line.lstrip(" \t")
    if line.strip() and len(line) - len(line.lstrip(" \t")) < len(prefix):
        return line.lstrip(" \t")
    return line


def reindent_lines(lines: list[str], indent: str) -> list[str]:
    return [(indent + line) if line.strip() else "" for line in lines]


def strip_blank_edges(lines: list[str]) -> list[str]:
    start, end = 0, len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return lines[start:end]


def ensure_blank_around(doc: Document, start: int, end: int) -> tuple[int, int]:
    """Guarantee blank separation before/after the block lines[start:end+1].

    Adds a blank line after when the next line would otherwise be swallowed as
    lazy continuation / adjacent block, and before when the previous line is a
    paragraph at the same or deeper indentation. Returns the (start, end)
    indices after insertion.
    """

    lines = doc.lines
    quote_block = lines[start].lstrip().startswith(">") if start < len(lines) else False
    if end + 1 < len(lines) and lines[end + 1].strip():
        nxt = lines[end + 1].lstrip()
        if not is_block_start(lines[end + 1]) or (quote_block and nxt.startswith(">")):
            lines.insert(end + 1, "")
    if start > 0 and lines[start - 1].strip():
        prev = lines[start - 1]
        prev_indent = len(prev) - len(prev.lstrip(" \t"))
        cur_indent = len(lines[start]) - len(lines[start].lstrip(" \t"))
        merges = quote_block and prev.lstrip().startswith(">")
        if (prev_indent >= cur_indent and not is_block_start(prev)) or merges:
            lines.insert(start, "")
            start += 1
            end += 1
    doc.rescan()
    return start, end
