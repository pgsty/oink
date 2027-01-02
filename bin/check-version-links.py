#!/usr/bin/env python3
"""Check site links and native version isolation. By default build the
three-version fixture and small single-version sites that hold one hazard
each: addresses that two pages claim, languages that publish different
editions, and Markdown published under a path of its own.

For an existing build pass --public DIR --version v4.1 [--version v3.2]
and its --base-url (including any deployment subpath). For a multihost build
select one language's publish directory and base URL at a time. A role can
also be selected explicitly with --version editor/v4.1.
"""

from __future__ import annotations

import argparse
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.etree import ElementTree

from test_site import ROOT, run_hugo_process


FIXTURE = ROOT / "tests/versions"
VERSIONS = ("v4.2", "v4.1", "v3.2")
BASE = "https://versions.example.org/"
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
FIXTURE_MISSING = {"/nowhere/", "/v3.2/docs/vault/", "/tracker/", "/docs/next/"}
MACHINE_FILES = {"llms.txt", "llms-full.txt", "navigation.json", "index.xml", "book.json"}
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
MARKDOWN = {".md", ".markdown"}
HTML = {".html", ".htm"}
LLMS_HEADER = re.compile(rb"================\nSource: ([^\r\n]+)\n================\n\n")
LLMS_ENTRY = re.compile(r"^ *- \[((?:\\.|[^\\\]])*)\]\(((?:\\.|[^\\)])*)\)(?:: .*)?\s*$")


class PageLinks(HTMLParser):
    def __init__(self, *, keep_tags=True) -> None:
        super().__init__()
        self.keep_tags = keep_tags
        self.stack = []
        self.links = []
        self.tags = []
        self.outputs = []
        self.theme_page = False
        self.version_page = ""
        self.version_html = None
        self.is_404 = False
        self.canonicals = []
        self.version_peers = set()
        self.is_print = False
        self.robots = ""
        self.refresh = ""
        self.in_manifest = False
        self.manifest = ""
        self.manifest_line = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.keep_tags:
            self.tags.append((tag, attrs))
        if tag == "html" and "data-td-preset" in attrs:
            self.theme_page = True
            self.version_page = attrs.get("data-td-version-page", "")
            if "data-td-version-html" in attrs:
                self.version_html = attrs["data-td-version-html"] or ""
        if tag == "meta" and attrs.get("name") == "robots":
            self.robots = attrs.get("content", "")
        if tag == "script" and attrs.get("id") == "td-action-manifest":
            self.in_manifest = True
            self.manifest_line = self.getpos()[0]
        classes = (attrs.get("class") or "").split()
        menu = self.stack[-1][1] if self.stack else None
        if {"td-version-menu", "td-nav-version-menu"}.intersection(classes):
            menu = "version"
        elif {"td-role-menu", "td-nav-role-menu"}.intersection(classes):
            menu = "role"
        if tag == "body":
            self.is_print = "td-print-view" in classes
            self.is_404 = "td-404" in classes
        if tag not in VOID:
            self.stack.append((tag, menu))
        href = attrs.get("href")
        if tag == "a" and href == "" and (any(name.startswith("td-") for name in classes)
                                          or "data-td-navbar-route" in attrs):
            self.links.append((self.getpos()[0], href, "empty", menu))
        canonical = tag == "link" and self.theme_page and "canonical" in (attrs.get("rel") or "").split()
        if canonical:
            self.canonicals.append(href or "")
        if tag == "meta" and (attrs.get("http-equiv") or "").lower() == "refresh":
            match = re.search(r"\burl\s*=\s*(.+)", attrs.get("content") or "", re.I)
            href = match[1].strip(" '\"") if match else None
            self.refresh = href
        if href and tag == "a" and menu == "version" and "data-td-version-home" not in attrs:
            self.version_peers.add(href)
        if href and tag in {"a", "area", "link", "meta"}:
            state = attrs.get("data-td-link")
            if tag == "link" and attrs.get("rel") == "alternate" and attrs.get("type"):
                self.outputs.append(href)
                state = "output"
            elif tag == "a" and "home" in (attrs.get("rel") or "").split():
                state = "reader_home"
            elif canonical:
                state = "canonical"
            elif tag == "link" and self.theme_page and attrs.get("rel") == "alternate":
                state = "output"
            elif tag == "meta":
                state = "redirect"
            self.links.append((self.getpos()[0], href, state, menu))

    def handle_data(self, data):
        if self.in_manifest:
            self.manifest += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_manifest = False
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)


def sitemap_documents(public: Path):
    """Identify sitemap indexes and URL sets by their XML vocabulary. RSS
    feeds and arbitrary static XML need only be read to their first tag."""
    for file in public.rglob("*.[xX][mM][lL]"):
        if not file.is_file():
            continue
        try:
            with file.open("rb") as stream:
                events = ElementTree.iterparse(stream, events=("start", "end"))
                _, root = next(events)
                if root.tag not in {SITEMAP_NS + "urlset", SITEMAP_NS + "sitemapindex"}:
                    continue
                index = root.tag == SITEMAP_NS + "sitemapindex"
                entry = SITEMAP_NS + ("sitemap" if index else "url")
                locations = []
                for event, node in events:
                    if event == "end" and node.tag == entry:
                        loc = node.findtext(SITEMAP_NS + "loc")
                        if loc:
                            locations.append(loc.strip())
                        node.clear()
        except (ElementTree.ParseError, LookupError, ValueError):
            continue
        yield file, index, locations


def edition_dirs(public: Path, versions: list[str] | None, sitemap_dirs=None) -> list[str]:
    """Hugo publishes at [role/]version/[language/]. Use the site outputs to
    distinguish a role's nested edition from a chapter named docs/v1."""
    requested = set(versions or ())
    for version in requested:
        parts = version.split("/")
        if len(parts) > 2 or any(not p or p in {".", ".."} or "\\" in p for p in parts):
            raise ValueError(f"invalid version directory: {version!r}")
    if sitemap_dirs is None:
        sitemap_dirs = {file.parent for file, _, _ in sitemap_documents(public)}
    map_roots = sitemap_dirs | {directory.parent for directory in sitemap_dirs}
    roots = set()
    for pattern in ("*", "*/*"):
        for folder in public.glob(pattern):
            if requested and folder.name not in requested:
                continue
            if not requested and not re.fullmatch(r"v\d[\w.-]*", folder.name):
                continue
            if not folder.is_dir():
                continue
            if (folder.parent == public and folder.name in requested
                    or folder in map_roots or (folder / "404.html").is_file()
                    or (folder / "llms.txt").is_file() or any(folder.glob("*/404.html"))):
                roots.add(folder.relative_to(public).as_posix())
    # A selection may name a role explicitly, or a site with every root
    # marker disabled. A typo must still be reported as an empty selection.
    return sorted(roots | (requested - {Path(root).name for root in roots}))


def manifest_links(raw: str):
    """These destinations are constructed from Hugo pages and output formats.
    Custom commands, quick links and version choices can point at independent services."""
    data = json.loads(raw)
    yield data.get("home", ""), "manifest_home"
    for action in data.get("actions", []):
        if action.get("available"):
            if action["id"] in {"copy_link", "copy_markdown", "view_markdown", "print_section"}:
                yield action["url"], "manifest"
            elif action["id"] == "copy_version_link":
                yield action["url"], "version_link"
            elif action["id"] == "switch_language":
                for option in action["options"]:
                    if option.get("available"):
                        yield option["url"], "manifest"


def redirect_rules(public: Path):
    """Unconditional HTTP redirects in the published _redirects file.
    The manuals use exact paths and /prefix/* to /new-prefix/:splat."""
    rules = []
    file = public / "_redirects"
    if file.is_file():
        for line in file.read_text(encoding="utf-8").splitlines():
            fields = line.partition(" #")[0].split()
            if len(fields) not in (2, 3) or not fields[0].startswith("/"):
                continue
            if len(fields) == 3 and fields[2].rstrip("!") not in {"301", "302", "303", "307", "308"}:
                continue
            source, target = fields[:2]
            if not target.startswith(("/", "https://", "http://")):
                continue
            if "*" in source and (not source.endswith("/*") or source == "/*" or ":splat" not in target):
                continue
            rules.append((unquote(source), target))
    return rules


def scan_exports(public, files, selected, scope, local_path, disk_path, base):
    """Validate OINK's generated index rows and length-delimited comparisons
    with published documents. The Markdown body is opaque."""
    errors = []
    bundles = set()

    def document(source, href, where, *, peer=False, other_version=False):
        url = urlsplit(href)
        if url.scheme not in {"http", "https"} or not url.netloc:
            errors.append(f"{source}: {where} needs an absolute document URL: {href}")
            return None
        path = local_path(base, href)
        disk = disk_path(path) if path is not None else None
        if disk is None and peer:
            return None  # A language can have a separate publication.
        if disk is not None and other_version and not selected(disk):
            return None  # --version can select a single edition from a partial build.
        if disk not in files:
            errors.append(f"{source}: {where} points outside the published files: {href}")
            return None
        if not other_version and scope(disk) != scope(source):
            errors.append(f"{source}: {where} leaves its edition: {href}")
            return None
        return disk

    listed_bundles = set()
    for source in sorted(files):
        name = source.rsplit("/", 1)[-1]
        if name not in {"llms.txt", "llms-full.txt"} or not selected(source):
            continue
        if name == "llms-full.txt":
            bundles.add(source)
            continue
        lines = (public / source).read_text(encoding="utf-8").splitlines()
        if "## Site index" not in lines:
            continue  # A site can supply its own llms.txt.
        section = ""
        site_rows = set()
        menu = False
        for line, row in enumerate(lines, 1):
            if row.startswith("## "):
                section = row[3:]
                continue
            if section not in {"Site index", "Documentation index", "Full-text bundles", "Site locales", "Site versions"}:
                continue
            if not row.lstrip().startswith("- ["):
                continue
            match = LLMS_ENTRY.fullmatch(row)
            if not match:
                if section != "Site index":
                    errors.append(f"{source}:{line}: invalid {section} entry")
                continue
            if section == "Site index":
                label = match[1]
                if label in site_rows or label not in {"Home page", "AGENTS.md", "navigation.json"}:
                    menu = True
                if menu:
                    continue  # Menus can select the latest edition or an independent service.
                site_rows.add(label)
            href = re.sub(r"\\([()\\])", r"\1", match[2])
            disk = document(source, href, f"{section} line {line}",
                            peer=section in {"Site locales", "Site versions"}, other_version=section == "Site versions")
            if disk and section == "Full-text bundles":
                listed_bundles.add(disk)
        if "Home page" not in site_rows:
            errors.append(f"{source}: missing Site index Home page entry")

    for source in sorted(bundles | listed_bundles):
        data = (public / source).read_bytes()
        if source not in listed_bundles and not data.startswith(b"================\nSource:"):
            continue  # A custom full-text file has no OINK record contract.
        offset = 0
        seen = set()
        while offset < len(data):
            header = LLMS_HEADER.match(data, offset)
            if not header:
                errors.append(f"{source}: invalid LLMSFULL header at byte {offset}")
                break
            href = header[1].decode("utf-8")
            disk = document(source, href, "Source")
            if not disk:
                break
            if disk in seen:
                errors.append(f"{source}: duplicate LLMSFULL Source {href}")
                break
            seen.add(disk)
            if Path(disk).suffix.lower() not in MARKDOWN:
                # An HTML-only page has no independent body length. Its text
                # can itself quote a valid Source header; resume at the next bundle.
                break
            body = (public / disk).read_bytes()
            end = header.end() + len(body)
            if not data.startswith(body, header.end()) or not data.startswith(b"\n\n", end):
                errors.append(f"{source}: LLMSFULL body differs from {disk}")
                break
            offset = end + 2
    return errors


def scan(public: Path, versions: list[str] | None, base: str, *, allowed_missing=()) -> tuple[int, list[str]]:
    errors = []
    origin = urlsplit(base)
    deployment = unquote(origin.path).rstrip("/") + "/"
    files = {p.relative_to(public).as_posix() for p in public.rglob("*") if p.is_file()}
    advertised = set()
    page_keys = {}
    indexable_targets = set()
    # Best eligible published HTML for each (role, language, logical path), in Hugo order.
    best_editions = {}
    native_canonicals = []
    cross_home_links = []
    cross_canonicals = []
    output_pairs = set()
    shared = []
    redirects = redirect_rules(public)

    def local_path(current, href):
        target = urlsplit(urljoin(current, href))
        if target.scheme in {"http", "https"} and target.netloc.lower() == origin.netloc.lower():
            return unquote(target.path)
        return None

    def disk_path(path):
        if path == deployment.rstrip("/"):
            return "index.html"
        if not path.startswith(deployment):
            return None
        relative = path[len(deployment):]
        if relative.endswith("/") or not relative:
            return relative + "index.html"
        if relative + "/index.html" in files:
            return relative + "/index.html"
        return relative

    def scope(source):
        parts = source.split("/")
        return next((s for s in ("/".join(parts[:2]), parts[0]) if s in directories), "")

    def hosted_alias(path):
        # Follow only rules present in this artifact. A typo after a wildcard
        # still needs a real destination, and a cycle does not serve a page.
        seen = set()
        while path not in seen and len(seen) < 20:
            seen.add(path)
            for source, target in redirects:
                if source.endswith("/*") and path.startswith(source[:-1]):
                    target = target.replace(":splat", quote(path[len(source) - 1:]))
                elif source != path:
                    continue
                path = local_path(base, target)
                disk = disk_path(path) if path is not None else None
                if disk is None or disk in files:
                    return True
                break
            else:
                return False
        return False

    def pinned_page(url):
        """Follow a pinned version link through this artifact's redirect
        rules. It must stay on the deployment's scheme, host, port and path
        and end at a published file. Returns (file, problem)."""
        target = urlsplit(url)
        if target.scheme != origin.scheme or target.netloc.lower() != origin.netloc.lower():
            return None, "leaves"
        path = unquote(target.path)
        seen = set()
        while len(seen) < 20:
            if not (path.startswith(deployment) or path == deployment.rstrip("/")):
                return None, "leaves"
            disk = disk_path(path)
            if disk in files:
                return disk, None
            if path in seen:
                break
            seen.add(path)
            for source, rule in redirects:
                if source.endswith("/*") and path.startswith(source[:-1]):
                    rule = rule.replace(":splat", quote(path[len(source) - 1:]))
                elif source != path:
                    continue
                path = local_path(base, rule)
                if path is None:
                    return None, "leaves"
                break
            else:
                return None, "missing"
        return None, "missing"

    # An advertised page that lost its HTML file is distinguishable from
    # an unmarked root-relative service, even in a single-version build.
    sitemap_files = set()
    sitemap_dirs = set()
    # If a linked map has been removed, its index entry or a filename used
    # by this publication still identifies it as a sitemap.
    sitemap_names = {"sitemap.xml"}
    for file, index, locations in sitemap_documents(public):
        sitemap_files.add(file.relative_to(public).as_posix())
        sitemap_dirs.add(file.parent)
        sitemap_names.add(file.name)
        targets = sitemap_files if index else advertised
        for url in locations:
            path = local_path(base, url)
            disk = disk_path(path) if path is not None else None
            if disk is not None:
                targets.add(disk)
    directories = set(edition_dirs(public, versions, sitemap_dirs))
    counts = dict.fromkeys(directories, 0)

    # A single build also offers separately hosted editions without native
    # link markers. Its home menu supplies their actual roots, even when a
    # link names an export and the archive has no files in this directory.
    archives = set()
    default_directory = ""
    if not versions:
        entry = "index.html"
        seen_entries = set()
        while entry in files and entry not in seen_entries and len(seen_entries) < 4:
            seen_entries.add(entry)
            home = PageLinks(keep_tags=False)
            home.feed((public / entry).read_text(encoding="utf-8"))
            current_entry = urljoin(base, quote(entry))
            next_entry = None
            for _, href, state, menu in home.links:
                path = local_path(current_entry, href) if menu or state == "redirect" else None
                if path and path.startswith(deployment):
                    relative = path[len(deployment):].strip("/")
                    target_disk = disk_path(path)
                    edition = scope(target_disk) if target_disk else ""
                    if state == "redirect":
                        if edition and not default_directory:
                            # Hugo's home redirect when defaultContentVersionInSubdir is enabled.
                            default_directory = Path(edition).name
                        if target_disk in files:
                            next_entry = target_disk
                    elif menu and relative and not edition:
                        archives.add(path.rstrip("/") + "/")
            entry = next_entry

    for source in sorted(name for name in files if Path(name).suffix.lower() in HTML):
        directory = scope(source)
        selected = not versions or bool(directory)
        version = "" if default_directory and Path(directory).name == default_directory else directory
        prefix = deployment + (version + "/" if version else "")
        current = urljoin(base, quote(source))
        parsed = PageLinks(keep_tags=False)
        html = (public / source).read_text(encoding="utf-8")
        # The head in an unselected edition can still establish that an
        # apparent static file is a published alternate with a custom name.
        parsed.feed(html if selected else re.split(r"</head\s*>|<body\b", html, maxsplit=1, flags=re.I)[0])
        if parsed.theme_page:
            expected_count = 0 if parsed.is_404 else 1
            if selected and (len(parsed.canonicals) != expected_count or "" in parsed.canonicals):
                errors.append(f"{source}: expected {expected_count} canonical URLs, got {parsed.canonicals}")
            advertised.add(source)
            page_keys[source] = parsed.version_page
            canon_path = local_path(current, parsed.canonicals[0]) if len(parsed.canonicals) == 1 else None
            canonical = disk_path(canon_path) if canon_path else None
            indexable = not parsed.refresh and "noindex" not in parsed.robots.lower()
            if indexable and canonical == source:
                indexable_targets.add(source)
            if parsed.version_html is not None and not parsed.refresh and not parsed.is_404:
                rank, _, group = parsed.version_page.partition("/")
                if not re.fullmatch(r"-?\d+", rank) or not group:
                    errors.append(f"{source}: invalid native edition key {parsed.version_page!r}")
                    continue
                rank = int(rank)
                primary = disk_path(unquote(urlsplit(parsed.version_html).path)) if parsed.version_html else None
                if indexable and source == primary and rank >= 0:
                    if group not in best_editions or rank < best_editions[group][0]:
                        best_editions[group] = (rank, source)
                if selected and canonical:
                    native_canonicals.append((source, canonical, rank, group, primary, indexable, parsed.is_print))
        for href in parsed.outputs:
            path = local_path(current, href)
            if path is not None:
                target_disk = disk_path(path)
                advertised.add(target_disk)
                output_pairs.add((source, target_disk))
        if not selected:
            continue
        counts[directory] = counts.get(directory, 0) + 1
        if parsed.manifest_line:
            try:
                for href, mstate in manifest_links(parsed.manifest):
                    if href:
                        parsed.links.append((parsed.manifest_line, href, mstate, False))
            except (AttributeError, KeyError, TypeError, ValueError) as error:
                errors.append(f"{source}:{parsed.manifest_line}: invalid td-action-manifest: {error}")
        for line, href, state, menu in parsed.links:
            where = f"{source}:{line}:"
            if state == "empty":
                errors.append(f"{where} empty theme navigation link")
                continue
            if state in {"manifest", "manifest_home", "version_link"}:
                where += " td-action-manifest:"
            if state == "missing":
                if urlsplit(href).path not in allowed_missing:
                    errors.append(f"{where} unresolved site link {href}")
                continue
            if menu or state in {"latest", "version", "role"} or (state == "external" and urlsplit(href).netloc):
                continue
            if state == "version_link":
                # A pinned link is the page itself in its edition: it must reach
                # this very page, never another host, prefix or page. Print
                # pins the interactive page its canonical names.
                served, problem = pinned_page(urljoin(current, href))
                page = source
                if parsed.is_print and len(parsed.canonicals) == 1:
                    canonical_path = local_path(current, parsed.canonicals[0])
                    page = (disk_path(canonical_path) if canonical_path else None) or source
                if problem == "missing":
                    errors.append(f"{where} missing local page {href}")
                elif problem:
                    errors.append(f"{where} version link {href} leaves {base}")
                elif served != page:
                    errors.append(f"{where} version link {href} opens {served}, not {page}")
                continue
            owned = state in {"canonical", "output", "manifest", "version_link", "manifest_home", "reader_home"}
            # The default site can publish no marker for an explicitly
            # host-qualified URL, including a service under its deployment.
            path = local_path(current, href)
            if state == "canonical":
                if parsed.refresh:
                    if urljoin(current, href) != urljoin(current, parsed.refresh):
                        errors.append(f"{where} canonical {href} disagrees with redirect {parsed.refresh}")
                    # The refresh link itself is checked below as a destination.
                    continue
                target = urlsplit(href)
                if target.scheme not in {"http", "https"} or not target.netloc or target.query or target.fragment:
                    errors.append(f"{where} expected an absolute canonical URL without query or fragment: {href}")
                    continue
                if path is None or target.scheme != origin.scheme or disk_path(path) is None:
                    errors.append(f"{where} canonical {href} leaves {base}")
                    continue
            if path is None:
                continue
            if archives and not version and not owned and any(
                    path == archive[:-1] or path.startswith(archive) for archive in archives):
                continue
            disk = disk_path(path)
            if not owned and urlsplit(href).netloc and (not version or disk not in files):
                continue
            item = Path(path)
            suffix = "" if path.endswith("/") else item.suffix.lower()
            markdown = suffix in MARKDOWN
            sitemap = disk in sitemap_files or (disk not in files and item.name in sitemap_names)
            # A static copy can have the same XML vocabulary as Hugo's map.
            machine = (not path.endswith("/") and (item.name in MACHINE_FILES or sitemap)
                       and not (suffix == ".xml" and state == "file"))
            inside = path.startswith(prefix) or path == prefix.rstrip("/")
            page = not suffix or suffix in HTML or (disk or "").endswith("/index.html")
            if disk is not None:
                if state == "file" or markdown or machine:
                    file_target = disk if state == "file" and not suffix else path.removeprefix(deployment)
                    if file_target not in files:
                        kind = "Markdown file" if markdown else "machine output" if machine else "file"
                        errors.append(f"{where} missing {kind} {href}")
                        continue
                elif disk not in files and (owned or (inside and page and (version or disk in advertised))):
                    if (not owned or state == "version_link") and hosted_alias(path):
                        continue
                    errors.append(f"{where} missing local page {href}")
                    continue
            if state == "canonical" and disk != source:
                if parsed.version_html is not None:
                    continue
                peers = {local_path(current, link) for link in parsed.version_peers}
                cross_canonicals.append((source, disk, parsed.version_page, path in peers,
                                         parsed.is_print, "noindex" in parsed.robots.lower(),
                                         f"{where} invalid version canonical {href}"))
                continue
            if inside:
                continue
            if not version and not owned:
                continue
            leak = f"{where} {href} leaves {prefix}"
            if state in {"manifest_home", "reader_home"} and disk in files:
                cross_home_links.append((source, disk, leak))
            elif disk in files and not owned and not machine and (
                    state == "file" or (path[len(deployment):] == disk and (markdown or suffix in HTML)
                                        and item.stem != "index")):
                shared.append((disk, leak))
            elif owned or machine or markdown or page:
                errors.append(leak)
            elif disk in files:
                shared.append((disk, leak))

    for source, target, message in cross_home_links:
        # In a sparse matrix the reader home can live in another edition.
        # A theme page identifies its role and logical path even with custom URLs.
        source_id = page_keys.get(source, "").split("/", 3)
        target_id = page_keys.get(target, "").split("/", 3)
        if len(target_id) == 4:
            if target_id[3] or (len(source_id) == 4 and source_id[1] != target_id[1]):
                errors.append(message)
        elif Path(target).suffix.lower() not in HTML:
            errors.append(message)

    for source, canonical, rank, group, primary, indexable, is_print in native_canonicals:
        expected = source
        if is_print:
            expected = primary or source
        elif source == primary and indexable:
            best = best_editions.get(group)
            if best and (rank >= 0 or best[0] == 0):
                expected = best[1]
        elif (primary, source) in output_pairs:
            # A custom alternate HTML format is outside the interactive page contract.
            continue
        if canonical != expected:
            errors.append(f"{source}: invalid version canonical {canonical}, expected {expected}")

    # Older artifacts identify a peer by the version menu or an edition-relative
    # route. Strip only a discovered edition, preserving the role and language.
    all_editions = set(edition_dirs(public, None, sitemap_dirs)) if versions else directories
    def unversioned_route(filename):
        parts = filename.split("/")
        edition = next((p for p in ("/".join(parts[:2]), parts[0]) if p in all_editions), "")
        if not edition:
            return filename
        role = edition.rpartition("/")[0]
        return (role + "/" if role else "") + filename.removeprefix(edition + "/")

    for source, target, key, menu_peer, is_print, noindex, message in cross_canonicals:
        target_key = page_keys.get(target)
        if is_print:
            # Redirect stubs have no alternate output links, but a native
            # edition's Print and HTML share the entire page key.
            valid = (target, source) in output_pairs or (key and key == target_key)
        else:
            if key or target_key:
                counterpart = (key and target_key and key != target_key
                               and key.partition("/")[2] == target_key.partition("/")[2])
            else:
                counterpart = menu_peer or unversioned_route(source) == unversioned_route(target)
            valid = not noindex and target in indexable_targets and counterpart
        if not valid:
            errors.append(message)

    errors.extend(message for disk, message in shared if disk in advertised)
    errors.extend(scan_exports(public, files, lambda f: not versions or scope(f), scope, local_path, disk_path, base))
    for version, count in counts.items():
        if not count:
            errors.append(f"{version}: no HTML pages under {public}")
    if not counts:
        errors.append(f"no HTML pages under {public}")
    return sum(counts.values()), errors


