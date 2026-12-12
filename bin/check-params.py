#!/usr/bin/env python3
"""Enforce the configuration parameter contract.

Three rules shape every theme parameter (see CHANGELOG 0.5.0):

1. A boolean switch is the bare feature name (`ui.annotation: true`), never a
   `*.enable` member or an `*_enabled` suffix. The only `_enabled` keys left
   are the ones whose bare name would collide with sibling keys.
2. A single-key map is flattened to a scalar. Multi-setting maps survive;
   only maps listed in BOOLEAN_SHORTHAND_MAPS also accept a bare boolean.
3. A front matter key is the site key with its `ui.` prefix dropped.

Keys the theme invents are snake_case; camelCase survives only where a value
is passed straight through to an external runtime (giscus, mermaid) or is a
Docsy front matter key that predates OINK.

The script scans every parameter read point in ``layouts/`` and the templated
assets, checks the shapes above, and then builds a
minimal site once per invalid value to prove that the build warns and the message
names the replacement (``--source-only`` skips the builds).
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import tempfile

from test_site import run_hugo_process

from test_site import theme_warnings


ROOT = Path(__file__).resolve().parents[1]

KEY_SHAPE = re.compile(r"^[a-z][a-z0-9_]*$")

# Maps that keep their nested shape because the feature has several settings.
# Everything else nested under params must be flat.
KEPT_MAPS = {
    "links",
    "comments",
    "ui.feedback",
    "ui.page_context_menu",
    "ui.dark_mode",
    "ui.command_palette",
    "ui.alt_site",
    "ui.expo",
    "taxonomy",
    "print",
    "search",
    "plantuml",
    "drawio",
    "map",
    "repo",
    "mermaid",
    "copyright",
    "ui.taxonomy_icons",
    "ui.fonts",
    "ui.roles",
}

# Kept maps that also accept a bare-boolean shorthand (`comments: false`,
# `ui.dark_mode: true`, etc.). Pure configuration maps such as `print` and
# `ui.expo` stay objects in the generated schema.
BOOLEAN_SHORTHAND_MAPS = {
    "comments",
    "ui.feedback",
    "ui.page_context_menu",
    "ui.dark_mode",
    "plantuml",
    "drawio",
    "map",
}

# Values handed to an external runtime keep that runtime's key names.
PASSTHROUGH_PREFIXES = ("comments.giscus.", "mermaid.")

# The `_enabled` suffix is allowed only where the bare name is taken by a
# sibling family: navbar_* / sidebar_* / sidebar_root_*.
ENABLED_SUFFIX_ALLOWED = {
    "ui.navbar_enabled",
    "ui.sidebar_enabled",
    "ui.sidebar_root_enabled",
}

# Front matter overrides of a site key: the page key is the site key without
# its `ui.` prefix (`.Param`-style keys such as page_width and the ui-param
# helper's keys resolve the same way; the table pins the explicit resolvers).
PAGE_OVERRIDES = {
    "navbar_enabled": "ui.navbar_enabled",
    "navbar_autohide": "ui.navbar_autohide",
    "footer_style": "ui.footer_style",
    "annotation": "ui.annotation",
    "backlinks": "ui.backlinks",
    "feedback": "ui.feedback",
    "image_zoom": "ui.image_zoom",
    "featured_image": "ui.featured_image",
    "expo": "ui.expo",
    "reading_time": "ui.reading_time",
    "page_context_menu": "ui.page_context_menu",
    "share": "ui.share",
    "translation_notice": "ui.translation_notice",
    "language_suggest": "ui.language_suggest",
    "version_banner": "ui.version_banner",
    "announcement": "ui.announcement",
    "comments": "comments",
    "repo": "repo",
    "github_repo": "github_repo",
    "github_project_repo": "github_project_repo",
    "github_branch": "github_branch",
    "github_subdir": "github_subdir",
    "path_base_for_github_subdir": "path_base_for_github_subdir",
    "page_width": "page_width",
    "reading_width": "reading_width",
    "blog_index": "ui.blog_index",
    "blog_index_columns": "ui.blog_index_columns",
    "blog_index_size": "ui.blog_index_size",
    "blog_index_toggle": "ui.blog_index_toggle",
    "theme_color": "ui.theme_color",
    "theme_color_dark": "ui.theme_color_dark",
    "noindex": "ui.noindex",
    "version_link": "ui.version_link",
}

# Old page keys that must never be read again.
LEGACY_PAGE_KEYS = {
    "context_menu",
    "hide_readingtime",
    "hide_feedback",
    "exclude_search",
    "excludeSearch",
    "content_width",
    "assistant_links",
    "manualLink",
    "manualLinkTitle",
    "manualLinkTarget",
    "manualLinkRelref",
    "manuallink",
    "manuallinktitle",
    "manuallinktarget",
    "manuallinkrelref",
    "default_featured",
    "upstream_attribution",
    "downstream_modified",
}

# A renamed key may be read only by the focused detector that warns and drops
# it. No renderer or compatibility path may consume the old value.
LEGACY_PAGE_DETECTORS = {
    "upstream_attribution": {"layouts/_partials/annotation-items.html"},
    "downstream_modified": {"layouts/_partials/annotation-items.html"},
}

# Retained through 1.x so existing site and page configuration stays quiet,
# even though no template reads the value and no runtime is emitted.
COMPATIBILITY_NOOP_PAGE_KEYS = {"scroll_spy"}


# The converged shapes must build; the bare-boolean shorthand of every kept
# on/off map is part of the contract.
ACCEPTED_SITE_CASES = [
    "ui:\n  preset: slate\n  preset_menu: true",
    "ui:\n  preset: ink\n  preset_menu: true",
    "ui:\n  preset: terminal\n  preset_menu: [paper, slate, ink, terminal]",
    "ui:\n  preset: paper\n  preset_menu: [paper, slate]\n  fonts:\n    brand: sans-serif",
    "ui:\n  preset: slate\n  preset_menu: [slate]",
    "ui:\n  annotation: false\n  translation_notice: en\n  image_zoom: true\n  keyboard_nav: false\n  reading_time: true\n  typography: system\n  pager_types: [docs]\n  breadcrumb: false\n  scroll_spy: true\n  code_copy: false\n  rich_copy: false\n  docs_sidebar_root: home",
    "reading_width: slim\nmarkmap: false\nplantuml: false\ndrawio: false\ncomments: false\nprint:\n  toc: false",
    "map: false\nvideo_embeds: []",
    "video_embeds: [bilibili, youtube]\nmap:\n  enable: true\n  tiles: https://{s}.tile.example.org/{z}/{x}/{y}{r}.png\n  attribution: Example tiles\n  attribution_url: https://example.org/copyright\n  dark_tiles: https://{s}.tile.example.org/dark/{z}/{x}/{-y}.png\n  subdomains: abcd\n  max_zoom: 18\n  loading: click",
    # Surrounding whitespace in map values is trimmed, not rejected.
    "map:\n  enable: true\n  tiles: ' https://tile.example.org/{z}/{x}/{y}.png '\n  attribution: Example\n  attribution_url: ' https://example.org/copyright '\n  subdomains: ' abc '",
    "ui:\n  dark_mode: true\n  feedback: true\n  page_context_menu: false",
    "ui:\n  dark_mode: {enable: true, show_menu: true}\n  expo: {mode: cards, size: 200}",
    "ui:\n  share: [x, bluesky, mastodon, whatsapp, line, pinterest, chatgpt, claude, email, qr, copy]",
    "ui:\n  toc_style: flow\n  toc_taxonomies: false\n  featured_image: hero",
    "ui:\n  theme_color: '#7c3aed'\n  theme_color_dark: '#a78bfa'",
    # Font roles by name. Quoted names, bare identifiers, a leading hyphen and
    # a family spelled in its own script are all ordinary CSS.
    "ui:\n  fonts:\n    ui: \"'Source Han Sans SC', 'PingFang SC', sans-serif\"\n    code: \"'Sarasa Mono SC', monospace\"\n    display: -apple-system\n    meta: 苹方",
    "ui:\n  role_menu: Space\n  roles:\n    guest:\n      label: Public\n      icon: fa-solid fa-globe\n      listed: true\n      index: true",
    "repo:\n  url: https://git.corp.example/team/docs\n  project_url: https://github.com/acme/project\n  platform: gitlab\n  branch: release/1.8\n  subdir: website\n  path_base:\n    from: '^content/docs/'\n    to: 'docs/'\n  label: Internal GitLab\n  urls:\n    create_child: false\n    edit: '{repo}/-/edit/{branch}/{path}'",
    "repo:\n  url: https://bitbucket.org/acme/docs\n  platform: custom\n  branch: main\n  urls:\n    edit: '{repo}/src/{branch}/{path}?mode=edit'\n    history: '{repo}/history-node/{branch}/{path}'\n    commit: '{repo}/commits/{hash}'",
    "github_repo: https://gitlab.com/acme/docs\ngithub_branch: main",
    "ui:\n  noindex: true",
    "ui:\n  language_suggest: home\n  version_banner: archived\n  announcement: 'OINK 1.9 is out.'",
    "ui:\n  language_suggest: true\n  version_banner: all\n  announcement:\n    id: v1.9\n    text: 'Read the [release notes](https://example.org/release/).'\n    dismissible: true\n    tone: accent\n    icon: fa-solid fa-bullhorn",
]
ACCEPTED_PAGE_CASES = [
    "image_zoom: true\nreading_time: false\nannotation: false\npage_context_menu: false\nreading_width: wide\ntranslation_notice: false\nscroll_spy: true\nnoindex: true",
    "page_context_menu:\n  enable: true\n  assistant_links: false\nsection_index: cards\nsidebar_menu_compact: false\nkeyboard_nav: false\nrich_copy: false\nbreadcrumb: false\nmanual_link: https://example.org/\nmanual_link_title: Example",
    "body_class: product-td-no-left-sidebar-preview",
    "blog_index: cards\nblog_index_columns: 4",
    "blog_index: table\nblog_index_toggle: true",
    # Shell metrics as bare front matter keys: a page narrows its own sidebar,
    # and sidebar_expand_levels: 0 is a legitimate fully-collapsed tree.
    "sidebar_width_min: 260\nsidebar_width_max: 520\nsidebar_menu_foldable: false\nsidebar_expand_levels: 0",
    # The page key is the site key without ui.: a list replaces the site's,
    # and the bare boolean opts one page out of an inherited one.
    "share: [x, qr, copy]",
    "share: false",
    "repo: false",
    "repo:\n  url: https://codeberg.org/acme/docs\n  branch: release-1.0\n  subdir: docs\n  urls:\n    create_child: false",
    "github_repo: https://gitee.com/acme/docs\ngithub_branch: master",
    # The immersive blog recipe, as a section cascade would write it.
    "featured_image: hero\ntoc_style: flow\ntoc_taxonomies: false\nsidebar_enabled: false",
    # Section identity: the shorthand three-digit hex is part of the contract,
    # and bare-boolean false opts a page out of an inherited section color.
    "theme_color: '#06c'",
    "theme_color: false",
    "theme_color: '#0f766e'\ntheme_color_dark: '#5ca29c'",
    "ui:\n  sidebar_width_min: 260\n  sidebar_width_max: 520",
    "ui:\n  sidebar_expand_levels: 0",
    "language_suggest: true\nversion_banner: archived\nannouncement: 'Page notice'",
    "language_suggest: false\nversion_banner: false\nannouncement: false",
    "announcement:\n  id: page-1\n  text: 'Heads up'\n  dismissible: true\n  tone: warning\n  icon: fa-solid fa-triangle-exclamation",
]

INVALID_SITE_CASES = [
    ("links: {missing: strict}", 'invalid params.links.missing "strict"'),
    ("ui:\n  preset: folio", "reserved preset name"),
    ("ui:\n  preset: unknown", "invalid params.ui.preset"),
    ("ui:\n  preset: false", "invalid params.ui.preset"),
    ("ui:\n  preset_menu: always", "params.ui.preset_menu must be a boolean or a list"),
    ("ui:\n  preset_menu: [paper, canvas]", "not an available preset"),
    ("ui:\n  preset_menu: [slate]", "must include the site preset"),
    ("comments: definitely", "params.comments must be a boolean or a map"),
    # Network features need complete configuration; the probe page renders a
    # map fence and a platform card so the resolvers run.
    ("video_embeds: youtube", "params.video_embeds must be a list of platforms"),
    ("video_embeds: [tiktok]", 'params.video_embeds: unknown platform "tiktok"'),
    ("map: definitely", "params.map must be a boolean or a map"),
    ("map:\n  enable: true", "params.map.enable requires params.map.tiles"),
    ("map:\n  enable: true\n  tiles: http://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example", "params.map.tiles must be an https:// tile URL"),
    ("map:\n  enable: true\n  tiles: https://z{z}.example.org/{x}/{y}.png\n  attribution: Example", "params.map.tiles allows only {s} in the tile host"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  dark_tiles: https://{x}.dark.example.org/{z}/{y}.png\n  attribution: Example", "params.map.dark_tiles allows only {s} in the tile host"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/tiles.png\n  attribution: Example", "params.map.tiles must contain {z}, {x} and {y}"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  max_zoom: 40", "params.map.max_zoom must be a whole number from 1 to 22"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  max_zoom: '09'", "params.map.max_zoom must be a whole number from 1 to 22"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  max_zoom: 0", "params.map.max_zoom must be a whole number from 1 to 22"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  attribution_url: http://example.org/copyright", "params.map.attribution_url must be an https:// URL"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  subdomains: 'a b'", "params.map.subdomains must be 1 to 32 letters or digits"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  subdomains: 01234567", "YAML reads an unquoted 01234567 as a number"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  maxZoom: 5", 'params.map has unknown key "maxzoom"'),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  loading: eager", "params.map.loading must be lazy or click"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  loading: [click]", "params.map.loading must be lazy or click"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  attribution: Example\n  loading:\n    mode: click", "params.map.loading must be lazy or click"),
    ("map:\n  enable: true\n  tiles: https://{bad}.tile.example.org/{z}/{x}/{y}.png\n  attribution: Example", "params.map.tiles may use only the {s}, {z}, {x}, {y}, {-y} and {r} placeholders; got {bad}"),
    # Leaflet throws on a placeholder it cannot fill, wherever it appears.
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png?key={apikey}\n  attribution: Example", "params.map.tiles may use only the {s}, {z}, {x}, {y}, {-y} and {r} placeholders; got {apikey}"),
    ("map:\n  enable: true\n  tiles: https://tile.example.org/{z}/{x}/{y}.png\n  dark_tiles: https://api.example.org/styles/{id}/{z}/{x}/{y}\n  attribution: Example", "params.map.dark_tiles may use only the {s}, {z}, {x}, {y}, {-y} and {r} placeholders; got {id}"),
    # Discord publishes no share-intent URL, so it stays outside the set no
    # matter how often it is asked for; WeChat below is the same case.
    ("ui:\n  share: [x, discord]", 'invalid params.ui.share entry "discord"'),
    ("ui:\n  share: true", "params.ui.share is the list of share targets, not a switch"),
    ("ui:\n  share: x", "params.ui.share must be a list of share targets"),
    ("comments:\n  enable: definitely", "params.comments.enable must be true or false"),
    ("comments:\n  type: true", "params.comments.type must be a string"),
    # A named color never parses: the hex gate is what makes the emitted
    # style block provably safe, so it admits no other syntax.
    ("ui:\n  theme_color: tomato", "is not a #rgb or #rrggbb hex color"),
    # A valid hex below AA body-text contrast ships, but says so out loud;
    # the suppressible warning is what the publishing gate trips on.
    ("ui:\n  theme_color: '#ff0'", "AA body text needs 4.5:1"),
    # The dark half is a companion, never a palette of its own.
    ("ui:\n  theme_color_dark: '#a78bfa'", "has no theme_color to pair with"),
    # A number is neither a hex nor the boolean opt-out; `default` must not
    # swallow it on the way to the warning.
    ("ui:\n  theme_color: 0", 'theme_color "0"'),
    # Font roles are the eight the stylesheet defines; anything else would
    # emit a custom property nothing reads.
    ("ui:\n  fonts:\n    main: Inter", "params.ui.fonts.main is not a typography role"),
    # Names only. The value reaches a <style> block, so the gate admits font
    # family syntax and nothing else -- and drops the value whole.
    ("ui:\n  fonts:\n    ui: 'red;}body{background:red'", "is not a list of plain font family names"),
    ("ui:\n  fonts:\n    body: 'Foo</style><script>alert(1)</script>'", "is not a list of plain font family names"),
    ("ui:\n  fonts:\n    heading: \"'Unbalanced, sans-serif\"", "is not a list of plain font family names"),
    ("ui:\n  fonts: Inter", "params.ui.fonts must be a map of typography role"),
    # A bare boolean is the opt-out idiom elsewhere, and `false` is a valid CSS
    # identifier: unguarded it would emit a family nobody has and silently drop
    # the site to the browser's default face.
    ("ui:\n  fonts:\n    ui: false", "is not a list of plain font family names"),
    # The shell metrics and sidebar tree consume these on every reading
    # shell, so the one-page fixture reaches each read point. A bad value
    # must warn with the shared validator wording and keep building.
    ("ui:\n  sidebar_width_min: '1; color: red'",
     'params.ui.sidebar_width_min "1; color: red" is not a whole number'),
    ("ui:\n  sidebar_width_min: -50", "params.ui.sidebar_width_min must be at least 1"),
    ("ui:\n  sidebar_width_min: 600", "is larger than sidebar_width_max"),
    ("ui:\n  sidebar_item_overflow: clip", "invalid params.ui.sidebar_item_overflow"),
    ("ui:\n  sidebar_menu_foldable: definitely", "params.ui.sidebar_menu_foldable must be true or false"),
    # Top ribbons default off; invalid values warn and stay off.
    ("ui:\n  language_suggest: definitely", "params.ui.language_suggest must be false, home, or true"),
    ("ui:\n  version_banner: latest", 'invalid params.ui.version_banner "latest"'),
    ("ui:\n  announcement: true", "params.ui.announcement cannot be true without text"),
    ("ui:\n  announcement: 42", "params.ui.announcement must be false, a string, or a map"),
    ("ui:\n  announcement:\n    text: Hi\n    extra: 1", 'params.ui.announcement has unknown key "extra"'),
    ("ui:\n  announcement:\n    text: ''", "params.ui.announcement.text must not be empty"),
    ("ui:\n  announcement:\n    text: Hi\n    tone: neon", 'invalid params.ui.announcement.tone "neon"'),
    ("ui:\n  announcement:\n    text: Hi\n    dismissible: maybe", "params.ui.announcement.dismissible must be true or false"),
    ("ui:\n  announcement:\n    text: Hi\n    icon: 'fa-solid fa-bell onload=alert(1)'", "params.ui.announcement.icon must be one Font Awesome class pair"),
    ("ui:\n  rich_copy: definitely", "params.ui.rich_copy must be a boolean"),
    ("ui:\n  sidebar_expand_levels: nope", 'params.ui.sidebar_expand_levels "nope" is not a whole number'),
    ("ui:\n  sidebar_menu_truncate: nope", 'params.ui.sidebar_menu_truncate "nope" is not a whole number'),
    ("ui:\n  sidebar_cache_limit: nope", 'params.ui.sidebar_cache_limit "nope" is not a whole number'),
    ("offline_search: true\noffline_search_summary_length: nope",
     'params.offline_search_summary_length "nope" is not a whole number'),
    ("offline_search: true\noffline_search_max_results: nope",
     'params.offline_search_max_results "nope" is not a whole number'),
    ("ui:\n  role_menu: 42", "params.ui.role_menu must be a string"),
    ("ui:\n  roles: nope", "params.ui.roles must be a map"),
    ("ui:\n  roles:\n    unknown_role:\n      label: Ghost", "params.ui.roles.unknown_role names an undefined role"),
    ("ui:\n  roles:\n    guest: nope", "params.ui.roles.guest must be a map"),
    ("ui:\n  roles:\n    guest:\n      extra: 1", 'params.ui.roles.guest has unknown key "extra"'),
    ("ui:\n  roles:\n    guest:\n      label: ''", "params.ui.roles.guest.label must not be empty"),
    ("ui:\n  roles:\n    guest:\n      icon: 'fa-solid fa-lock onload=alert(1)'", "params.ui.roles.guest.icon must be one Font Awesome class pair"),
    ("ui:\n  roles:\n    guest:\n      listed: maybe", "params.ui.roles.guest.listed must be true or false"),
    ("ui:\n  roles:\n    guest:\n      index: maybe", "params.ui.roles.guest.index must be true or false"),
    ("repo: nope", "params.repo.url must be an http:// or https:// URL with a hostname"),
    ("repo: true", "params.repo must be a repository URL or a map"),
    ("repo:\n  extra: 1", 'params.repo has unknown key "extra"'),
    ("repo:\n  url: 'javascript:alert(1)'", 'unsupported URL scheme "javascript"'),
    ("repo:\n  url: 123", "params.repo.url must be a string"),
    ("repo:\n  url: [a, b]", "params.repo.url must be a string"),
    ("repo:\n  url: https://token@gitlab.com/acme/docs", "params.repo.url must not embed credentials"),
    ("repo: https://:443/docs", "params.repo.url must be an http:// or https:// URL with a hostname"),
    ("repo: https://gitlab.com/team/../docs", "contains an unsafe path segment"),
    ("repo:\n  url: /local/repo", "params.repo.url must be an http:// or https:// URL with a hostname"),
    ("repo:\n  url: https://github.com/acme/docs?tab=readme", "params.repo.url must not contain a query string or fragment"),
    ("repo:\n  url: https://git.corp.example/acme/docs", "cannot infer repository platform from host"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  platform: bitbucket", 'invalid params.repo.platform "bitbucket"'),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  project_url: https://git2.corp.example/acme/app", "cannot infer project repository platform from host"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  branch: 'bad branch'", 'invalid params.repo.branch "bad branch"'),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  branch: [a]", "params.repo.branch must be a string"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  subdir: '../escape'", 'invalid params.repo.subdir "../escape"'),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  subdir: [a]", "params.repo.subdir must be a string"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  path_base: '['", "params.repo.path_base has invalid regular expression"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  path_base:\n    from: [a]", "params.repo.path_base.from must be a non-empty regular expression string"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  label: 42", "params.repo.label must be a string"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    unknown: https://example.org/", 'params.repo.urls has unknown key "unknown"'),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    edit: 'https://{title}.example.org/edit'", "requires a fixed hostname"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    edit: true", "params.repo.urls.edit must be a URL template string or false"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    edit: '{repo}/edit/{bad}'", "params.repo.urls.edit may use only"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    edit: '{repo}/-/edit/{branch'", "params.repo.urls.edit contains unmatched placeholder braces"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    edit: 'https://user:pass@gitlab.com/acme/docs/-/edit/{branch}/{path}'", "params.repo.urls.edit must not embed credentials"),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    edit: 'javascript:alert(1)'", 'unsupported edit scheme "javascript"'),
    ("repo:\n  url: https://gitlab.com/acme/docs\n  urls:\n    edit: '/relative/{path}'", "params.repo.urls.edit must be an http:// or https:// URL with a hostname"),
    ("github_repo: 'javascript:alert(1)'", 'unsupported URL scheme "javascript"'),
    ("github_repo: [a]", "params.github_repo must be a string"),
    ("ui:\n  noindex: definitely", "noindex must be true or false"),
    ("ui:\n  version_link: definitely", "params.ui.version_link must be true or false"),
]

INVALID_PAGE_CASES = [
    ("comments: definitely", "front matter comments must be a boolean"),
    ("noindex: definitely", "noindex must be true or false"),
    ("version_link: definitely", "params.ui.version_link must be true or false"),
    ("share: [wechat]", 'invalid params.ui.share entry "wechat"'),
    # A CSS-injection attempt is dropped whole, never repaired.
    ("theme_color: 'red;}body{background:red'", "is not a #rgb or #rrggbb hex color"),
    ("theme_color_dark: '#12345'", "theme_color_dark \"#12345\" at"),
    ("theme_color_dark: '#a78bfa'", "theme_color_dark \"#a78bfa\" at"),
    # Page overrides of the shell metrics ride the same resolvers, so a bad
    # front matter value must warn with the page's path, not fail the build.
    ("sidebar_width_min: nope", 'params.ui.sidebar_width_min "nope" is not a whole number'),
    ("sidebar_menu_foldable: definitely", "params.ui.sidebar_menu_foldable must be true or false"),
    ("language_suggest: definitely", "language_suggest must be true or false"),
    ("language_suggest: home", "language_suggest must be true or false"),
    ("version_banner: latest", 'invalid version_banner "latest"'),
    ("announcement: {text: Hi, id: '  '}", "announcement.id must be a non-empty string"),
    ("language_suggest: ''", "language_suggest must be true or false"),
    ("version_banner: ''", "invalid version_banner"),
    ("announcement: true", "announcement cannot be true without text"),
    ("announcement:\n  text: Hi\n  tone: neon", 'invalid announcement.tone "neon"'),
    ("rich_copy: definitely", "params.ui.rich_copy must be a boolean"),
    ("repo: true", "front matter repo must be a repository URL or a map or false"),
    ("repo:\n  platform: bitbucket", 'invalid front matter repo.platform "bitbucket"'),
    ("repo:\n  urls:\n    create_child: '{repo}/new/{bad}'", "front matter repo.urls.create_child may use only"),
]


SITE_READ = re.compile(
    r"(?:\.Site\.Params|\bsite\.Params|\$\.Site\.Params|\$[A-Za-z]+\.Site\.Params)\.([A-Za-z_][A-Za-z0-9_.]*)"
)
PARAM_READ = re.compile(r'\.Param\s+"([^"]+)"')
UI_PARAM_READ = re.compile(r'partial "ui-param\.html" \(dict "page" [^ ]+ "key" "([a-z_]+)"')
SITE_MAP_READ = re.compile(
    r'(?:isset|index)\s+((?:\.Site\.Params|\bsite\.Params|\$[A-Za-z]+\.Site\.Params)(?:\.[A-Za-z0-9_]+)*)\s+"([^"]+)"'
)
PAGE_READ = re.compile(r"(?<![A-Za-z$.])(?:\$[A-Za-z]+|\.Page|)\.Params\.([A-Za-z_][A-Za-z0-9_.]*)")
PAGE_MAP_READ = re.compile(r'(?:isset|index)\s+((?:\$[A-Za-z]+|\.Page|)\.Params(?:\.[A-Za-z0-9_]+)*)\s+"([^"]+)"')


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def check_schema_contract() -> list[str]:
    """Editor validation must accept supported shorthand and nest page fields."""
    errors: list[str] = []
    site = json.loads((ROOT / 'schema/site-params.schema.json').read_text())
    params = site['properties']['params']
    require(params['properties']['ui']['properties']['compare']['type'] == 'boolean',
            'translation comparison must remain one boolean site setting', errors)
    for dotted in BOOLEAN_SHORTHAND_MAPS | {'print', 'ui.expo'}:
        node = params
        for part in dotted.split('.'):
            node = node['properties'][part]
        types = node.get('type', [])
        if isinstance(types, str):
            types = [types]
        expected = {'boolean', 'object'} if dotted in BOOLEAN_SHORTHAND_MAPS else {'object'}
        require(set(types) == expected,
                f'schema misrepresents params.{dotted}: {types}', errors)
    repo = params['properties']['repo']
    require(set(repo['type']) == {'string', 'object'}, 'schema must accept a repository URL or map', errors)
    repo_schema = repo['properties']
    require(
        set(repo_schema['platform'].get('enum', ()))
        == {'auto', 'github', 'gitlab', 'gitea', 'forgejo', 'gitee', 'gitcode', 'custom'}
        and repo_schema['project_platform'].get('enum') == repo_schema['platform'].get('enum'),
        'schema misrepresents params.repo platform enums',
        errors,
    )
    require(
        {'edit', 'history', 'create_child', 'create_issue', 'create_project_issue', 'commit'}
        == set(repo_schema['urls']['properties']),
        'schema misrepresents params.repo.urls action keys',
        errors,
    )
    commands = params['properties']['ui']['properties']['command_palette']['properties']['commands']
    scope = commands['items']['properties']['roles']
    require(commands['type'] == 'array' and scope['type'] == 'array' and
            scope['items']['type'] == 'string' and scope['items']['minLength'] == 1,
            'command roles must reject scalar filters and empty names', errors)
    front = json.loads((ROOT / 'schema/front-matter.schema.json').read_text())['properties']
    definitions = site["definitions"]
    fields = definitions["announcementFields"]["properties"]
    require(not re.search(fields["text"]["pattern"], "   ") and not re.search(fields["id"]["pattern"], "\t")
            and re.fullmatch(fields["icon"]["pattern"], " fa-regular fa-bell ")
            and not re.fullmatch(fields["icon"]["pattern"], "fa-bell extra"),
            "announcement schema must enforce trimmed nonblank text/id and a single icon pair", errors)
    require(params["properties"]["archived_version"].get("type") == "boolean"
            and site["properties"]["cascade"] == front["cascade"]
            and {"languages", "params"} <= site["properties"].keys()
            and definitions["ribbonPageParams"]["properties"]["language_suggest"] == {"type": "boolean"},
            "ribbon schema lost language or cascade settings, or accepts a non-boolean legacy flag", errors)
    localized = site["properties"]["languages"]["additionalProperties"]["properties"]["params"]["properties"]
    require(localized["ui"]["properties"]["language_suggest"]["anyOf"] == [{"type": "boolean"}, {"const": "home"}]
            and {"$ref": "#/definitions/announcementFields"} in localized["ui"]["properties"]["announcement"]["anyOf"]
            and site["if"]["properties"]["params"]["properties"]["ui"]["properties"]["announcement"]["required"] == ["text"]
            and "languages" in site["else"]["properties"]
            and definitions["ribbonCascadeEntry"]["properties"]["params"] == front["params"],
            "localized maps may inherit global text; nested and flat cascades must enforce page shapes", errors)
    require(not {'version_home', 'versions', 'offline_search_index', 'offline_search_summary_length'} & front.keys(),
            'site-only version or search settings appeared in front matter', errors)
    require(not any('.' in key for key in front), 'front-matter schema exposes dotted literal keys', errors)
    require(front['repo']['anyOf'] == [{'const': False}, {k: v for k, v in repo.items() if k != 'description'}],
            'front matter repo must accept false and the same URL or map as the site', errors)
    require(all(action.get('anyOf') == [{'const': False}, {'type': 'string'}]
                for action in repo_schema['urls']['properties'].values()),
            'repository route overrides must accept false or a URL template', errors)
    feedback = front.get('feedback', {}).get('properties', {})
    require({'enable', 'reasons'} <= feedback.keys(), 'front-matter schema lost nested feedback fields', errors)
    require('type' not in front.get('feedback', {}), 'front-matter schema rejects feedback boolean shorthand', errors)
    return errors


def scan_read_points() -> tuple[dict[str, set[str]], dict[str, set[str]], set[str]]:
    """Return {site key: files}, {page key: files}, and the keys read through
    Hugo's `.Param` (page-then-site lookup, so the page key is the site key)."""
    site: dict[str, set[str]] = {}
    page: dict[str, set[str]] = {}
    param_reads: set[str] = set()
    files = (
        list(ROOT.glob("layouts/**/*.html"))
        + list(ROOT.glob("layouts/**/*.txt"))
        + list(ROOT.glob("layouts/**/*.xml"))
        + list(ROOT.glob("assets/js/*.js"))
        + list(ROOT.glob("assets/json/*.json"))
    )
    for path in sorted(files):
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        for match in SITE_READ.finditer(text):
            site.setdefault(match.group(1), set()).add(rel)
        for match in PARAM_READ.finditer(text):
            site.setdefault(match.group(1), set()).add(rel)
            param_reads.add(match.group(1))
        for match in UI_PARAM_READ.finditer(text):
            # ui-param.html resolves params.ui.<key> with the bare front matter key.
            site.setdefault(f"ui.{match.group(1)}", set()).add(rel)
            page.setdefault(match.group(1), set()).add(rel)
        for match in SITE_MAP_READ.finditer(text):
            base = re.sub(r"^(?:\.Site\.Params|site\.Params|\$[A-Za-z]+\.Site\.Params)\.?", "", match.group(1))
            key = f"{base}.{match.group(2)}".strip(".")
            site.setdefault(key, set()).add(rel)
        # Shortcodes and render hooks read their own arguments through
        # .Params; only page-context templates read front matter.
        if "/_shortcodes/" in rel or "/_markup/" in rel:
            continue
        for taxonomy in re.findall(r'\.GetTerms "([a-z_]+)"', text):
            page.setdefault(taxonomy, set()).add(rel)
        for match in PAGE_READ.finditer(text):
            if "site.params" in match.group(0).lower():
                continue
            page.setdefault(match.group(1), set()).add(rel)
        for match in PAGE_MAP_READ.finditer(text):
            if "site.params" in match.group(1).lower():
                continue
            base = re.sub(r"^(?:\$[A-Za-z]+|\.Page|)\.Params\.?", "", match.group(1))
            key = f"{base}.{match.group(2)}".strip(".")
            page.setdefault(key, set()).add(rel)
    return site, page, param_reads


