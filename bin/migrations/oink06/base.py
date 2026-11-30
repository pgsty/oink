"""Transformation base types shared by every migration module."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
import re

from .scanner import Document, is_block_start


LIST_ITEM = re.compile(r"^(?P<indent>[ \t]*)(?P<bullet>[-*+])[ \t]+(?P<text>\S.*)$")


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
    ) -> Iterator[tuple[int, list[tuple[str, str]]]]:
        """Yield list markers and their rows from the bottom so callers can edit in place."""
        marker_text = "{." + self.key + "}"
        markers = [i for i in range(doc.front_matter_end, len(doc.lines))
                   if not doc.in_fence[i] and doc.lines[i].strip(" \t") == marker_text]
        for marker in reversed(markers):
            marker_indent = len(doc.indent_of(marker).expandtabs(4))
            matches = []
            before = marker - 1
            while before >= doc.front_matter_end and not doc.in_fence[before]:
                match = LIST_ITEM.match(doc.lines[before])
                if not match:
                    break
                matches.append(match)
                before -= 1
            if not matches:
                self.note(result, path, marker, self.key, f"{marker_text} marker without a list above it", doc.lines[marker])
                continue

            matches.reverse()
            if len(matches[0]["indent"].expandtabs(4)) >= 4:
                reason = "list may be indented code"
            elif _list_before_gap(doc, before):
                reason = "list contains a blank, continuation, or multi-line child block"
            else:
                items = _marked_list_items(matches, marker_indent)
                if not items:
                    reason = "list or marker indentation is ambiguous"
                elif len({m["bullet"] for m in items
                          if m["indent"].expandtabs(4) == items[0]["indent"].expandtabs(4)}) > 1:
                    reason = "adjacent lists use different bullet markers"
                else:
                    yield marker, [(m["indent"].expandtabs(4), m["text"]) for m in items]
                    continue
            self.note(result, path, marker, self.key, f"{marker_text} {reason}", doc.lines[marker])

    @staticmethod
    def replace_lines(doc: Document, start: int, end: int, new_lines: list[str]) -> None:
        """Replace lines[start:end+1] with new_lines (in place on doc.lines)."""

        doc.lines[start : end + 1] = new_lines
        doc.rescan()


def _marked_list_items(matches: list[re.Match[str]], marker_indent: int) -> list[re.Match[str]]:
    """Select the list at the marker's indentation, leaving its ancestors in place."""
    start = 0
    previous_indent = previous_content = 0
    for index, match in enumerate(matches):
        indent = len(match["indent"].expandtabs(4))
        content = len(match.string[:match.start("text")].expandtabs(4))
        # A nested bullet must reach the parent's content column. Four extra
        # spaces there (or after the bullet's padding) can introduce code.
        if content - indent > 5 or (index and indent > previous_indent
                                    and not previous_content <= indent < previous_content + 4):
            return []
        if indent < marker_indent:
            start = index + 1
        previous_indent, previous_content = indent, content
    items = matches[start:]
    if start and items and len(items[0]["indent"].expandtabs(4)) != marker_indent:
        return []
    return items


def _list_before_gap(doc: Document, line: int) -> bool:
    """Could the rows below this gap be the tail of a loose or continued list?"""
    while line >= doc.front_matter_end:
        if doc.in_fence[line]:
            line = doc.fence_at(line).start
        text = doc.lines[line]
        if LIST_ITEM.match(text) or text.strip() in {"-", "*", "+"}:
            return True
        if text.strip() and not doc.indent_of(line):
            # A pipe or inline HTML can start a lazy continuation. Stop only
            # at a fresh paragraph or an identifiable top-level block.
            if line == doc.front_matter_end or not doc.lines[line - 1].strip():
                return False
            if doc.in_fence[line] or (text.startswith(("#", ">")) and is_block_start(text)):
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