def check_scanner(temp: Path) -> None:
    public = temp / "scanner"
    base = "https://scan.example.org/my%20manual/%E4%B9%A6/"
    root = "/my%20manual/%e4%b9%a6/"

    def write(name, content=""):
        path = public / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def expect(versions, count, messages):
        checked, errors = scan(public, versions, base)
        if checked != count or sorted(errors) != sorted(messages):
            raise ValueError(f"scan {versions}: {checked} pages, unexpected diagnostics: {errors}")

    # A single-version site, then the default site in a matrix. A command
    # and a fully qualified same-host link can be served outside this build.
    export = root + "_raw/docs/guide/page.md"
    write("docs/guide/index.html", f'<link rel="alternate" type="text/markdown" href="{export}">')
    xmlns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    write("sitemap.xml", f'<urlset {xmlns}>'
                         f'<url><loc>{base}docs/lost/</loc></url></urlset>')
    write("_raw/docs/guide/page.md", "An example: `[sample](/not-a-page/)`")
    write("v2-roadmap/index.html", f'<a href="{root}docs/guide/">Guide</a>')
    write("demos/widget.html", f'<link rel="canonical" href="{base}demos/widget.html">')
    write("demos/widget.htm", "Shared HTM")
    write("demos/notes.md", "Shared Markdown")
    manifest = {"actions": [{"id": "view_markdown", "available": True, "url": "manifest-only.md"}],
                "commands": [{"id": "service", "url": root + "service/"}]}
    write("index.html", f'<a href="{base}remote/docs.md">External</a>\n'
                        '<a data-td-link="missing" href="/never/">Missing</a>\n'
                        '<a href="absent.md">Source</a>\n<a href="book.json">Book</a>\n'
                        f'<script id=td-action-manifest type=application/json>{json.dumps(manifest)}</script>\n'
                        '<a href="docs/lost/">Removed HTML</a>\n'
                        f'<nav class="td-version-menu"><a href="{root}legacy/">Old manual</a></nav>\n'
                        f'<a href="{root}legacy/guide/index.md">Independently hosted export</a>\n'
                        f'<a href="{root}service/">Configured service</a>')
    default = ["index.html:2: unresolved site link /never/", "index.html:3: missing Markdown file absent.md",
               "index.html:4: missing machine output book.json",
               "index.html:5: td-action-manifest: missing Markdown file manifest-only.md",
               "index.html:6: missing local page docs/lost/"]
    expect(None, 5, default)

    write("docs/book.json")
    write("v1/404.html")
    empty_map = f'<urlset {xmlns}/>'
    write("editor/v1/en/map.xml", empty_map)
    write("catalog.xml", f'<sitemapindex {xmlns}><sitemap>'
                         f'<loc>{base}v1/missing-map.xml</loc></sitemap></sitemapindex>')
    write("en/catalog.xml", empty_map)
    write("demos/sitemap.xml", "<shared/>")
    write("demos/standalone.xml", empty_map)
    write("editor/v1/en/index.html", '<a href="dead/">Dead page</a>')
    write("v1/index.html", f'<a href="{root}v1/">Own edition</a>\n'
                           f'<a href="{export}">Other edition’s export</a>\n'
                           f'<a href="{root}sitemap.xml">Sitemap</a>\n'
                           f'<a href="{root}docs/book.json">Book</a>\n'
                           f'<a data-td-link=file href="{root}demos/missing.htm">Missing widget</a>\n'
                           f'<a data-td-link=file href="{root}demos/widget.html">Widget</a>\n'
                           f'<a data-td-link=file href="{root}demos/widget.htm">HTM</a>\n'
                           f'<a href="{root}demos/notes.md">Shared Markdown</a>\n'
                           f'<a data-td-link=file href="{export}">Mislabeled export</a>\n'
                           f'<a data-td-link=external href="{base}service/">Service</a>\n'
                           f'<a data-td-link=version href="{root}independent/old/">Independent manual</a>\n'
                           '<a href="absent/sitemap.xml">Missing sitemap</a>\n'
                           '<a href="old/">Hosted alias</a>\n<a href="moved/404.html">Moved file</a>\n'
                           '<a href="moved/absent/">Dead wildcard destination</a>\n'
                           '<a href="loop/">Redirect cycle</a>\n'
                           f'<a href="{root}catalog.xml">Other sitemap index</a>\n'
                           f'<a href="{root}en/catalog.xml">Other URL set</a>\n'
                           '<a href="missing-map.xml">Missing indexed map</a>\n'
                           f'<a href="{root}demos/sitemap.xml">Static XML</a>\n'
                           f'<a data-td-link=file href="{root}demos/standalone.xml">Static URL set</a>')
    write("_redirects", f"{root}v1/old/ {root}v1/ 301\n{root}v1/moved/* {root}v1/:splat 301\n"
                        f"{root}v1/loop/ {root}v1/loop/ 302\n/* /index.html 200\n")
    prefix = unquote(root) + "v1/"
    archive = [f"v1/index.html:{line}: {url} leaves {prefix}" for line, url in
               ((2, export), (3, root + "sitemap.xml"), (4, root + "docs/book.json"), (9, export),
                (17, root + "catalog.xml"), (18, root + "en/catalog.xml"))]
    archive += [f"v1/index.html:5: missing file {root}demos/missing.htm",
                "v1/index.html:12: missing machine output absent/sitemap.xml",
                "v1/index.html:15: missing local page moved/absent/",
                "v1/index.html:16: missing local page loop/",
                "v1/index.html:19: missing machine output missing-map.xml"]
    role = ["editor/v1/en/index.html:1: missing local page dead/"]
    expect(None, 8, default + archive + role)
    expect(["v1"], 3, archive + role)
    expect(["editor/v1"], 1, role)
    write("index.html", f'<meta http-equiv content><meta http-equiv="refresh" content="0; url={base}v2/en/">')
    write("v2/404.html")
    write("v2/en/docs/feed.xml", "<rss/>")
    write("v1/escape.html", f'<a href="{root}v2/en/docs/feed.xml">Renamed feed</a>')
    write("v2/en/index.html", f'<link rel="alternate" type="application/rss+xml" href="{root}v2/en/docs/feed.xml">\n'
                              f'<nav class="td-version-menu"><a href="{root}en/legacy/">Archive</a></nav>\n'
                              f'<a href="{base}v1/">Host-qualified page</a>\n'
                              f'<a href="{root}service/">Service</a>\n'
                              f'<a href="{root}en/legacy/guide.md">Archived Markdown</a>\n'
                              '<a data-td-link=missing href="dead/">Missing</a>')
    expect(None, 11, archive + role + [f"v1/escape.html:1: {root}v2/en/docs/feed.xml leaves {prefix}",
                                       "v2/en/index.html:6: unresolved site link dead/"])

    public = temp / "scanner-canonicals"
    def page(route, target, key="", extra="", robots="index, follow"):
        marker = f' data-td-version-page="{key}"' if key else ""
        write(route + "index.html", f'<html data-td-preset="paper"{marker}><head>'
              f'<link rel="canonical" href="{base}{target}"><meta name="robots" content="{robots}">'
              f'</head><body>{extra}</body></html>')

    page("edition-guide/", "edition-guide/", "v3/public/en/docs/guide")
    page("v2/old-slug/", "edition-guide/", "v2/public/en/docs/guide")
    page("private/v1/fr/unrelated/", "private/v1/fr/unrelated/", "v1/private/fr/docs/unrelated")
    page("v2/en/guide/", "private/v1/fr/unrelated/")  # previous artifacts have no identity marker
    page("wrong-default/", "edition-guide/", "v3/public/en/docs/other")  # both routes at the root
    page("hidden/", "hidden/", "v3/public/en/docs/guide", robots="noindex, follow")
    page("v2/to-hidden/", "hidden/", "v2/public/en/docs/guide")
    page("legacy-slug/", "legacy-slug/")
    page("v2/legacy/", "legacy-slug/", extra=f'<nav class="td-version-menu"><a href="{base}legacy-slug/">v3</a></nav>')
    page("v2/home-fallback/", "legacy-slug/", extra=f'<nav class="td-version-menu"><a data-td-version-home href="{base}legacy-slug/">v3</a></nav>')
    page("spec/topics/", "topics/")
    page("topics/", "topics/")
    _, selected_issues = scan(public, ["spec"], base)
    if len(selected_issues) != 1 or "invalid version canonical" not in selected_issues[0]:
        raise ValueError(f"a selected role was mistaken for a version: {selected_issues}")
    write("404.html", f'<html data-td-preset><link rel="canonical" href="{base}404.html"><body class="td-404">')
    write("guide404.html", '<html data-td-preset><link rel="canonical" href="">')
    _, issues = scan(public, None, base)
    bad = {"404.html", "guide404.html", "spec/topics/index.html", "v2/en/guide/index.html", "wrong-default/index.html", "v2/to-hidden/index.html", "v2/home-fallback/index.html"}
    if len(issues) != len(bad) or {i.split(":")[0] for i in issues} != bad:
        raise ValueError(f"version canonical scanner: unexpected diagnostics {issues}")


def check_scanner_exports(temp: Path) -> None:
    public = temp / "scanner-exports"
    docs = public / "v1/docs"
    docs.mkdir(parents=True)
    (public / "v1/404.html").write_text("")
    (public / "index.html").write_text("")
    (docs / "index.html").write_text("")
    page = docs / "guide(1).md"
    (public / "guide.md").write_bytes(b"Default edition\n")
    href = BASE + "v1/docs/guide(1).md"
    def header(url):
        return f"================\nSource: {url}\n================\n\n".encode()

    body = b"Example:\r\n```text\n" + header(BASE + "quoted-example.md") + b"```\n"
    page.write_bytes(body)
    bundle = docs / "llms-full.txt"
    # The final page only publishes HTML. Its prose is free to quote another
    # complete Source header without claiming a third document in the bundle.
    original = header(href) + body + b"\n\n" + header(BASE + "v1/docs/") + body + b"\n\n"
    bundle.write_bytes(original)
    index = public / "v1/llms.txt"
    entry = href.replace("(", r"\(").replace(")", r"\)")
    listing = (f"## Site index\n\n- [Home page]({BASE}v1/docs/)\n- [Service]({BASE}service/)\n"
               f"## Documentation index\n\n  - [A \\[guide\\]]({entry}): Notes\n"
               f"## Full-text bundles\n\n- [Docs]({BASE}v1/docs/llms-full.txt)\n"
               f"## Site versions\n\n- [Current]({BASE})\n")
    index.write_text(listing)

    def expect(message=None):
        _, errors = scan(public, None, BASE)
        if errors != ([message] if message else []):
            raise ValueError(f"export scanner: expected {message!r}, got {errors}")

    expect()
    page.write_bytes(body.replace(b"Example:", b"Bad text"))
    expect(f"v1/docs/llms-full.txt: LLMSFULL body differs from v1/docs/{page.name}")
    page.write_bytes(body)
    bundle.write_bytes(original.replace(b"Example:", b"Bad text", 1))
    expect(f"v1/docs/llms-full.txt: LLMSFULL body differs from v1/docs/{page.name}")
    bundle.write_bytes(original.replace(href.encode(), (BASE + "guide.md").encode(), 1))
    expect(f"v1/docs/llms-full.txt: Source leaves its edition: {BASE}guide.md")
    bundle.write_bytes(original)
    index.write_text(listing.replace(entry, BASE + "v1/docs/absent.md"))
    expect(f"v1/llms.txt: Documentation index line 7 points outside the published files: {BASE}v1/docs/absent.md")
    index.write_text(listing.replace(entry, BASE + "guide.md"))
    expect(f"v1/llms.txt: Documentation index line 7 leaves its edition: {BASE}guide.md")


def check_fixture(public: Path, base: str, redirect: bool = True) -> None:
    def read(path):
        return (public / path).read_text(encoding="utf-8")

    def expect(condition, message):
        if not condition:
            raise ValueError(message)

    deployment = urlsplit(base).path.rstrip("/")
    latest = deployment + "/zh"
    for version in VERSIONS:
        root = "" if version == VERSIONS[0] else "/" + version
        zh = f"{deployment}{root}/zh"
        en = deployment + root
        folder = (root + "/zh").strip("/")
        source = read(f"{folder}/docs/links/index.html")
        markdown = read(f"{folder}/docs/links/index.md")
        expect(('fa-box-archive td-ribbon__icon' in source) == (version != VERSIONS[0]),
               f"{folder}: archive cascade must respect its path and version")
        for locale in (root, root + "/zh"):
            docs = public / locale.lstrip("/") / "docs"
            bundle = (docs / "llms-full.txt").read_text(encoding="utf-8")
            body = (docs / "links/index.md").read_text(encoding="utf-8").strip()
            pointer = urljoin(base, (locale + "/docs/links/index.md").lstrip("/"))
            expect(f"Source: {pointer}\n================\n\n{body}\n" in bundle,
                   f"{locale}/docs: full text must match this edition's Markdown")
        expected = {
            "local": zh + "/docs/install/", "anchor": zh + "/docs/install/?tab=hba#hba",
            "relative": zh + "/docs/install/", "self": zh + "/docs/links/#hba",
            "english": en + "/docs/install/", "chinese": zh + "/docs/install/",
            "other": deployment + "/v3.2/zh/docs/install/", "both": deployment + "/v3.2/docs/install/",
            "reversed": deployment + "/v3.2/docs/install/", "home": zh + "/",
            "static": deployment + "/favicon.svg", "relative-file": "files/report%20one.txt",
            "external": "https://example.net/",
            "fallback": latest + "/blog/", "bundle": deployment + "/docs/links/notes.txt",
            "global": deployment + "/sample.txt", "missing": "/nowhere/",
            "explicit-miss": "/v3.2/docs/vault/", "titled": zh + "/docs/install/",
            # Published routes that are not page paths, and Markdown that
            # only a list-aware reading tells apart from indented code.
            "alias": zh + "/docs/setup/", "print": zh + "/_print/docs/",
            # An alias keeps its address in the site that publishes it. An
            # unshared manual chapter absent from an older edition stays missing.
            "alias-version": deployment + "/v3.2/zh/docs/setup/", "alias-latest": latest + "/docs/safe/",
            "alias-over-latest": ("/docs/next/" if version == "v4.1" else zh + "/docs/next/"),
            "url-relative": zh + "/docs/install/", "markdown-output": zh + "/docs/install/index.md",
            "markdown-english": en + "/docs/install/index.md",
            "markdown-version": deployment + "/v3.2/zh/docs/install/index.md",
            "nested-four": zh + "/docs/install/", "item-paragraph": zh + "/docs/install/",
            "quoted": zh + "/docs/install/", "definition": zh + "/docs/install/",
            "definition-paragraph": zh + "/docs/install/",
        }
        for label, url in expected.items():
            anchor = re.search(r'<a href="([^"]*)"([^>]*)>' + label + r'</a>', source)
            expect(anchor and anchor[1] == url, f"{folder} HTML {label}: expected {url}")
            marker = ("missing" if label in {"missing", "explicit-miss"} or (label == "alias-over-latest" and version == "v4.1") else
                      "latest" if label in {"fallback", "alias-latest"} and root else
                      "version" if label in {"other", "both", "reversed", "markdown-version", "alias-version"}
                      and version != "v3.2" else "")
            expect((re.findall(r'data-td-link="([^"]*)"', anchor[2]) == ([marker] if marker else [])),
                   f"{folder} {label}: incorrect cross-version marker")
            md_url = "#hba" if label == "self" else url
            title = ' "install guide"' if label == "titled" else ""
            expect(f"[{label}]({md_url}{title})" in markdown, f"{folder} Markdown {label}: expected {md_url}")
        for label in ("inline", "double-tick", "after-escape-code", "multiline", "fenced", "tilde",
                      "list-code", "indented-code", "quote-code"):
            expect(f"[{label}](/docs/install/)" in markdown, f"{folder} rewrote code: {label}")
        expect(f'<a href="{zh}/docs/install/" title="Install">reference</a>' in source
               and f'[install-ref]: {zh}/docs/install/ "Install"' in markdown
               and "[^note]: /docs/install/" in markdown, f"{folder}: reference definition or footnote")
        expect(f'<a href="{zh}/docs/install/?tab=hba#hba" title="Install archive">archive-reference</a>' in source
               and f'[two-lines]:\n  <{zh}/docs/install/?tab=hba#hba>\n  "Install archive"' in markdown
               and f'> [quoted-lines]:\n>   {zh}/docs/install/' in markdown, f"{folder}: multiline reference")
        for label, ref in (("heading-reference", "after-heading"), ("list-reference", "after-item"),
                           ("rule-reference", "after-rule"), ("comment-reference", "after-comment"),
                           ("text-reference", "shared-ref"), ("after-inline-example", "span-ref")):
            expect(f'<a href="{zh}/docs/install/">{label}</a>' in source and f'[{ref}]: {zh}/docs/install/' in markdown,
                   f"{folder}: reference definition {ref}")
        expect(f'[`install`]({zh}/docs/install/)' in markdown and f'[caption]({zh}/docs/install/\n  "Installation")' in markdown
               and "unmatched](/docs/install/)" in markdown and "[literal-definition]: /docs/install/" in markdown,
               f"{folder}: code label, multiline title or literal brackets")
        expect(f'href="{latest}/docs/vault/"' in source and f'[parent-source]({latest}/docs/vault/)' in markdown,
               f"{folder}: parent source from a leaf bundle")
        # A definition is rewritten inside a quote, never inside a code span,
        # and never for a label that an image uses.
        expect(f"> [quote-ref]: {zh}/docs/install/" in markdown and "[span-reference]: /docs/install/" in markdown
               and "[picture]: /docs/install/" in markdown, f"{folder}: reference definitions outside prose")
        # Goldmark decides what is a link. The export rewrites exactly those.
        authored = (FIXTURE / "shared/docs/links/index.zh.md").read_text(encoding="utf-8")
        anchors = {label: href for href, label in re.findall(r'<a href="([^"]*)"[^>]*>([a-z][a-z0-9-]*)</a>', source)}
        exported = dict(re.findall(r'\[([a-z][a-z0-9-]*)\]\(<?([^\s)>]+)', markdown))
        install = zh + "/docs/install/"
        title = "Use `apt` with [title-literal](/docs/install/)"
        expect(f'<a href="{install}" title="{title}">tick-title</a>' in source
               and f'[tick-title]({install} "{title}")' in markdown, f"{folder}: backticks in a link title")
        expect(f'<a href="{install}" title="Use `apt`">读 <code>] [label-code](/docs/install/)</code></a>' in source
               and f"[读 `] [label-code](/docs/install/)`](\n  <{install}>\n  'Use `apt`')" in markdown,
               f"{folder}: literal brackets inside a code label or multiline link title")
        tag = '<span title="` [attr-literal](/docs/install/) >">tag</span>'
        expect(tag in source and tag in markdown and anchors.get("between-tags") == install,
               f"{folder}: a raw tag's attributes must end before the next link")
        expect(anchors.get("between-quoted-tags") == install
               and f'> 引用 <span\n> title="`">one</span> [between-quoted-tags]({install})' in markdown,
               f"{folder}: multiline raw tag inside a block quote")
        image = '![`[alt-code](/docs/install/)` and [alt-link](/docs/install/ "Use `apt`")](/docs/install/ "Use `apt`")'
        expect('alt="[alt-code](/docs/install/) and alt-link" title="Use `apt`"' in source and image in markdown,
               f"{folder}: image label, destination and title must keep their authored spelling")
        expect(f'[outer <a href="{install}">inner</a>](/docs/install/)' in source
               and f'[outer [inner]({install})](/docs/install/)' in markdown, f"{folder}: nested link's literal suffix")
        expect(f'[outer <a href="{install}">from-ref</a>](/docs/install/)' in source
               and '[outer [from-ref][shared-ref]](/docs/install/)' in markdown, f"{folder}: nested reference link")
        expect(f'<a href="{install}">outer <img' in source and f'[outer ![`picture`][picture]]({install})' in markdown,
               f"{folder}: linked reference image")
        expect(anchors.get("escaped-punctuation") == en + "/docs/english-only/"
               and anchors.get("escaped-reference") == install and f"[escaped-path]: <{install}>" in markdown,
               f"{folder}: escaped Markdown destinations")
        for label in ("after-quoted-code", "after-item-quote", "tab-item-prose", "quoted-tab-prose",
                      "quoted-multiline", "quoted-title", "paren-escaped", "use-setext", "use-dash",
                      "use-before-heading", "use-after-setext"):
            expect(anchors.get(label) == install, f"{folder}: {label} must be a paragraph link")
        expect(f'> [quoted-multiline](\n>   {install})' in markdown
               and f'[quoted-title]({install}\n>   "Quoted")' in markdown
               and f'[paren-escaped]({install} (a \\) b))' in markdown,
               f"{folder}: quoted multiline or escaped parenthesized title")
        expect(f"[setext-def]: {install}" in markdown and f'[setext-dash]:\n  {install}\n  "Two dashes"' in markdown
               and f"[before-heading]: {install}" in markdown and f"[after-setext-heading]: {install}" in markdown
               and "[after-equals]: /docs/install/" in markdown and "[after-dashes]: /docs/install/" in markdown
               and "after-equals" not in anchors and "after-dashes" not in anchors,
               f"{folder}: Setext underline after link reference definitions")
        # Goldmark's code may have syntax-highlighting spans. Compare its text
        # and the exact source spelling (including container indentation) in the export.
        code = {unescape(re.sub(r"<[^>]+>", "", text)).strip()
                for text in re.findall(r"<code\b[^>]*>(.*?)</code>", source, re.S)}
        for literal, spelling in (
            ("![example][shared-ref]", "```markdown\n![example][shared-ref]\n```"),
            ("![example][span-ref]", "`![example][span-ref]`"),
            ("[short-run-code](/docs/install/)", r"\``[short-run-code](/docs/install/)`"),
            ("[even-run-code](/docs/install/)", r"\\``[even-run-code](/docs/install/)``"),
            ('[before-tag](/docs/install/) <em title="', '`[before-tag](/docs/install/) <em title="`'),
            ("[after-top-fence-code](/docs/install/)", "    [after-top-fence-code](/docs/install/)"),
            ("[quoted-item-code](/docs/install/)", "  >     [quoted-item-code](/docs/install/)"),
            ("[quoted-tab-code](/docs/install/)", " >         [quoted-tab-code](/docs/install/)"),
            ("[item-quote-fence](/docs/install/)", "- > ```text\n  > [item-quote-fence](/docs/install/)\n  > ```"),
        ):
            expect(literal in code and spelling in markdown, f"{folder}: code sample {literal}")
        for label, written in re.findall(r'\[([a-z][a-z0-9-]*)\]\(<?([^\s)>]+)', authored):
            if label == "self":
                continue
            wanted = anchors.get(label, written)
            expect(exported.get(label) == wanted,
                   f"{folder} Markdown {label}: HTML {'links to' if label in anchors else 'keeps code'} {wanted}, export has {exported.get(label)}")
        for label in ("outside", "after-span", "after-unpaired", "after-escape", "after-multiline",
                      "after-short-run", "after-even-run", "after-early-close", "after-image-title"):
            expect(anchors.get(label) == install and f"[{label}]({install})" in markdown,
                   f"{folder}: link next to inline code: {label}")
        download_url = f"https://downloads.example.org/{version}/manual-{version}.zip"
        expect(f'href="{download_url}"' in source and f"[ReleaseDownload]({download_url})" in markdown,
               f"{folder}: download identity or default tag")
        for label, url in (("BadgeBlog", latest + "/blog/"), ("CardInstall", zh + "/docs/install/"),
                           ("BadgeLatest", latest + "/docs/install/"), ("CardLatest", latest + "/docs/install/")):
            expect(re.search(r'href="' + re.escape(url) + r'"[^>]*>' + label + '</a>', source),
                   f"{folder}: {label} shortcode href")
            md_label = f"**{label}**" if label.startswith("Badge") else label
            expect(f"[{md_label}]({url})" in markdown, f"{folder}: {label} shortcode Markdown")
        tags = PageLinks()
        tags.feed(source)
        menu = {a["data-td-navbar-label"]: a.get("href") for t, a in tags.tags if "data-td-navbar-label" in a}
        for name, url in (("MenuInstall", zh + "/docs/install/"), ("MenuBlogRef", latest + "/blog/"),
                          ("MenuBlogURL", latest + "/blog/")):
            expect(menu.get(name) == url, f"{folder}: {name} menu href")
        canonical_urls = [a["href"] for t, a in tags.tags if t == "link" and a.get("rel") == "canonical"]
        alternate = [(a["hreflang"], a["href"]) for t, a in tags.tags if t == "link" and "hreflang" in a]
        expect(canonical_urls == [urljoin(base, latest + "/docs/links/")], f"{folder}: canonical {canonical_urls}")
        if not root:
            expect(alternate == [
                ("en", urljoin(base, en + "/docs/links/")),
                ("zh", urljoin(base, zh + "/docs/links/")),
                ("x-default", urljoin(base, en + "/docs/links/")),
            ], f"{folder}: hreflang {alternate}")
        else:
            expect(alternate == [], f"{folder}: non-canonical version emitted hreflang {alternate}")
        data = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', source, re.S)[1])
        actions = {a["id"]: a["options"] for a in data["actions"]}
        options = actions["switch_version"]
        expect([o["id"] for o in options if o["active"]] == [version], f"{folder}: current version")
        expect([o["url"] for o in options] == [deployment + prefix + "/zh/docs/links/" for prefix in ("", "/v4.1", "/v3.2")]
               + ["https://archive.example.org/v2.7/zh/docs/links/"], f"{folder}: version targets")
        expect([o["url"] for o in actions["switch_language"]] == [en + "/docs/links/", zh + "/docs/links/"],
               f"{folder}: language commands")
        expect(data["commands"][0]["url"] == zh + "/docs/install/", f"{folder}: configured command")
        expect([o["url"] for o in data["quickLinks"]] == [zh + "/docs/install/", latest + "/blog/"], f"{folder}: quick links")
        for lang in ("en", "zh"):
            site = root + ("/zh" if lang == "zh" else "")
            page = read((site + "/docs/install/index.html").lstrip("/"))
            index_url = re.search(r'data-td-index-src="([^"]+)"', page)[1]
            key = (version + "." if root else "") + lang
            expect(Path(index_url).name.startswith(f"offline-search-index.{key}."), f"{site}: index name {index_url}")
            index = json.loads(read(Path(index_url).name))
            titles = {doc["title"] for doc in index}
            expect(("Latest install" if not root else "Shared install") in titles, f"{site}: wrong installation page")
            expect(("Latest vault" in titles) == (not root), f"{site}: search leaked vault")
            expect(all(doc["ref"].startswith(deployment + site + "/") for doc in index), f"{site}: search ref")
            expect("td-ribbon--version" in page if root else "td-ribbon--version" not in page, f"{site}: version notice")
            expect(('fa-box-archive td-ribbon__icon' in page) == (version == "v3.2"), f"{site}: archive status")
            if lang == "en" and root:
                label = f"latest version ({VERSIONS[0]})" if version == "v3.2" else VERSIONS[0]
                phrase = "see the " if version == "v3.2" else "The latest version is "
                expect(f'{phrase}<a href="{deployment}/docs/install/" data-td-link="latest">{label}</a>.' in page,
                       f"{site}: English version notice should read as a complete sentence")
            home = read((site + "/index.html").lstrip("/"))
            if root and redirect:
                expect(f'content="0; url={deployment}{site}/docs/"' in home, f"{site}: home redirect")
            else:
                expect('http-equiv="refresh"' not in home and f'href="{deployment}{site}/docs/install/"' in home,
                       f"{site}: landing links")
        llms = read(f"{folder}/llms.txt")
        expect(llms.count("## Site locales") == 1 and "## Site versions" in llms
               and all(f"- [{v}](" in llms for v in VERSIONS), f"{folder}: LLMS peers")
    vault = read("zh/docs/vault/index.html")
    expect(re.search(r'data-td-version-home[^>]*href="' + re.escape(deployment) + '/v4.1/zh/"', vault),
           "absent version counterpart must link to its home")
    retired = read("v3.2/zh/docs/retired/index.html")
    expect(f'href="{latest}/" data-td-link="latest"' in retired, "archived-only page needs latest home")
    expect(f'href="{latest}/docs/vault/" data-td-link="latest">Relative vault' in retired,
           "relative default-version lookup from an archived-only page")
    retired_tags = PageLinks()
    retired_tags.feed(retired)
    retired_en_url = urljoin(base, deployment + "/v3.2/docs/retired/")
    retired_zh_url = urljoin(base, deployment + "/v3.2/zh/docs/retired/")
    expect([a["href"] for t, a in retired_tags.tags if t == "link" and a.get("rel") == "canonical"] == [retired_zh_url],
           "retired page deleted in newer versions must remain self-canonical")
    expect([(a["hreflang"], a["href"]) for t, a in retired_tags.tags if t == "link" and "hreflang" in a]
           == [("en", retired_en_url), ("zh", retired_zh_url), ("x-default", retired_en_url)],
           "retired self-canonical page must retain edition hreflang and x-default")
    v32_sitemap = read("v3.2/zh/sitemap.xml")
    expect(retired_zh_url in v32_sitemap and urljoin(base, deployment + "/v3.2/zh/docs/install/") not in v32_sitemap,
           "v3.2 sitemap must keep self-canonical retired pages and omit canonicalized duplicates")
    untranslated = read("v4.1/docs/english-only/index.html")
    data = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', untranslated, re.S)[1])
    langs = next(a["options"] for a in data["actions"] if a["id"] == "switch_language")
    expect(langs[1]["url"] == deployment + "/v4.1/zh/", "missing translation left its version")


def build_site(site: Path, temp: Path, hugo: str, *, expect_error=False, environment="production", metrics=False) -> str:
    result = run_hugo_process([hugo, "--source", str(site), "--themesDir", str(ROOT.parent),
                               "--destination", str(site / "public"), "--cacheDir", str(temp / "cache"),
                               "--noBuildLock", "--environment", environment, *(["--templateMetrics"] if metrics else [])],
                              capture_output=True, text=True)
    log = result.stdout + result.stderr
    if bool(result.returncode) != expect_error:
        raise ValueError(f"{site.name}: unexpected Hugo exit {result.returncode}\n{log}")
    return log


def check_directory_links_and_notes(temp: Path, hugo: str) -> None:
    """Resolve dot directories from the published page, even in an old manual."""
    site = temp / "chapter-links"
    chapter = site / "shared/chapter"
    chapter.mkdir(parents=True)
    (site / "hugo.yaml").write_text("""baseURL: https://reader.example.org/manual/
theme: oink
defaultContentVersion: v2
versions: {v2: {weight: 1}, v1: {weight: 2}}
disableKinds: [taxonomy, term, RSS, sitemap, '404']
outputs: {home: [HTML], section: [HTML, markdown, LLMSFULL], page: [HTML, markdown]}
module:
  mounts:
    - {source: shared, target: content, sites: {matrix: {versions: [v1, v2]}}}
""")
    (chapter.parent / "_index.md").write_text("---\ntitle: Home\n---\n")
    (chapter / "_index.md").write_text("---\ntitle: Chapter\n---\n## Intro\n")
    note = "无空格的长脚注" * 128
    (chapter / "lesson.md").write_text(
        "---\ntitle: Lesson\n---\n[up](../) [here](./) [query](../?mode=1#intro) "
        "[root](../_index.md) [back][ref] [^note]\n\n"
        f"[^note]: {note} [inside](../)\n\n[ref]: ../#intro\n")
    log = build_site(site, temp, hugo)
    if "unresolved site link" in log:
        raise ValueError(f"directory or footnote produced a diagnostic: {log}")
    for prefix in ("", "v1/"):
        public = site / "public" / prefix / "chapter"
        html = (public / "lesson/index.html").read_text()
        md = (public / "lesson/index.md").read_text()
        bundle = (public / "llms-full.txt").read_text()
        base = f"/manual/{prefix}"
        for text, path in (("up", "chapter/"), ("here", "chapter/lesson/"),
                           ("query", "chapter/?mode=1#intro"), ("root", "")):
            if f'href="{base}{path}">{text}</a>' not in html or f"[{text}]({base}{path})" not in md:
                raise ValueError(f"{prefix}lesson: {text} must target {base}{path} in HTML and Markdown")
        if (f"[^note]: {note} [inside]({base}chapter/)" not in md
                or f"[ref]: {base}chapter/#intro" not in md or md.strip() not in bundle):
            raise ValueError(f"{prefix}lesson: keep footnote text and rewrite its links in Markdown and LLMS")