def check_shapes(site: dict[str, set[str]], page: dict[str, set[str]]) -> list[str]:
    errors: list[str] = []
    for key, files in sorted(site.items()):
        if key.startswith(PASSTHROUGH_PREFIXES):
            continue
        for segment in key.split("."):
            require(
                KEY_SHAPE.match(segment) is not None,
                f"site key params.{key} is not snake_case (read in {sorted(files)[0]})",
                errors,
            )
        if key.endswith("_enabled"):
            require(
                key in ENABLED_SUFFIX_ALLOWED,
                f"params.{key}: a boolean switch is the bare feature name; `_enabled` is reserved for keys with sibling families",
                errors,
            )
        # Rule 2: nested keys live only inside a kept map.
        segments = key.split(".")
        if len(segments) >= 2:
            head = ".".join(segments[:2]) if segments[0] == "ui" else segments[0]
            if segments[0] == "ui" and len(segments) == 2:
                continue  # params.ui.<flat key>
            require(
                head in KEPT_MAPS,
                f"params.{key}: {head} is not a kept map — flatten it (rule 2) or add it to KEPT_MAPS with a reason",
                errors,
            )
            require(
                segments[-1] not in {"enable", "enabled"} or head in KEPT_MAPS,
                f"params.{key}: `.enable` members belong to kept maps only",
                errors,
            )
    for key, files in sorted(page.items()):
        first = key.split(".")[0]
        for segment in key.split("."):
            require(
                KEY_SHAPE.match(segment) is not None,
                f"front matter key {key} is not snake_case (read in {sorted(files)[0]})",
                errors,
            )
        allowed_detectors = LEGACY_PAGE_DETECTORS.get(first, set())
        require(
            first not in LEGACY_PAGE_KEYS or files <= allowed_detectors,
            f"front matter key {key} was removed; it is still read outside its detector in {sorted(files)[0]}",
            errors,
        )
        require(
            first != "ui",
            f"front matter must not need a ui. prefix; {key} is read explicitly in {sorted(files)[0]} (use .Param, or the bare key)",
            errors,
        )
    return errors


