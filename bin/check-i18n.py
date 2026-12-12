#!/usr/bin/env python3
"""Check the complete, native OINK locale catalogs."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from html.parser import HTMLParser
from pathlib import Path

from test_site import ROOT, run_hugo_process

I18N = ROOT / "i18n"
KEY = re.compile(r"^([A-Za-z0-9_]+):")
BRACED_PLACEHOLDER = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
GO_TEMPLATE_PLACEHOLDER = re.compile(r"\{\{[^{}]+\}\}")
PRINTF_PLACEHOLDER = re.compile(r"(?<!%)%(?:[0-9]+\$)?[A-Za-z]")
BIDI_CONTROL = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
PLURAL_FORMS = ("zero", "one", "two", "few", "many", "other")
# Locale filenames in google/docsy@64f51c5bde2abd2e8a001cb31b32656f5800ca56.
DOCSY_LOCALES = {
    "ar", "az", "bg", "bn", "de", "en", "es", "et", "fa", "fi", "fr",
    "he", "hi", "hu", "it", "ja", "ko", "nl", "no", "oc", "pl",
    "pt-br", "ro", "ru", "sr-cyrl", "sr-latn", "sv", "tr", "uk",
    "zh-cn", "zh-tw",
}
OINK_LOCALES = DOCSY_LOCALES | {"zh"}
CLDR_CARDINAL_FORMS = {
    "ar": {"zero", "one", "two", "few", "many", "other"},
    "az": {"one", "other"},
    "bg": {"one", "other"},
    "bn": {"one", "other"},
    "de": {"one", "other"},
    "en": {"one", "other"},
    "es": {"one", "many", "other"},
    "et": {"one", "other"},
    "fa": {"one", "other"},
    "fi": {"one", "other"},
    "fr": {"one", "many", "other"},
    "he": {"one", "two", "other"},
    "hi": {"one", "other"},
    "hu": {"one", "other"},
    "it": {"one", "many", "other"},
    "ja": {"other"},
    "ko": {"other"},
    "nl": {"one", "other"},
    "no": {"one", "other"},
    "oc": {"one", "other"},
    "pl": {"one", "few", "many", "other"},
    "pt-br": {"one", "many", "other"},
    "ro": {"one", "few", "other"},
    "ru": {"one", "few", "many", "other"},
    "sr-cyrl": {"one", "few", "other"},
    "sr-latn": {"one", "few", "other"},
    "sv": {"one", "other"},
    "tr": {"one", "other"},
    "uk": {"one", "few", "many", "other"},
    "zh": {"other"},
    "zh-cn": {"other"},
    "zh-tw": {"other"},
}
CALLOUT_KEYS = tuple(
    f"callout_{name}"
    for name in (
        "caution", "important", "note", "tip", "warning", "success",
        "danger", "question", "example", "quote", "details",
    )
)
FALLBACK_MARKERS = (
    "Replace these values with reviewed translations when available.",
    "Explicit English fallbacks for untranslated OINK UI strings.",
)
# Visual preset names are product names, like OINK itself: every locale keeps
# them as written.
UNIVERSAL_IDENTICAL = {"ui_preview_source", "ui_list_separator", "ui_preset_paper", "ui_preset_slate", "ui_preset_ink", "ui_preset_terminal", "ui_preset_news", "ui_preset_github"}
REVIEWED_IDENTICAL = {
    "de": {"callout_details", "ui_theme_auto", "post_meta_in", "ui_media_pause", "ui_version", "ui_repository"},
    "es": {"post_translated_original", "post_reading_minutes", "feedback_negative", "ui_appearance_mode"},
    "et": {"post_reading_minutes"},
    "fi": {"post_reading_minutes"},
    "fr": {
        "callout_important", "callout_note", "callout_danger", "callout_question",
        "ui_palette_actions", "ui_palette_pages", "ui_modules_title",
        "ui_module_title", "ui_page_actions", "ui_release_source",
        "post_upstream_notice", "post_translated_original", "post_reading_minutes",
        "book_figure", "ui_taxonomies_title", "ui_appearance_style",
        "ui_media_pause", "ui_media_volume", "ui_version",
    },
    "it": {
        "ui_home", "ui_tag_title", "ui_share_email", "ui_assets_file",
        "post_meta_in", "post_reading_minutes", "feedback_negative",
        "ui_media_volume", "ui_repository",
    },
    "nl": {
        "callout_tip", "callout_details", "ui_home", "ui_tags_title",
        "ui_tag_title", "ui_modules_title", "ui_module_title",
        "ui_tabs_label", "post_meta_in", "post_reading_minutes",
        "ui_media_volume", "ui_repository",
    },
    "no": {"ui_theme_auto", "post_reading_minutes", "ui_media_pause"},
    "oc": {
        "callout_important", "callout_question", "post_translated_original",
        "post_reading_minutes", "contributors_count", "ui_appearance_mode", "ui_version",
    },
    "pl": {"ui_tag_title", "ui_theme_auto", "post_reading_minutes"},
    "pt-br": {"post_translated_original", "post_reading_minutes", "ui_media_volume"},
    "ro": {
        "callout_important", "ui_share_email", "post_translated_original",
        "post_reading_minutes",
    },
    "sr-latn": {"post_translated_original", "post_reading_minutes"},
    "sv": {"ui_theme_auto", "post_reading_minutes", "ui_version"},
}
# Lexical CLDR plural categories (such as Arabic dual "صفحتان") express the
# exact count in the word itself rather than repeating the digit.
LEXICAL_PLURAL_FORMS = {
    ("ar", "two"),
}
SERBIAN_CYRILLIC = "АБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШабвгдђежзијклљмнњопрстћуфхцчџш"
SERBIAN_LATIN = (
    "A", "B", "V", "G", "D", "Đ", "E", "Ž", "Z", "I", "J", "K", "L", "Lj",
    "M", "N", "Nj", "O", "P", "R", "S", "T", "Ć", "U", "F", "H", "C", "Č",
    "Dž", "Š", "a", "b", "v", "g", "d", "đ", "e", "ž", "z", "i", "j", "k", "l",
    "lj", "m", "n", "nj", "o", "p", "r", "s", "t", "ć", "u", "f", "h", "c", "č",
    "dž", "š",
)
SERBIAN_TRANSLITERATION = str.maketrans(
    {char: replacement for char, replacement in zip(SERBIAN_CYRILLIC, SERBIAN_LATIN)}
)


class TranslationSpanParser(HTMLParser):
    """Collect the rendered text of the runtime check's translation spans."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.values: dict[str, str] = {}
        self._key: str | None = None
        self._parts: list[str] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        if tag == "span" and self._key is None:
            key = dict(attrs).get("data-key")
            if key is not None:
                self._key = key
                self._parts = []

    def handle_data(self, data: str) -> None:
        if self._key is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self._key is not None:
            self.values[self._key] = "".join(self._parts)
            self._key = None
            self._parts = []


