"""Discover site content and evaluate Markdown transformations without writing it."""

from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import re

from .base import Finding, Result
from .scanner import Document
from .transforms import load

CONTENT_SUFFIXES = (".md", ".markdown")
SKIP_DIRS = {"node_modules", "public", "resources", ".git", "tmp", ".cache"}
EXTRA_RESIDUAL = (
    r"\{\{[<%]\s*_param\b",
    r"\{\{[<%]\s*iframe\b",
    r"\{\{[<%]\s*conditional-text\b",
    r"\{\{[<%]\s*blocks/",
    r"\{\{[<%]\s*(?:td/site-build-info/)?netlify\b",
)


def content_dir(site: Path) -> str:
    """Hugo ``contentDir`` from hugo.yaml / hugo.toml (default ``content``)."""

    for name in ("hugo.yaml", "hugo.yml", "config.yaml", "config.yml"):
        cfg = site / name
        if cfg.is_file():
            match = re.search(r"^contentDir:\s*['\"]?([^'\"#\n]+)", cfg.read_text(encoding="utf-8", errors="ignore"), re.M)
            if match:
                return match.group(1).strip()
    for name in ("hugo.toml", "config.toml"):
        cfg = site / name
        if cfg.is_file():
            match = re.search(r"^contentDir\s*=\s*['\"]([^'\"]+)", cfg.read_text(encoding="utf-8", errors="ignore"), re.M)
            if match:
                return match.group(1).strip()
    return "content"


def content_files(site: Path, paths: list[str] | None = None) -> list[Path]:
    roots = [site / p for p in paths] if paths else [site / content_dir(site)]
    files: list[Path] = []
    for root in roots:
        if root.is_file():
            files.append(root)
            continue
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                if name.endswith(CONTENT_SUFFIXES):
                    files.append(Path(dirpath) / name)
    return sorted(files)


def validate_scan_targets(site: Path, paths: list[str] | None = None) -> list[str]:
    """Return fail-closed target errors before a report/check/migration run."""

    if not site.is_dir():
        return [f"site directory not found: {site}"]
    roots = [site / p for p in paths] if paths else [site / content_dir(site)]
    errors: list[str] = []
    for root in roots:
        resolved = root.resolve()
        try:
            resolved.relative_to(site)
        except ValueError:
            errors.append(f"scan target is outside the site: {root}")
            continue
        if not resolved.exists():
            errors.append(f"scan target not found: {root}")
    if not errors and not content_files(site, paths):
        errors.append(f"no Markdown content files found under {', '.join(str(root) for root in roots)}")
    return errors


def read_text(path: Path) -> str | None:
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


class FileOutcome:
    def __init__(self, path: Path, rel: str):
        self.path = path
        self.rel = rel
        self.original = ""
        self.final = ""
        self.counts: Counter = Counter()
        self.findings: list[Finding] = []
        self.changed = False
        self.idempotent = True
        self.error = ""


def migrate_text(rel: str, text: str, classes: list[type]) -> tuple[str, Counter, list[Finding]]:
    counts: Counter = Counter()
    findings: list[Finding] = []
    current = text
    for cls in classes:
        result: Result = cls().run(rel, current)
        current = result.text
        counts.update(result.counts)
        findings.extend(result.findings)
    return current, counts, findings


def process_site(site: Path, only: list[str] | None, paths: list[str] | None = None) -> list[FileOutcome]:
    classes = load(only)
    outcomes: list[FileOutcome] = []
    for path in content_files(site, paths):
        rel = str(path.relative_to(site))
        outcome = FileOutcome(path, rel)
        try:
            text = read_text(path)
        except OSError as exc:
            outcome.error = f"{type(exc).__name__}: {exc}"
            outcomes.append(outcome)
            continue
        if text is None:
            outcome.error = "not utf-8"
            outcomes.append(outcome)
            continue
        outcome.original = text
        try:
            final, counts, findings = migrate_text(rel, text, classes)
        except Exception as exc:  # defensive: one bad file must not stop the run
            outcome.error = f"{type(exc).__name__}: {exc}"
            outcomes.append(outcome)
            continue
        outcome.final = final
        outcome.counts = counts
        outcome.findings = findings
        outcome.changed = final != text
        if outcome.changed:
            second, _, _ = migrate_text(rel, final, classes)
            outcome.idempotent = second == final
        outcomes.append(outcome)
    return outcomes


def residual_findings(rel: str, text: str) -> list[Finding]:
    """Legacy syntax still present in ``text`` (outside fences)."""

    doc = Document.parse(text)
    findings: list[Finding] = []
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for cls in load():
        for pattern in cls.residual_patterns:
            patterns.append((cls.key, re.compile(pattern)))
    for pattern in EXTRA_RESIDUAL:
        patterns.append(("removed", re.compile(pattern)))
    for index in range(doc.front_matter_end, len(doc.lines)):
        if doc.in_fence[index]:
            continue
        line = doc.lines[index]
        for key, pattern in patterns:
            if pattern.search(line):
                findings.append(Finding(rel, index + 1, key, f"residual: {pattern.pattern}", line.strip()[:160]))
    for cls in load():
        hook = getattr(cls, "residual_findings", None)
        if hook is None:
            continue
        for line, reason, source in hook(cls(), doc):
            findings.append(Finding(rel, line + 1, cls.key, f"residual: {reason}", source[:160]))
    return findings