def check_page_parity(site: dict[str, set[str]], page: dict[str, set[str]], param_reads: set[str]) -> list[str]:
    errors: list[str] = []
    for page_key, site_key in sorted(PAGE_OVERRIDES.items()):
        expected = site_key[3:] if site_key.startswith("ui.") else site_key
        require(page_key == expected, f"front matter {page_key} must be the site key without ui.: {site_key}", errors)
        require(
            page_key in page or site_key in param_reads,
            f"front matter {page_key} is documented as a page override but no template reads it",
            errors,
        )
        require(site_key in site, f"params.{site_key} is documented as page-overridable but no template reads it", errors)
    return errors


def check_compatibility_noops(site: dict[str, set[str]], page: dict[str, set[str]]) -> list[str]:
    errors: list[str] = []
    values = hugo_yaml_values()
    for key in COMPATIBILITY_NOOP_PAGE_KEYS:
        require(key not in page and f"ui.{key}" not in site,
                f"compatibility no-op {key} regained a template read", errors)
        require(f"params.ui.{key}" in values,
                f"compatibility no-op {key} is no longer accepted in hugo.yaml", errors)
    return errors


def hugo_yaml_values() -> dict[str, str]:
    """Dotted key -> scalar/inline-list text of the theme's hugo.yaml (params only).

    The file is flat enough for an indentation walk; block lists and block maps
    are not needed for the keys the docs quote."""
    values: dict[str, str] = {}
    stack: list[tuple[int, str]] = []
    for raw in (ROOT / "hugo.yaml").read_text(encoding="utf-8").splitlines():
        line = raw.split(" #", 1)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        key, _, value = line.strip().partition(":")
        if not _ or not KEY_SHAPE.match(key.replace("-", "_")):
            continue
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path = ".".join([k for _, k in stack] + [key])
        if value.strip():
            values[path] = value.strip()
        stack.append((indent, key))
    return values