def check_markdown_only_links(temp: Path, hugo: str) -> None:
    """An authored Markdown page owns missing links when it has no HTML output."""
    site = temp / "markdown-only"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    (docs / "_index.md").write_text("---\ntitle: Docs\noutputs: [markdown, LLMSFULL]\n---\n")
    page = docs / "page.md"
    examples = (FIXTURE / "markdown-only/page.md").read_text()
    page.write_text(examples)
    shortcodes = site / "layouts/_shortcodes"
    shortcodes.mkdir(parents=True)
    (shortcodes / "probe.html").write_text(
        '{{ .Page.Site.Store.Add "calls" 1 }}{{ $n := .Page.Site.Store.Get "calls" }}'
        '{{ warnf "md-only-shortcode-call %d" $n }}component-call-{{ $n }}')
    # An alternate HTML shell that omits its body must keep authority over it.
    (site / "layouts/docs").mkdir()
    (site / "layouts/docs/page.mirror.html").write_text("{{ .Title }}")
    (docs / "mirror.md").write_text("---\ntitle: Mirror\noutputs: [mirror, markdown]\n---\n[hidden](html-owner-missing.md)\n")

    def build(mode, *, expect_error=False):
        (site / "hugo.yaml").write_text(
            'baseURL: https://md.example.org/\ntheme: oink\n'
            'disableKinds: [home, taxonomy, term, RSS, sitemap, "404"]\n'
            'outputFormats: {mirror: {mediaType: text/html, path: mirror}}\n'
            f'outputs: {{page: [markdown], section: [markdown]}}\nparams: {{links: {{missing: {mode}}}}}\n')
        log = build_site(site, temp, hugo, expect_error=expect_error)
        if re.findall(r"md-only-shortcode-call (\d+)", log) != ["1"]:
            raise ValueError(f"markdown-only {mode}: the body must execute its shortcode once\n{log}")
        return sorted(re.findall(r"^(?:WARN|ERROR)\s+(unresolved site link [^\n]+)$", log, re.M))

    if build("error"):
        raise ValueError("markdown-only: code, images and unused definitions must stay quiet")
    # With only this bad link in the site, compare the Markdown owner with Goldmark's render hook.
    titled = docs / "titled.md"
    for formats in ("markdown", "HTML, markdown"):
        titled.write_text(f'---\ntitle: Titled\noutputs: [{formats}]\n---\n[read](gone.md "Use `apt`")\n')
        actual = build("error", expect_error=True)
        if actual != ['unresolved site link "gone.md" in docs/titled.md']:
            raise ValueError(f"{formats}: incorrect diagnostic for a link with backticks in its title: {actual}")
    titled.unlink()
    page.write_text(examples + '\n[bad](typo.md) [again](typo\\.md) [also][SHARED]\n\n'
                    '[text][full] [collapsed][] [shortcut]\n\n![literal [live](live.md)]\n\n'
                    '> [quoted-bad](\n>   quoted-typo.md) [paren-bad](paren-typo.md (a \\) b))\n')
    (docs / "other.md").write_text("---\ntitle: Other owner\n---\n[bad](typo.md)\n")
    expected = sorted([f'unresolved site link "{dest}.md" in docs/page.md'
                       for dest in ("typo", "shared", "reference", "collapsed", "shortcut", "live",
                                    "quoted-typo", "paren-typo")]
                      + ['unresolved site link "typo.md" in docs/other.md'])
    for mode in ("error", "warn", "ignore"):
        actual = build(mode, expect_error=mode == "error")
        if actual != ([] if mode == "ignore" else expected):
            raise ValueError(f"markdown-only {mode}: incorrect owner diagnostics: {actual}")
    published = site / "public/docs"
    body = (published / "page/index.md").read_text().strip()
    if ("component-call-1" not in body or "[bad](typo.md)" not in body
            or body not in (published / "llms-full.txt").read_text()):
        raise ValueError("markdown-only: the page and its bundle must keep the same authored links")


def check_plain(temp: Path, hugo: str) -> None:
    """One version and one language. A published address keeps its address:
    an alias and a relative URL resolve without being replaced by another
    page, even when a slug publishes a different page there. Only a route
    written from the root names a Markdown output. A dead link names its
    page only when that page's source holds it, and nothing else."""
    site = temp / "plain"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    (site / "hugo.yaml").write_text(
        "baseURL: https://plain.example.org/\ntheme: oink\n"
        "outputs: {section: [HTML, markdown, print, LLMSFULL], page: [HTML, markdown]}\n"
        "params:\n  footer_center_info: '[Center](/no-center/)'\n"
        "  ui:\n    command_palette:\n      commands: [{id: bare, title: Bare, url: docs/index.md}]\n")
    (docs / "_index.md").write_text("---\ntitle: Docs\n---\n")
    nested = "a(b(c(d))).md"
    deeper = "文(a()(b(c(d(e))))).md"
    for filename, slug in ((nested, "nested-target"), (deeper, "deep-target")):
        (docs / filename).write_text(f"---\ntitle: Destination\nslug: {slug}\n---\n")
    (docs / "parentheses.md").write_text(
        "---\ntitle: Parentheses\n---\n"
        f"[three]({nested})[deeper]({deeper}) [escaped](a\\(b\\(c\\(d\\)\\)\\).md)\n\n"
        f'[defined][ref]\n\n[ref]: {nested} "title"\n\n`[code]({nested})`\n\n'
        f"```md\n[fenced]({nested})\n```\n")
    (docs / "guide.md").write_text("---\ntitle: Guide\naliases: [/docs/old-guide/]\n---\n")
    # The alias of one page and the slug of another claim the same address,
    # and a slug moves a page away from the address its file name suggests.
    (docs / "claimant.md").write_text("---\ntitle: Claimant\naliases: [/docs/landing/]\n---\n")
    (docs / "owner.md").write_text("---\ntitle: Owner\nslug: landing\n---\n")
    (docs / "path.md").write_text("---\ntitle: Moved\nslug: moved\n---\n")
    (docs / "target.md").write_text("---\ntitle: Destination\nslug: path\n---\n")
    (docs / "links.md").write_text(
        "---\ntitle: Links\n---\n"
        "[alias](/docs/old-guide/) [relative](../guide/) [dead](/docs/nope/) "
        "[output](/docs/index.md) [source](index.md) [claimed](/docs/landing/) [browser](../path/)\n\n"
        "A\x00B is kept beside [sibling](guide.md).\n\n[implicit](/v1.0.0/docs/guide/)\n\n"
        "[multiline](\n  /inline-dead/) and [reference][dead-ref]\n\n[dead-ref]:\n  /ref-dead/\n\n"
        "```markdown\n[Footer example](/no-center/)\n```\n\n"
        r"<https://example.net/a\_b>" "\n")
    log = build_site(site, temp, hugo)
    missing = sorted(line.split("WARN", 1)[-1].strip() for line in log.splitlines() if "unresolved site link" in line)
    if missing != ['unresolved site link "/docs/nope/" in docs/links.md',
                   'unresolved site link "/inline-dead/" in docs/links.md', 'unresolved site link "/no-center/"',
                   'unresolved site link "/ref-dead/" in docs/links.md',
                   'unresolved site link "/v1.0.0/docs/guide/" in docs/links.md']:
        raise ValueError(f"plain site: unexpected missing-link diagnostics: {missing}")
    page = (site / "public/docs/links/index.html").read_text(encoding="utf-8")
    if r'<a href="https://example.net/a\_b">https://example.net/a\_b</a>' not in unquote(page):
        raise ValueError("plain site: a backslash inside an absolute autolink is literal")
    for anchor in ('<a href="/docs/old-guide/">alias</a>', '<a href="/docs/guide/">relative</a>',
                   '<a href="/docs/nope/" data-td-link="missing">dead</a>', '<a href="/docs/index.md">output</a>',
                   '<a href="/docs/">source</a>', '<a href="/docs/landing/">claimed</a>',
                   '<a href="/docs/path/">browser</a>', '<a href="/v1.0.0/docs/guide/" data-td-link="missing">implicit</a>'):
        if anchor not in page:
            raise ValueError(f"plain site: expected {anchor}")
    for address, title in (("docs/landing", "Owner"), ("docs/path", "Destination")):
        if f"<title>{title}" not in (site / "public" / address / "index.html").read_text(encoding="utf-8"):
            raise ValueError(f"plain site: {address} should publish {title}")
    html = (site / "public/docs/parentheses/index.html").read_text()
    for label, slug in (("three", "nested-target"), ("deeper", "deep-target"),
                        ("escaped", "nested-target"), ("defined", "nested-target")):
        if not re.search(rf'<a href="/docs/{slug}/"(?: title="title")?>{label}</a>', html):
            raise ValueError(f"parentheses: HTML target for {label}")
    for output in ("docs/parentheses/index.md", "docs/llms-full.txt"):
        exported = (site / "public" / output).read_text()
        for expected in ("[three](/docs/nested-target/)[deeper](/docs/deep-target/)",
                         "[escaped](/docs/nested-target/)", '[ref]: /docs/nested-target/ "title"',
                         f"`[code]({nested})`", f"```md\n[fenced]({nested})\n```"):
            if expected not in exported:
                raise ValueError(f"{output}: expected {expected}")
    commands = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', page, re.S)[1])["commands"]
    if [command["url"] for command in commands] != ["/docs/"]:
        raise ValueError(f"plain site: a configured path without a leading slash is a page: {commands}")
    exported = (site / "public/docs/links/index.md").read_text(encoding="utf-8")
    if "A\x00B is kept beside [sibling](/docs/guide/)." not in exported:
        raise ValueError("plain site: the export must rewrite the link and keep every other byte")
    _, errors = scan(site / "public", None, "https://plain.example.org/")
    if not any("docs/links/index.html" in e and "unresolved site link /docs/nope/" in e for e in errors):
        raise ValueError("plain site: the published HTML must identify the missing body link")


class PlacedLinks(HTMLParser):
    """Each anchor with its text, address and the classes of its containers."""

    def __init__(self) -> None:
        super().__init__()
        self.stack = []
        self.anchors = []
        self.text = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.ids.add(attrs.get("id"))
        classes = {name for _, names, _ in self.stack for name in names} | set((attrs.get("class") or "").split())
        anchor = None
        if tag == "a":
            anchor = {"classes": classes, "href": attrs.get("href"), "state": attrs.get("data-td-link"), "text": ""}
            self.anchors.append(anchor)
        if tag not in VOID:
            self.stack.append((tag, set((attrs.get("class") or "").split()), anchor))

    def handle_data(self, data):
        self.text.append(({name for _, names, _ in self.stack for name in names}, data))
        for _, _, anchor in self.stack:
            if anchor is not None:
                anchor["text"] += data

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def within(self, container, prefix):
        """(text, href, state) of the links in one container, in document order."""
        return [(a["text"], a["href"], a["state"]) for a in self.anchors
                if container in a["classes"] and a["text"].startswith(prefix)]

    def text_within(self, container):
        return "".join(data for classes, data in self.text if container in classes)


def check_description_links(temp: Path, hugo: str) -> None:
    """A description's links belong to its own page, wherever it is shown.

    A description and the body that follows it hold the same destinations under
    different labels, and each place is read from its own container, so neither
    can answer for the other.
    """
    site = temp / "descriptions"
    content = site / "content"
    kinds = ("docs", "book", "blog", "swagger", "expo")
    prefixes = ("", "zh/", "v1/", "v1/zh/")
    for prefix in prefixes:
        for kind in kinds:
            file = site / f"static/{prefix}{kind}/setup/data.csv"
            file.parent.mkdir(parents=True)
            file.write_text("a,b\n")
    # Pages that a section lists although they publish no document of their own.
    drafts = {"docs": "build: {render: link}", "book": "build: {render: link}",
              "swagger": "build: {render: never}", "expo": "", "blog": ""}

    def links(place):
        return (f"[{place} part](#part) [{place} peer](peer.md) [{place} rooted](/docs/) [{place} data](data.csv) "
                f"[{place} gone](gone.md) [{place} out](https://example.net/x) [{place} bad](ftp://example.net/x)")

    # The first build publishes no Print, which renders every description again
    # and could answer for a page that lost its diagnostic.
    def config(outputs):
        (site / "hugo.yaml").write_text(f"""baseURL: https://lead.example.org/manual/
theme: oink
defaultContentVersion: v2
versions: {{v2: {{weight: 1}}, v1: {{weight: 2}}}}
languages: {{en: {{weight: 1}}, zh: {{weight: 2}}}}
taxonomies: {{author: authors}}
disableKinds: [RSS, sitemap, '404']
security: {{allowContent: ['! ^text/html$']}}
outputs: {{home: [HTML], section: [{outputs}], page: [{outputs}], term: [HTML]}}
module: {{mounts: [{{source: content, target: content, sites: {{matrix: {{versions: ['**']}}}}}}]}}
""")

    for suffix in ("", ".zh"):
        for kind in kinds:
            folder = content / kind
            folder.mkdir(parents=True, exist_ok=True)
            cards = "section_index: cards\n" if kind == "book" else ""
            (folder / f"_index{suffix}.md").write_text(f"---\ntitle: {kind}\ntype: {kind}\n{cards}cascade: {{type: {kind}}}\n"
                                                        "description: '[Index part](#part) [Index peer](peer.md)'\n---\n## Part\n")
            (folder / f"peer{suffix}.md").write_text("---\ntitle: Peer\ndate: 2026-01-01\n---\n")
            (folder / f"setup{suffix}.md").write_text(
                f"---\ntitle: Setup\ndate: 2026-01-02\nauthors: [ann]\ndescription: '{links('Lead')} [Lead lost](lost.md)'\n---\n"
                f"## Part\n\n{links('Body')}\n")
            if drafts[kind]:
                (folder / f"draft{suffix}.md").write_text(
                    f"---\ntitle: Draft\n{drafts[kind]}\nmanual_link: /{kind}/peer/\n"
                    "description: '[Draft here](#part) [Draft peer](peer.md)'\n---\n## Part\n")
        nested = content / "docs/nested"
        nested.mkdir(exist_ok=True)
        (nested / f"_index{suffix}.md").write_text(
            "---\ntitle: Nested\ndescription: '[Nested up](../peer.md) [Nested self](#own)'\n---\n## Own\n")
        author = content / "authors/ann"
        author.mkdir(parents=True, exist_ok=True)
        (author / f"_index{suffix}.md").write_text("---\ntitle: Ann\ndescription: '[Ann bio](#bio)'\n---\n## Bio\n")

    config("HTML")
    log = build_site(site, temp, hugo)

    def named(link, pages):
        found = sorted(line.split("WARN", 1)[-1].strip() for line in log.splitlines() if f'link "{link}"' in line)
        wanted = sorted(f'unresolved site link "{link}" in {kind}/{pages}{suffix}.md [{version} {language}]'
                        for kind in kinds if pages == "setup" or drafts[kind]
                        for suffix, language in (("", "en"), (".zh", "zh")) for version in ("v1", "v2"))
        if found != wanted:
            raise ValueError(f"descriptions: a dead link must name the page that wrote it: {found}")

    # Only a description holds these links, and only its own page is named.
    named("lost.md", "setup")
    named("#part", "draft")
    if 'unsupported Markdown link scheme "ftp"' not in log:
        raise ValueError(f"descriptions: an unsupported scheme lost its diagnostic: {log}")

    # A link-only placeholder has no document for its own fragment. Strict
    # resolution catches this even when the description is rendered on a list.
    with (site / "hugo.yaml").open("a") as settings:
        settings.write("params: {links: {missing: error}}\n")
    strict = build_site(site, temp, hugo, expect_error=True)
    if 'unresolved site link "#part" in docs/draft.md' not in strict:
        raise ValueError(f"descriptions: missing strict placeholder diagnostic: {strict}")

    # Print is not permalinkable. When Markdown comes first, Hugo's default
    # permalink in a Print render can name index.md even for a page with HTML.
    formats = {"reader": ["markdown", "HTML"], "mixed": ["markdown", "HTML", "print"],
               "printed": ["markdown", "print"], "paper": ["print"], "source": ["markdown"],
               "orgmode": ["HTML", "print"]}
    for suffix in ("", ".zh"):
        for slug, outputs in formats.items():
            # A description is Markdown even where the body is Org, a format
            # that a site has to allow in Hugo's security settings.
            extension, body = (("org", "* Part\n:PROPERTIES:\n:CUSTOM_ID: part\n:END:\n") if slug == "orgmode"
                               else ("md", "## Part\n"))
            (content / f"docs/{slug}{suffix}.{extension}").write_text(
                f"---\ntitle: {slug}\noutputs: {outputs}\n"
                f"description: '[{slug} self](#part) [{slug} peer](reader.md) [{slug} short](reader) "
                f"[{slug} print](printed.md) [{slug} export](/docs/reader/index.md)'\n---\n{body}")
    config("HTML, print")
    build_site(site, temp, hugo)
    public = site / "public"
    pages = {}

    def page(path):
        if path not in pages:
            pages[path] = PlacedLinks()
            pages[path].feed((public / path).read_text(encoding="utf-8"))
        return pages[path]

    def expect(path, container, prefix, wanted):
        found = page(path).within(container, prefix)
        if found != wanted:
            raise ValueError(f"{path}: .{container} must link {wanted}, got {found}")
        for text, href, state in found:
            if state or not href.startswith("/manual/"):
                continue
            address, _, fragment = href.partition("#")
            file = address.removeprefix("/manual/") + ("index.html" if address.endswith("/") else "")
            if not (public / file).is_file() or fragment and fragment not in page(file).ids:
                raise ValueError(f"{path}: {text} names {href}, which is not published")

    for prefix in prefixes:
        root = f"/manual/{prefix}"
        for kind in kinds:
            home = f"{root}{kind}/setup/"

            lead = [("Lead part", home + "#part", None), ("Lead peer", f"{root}{kind}/peer/", None),
                    ("Lead rooted", f"{root}docs/", None), ("Lead data", home + "data.csv", None),
                    ("Lead gone", home + "gone.md", "missing"), ("Lead out", "https://example.net/x", None),
                    ("Lead lost", home + "lost.md", "missing")]
            places = {f"{prefix}{kind}/setup/index.html": "lead", f"{prefix}_print/{kind}/setup/index.html": "lead",
                      f"{prefix}_print/{kind}/index.html": "lead"}
            if kind in ("docs", "book", "swagger"):
                places[f"{prefix}{kind}/index.html"] = "td-content-card__description" if kind == "book" else "td-section-index"
            index = [("Index part", f"{root}{kind}/#part", None), ("Index peer", f"{root}{kind}/peer/", None)]
            if kind != "blog":  # A blog index shows no lead.
                expect(f"{prefix}{kind}/index.html", "lead", "Index ", index)
            # A printed book opens with its cover, then the index as a chapter.
            expect(f"{prefix}_print/{kind}/index.html", "lead", "Index ", index * (2 if kind == "book" else 1))
            for place, container in places.items():
                expect(place, container, "Lead", lead)
                if "Lead bad" not in page(place).text_within(container) or "Lead bad" in "".join(a["text"] for a in page(place).anchors):
                    raise ValueError(f"{place}: an unsupported scheme keeps its text and loses its link")
                if drafts[kind] and container != "lead":
                    # Its own page does not exist, so "#part" is text; a
                    # relative destination still starts from that page.
                    expect(place, container, "Draft ", [("Draft peer", f"{root}{kind}/peer/", None)])
                    if "Draft here" not in page(place).text_within(container):
                        raise ValueError(f"{place}: a dead fragment must keep its text")
        for slug, outputs in formats.items():
            places = {f"{prefix}docs/index.html": "td-section-index", f"{prefix}_print/docs/index.html": "lead"}
            if "HTML" in outputs:
                places[f"{prefix}docs/{slug}/index.html"] = "lead"
            if "print" in outputs:
                places[f"{prefix}_print/docs/{slug}/index.html"] = "lead"
            wanted = []
            if "HTML" in outputs or "print" in outputs:
                path = f"docs/{slug}/" if "HTML" in outputs else f"_print/docs/{slug}/"
                wanted.append((f"{slug} self", root + path + "#part", None))
            wanted.extend([(f"{slug} peer", root + "docs/reader/", None),
                           (f"{slug} short", root + "docs/reader/", None),
                           (f"{slug} print", root + "_print/docs/printed/", None),
                           (f"{slug} export", root + "docs/reader/index.md", None)])
            for place, container in places.items():
                expect(place, container, slug + " ", wanted)
                if f"{slug} self" not in page(place).text_within(container):
                    raise ValueError(f"{place}: the self link must keep its text for {slug}")
        up = [("Nested up", f"{root}docs/peer/", None), ("Nested self", f"{root}docs/nested/#own", None)]
        expect(f"{prefix}docs/index.html", "td-section-index", "Nested ", up)
        expect(f"{prefix}docs/nested/index.html", "lead", "Nested ", up)
        expect(f"{prefix}authors/ann/index.html", "td-author-profile__description", "Ann ",
               [("Ann bio", f"{root}authors/ann/#bio", None)])
        # Plain summaries keep the authored text and take no part in this.
        for listing in ("blog", "expo"):
            if any(a["text"].startswith("Lead") for a in page(f"{prefix}{listing}/index.html").anchors):
                raise ValueError(f"{prefix}{listing}: a plain summary must not gain links")


def check_static_directories(temp: Path, hugo: str) -> None:
    for aliases in (True, False):
        site = temp / f"static-aliases-{aliases}"
        docs = site / "content/docs"
        docs.mkdir(parents=True)
        (site / "hugo.yaml").write_text(f"""baseURL: https://example.org/sub/
theme: oink
disableAliases: {str(not aliases).lower()}
params: {{links: {{missing: error}}}}
outputs: {{page: [HTML, markdown]}}
module:
  mounts:
    - {{source: static, target: static}}
    - {{source: downloads, target: static/mounted}}
""")
        for file in ("static/tools/index.html", "downloads/extra/index.html", "downloads/empty/other.txt"):
            path = site / file
            path.parent.mkdir(parents=True)
            path.write_text("Static fixture")
        (docs / "guide.md").write_text("---\ntitle: Guide\naliases: [/retired/]\n---\n")
        links = {
            "directory": ("/tools/", "/sub/tools/"),
            "file": ("/tools/index.html", "/sub/tools/index.html"),
            "mounted": ("/mounted/extra/?q=1#part", "/sub/mounted/extra/?q=1#part"),
            "deployed": ("/sub/mounted/extra/", "/sub/mounted/extra/"),
            "relative": ("../../tools/", "../../tools/"),
        }
        if aliases:
            links["alias"] = ("/retired/", "/sub/retired/")
        reader = docs / "read.md"
        reader.write_text("---\ntitle: Read\n---\n" + "\n\n".join(
            f"[{name}]({value})" for name, (value, _) in links.items()))
        build_site(site, temp, hugo)
        public = site / "public"
        if (public / "retired/index.html").is_file() != aliases:
            raise ValueError(f"{site.name}: unexpected alias artifact")
        for file in ("tools/index.html", "mounted/extra/index.html"):
            if (public / file).read_text() != "Static fixture":
                raise ValueError(f"{site.name}: wrong static file at {file}")
        html = (public / "docs/read/index.html").read_text()
        markdown = (public / "docs/read/index.md").read_text()
        for label, (_, href) in links.items():
            if f'<a href="{href}">{label}</a>' not in html or f"[{label}]({href})" not in markdown:
                raise ValueError(f"{site.name}: {label} did not resolve to {href}")

        missing = ["/mounted/empty/"] if aliases else ["/retired/", "/mounted/empty/"]
        reader.write_text(reader.read_text() + "\n\n" + " ".join(f"[missing]({url})" for url in missing))
        log = build_site(site, temp, hugo, expect_error=True)
        for url in missing:
            if f'unresolved site link "{url}" in docs/read.md' not in log:
                raise ValueError(f"{site.name}: missing strict diagnostic for {url}")


def check_default_directories(temp: Path, hugo: str) -> None:
    """Exercise both default prefixes, an environment override and a static mount."""
    site = temp / "default-directories"
    for folder in ("content/docs", "config/_default", "config/production", "files/tool"):
        (site / folder).mkdir(parents=True)
    (site / "hugo.toml").write_text("""baseURL = "https://example.org/manual/"
theme = "oink"
defaultContentRole = "reader"
defaultContentRoleInSubdir = true
defaultContentVersion = "v2"
defaultContentVersionInSubdir = true
[roles.reader]
weight = 1
[versions.v2]
weight = 1
[versions.v1]
weight = 2
[params]
offline_search = true
[params.ui]
version_link = true
""")
    (site / "config/_default/module.toml").write_text(
        '[[mounts]]\nsource = "files"\ntarget = "static/download"\n')
    (site / "config/production/hugo.toml").write_text("disableAliases = true\n")
    (site / "files/tool/index.html").write_text("Static")
    (site / "content/docs/page.md").write_text(
        "---\ntitle: Reader\naliases: [/old/]\n---\n[tool](/download/tool/) [old](/old/)\n")
    log = build_site(site, temp, hugo)
    public = site / "public"
    expected = "https://example.org/manual/reader/v2/docs/page/"
    html = (public / "reader/v2/docs/page/index.html").read_text()
    manifest = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', html, re.S)[1])
    pins = [row["url"] for row in manifest["actions"] if row["id"] == "copy_version_link"]
    if pins != [expected]:
        raise ValueError(f"default edition link must contain each directory once: {pins}")
    indexes = [p.relative_to(public) for p in public.rglob("offline-search-index.*.json")]
    if not indexes or any(p.parts[0] != "reader" for p in indexes):
        raise ValueError(f"default role search escaped its directory: {indexes}")
    if (not (public / "download/tool/index.html").exists()
            or '<a href="/manual/download/tool/">tool</a>' not in html):
        raise ValueError("a static mount from split project configuration was lost")
    if ('unresolved site link "/old/"' not in log or (public / "reader/v2/old/index.html").exists()
            or role_path_errors(log)):
        raise ValueError(f"unexpected disabled alias or role diagnostic:\n{log}")


def check_independent_archive(temp: Path, hugo: str) -> None:
    site = temp / "independent"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    public = site / "public"
    (site / "hugo.yaml").write_text(f"""baseURL: {BASE}manual/
theme: oink
languages: {{en: {{weight: 1}}, zh: {{weight: 2}}}}
menus:
  main:
    - {{name: Service, url: /service/}}
    - {{name: Deployed, url: /manual/service/?from=menu#start}}
    - {{name: More, identifier: group}}
    - {{name: Guide, pageRef: /docs/guide, parent: group}}
    - {{name: English blog, pageRef: /blog}}
params:
  links: {{missing: error}}
  versions:
    - {{version: latest, url: /manual/docs/}}
    - {{version: old, url: /manual/v1.0.0/}}
    - {{version: old-zh, url: 'https://VERSIONS.example.org/manual/zh/classic/'}}
    - {{version: foreign, url: 'https://other.example.org/manual/zh/classic-next/'}}
    - {{version: invalid, url: 'ftp://versions.example.org/manual/zh/classic-next/'}}
  ui:
    page_context_menu:
      links: [{{name: Index action, url: llms.txt}}]
    command_palette:
      commands:
        - {{id: old, title: Old, url: manual/v1.0.0/docs/guide/}}
        - {{id: classic, title: Classic, url: 'manual/zh/classic/guide/?q=1#install'}}
outputs: {{home: [HTML, LLMS], page: [HTML, markdown]}}
""")
    archived = "/manual/v1.0.0/docs/guide/"
    directory = "/manual/zh/classic"
    guide = directory + "/guide/"
    # The literal GetPage hits this source before the deployment and language
    # prefixes have even been stripped. Its sibling prefix is still local.
    for name in ("classic", "classic-next"):
        shadow = site / "content/manual/zh" / name
        shadow.mkdir(parents=True)
        for lang in ("en", "zh"):
            (shadow / f"guide.{lang}.md").write_text("---\ntitle: Local guide\nslug: local-guide\n---\n")
    shadow = site / "content/classic"
    shadow.mkdir()
    (shadow / "manual.zh.md").write_text("---\ntitle: Local manual\nslug: translated\n---\n")
    static = site / "static"
    for file in ("v1.0.0/docs/guide/index.html", "docs/reader/files/spec.pdf", "zh/docs/reader/files/spec.pdf",
                 "shared/notes.md", "icon.svg", "key"):
        target = static / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("fixture")
    body = f"""---
title: Reader
---
[Key](/key) [Host script](/install.sh) [This manual](/manual/docs/guide.md)\n\n[Old guide]({archived}?q=1#install) [Old ZH]({guide}) [Archive query]({guide}?q=1#install)

[Archive root]({directory}) [Translated shadow]({directory}/manual/?q=1#x) [Adjacent]({directory}-next/guide/)

[Enter archive]({directory}-next/%2e%2e/classic/guide/?q=1#install) [Leave archive]({directory}/../classic-next/guide/)

{{{{< badge text="Old badge" link="{archived}" >}}}} {{{{< badge text="Old ZH badge" link="{guide}" >}}}}

{{{{< badge text="Service" link="/service/" >}}}} {{{{< badge text="Subapp" link="app/?mode=1#run" >}}}} {{{{< badge text="Parent service" link="../service/" >}}}} {{{{< badge text="Local manual" link="manual/local/" >}}}}

[PDF](files/spec.pdf) {{{{< badge text="Badge PDF" link="files/spec.pdf" >}}}}

{{{{< badge text="Icon" link="/manual/icon.svg" >}}}} [Shared](/shared/notes.md)

[Telephone](tel:+12025550123)

[Legacy transport](gopher://example.org/guide)
"""
    for lang in ("en", "zh"):
        (docs / f"guide.{lang}.md").write_text("---\ntitle: Current guide\n---\n")
        (docs / f"reader.{lang}.md").write_text(body)
    (site / "content/blog").mkdir()
    (site / "content/blog/_index.md").write_text("---\ntitle: English blog\n---\n")
    log = build_site(site, temp, hugo)
    for prefix in ("", "zh/"):
        page = unescape((public / prefix / "docs/reader/index.html").read_text())
        md = (public / prefix / "docs/reader/index.md").read_text()
        if prefix and 'href="/manual/zh/"' not in next(
                tag for tag in re.findall(r"<a [^>]+>", page) if 'data-td-navbar-label="English blog"' in tag):
            raise ValueError("missing menu pageRef must link to the language home")
        for label, href in (("Key", "/manual/key"), ("Host script", "/install.sh"), ("This manual", f"/manual/{prefix}docs/guide/"), ("Old guide", archived + "?q=1#install"), ("Old badge", archived),
                            ("Old ZH", guide), ("Archive query", guide + "?q=1#install"), ("Old ZH badge", guide),
                            ("Archive root", directory), ("Translated shadow", directory + "/manual/?q=1#x"),
                            ("Adjacent", f"/manual/{prefix}manual/zh/classic-next/local-guide/"),
                            ("Enter archive", directory + "-next/%2e%2e/classic/guide/?q=1#install"),
                            ("Leave archive", f"/manual/{prefix}manual/zh/classic-next/local-guide/"),
                            ("Service", "/manual/service/"), ("Subapp", "app/?mode=1#run"),
                            ("Parent service", "../service/"), ("Local manual", "manual/local/"),
                            ("PDF", "files/spec.pdf"), ("Badge PDF", "files/spec.pdf"),
                            ("Icon", "/manual/icon.svg"), ("Shared", "/manual/shared/notes.md"),
                            ("Telephone", "tel:+12025550123")):
            if (not re.search(r'href="' + re.escape(href) + r'"[^>]*>' + label + r'</a>', page)
                    or (f"[{label}]({href})" not in md and f"[**{label}**]({href})" not in md)):
                raise ValueError(f"independent {prefix}reader: {label} should link to {href} in HTML and Markdown")
        if ("unsupported Markdown link scheme" not in log or "<p>Legacy transport</p>" not in page
                or "#ZgotmplZ" in page):
            raise ValueError("independent site: an unsupported scheme should warn and keep its label")
        index = (public / prefix / "llms.txt").read_text()
        for label, suffix in (("Service", ""), ("Deployed", "?from=menu#start")):
            href = f"/manual/{prefix}service/{suffix}"
            if f'href="{href}"' not in page or f"- [{label}]({BASE.rstrip('/')}{href})" not in index:
                raise ValueError(f"independent {prefix}menu: expected {label} at {href} in HTML and LLMS")
        commands = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', page, re.S)[1])["commands"]
        if not re.search(r'href="' + f'/manual/{prefix}llms.txt' + r'"[^>]*>\s*<i[^>]*></i><span>Index action</span>', page):
            raise ValueError(f"independent {prefix}menu: page action should open its site's LLMS index")
        if [command["url"] for command in commands] != [archived, guide + "?q=1#install"] or "[More](" in index:
            raise ValueError(f"independent {prefix}menu: check archive command or empty LLMS group")

    # Hugo accepts a root-mounted download in strict mode. Its file can
    # come from a module or a static mount. The artifact establishes existence.
    (public / "shared/notes.md").unlink()
    _, errors = scan(public, None, BASE + "manual/")
    if not any("missing Markdown file /manual/shared/notes.md" in error for error in errors):
        raise ValueError("the output check must catch a missing root-mounted Markdown download")

    # A relative source reference needs a published page or resource.
    for name, policy in (("draft", "draft: true"), ("future", "publishDate: 2099-01-01"),
                         ("expired", "expiryDate: 2000-01-01")):
        (docs / f"{name}.md").write_text(f"---\ntitle: {name}\n{policy}\n---\n")
    sources = ("draft.md", "future.md", "expired.md", "typo.markdown")
    (docs / "broken.md").write_text("---\ntitle: Broken\n---\n" + " ".join(f"[{s}]({s})" for s in sources)
                                   + '\n\n{{< badge text="Missing" link="badge-missing.md" >}}\n')
    log = build_site(site, temp, hugo, expect_error=True)
    for source in (*sources, "badge-missing.md"):
        if f'unresolved site link "{source}" in docs/broken.md' not in log:
            raise ValueError(f"strict independent site: missing source diagnostic for {source}\n{log}")


