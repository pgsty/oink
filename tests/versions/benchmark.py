#!/usr/bin/env python3
"""Measure the native link hook against Hugo's embedded hook on the same corpus."""

import argparse
import json
from pathlib import Path
import re
import shutil
from statistics import median
import sys
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
from test_site import run_hugo_process


def write_site(site: Path) -> None:
    versions = [f"v{i}.0" for i in range(30, 0, -1)]
    for path in ("shared/docs", "latest/blog", "layouts/_markup", "layouts/_partials/content"):
        (site / path).mkdir(parents=True)
    for name in ("_markup/render-link.html", "_partials/content/site-link.html",
                 "_partials/content/site-destination.html", "_partials/content/site-index.html", "_partials/content/missing-link.html",
                 "_partials/content/archive-directories.html", "_partials/content/url.html", "_partials/content/url-parse.html", "_partials/content/markdown-url.html",
                 "_partials/content/link-output.html", "_partials/content/site-route.html",
                 "_partials/content/site-routes.html", "_partials/content/renders-page.html", "_partials/content/published-html.html",
                 "_partials/content/site-empty.html", "_partials/content/role-index.html", "_partials/content/role-config.html", "_partials/content/role-allows.html",
                 "_partials/content/site-root.html", "_partials/content/version-identity.html", "_partials/validate.html"):
        shutil.copyfile(ROOT / "layouts" / name, site / "layouts" / name)
    (site / "layouts/all.html").write_text("{{ .Content }}")
    for lang in ("", ".zh"):
        for post in range(50):
            (site / f"latest/blog/news-{post}{lang}.md").write_text(f"---\ntitle: News {post}\n---\n")
        for page in range(1000):
            links = [f"/docs/p{(page + i + 1) % 1000}/" for i in range(17)]
            links.extend((f"/blog/news-{page % 50}/", f"/blog/news-{(page + 1) % 50}/",
                          f"/{versions[page % len(versions)]}/docs/p{page}/"))
            body = "\n".join(f"[link {i}]({dest})" for i, dest in enumerate(links))
            (site / f"shared/docs/p{page}{lang}.md").write_text(f"---\ntitle: Page {page}\n---\n{body}\n")
    config = {
        "baseURL": "https://bench.example/", "defaultContentVersion": versions[0],
        "languages": {"en": {"weight": 1}, "zh": {"weight": 2}},
        "versions": {v: {} for v in versions},
        "disableKinds": ["taxonomy", "term", "RSS", "sitemap", "404"],
        "module": {"mounts": [
            {"source": "latest", "target": "content", "sites": {"matrix": {"versions": versions[:1]}}},
            {"source": "shared", "target": "content", "sites": {"matrix": {"versions": versions}}},
        ]},
    }
    for mode in ("always", "fallback"):
        config["markup"] = {"goldmark": {"renderHooks": {"link": {"useEmbedded": mode}}}}
        (site / f"{mode}.json").write_text(json.dumps(config))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hugo", default="hugo")
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    timings = {"always": [], "fallback": []}
    with tempfile.TemporaryDirectory(prefix="oink-link-benchmark-") as temp:
        site = Path(temp)
        write_site(site)
        def build(mode, *extra):
            start = perf_counter()
            process = run_hugo_process([args.hugo, "--source", str(site), "--config", f"{mode}.json",
                                        "--renderToMemory", "--noBuildLock", *extra], text=True, capture_output=True)
            seconds = perf_counter() - start
            if process.returncode or "WARN " in process.stderr + process.stdout:
                sys.exit(process.stderr + process.stdout)
            return seconds, process.stdout

        # Instrument the warm-ups separately from the wall-clock samples.
        # Both hooks have the same Hugo metric name. Only the theme calls
        # site-link, so verify which implementation handled the corpus.
        for mode in timings:
            _, metrics = build(mode, "--templateMetrics")
            counts = {name: int(count) for count, name in re.findall(r"\b(\d+)\s+(\S+\.html)\s*$", metrics, re.M)}
            # The hook resolves the 17 local pages per source directly. Two
            # news links need fallback in the 29 older editions; every source
            # also explicitly names one dotted version.
            slow_links = 2 * 29 * 2_000 + 60_000
            expected = {"all.html": 60_222, "alias.html": 1, "_markup/render-link.html": 1_200_000,
                        "_partials/content/site-link.html": slow_links if mode == "fallback" else 0}
            if any(counts.get(name, 0) != count for name, count in expected.items()):
                sys.exit(f"{mode}: unexpected page or link counts.\n{metrics}")
        for i in range(args.rounds):
            for mode in (("always", "fallback") if i % 2 == 0 else ("fallback", "always")):
                seconds, _ = build(mode)
                timings[mode].append(seconds)
    baseline, theme = (median(timings[mode]) for mode in ("always", "fallback"))
    print(f"60,223 pages, 1,200,000 links, {args.rounds} samples each: "
          f"embedded {baseline:.2f}s, theme {theme:.2f}s, ratio {theme / baseline:.3f} (limit 1.400)")
    return int(theme > 1.4 * baseline)


if __name__ == "__main__":
    sys.exit(main())