DOCUMENTED_DEFAULT = re.compile(r"`params\.([a-z0-9_.]+)`\s*\(default:?\s*`([^`]+)`\)")


def check_documented_defaults() -> list[str]:
    """`params.X` (default `V`) in AGENTS.md / README.md must match hugo.yaml."""
    errors: list[str] = []
    values = hugo_yaml_values()
    for name in ("AGENTS.md", "README.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for key, documented in DOCUMENTED_DEFAULT.findall(text):
            declared = values.get(f"params.{key}")
            require(declared is not None, f"{name} documents a default for params.{key} that hugo.yaml does not declare", errors)
            if declared is None:
                continue
            normalise = lambda v: re.sub(r"[\[\]\s'\"]", "", v)  # noqa: E731
            require(
                normalise(declared) == normalise(documented),
                f"{name}: params.{key} documented default {documented!r} != hugo.yaml {declared!r}",
                errors,
            )
    return errors


def site_config(params: str) -> str:
    indented = "\n".join(f"  {line}" if line else line for line in params.splitlines())
    return (
        "baseURL: https://example.org/\n"
        "title: Params fixture\n"
        f"theme: {ROOT.name}\n"
        "disableKinds: [RSS, sitemap, taxonomy, term]\n"
        + ("params:\n" + indented + "\n" if params.strip() else "")
    )


def build_case(hugo: str, name: str, params: str, front_matter: str) -> tuple[int, str, bool]:
    """Build a one-page site; return its exit code, log, and page presence.

    An invalid parameter no longer stops a build: it warns and falls back, so a
    case is judged on what the output says rather than on whether Hugo exited.
    Checks verify the diagnostic and safe output with warnings visible."""
    with tempfile.TemporaryDirectory(prefix=f"oink-params-{name}-") as temp:
        source = Path(temp)
        (source / "content/docs").mkdir(parents=True)
        (source / "hugo.yaml").write_text(site_config(params), encoding="utf-8")
        (source / "content/docs/_index.md").write_text("---\ntitle: Docs\n---\n\nSection.\n", encoding="utf-8")
        (source / "content/docs/page.md").write_text(
            f"---\ntitle: Page\n{front_matter}\n---\n\nBody.\n\n"
            "```map\n- {name: Probe, lat: 1, lng: 2}\n```\n\n"
            "![Probe talk](https://youtu.be/dQw4w9WgXcQ)\n", encoding="utf-8"
        )
        command = [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                   "--destination", str(source / "public"), "--logLevel", "warn"]
        result = run_hugo_process(command, capture_output=True, text=True, check=False)
        page = source / "public/docs/page/index.html"
        return result.returncode, (result.stdout + result.stderr), page.is_file()


def check_builds(hugo: str) -> list[str]:
    errors: list[str] = []
    jobs: list[tuple[str, str, str, str | None]] = []
    for index, fragment in enumerate(ACCEPTED_SITE_CASES):
        jobs.append((f"ok-site-{index}", fragment, "", None))
    for index, fragment in enumerate(ACCEPTED_PAGE_CASES):
        jobs.append((f"ok-page-{index}", "", fragment, None))
    for index, (fragment, expected) in enumerate(INVALID_SITE_CASES):
        jobs.append((f"invalid-site-{index}", fragment, "", expected))
    for index, (fragment, expected) in enumerate(INVALID_PAGE_CASES):
        jobs.append((f"invalid-page-{index}", "", fragment, expected))


    def run(job: tuple[str, str, str, str | None]):
        name = job[0]
        origin = "page" if name.startswith("invalid-page-") else "site"
        code, output, page_exists = build_case(hugo, name, job[1], job[2])
        # Every invalid value must warn and keep building.
        return job, origin, code, output, page_exists

    with ThreadPoolExecutor(max_workers=4) as pool:
        for (name, params, front, expected), origin, code, output, page_exists in pool.map(run, jobs):
            label = (params or front).replace("\n", " ")
            if expected is None:
                require(code == 0, f"accepted shape failed to build ({label}): {output[-400:]}", errors)
                if "scroll_spy" in label:
                    require(not theme_warnings(output),
                            f"scroll_spy compatibility input emitted a warning: {output[-400:]}", errors)
                if "map:\n  enable: true" in params:
                    # A complete map configuration, placeholders included, is silent.
                    require("params.map" not in output,
                            f"a complete params.map warned ({label}): {output[-400:]}", errors)
                continue
            if name.startswith("invalid-"):
                require(code == 0,
                        f"invalid value stopped the build instead of warning ({label}): {output[-400:]}", errors)
                require(expected in output,
                        f"invalid value {label!r} did not warn with {expected!r}: {output[-400:]}", errors)
                require(page_exists,
                        f"invalid value {label!r} emitted no safe page output", errors)
                continue
    return errors


def check_blog_index_enum(hugo: str) -> list[str]:
    """A value outside `list | cards | table` warns and names the allowed set.

    `blog/list.html` is the only reader of the key, and the shared one-page
    fixture above has no blog section, so this case brings its own."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-params-blog-index-") as temp:
        source = Path(temp)
        (source / "content/blog").mkdir(parents=True)
        (source / "hugo.yaml").write_text(site_config("ui:\n  blog_index: grid"), encoding="utf-8")
        (source / "content/blog/_index.md").write_text(
            "---\ntitle: Blog\ntype: blog\ncascade:\n  type: blog\n---\n", encoding="utf-8")
        (source / "content/blog/post.md").write_text(
            "---\ntitle: Post\ndate: 2026-08-19\n---\n\nBody.\n", encoding="utf-8")
        command = [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                   "--destination", str(source / "public"), "--logLevel", "warn"]
        result = run_hugo_process(command, capture_output=True, text=True, check=False)
        output = result.stdout + result.stderr
        require(result.returncode == 0,
                f"a form outside the enum stopped the build instead of warning: {output[-400:]}", errors)
        require("invalid params.ui.blog_index" in output and "list | cards | table" in output
                and "list" in output,
                f"the blog index warning does not name the allowed forms and the fallback: {output[-400:]}", errors)
    return errors


def check_blog_numeric_params(hugo: str) -> list[str]:
    """The blog pagination size and card columns are whole numbers: a bad
    value warns and falls back instead of stopping `.Paginate` or handing
    `repeat()` a fraction, and the shared one-page fixture has no blog
    section, so this case brings its own."""
    errors: list[str] = []
    cases = (
        ("size-string", "ui:\n  blog_index_size: nope",
         'params.ui.blog_index_size "nope" is not a whole number'),
        ("size-zero", "ui:\n  blog_index_size: 0", "params.ui.blog_index_size must be at least 1"),
        ("columns-fraction", "ui:\n  blog_index: cards\n  blog_index_columns: 2.5",
         'params.ui.blog_index_columns "2.5" is not a whole number'),
    )
    for name, params, expected in cases:
        with tempfile.TemporaryDirectory(prefix=f"oink-params-blog-{name}-") as temp:
            source = Path(temp)
            (source / "content/blog").mkdir(parents=True)
            (source / "hugo.yaml").write_text(site_config(params), encoding="utf-8")
            (source / "content/blog/_index.md").write_text(
                "---\ntitle: Blog\ntype: blog\ncascade:\n  type: blog\n---\n", encoding="utf-8")
            (source / "content/blog/post.md").write_text(
                "---\ntitle: Post\ndate: 2026-08-19\n---\n\nBody.\n", encoding="utf-8")
            command = [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                       "--destination", str(source / "public"), "--logLevel", "warn"]
            result = run_hugo_process(command, capture_output=True, text=True, check=False)
            output = result.stdout + result.stderr
            require(result.returncode == 0,
                    f"blog case {name} stopped the build instead of warning: {output[-400:]}", errors)
            require(expected in output,
                    f"blog case {name} did not warn with {expected!r}: {output[-400:]}", errors)
            require((source / "public/blog/index.html").is_file(),
                    f"blog case {name} emitted no safe index output", errors)

    # A leading zero must read as decimal, not octal: the int validator casts
    # through float (base 10), where Hugo's string-to-int cast uses base 0 and
    # would turn "010" into 8.
    with tempfile.TemporaryDirectory(prefix="oink-params-blog-octal-") as temp:
        source = Path(temp)
        (source / "content/blog").mkdir(parents=True)
        (source / "hugo.yaml").write_text(site_config("ui:\n  blog_index: cards\n  blog_index_columns: '010'"), encoding="utf-8")
        (source / "content/blog/_index.md").write_text(
            "---\ntitle: Blog\ntype: blog\ncascade:\n  type: blog\n---\n", encoding="utf-8")
        (source / "content/blog/post.md").write_text(
            "---\ntitle: Post\ndate: 2026-08-19\n---\n\nBody.\n", encoding="utf-8")
        command = [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                   "--destination", str(source / "public"), "--logLevel", "warn"]
        result = run_hugo_process(command, capture_output=True, text=True, check=False)
        require(result.returncode == 0,
                f"a leading-zero column count did not build cleanly: {(result.stdout + result.stderr)[-400:]}", errors)
        index = source / "public/blog/index.html"
        if index.is_file():
            html = index.read_text(encoding="utf-8")
            require("--td-card-columns: 10" in html and "--td-card-columns: 8" not in html,
                    "a leading-zero column count was read as octal instead of decimal", errors)
    return errors


def check_print_params(hugo: str) -> list[str]:
    """`print.toc` and `print.section_break_wordcount` only run inside the
    print output, so this case builds a section that renders one."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oink-params-print-") as temp:
        source = Path(temp)
        (source / "content/docs").mkdir(parents=True)
        config = site_config("print:\n  toc: nope\n  section_break_wordcount: lots")
        config += "outputs:\n  section: [HTML, print]\n"
        (source / "hugo.yaml").write_text(config, encoding="utf-8")
        (source / "content/docs/_index.md").write_text("---\ntitle: Docs\n---\n\nSection.\n", encoding="utf-8")
        (source / "content/docs/page.md").write_text("---\ntitle: Page\n---\n\nBody.\n", encoding="utf-8")
        command = [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                   "--destination", str(source / "public"), "--logLevel", "warn"]
        result = run_hugo_process(command, capture_output=True, text=True, check=False)
        output = result.stdout + result.stderr
        require(result.returncode == 0,
                f"invalid print params stopped the build instead of warning: {output[-400:]}", errors)
        require("params.print.toc must be true or false" in output,
                f"print.toc did not warn as a boolean: {output[-400:]}", errors)
        require('params.print.section_break_wordcount "lots" is not a whole number' in output,
                f"section_break_wordcount did not warn as a whole number: {output[-400:]}", errors)
    return errors