def check_language_peers(temp: Path, hugo: str) -> None:
    """Languages are peers even when their home pages are not translations
    of each other, as when each language publishes a different edition."""
    site = temp / "editions"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    config = site / "hugo.yaml"
    config.write_text("baseURL: https://editions.example.org/\ntheme: oink\n"
                      "defaultContentLanguage: en\nparams: {links: {missing: error}}\n"
                      "languages:\n  en: {weight: 1}\n  zh: {weight: 2}\n")
    (site / "content/_index.md").write_text("---\ntitle: Second edition\ntranslationKey: second\n---\n")
    (site / "content/_index.zh.md").write_text("---\ntitle: First edition\ntranslationKey: first\n---\n")
    for name in ("_index.md", "_index.zh.md"):
        (docs / name).write_text("---\ntitle: Docs\n---\n")
    (docs / "page.md").write_text("---\ntitle: Page\naliases: [/former/]\noutputs: [HTML, markdown]\n---\n")
    (docs / "reader.zh.md").write_text(
        "---\ntitle: Reader\noutputs: [HTML, markdown]\n---\n"
        "[root page](/docs/page/?show=1#note) [alias](/former/) "
        "[document](/docs/page/index.md) [local](/docs/)\n")
    build_site(site, temp, hugo)
    html = (site / "public/zh/docs/reader/index.html").read_text()
    markdown = (site / "public/zh/docs/reader/index.md").read_text()
    for label, href in (("root page", "/docs/page/?show=1#note"), ("alias", "/former/"),
                        ("document", "/docs/page/index.md"), ("local", "/zh/docs/")):
        if f'<a href="{href}">{label}</a>' not in html or f'[{label}]({href})' not in markdown:
            raise ValueError(f"language peer: {label} must resolve to {href} in HTML and Markdown")
    for path, target in (("docs/index.html", "/zh/docs/"), ("docs/page/index.html", "/zh/")):
        page = (site / "public" / path).read_text(encoding="utf-8")
        actions = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', page, re.S)[1])["actions"]
        languages = [option["url"] for action in actions if action["id"] == "switch_language" for option in action["options"]]
        if languages != ["/" + path.removesuffix("index.html"), target]:
            raise ValueError(f"editions {path}: language menu lost a language: {languages}")
    head = (site / "public/docs/index.html").read_text(encoding="utf-8")
    if ('hreflang="zh" href="https://editions.example.org/zh/docs/"' not in head
            or 'hreflang="x-default" href="https://editions.example.org/docs/"' not in head):
        raise ValueError("editions: a translated section lost its hreflang or x-default")
    # Putting every language in a subdirectory removes the root address.
    config.write_text(config.read_text() + "defaultContentLanguageInSubdir: true\n")
    log = build_site(site, temp, hugo, expect_error=True)
    if 'unresolved site link "/docs/page/?show=1#note"' not in log:
        raise ValueError("an unpublished root address must remain missing")


def check_published_translations(temp: Path, hugo: str) -> None:
    """Cross editions and hosts using the addresses Hugo actually writes."""
    site = temp / "published"
    docs = site / "shared/docs"
    archive = site / "archive/docs"
    docs.mkdir(parents=True)
    archive.mkdir(parents=True)
    (site / "hugo.yaml").write_text(
        "theme: oink\ndefaultContentLanguage: en\ndefaultContentVersion: v2\n"
        "versions: {v2: {weight: 1}, v1: {weight: 2}}\nlanguages:\n"
        "  en: {baseURL: 'https://en.example.org/site/', weight: 1}\n"
        "  zh: {baseURL: 'https://zh.example.org/manual/', weight: 2}\n"
        "outputs: {home: [HTML, LLMS, NAVJSON], page: [HTML, markdown, print]}\n"
        "params: {offline_search: true, ui: {translation_notice: zh}}\n"
        "module:\n  mounts:\n"
        "    - {source: archive, target: content, sites: {matrix: {versions: [v1]}}}\n"
        "    - {source: shared, target: content, sites: {matrix: {versions: [v1, v2]}}}\n")
    for lang in ("en", "zh"):
        (docs / f"_index.{lang}.md").write_text("---\ntitle: Manual\noutputs: [HTML, LLMSFULL]\n---\n")
    slug = quote("指南")
    body = ("[peer](/zh/docs/指南/?q=1#anchor)\n\n"
            f"[encoded](/zh/docs/{slug}/index.md)\n\n"
            "[print](/zh/_print/docs/指南/)\n\n[relative](../guide/)\n")
    (docs / "source.en.md").write_text("---\ntitle: Topic\nslug: guide\n---\n")
    (docs / "source.zh.md").write_text("---\ntitle: 中文\nslug: 指南\nlastmod: 2024-06-01\n"
                                      "sitemap: {priority: 0, changefreq: weekly}\n---\n正文。\n")
    (docs / "reader.en.md").write_text("---\ntitle: Reader\n---\n" + body)
    (docs / "reader.zh.md").write_text("---\ntitle: 读者\nsitemap: {disable: true}\n---\n")
    for name, policy in (("link", "build: {render: link}"), ("raw", "outputs: [markdown]")):
        (docs / f"{name}.en.md").write_text("---\ntitle: English peer\n---\nText.\n")
        (docs / f"{name}.zh.md").write_text("---\ntitle: 中文页面\n---\n正文。\n")
        (archive / f"{name}.zh.md").write_text(f"---\ntitle: Old {name}\n{policy}\n---\nArchived text.\n")
    (archive / "v1only.en.md").write_text("---\ntitle: V1 only\n---\nText.\n")
    (archive / "v1only.zh.md").write_text("---\ntitle: V1 专属\nlastmod: 2024-06-01\nsitemap: {priority: 0, changefreq: weekly}\n---\n正文。\n")
    (archive / "v1link.en.md").write_text("---\ntitle: V1 link peer\n---\nText.\n")
    (archive / "v1link.zh.md").write_text("---\ntitle: V1 链接\nbuild: {render: link}\n---\n正文。\n")
    log = build_site(site, temp, hugo)
    if "unresolved site link" in log:
        raise ValueError(f"published page address reported missing:\n{log}")
    public = site / "public"
    for edition in ("", "v1/"):
        target = f"https://zh.example.org/manual/{edition}"
        docs_en = public / "en" / edition / "docs"
        html = (docs_en / "reader/index.html").read_text()
        md = (docs_en / "reader/index.md").read_text()
        for label, href in (("peer", f"{target}docs/{slug}/?q=1#anchor"),
                            ("encoded", f"{target}docs/{slug}/index.md"),
                            ("print", f"{target}_print/docs/{slug}/"),
                            ("relative", f"/site/{edition}docs/guide/")):
            if f'href="{href}">{label}</a>' not in html or f"[{label}]({href})" not in md:
                raise ValueError(f"published {edition}{label}: expected {href} in HTML and Markdown")
    v1link_page = (public / "en/v1/docs/v1link/index.html").read_text()
    v1link_tags = PageLinks()
    v1link_tags.feed(v1link_page)
    if ([a["hreflang"] for tag, a in v1link_tags.tags if tag == "link" and "hreflang" in a] != ["en"]
            or "td-page-meta__translation" in v1link_page):
        raise ValueError("v1link: an unpublished HTML peer is advertised as a translation")
    for name in ("link", "raw"):
        page = (public / f"en/v1/docs/{name}/index.html").read_text()
        tags = PageLinks()
        tags.feed(page)
        canonicals = [a["href"] for tag, a in tags.tags if tag == "link" and a.get("rel") == "canonical"]
        alternates = [a["hreflang"] for tag, a in tags.tags if tag == "link" and "hreflang" in a]
        if canonicals != [f"https://en.example.org/site/docs/{name}/"] or alternates or 'td-page-meta__translation' in page:
            raise ValueError(f"{name}: non-canonical v1 page failed to consolidate to v2 or leaked alternates")
        actions = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', page, re.S)[1])["actions"]
        options = next(a["options"] for a in actions if a["id"] == "switch_language")
        if options[1]["url"] != "https://zh.example.org/manual/v1/":
            raise ValueError(f"{name}: language switch should open the archived Chinese home")
        current = (public / f"zh/docs/{name}/index.html").read_text()
        if not re.search(r'data-td-version-home[^>]*href="/manual/v1/"', current):
            raise ValueError(f"{name}: version switch should open the archived Chinese home")
        if 'aria-label="版本"' not in current or '"title":"版本"' not in current:
            raise ValueError("the version controls should use the page language")
    published = public / "zh/v1"
    indexed = json.loads(next((public / "zh").glob("offline-search-index.v1.zh.*.json")).read_text())
    titles = {record["title"] for record in indexed}
    if "中文" not in titles or titles.intersection({"Old raw", "Old link"}):
        raise ValueError("reader search must list published HTML documents")
    for path in ("llms.txt", "docs/llms-full.txt", "navigation.json"):
        text = (published / path).read_text()
        if "/v1/docs/link/index.md" in text or "/v1/docs/raw/index.md" not in text:
            raise ValueError(f"{path}: expose the Markdown document only when Hugo wrote it")

    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
    zh = ElementTree.parse(published / "sitemap.xml")
    prefix = "https://zh.example.org/manual/v1/docs/"
    urls = {u.findtext("s:loc", namespaces=ns): u for u in zh.findall("s:url", ns)}
    if (prefix + "link/" in urls or prefix + "reader/" in urls or prefix + slug + "/" in urls
            or prefix + "raw/index.md" not in urls or prefix + "v1only/" not in urls):
        raise ValueError("sitemap: list self-canonical published URLs and honour opt-outs and version canonicals")
    v1only_node = urls[prefix + "v1only/"]
    if (v1only_node.findtext("s:priority", namespaces=ns) != "0" or v1only_node.findtext("s:changefreq", namespaces=ns) != "weekly"
            or not v1only_node.findtext("s:lastmod", namespaces=ns).startswith("2024-06-01")):
        raise ValueError("sitemap: preserve Hugo's priority, change frequency and last modification")
    zh_v2 = ElementTree.parse(public / "zh/sitemap.xml")
    v2_urls = {u.findtext("s:loc", namespaces=ns): u for u in zh_v2.findall("s:url", ns)}
    if "https://zh.example.org/manual/docs/" + slug + "/" not in v2_urls:
        raise ValueError("v2 sitemap: missing canonical current-edition guide")
    en = ElementTree.parse(public / "en/v1/sitemap.xml")
    alternates = {(tag.attrib["hreflang"], tag.attrib["href"]) for tag in en.findall(".//x:link", ns)}
    if (("zh", prefix + "v1only/") not in alternates
            or ("x-default", "https://en.example.org/site/v1/docs/v1only/") not in alternates
            or any(href in {h for _, h in alternates} for href in (prefix + "link/", prefix + "raw/index.md", prefix + "reader/", prefix + "v1link/", prefix + slug + "/"))):
        raise ValueError("sitemap: alternate languages must lead only to self-canonical, indexable HTML")

    # The Chinese edition still has HTML articles when its home publishes only Markdown.
    (site / "archive/_index.zh.md").write_text("---\ntitle: Archive\noutputs: [markdown]\n---\n")
    build_site(site, temp, hugo)
    for rel, action_id, expected in (("en/v1/docs/raw", "switch_language", ["en"]),
                                    ("zh/docs/raw", "switch_version", ["v2"]),
                                    ("en/v1/docs/guide", "switch_language", ["en", "zh"])):
        html = (public / rel / "index.html").read_text()
        actions = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', html, re.S)[1])["actions"]
        options = next(a["options"] for a in actions if a["id"] == action_id)
        if [o["id"] for o in options] != expected:
            raise ValueError(f"{rel}: only offer {action_id} destinations with an HTML peer or home")


