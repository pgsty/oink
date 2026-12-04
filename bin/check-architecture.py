#!/usr/bin/env python3
"""Check literal Hugo partial dependencies. Use --json to inspect the layout map."""

from __future__ import annotations

import argparse
from collections import defaultdict
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import re

from test_site import ROOT


# Read only template actions. Consume comments and strings whole so a call
# displayed in an example, or a closing delimiter inside a string, is data.
STRING = r'"(?:\\.|[^"\\])*"|`[^`]*`|\'(?:\\.|[^\'\\])*\''
TOKEN = re.compile(r'/\*.*?\*/|' + STRING + r'|}}|\$?[\w./-]+|[^\s]', re.S)
CALLS = {"partial", "partialCached", "partials.Include", "partials.IncludeCached"}


def action_tokens(source: str):
    position = 0
    while (start := source.find("{{", position)) != -1:
        tokens = []
        for match in TOKEN.finditer(source, start + 2):
            token = match[0]
            if token == "}}":
                position = match.end()
                yield [t for t in tokens if t != "-"]
                break
            if not token.startswith("/*"):
                tokens.append(token)
        else:
            break  # Hugo reports malformed templates during the fixture build.


def literal(token: str) -> str | None:
    if token.startswith('"'):
        try:
            return json.loads(token)
        except ValueError:
            return None  # Go-specific escapes are outside this literal scan.
    return token[1:-1] if token.startswith("`") else None


def named_actions(file: str, source: str):
    """Keep calls in named definitions separate from the enclosing layout."""
    owner = file
    scope = []
    yield owner, []
    for tokens in action_tokens(source):
        if not tokens:
            continue
        command = tokens[0]
        if command == "end":
            if scope:
                owner = scope.pop()
            continue
        if command in {"define", "block", "if", "range", "with"}:
            scope.append(owner)
        if command in {"define", "block"} and len(tokens) > 1:
            name = literal(tokens[1])
            if name is None:
                continue
            if command == "block":
                yield owner, ["template", *tokens[1:]]
            # Block/define main is bound by Hugo's layout lookup. Retain its
            # calls in the file where the consumer can override it.
            if name != "main":
                owner = name if name.startswith("_partials/") else file + "#" + name
            yield owner, []
        else:
            yield owner, tokens


def first_argument(tokens: list[str], start: int) -> str:
    """Recognize a plain name even inside parentheses. Keep a pipeline dynamic."""
    if tokens[start] != "(":
        return tokens[start]
    depth = 0
    for end in range(start, len(tokens)):
        if tokens[end] == "(":
            depth += 1
        elif tokens[end] == ")":
            depth -= 1
            if depth == 0:
                break
    expression = tokens[start:end + 1]
    while len(expression) >= 3 and expression[0] == "(" and expression[-1] == ")":
        expression = expression[1:-1]
    return expression[0] if len(expression) == 1 else "(" + " ".join(expression) + ")"


def layout_map(layouts: Path) -> dict:
    actions = defaultdict(list)
    sources = {}
    for file in sorted(layouts.rglob("*")):
        if file.is_file():
            path = file.relative_to(layouts).as_posix()
            for owner, tokens in named_actions(path, file.read_text(encoding="utf-8")):
                if {"relLangURL", "absLangURL"}.intersection(tokens) and path != "_partials/content/configured-link.html":
                    raise ValueError(f"{path}: resolve internal page links with content/site-link.html")
                if "hugo.Sites" in tokens and path not in {
                    "_partials/content/site-index.html",
                    "_partials/content/role-index.html",
                }:
                    raise ValueError(f"{path}: enumerate peers along a named site dimension")
                actions[owner].append(tokens)
                sources[owner] = path
    named = defaultdict(list)
    for node in actions:
        if "#" in node:
            named[node.split("#", 1)[1]].append(node)
    graph = {}
    for owner, groups in actions.items():
        calls, external, dynamic, reads, writes = set(), set(), set(), set(), set()
        ambiguous = {}
        # Report literal candidates for variable dispatch separately. A value
        # may also originate in site data or a custom layout.
        assignments = defaultdict(set)
        for tokens in groups:
            if len(tokens) >= 3 and tokens[0].startswith("$") and "=" in tokens[:3]:
                value = literal(tokens[-1]) if len(tokens) in (3, 4) else None
                if value:
                    assignments[tokens[0]].add(value)
            for i, command in enumerate(tokens[:-1]):
                if command not in CALLS and command != "template" and ".Store." not in command:
                    continue
                arg = first_argument(tokens, i + 1)
                value = literal(arg)
                if command in CALLS or command == "template":
                    if value is None:
                        dynamic.add(arg)
                        continue
                    if command == "template":
                        target = value if value.startswith("_partials/") else sources[owner] + "#" + value
                        if target not in actions and named[value]:
                            if len(named[value]) > 1:
                                ambiguous[value] = sorted(named[value])
                                continue
                            target = named[value][0]
                    else:
                        target = "_partials/" + value
                        if target not in actions and target + ".html" in actions:
                            target += ".html"
                    if target in actions:
                        calls.add(target)
                    else:
                        external.add(value)
                elif value is not None and ".Store." in command:
                    operation = command.rsplit(".Store.", 1)[1]
                    if operation == "Get":
                        reads.add(value)
                    elif operation in {"Set", "Add", "Delete", "SetInMap", "DeleteInMap"}:
                        writes.add(value)
        graph[owner] = {
            "file": sources[owner], "partials": sorted(calls), "external": sorted(external),
            "dynamic": {arg: sorted(assignments[arg]) for arg in sorted(dynamic)},
            "ambiguous_templates": ambiguous,
            "store_reads": sorted(reads), "store_writes": sorted(writes),
        }
    return graph


def check_cycles(graph: dict) -> None:
    for owner, row in graph.items():
        for name, candidates in row["ambiguous_templates"].items():
            raise ValueError(f"{owner}: ambiguous named template {name!r} defined by {', '.join(candidates)}")
    # Local recursion visits a child node or renders a terminal presentation mode.
    dependencies = {name: set(row["partials"]) - {name} for name, row in graph.items()}
    TopologicalSorter(dependencies).prepare()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print dependencies and literal Store access per layout")
    args = parser.parse_args()
    try:
        graph = layout_map(ROOT / "layouts")
        if args.json:
            print(json.dumps(graph, ensure_ascii=False, indent=2))
        check_cycles(graph)
    except CycleError as exc:
        raise SystemExit("Partial dependency cycle: " + " -> ".join(exc.args[1])) from exc
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if not args.json:
        edges = sum(len(row["partials"]) for row in graph.values())
        files = {row["file"] for row in graph.values()}
        print(f"Architecture check passed ({len(files)} files, {len(graph)} template nodes, {edges} literal internal dependencies)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