def check_diagram_endpoints(hugo: str) -> list[str]:
    """Invalid integrations warn, retain source, and publish no runtime."""
    errors: list[str] = []
    cases = (
        ("missing", "", "requires an explicit", False),
        ("script", "javascript:alert(1)//", "unsupported", False),
        ("type", "[https://example.org/]", "must be a string", False),
        ("protocol-relative", "//example.org/", "protocol-relative", False),
        ("mixed-slashes", r"'/\example.org/render/'", "must not contain backslashes", False),
        ("backslashes", r"'\\example.org/render/'", "must not contain backslashes", False),
        ("no-host", "https:///render/", "requires a host", False),
        ("fragment", "'#render'", "requires an image path", False),
        ("https", "https://example.org/render/", "", True),
        ("local", "/render/", "", True),
    )
    with tempfile.TemporaryDirectory(prefix="oink-diagram-endpoints-") as temp:
        source = Path(temp)
        (source / "content/docs").mkdir(parents=True)
        (source / "content/docs/page.md").write_text(
            '---\ntitle: Diagrams\n---\n\n```plantuml\nAlice -> Bob: Hello\n```\n\n'
            '![Diagram](/diagram.drawio.svg)\n', encoding="utf-8")
        command = [hugo, "--source", str(source), "--themesDir", str(ROOT.parent),
                   "--destination", str(source / "public"), "--logLevel", "warn"]
        for name, value, warning, enabled in cases:
            params = "plantuml:\n  enable: true\ndrawio:\n  enable: true"
            if value:
                params = (f"plantuml:\n  enable: true\n  svg_image_url: {value}\n"
                          f"drawio:\n  enable: true\n  drawio_server: {value}")
            (source / "hugo.yaml").write_text(site_config(params), encoding="utf-8")
            result = run_hugo_process(command,
                                      capture_output=True, text=True, check=False)
            log = result.stdout + result.stderr
            require(result.returncode == 0, f"diagram {name} failed ordinary build: {log[-600:]}", errors)
            page = source / "public/docs/page/index.html"
            html = page.read_text() if page.exists() else ""
            require('language-plantuml' in html, f"diagram {name} lost PlantUML source", errors)
            for marker in ("js/chunks/plantuml-", "js/chunks/drawio", 'id="td-drawio-config"'):
                expected = enabled or (name == "missing" and marker == "js/chunks/plantuml-")
                require((marker in html) == expected,
                        f"diagram {name}: runtime marker {marker!r} enabled={enabled}", errors)
            if enabled:
                require(not theme_warnings(log), f"valid diagram {name} warned: {log[-600:]}", errors)
                chunks = list((source / "public/js/chunks").glob("plantuml-*.js"))
                require(any(value in path.read_text() for path in chunks),
                        f"diagram {name} did not receive the validated endpoint", errors)
            else:
                require(warning in log and "params.drawio" in log,
                        f"diagram {name} did not name invalid Draw.io endpoint: {log[-600:]}", errors)
                require(("params.plantuml" in log) == (name != "missing"),
                        f"diagram {name} did not distinguish local PlantUML from invalid endpoint: {log[-600:]}", errors)
    return errors