def check_complement_collections(temp: Path, hugo: str) -> None:
    """Lend v2 documents to v1. Check the published indexes on both sides."""
    site = temp / "collections"
    site.mkdir()
    (site / "hugo.yaml").write_text("""baseURL: https://collections.example.org/manual/
theme: oink
defaultContentVersion: v2
defaultContentVersionInSubdir: true
versions: {v1: {weight: 2}, v2: {weight: 1}}
outputs: {home: [HTML, LLMS], section: [HTML, RSS], page: [HTML, markdown]}
services: {rss: {limit: 5}}
taxonomies: {tag: tags, series: series}
menus: {main: [{name: Tags, pageRef: /tags}]}
params:
  ui: {backlinks: true, blog_index_toggle: true, blog_index_size: 1}
module:
  mounts:
    - {source: lender, target: content, sites: {matrix: {versions: [v2]}, complements: {versions: [v1]}}}
    - {source: archive, target: content, sites: {matrix: {versions: [v1]}}}
    - {source: common, target: content, sites: {matrix: {versions: [v1, v2]}}}
""")

    def page(path, title, fields="", body=""):
        source = site / (path + ".md")
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(f"---\ntitle: {title}\n{fields}\n---\n\n{body}\n")

    for section in ("blog", "blog/empty", "expo", "expo/show", "expo/empty"):
        page(f"common/{section}/_index", section)
    page("common/book/_index", "Book", "outputs: [HTML, markdown]", "{{< book-toc drafts=false >}}")
    page("common/book/loan/_index", "Lender group", "sidebar_divider: true")
    page("lender/book/loan/chapter", "Lent chapter")
    page("common/book/kept/_index", "Local group", "build: {render: never}")
    page("archive/book/kept/chapter", "Local chapter")
    page("common/book/filtered/_index", "Filtered group", "sidebar_divider: true")
    page("archive/book/filtered/hidden", "Hidden chapter", "toc_hide: true")
    page("archive/book/filtered/draft", "Draft chapter", "book_status: draft")
    page("common/releases/_index", "Releases", "layout: releases")
    page("common/docs/_index", "Docs", "outputs: [HTML, markdown, LLMSFULL, RSS]")
    page("common/docs/target", "Target")
    page("common/docs/quiet", "Quiet")
    page("common/docs/local", "Local", body="[Target](/docs/target/)")
    page("archive/docs/appendix", "Appendix", "outputs: [markdown]\ntags: [Nearby, Unlisted]",
         "[Target](/docs/target/)")
    for policy in ("link", "never"):
        page(f"archive/docs/{policy}", policy, f"date: 2025-01-01\nbuild: {{render: {policy}}}\nmanual_link: /docs/target/\ntags: [Address]",
             "[Quiet](/docs/quiet/)")
    page("lender/docs/lent", "Lent guide", "tags: [Alpha, Shared, Lent]\nseries: [Course]\nseries_weight: 1",
         "[Target](/docs/target/) [Quiet](/docs/quiet/)")
    page("common/tags/shared/_index", "Shared", "type: blog")
    page("common/tags/unused/_index", "Authored empty term")
    page("lender/tags/lent/_index", "Lent term")
    page("archive/tags/_index", "Tags", "cascade:\n  - target: {path: /tags/nearby}\n    build: {list: local}\n"
         "  - target: {path: /tags/unlisted}\n    build: {list: never}\n"
         "  - target: {path: /tags/address}\n    build: {list: local, render: link}\n"
         "  - target: {path: /tags/zulu}\n    sitemap: {disable: true}")
    page("lender/tags/alpha/_index", "Current Alpha", "slug: current-alpha\nsitemap: {disable: true}")
    page("lender/tags/nearby/_index", "Current nearby", "build: {list: never}")
    for term in ("unlisted", "address", "zulu"):
        page(f"lender/tags/{term}/_index", f"Current {term}")
    page("lender/series/course/_index", "Course", "build: {list: never}")
    page("archive/blog/notes/_index", "Notes")
    page("archive/blog/notes/older", "Older", "date: 2024-01-01\ntags: [Shared, Alpha]\nseries: [Course]\n"
         "series_weight: 2\nmanual_link: /v2/docs/lent/")
    page("archive/blog/newer", "Newer", "date: 2024-02-01\ntags: [Shared, Zulu]\nseries: [Course]",
         "[Current guide](/v2/docs/lent/)")
    page("lender/blog/empty/lent", "Lent post", "date: 2025-01-01\ntags: [Alpha, Lent]\nseries: [Course]")
    page("lender/expo/empty/lent", "Lent album without photos")
    for layer, album, weight in (("archive", "local", 2), ("lender", "lent", 1)):
        directory = f"{layer}/expo/show/{album}"
        page(f"{directory}/index", album, f"weight: {weight}")
        images = site / directory / "images"
        images.mkdir()
        (images / f"{album}.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>')
    for tag in ("v1.9.0", "v1.10.0"):
        page(f"archive/releases/{tag}", tag,
             f"date: 2024-01-01\nrelease_url: https://github.com/test/project/releases/tag/{tag}")
    page("lender/releases/lent", "Lent release", "date: 2025-01-01")
    (site / "layouts").mkdir()
    (site / "layouts/home.html").write_text(
        '{{ range where .Site.Pages "Site.Home" "ne" .Site.Home }}{{ .RelPermalink }}\n{{ end }}'
        '{{ with .Site.GetPage "/tags/address" }}address={{ .RelPermalink }}{{ end }}')
    build_site(site, temp, hugo)
    public = site / "public"
    v1, v2 = "/manual/v1/", "/manual/v2/"
    loans = ("blog/empty/lent", "book/loan/chapter", "docs/lent", "expo/show/lent", "expo/empty/lent",
             "releases/lent", "tags/lent")
    raw = (public / "v1/index.html").read_text().splitlines()
    for path in loans:
        if (v2 + path + "/" not in raw or not (public / "v2" / path / "index.html").is_file()
                or (public / "v1" / path / "index.html").exists()):
            raise ValueError(f"{path}: fixture must lend the v2 page and publish it only in v2")
    for path in ("docs/link", "docs/never", "tags/address", "blog/page/3", "blog/empty/page/2"):
        if (public / "v1" / path / "index.html").exists():
            raise ValueError(f"unexpected v1 output at {path}")

    def rows(path, pattern, expected):
        actual = re.findall(pattern, (public / path / "index.html").read_text(), re.S)
        if actual != expected:
            raise ValueError(f"{path} {pattern}: expected {expected}, got {actual}")

    backlinks = r'td-shell-backlinks__item"><a href="([^"]+)"'
    rows("v1/docs/target", backlinks, [v1 + "docs/appendix/index.md", v1 + "docs/local/"])
    rows("v1/docs/quiet", r'class="td-shell-aside-group td-shell-backlinks"', [])
    rows("v2/docs/quiet", backlinks, [v2 + "docs/lent/"])
    docs = public / "v1/docs"
    md = (docs / "target/index.md").read_text().strip()
    if (not (docs / "appendix/index.md").is_file()
            or not md.endswith(f"Backlinks:\n\n- [Appendix]({v1}docs/appendix/index.md)\n- [Local]({v1}docs/local/)")
            or md not in (docs / "llms-full.txt").read_text() or "Backlinks:" in (docs / "quiet/index.md").read_text()):
        raise ValueError("v1 backlink exports must include exactly the published local sources")

    table = r'td-blog-table__title"><a [^>]+>([^<]+)</a>'
    rows("v1/blog", table, ["Newer", "Older"])
    rows("v2/blog", table, ["Lent post"])
    rows("v1/blog/empty", r'(data-td-blog-default|data-td-blog-index-toggle)', [])
    for path, title in (("v1/blog", "Newer"), ("v1/blog/page/2", "Older")):
        rows(path, r'class="td-content-card__title" [^>]+>([^<]+)</a>', [title])
    for path, titles in (("blog", ["Newer", "Older"]), ("blog/empty", [])):
        feed = ElementTree.parse(public / "v1" / path / "index.xml")
        if [e.text for e in feed.findall("channel/item/title")] != titles:
            raise ValueError(f"v1/{path}: RSS disagrees with the local blog archive")
    for path, label in (("v1/blog", "Older"), ("v1/blog/newer", "Current guide")):
        if f'href="{v2}docs/lent/" data-td-link="version">{label}</a>' not in (public / path / "index.html").read_text():
            raise ValueError(f"{path}: lost the authored cross-version link for {label}")

    # Hugo's term memberships use a different collection from section.Pages.
    # The loan shares both classifications and would change their order, counts and root.
    titles = r'class="td-blog-posts-list__body">\s*<h2[^>]+>\s*<a [^>]+>([^<]+)</a>'
    rows("v1/series/course", titles, ["Older", "Newer"])
    rows("v1/blog/notes/older", r'class="td-series-strip__link" href="([^"]+)"',
         [v1 + "blog/notes/older/", v1 + "blog/newer/"])
    rows("v1/blog/notes/older", r'class="td-series-strip__part">([^<]+)', ["Part 1 of 2"])
    rows("v1/tags/shared", titles, ["Newer", "Older"])
    rows("v1/tags/shared", r'class="td-taxonomy-head__count">([^<]+)', ["2 pages"])
    rows("v1/tags/shared", r'data-td-sidebar-root-id="([^"]+)"', [v1 + "blog/"])
    rows("v1/tags/shared", r'data-td-taxonomy-root="([^"]+)"', [v1 + "blog/", v1 + "blog/"])
    rows("v1/tags/shared", r'<span>([^<]+)</span><span class="td-shell-tag__count">(\d+)</span>',
         [("Course", "2"), ("Shared", "2"), ("Alpha", "1"), ("Zulu", "1")])
    rows("v1/tags/unused", r'class="td-taxonomy-head__count">([^<]+)', ["0 pages"])
    rows("v1/tags", r'class="td-taxonomy-card__title">([^<]+)</span>\s*<span class="td-taxonomy-card__count">([^<]+)',
         [("Shared", "2 pages"), ("Alpha", "1 page"), ("Zulu", "1 page")])
    rows("v2/tags/lent", titles, ["Lent post", "Lent guide"])

    # A lent bundle can mask a published local term even if the lender itself is unlisted.
    if v2 + "tags/current-alpha/" not in raw or v2 + "series/course/" in raw or v2 + "tags/nearby/" in raw:
        raise ValueError("expected a visible lent Alpha bundle and unlisted Course and Nearby lenders")
    if "address=" + v1 + "tags/address/" not in raw:
        raise ValueError("expected the link-only local term to have a permalink")
    host = "https://collections.example.org"
    docs_feed = ElementTree.parse(public / "v1/docs/index.xml")
    if [e.text for e in docs_feed.findall("channel/item/link")] != [
        host + v1 + "docs/" + path for path in ("target/", "quiet/", "local/", "appendix/index.md")
    ]:
        raise ValueError("unpublished pages consumed the RSS limit or displaced published documents")
    for edition, taxonomy, terms in (("v1", "tags", ["zulu", "shared", "alpha", "nearby", "unused"]),
                                     ("v1", "series", ["course"]), ("v2", "series", [])):
        feed = ElementTree.parse(public / edition / taxonomy / "index.xml")
        links = [e.text for e in feed.findall("channel/item/link")]
        if links != [f"{host}/manual/{edition}/{taxonomy}/{term}/" for term in terms]:
            raise ValueError(f"{edition}/{taxonomy}: unexpected term feed order or membership: {links}")
    sitemap = ElementTree.parse(public / "v1/sitemap.xml")
    v1_locs = {e.text for e in sitemap.findall("{*}url/{*}loc")}
    terms = [loc for loc in v1_locs if "/tags/" in loc or "/series/" in loc]
    if terms:
        raise ValueError(f"v1 sitemap must omit terms that canonicalize to v2: {terms}")
    for path in ("docs/appendix/index.md", "book/kept/chapter/", "blog/notes/older/", "blog/newer/", "releases/v1.10.0/"):
        if host + v1 + path not in v1_locs:
            raise ValueError(f"v1 sitemap lost self-canonical v1 page {path}")
    v2_sitemap = ElementTree.parse(public / "v2/sitemap.xml")
    v2_terms = [e.text for e in v2_sitemap.findall("{*}url/{*}loc") if "/tags/" in e.text or "/series/" in e.text]
    v2_indexed = ("tags/", "tags/shared/", "tags/lent/", "tags/zulu/", "tags/unlisted/",
                  "tags/address/", "tags/unused/", "series/")
    if sorted(v2_terms) != sorted(host + v2 + path for path in v2_indexed):
        raise ValueError(f"v2 sitemap must list each indexable local term once: {v2_terms}")
    for path in ("tags/alpha", "tags/zulu", "tags/nearby", "tags/unlisted", "series/course"):
        if not (public / "v1" / path / "index.html").is_file():
            raise ValueError(f"expected the local term to be published at v1/{path}")

    for version, group, section, chapter in (("v1", "Local group", "kept", "Local chapter"),
                                             ("v2", "Lender group", "loan", "Lent chapter")):
        book = public / version / "book"
        href = f"/manual/{version}/book/{section}/chapter/"
        toc = re.search(r'<nav class="td-book-toc\b.*?</nav>', (book / "index.html").read_text(), re.S)
        markdown = (book / "index.md").read_text().partition("\nSection pages:")[0]
        if (not toc or re.findall(r"<span>([^<]+)</span>", toc[0]) != [group, chapter]
                or re.findall(r'<a href="([^"]+)"', toc[0]) != [href]
                or re.findall(r"^ *- .+", markdown, re.M) != [f"- {group}", f"  - [{chapter}]({href})"]
                or not (book / section / "chapter/index.html").is_file()):
            raise ValueError(f"{version}/book: HTML and Markdown TOCs must keep exactly the group with a visible child")

    rows("v1/expo/empty", r'class="td-expo-albums"', [])
    rows("v2/expo/empty", r'class="td-expo-album" href="([^"]+)"', [v2 + "expo/empty/lent/"])
    for version, album in (("v1", "local"), ("v2", "lent")):
        base = f"/manual/{version}/expo/show/"
        album_url = base + album + "/"
        cover = album_url + "images/" + album + ".svg"
        if not (public / cover.removeprefix("/manual/")).is_file():
            raise ValueError(f"album cover {cover} was not published")
        for path, href in (("expo", base), ("expo/show", album_url)):
            rows(f"{version}/{path}", r'class="td-expo-album" href="([^"]+)">\s*<img src="([^"]+)"', [(href, cover)])
    release = r'class="td-release-index__name" href="([^"]+)"'
    rows("v1/releases", release, [v1 + "releases/v1.10.0/", v1 + "releases/v1.9.0/"])
    rows("v2/releases", release, [v2 + "releases/lent/"])
    _, errors = scan(public, ["v1"], "https://collections.example.org/manual/")
    if errors:
        raise ValueError("\n".join(errors))


def check_role_editions(temp: Path, hugo: str) -> None:
    """Resolve documented pages, generated files and notices in each role's matrix."""
    site = temp / "roles"
    for layer in ("shared", "archive", "latest"):
        (site / layer / "docs").mkdir(parents=True)
    (site / "hugo.yaml").write_text("""baseURL: https://roles.example.org/manual/
theme: oink
defaultContentVersion: v2
defaultContentVersionInSubdir: true
defaultContentLanguageInSubdir: true
defaultContentRole: reader
versions: {v2: {weight: 1}, v1: {weight: 2}}
languages: {en: {weight: 1}, zh: {weight: 2}}
roles: {reader: {weight: 1}, editor: {weight: 2}}
outputs: {home: [HTML, LLMS, NAVJSON], section: [HTML, markdown, RSS, LLMSFULL, print], page: [HTML, markdown]}
cascade:
  - target: {path: /docs/borrowed, sites: {matrix: {versions: [v2]}}}
    sites: {complements: {versions: [v1]}}
  - target: {path: /shelf, sites: {matrix: {versions: [v2]}}}
    sites: {complements: {versions: [v1]}}
menus:
  main:
    - {name: MenuRef, pageRef: /docs/hidden}
    - {name: MenuURL, url: /docs/hidden/}
    - {name: Classic, url: 'manual/zh/classic/manual/?q=1#x'}
params:
  offline_search: true
  version_menu_pagelinks: true
  versions: [{version: old, url: 'https://archive.example.org/old/'}, {version: legacy, url: /manual/zh/classic/}]
  ui:
    version_banner: all
module:
  mounts:
    - {source: latest, target: content, sites: {matrix: {versions: [v2], roles: [reader, editor]}}}
    - {source: archive, target: content, sites: {matrix: {versions: [v1], roles: [reader, editor]}}}
    - {source: shared, target: content, sites: {matrix: {versions: [v1, v2], roles: [reader, editor]}}}
    - {source: downloads, target: static}
""")
    inputs = {
        "link": "/docs/hidden/", "never": "/manual/docs/never/?q=1#here", "selected": "/en/docs/hidden/",
        "explicit": "/v1/docs/hidden/", "absent": "/docs/gone/", "relative": "../gone/",
        "raw": "/docs/raw/", "index": "/llms.txt", "feed": "/v1/docs/index.xml?q=1",
        "peer-index": "/v2/navigation.json", "static": "/favicon.svg", "alias-miss": "/v1/docs/former/",
        "unlisted": "/v1/docs/private/index.xml", "deployed-role": "/manual/editor/v2/en/navigation.json",
    }
    body = "\n\n".join(f"[{label}]({value})" for label, value in inputs.items())
    (site / "archive/docs/reader.en.md").write_text("---\ntitle: Reader\n---\n" + body)
    leaf = site / "archive/docs/leaf"
    leaf.mkdir()
    (leaf / "index.md").write_text("---\ntitle: Old bundle\n---\n[Parent file](../twin.md)\n")
    for path in ("latest/docs/twin.md", "latest/twin.md"):
        (site / path).write_text(f"---\ntitle: {path}\nversion_shared: true\n---\n")
    (site / "latest/docs/borrowed.md").write_text(
        "---\ntitle: Borrowed guide\nversion_status: archived\naliases: [/docs/borrowed-alias/]\n---\nUnique borrowed text.\n")
    (site / "latest/shelf").mkdir()
    (site / "latest/shelf/_index.md").write_text("---\ntitle: Borrowed shelf\nsidebar_root_for: self\n---\n")
    (site / "downloads").mkdir()
    (site / "downloads/notes.md").write_text("Shared notes")
    (site / "downloads/favicon.svg").write_bytes((FIXTURE / "static/favicon.svg").read_bytes())
    shared_md = site / "downloads/files/index.md"
    shared_md.parent.mkdir()
    shared_md.write_text("Shared static document")
    (site / "archive/classic").mkdir()
    (site / "archive/classic/manual.zh.md").write_text("---\ntitle: Local manual\nslug: translated\n---\n")
    with (site / "archive/docs/reader.en.md").open("a") as f:
        f.write("\n\n[Mounted document](/files/index.md) [Project](https://Roles.Example.org/manual/) "
                "[Archived manual](/manual/zh/classic/manual/?q=1#x)\n")
    hooks = site / "layouts/_partials/hooks"
    hooks.mkdir(parents=True)
    (hooks / "body-end.html").write_text(
        '{{ if and (eq .Site.Version.Name "v1") (where .Site.Pages "Title" "Borrowed guide") }}<span hidden>Hugo lent the guide</span>{{ end }}')
    (site / "latest/_index.zh.md").write_text("---\ntitle: Current\noutputs: [markdown]\n---\n")
    for name, policy in (("hidden", "build: {render: link}"), ("never", "build: {render: never}"),
                         ("gone", "build: {render: link}\naliases: [/docs/former/]"), ("raw", "outputs: [markdown]")):
        (site / f"archive/docs/{name}.md").write_text(f"---\ntitle: {name}\n{policy}\n---\n")
    (site / "archive/docs/private").mkdir()
    (site / "archive/docs/private/_index.md").write_text("---\ntitle: Private\nbuild: {list: never}\n---\n")
    (site / "latest/docs/hidden.md").write_text("---\ntitle: Current hidden\nversion_shared: true\n---\n")
    (site / "latest/docs/never.md").write_text("---\ntitle: Current never\n---\n")
    for name, status in (("archived", "version_status: archived"), ("ordinary", "")):
        (site / f"archive/docs/{name}.zh.md").write_text(f"---\ntitle: {name}\n{status}\n---\n")
    log = build_site(site, temp, hugo)
    for role in ("", "editor/"):
        edition = f"/manual/{role}v1/en/"
        latest = f"/manual/{role}v2/en/"
        expected = {
            "link": (latest + "docs/hidden/", "latest"), "never": (inputs["never"], "missing"),
            "selected": (latest + "docs/hidden/", "latest"), "explicit": (inputs["explicit"], "missing"),
            "absent": (inputs["absent"], "missing"), "relative": (inputs["relative"], "missing"),
            "raw": (edition + "docs/raw/index.md", ""), "index": (edition + "llms.txt", ""),
            "feed": (edition + "docs/index.xml?q=1", ""), "peer-index": (latest + "navigation.json", "version"),
            "static": ("/manual/favicon.svg", ""), "alias-miss": (inputs["alias-miss"], "missing"),
            "unlisted": (edition + "docs/private/index.xml", ""),
        }
        if role:
            expected["deployed-role"] = (latest + "navigation.json", "version")
        public = site / "public"
        docs = public / role / "v1/en/docs"
        html = (docs / "reader/index.html").read_text()
        md = (docs / "reader/index.md").read_text()
        for label, (href, marker) in expected.items():
            attr = f' data-td-link="{marker}"' if marker else ""
            if f'<a href="{href}"{attr}>{label}</a>' not in html or f"[{label}]({href})" not in md:
                raise ValueError(f"{role}v1/en {label}: expected {href} ({marker}) in HTML and Markdown")
            if marker == "missing":
                if f'unresolved site link "{inputs[label]}" in docs/reader.en.md' not in log:
                    raise ValueError(f"{role}v1/en {label}: missing diagnostic")
            elif label != "static":
                target = urlsplit(href).path.removeprefix("/manual/")
                if not (public / (target + "index.html" if target.endswith("/") else target)).is_file():
                    raise ValueError(f"{href}: linked output does not exist")
        if (docs / "former/index.html").exists():
            raise ValueError(f"{role}v1/en: the unpublished alias fixture unexpectedly wrote a redirect")
        nav = (docs.parent / "navigation.json").read_text()
        if "docs/gone/" in nav or "docs/hidden/" in nav or "docs/raw/index.md" not in nav:
            raise ValueError(f"{role}v1/en: navigation must list only published documents")
        tags = PageLinks()
        tags.feed(html)
        if "<span hidden>Hugo lent the guide</span>" not in html:
            raise ValueError(f"{role}v1/en: fixture did not activate Hugo's complementary listing")
        if "Borrowed shelf" in html:
            raise ValueError(f"{role}v1/en: an unowned section escaped into the root menu")
        if ('href="/manual/files/index.md" data-td-link="file">Mounted document</a>' not in html
                or 'href="https://Roles.Example.org/manual/" data-td-link="external">Project</a>' not in html
                or 'href="/manual/zh/classic/manual/?q=1#x" data-td-link="version">Archived manual</a>' not in html
                or '[Archived manual](/manual/zh/classic/manual/?q=1#x)' not in md):
            raise ValueError(f"{role}v1/en: shared Markdown and host-qualified links must keep their ownership")
        menus = {a["data-td-navbar-label"]: (a["href"], a.get("data-td-link"))
                 for _, a in tags.tags if "data-td-navbar-label" in a}
        index = (docs.parent / "llms.txt").read_text()
        classic = "/manual/zh/classic/manual/?q=1#x"
        if menus.get("Classic") != (classic, "version") or f"[Classic](https://roles.example.org{classic})" not in index:
            raise ValueError(f"{role}v1/en: the menu must preserve the registered archive in HTML and LLMS")
        for name in ("MenuRef", "MenuURL"):
            if menus.get(name) != (latest + "docs/hidden/", "latest") or f"[{name}](https://roles.example.org{latest}docs/hidden/)" not in index:
                raise ValueError(f"{role}v1/en: {name} missed the published fallback")
        if f'<a href="{latest}docs/twin/" data-td-link="latest">Parent file</a>' not in (docs / "leaf/index.html").read_text():
            raise ValueError(f"{role}v1/en: archive-only leaf used the wrong twin")
        index_url = next(a["data-td-index-src"] for _, a in tags.tags if "data-td-index-src" in a)
        search = (public / index_url.removeprefix("/manual/")).read_text()
        for title, text in (("search", search), ("navigation", nav), ("LLMS", index),
                            ("section", (docs / "index.md").read_text()), ("full text", (docs / "llms-full.txt").read_text()),
                            ("sitemap", (docs.parent / "sitemap.xml").read_text()),
                            ("RSS", (docs / "index.xml").read_text())):
            if "borrowed" in text.lower() or "reader" not in text.lower():
                raise ValueError(f"{role}v1/en: {title} should list the local reader and exclude the borrowed guide")
        latest_doc = (public / role / "v2/en/docs/borrowed/index.html").read_text()
        banner = re.search(r'<aside class="td-ribbon td-ribbon--version[^"]*"[^>]*>(.*?)</aside>', latest_doc, re.S)
        if not banner or "This page is an archived copy from version v2" not in banner[1] or "<a " in banner[1]:
            raise ValueError(f"{role}v2/en: an archived page in the default edition must not link to itself")
        external = f'https://archive.example.org/old/{role}en/docs/reader/'
        if f'href="{external}"' not in html:
            raise ValueError(f"{role}v1/en: external archive menu should open {external}")
        for name, icon in (("archived", "fa-box-archive"), ("ordinary", "fa-code-branch")):
            page = (public / role / f"v1/zh/docs/{name}/index.html").read_text()
            banner = re.search(r'<aside class="td-ribbon td-ribbon--version[^"]*"[^>]*>(.*?)</aside>', page, re.S)
            if not banner or icon not in banner[1] or "v1" not in banner[1] or "<a " in banner[1]:
                raise ValueError(f"{role}v1/zh/{name}: expected the localized notice without a latest HTML link")
            if ("归档快照" if name == "archived" else "v2") not in banner[1]:
                raise ValueError(f"{role}v1/zh/{name}: wrong notice text")

    probe = public / "editor/v1/scan.html"
    probe.write_text('<a href="/manual/notes.md">shared</a><a href="/manual/v2/en/docs/twin/">escape</a>'
                     '<a href="/manual/v2/en/docs/twin/index.md">escaped export</a>'
                     '<a data-td-link="file" href="/manual/files/index.md">shared index</a>'
                     '<a href="en/docs/absent/index.xml">missing feed</a>'
                     '<a href="typo.md">missing file</a><a data-td-link="missing" href="/absent/">missing page</a>')
    _, errors = scan(public, ["v1"], "https://roles.example.org/manual/")
    hits = [error for error in errors if error.startswith("editor/v1/scan.html:")]
    if len(hits) != 5 or not all(any(value in hit for hit in hits) for value in
                                 ("docs/twin/ leaves", "twin/index.md", "typo.md", "/absent/", "missing machine output")):
        raise ValueError(f"role scanner missed a fault or rejected shared Markdown: {hits}")


def check_asymmetric_spaces(temp: Path, hugo: str) -> None:
    """Verify asymmetric audience spaces, confinement, cross-role links and scoped config."""
    for variant, with_cascade in (("no-cascade", False), ("with-cascade", True)):
        site = temp / f"spaces-{variant}"
        for folder in (
            "pub-latest/en/docs", "pub-latest/zh/docs",
            "pub-v41/en/docs", "pub-v41/zh/docs",
            "pub-v36/en/docs", "pub-v36/zh/docs",
            "ent-latest/en/docs", "ent-latest/zh/docs",
            "spec/zh/rfc",
        ):
            (site / folder).mkdir(parents=True)

        cascade_yaml = ""
        if with_cascade:
            cascade_yaml = (
                "cascade:\n"
                "  - build: {list: never, render: never}\n"
                "    target:\n"
                "      kind: '{page,section,taxonomy,term}'\n"
                "      sites: {matrix: {roles: [spec], versions: [v4.2], languages: ['**', '! zh']}}\n"
                "  - build: {list: never, render: never}\n"
                "    target:\n"
                "      sites: {matrix: {roles: [spec], versions: ['**', '! v4.2']}}\n"
            )

        (site / "hugo.yaml").write_text(
            "baseURL: https://spaces.example.org/manual/\n"
            "title: Spaces fixture\n"
            "theme: oink\n"
            "defaultContentLanguage: en\n"
            "defaultContentLanguageInSubdir: true\n"
            "defaultContentVersion: v4.2\n"
            "defaultContentRole: public\n"
            "versions:\n  v4.2: {weight: 1}\n  v4.1: {weight: 2}\n  v3.6: {weight: 3}\n"
            "languages:\n  en: {label: English, weight: 1}\n  zh: {label: 中文, weight: 2}\n"
            "roles:\n  public: {weight: 1}\n  enterprise: {weight: 2}\n  spec: {weight: 3}\n"
            "outputs:\n  home: [HTML, LLMS, NAVJSON]\n  section: [HTML, markdown, LLMSFULL]\n  page: [HTML, markdown]\n"
            + cascade_yaml +
            "menus:\n"
            "  main:\n"
            "    - {identifier: docs, name: DocsMenu, url: /docs/install/, weight: 1}\n"
            "    - {identifier: rfc, name: RFCMenu, url: /spec/rfc/001/, weight: 2, params: {roles: [spec]}}\n"
            "params:\n"
            "  offline_search: true\n"
            "  version_home: /docs\n"
            "  versions:\n"
            "    - {name: '---'}\n"
            "    - {name: Legacy v2, version: v2.0, url: 'https://archive.example.org/v2/'}\n"
            "    - {name: Public archive, version: legacy, url: /legacy/, roles: [public]}\n"
            "  ui:\n"
            "    backlinks: true\n"
            "    role_menu: Space\n"
            "    roles:\n"
            "      public: {label: Community, icon: fa-solid fa-book}\n"
            "      enterprise: {label: Enterprise, icon: fa-solid fa-building}\n"
            "      spec: {label: Internal Specs, icon: fa-solid fa-lock, listed: false, index: false}\n"
            "    page_context_menu:\n"
            "      links:\n"
            "        - {name: SpecBoard, url: /spec/rfc/001/, roles: [spec]}\n"
            "        - {name: PublicStatus, url: 'https://status.example.org/', roles: [public, enterprise]}\n"
            "    command_palette:\n"
            "      commands:\n"
            "        - {id: open_rfc, title: Open RFC, url: /spec/rfc/001/, roles: [spec]}\n"
            "        - {id: switch_space, title: Switch Space, action: switch_role}\n"
            "module:\n"
            "  mounts:\n"
            "    - {source: pub-latest/en, target: content, sites: {matrix: {roles: [public], versions: [v4.2], languages: [en]}}}\n"
            "    - {source: pub-latest/zh, target: content, sites: {matrix: {roles: [public], versions: [v4.2], languages: [zh]}}}\n"
            "    - {source: pub-v41/en, target: content, sites: {matrix: {roles: [public], versions: [v4.1], languages: [en]}}}\n"
            "    - {source: pub-v41/zh, target: content, sites: {matrix: {roles: [public], versions: [v4.1], languages: [zh]}}}\n"
            "    - {source: pub-v36/en, target: content, sites: {matrix: {roles: [public], versions: [v3.6], languages: [en]}}}\n"
            "    - {source: pub-v36/zh, target: content, sites: {matrix: {roles: [public], versions: [v3.6], languages: [zh]}}}\n"
            "    - {source: ent-latest/en, target: content, sites: {matrix: {roles: [enterprise], versions: [v4.2], languages: [en]}}}\n"
            "    - {source: ent-latest/zh, target: content, sites: {matrix: {roles: [enterprise], versions: [v4.2], languages: [zh]}}}\n"
            "    - {source: spec/zh, target: content, sites: {matrix: {roles: [spec], versions: [v4.2], languages: [zh]}}}\n",
            encoding="utf-8",
        )

        for ver_dir in ("pub-latest", "pub-v41", "pub-v36"):
            for lang in ("en", "zh"):
                root = site / ver_dir / lang
                (root / "_index.md").write_text("---\ntitle: Public Home\n---\n", encoding="utf-8")
                (root / "docs/_index.md").write_text("---\ntitle: Docs\noutputs: [HTML, markdown, LLMSFULL]\n---\n", encoding="utf-8")
                (root / "docs/install.md").write_text("---\ntitle: Install\n---\n\nInstall body.\n\n[Archive or local](/legacy/guide/)\n", encoding="utf-8")
        (site / "pub-latest/en/docs/en-only.md").write_text("---\ntitle: English Only\n---\n\nEnglish reference.\n", encoding="utf-8")
        # Deliberate leak from a listed space (v4.1 en) to unlisted spec:
        (site / "pub-v41/en/docs/leak.md").write_text(
            "---\ntitle: Leak\n---\n\n[Secret RFC](/spec/rfc/001/) and [Spec Entry](/spec/)\n",
            encoding="utf-8",
        )

        for lang in ("en", "zh"):
            root = site / "ent-latest" / lang
            (root / "_index.md").write_text("---\ntitle: Enterprise Home\n---\n", encoding="utf-8")
            (root / "docs/_index.md").write_text("---\ntitle: Enterprise Docs\n---\n", encoding="utf-8")
            (root / "docs/install.md").write_text(
                "---\ntitle: Enterprise Install\nshare: [qr]\n---\n\nEnterprise install.\n\n"
                "[Archive or local](/legacy/guide/)\n\n[Old manual](/v4.1/docs/install/index.md)\n", encoding="utf-8")

        # Every site has the same source path. Only public registers it as an archive.
        for layer in ("pub-latest", "pub-v41", "pub-v36", "ent-latest"):
            for lang in ("en", "zh"):
                legacy = site / layer / lang / "legacy"
                legacy.mkdir()
                (legacy / "guide.md").write_text("---\ntitle: Local guide\nslug: local-guide\n---\n")

        (site / "spec/zh/_index.md").write_text("---\ntitle: Spec Home\n---\n\nInternal home.\n", encoding="utf-8")
        (site / "spec/zh/rfc/_index.md").write_text("---\ntitle: RFCs\ntype: docs\ncascade:\n  type: docs\n---\n", encoding="utf-8")
        (site / "spec/zh/rfc/001.md").write_text(
            "---\ntitle: RFC 001\n---\n\nSee [Install](/docs/install/) and [English Ref](/docs/en-only/).\n",
            encoding="utf-8",
        )

        log = build_site(site, temp, hugo)
        public = site / "public"

        # 1. Leak warning fires once for leak.md and NEVER for scoped menus/commands/links.
        leaks = [line for line in log.splitlines() if 'links to unlisted role "spec"' in line]
        if len(leaks) != 2 or not all("docs/leak.md" in line for line in leaks):
            raise ValueError(f"{variant}: expected leak warnings only from docs/leak.md, got: {leaks}\nFull log:\n{log}")
        if any("unresolved site link" in line for line in log.splitlines()):
            raise ValueError(f"{variant}: unexpected unresolved site link:\n{log}")

        # 2. /spec/ (and /spec/en/ when uncascaded) redirect cleanly to /manual/spec/zh/; 404 remains published.
        spec_root_redirect = (public / "spec/index.html").read_text(encoding="utf-8")
        if 'content="0; url=/manual/spec/zh/"' not in spec_root_redirect:
            raise ValueError(f"{variant}: /spec/index.html did not redirect to /manual/spec/zh/: {spec_root_redirect}")
        if with_cascade and not (public / "spec/zh/404.html").is_file():
            raise ValueError(f"{variant}: cascade suppressed /spec/zh/404.html")
        if not with_cascade:
            spec_en_redirect = (public / "spec/en/index.html").read_text(encoding="utf-8")
            if 'content="0; url=/manual/spec/zh/"' not in spec_en_redirect or 'noindex, nofollow' not in spec_en_redirect:
                raise ValueError(f"{variant}: empty site /spec/en/ did not redirect to /manual/spec/zh/")

        # 3. Role-autonomous UI & confinement on /spec/zh/rfc/001/.
        spec_html = (public / "spec/zh/rfc/001/index.html").read_text(encoding="utf-8")
        spec_md = (public / "spec/zh/rfc/001/index.md").read_text(encoding="utf-8")
        if 'name="robots" content="noindex, nofollow"' not in spec_html:
            raise ValueError(f"{variant}: spec page missing noindex, nofollow")
        if 'data-td-history-scope="/manual/spec/"' not in spec_html:
            raise ValueError(f"{variant}: unlisted spec role did not isolate data-td-history-scope")
        if "td-language-selector" in spec_html or "td-nav-version-menu" in spec_html or "td-ribbon--version" in spec_html or "td-page-notice" in spec_html:
            raise ValueError(f"{variant}: single-language single-version spec rendered language/version UI")
        if "td-shell-icon--compass-drafting" not in spec_html or 'href="/manual/zh/"' not in spec_html:
            raise ValueError(f"{variant}: spec page missing role compass back to public/enterprise")
        if "RFCMenu" not in spec_html or "SpecBoard" not in spec_html or '"open_rfc"' not in spec_html or "PublicStatus" in spec_html:
            raise ValueError(f"{variant}: spec scoped menus/links/commands were not applied")
        # Cross-role default-role fallback links (same language + 4-step fallback to default language):
        if ('<a href="/manual/zh/docs/install/" data-td-link="role">Install</a>' not in spec_html
                or '<a href="/manual/en/docs/en-only/" data-td-link="role">English Ref</a>' not in spec_html
                or "[Install](/manual/zh/docs/install/)" not in spec_md
                or "[English Ref](/manual/en/docs/en-only/)" not in spec_md):
            raise ValueError(f"{variant}: cross-role default fallback failed in spec")
        # Navbar cross-role fallback link must NOT mark DocsMenu active on spec's type:docs page!
        if re.search(r'<a[^>]*class="[^"]*\bactive\b[^"]*"[^>]*data-td-navbar-label="DocsMenu"', spec_html):
            raise ValueError(f"{variant}: cross-role navbar fallback link falsely claimed .active on spec")

        # 4. Search index & machine output confinement.
        spec_tags = PageLinks()
        spec_tags.feed(spec_html)
        spec_idx_src = next((a["data-td-index-src"] for _, a in spec_tags.tags if "data-td-index-src" in a), "")
        if not (spec_idx_src.startswith("/manual/spec/") and "offline-search-index." in spec_idx_src):
            raise ValueError(f"{variant}: spec search index escaped /manual/spec/: {spec_idx_src}")
        if not (public / spec_idx_src.removeprefix("/manual/")).is_file():
            raise ValueError(f"{variant}: spec search index missing on disk: {spec_idx_src}")
        if list(public.glob("offline-search-index*spec*")):
            raise ValueError(f"{variant}: spec search index leaked to publication root")
        expected_maps = {urljoin("https://spaces.example.org/manual/", path.relative_to(public).as_posix())
                         for path, is_index, urls in sitemap_documents(public) if not is_index and urls}
        indexed_maps = ElementTree.parse(public / "sitemap.xml").findall("{*}sitemap/{*}loc")
        if {node.text for node in indexed_maps} != expected_maps:
            raise ValueError(f"{variant}: the index must list all public editions and only populated, indexable roles")
        for _, _, locs in sitemap_documents(public / "spec"):
            if locs:
                raise ValueError(f"{variant}: index:false role spec emitted non-empty sitemap URLs: {locs[:3]}")
        spec_llms = (public / "spec/zh/llms.txt").read_text(encoding="utf-8")
        if "DocsMenu" in spec_llms or "RFCMenu" not in spec_llms:
            raise ValueError(f"{variant}: spec llms.txt included cross-role DocsMenu or omitted RFCMenu")

        # 5. Public & Enterprise spaces never leak spec in switchers, menus, manifests, search, llms or backlinks.
        pub_html = (public / "en/docs/install/index.html").read_text(encoding="utf-8")
        if ("Internal Specs" in pub_html or "/manual/spec/" in pub_html
                or "RFCMenu" in pub_html or "SpecBoard" in pub_html or '"open_rfc"' in pub_html):
            raise ValueError(f"{variant}: public page leaked unlisted spec role")
        if 'data-td-history-scope="/manual/"' not in pub_html or "Enterprise" not in pub_html:
            raise ValueError(f"{variant}: public page lost shared history scope or listed Enterprise role")
        # Enterprise is single-version (v4.2 only): Legacy v2 external archive entry (unscoped) is hidden on enterprise!
        ent_html = (public / "enterprise/en/docs/install/index.html").read_text(encoding="utf-8")
        ent_tags = PageLinks()
        ent_tags.feed(ent_html)
        qr = [a["src"] for tag, a in ent_tags.tags if tag == "img" and "/images/qr/" in a.get("src", "")]
        if len(qr) != 1 or not qr[0].startswith("/manual/enterprise/images/qr/") or not (public / qr[0].removeprefix("/manual/")).is_file():
            raise ValueError(f"{variant}: expected a published enterprise QR image, got {qr}")
        if not any(a.get("href") == "/manual/v4.1/en/docs/install/index.md" and a.get("data-td-link") == "role"
                   for tag, a in ent_tags.tags if tag == "a"):
            raise ValueError(f"{variant}: single-version role failed to resolve a published peer edition's export")
        for lang in ("en", "zh"):
            for root in ("", "v4.1/", "v3.6/", "enterprise/"):
                directory = public / root / lang / "docs/install"
                local = root == "enterprise/"
                href = f"/manual/enterprise/{lang}/legacy/local-guide/" if local else "/legacy/guide/"
                marker = "" if local else ' data-td-link="version"'
                if (f'<a href="{href}"{marker}>Archive or local</a>' not in (directory / "index.html").read_text()
                        or f"[Archive or local]({href})" not in (directory / "index.md").read_text()):
                    raise ValueError(f"{variant}: {root}{lang} did not apply its own archive rules to /legacy/guide/")
        if "archive.example.org" in ent_html or "td-nav-version-menu" in ent_html:
            raise ValueError(f"{variant}: unversioned enterprise space showed unscoped params.versions")
        if "td-shell-icon--compass-drafting" not in ent_html or 'href="/manual/en/docs/install/"' not in ent_html:
            raise ValueError(f"{variant}: enterprise space did not link exact peer page in public")
        # Explicit cross-role link from (public, v4.1, en) -> (spec, v4.2, zh):
        leak_html = (public / "v4.1/en/docs/leak/index.html").read_text(encoding="utf-8")
        if ('<a href="/manual/spec/zh/rfc/001/" data-td-link="role">Secret RFC</a>' not in leak_html
                or '<a href="/manual/spec/zh/" data-td-link="role">Spec Entry</a>' not in leak_html):
            raise ValueError(f"{variant}: explicit /spec/ links from (public, v4.1, en) did not resolve to (spec, v4.2, zh)")
        # Backlinks on public/zh/docs/install must NOT list spec/zh/rfc/001!
        pub_zh_install = (public / "zh/docs/install/index.html").read_text(encoding="utf-8")
        if "/spec/" in pub_zh_install or "RFC 001" in pub_zh_install:
            raise ValueError(f"{variant}: backlinks leaked unlisted spec page onto public page")
        if with_cascade:
            cfg = site / "hugo.yaml"
            cfg.write_text(cfg.read_text().replace("  offline_search: true", "  links: {missing: error}\n  offline_search: true")
                           .replace("    - {identifier: docs,", "    - {name: AbsentMenu, url: /absent/, params: {roles: [enterprise]}}\n    - {identifier: docs,"))
            article = site / "ent-latest/en/docs/install.md"
            article.write_text(article.read_text() + "\n[Absent export](/v4.1/docs/absent/index.md)\n")
            errors = build_site(site, temp, hugo, expect_error=True)
            for missing in ("/absent/", "/v4.1/docs/absent/index.md"):
                if f'ERROR unresolved site link "{missing}"' not in errors:
                    raise ValueError(f"strict single-version role accepted {missing}")


def check_space_boundaries(temp: Path, hugo: str) -> None:
    """Check the delivered tree, including roles with no listed page or no home output."""
    site = temp / "confined"
    for dirname, title in [("reader", "Manual"), ("protected", "PrivateCanaryTitle")]:
        docs = site / dirname / "docs"
        docs.mkdir(parents=True)
        tags = ["Shared"] if dirname == "reader" else ["Shared", "PrivateCanaryTag"]
        (docs / "chapter.md").write_text(f"---\ntitle: {title}\ntags: {json.dumps(tags)}\n---\n{title}\n")
    roles = {"public": {"weight": 1}, "vaultspace": {"weight": 2}}
    mounts = [{"source": src, "target": "content", "sites": {"matrix": {"roles": [role]}}}
              for src, role in zip(("reader", "protected"), roles)]
    config = {
        "theme": ROOT.name, "baseURL": "https://example.org/manual/", "defaultContentRole": "public",
        "roles": roles, "module": {"mounts": mounts},
        "outputs": {"home": ["HTML", "LLMS", "NAVJSON"], "page": ["HTML", "markdown"]},
        "cascade": [{"target": {"kind": "home", "sites": {"matrix": {"roles": ["vaultspace"]}}},
                     "build": {"render": "never"}}],
        "menus": {"main": [{"name": "InvalidMenuCanary", "url": "/vaultspace/docs/chapter/",
                            "params": {"roles": "vaultspace"}}]},
        "params": {"offline_search": True, "versions": [{"name": "InvalidArchiveCanary",
                   "url": "https://example.org/old/", "roles": None}], "ui": {
            "roles": {"vaultspace": {"listed": False, "index": False}},
            "command_palette": {"commands": [{"id": "invalid_scope", "title": "InvalidCommandCanary",
                               "url": "/vaultspace/docs/chapter/", "roles": False}]},
            "page_context_menu": {"links": [{"name": "InvalidLinkCanary", "url": "/vaultspace/", "roles": 42}]},
        }},
    }
    (site / "hugo.json").write_text(json.dumps(config))
    log = build_site(site, temp, hugo)
    if "roles must be a list" not in log or "links to unlisted role" in log:
        raise ValueError(f"invalid scopes must be diagnosed before resolving their destinations: {log}")
    public = site / "public"
    private = public / "vaultspace"
    search = list(private.glob("offline-search-index.vaultspace.*.json"))
    if len(search) != 1 or "PrivateCanaryTitle" not in search[0].read_text():
        raise ValueError("a home-less role must publish its populated index inside the role directory")
    html = (private / "docs/chapter/index.html").read_text()
    if 'data-td-history-scope="/manual/vaultspace/"' not in html:
        raise ValueError("a home-less unlisted role must isolate browsing history")
    if not (private / "tags/privatecanarytag/index.html").is_file():
        raise ValueError("the private taxonomy fixture must publish its term inside the role")
    private_markers = (b"/vaultspace/", b"PrivateCanaryTitle", b"PrivateCanaryTag", b"privatecanarytag")
    for file in public.rglob("*"):
        if not file.is_file():
            continue
        data = file.read_bytes()
        if any(marker in data for marker in (b"InvalidMenuCanary", b"InvalidArchiveCanary",
                                             b"InvalidCommandCanary", b"InvalidLinkCanary")):
            raise ValueError(f"invalid allowlist produced a visible item in {file.relative_to(public)}")
        if not file.is_relative_to(private) and any(mark in data for mark in private_markers):
            raise ValueError(f"protected content escaped into {file.relative_to(public)}")

    # The tree above has no authored references. Exercise explicit references separately.
    url = "https://example.org/manual/vaultspace/docs/chapter/"
    config["menus"] = {"main": [{"name": "ExplicitPeer", "url": url}]}
    config.pop("cascade")
    (site / "protected/docs/chapter.md").write_text("---\ntitle: Secret\nbuild: {list: never, render: always}\n---\n")
    (site / "hugo.json").write_text(json.dumps(config))
    log = build_site(site, temp, hugo)
    if 'role "vaultspace" has no published content' in log or 'links to unlisted role "vaultspace"' not in log:
        raise ValueError("a rendered list:never page must keep its role live and diagnose absolute links")
    if url not in (public / "index.html").read_text() or "ExplicitPeer" in (public / "llms.txt").read_text():
        raise ValueError("keep the authored URL in navigation and exclude its cross-role row from LLMS")

    # Hugo owns the final location of authored URLs. Refuse a mixed release
    # if a route override would place a role page in the public directory.
    for path, policy in (("chapter", ""), ("unlisted", "build: {list: never, render: always}\n")):
        (site / "protected/docs/chapter.md").write_text(
            f"---\ntitle: Moved chapter\nurl: /{path}/\n{policy}---\n")
        log = build_site(site, temp, hugo)
        if not role_path_errors(log) or not (public / path / "index.html").exists():
            raise ValueError(f"the release audit missed /{path}/ outside its role")

    # os.ReadDir is limited to the project. Even a hidden page mounted
    # from elsewhere must be checked when Hugo actually renders it.
    outside = temp / "external-pages"
    outside.mkdir()
    (outside / "private.md").write_text(
        "---\ntitle: Private\nurl: /external/\nbuild: {list: never, render: always}\n---\n")
    mounts.append({"source": str(outside), "target": "content/external",
                   "sites": {"matrix": {"roles": ["vaultspace"]}}})
    (site / "hugo.json").write_text(json.dumps(config))
    log = build_site(site, temp, hugo)
    if not (public / "external/index.html").exists() or not any(
            "external/private.md" in error for error in role_path_errors(log)):
        raise ValueError(f"external page bypassed the role boundary audit:\n{log}")
    mounts.pop()
    (site / "hugo.json").write_text(json.dumps(config))
    (site / "protected/docs/chapter.md").write_text("---\ntitle: Moved chapter\nurl: chapter/\n---\n")
    if role_path_errors(build_site(site, temp, hugo)) or not (private / "chapter/index.html").exists():
        raise ValueError("a role-relative route should pass the release audit")

    # A role-path diagnostic must describe an alias Hugo actually writes.
    chapter = site / "protected/docs/chapter.md"
    for disabled, outputs, name, published in ((True, "HTML", "disabled", False),
                                              (False, "markdown", "markdown-only", False),
                                              (False, "HTML", "enabled", True)):
        config["disableAliases"] = disabled
        (site / "hugo.json").write_text(json.dumps(config))
        chapter.write_text(f"---\ntitle: Chapter\noutputs: [{outputs}]\naliases: [../../{name}/]\n---\n")
        log = build_site(site, temp, hugo)
        if bool(role_path_errors(log)) != published or (public / name / "index.html").is_file() != published:
            raise ValueError(f"{name}: the role alias diagnostic must match the artifact\n{log}")
    chapter.write_text("---\ntitle: Moved chapter\nurl: chapter/\n---\n")

    # When the hidden space occupies the root, its URL scope overlaps every
    # listed role. Neither audience should read the legacy mixed history.
    config["defaultContentRole"] = "vaultspace"
    config.pop("menus")
    (site / "hugo.json").write_text(json.dumps(config))
    build_site(site, temp, hugo)
    for path, group in [("chapter", "unlisted"), ("public/docs/chapter", "listed")]:
        html = (public / path / "index.html").read_text()
        if f'data-td-history-scope="/manual/" data-td-history-group="{group}"' not in html:
            raise ValueError(f"{path}: expected independent {group} history under the real site root")

    # Both role mounts contain docs/chapter.md. Keep one lookup key but
    # preserve distinct directories, including hidden pages.
    (site / "reader/more").mkdir()
    (site / "reader/more/chapter.md").write_text("---\ntitle: More\nbuild: {list: never}\n---\n")
    (site / "layouts").mkdir(exist_ok=True)
    (site / "layouts/home.html").write_text(
        '{{ $project := partialCached "hugo/project-settings.html" .Site }}'
        '{{ delimit (partialCached "content/project-content-paths.html" $project) "|" }}')
    build_site(site, temp, hugo)
    paths = (public / "index.html").read_text().strip().split("|")
    if sorted(paths) != ["/docs/chapter.md", "/more/chapter.md"]:
        raise ValueError(f"unexpected virtual paths for overlapping role mounts: {paths[:5]}")


def check_sparse_role_routes(temp: Path, hugo: str) -> None:
    site = temp / "sparse-roles"
    mounts = []
    for role, version, lang in [("public", "v3", "en"), ("team", "v2", "zh"), ("team", "v1", "en")]:
        source = f"{role}-{version}"
        docs = site / source / "docs"
        docs.mkdir(parents=True)
        (docs.parent / "_index.md").write_text(f"---\ntitle: {role}\n---\n")
        (docs / "guide.md").write_text("---\ntitle: Guide\n---\n[Role](/public/docs/guide/)\n"
                                       if role == "team" else "---\ntitle: Guide\n---\n[Chinese](/team/zh/docs/guide/)\n")
        mounts.append({"source": source, "target": "content",
                       "sites": {"matrix": {"roles": [role], "versions": [version], "languages": [lang]}}})
    config = {
        "baseURL": "https://example.org/manual/", "theme": ROOT.name,
        "defaultContentRole": "public", "defaultContentVersion": "v3", "defaultContentVersionInSubdir": True,
        "languages": {lang: {"weight": i, "baseURL": f"https://{lang}.example.org/manual/"}
                      for i, lang in enumerate(("en", "zh"), 1)},
        "roles": {"public": {"weight": 1}, "team": {"weight": 2}, "empty": {"weight": 3}},
        "versions": {ver: {"weight": i} for i, ver in enumerate(("v3", "v2", "v1"), 1)},
        "module": {"mounts": mounts},
        "params": {"version_home": "/docs/guide", "ui": {"roles": {"team": {"index": False}}}},
    }
    (site / "hugo.json").write_text(json.dumps(config))
    build_site(site, temp, hugo)
    public = site / "public"
    cn = (public / "zh/team/v2/docs/guide/index.html").read_text()
    en = (public / "en/v3/docs/guide/index.html").read_text()
    if 'href="https://zh.example.org/manual/team/v2/docs/guide/" data-td-link="role"' not in en:
        raise ValueError("an explicit language must find its edition on the right host")
    if cn.count('href="https://en.example.org/manual/v3/docs/guide/"') < 2:
        raise ValueError("both the explicit logical default role and the role chooser must reach the peer")
    old_home = (public / "en/team/v1/index.html").read_text()
    if 'http-equiv="refresh"' not in old_home or 'name="robots" content="noindex, nofollow"' not in old_home:
        raise ValueError("the lower-weight v2 is latest and the archived v1 redirect must carry robots policy")
    empty_home = (public / "en/empty/index.html").read_text()
    if "https://en.example.org/manual/v3/" not in empty_home or "noindex, nofollow" not in empty_home:
        raise ValueError("an entirely empty role must redirect even at its bare directory")


def check_standalone_sitemaps(temp: Path, hugo: str) -> None:
    for filename in ("sitemap.xml", "atlas.xml"):
        base = "/manual/" if filename == "sitemap.xml" else "/manual%25/"
        site = temp / ("standalone-" + filename)
        (site / "layouts").mkdir(parents=True)
        (site / "shared").mkdir()
        (site / "hugo.yaml").write_text(
            f"baseURL: https://maps.example.org{base}\ntheme: oink\ndefaultContentVersion: v2\n"
            "versions: {v2: {weight: 1}, v1: {weight: 2}}\nlanguages: {en: {weight: 1}, zh: {weight: 2}}\n"
            f"sitemap: {{filename: {filename}}}\noutputs: {{home: [HTML]}}\nmodule:\n  mounts:\n"
            "    - {source: shared, target: content, sites: {matrix: {versions: [v1, v2]}}}\n")
        (site / "layouts/home.html").write_text("{{ .Content }}")
        body = (f"[Map](/{filename}?q=1#top) [English](/en/{filename}) "
                f"[Old Chinese](/v1/zh/{filename})\n")
        if filename != "sitemap.xml":
            (site / "static").mkdir()
            body += "\n[Static](/sitemap.xml)\n"
        for lang in ("en", "zh"):
            (site / f"shared/_index.{lang}.md").write_text("---\ntitle: Maps\n---\n" + body)
        build_site(site, temp, hugo)
        public = site / "public"
        if filename != "sitemap.xml":
            # A static download can be an exact copy of Hugo's global index.
            (site / "static/sitemap.xml").write_bytes((public / filename).read_bytes())
            build_site(site, temp, hugo)
            if (public / "sitemap.xml").read_bytes() != (public / filename).read_bytes():
                raise ValueError(f"{filename}: expected identical generated and static XML")
        for edition in ("", "v1/"):
            for lang in ("en", "zh"):
                page = public / edition / ("" if lang == "en" else "zh") / "index.html"
                html = page.read_text()
                local = ("" if not edition and lang == "en" else f"{edition}{lang}/") + filename
                for label, path, suffix in (("Map", local, "?q=1#top"), ("English", f"{edition}en/{filename}", ""),
                                            ("Old Chinese", f"v1/zh/{filename}", "")):
                    href = base + path + suffix
                    marker = ' data-td-link="version"' if label == "Old Chinese" and not edition else ""
                    if f'<a href="{href}"{marker}>{label}</a>' not in html:
                        raise ValueError(f"{page}: {label} must point to {href}")
                    tag = ElementTree.parse(public / path).getroot().tag.rsplit("}", 1)[-1]
                    if tag != ("sitemapindex" if path == filename else "urlset"):
                        raise ValueError(f"{path}: unexpected sitemap kind {tag}")
                if filename != "sitemap.xml":
                    marker = ' data-td-link="file"' if edition else ""
                    if f'<a href="{base}sitemap.xml"{marker}>Static</a>' not in html:
                        raise ValueError(f"{page}: the old filename should reach the shared static file")
        _, errors = scan(public, None, "https://maps.example.org" + base)
        if errors:
            raise ValueError("\n".join(errors))


def check_reader_home(temp: Path, hugo: str) -> None:
    for name, options in (("disabled", {"disableKinds": ["home"]}),
                          ("never", {"cascade": [{"target": {"kind": "home"}, "build": {"render": "never"}}]}),
                          ("markdown", {"outputs": {"home": ["markdown"]}}),
                          ("indexes", {"outputs": {"home": ["LLMS", "NAVJSON"]}})):
        site = temp / f"reader-home-{name}"
        docs = site / "content/docs"
        docs.mkdir(parents=True)
        (docs / "reader.md").write_text("---\ntitle: Reader\n---\n")
        (site / "hugo.json").write_text(json.dumps({"theme": "oink", "baseURL": BASE, **options}))
        build_site(site, temp, hugo)
        public = site / "public"
        for relative in ("404.html", "docs/reader/index.html"):
            html = (public / relative).read_text()
            parsed = PageLinks()
            parsed.feed(html)
            brands = [a for tag, a in parsed.tags if "td-nav-brand" in (a.get("class") or "").split()]
            if (not brands or "ZgotmplZ" in html or any("href" in a for a in brands)
                    or any(tag == "a" and a.get("href") == "" for tag, a in parsed.tags)):
                raise ValueError(f"{name}/{relative}: expected a brand without an unpublished home link")
            if parsed.manifest and json.loads(parsed.manifest)["home"]:
                raise ValueError(f"{name}/{relative}: home shortcut points at a non-HTML output")
        if name == "indexes" and ("[Home page]" in (public / "llms.txt").read_text()
                                   or not json.loads((public / "navigation.json").read_text())["root"]["url"]):
            raise ValueError("machine-only home must keep its navigation identity and omit the reader home link")

    site = temp / "reader-home-fallback"
    docs = site / "shared/docs"
    docs.mkdir(parents=True)
    (site / "shared/_index.md").write_text("---\ntitle: Home\n---\n")
    (docs / "reader.md").write_text("---\ntitle: Reader\n---\n")
    (site / "hugo.json").write_text(json.dumps({
        "theme": "oink", "baseURL": BASE, "defaultContentVersion": "v2",
        "versions": {"v2": {"weight": 1}, "v1": {"weight": 2}},
        "module": {"mounts": [{"source": "shared", "target": "content", "sites": {"matrix": {"versions": ["v1", "v2"]}}}]},
        "cascade": [{"target": {"kind": "home", "sites": {"matrix": {"versions": ["v1"]}}}, "build": {"render": "never"}}],
    }))
    build_site(site, temp, hugo)
    public = site / "public"
    for relative in ("v1/docs/reader/index.html", "v1/404.html"):
        parsed = PageLinks()
        parsed.feed((public / relative).read_text())
        homes = [a["href"] for tag, a in parsed.tags if tag == "a" and a.get("rel") == "home"]
        if len(homes) < 2 or set(homes) != {"/"} or json.loads(parsed.manifest)["home"] != "/":
            raise ValueError(f"{relative}: reader links and shortcut must use the role's published home")
    _, errors = scan(public, None, BASE)
    if errors:
        raise ValueError("\n".join(errors))
    archived = public / "v1/docs/reader/index.html"
    archived.write_text(archived.read_text().replace('"home":"/"', '"home":"/docs/reader/"'))
    if not any("td-action-manifest" in err and "leaves /v1/" in err for err in scan(public, None, BASE)[1]):
        raise ValueError("a cross-edition home shortcut pointing at a regular page escaped the audit")


def check_sitemap_discovery(temp: Path, hugo: str) -> None:
    base = "https://maps.example.org/manual/"
    config = {
        "theme": "oink", "baseURL": base, "enableRobotsTXT": True, "sitemap": {"filename": "atlas.xml"},
        "defaultContentVersion": "stable", "defaultContentVersionInSubdir": True,
        "versions": {"old": {"weight": 3}, "stable": {"weight": 2}, "next": {"weight": 1}},
        "module": {"mounts": [{"source": "shared", "target": "content",
                               "sites": {"matrix": {"versions": ["old", "stable", "next"]}}}]},
    }
    for languages, multihost, expected_count in (
        (("en", "fr", "it"), False, 6), (("en", "fr"), True, 3), (("en",), False, 3), (("it",), False, 0),
        (("de",), False, 3),
    ):
        site = temp / ("sitemap-discovery-" + "-".join(languages))
        content = site / "shared"
        content.mkdir(parents=True)
        for lang in languages:
            (content / f"_index.{lang}.md").write_text("---\ntitle: Home\n---\n")
        config["languages"] = {lang: {"weight": i + 1} for i, lang in enumerate(languages)}
        config["defaultContentLanguage"] = languages[0]
        config["params"] = {"ui": {"noindex": languages == ("de",)}}
        if "it" in languages:
            config["languages"]["it"]["disableKinds"] = ["sitemap"]
        if multihost:
            for lang in languages:
                config["languages"][lang]["baseURL"] = f"https://{lang}.example.org/{lang}-manual/"
        (site / "hugo.json").write_text(json.dumps(config))
        build_site(site, temp, hugo)
        public = site / "public"
        for lang in (languages if multihost else [languages[0]]):
            root = public / lang if multihost else public
            host = config["languages"][lang].get("baseURL", base)
            documents = list(sitemap_documents(root))
            children = {urljoin(host, path.relative_to(root).as_posix()) for path, index, _ in documents if not index}
            if len(children) != expected_count:
                raise ValueError(f"{lang}: expected {expected_count} published maps, got {children}")
            populated = {urljoin(host, path.relative_to(root).as_posix())
                         for path, index, locations in documents if not index and locations}
            if languages == ("de",) and populated:
                raise ValueError(f"{root}: noindex produced sitemap entries")
            entry = populated
            for path, index, locations in documents:
                if index:
                    if set(locations) != populated or len(locations) != len(populated):
                        raise ValueError(f"{path}: index does not match the nonempty maps: {locations}")
                    entry = {urljoin(host, path.relative_to(root).as_posix())} if populated else set()
            robots = list(root.rglob("robots.txt"))
            if not robots or (len(languages) == 3 and entry == children):
                raise ValueError(f"{root}: missing robots.txt or multilingual sitemap index")
            for path in robots:
                locations = re.findall(r"^Sitemap: (.+)$", path.read_text(), re.M)
                if set(locations) != entry or len(locations) != len(entry):
                    raise ValueError(f"{path}: sitemap discovery {locations}, expected {entry}")

    site = temp / "sitemap-role-languages"
    (site / "shared").mkdir(parents=True)
    for lang in ("en", "fr"):
        (site / f"shared/_index.{lang}.md").write_text("---\ntitle: Home\n---\n")
        for i in range(24):
            (site / f"shared/guide-{i}.{lang}.md").write_text(f"---\ntitle: Guide {i}\n---\n")
    (site / "hugo.json").write_text(json.dumps({
        "theme": "oink", "baseURL": base, "defaultContentRole": "reader", "defaultContentLanguage": "en",
        "roles": {"reader": {"weight": 1}, "archive": {"weight": 2}},
        "languages": {"en": {"weight": 1}, "fr": {"weight": 2, "params": {"ui": {"roles": {"archive": {"index": False}}}}}},
        "params": {"ui": {"roles": {"archive": {"listed": False}}}},
        "module": {"mounts": [{"source": "shared", "target": "content", "sites": {"matrix": {"roles": ["reader", "archive"]}}}]},
    }))
    for environment in ("development", "production"):
        log = build_site(site, temp, hugo, environment=environment, metrics=(environment == "production"))
        if environment == "production":
            # Four site maps, each with at most two language inventories. The
            # index and robots may each enumerate all four maps separately.
            count = re.search(r"\b(\d+)\s+_partials/seo/sitemap-pages\.html$", log, re.M)
            if not count or int(count[1]) > 4 * (2 + 2):
                raise ValueError("sitemap alternates must reuse their language inventories across pages")
        children = ElementTree.parse(site / "public/sitemap.xml").findall("{*}sitemap/{*}loc")
        expected = {base + prefix + "sitemap.xml" for prefix in ("en/", "fr/", "archive/en/")}
        if {node.text for node in children} != expected:
            raise ValueError(f"{environment}: the index must use each language's indexing policy independently of its Space menu")


def check_output_lookup(temp: Path, hugo: str) -> None:
    site = temp / "output-lookup"
    for layer in ("shared", "latest", "archive"):
        (site / layer / "topics").mkdir(parents=True)
    (site / "hugo.yaml").write_text("""baseURL: https://lookup.example.org/manual/
theme: oink
defaultContentVersion: v2
versions: {v2: {weight: 1}, v1: {weight: 2}}
disableKinds: [taxonomy, term, rss, sitemap, '404']
outputFormats:
  markdown: {path: _raw}
  mirror: {mediaType: text/html, path: mirror, isHTML: true, permalinkable: true}
outputs: {home: [HTML], section: [HTML], page: [HTML, mirror]}
module:
  mounts:
    - {source: shared, target: content, sites: {matrix: {versions: [v1, v2]}}}
    - {source: latest, target: content, sites: {matrix: {versions: [v2]}}}
    - {source: archive, target: content, sites: {matrix: {versions: [v1]}}}
""")
    layouts = site / "layouts"
    layouts.mkdir()
    probe = ('{{ range .Params.refs }}{{ with $.GetPage . }}{{ .RelPermalink }}{{ end }}|'
             '{{ with partial "content/site-link.html" (dict "page" $ "value" . "quiet" true) }}'
             '{{ .state }}|{{ .href }}{{ end }}{{ "\\n" }}{{ end }}')
    for layout in ("page.html", "page.mirror.html"):
        (layouts / layout).write_text(probe)
    for layout in ("home.html", "section.html"):
        (layouts / layout).write_text("{{ .Title }}")
    topics = site / "shared/topics"
    (topics / "source.md").write_text("---\ntitle: Guide\nslug: guide\naliases: [old-guide, /_raw/topics/old-local/]\n---\n")
    (topics / "plain.md").write_text("---\ntitle: Plain\noutputs: [HTML]\naliases: /old/\n---\n")
    (topics / "reader.md").write_text("---\ntitle: Reader\nrefs: [source.md, ../guide/, /topics/guide/, "
                                     "../old-guide/, ../../old/]\n---\n")
    (topics / "export.md").write_text("---\ntitle: Export\noutputs: [markdown]\n---\n"
                                     "[local](../old-local/) [html](../../../topics/old-guide/) [absent](../old-guide/).\n")
    refs = "[../twin.md, ./../twin.md, ./../single.md, ././../single.md]"
    for layer, name in (("latest", "native"), ("archive", "old")):
        leaf = site / layer / "topics" / name
        leaf.mkdir()
        (leaf / "index.md").write_text(f"---\ntitle: Bundle\nrefs: {refs}\n---\n")
    for path in ("topics/twin.md", "twin.md", "topics/single.md"):
        (site / "latest" / path).write_text(f"---\ntitle: {path}\nversion_shared: true\n---\n")

    build_site(site, temp, hugo)
    public = site / "public"
    mirror = (public / "mirror/topics/reader/index.html").read_text().splitlines()
    guide = "/manual/mirror/topics/guide/"
    if mirror != [f"{guide}|page|{guide}", f"|page|{guide}", "|page|/manual/topics/guide/",
                  "|page|/manual/mirror/topics/old-guide/", "|missing|../../old/"]:
        raise ValueError(f"mirror source, published URL or alias resolved incorrectly: {mirror}")
    html = (public / "topics/reader/index.html").read_text().splitlines()
    if html[-1] != "|page|/manual/old/" or not (public / "old/index.html").is_file():
        raise ValueError("the scalar HTML alias must resolve to its published redirect")
    for edition in ("", "v1/"):
        export = (public / edition / "_raw/topics/export/index.md").read_text()
        for label, path in (("local", "_raw/topics/old-local/"), ("html", "topics/old-guide/")):
            if (f"[{label}](/manual/{edition}{path})" not in export or
                    not (public / edition / path / "index.html").is_file()):
                raise ValueError(f"{edition}Markdown-only page must reach the published alias {path}")
        if "[absent](../old-guide/)" not in export or (public / edition / "_raw/topics/old-guide/index.html").exists():
            raise ValueError(f"{edition}Markdown-only page claimed an unwritten alias")
    native = (public / "topics/native/index.html").read_text().splitlines()
    old = (public / "v1/topics/old/index.html").read_text().splitlines()
    targets = ["/manual/" + path for path in ("topics/twin/", "twin/", "topics/single/", "topics/single/")]
    if (native != [f"{url}|page|{url}" for url in targets] or old != [f"|latest|{url}" for url in targets]):
        raise ValueError(f"leaf fallback must follow the native GetPage lookup order: {native}, {old}")


def check_prefixed_output(temp: Path, hugo: str) -> None:
    """An output is named by its whole published address. With Markdown
    published under a path of its own, only that address is the output."""
    check_output_lookup(temp, hugo)
    check_standalone_sitemaps(temp, hugo)
    check_sitemap_discovery(temp, hugo)
    site = temp / "prefixed"
    docs = site / "content/docs"
    docs.mkdir(parents=True)
    base = "/my%20manual/" + quote("书") + "/"
    (site / "hugo.yaml").write_text(f"baseURL: https://prefixed.example.org{base}\ntheme: oink\n"
                                    "outputFormats: {markdown: {path: _raw}, alternate: {mediaType: text/html, "
                                    "path: mirror, permalinkable: true}}\n"
                                    "outputs: {home: [markdown, LLMS], section: [HTML, markdown], "
                                    "page: [HTML, markdown, alternate]}\n")
    layouts = site / "layouts"
    layouts.mkdir()
    # The same logical URL follows Hugo's current permalinkable output.
    (layouts / "page.alternate.html").write_text(
        '{{ range slice "/docs/guide/" "/en/docs/guide/" }}'
        '{{ (partial "content/site-link.html" (dict "page" $ "value" .)).href }}{{ "\\n" }}{{ end }}')
    (docs / "_index.md").write_text("---\ntitle: Docs\n---\n")
    (docs / "hidden.md").write_text("---\ntitle: Link only\nbuild: {render: link}\n---\n")
    (docs / "guide.md").write_text("---\ntitle: Guide\n---\n")
    (docs / "links.md").write_text("---\ntitle: Links\n---\n"
                                   "[published](/_raw/docs/guide/index.md) [source](/docs/guide/index.md) "
                                   "[logical](/docs/guide/) [selected](/en/docs/guide/)\n")
    build_site(site, temp, hugo)
    public = site / "public"
    html = (public / "docs/links/index.html").read_text()
    md = (public / "_raw/docs/links/index.md").read_text()
    for label, path in (("published", "_raw/docs/guide/index.md"), ("source", "docs/guide/"), ("logical", "docs/guide/"),
                        ("selected", "docs/guide/")):
        href = base + path
        anchor = re.search(rf'<a href="([^"]+)"[^>]*>{label}</a>', html)
        link = re.search(rf"\[{label}\]\(([^ )]+)\)", md)
        if not anchor or not link or any(unquote(m[1]) != unquote(href) for m in (anchor, link)):
            raise ValueError(f"prefixed site: {label} must link to {href} in both HTML and Markdown")
        if not (public / (path + "index.html" if path.endswith("/") else path)).is_file():
            raise ValueError(f"prefixed site: {label} points to an unwritten file")
    if "[Link only]" in (public / "_raw/docs/index.md").read_text():
        raise ValueError("prefixed site: the section Markdown lists an unwritten child")
    for file, label, path in (("_raw/docs/links/index.md", "llms.txt", "llms.txt"),
                              ("_raw/docs/index.md", "Guide", "docs/guide/"),
                              ("llms.txt", "Home page", "_raw/index.md")):
        match = re.search(rf"\[{re.escape(label)}\]\(([^ )]+)\)", (public / file).read_text())
        if not match or unquote(urlsplit(match[1]).path) != unquote(base + path):
            raise ValueError(f"{file}: invalid Markdown destination for {label}")
    mirror = (public / "mirror/docs/links/index.html").read_text().splitlines()
    if [unquote(line) for line in mirror] != [unquote(base + "mirror/docs/guide/")] * 2:
        raise ValueError(f"prefixed site: alternate output linked to {mirror}")


def check_multihost(public: Path, hosts: dict[str, str]) -> None:
    for lang, base in hosts.items():
        latest_links = (public / lang / "docs/links/index.html").read_text()
        latest_tags = PageLinks()
        latest_tags.feed(latest_links)
        latest_alternates = {a["hreflang"]: a["href"] for tag, a in latest_tags.tags if tag == "link" and "hreflang" in a}
        expected_latest = {code: urljoin(host, "docs/links/") for code, host in hosts.items()}
        expected_latest["x-default"] = urljoin(hosts["en"], "docs/links/")
        if latest_alternates != expected_latest:
            raise ValueError(f"{lang}: multihost latest hreflang {latest_alternates}")

        retired_source = (public / lang / "v3.2/docs/retired/index.html").read_text()
        retired_tags = PageLinks()
        retired_tags.feed(retired_source)
        retired_alternates = {a["hreflang"]: a["href"] for tag, a in retired_tags.tags if tag == "link" and "hreflang" in a}
        expected_retired = {code: urljoin(host, "v3.2/docs/retired/") for code, host in hosts.items()}
        expected_retired["x-default"] = urljoin(hosts["en"], "v3.2/docs/retired/")
        if retired_alternates != expected_retired:
            raise ValueError(f"{lang}: multihost retired hreflang {retired_alternates}")

        for page, targets in ((latest_tags, expected_latest), (retired_tags, expected_retired)):
            suggestions = {a.get("hreflang"): a.get("href") for tag, a in page.tags
                           if tag == "a" and "data-td-language-action" in a}
            if suggestions != {peer: targets[peer] for peer in hosts if peer != lang}:
                raise ValueError(f"{lang}: language suggestion points outside its translation: {suggestions}")

        folder = public / lang / "v4.1"
        source = (folder / "docs/links/index.html").read_text()
        markdown = (folder / "docs/links/index.md").read_text()
        prefix = urlsplit(base).path + "v4.1/"
        tags = PageLinks()
        tags.feed(source)
        canonicals = [a["href"] for tag, a in tags.tags if tag == "link" and a.get("rel") == "canonical"]
        alternates = {a["hreflang"]: a["href"] for tag, a in tags.tags if tag == "link" and "hreflang" in a}
        expected = {code: urljoin(host, "v4.1/docs/links/") for code, host in hosts.items()}
        if canonicals != [urljoin(base, "docs/links/")] or alternates:
            raise ValueError(f"{lang}: multihost v4.1 canonical/hreflang {canonicals} / {alternates}")
        if not any(a.get("data-td-index-src", "").startswith(urlsplit(base).path + f"offline-search-index.v4.1.{lang}.")
                   for _, a in tags.tags):
            raise ValueError(f"{lang}: multihost search index")
        if f'content="0; url={prefix}docs/"' not in (folder / "index.html").read_text():
            raise ValueError(f"{lang}: multihost redirect")
        links = {"local" if lang == "zh" else "Install": prefix + "docs/install/"}
        if lang == "zh":
            links.update(english=urljoin(hosts["en"], "v4.1/docs/install/"),
                         fallback=urljoin(urlsplit(base).path, "blog/"))
            if f'<a href="{expected["en"]}">原文</a>' not in source:
                raise ValueError("translation notice must point to the authoritative host")
        for label, href in links.items():
            if not re.search(r'href="' + re.escape(href) + r'"[^>]*>' + label + r'</a>', source) or f"[{label}]({href})" not in markdown:
                raise ValueError(f"{lang}: multihost {label} link should be {href}")


def check_version_canonical_fallbacks(temp: Path, hugo: str) -> None:
    """Verify prerelease, intermediate-edition fallback, and version cascade noindex."""
    site = temp / "canonical-fallbacks"
    for layer in ("all", "rc-only", "v4", "v3-v2", "v2", "v1-noindex"):
        (site / layer / "docs").mkdir(parents=True)
    (site / "hugo.yaml").write_text("""baseURL: https://example.org/manual/
title: Canonical fallbacks
theme: oink
defaultContentLanguage: en
defaultContentVersion: v4
languages:
  en: {weight: 1}
  fr: {weight: 2}
params:
  version_home: /docs
  ui: {blog_index_size: 1}
outputs:
  home: [HTML, print]
  page: [HTML, print]
versions:
  v5rc: {weight: 1}
  v4: {weight: 2}
  v3: {weight: 3}
  v2: {weight: 4}
  v1: {weight: 5}
cascade:
  - target: {sites: {matrix: {versions: [v1]}}}
    params: {noindex: true}
module:
  mounts:
    - {source: all, target: content, sites: {matrix: {versions: [v5rc, v4, v3, v2, v1]}}}
    - {source: v4, target: content, sites: {matrix: {versions: [v4]}}}
    - {source: v2, target: content, sites: {matrix: {versions: [v2]}}}
    - {source: rc-only, target: content, sites: {matrix: {versions: [v5rc]}}}
    - {source: v3-v2, target: content, sites: {matrix: {versions: [v3, v2]}}}
    - {source: v1-noindex, target: content, sites: {matrix: {versions: [v1]}}}
""")
    (site / "all/docs/shared.md").write_text("---\ntitle: Shared\n---\n")
    (site / "rc-only/docs/upcoming.md").write_text("---\ntitle: Upcoming\n---\n")
    (site / "v3-v2/docs/createlang.md").write_text("---\ntitle: Removed in v4\n---\n")
    (site / "v1-noindex/docs/ancient.md").write_text("---\ntitle: Ancient\n---\n")
    (site / "all/docs/shared.fr.md").write_text("---\ntitle: Partagé\n---\n")
    for layer in ("v2", "rc-only"):
        (site / layer / "docs/rc-or-old.md").write_text("---\ntitle: Discontinuous\n---\n")
    for layer, slug in (("v4", "new-slug"), ("v3-v2", "old-slug")):
        (site / layer / "docs/renamed.md").write_text(f"---\ntitle: Renamed\nslug: {slug}\n---\n")
        hidden = str(layer == "v4").lower()
        (site / layer / "docs/restricted.md").write_text(f"---\ntitle: Restricted\nnoindex: {hidden}\n---\n")
    (site / "all/blog").mkdir()
    for name in ("_index", "a", "b"):
        for lang in ("en", "fr"):
            (site / f"all/blog/{name}.{lang}.md").write_text(f"---\ntitle: {name}\n---\n")
    build_site(site, temp, hugo)
    public = site / "public"
    expected_canonicals = {
        "v2/docs/rc-or-old/index.html": "https://example.org/manual/v2/docs/rc-or-old/",
        "v5rc/docs/rc-or-old/index.html": "https://example.org/manual/v5rc/docs/rc-or-old/",
        "v2/docs/restricted/index.html": "https://example.org/manual/v3/docs/restricted/",
        "v3/docs/old-slug/index.html": "https://example.org/manual/docs/new-slug/",
        "v3/_print/docs/old-slug/index.html": "https://example.org/manual/v3/docs/old-slug/",
        "docs/shared/index.html": "https://example.org/manual/docs/shared/",
        "v5rc/docs/shared/index.html": "https://example.org/manual/docs/shared/",
        "v3/docs/shared/index.html": "https://example.org/manual/docs/shared/",
        "v2/docs/shared/index.html": "https://example.org/manual/docs/shared/",
        # A noindex edition keeps self-canonical rather than mixing noindex with cross-page canonical.
        "v1/docs/shared/index.html": "https://example.org/manual/v1/docs/shared/",
        # A brand-new page in v5rc above defaultVersion stays self-canonical.
        "v5rc/docs/upcoming/index.html": "https://example.org/manual/v5rc/docs/upcoming/",
        # Removed in v4 (and absent in v5rc): v3 is self-canonical; v2 consolidates to v3 (never v5rc or home).
        "v3/docs/createlang/index.html": "https://example.org/manual/v3/docs/createlang/",
        "v2/docs/createlang/index.html": "https://example.org/manual/v3/docs/createlang/",
        "v1/docs/ancient/index.html": "https://example.org/manual/v1/docs/ancient/",
    }
    def head(rel):
        parsed = PageLinks()
        parsed.feed((public / rel).read_text().partition("</head>")[0])
        return parsed

    for rel, wanted in expected_canonicals.items():
        if head(rel).canonicals != [wanted]:
            raise ValueError(f"{rel}: expected exactly one canonical {wanted}")
    for rel in ("v1/docs/shared/index.html", "v1/docs/ancient/index.html"):
        if head(rel).robots != "noindex, follow":
            raise ValueError(f"{rel}: cascaded version noindex did not emit noindex, follow")
    home = head("v3/index.html")
    if home.robots != "noindex, nofollow" or not home.refresh:
        raise ValueError("the indexed role's older home redirect must block indexing")
    base = "https://example.org/manual/"
    for path, target in (("v3/blog/", "blog/"), ("v3/blog/page/2/", "v3/blog/page/2/")):
        html = (public / path / "index.html").read_text()
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])["@graph"]
        metadata = head(path + "index.html")
        if (metadata.canonicals != [base + target] or graph[0]["url"] != base + path
                or [attrs.get("content") for tag, attrs in metadata.tags if attrs.get("property") == "og:url"] != [base + path]
                or any("hreflang" in attrs for tag, attrs in metadata.tags if tag == "link")):
            raise ValueError(f"{path}: archived blog pagination mixed page and canonical identities")
    _, problems = scan(public, ["v3"], base)
    if problems:
        raise ValueError(f"published version canonical scan failed: {problems}")
    # Mutate real Hugo pages. Check direction and missing consolidation even
    # when only one edition is selected and peer HTML has a different slug.
    damaged = {
        "docs/shared/": "v2/docs/shared/",
        "v2/docs/rc-or-old/": "v5rc/docs/rc-or-old/",
        "v2/docs/restricted/": "v2/docs/restricted/",
        "v3/docs/old-slug/": "v2/docs/old-slug/",
        "v2/docs/old-slug/": "v3/docs/old-slug/",
        "v3/blog/page/2/": "v3/blog/",
    }
    for route, wrong in damaged.items():
        path = public / route / "index.html"
        html = path.read_text()
        url = head(route + "index.html").canonicals[0]
        path.write_text(html.replace(f'rel="canonical" href="{url}"', f'rel="canonical" href="{base}{wrong}"'))
    missing = public / "v2/docs/shared/index.html"
    missing.write_text(re.sub(r'<link rel="canonical"[^>]*>', '', missing.read_text()))
    for selection in (None, ["v2"]):
        _, issues = scan(public, selection, base)
        expected = {route + "index.html" for route in damaged if not selection or route.startswith("v2/")}
        expected.add("v2/docs/shared/index.html")
        if {err.split(":")[0] for err in issues} != expected:
            raise ValueError(f"canonical mutations {selection}: unexpected diagnostics {issues}")
    if ElementTree.parse(public / "v1/en/sitemap.xml").findall("{*}url/{*}loc"):
        raise ValueError("v1/en/sitemap.xml should be empty when cascade sets noindex: true")
    v3_locs = {e.text for e in ElementTree.parse(public / "v3/en/sitemap.xml").findall("{*}url/{*}loc")}
    v2_locs = {e.text for e in ElementTree.parse(public / "v2/en/sitemap.xml").findall("{*}url/{*}loc")}
    if "https://example.org/manual/v3/docs/createlang/" not in v3_locs or "https://example.org/manual/v3/docs/shared/" in v3_locs:
        raise ValueError(f"v3/en/sitemap.xml should keep createlang and omit shared: {v3_locs}")
    if "https://example.org/manual/v2/docs/createlang/" in v2_locs:
        raise ValueError(f"v2/en/sitemap.xml should omit createlang canonicalized to v3: {v2_locs}")

    build_site(site, temp, hugo, environment="development")
    rel = "v3/docs/shared/index.html"
    preview = head(rel)
    if (preview.robots != "noindex, nofollow" or preview.canonicals != [base + "v3/docs/shared/"]
            or any("hreflang" in attrs for _, attrs in preview.tags)
            or 'href="/manual/v3/fr/docs/shared/"' not in (public / rel).read_text()):
        raise ValueError("preview must keep its own canonical and reader switcher, and omit hreflang")
    if any(ElementTree.parse(p).find("{*}url") is not None for p in public.rglob("sitemap.xml")):
        raise ValueError("non-production sitemap contained an indexable URL")


