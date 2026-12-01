"""Regression tests for Hugo template ownership and literal dependency cycles."""

from graphlib import CycleError
from pathlib import Path
import runpy
import sys
import tempfile
import unittest


BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
checker = runpy.run_path(str(BIN / "check-architecture.py"))


class LayoutGraphTests(unittest.TestCase):
    def graph(self, a: str, b: str, c: str = "") -> dict:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            partials = root / "_partials"
            partials.mkdir()
            (partials / "a.html").write_text(a)
            (partials / "b.html").write_text(b)
            if c:
                (partials / "c.html").write_text(c)
            return checker["layout_map"](root)

    def test_named_partial_owns_its_calls(self):
        graph = self.graph(
            '{{ define "_partials/inner.html" }}{{ if . }}{{ partial ("b") . }}{{ end }}{{ end }}A',
            '{{ partialCached `a` . }}',
        )
        self.assertEqual(graph["_partials/a.html"]["partials"], [])
        self.assertEqual(graph["_partials/inner.html"]["partials"], ["_partials/b.html"])
        checker["check_cycles"](graph)

    def test_cycle_through_local_named_partial(self):
        graph = self.graph(
            '{{ define "_partials/inner.html" }}{{ partials.Include ("b.html") . }}{{ end }}',
            '{{ partialCached ("inner.html") . }}',
        )
        with self.assertRaises(CycleError):
            checker["check_cycles"](graph)

    def test_parenthesized_pipeline_is_dynamic(self):
        graph = self.graph('{{ partial ("b" | printf "%s-alt") . }}', '{{ partial "a" . }}')
        self.assertEqual(graph["_partials/a.html"]["partials"], [])
        self.assertTrue(graph["_partials/a.html"]["dynamic"])
        checker["check_cycles"](graph)

    def test_cycle_through_cross_file_named_template(self):
        graph = self.graph(
            '{{ define "inner" }}{{ if . }}{{ partial (("b")) false }}{{ end }}{{ end }}',
            '{{ template "inner" . }}',
        )
        self.assertEqual(graph["_partials/b.html"]["partials"], ["_partials/a.html#inner"])
        with self.assertRaises(CycleError):
            checker["check_cycles"](graph)

    def test_block_argument_belongs_to_its_caller(self):
        graph = self.graph('{{ block "inner" (partial "b" false) }}ok{{ end }}', '{{ if . }}{{ partial "a" . }}{{ end }}')
        self.assertIn("_partials/b.html", graph["_partials/a.html"]["partials"])
        with self.assertRaises(CycleError):
            checker["check_cycles"](graph)

    def test_ambiguous_cross_file_template_reports_its_definitions(self):
        definition = '{{ define "inner" }}{{ partial "b" . }}{{ end }}'
        graph = self.graph(definition, '{{ template "inner" . }}', definition)
        candidates = graph["_partials/b.html"]["ambiguous_templates"]["inner"]
        self.assertEqual(candidates, ["_partials/a.html#inner", "_partials/c.html#inner"])
        with self.assertRaisesRegex(ValueError, "ambiguous named template"):
            checker["check_cycles"](graph)

    def test_comments_strings_and_variable_dispatch(self):
        graph = self.graph(
            '{{/* {{ partial "a" . }} */}}{{ printf "partial %s" "a" }}'
            '{{ $tree := "b.html" }}{{ partial $tree . }}{{ .Page.Store.Set "hasExample" true }}',
            'B',
        )
        row = graph["_partials/a.html"]
        self.assertEqual(row["partials"], [])
        self.assertEqual(row["dynamic"], {"$tree": ["b.html"]})
        self.assertEqual(row["store_writes"], ["hasExample"])

    def test_site_urls_and_enumeration_have_owners(self):
        for source in ('{{ range hugo.Sites }}{{ end }}', '{{ . | relLangURL }}', '{{ absLangURL . }}'):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "_partials/a.html"):
                self.graph(source, "B")
        self.graph('{{/* range hugo.Sites */}}{{ print "relLangURL" }}', "B")


if __name__ == "__main__":
    unittest.main()