def check_no_errorf() -> list[str]:
    """Author input warns and falls back without aborting the build."""
    errors: list[str] = []
    pattern = re.compile(r"\berrorf\s+\"")
    for root in (ROOT / "layouts", ROOT / "assets" / "json"):
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix not in {".html", ".json", ".md", ".xml", ".txt"}:
                continue
            hits = len(pattern.findall(path.read_text(encoding="utf-8", errors="ignore")))
            if hits:
                relative = path.relative_to(ROOT).as_posix()
                require(False, f"{relative} calls errorf {hits}x; warn and fall back instead", errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hugo", default="hugo")
    parser.add_argument("--source-only", action="store_true", help="skip the invalid-value build matrix")
    args = parser.parse_args()

    site, page, param_reads = scan_read_points()
    errors = (
        check_no_errorf()
        + check_shapes(site, page)
        + check_page_parity(site, page, param_reads)
        + check_compatibility_noops(site, page)
        + check_documented_defaults()
        + check_schema_contract()
    )
    if not args.source_only:
        errors += (check_builds(args.hugo) + check_blog_index_enum(args.hugo)
                   + check_blog_numeric_params(args.hugo) + check_print_params(args.hugo)
                   + check_diagram_endpoints(args.hugo))

    if errors:
        print("Parameter contract check failed:")
        for error in errors:
            print(f"  {error}")
        return 1
    print(f"Parameter contract check passed ({len(site)} site keys, {len(page)} front matter keys)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
