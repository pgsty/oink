"""Shared BookManifest input and local resource resolution for publication."""

import json
from pathlib import Path
from typing import NoReturn
from urllib.parse import unquote, urlsplit


REMOTE_MEDIA_TAGS = frozenset({"audio", "img", "source", "track", "video"})


def fail(message: str) -> NoReturn:
    raise ValueError(message)


def public_file(public: Path, url: str, base_path: str = "", *, index: bool = False) -> Path:
    path = unquote(urlsplit(url).path)
    base_path = unquote(base_path)
    if base_path and (path == base_path or path.startswith(base_path + "/")):
        path = path[len(base_path) :]
    candidate = public / path.lstrip("/")
    if index:
        candidate /= "index.html"
    candidate = candidate.resolve()
    try:
        candidate.relative_to(public.resolve())
    except ValueError:
        fail(f"resource escapes public directory: {url}")
    return candidate


def manifest_pages(value: dict, *, epub: bool) -> list[dict]:
    version = value.get("schemaVersion") if isinstance(value, dict) else None
    if isinstance(version, bool) or version != 1:
        fail("BookManifest schemaVersion must be 1")
    pages = value.get("pages")
    if not isinstance(pages, list) or not pages:
        fail("BookManifest pages must be a non-empty list")
    for page in pages:
        if not isinstance(page, dict):
            fail(f"BookManifest contains an invalid page: {page!r}")
        if epub:
            for key in ("path", "aggregateId"):
                if not isinstance(page.get(key), str) or not page[key].strip():
                    fail(f"BookManifest contains an invalid page: {key} must be a nonempty string")
            headings = page.get("headings", [])
            if not isinstance(headings, list) or not all(isinstance(item, str) for item in headings):
                fail("BookManifest page headings must be a list of strings")
            targets = page.get("targets", [])
            if not isinstance(targets, list) or not all(
                isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip() for item in targets
            ):
                fail("BookManifest page targets must be a list of objects with nonempty string ids")
    return pages


def load_manifest(path: Path, *, epub: bool) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"cannot read BookManifest {path}: {error}")
    manifest_pages(value, epub=epub)
    book = value.get("book")
    if not isinstance(book, dict) or not book.get("print"):
        fail("BookManifest book.print is required")
    base_url = value.get("baseURL")
    parsed = urlsplit(base_url) if isinstance(base_url, str) else None
    if parsed is None or parsed.scheme not in {"http", "https"} or not parsed.hostname:
        fail("BookManifest baseURL must be an absolute HTTP(S) URL")
    return value