def translation_blocks(path: Path) -> tuple[list[str], dict[str, str]]:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    starts: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        match = KEY.match(line)
        if match:
            starts.append((index, match.group(1)))

    order = [key for _, key in starts]
    blocks: dict[str, str] = {}
    for offset, (start, key) in enumerate(starts):
        end = starts[offset + 1][0] if offset + 1 < len(starts) else len(lines)
        blocks[key] = "".join(lines[start:end])
    return order, blocks


def placeholders(block: str) -> tuple[list[str], list[str], list[str]]:
    """Return the runtime placeholders used by a translation block."""

    return (
        sorted(BRACED_PLACEHOLDER.findall(block)),
        sorted(GO_TEMPLATE_PLACEHOLDER.findall(block)),
        sorted(PRINTF_PLACEHOLDER.findall(block)),
    )


def scalar_value(block: str) -> str | None:
    """Read the simple scalar styles used by OINK without a YAML dependency."""

    lines = block.splitlines()
    value = lines[0].partition(":")[2].strip()
    if not value:
        return None
    if value.startswith('"'):
        try:
            parsed, end = json.JSONDecoder().raw_decode(value)
        except (json.JSONDecodeError, TypeError):
            return None
        trailing = value[end:]
        if trailing and not re.fullmatch(r"[ \t]+#.*", trailing):
            return None
        return parsed if isinstance(parsed, str) else None
    if value.startswith("'"):
        quoted = re.fullmatch(r"'((?:[^']|'')*)'(?:[ \t]+#.*)?", value)
        return quoted.group(1).replace("''", "'") if quoted else None
    if value.startswith("#"):
        return None
    value = re.sub(r"[ \t]+#.*$", "", value).rstrip()
    if not value:
        return None
    if value in {">", ">-", "|", "|-"}:
        return " ".join(line.strip() for line in lines[1:] if line[:1].isspace()).strip()
    return value


