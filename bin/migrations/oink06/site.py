"""Discover site content and evaluate Markdown transformations without writing it."""

from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .base import Finding, Result
from .scanner import Document, LIST_MARKER, QUOTED_LIST_REASON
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


def project_content_mounts(site: Path) -> set[Path]:
    """Ask Hugo about extra project-owned content sources without loading theme modules."""
    configs = (site / (name + suffix) for name in ("hugo", "config")
               for suffix in (".toml", ".yaml", ".yml", ".json"))
    config = next((path for path in configs if path.is_file()), None)
    if config is None and not (site / "config").is_dir():
        return set()
    with tempfile.TemporaryDirectory() as temp:
        overlay = Path(temp) / "project-only.json"
        overlay.write_text('{"theme":[],"module":{"imports":[],"workspace":"off"}}')
        inputs = f"{config},{overlay}" if config else str(overlay)
        env = dict(os.environ, GOWORK="off", HUGO_MODULE_WORKSPACE="off", GOPROXY="off", GONOPROXY="none")
        env.pop("HUGO_MODULE_REPLACEMENTS", None)
        proc = subprocess.run(
            ["hugo", "config", "mounts", "--source", str(site), "--config", inputs,
             "--cacheDir", temp, "--noBuildLock"],
            env=env, capture_output=True, text=True, timeout=30,
        )
        if proc.returncode:
            raise ValueError(proc.stderr.strip() or f"Hugo exited with status {proc.returncode}")
    project, _ = json.JSONDecoder().raw_decode(proc.stdout.lstrip())
    if Path(project["dir"]).resolve() != site:
        raise ValueError("Hugo returned mounts for a different project")
    return {(site / mount["source"]).resolve() for mount in project["mounts"]
            if mount["target"].split("/", 1)[0] == "content"}


def scan_files(site: Path, paths: list[str] | None = None) -> tuple[list[Path], list[str]]:
    """Select each Markdown source once and report target errors before writing."""
    if not site.is_dir():
        return [], [f"site directory not found: {site}"]
    content = site / content_dir(site)
    content_root = content.resolve()
    if not content_root.is_relative_to(site):
        return [], [f"scan target is outside the site: {content}"]
    roots = [site / p for p in paths] if paths else [content]
    allowed = {content_root}
    extra = (root.resolve() for root in roots) if paths else ()
    if any(path.is_relative_to(site) and not path.is_relative_to(content_root) for path in extra):
        try:
            allowed.update(project_content_mounts(site))
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
            return [], [f"cannot verify content mounts with Hugo for {site}: {exc}"]
    files: set[Path] = set()
    errors = []
    for root in roots:
        resolved = root.resolve()
        if not root.is_relative_to(site) or not resolved.is_relative_to(site):
            errors.append(f"scan target is outside the site: {root}")
        elif not any(resolved.is_relative_to(directory) for directory in allowed):
            errors.append(f"scan target is outside the content directory or a project content mount: {root}")
        elif root.is_dir():
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
                files.update(Path(dirpath) / name for name in filenames if name.endswith(CONTENT_SUFFIXES))
        elif not root.is_file():
            errors.append(f"scan target not found: {root}")
        elif not root.name.endswith(CONTENT_SUFFIXES):
            errors.append(f"scan target is not a Markdown file: {root}")
        else:
            files.add(root)
    # An atomic rewrite replaces the directory entry, including a final symlink.
    # Resolve its parent to identify aliases without changing which entry is written.
    selected = {}
    for path in sorted(files):
        entry = path.parent.resolve() / path.name
        resolved = entry.resolve()
        if not entry.is_relative_to(site) or not resolved.is_relative_to(site):
            errors.append(f"scan target is outside the site: {path}")
        elif not (any(entry.is_relative_to(directory) for directory in allowed)
                  and any(resolved.is_relative_to(directory) for directory in allowed)):
            errors.append(f"scan target is outside the content directory or a project content mount: {path}")
        else:
            selected.setdefault(entry, path)
    if not errors and not selected:
        errors.append(f"no Markdown content files found under {', '.join(str(root) for root in roots)}")
    return list(selected.values()), errors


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


def process_site(site: Path, only: list[str] | None, files: list[Path]) -> list[FileOutcome]:
    classes = load(only)
    outcomes: list[FileOutcome] = []
    for path in files:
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
        line = doc.lines[index]
        marker = LIST_MARKER.fullmatch(line)
        if marker:
            if index in doc.list_literal_blocks:
                continue
            if marker["quote"]:
                findings.append(Finding(rel, index + 1, marker["name"], QUOTED_LIST_REASON, line.strip()))
                continue
        elif doc.in_fence[index]:
            continue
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