def check_url_consensus_contracts(temp: Path, hugo: str) -> None:
    """Verify route-guard precedence, explicit version_shared, language boundaries,
    image query/fragment binding, multihost bare-role redirects, and copy_version_link."""
    # 1a. Default-edition custom route (/v4.1/both/) beats stripping /v4.1/ to an older source slug.
    s1a = temp / "consensus-default-shadow"
    for d in ("latest", "v41/docs"):
        (s1a / d).mkdir(parents=True)
    (s1a / "hugo.yaml").write_text("""baseURL: https://example.org/manual/
theme: oink
defaultContentVersion: v4.2
versions: {v4.2: {weight: 1}, v4.1: {weight: 2}}
outputs: {home: [HTML], page: [HTML, markdown]}
module:
  mounts:
    - {source: latest, target: content, sites: {matrix: {versions: [v4.2]}}}
    - {source: v41, target: content, sites: {matrix: {versions: [v4.1]}}}
""")
    (s1a / "latest/custom.md").write_text(
        "---\ntitle: Custom v42\nurl: /v4.1/both/\naliases: [/v4.1/alias-both/, '/v4.1/done-100%/']\n---\n")
    # A valid %25 names an alias with a literal percent sign; the decoded
    # route must be escaped again rather than abort the build.
    (s1a / "latest/reader.md").write_text(
        "---\ntitle: Reader\n---\n"
        "[shadow](/v4.1/both/) [shadow-alias](/v4.1/alias-both/) "
        "[shadow-md](/v4.1/both/index.md) [real-v41](/v4.1/docs/guide/)\n\n"
        "[percent-alias](/v4.1/done-100%25/)\n")
    (s1a / "v41/both.md").write_text("---\ntitle: Moved v41\nslug: moved-away\n---\n")
    (s1a / "v41/docs/guide.md").write_text("---\ntitle: V41 Guide\n---\n")
    build_site(s1a, temp, hugo)
    r1a_html = (s1a / "public/reader/index.html").read_text(encoding="utf-8")
    r1a_md = (s1a / "public/reader/index.md").read_text(encoding="utf-8")
    for label, href, marker in (
        ("shadow", "/manual/v4.1/both/", ""),
        ("shadow-alias", "/manual/v4.1/alias-both/", ""),
        ("shadow-md", "/manual/v4.1/both/index.md", ""),
        ("real-v41", "/manual/v4.1/docs/guide/", ' data-td-link="version"'),
        ("percent-alias", "/manual/v4.1/done-100%25/", ""),
    ):
        if f'<a href="{href}"{marker}>{label}</a>' not in r1a_html or f"[{label}]({href})" not in r1a_md:
            raise ValueError(f"default-shadow {label}: expected {href} ({marker}) in HTML and Markdown")

    # 1b. Archived nested route (/manual/v4.2/v4.1/both/) must NOT hijack /v4.1/both/ owned by v4.1.
    s1b = temp / "consensus-nested-history"
    for d in ("v43/docs", "v42", "v41"):
        (s1b / d).mkdir(parents=True)
    (s1b / "hugo.yaml").write_text("""baseURL: https://example.org/manual/
theme: oink
defaultContentVersion: v4.3
versions: {v4.3: {weight: 1}, v4.2: {weight: 2}, v4.1: {weight: 3}}
outputs: {home: [HTML], page: [HTML, markdown]}
module:
  mounts:
    - {source: v43, target: content, sites: {matrix: {versions: [v4.3]}}}
    - {source: v42, target: content, sites: {matrix: {versions: [v4.2]}}}
    - {source: v41, target: content, sites: {matrix: {versions: [v4.1]}}}
""")
    (s1b / "v43/docs/guide.md").write_text("---\ntitle: V43\n---\n")
    (s1b / "v42/custom.md").write_text("---\ntitle: Nested inside v42\nurl: v4.1/both/\n---\n")
    (s1b / "v42/reader.md").write_text(
        "---\ntitle: V42 Reader\n---\n"
        "[v41](/v4.1/both/) [deployed-v41](/manual/v4.1/both/) [nested](/v4.2/v4.1/both/)\n")
    (s1b / "v41/both.md").write_text("---\ntitle: Owned by v41\n---\n")
    build_site(s1b, temp, hugo)
    r1b_html = (s1b / "public/v4.2/reader/index.html").read_text(encoding="utf-8")
    for label, href, marker in (
        ("v41", "/manual/v4.1/both/", ' data-td-link="version"'),
        ("deployed-v41", "/manual/v4.1/both/", ' data-td-link="version"'),
        ("nested", "/manual/v4.2/v4.1/both/", ""),
    ):
        if f'<a href="{href}"{marker}>{label}</a>' not in r1b_html:
            raise ValueError(f"nested-history {label}: expected {href} ({marker}), got:\n{r1b_html}")

    # 1c. A source file whose logical path starts with another version (v2/v1/both.md)
    # must not answer /v1/both/ or /manual/v1/both/. An undotted name reaches the
    # HTML hook's fast path; a dotted one reaches site-link. HTML and Markdown agree.
    s1c = temp / "consensus-nested-source"
    for d in ("v3/docs", "v2/v1", "v2/v0.9", "v1", "v09"):
        (s1c / d).mkdir(parents=True)
    (s1c / "hugo.yaml").write_text("""baseURL: https://example.org/manual/
theme: oink
defaultContentVersion: v3
versions: {v3: {weight: 1}, v2: {weight: 2}, v1: {weight: 3}, v0.9: {weight: 4}}
outputs: {home: [HTML], page: [HTML, markdown]}
module:
  mounts:
    - {source: v3, target: content, sites: {matrix: {versions: [v3]}}}
    - {source: v2, target: content, sites: {matrix: {versions: [v2]}}}
    - {source: v1, target: content, sites: {matrix: {versions: [v1]}}}
    - {source: v09, target: content, sites: {matrix: {versions: [v0.9]}}}
""")
    (s1c / "v3/docs/guide.md").write_text("---\ntitle: V3\n---\n")
    (s1c / "v1/both.md").write_text("---\ntitle: Owned by v1\n---\n")
    (s1c / "v09/both.md").write_text("---\ntitle: Owned by v0.9\n---\n")
    (s1c / "v2/v1/both.md").write_text("---\ntitle: Nested v1 source\n---\n")
    (s1c / "v2/v0.9/both.md").write_text("---\ntitle: Nested v0.9 source\n---\n")
    (s1c / "v2/reader.md").write_text(
        "---\ntitle: V2 Reader\n---\n"
        "[v1](/v1/both/) [deployed-v1](/manual/v1/both/) [nested-v1](/v2/v1/both/) "
        "[v09](/v0.9/both/) [deployed-v09](/manual/v0.9/both/) [nested-v09](/v2/v0.9/both/)\n")
    build_site(s1c, temp, hugo)
    r1c_html = (s1c / "public/v2/reader/index.html").read_text(encoding="utf-8")
    r1c_md = (s1c / "public/v2/reader/index.md").read_text(encoding="utf-8")
    for label, href, marker in (
        ("v1", "/manual/v1/both/", ' data-td-link="version"'),
        ("deployed-v1", "/manual/v1/both/", ' data-td-link="version"'),
        ("nested-v1", "/manual/v2/v1/both/", ""),
        ("v09", "/manual/v0.9/both/", ' data-td-link="version"'),
        ("deployed-v09", "/manual/v0.9/both/", ' data-td-link="version"'),
        ("nested-v09", "/manual/v2/v0.9/both/", ""),
    ):
        if f'<a href="{href}"{marker}>{label}</a>' not in r1c_html or f"[{label}]({href})" not in r1c_md:
            raise ValueError(f"nested-source {label}: expected {href} ({marker}) in HTML and Markdown:\n{r1c_html}\n{r1c_md}")

    # 2 & 3. Explicit version_shared inheritance/opt-out/validation + same-role vs cross-role language locks.
    s2 = temp / "consensus-shared-and-lang"
    for d in ("pub-v42/blog", "pub-v42/operators", "pub-v42/docs", "pub-v41/docs", "spec-v41/design"):
        (s2 / d).mkdir(parents=True)
    (s2 / "hugo.yaml").write_text("""baseURL: https://example.org/manual/
theme: oink
defaultContentRole: public
defaultContentVersion: v4.2
defaultContentLanguage: en
roles: {public: {weight: 1}, spec: {weight: 2}}
versions: {v4.2: {weight: 1}, v4.1: {weight: 2}}
languages: {en: {weight: 1}, zh: {weight: 2}}
outputs: {home: [HTML], section: [HTML], page: [HTML, markdown]}
cascade:
  - target: {sites: {matrix: {roles: [spec], languages: [en]}}}
    build: {list: never, render: never}
  - target: {sites: {matrix: {roles: [spec], versions: [v4.2]}}}
    build: {list: never, render: never}
module:
  mounts:
    - {source: pub-v42, target: content, sites: {matrix: {roles: [public], versions: [v4.2]}}}
    - {source: pub-v41, target: content, sites: {matrix: {roles: [public], versions: [v4.1]}}}
    - {source: spec-v41, target: content, sites: {matrix: {roles: [spec], versions: [v4.1], languages: [zh]}}}
""")
    # Default-language blog/_index.md sets version_shared: true; zh section inherits via translation peer.
    (s2 / "pub-v42/blog/_index.md").write_text("---\ntitle: Blog\nversion_shared: true\n---\n")
    (s2 / "pub-v42/blog/_index.zh.md").write_text("---\ntitle: 博客\n---\n")
    (s2 / "pub-v42/blog/post.md").write_text("---\ntitle: Post\naliases: [/blog/old-post/]\n---\n")
    (s2 / "pub-v42/blog/post.zh.md").write_text("---\ntitle: 文章\n---\n")
    (s2 / "pub-v42/blog/private-draft.md").write_text("---\ntitle: Unshared\nversion_shared: false\n---\n")
    (s2 / "pub-v42/operators/_index.md").write_text("---\ntitle: Operators\n---\n")
    (s2 / "pub-v42/operators/setup.md").write_text("---\ntitle: Setup\naliases: [/earlier.html]\n---\n")
    (s2 / "pub-v42/operators/bad-flag.md").write_text("---\ntitle: BadFlag\nversion_shared: 'yes'\n---\n")
    (s2 / "pub-v42/docs/en-caller.md").write_text(
        "---\ntitle: Caller\n---\n"
        "[bare-cn](/v4.1/docs/cn-only/) [self-role-cn](/public/v4.1/docs/cn-only/) "
        "[explicit-zh](/v4.1/zh/docs/cn-only/) [cross-role](/spec/v4.1/design/storage/) "
        "[cross-role-en](/spec/v4.1/en/design/storage/)\n")
    (s2 / "pub-v41/docs/cn-only.zh.md").write_text("---\ntitle: 仅中文\n---\n")
    (s2 / "pub-v41/docs/enonly.md").write_text("---\ntitle: English only\n---\n")
    # An unshared page's Markdown output or .html alias in the default edition
    # is not a static file of an older one.
    (s2 / "pub-v41/docs/strict.md").write_text(
        "---\ntitle: Strict\n---\n"
        "[unshared-md](/operators/setup/index.md) [unshared-alias](/earlier.html) "
        "[shared-md](/blog/post/index.md)\n")
    (s2 / "pub-v41/docs/reader.md").write_text(
        "---\ntitle: V41 En\n---\n"
        "[blog](/blog/post/) [blog-alias](/blog/old-post/) [optout](/blog/private-draft/) "
        "[ops](/operators/setup/) [bad](/operators/bad-flag/)\n")
    (s2 / "pub-v41/docs/reader.zh.md").write_text(
        "---\ntitle: V41 Zh\n---\n[blog](/blog/post/) [ops](/operators/setup/)\n")
    # The public role has a zh edition, so an unnamed language stays zh, with
    # or without a role prefix; enonly has no zh translation.
    (s2 / "spec-v41/design/storage.zh.md").write_text(
        "---\ntitle: 存储设计\n---\n"
        "[bare-version](/v4.1/docs/enonly/) [self-version](/spec/v4.1/docs/enonly/) "
        "[other-version](/public/v4.1/docs/enonly/) [peer-zh](/v4.1/docs/cn-only/) "
        "[implicit-markdown](/operators/setup/index.md)\n")
    log2 = build_site(s2, temp, hugo)
    if 'version_shared must be true or false; got "yes"' not in log2:
        raise ValueError(f"expected version_shared boolean diagnostic, got:\n{log2}")
    v41_en = (s2 / "public/v4.1/docs/reader/index.html").read_text(encoding="utf-8")
    for label, href, marker in (
        ("blog", "/manual/blog/post/", "latest"),
        ("blog-alias", "/manual/blog/old-post/", "latest"),
        ("optout", "/blog/private-draft/", "missing"),
        ("ops", "/operators/setup/", "missing"),
        ("bad", "/operators/bad-flag/", "missing"),
    ):
        if f'<a href="{href}" data-td-link="{marker}">{label}</a>' not in v41_en:
            raise ValueError(f"v4.1 en {label}: expected {href} ({marker})")
    v41_zh = (s2 / "public/v4.1/zh/docs/reader/index.html").read_text(encoding="utf-8")
    if ('<a href="/manual/zh/blog/post/" data-td-link="latest">blog</a>' not in v41_zh
            or '<a href="/operators/setup/" data-td-link="missing">ops</a>' not in v41_zh):
        raise ValueError(f"v4.1 zh shared/unshared links resolved unexpectedly:\n{v41_zh}")
    strict = (s2 / "public/v4.1/docs/strict/index.html").read_text(encoding="utf-8")
    for label, href, marker in (
        ("unshared-md", "/operators/setup/index.md", "missing"),
        ("unshared-alias", "/earlier.html", "missing"),
        ("shared-md", "/manual/blog/post/index.md", "latest"),
    ):
        if f'<a href="{href}" data-td-link="{marker}">{label}</a>' not in strict:
            raise ValueError(f"strict export {label}: expected {href} ({marker}), got:\n{strict}")
    for dest in ("/operators/setup/index.md", "/earlier.html"):
        if f'unresolved site link "{dest}" in docs/strict.md [v4.1 en]' not in log2:
            raise ValueError(f"strict export {dest}: missing diagnostic:\n{log2}")
    storage = (s2 / "public/spec/v4.1/zh/design/storage/index.html").read_text(encoding="utf-8")
    for label, href, marker in (
        ("bare-version", "/v4.1/docs/enonly/", "missing"),
        ("self-version", "/spec/v4.1/docs/enonly/", "missing"),
        ("other-version", "/public/v4.1/docs/enonly/", "missing"),
        ("peer-zh", "/manual/v4.1/zh/docs/cn-only/", "role"),
        ("implicit-markdown", "/operators/setup/index.md", "missing"),
    ):
        if f'<a href="{href}" data-td-link="{marker}">{label}</a>' not in storage:
            raise ValueError(f"spec zh language lock {label}: expected {href} ({marker}), got:\n{storage}")
    caller_en = (s2 / "public/docs/en-caller/index.html").read_text(encoding="utf-8")
    for label, href, marker in (
        ("bare-cn", "/v4.1/docs/cn-only/", "missing"),
        ("self-role-cn", "/public/v4.1/docs/cn-only/", "missing"),
        ("explicit-zh", "/manual/v4.1/zh/docs/cn-only/", "version"),
        ("cross-role", "/manual/spec/v4.1/zh/design/storage/", "role"),
        ("cross-role-en", "/spec/v4.1/en/design/storage/", "missing"),
    ):
        if f'<a href="{href}" data-td-link="{marker}">{label}</a>' not in caller_en:
            raise ValueError(f"language boundary {label}: expected {href} ({marker}), got:\n{caller_en}")

    # 4. Local bundle & global asset images with ?query#fragment in HTML, zoom, resize, and Markdown export.
    import shutil
    s4 = temp / "consensus-images"
    bundle4 = s4 / "content/docs/leaf"
    assets4 = s4 / "assets"
    bundle4.mkdir(parents=True)
    assets4.mkdir(parents=True)
    (s4 / "hugo.yaml").write_text("""baseURL: https://example.org/manual/
theme: oink
outputs: {home: [HTML], section: [HTML], page: [HTML, markdown]}
markup:
  goldmark:
    parser:
      wrapStandAloneImageWithinParagraph: false
      attribute:
        block: true
params:
  ui: {image_zoom: true}
""")
    (s4 / "content/docs/_index.md").write_text("---\ntitle: Docs\n---\n")
    (bundle4 / "diagram.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>')
    (assets4 / "banner.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>')
    shutil.copyfile(ROOT / "tests/site/content/fixtures/media-primitives/page.png", bundle4 / "photo.png")
    (bundle4 / "index.md").write_text(
        "---\ntitle: Leaf\nfeatured_image: diagram.svg?card=1\n---\n\n"
        "![Diagram](diagram.svg?rev=7#box)\n\n"
        "![Photo](photo.png?v=2#crop)\n{command=\"Fit\" options=\"48x32\"}\n\n"
        "![Banner](/banner.svg?theme=dark#icon)\n\n"
        "{{< fig src=\"photo.png?v=2#crop\" alt=\"FigPhoto\" caption=\"Cap\" />}}\n")
    build_site(s4, temp, hugo)
    img_html = (s4 / "public/docs/leaf/index.html").read_text(encoding="utf-8")
    img_md = (s4 / "public/docs/leaf/index.md").read_text(encoding="utf-8")
    for expected_src in (
        "/manual/docs/leaf/diagram.svg?rev=7#box",
        "/manual/banner.svg?theme=dark#icon",
    ):
        if f'src="{expected_src}"' not in img_html:
            raise ValueError(f"image query/fragment lost in HTML for {expected_src}:\n{img_html}")
    if (not re.search(r'src="/manual/docs/leaf/photo_hu_[^"]+\.png\?v=2#crop"', img_html)
            or 'data-td-image-zoom="/manual/docs/leaf/photo.png?v=2#crop"' not in img_html
            or "![FigPhoto](/manual/docs/leaf/photo.png?v=2#crop)" not in img_md):
        raise ValueError(f"processed/figure image lost query/fragment or zoom target:\n{img_html}\n{img_md}")

    # 5a. Multihost role-root-redirect with defaultContentVersionInSubdir: true emits per-host byHost map.
    s5a = temp / "consensus-multihost-vsubdir"
    for d in ("pub-en/docs", "pub-zh/docs", "team-en/docs", "team-zh/docs"):
        (s5a / d).mkdir(parents=True)
        (s5a / d.split("/")[0] / "_index.md").write_text("---\ntitle: Home\n---\n")
        (s5a / d / "guide.md").write_text("---\ntitle: Guide\n---\n")
    (s5a / "hugo.yaml").write_text("""theme: oink
defaultContentRole: public
defaultContentVersion: v2
defaultContentVersionInSubdir: true
roles: {public: {weight: 1}, team: {weight: 2}}
versions: {v2: {weight: 1}}
languages:
  en: {weight: 1, baseURL: 'https://en.example.org/site/'}
  zh: {weight: 2, baseURL: 'https://zh.example.org/manual/'}
segments:
  public_only: {includes: [{sites: {matrix: {roles: [public]}}}]}
module:
  mounts:
    - {source: pub-en, target: content, sites: {matrix: {roles: [public], languages: [en]}}}
    - {source: pub-zh, target: content, sites: {matrix: {roles: [public], languages: [zh]}}}
    - {source: team-en, target: content, sites: {matrix: {roles: [team], languages: [en]}}}
    - {source: team-zh, target: content, sites: {matrix: {roles: [team], languages: [zh]}}}
""")
    build_site(s5a, temp, hugo)
    for host_dir in ("en", "zh"):
        stub = (s5a / "public" / host_dir / "team/index.html").read_text(encoding="utf-8")
        if ("https://en.example.org/site/team/" not in stub
                or "https://en.example.org/site/team/v2/" not in stub
                or "https://zh.example.org/manual/team/" not in stub
                or "https://zh.example.org/manual/team/v2/" not in stub
                or "location.search" not in stub or "location.hash" not in stub):
            raise ValueError(f"multihost {host_dir}/team/index.html missing byHost or search/hash script:\n{stub}")
    # 5d. A role with content on one host only: Hugo copies the entry into every
    # host's tree, so each copy must name the one target absolutely and match
    # byte for byte. A host path with %20 keys byHost as location.pathname does.
    s5d = temp / "consensus-multihost-one-target"
    shutil.copytree(s5a, s5d, ignore=shutil.ignore_patterns("public"))
    config5d = (s5a / "hugo.yaml").read_text().replace(
        "https://zh.example.org/manual/", "https://zh.example.org/hand%20book/")
    (s5d / "hugo.yaml").write_text(
        config5d + "cascade:\n  - target: {sites: {matrix: {roles: [team], languages: [zh]}}}\n"
        "    build: {list: never, render: never}\n")
    build_site(s5d, temp, hugo)
    copies = {host_dir: (s5d / "public" / host_dir / "team/index.html").read_text(encoding="utf-8")
              for host_dir in ("en", "zh")}
    if copies["en"] != copies["zh"]:
        raise ValueError("multihost one-target: the team entry differs between host trees")
    if ('content="0; url=https://en.example.org/site/team/v2/"' not in copies["zh"]
            or 'var target = "https://en.example.org/site/team/v2/"' not in copies["zh"]):
        raise ValueError(f"multihost one-target: zh/team/index.html must name the en target absolutely:\n{copies['zh']}")
    (s5d / "hugo.yaml").write_text(config5d)
    shutil.rmtree(s5d / "public")
    build_site(s5d, temp, hugo)
    stub5d = (s5d / "public/zh/team/index.html").read_text(encoding="utf-8")
    if ('"https://zh.example.org/hand%20book/team/":"https://zh.example.org/hand%20book/team/v2/"' not in stub5d
            or stub5d != (s5d / "public/en/team/index.html").read_text(encoding="utf-8")):
        raise ValueError(f"multihost %20 host path: byHost must use the encoded pathname in identical copies:\n{stub5d}")

    # 5c. Segment build for public_only must not emit team/index.html.
    seg_dest = temp / "consensus-segment-out"
    seg_res = run_hugo_process(
        [hugo, "--source", str(s5a), "--themesDir", str(ROOT.parent),
         "--destination", str(seg_dest), "--cacheDir", str(temp / "cache"),
         "--renderSegments", "public_only", "--noBuildLock"],
        capture_output=True, text=True,
    )
    if seg_res.returncode or list(seg_dest.rglob("team/index.html")):
        raise ValueError(f"--renderSegments public_only unexpectedly emitted team/index.html: {seg_res.stdout}{seg_res.stderr}")

    # 5b. Multihost asymmetric role: scoped kind cascade renders per-host redirect cleanly;
    # broad cascade suppressing home on only one host warns without duplicate-path collision.
    s5b = temp / "consensus-multihost-partial-home"
    for d in ("pub-en/docs", "pub-zh/docs", "team-en/docs"):
        (s5b / d).mkdir(parents=True)
        (s5b / d.split("/")[0] / "_index.md").write_text("---\ntitle: NativeHome\n---\n")
        (s5b / d / "guide.md").write_text("---\ntitle: TeamGuide\n---\n")
    base5b = """theme: oink
defaultContentRole: public
defaultContentVersion: v2
roles: {public: {weight: 1}, team: {weight: 2}}
versions: {v2: {weight: 1}}
languages:
  en: {weight: 1, baseURL: 'https://en.example.org/site/'}
  zh: {weight: 2, baseURL: 'https://zh.example.org/manual/'}
module:
  mounts:
    - {source: pub-en, target: content, sites: {matrix: {roles: [public], languages: [en]}}}
    - {source: pub-zh, target: content, sites: {matrix: {roles: [public], languages: [zh]}}}
    - {source: team-en, target: content, sites: {matrix: {roles: [team], languages: [en]}}}
"""
    (s5b / "hugo.yaml").write_text(
        base5b + "cascade:\n  - target: {kind: '{page,section,taxonomy,term}', sites: {matrix: {roles: [team], languages: [zh]}}}\n    build: {list: never, render: never}\n"
    )
    res5b = run_hugo_process(
        [hugo, "--source", str(s5b), "--themesDir", str(ROOT.parent),
         "--destination", str(s5b / "public"), "--cacheDir", str(temp / "cache"),
         "--printPathWarnings", "--noBuildLock"],
        capture_output=True, text=True,
    )
    log5b = res5b.stdout + res5b.stderr
    if res5b.returncode or "Duplicate target paths" in log5b or "[oink-role-entry]" in log5b:
        raise ValueError(f"multihost scoped-cascade failed or warned:\n{log5b}")
    en_team_home = (s5b / "public/en/team/index.html").read_text(encoding="utf-8")
    zh_team_home = (s5b / "public/zh/team/index.html").read_text(encoding="utf-8")
    if "data-td-preset" not in en_team_home or 'http-equiv="refresh"' in en_team_home:
        raise ValueError("multihost en/team/index.html lost its native HTML home")
    if 'content="0; url=https://en.example.org/site/team/"' not in zh_team_home:
        raise ValueError(f"multihost zh/team/index.html did not redirect to en team entry:\n{zh_team_home}")
    # Broad cascade suppressing home on zh only must warn [oink-role-entry] and never duplicate en/team/index.html.
    (s5b / "hugo.yaml").write_text(
        base5b + "cascade:\n  - target: {sites: {matrix: {roles: [team], languages: [zh]}}}\n    build: {list: never, render: never}\n"
    )
    res5b_broad = run_hugo_process(
        [hugo, "--source", str(s5b), "--themesDir", str(ROOT.parent),
         "--destination", str(s5b / "public-broad"), "--cacheDir", str(temp / "cache"),
         "--printPathWarnings", "--noBuildLock"],
        capture_output=True, text=True,
    )
    log5b_broad = res5b_broad.stdout + res5b_broad.stderr
    if res5b_broad.returncode or "Duplicate target paths" in log5b_broad or '[oink-role-entry] role "team"' not in log5b_broad:
        raise ValueError(f"multihost broad-cascade did not emit [oink-role-entry] cleanly:\n{log5b_broad}")

    # 6. copy_version_link action + scanner verification of _redirects 302 coverage.
    s6 = temp / "consensus-version-link"
    for d in ("latest/blog", "shared/docs"):
        (s6 / d).mkdir(parents=True)
    (s6 / "hugo.yaml").write_text("""baseURL: https://example.org/manual/
theme: oink
defaultContentVersion: v4.2
versions: {v4.2: {weight: 1}, v4.1: {weight: 2}}
languages: {en: {weight: 1}, zh: {weight: 2}}
params:
  ui: {version_link: true}
module:
  mounts:
    - {source: latest, target: content, sites: {matrix: {versions: [v4.2]}}}
    - {source: shared, target: content, sites: {matrix: {versions: [v4.2, v4.1]}}}
""")
    (s6 / "latest/blog/_index.md").write_text("---\ntitle: Blog\nversion_shared: true\n---\n")
    (s6 / "latest/blog/post.md").write_text("---\ntitle: Post\n---\n")
    for lang in ("", ".zh"):
        (s6 / f"shared/_index{lang}.md").write_text("---\ntitle: Home\n---\n")
        (s6 / f"shared/docs/_index{lang}.md").write_text("---\ntitle: Docs\n---\n")
        (s6 / f"shared/docs/install{lang}.md").write_text("---\ntitle: Install\n---\n")
    (s6 / "shared/docs/optout.md").write_text("---\ntitle: OptOut\nversion_link: false\n---\n")
    build_site(s6, temp, hugo)
    pub6 = s6 / "public"

    def vlink(rel: str) -> str | None:
        html = (pub6 / rel).read_text(encoding="utf-8")
        data = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', html, re.S)[1])
        matches = [a["url"] for a in data["actions"] if a["id"] == "copy_version_link"]
        return matches[0] if matches else None

    if (vlink("docs/install/index.html") != "https://example.org/manual/v4.2/docs/install/"
            or vlink("zh/docs/install/index.html") != "https://example.org/manual/v4.2/zh/docs/install/"
            or vlink("v4.1/docs/install/index.html") != "https://example.org/manual/v4.1/docs/install/"
            or vlink("blog/post/index.html") is not None
            or vlink("docs/optout/index.html") is not None):
        raise ValueError("copy_version_link URLs or exclusions did not match contract")
    # Without _redirects, scan() must reject unbacked /manual/v4.2/... version permalinks!
    _, unbacked_errors = scan(pub6, None, "https://example.org/manual/")
    if not any("td-action-manifest: missing local page https://example.org/manual/v4.2/docs/install/" in e for e in unbacked_errors):
        raise ValueError(f"scanner failed to flag unbacked copy_version_link: {unbacked_errors}")
    # With scoped 302 rules in _redirects, scan() must pass cleanly!
    (pub6 / "_redirects").write_text(
        "/manual/v4.2 /manual/ 302\n"
        "/manual/v4.2/ /manual/ 302\n"
        "/manual/v4.2/zh /manual/zh/ 302\n"
        "/manual/v4.2/zh/ /manual/zh/ 302\n"
        "/manual/v4.2/docs/* /manual/docs/:splat 302\n"
        "/manual/v4.2/zh/docs/* /manual/zh/docs/:splat 302\n",
        encoding="utf-8",
    )
    _, backed_errors = scan(pub6, None, "https://example.org/manual/")
    if backed_errors:
        raise ValueError(f"scanner rejected _redirects-backed copy_version_link: {backed_errors}")


def check_review_followups(temp: Path, hugo: str) -> None:
    """Second review round: the route guard without a rendered home or under a
    single prefixed role, where an address is shared, how version_shared is
    inherited, a fully suppressed default-role edition, escaped pinned links,
    representative image suffixes and the pinned-link scanner."""
    import shutil

    def site(name, config, files):
        root = temp / name
        for rel, text in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (root / "hugo.yaml").write_text(config, encoding="utf-8")
        return root

    def expect_links(html, cases, what):
        found = {label: (href, marker or "") for href, marker, label in
                 re.findall(r'<a href="([^"]*)"(?: data-td-link="([^"]*)")?>([^<]*)</a>', html)}
        for label, href, marker in cases:
            if found.get(label) != (href, marker):
                raise ValueError(f"{what} {label}: expected {href} ({marker}), got {found.get(label)}")

    def version_link(html):
        data = json.loads(re.search(r'id="td-action-manifest"[^>]*>(.*?)</script>', html, re.S)[1])
        return next((a["url"] for a in data["actions"] if a["id"] == "copy_version_link"), None)

    role_config = """baseURL: https://roles.example.org/manual/
theme: oink
defaultContentRole: reader
roles: {reader: {weight: 1}, staff: {weight: 2}}
outputs: {page: [HTML, markdown]}
params: {ui: {roles: {staff: {listed: false}}}}
module:
  mounts:
    - {source: reader, target: content, sites: {matrix: {roles: [reader]}}}
    - {source: staff, target: content, sites: {matrix: {roles: [staff]}}}
"""
    role_cases = {
        "short": "/staff/docs/guide/", "query": "/staff/docs/guide/?q=1",
        "deployed": "/manual/staff/docs/guide/", "own": "/staff/local/",
    }
    root = site("role-namesake", role_config, {
        "reader/docs/start.md": "---\ntitle: Reader\n---\n" + "\n\n".join(
            f"[{label}]({url})" for label, url in role_cases.items()),
        "reader/staff/_index.md": "---\ntitle: Public topic\nurl: /public-topic/\n---\n",
        "reader/staff/docs/guide.md": "---\ntitle: Public namesake\nurl: /public-namesake/\n---\n",
        "reader/manual/staff/docs/guide.md": "---\ntitle: Deployed namesake\nurl: /another-public-namesake/\n---\n",
        "reader/staff/local.md": "---\ntitle: Local owner\n---\n",
        "staff/docs/guide.md": "---\ntitle: Staff guide\n---\n",
    })
    log = build_site(root, temp, hugo)
    public = root / "public"
    html = (public / "docs/start/index.html").read_text()
    markdown = (public / "docs/start/index.md").read_text()
    for label, url in role_cases.items():
        target = "/manual" + url.removeprefix("/manual")
        expect_links(html, [(label, target, "" if label == "own" else "role")], "role namesake")
        warning = f'listed role "reader" links to unlisted role "staff" via "{url}" in docs/start.md'
        if f"[{label}]({target})" not in markdown or log.count(warning) != (0 if label == "own" else 1):
            raise ValueError(f"role namesake: incorrect Markdown URL or diagnostic for {label}")
    for route, title in (("staff/docs/guide", "Staff guide"), ("public-namesake", "Public namesake"),
                         ("staff/local", "Local owner")):
        if f"<title>{title}" not in (public / route / "index.html").read_text():
            raise ValueError(f"role namesake: {route} should contain {title}")

    two_versions = """baseURL: https://example.org/manual/
theme: oink
defaultContentVersion: v4.2
versions: {v4.2: {weight: 1}, v4.1: {weight: 2}}
outputs: {home: [HTML], page: [HTML, markdown]}
module:
  mounts:
    - {source: latest, target: content, sites: {matrix: {versions: [v4.2]}}}
    - {source: v41, target: content, sites: {matrix: {versions: [v4.1]}}}
"""
    shadow = {
        "latest/custom.md": "---\ntitle: Custom v42\nurl: /v4.1/both/\naliases: [/v4.1/alias-both/]\n---\n",
        "latest/reader.md": "---\ntitle: Reader\n---\n[shadow](/v4.1/both/) [shadow-alias](/v4.1/alias-both/) "
                            "[shadow-md](/v4.1/both/index.md)\n",
        "v41/both.md": "---\ntitle: Moved v41\nslug: moved-away\n---\n",
        "v41/docs/guide.md": "---\ntitle: V41 Guide\n---\n",
    }
    # 1. The route index does not need a rendered home: a page published at
    #    the written address still answers it.
    root = site("followup-no-home", two_versions + "cascade:\n  - target: {kind: home}\n"
                "    build: {list: never, render: never}\n", shadow)
    build_site(root, temp, hugo)
    expect_links((root / "public/reader/index.html").read_text(encoding="utf-8"), (
        ("shadow", "/manual/v4.1/both/", ""),
        ("shadow-alias", "/manual/v4.1/alias-both/", ""),
        ("shadow-md", "/manual/v4.1/both/index.md", ""),
    ), "no-home guard")

    # 2. A single role published in its own directory: its prefix is a
    #    dimension of the address the guard compares.
    root = site("followup-single-role", two_versions + "defaultContentRole: public\n"
                "defaultContentRoleInSubdir: true\nroles: {public: {weight: 1}}\n", {
        **shadow,
        "latest/custom.md": "---\ntitle: Custom v42\nurl: v4.1/both/\n---\n",
        "latest/reader.md": "---\ntitle: Reader\n---\n[prefixed-shadow](/public/v4.1/both/)\n",
    })
    build_site(root, temp, hugo)
    expect_links((root / "public/public/reader/index.html").read_text(encoding="utf-8"), (
        ("prefixed-shadow", "/manual/public/v4.1/both/", ""),
    ), "single-role guard")

    # 3. Sharing: a page answers its own address before an alias there; the
    #    page's own merged value wins (a section's own false does not stop an
    #    outer cascade for its pages, a cascade to pages does); no depth limit;
    #    Home counts only for itself.
    deep = "/".join(f"s{i}" for i in range(34))
    files = {
        "latest/_index.md": "---\ntitle: Home\nversion_shared: true\n---\n",
        "latest/blog/_index.md": "---\ntitle: Blog\nversion_shared: true\ncascade:\n  params:\n    version_shared: true\n---\n",
        "latest/blog/post.md": "---\ntitle: Post\naliases: [/ops/setup/]\n---\n",
        "latest/blog/closed/_index.md": "---\ntitle: Closed\nversion_shared: false\n---\n",
        "latest/blog/closed/article.md": "---\ntitle: Article\n---\n",
        "latest/guide/_index.md": "---\ntitle: Guide\nversion_shared: true\n---\n",
        "latest/guide/inner/_index.md": "---\ntitle: Inner\ncascade:\n  - params: {version_shared: false}\n    target: {kind: page}\n---\n",
        "latest/guide/inner/child.md": "---\ntitle: Child\n---\n",
        "latest/ops/setup.md": "---\ntitle: Setup\n---\n",
        "latest/deep/_index.md": "---\ntitle: Deep\nversion_shared: true\n---\n",
        f"latest/deep/{deep}/post.md": "---\ntitle: Deep post\n---\n",
        "v41/_index.md": "---\ntitle: Home\n---\n",
        "v41/docs/reader.md": "---\ntitle: Reader\n---\n"
            "[closed-section](/blog/closed/) [closed-child](/blog/closed/article/) "
            "[outer-inner](/guide/inner/) [inner-child](/guide/inner/child/) "
            f"[deep](/deep/{deep}/post/) [same-path](/ops/setup/)\n",
    }
    for i in range(34):
        files[f"latest/deep/{'/'.join(f's{j}' for j in range(i + 1))}/_index.md"] = "---\ntitle: Level\n---\n"
    root = site("followup-shared", two_versions + "params:\n  ui: {version_link: true}\n", files)
    build_site(root, temp, hugo)
    expect_links((root / "public/v4.1/docs/reader/index.html").read_text(encoding="utf-8"), (
        ("closed-section", "/blog/closed/", "missing"),
        ("closed-child", "/manual/blog/closed/article/", "latest"),
        ("outer-inner", "/manual/guide/inner/", "latest"),
        ("inner-child", "/guide/inner/child/", "missing"),
        ("deep", f"/manual/deep/{deep}/post/", "latest"),
        ("same-path", "/ops/setup/", "missing"),
    ), "version_shared")
    if (version_link((root / "public/index.html").read_text(encoding="utf-8")) is not None
            or version_link((root / "public/ops/setup/index.html").read_text(encoding="utf-8"))
            != "https://example.org/manual/v4.2/ops/setup/"):
        raise ValueError("a shared Home must not offer a pinned link; an unshared page must")

    # 4. A default-role edition whose cascade renders nothing is not one of
    #    the role's editions, so an implicit link adapts to the default.
    root = site("followup-suppressed-default", """baseURL: https://example.org/manual/
theme: oink
defaultContentRole: public
defaultContentVersion: v4.2
defaultContentLanguage: en
roles: {public: {weight: 1}, spec: {weight: 2}}
versions: {v4.2: {weight: 1}, v4.1: {weight: 2}}
languages: {en: {weight: 1}, zh: {weight: 2}}
cascade:
  - target: {sites: {matrix: {roles: [spec], languages: [en]}}}
    build: {list: never, render: never}
  - target: {sites: {matrix: {roles: [spec], versions: [v4.2]}}}
    build: {list: never, render: never}
  - target: {sites: {matrix: {roles: [public], versions: [v4.1]}}}
    build: {list: never, render: never}
module:
  mounts:
    - {source: pub-v42, target: content, sites: {matrix: {roles: [public], versions: [v4.2]}}}
    - {source: pub-v41, target: content, sites: {matrix: {roles: [public], versions: [v4.1]}}}
    - {source: spec-v41, target: content, sites: {matrix: {roles: [spec], versions: [v4.1], languages: [zh]}}}
""", {
        "pub-v42/operators/setup.md": "---\ntitle: Setup\n---\n",
        "pub-v42/operators/setup.zh.md": "---\ntitle: 安装\n---\n",
        "pub-v41/docs/old.md": "---\ntitle: Old\n---\n",
        "spec-v41/design/storage.zh.md": "---\ntitle: 存储\n---\n"
            "[adapt-default](/operators/setup/) [force-role](/public/operators/setup/)\n",
    })
    build_site(root, temp, hugo)
    expect_links((root / "public/spec/v4.1/zh/design/storage/index.html").read_text(encoding="utf-8"), (
        ("adapt-default", "/manual/zh/operators/setup/", "role"),
        ("force-role", "/manual/zh/operators/setup/", "role"),
    ), "suppressed default edition")

    # 5. A pinned link escapes baseURL's path once: %23 stays %23.
    root = site("followup-hash-base", two_versions.replace("https://example.org/manual/", "https://example.org/hand%23book/")
                + "params:\n  ui: {version_link: true}\n", {
        "latest/docs/install.md": "---\ntitle: Install\naliases: [/setup/]\n---\n"
                                  "[Setup](/setup/)\n\n{{< redoc \"/spec.yaml?lang=en#intro\" >}}\n",
        "v41/docs/install.md": "---\ntitle: Install\n---\n",
    })
    build_site(root, temp, hugo)
    install = (root / "public/docs/install/index.html").read_text()
    if ('href="/hand%23book/setup/"' not in install
            or 'href="https://example.org/hand%23book/spec.yaml?lang=en#intro"' not in install):
        raise ValueError("alias or OpenAPI reference lost its URL path, query or fragment")
    for rel, expected in (("docs/install/index.html", "https://example.org/hand%23book/v4.2/docs/install/"),
                          ("v4.1/docs/install/index.html", "https://example.org/hand%23book/v4.1/docs/install/")):
        if version_link((root / "public" / rel).read_text(encoding="utf-8")) != expected:
            raise ValueError(f"pinned link for {rel} must be {expected}")

    # 6. The representative image keeps its query and fragment on every URL
    #    derived from it: metadata, JSON-LD, the blog card, the hero, sharing.
    root = site("followup-featured", """baseURL: https://example.org/manual/
theme: oink
params:
  ui: {blog_index: cards, featured_image: hero, share: [pinterest]}
""", {
        "content/blog/_index.md": "---\ntitle: Blog\n---\n",
        "content/blog/post/index.md": "---\ntitle: Post\ndate: 2026-01-02\nimages: ['cover.png?v=3#c']\n---\nBody.\n",
    })
    shutil.copyfile(ROOT / "tests/site/content/fixtures/media-primitives/page.png", root / "content/blog/post/cover.png")
    build_site(root, temp, hugo)
    post = (root / "public/blog/post/index.html").read_text(encoding="utf-8")
    listing = (root / "public/blog/index.html").read_text(encoding="utf-8")
    absolute = "https://example.org/manual/blog/post/cover.png?v=3#c"
    if (f'property="og:image" content="{absolute}"' not in post
            or f'name="twitter:image" content="{absolute}"' not in post
            or f'"image":"{absolute}"' not in post
            or not re.search(r'td-featured-hero"[^>]*><img src="/manual/blog/post/cover_hu_[^"]+\.webp\?v=3#c"', post)
            or "media=https%3A%2F%2Fexample.org%2Fmanual%2Fblog%2Fpost%2Fcover.png%3Fv%3D3%23c" not in post
            or not re.search(r'td-blog-card__image" src="/manual/blog/post/cover_hu_[^"]+\.png\?v=3#c"', listing)):
        raise ValueError("the representative image lost its query or fragment in metadata, card, hero or share")

    # 7. A pinned link must open this very page on this deployment.
    def scanned(name, pages, rules):
        public = temp / name
        for rel, url in pages.items():
            path = public / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('<!doctype html><html data-td-preset="paper"><body>'
                            '<script type="application/json" id="td-action-manifest">'
                            + json.dumps({"version": 1, "actions": [{"id": "copy_version_link", "available": True, "url": url}]})
                            + "</script></body></html>")
        (public / "_redirects").write_text(rules)
        _, errors = scan(public, None, "https://en.example.org/handbook/")
        return [error for error in errors if "td-action-manifest" in error]
    base = "https://en.example.org/handbook/"
    for name, pages, rules, message in (
        ("pin-foreign", {"index.html": "https://zh.example.org/handbook/v2/"}, "", "leaves"),
        ("pin-outside", {"index.html": base + "v2/"}, "/handbook/v2/* /elsewhere/:splat 302\n", "leaves"),
        ("pin-other-page", {"index.html": base + "v2/", "docs/guide/index.html": base + "v2/docs/guide/"},
         "/handbook/v2/docs/guide/ /handbook/ 302\n/handbook/v2/* /handbook/:splat 302\n", "opens index.html, not docs/guide/index.html"),
        ("pin-same-page", {"index.html": base + "v2/", "docs/guide/index.html": base + "v2/docs/guide/"},
         "/handbook/v2/* /handbook/:splat 302\n", None),
    ):
        errors = scanned(name, pages, rules)
        if (message is None) != (not errors) or (message and not any(message in error for error in errors)):
            raise ValueError(f"{name}: pinned-link scan expected {message!r}, got {errors}")


def role_path_errors(log: str) -> list[str]:
    return [line for line in log.splitlines() if "[oink-role-path]" in line]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, help="scan an existing publish directory")
    parser.add_argument("--build-log", type=Path, help="reject role output outside its publication directory")
    parser.add_argument("--base-url", default=BASE)
    parser.add_argument("--version", action="append", help="non-default version directory, repeatable")
    parser.add_argument("--hugo", default="hugo")
    args = parser.parse_args()
    if args.build_log:
        if not args.public:
            parser.error("--build-log requires --public from the same build")
        diagnostics = role_path_errors(args.build_log.read_text())
        if diagnostics:
            raise ValueError("\n".join(diagnostics))
    base = args.base_url.rstrip("/") + "/"
    if args.public:
        count, errors = scan(args.public, args.version, base)
    else:
        with tempfile.TemporaryDirectory(prefix="oink-versions-") as directory:
            temp = Path(directory)
            check_scanner(temp)
            check_scanner_exports(temp)
            def build(name, url=None, overlay=""):
                config = str(FIXTURE / "hugo.yaml")
                if overlay:
                    override = temp / f"{name}.yaml"
                    override.write_text(overlay)
                    config += "," + str(override)
                dest = temp / name
                cmd = [args.hugo, "--source", str(FIXTURE), "--themesDir", str(ROOT.parent),
                       "--config", config, "--destination", str(dest), "--cacheDir", str(temp / "cache"), "--noBuildLock"]
                if url:
                    cmd.extend(("--baseURL", url))
                result = run_hugo_process(cmd, capture_output=True, text=True)
                return result.returncode, result.stdout + result.stderr, dest

            errors = []
            count = 0
            for name, url, extra in (("root", base, ""), ("subpath", base + "manual/", "params:\n  version_home: ''\n")):
                status, log, public = build(name, url, extra)
                if status:
                    raise ValueError(log)
                missing = [line for line in log.splitlines() if "unresolved site link" in line]
                # A configured link is rendered on every page and reported once per
                # site, as the template the site configured.
                configured = sorted(line.split("WARN", 1)[-1].strip() for line in missing if "/tracker/" in line)
                if configured != sorted(f'unresolved site link "/tracker/?t={{title}}" in params.ui.page_context_menu.links [{version} {lang}]'
                                        for version in VERSIONS for lang in ("en", "zh")):
                    raise ValueError(f"{name}: a configured link must be reported once per site: {configured}")
                missing = [line for line in missing if "/tracker/" not in line]
                expected_missing = sorted(
                    [f'unresolved site link "{dest}" in docs/links/index.zh.md [{version} zh]'
                     for version in VERSIONS for dest in ("/nowhere/", "/v3.2/docs/vault/")]
                    + ['unresolved site link "/docs/next/" in docs/links/index.zh.md [v4.1 zh]']
                )
                actual_missing = sorted(line.split("WARN", 1)[-1].strip() for line in missing)
                if actual_missing != expected_missing:
                    raise ValueError(f"{name}: unexpected missing-link diagnostics: {actual_missing}")
                check_fixture(public, url, redirect=not extra)
                checked, leaks = scan(public, list(VERSIONS[1:]), url, allowed_missing=FIXTURE_MISSING)
                count += checked
                errors.extend(leaks)
            # A raw link to the default version must make the scanner fail.
            probe = public / "v4.1/escape.html"
            probe.write_text('<a href="/manual/docs/install/">escaped link</a>')
            _, leaks = scan(public, ["v4.1"], url)
            if not any("escape.html" in item for item in leaks):
                raise ValueError("raw HTML link escaped the scanner")

            status, log, public = build("invalid-home", base, "params:\n  version_home: /absent/\n")
            if status or "must name an HTML page" not in log or 'http-equiv="refresh"' in (public / "v4.1/index.html").read_text():
                raise ValueError("an unresolved version_home must warn and render the original home")

            hosts = {"en": "https://en.example.org/site/", "zh": "https://zh.example.org/manual/"}
            overlay = "languages:\n" + "".join(f"  {lang}: {{baseURL: '{host}'}}\n" for lang, host in hosts.items())
            status, log, public = build("multihost", overlay=overlay)
            if status:
                raise ValueError(log)
            check_multihost(public, hosts)
            for lang, host in hosts.items():
                checked, leaks = scan(public / lang, list(VERSIONS[1:]), host, allowed_missing=FIXTURE_MISSING)
                count += checked
                errors.extend(leaks)

            check_directory_links_and_notes(temp, args.hugo)
            check_markdown_only_links(temp, args.hugo)
            check_plain(temp, args.hugo)
            check_description_links(temp, args.hugo)
            check_reader_home(temp, args.hugo)
            check_static_directories(temp, args.hugo)
            check_default_directories(temp, args.hugo)
            check_independent_archive(temp, args.hugo)
            check_language_peers(temp, args.hugo)
            check_published_translations(temp, args.hugo)
            check_role_editions(temp, args.hugo)
            check_asymmetric_spaces(temp, args.hugo)
            check_space_boundaries(temp, args.hugo)
            check_sparse_role_routes(temp, args.hugo)
            check_complement_collections(temp, args.hugo)
            check_prefixed_output(temp, args.hugo)
            check_version_canonical_fallbacks(temp, args.hugo)
            check_url_consensus_contracts(temp, args.hugo)
            check_review_followups(temp, args.hugo)

            # The Markdown home still locates this version and its aliases.
            status, log, public = build("no-home", base, "outputs:\n  home: [markdown, LLMS]\n")
            page = (public / "v4.1/zh/docs/links/index.html").read_text(encoding="utf-8")
            if status or '<a href="/v4.1/zh/docs/setup/">alias</a>' not in page:
                raise ValueError("an alias must keep its edition when the home publishes Markdown")

            for mode in ("ignore", "error"):
                status, log, _ = build(mode, base, f"params:\n  links: {{missing: {mode}}}\n")
                if bool(status) != (mode == "error") or ("unresolved site link" in log) != (mode == "error"):
                    raise ValueError(f"missing={mode}: unexpected build result:\n{log}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Version links passed ({count} HTML files scanned)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