def translation_value(block: str) -> str | dict[str, str] | None:
    """Read an OINK scalar or a Hugo plural-message map.

    Plural messages are the only supported nested shape. Each category stays a
    simple scalar so placeholder, fallback, bidi, and runtime checks still see
    the exact text Hugo will render.
    """

    value = scalar_value(block)
    if value is not None:
        return value

    lines = block.splitlines()
    if not lines or lines[0].partition(":")[2].strip():
        return None
    forms: dict[str, str] = {}
    for line in lines[1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^  (zero|one|two|few|many|other):(.*)$", line)
        if not match or match.group(1) in forms:
            return None
        parsed = scalar_value(f"{match.group(1)}:{match.group(2)}")
        if parsed is None:
            return None
        forms[match.group(1)] = parsed
    if "other" not in forms:
        return None
    return forms


def leaf_values(value: str | dict[str, str]) -> list[str]:
    return [value] if isinstance(value, str) else list(value.values())


def placeholder_mismatch(
    expected: str | dict[str, str],
    actual: str | dict[str, str],
    locale: str = "",
) -> str | None:
    """Return a useful mismatch description for scalar/plural placeholders."""

    if isinstance(expected, str) != isinstance(actual, str):
        return "scalar/plural shape differs"
    if isinstance(expected, str):
        expected_placeholders = placeholders(expected)
        actual_placeholders = placeholders(actual)
        if actual_placeholders != expected_placeholders:
            return f"expected {expected_placeholders}, found {actual_placeholders}"
        return None

    assert isinstance(actual, dict)
    fallback = expected.get("other", "")
    for form, text in actual.items():
        if (locale, form) in LEXICAL_PLURAL_FORMS and not any(placeholders(text)):
            continue
        baseline = expected.get(form, fallback)
        expected_placeholders = placeholders(baseline)
        actual_placeholders = placeholders(text)
        if actual_placeholders != expected_placeholders:
            return (
                f"{form}: expected {expected_placeholders}, "
                f"found {actual_placeholders}"
            )
    return None


def transliterate(value: str | dict[str, str]) -> str | dict[str, str]:
    if isinstance(value, str):
        return value.translate(SERBIAN_TRANSLITERATION)
    return {form: text.translate(SERBIAN_TRANSLITERATION) for form, text in value.items()}


def check_hugo_runtime(
    keys: list[str], catalogs: dict[str, dict[str, str | dict[str, str]]]
) -> list[str]:
    """Render every key once in all supported locales."""

    hugo = shutil.which("hugo")
    if not hugo:
        return ["Hugo executable not found for the all-locale runtime check"]
    with tempfile.TemporaryDirectory(prefix="oink-i18n-") as directory:
        site = Path(directory)
        (site / "content").mkdir()
        (site / "layouts").mkdir()
        (site / "content/_index.md").write_text(
            "---\ntitle: i18n runtime fixture\n---\n",
            encoding="utf-8",
        )
        language_lines: list[str] = []
        for weight, locale in enumerate(["en", *sorted(OINK_LOCALES - {"en"})], 1):
            language_lines.extend(
                [
                    f"  {locale}:\n",
                    f"    locale: {locale}\n",
                    f"    label: {locale}\n",
                    f"    weight: {weight}\n",
                ]
            )
        (site / "hugo.yaml").write_text(
            "baseURL: https://example.test/\n"
            "title: OINK i18n runtime fixture\n"
            "theme: oink\n"
            "defaultContentLanguage: en\n"
            "defaultContentLanguageInSubdir: false\n"
            "disableKinds: [taxonomy, term, RSS, sitemap, robotsTXT, '404']\n"
            "languages:\n"
            + "".join(language_lines),
            encoding="utf-8",
        )
        context = (
            'dict "Count" 2 "Minutes" 3 "Part" 1 "Total" 2 '
            '"Authors" "Author" "Section" "Section" "Version" "1.0" '
            '"Link" "latest" "work" "Work" "copyright" "Copyright" '
            '"license" "License" "notice" "Notice" "history" "History" '
            '"original" "Original" "Language" "Native name"'
        )
        scalar_keys = [
            key for key in keys if isinstance(catalogs["en"].get(key), str)
        ]
        plural_keys = [
            key for key in keys if isinstance(catalogs["en"].get(key), dict)
        ]
        quoted_keys = " ".join(json.dumps(key) for key in scalar_keys)
        quoted_plural_keys = " ".join(json.dumps(key) for key in plural_keys)
        (site / "layouts/home.html").write_text(
            "<!doctype html><html lang=\"{{ .Site.Language.Lang }}\"><body>\n"
            f"{{{{ $ctx := {context} }}}}\n"
            f"{{{{ range $key := slice {quoted_keys} }}}}"
            "<span data-key=\"{{ $key }}\">{{ T $key $ctx }}</span>"
            "{{ end }}\n"
            f"{{{{ range $key := slice {quoted_plural_keys} }}}}"
            "{{ range $count := slice 0 1 2 3 5 11 21 22 25 100 1000000 }}"
            "<span data-key=\"{{ $key }}@{{ $count }}\">"
            "{{ T $key $count }}</span>"
            "{{ end }}{{ end }}\n"
            "</body></html>\n",
            encoding="utf-8",
        )
        public = site / "public"
        try:
            result = run_hugo_process(
                [
                    hugo,
                    "--source",
                    str(site),
                    "--themesDir",
                    str(ROOT.parent),
                    "--destination",
                    str(public),
                    "--printI18nWarnings",
                ],
                text=True,
                capture_output=True,
            )
        except RuntimeError as exc:
            return [f"all-locale Hugo render failed: {exc}"]
        if result.returncode:
            return [
                "all-locale Hugo render failed:\n"
                + (result.stdout + result.stderr)[-4000:]
            ]
        outputs = {
            locale: public
            / ("index.html" if locale == "en" else f"{locale}/index.html")
            for locale in OINK_LOCALES
        }
        missing_outputs = sorted(
            locale for locale, path in outputs.items() if not path.is_file()
        )
        if missing_outputs:
            return [f"all-locale Hugo render missed: {', '.join(missing_outputs)}"]
        wrong_values: list[str] = []
        for locale, path in outputs.items():
            parser = TranslationSpanParser()
            parser.feed(path.read_text(encoding="utf-8"))
            for key, expected in catalogs[locale].items():
                if isinstance(expected, dict):
                    for count in (0, 1, 2, 3, 5, 11, 21, 22, 25, 100, 1000000):
                        rendered = parser.values.get(f"{key}@{count}", "")
                        lexical_dual = locale == "ar" and count == 2 and expected.get("two") == rendered
                        if not rendered or (not lexical_dual and str(count) not in rendered):
                            wrong_values.append(f"{locale}.{key}@{count}")
                    continue
                if key in ("language_suggest_message", "language_suggest_action"):
                    if expected.count("{{ .Language }}") != 1:
                        wrong_values.append(f"{locale}.{key} (expected one language placeholder)")
                        continue
                    expected = expected.replace("{{ .Language }}", "Native name")
                elif any(placeholders(expected)):
                    continue
                if parser.values.get(key) != expected:
                    wrong_values.append(f"{locale}.{key}")
        if wrong_values:
            shown = ", ".join(sorted(wrong_values)[:20])
            suffix = " …" if len(wrong_values) > 20 else ""
            return [
                "all-locale Hugo render selected wrong catalog values: "
                + shown
                + suffix
            ]
    return []


def check() -> int:
    english_order, english_blocks = translation_blocks(I18N / "en.yaml")
    english = set(english_order)
    english_values = {
        key: translation_value(block) for key, block in english_blocks.items()
    }
    failed = False
    paths = sorted(I18N.glob("*.yaml"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    summary = next((line for line in readme.splitlines() if line.startswith("| Locales |")), "")
    if f"{len(paths)} locales" not in summary or f"{len(english)} keys" not in summary:
        failed = True
        print(f"README.md locale summary should describe {len(paths)} locales and {len(english)} keys per catalog")
    locales = {path.stem for path in paths}
    missing_locales = sorted(OINK_LOCALES - locales)
    extra_locales = sorted(locales - OINK_LOCALES)
    if missing_locales or extra_locales:
        failed = True
        print("i18n locale set")
        if missing_locales:
            print(f"  missing: {', '.join(missing_locales)}")
        if extra_locales:
            print(f"  extra: {', '.join(extra_locales)}")
    catalog_values: dict[str, dict[str, str | dict[str, str]]] = {}
    for path in paths:
        source = path.read_text(encoding="utf-8")
        order, blocks = translation_blocks(path)
        keys = set(order)
        missing = sorted(english - keys)
        extra = sorted(keys - english)
        duplicates = sorted({key for key in order if order.count(key) > 1})
        if missing or extra or duplicates:
            failed = True
            print(path.relative_to(ROOT))
            if missing:
                print(f"  missing: {', '.join(missing)}")
            if extra:
                print(f"  extra: {', '.join(extra)}")
            if duplicates:
                print(f"  duplicate: {', '.join(duplicates)}")
        markers = [marker for marker in FALLBACK_MARKERS if marker in source]
        if markers:
            failed = True
            print(path.relative_to(ROOT))
            print(f"  placeholder fallback markers: {', '.join(markers)}")
        values: dict[str, str | dict[str, str]] = {}
        for key, block in blocks.items():
            value = translation_value(block)
            if value is None:
                failed = True
                print(path.relative_to(ROOT))
                print(f"  unsupported scalar or plural value for {key}")
                continue
            values[key] = value
            for text in leaf_values(value):
                if BIDI_CONTROL.search(text):
                    failed = True
                    print(path.relative_to(ROOT))
                    print(f"  hidden bidi control in {key}")
                    break
        catalog_values[path.stem] = values
        expected_forms = CLDR_CARDINAL_FORMS[path.stem]
        for key, value in values.items():
            if isinstance(value, dict) and set(value) != expected_forms:
                failed = True
                print(path.relative_to(ROOT))
                print(
                    f"  plural forms for {key}: expected "
                    f"{', '.join(sorted(expected_forms))}; found "
                    f"{', '.join(sorted(value))}"
                )
        callout_labels: dict[str, list[str]] = {}
        for key in CALLOUT_KEYS:
            if key in values and isinstance(values[key], str):
                callout_labels.setdefault(values[key], []).append(key)
        callout_collisions = [
            keys for keys in callout_labels.values() if len(keys) > 1
        ]
        if callout_collisions:
            failed = True
            print(path.relative_to(ROOT))
            for collision in callout_collisions:
                print(f"  duplicate callout labels: {', '.join(collision)}")
        for key in sorted(english & keys):
            expected = english_values.get(key)
            actual = values.get(key)
            if expected is None or actual is None:
                continue
            mismatch = placeholder_mismatch(expected, actual, path.stem)
            if mismatch:
                failed = True
                print(path.relative_to(ROOT))
                print(f"  placeholder mismatch for {key}: {mismatch}")
        if path.stem != "en":
            identical = {
                key for key, value in values.items()
                if key in english_values and value == english_values[key]
            }
            allowed = UNIVERSAL_IDENTICAL | REVIEWED_IDENTICAL.get(path.stem, set())
            unexpected = sorted(identical - allowed)
            if unexpected:
                failed = True
                print(path.relative_to(ROOT))
                print(f"  unreviewed English-identical values: {', '.join(unexpected)}")
    if catalog_values.get("zh") != catalog_values.get("zh-cn"):
        failed = True
        print("i18n/zh.yaml")
        print("  generic zh must match the Simplified Chinese zh-cn catalog")
    if "sr-cyrl" in catalog_values and "sr-latn" in catalog_values:
        mismatched = sorted(
            key for key, value in catalog_values["sr-cyrl"].items()
            if transliterate(value)
            != catalog_values["sr-latn"].get(key)
        )
        if mismatched:
            failed = True
            print("i18n/sr-latn.yaml")
            print(f"  differs from standard sr-cyrl transliteration: {', '.join(mismatched)}")
    template_key_re = re.compile(r'\b(?:T|i18n)\s+(?:"([A-Za-z0-9_]+)"|\'([A-Za-z0-9_]+)\')')
    missing_template_keys: dict[str, list[str]] = {}
    for layout in sorted((ROOT / "layouts").rglob("*")):
        if not layout.is_file():
            continue
        text = layout.read_text(encoding="utf-8", errors="replace")
        for match in template_key_re.finditer(text):
            key = match.group(1) or match.group(2)
            if key not in english:
                missing_template_keys.setdefault(key, []).append(
                    str(layout.relative_to(ROOT))
                )
    if missing_template_keys:
        failed = True
        print("layouts/ references missing i18n keys")
        for key, paths_list in sorted(missing_template_keys.items()):
            print(f"  {key}: {', '.join(sorted(set(paths_list)))}")
    if not failed:
        runtime_errors = check_hugo_runtime(english_order, catalog_values)
        if runtime_errors:
            failed = True
            for error in runtime_errors:
                print(error)
    if failed:
        return 1
    print(
        f"i18n native catalogs OK: {len(paths)} locales, "
        f"{len(english)} keys, placeholders, reviewed cognates, and Hugo runtime"
    )
    return 0


def main() -> int:
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
