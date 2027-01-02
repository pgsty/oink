# Changelog

OINK follows [Semantic Versioning](https://semver.org/) with documented
exceptions. A minor release may retire a public interface, so existing
sites keep the `github.com/pgsty/oink` module path instead of moving to a
`/v2` path. Version 1.6.0 retired several in this way, and 1.8.0 replaces
the `social` shortcode of 1.7.0 with a callout. Patch releases normally contain
only fixes. Version 1.9.1 is an exception.

## Unreleased

## [1.10.0] — 2027-01-02

### Added

- **Article footer hook.** A site can add HTML after the body on Docs and
  Book articles, sections and home pages, and on Blog posts, with
  `layouts/_partials/hooks/content-end.html`. It receives the current page
  and runs before the child list and page end. Sites that copied an article
  template can move their addition into the hook.
- **Image navigation.** With `image_zoom` enabled, use the previous and next
  buttons or arrow keys to browse each Gallery separately and the other
  images in article order. Eligible images in card bodies join the sequence.
  Cover images set with `card image=` stay out. The controls stay in
  place as images change and long captions scroll. Closing returns focus to
  the opening image. Single images keep the simple preview. A site that
  overrides `scripts.html` must add `js/image-navigation.js` ahead of
  `js/image-zoom.js` and `js/expo.js` in their chunks. Without it, neither
  viewer opens.
- **`llms.txt` discovery.** A site that publishes `llms.txt` names it in the
  `<head>` of every reading page with `rel="describedby"`, one index per
  language, version and role. Print, `404.html`, roles with `index: false`, and
  any language, version or role without content omit the link. Remove an
  equivalent link from `hooks/head-end.html`. A site that overrides `head.html`
  has to add the link to its own copy. When rendering segments, include
  the home's LLMS output in the preview or check the assembled directory.

### Changed

- **Expo keyboard navigation.** Unmodified arrow keys still step through
  fitted images. Expo and Image Zoom leave Shift+Arrow to the browser.
- **Local browser assets.** Refresh Mermaid to 13.0.0 with the local ELK and
  math plugins, Markmap to 1.3.0, KaTeX to 0.19.8, ReDoc to 3.5.0,
  DocSearch to 5.3.0 and Viz.js to 3.32.0. Update the four Fontsource
  packages to 6.0.x and the theme's Bootstrap CSS to 5.3.9. Mermaid uses
  `dagre` with `classic` and `classic-dark` by default. For the Neo style,
  change `look: neo` to `theme: neo`. For colors, replace `themeCSS` with
  `themeVariables`. Check custom selectors against the new SVG markup.
  No new build step is required.
- **Mermaid themes and labels.** In Mermaid 13, `theme: default` selects a new
  palette with thicker, shadowed outlines. Change an explicit `default` to
  `classic` to keep the previous look, in site configuration and in diagrams.
  Labels now show `fa:` icons and tags such as `<span>`, `<img>` and `<ul>`
  as literal text. `<b>`, `<i>` and `<br>` still work.

### Fixed

- **Image captions.** Zoom no longer uses a social post's author or a
  table's title as an embedded image's caption. A space separates the
  caption from the photo credit in plain text.
- **Documentation at the site root.** The setup guide now keeps Home
  renderable so Hugo can publish `llms.txt` and `navigation.json`. It
  covers mounting `content/docs` at the root and retaining existing URLs.
  The theme's index selection rules are unchanged.
- **Links in page descriptions.** Page leads, section lists and cards, author
  profiles and Print render a `description` as Markdown. Its `#part` and
  `peer.md` now resolve from the page that owns it. They previously resolved
  from the site home. Links to pages prefer HTML, then Print, even when
  Markdown comes first in `outputs`. Explicit export URLs stay intact.
  A missing target names its source file. A page with neither HTML nor Print
  reports `#part` as missing and keeps its text. A description that compensated
  with a path relative to the home should use a root path such as
  `/docs/setup/`. Relative images can now resolve in the owning page bundle.
  With `params.links.missing: error`, a link-only page's `#part` can fail
  the build when a list renders its description.
- **Favicon names.** A file such as `static/favicon-08x08.png` no longer stops
  the build, and `favicon-010x010.png` no longer links `favicon-8x8.png` twice.
  Sizes other than plain numbers from 1 to 99999 are ignored. A site that
  overrides `favicons.html` should correct its own copy.
- **Local search on Hugo 0.173.1.** Concurrent renders can reuse the site's
  built-in index, reducing repeated assembly. Memory pressure can still
  force a rebuild. Watched builds pick up edits to page text and
  search keywords. The index format and custom index assets are unchanged.
  This does not prevent Hugo's own cache deadlock. With too little memory, a
  build on Hugo 0.173.1 can still stall or stop with a `deadlock` error. OINK
  1.9.2 is affected too, and 1.10.0 can trigger it more often. Hugo 0.174.0
  fixes it.
- **Multi-version sites on Hugo 0.173.** Collect project content paths once
  across overlapping mounts. Each site resolves a shared path once when
  checking for published pages, including pages with `build.list: never`.
- **Mermaid on slow connections.** Allow 20 seconds for the larger local
  script to load, up from 15. A timeout still restores the diagram source
  and allows other engines to render.
- **Mobile Algolia search.** Keep the localized search button clear of the
  drawer's close button. The search dialog appears above the drawer, keeps
  keyboard focus and closes first on Escape.
- **Reading shell.** Keep the mobile drawer and current heading usable when
  the browser's size or visibility observers are unavailable.

## [1.9.2] — 2026-12-26

### Fixed

- **Hugo 0.173 compatibility.** Repository actions and static directory links
  build without access to Hugo's private file metadata or filesystems. Alias
  links respect deployment subpaths, multihost language trees and disabled
  redirects. Strict link checks still collect multiple errors in one build.
- **Role and version routing.** Preserve default role and edition directories
  in search indexes, navigation and copied version links. Include locally
  mounted pages with `build.list: never` in the role boundary audit. Retain
  the existing Hugo 0.172.1 path and mount handling.
- **Large sections.** Skip empty child lists for regular pages so that
  traversing a long reading order keeps navigation and search results cached.

## [1.9.1] — 2026-12-12

**Upgrade note.** This patch includes new features and changes two defaults.
To keep language suggestions and native version notices on the same pages
as in 1.9.0, merge these keys into the site's existing configuration.

```yaml
params:
  ui:
    language_suggest: true
    version_banner: all
```

Sites using Landing cards should move any essential `link_label` text into the
title or description. Review custom notices and script hashes before deploying.

### Added

- **Unified top utility ribbons (`announcement`, `language_suggest`, `version_banner`).**
  All nine `baseof*.html` layouts place full-width notices (`.td-ribbons` /
  `.td-ribbon`, `assets/css/td/ribbons.css`) directly above the site navbar.
  Every ribbon inherits the active preset's surface, hairline,
  and accent tokens across all six presets (`paper`, `slate`, `github`, `ink`,
  `news`, `terminal`) in light and dark modes, clears the fixed desktop sidebar,
  keeps hero artwork unobstructed, hides in Zen mode and Duo View panes, and
  stays out of dedicated Print, Markdown, LLMS and RSS outputs. Fixed rail
  controls and open mobile menus follow the visible stack as it scrolls or shrinks.
  On the homepage, **J** skips to the second section and **K** returns to the
  top of the page, including any visible ribbons.
- **Top announcement bar (`params.ui.announcement` / page `announcement`).**
  Defaults to `false`. Accepts an inline Markdown string or a map
  `{ id, text, dismissible, tone: neutral|accent|warning, icon }`, supports
  per-language localization and page/cascade overrides. Text supports emphasis,
  code (including examples such as `List<T>`) and Markdown links. Unsupported
  markup warns and displays literally.
  The synchronous script checks `td-announcement:<id>` before the notice text
  is parsed. All 32 locales supply `ui_announcement_label` and `ui_announcement_close`.
- **Explicit version-banner policy (`params.ui.version_banner` / page `version_banner`).**
  Defaults to `false`. Accepts `false`, `archived` (only pages marked
  `version_status: archived`), `all` (or `true`, archived and non-default
  editions). Legacy standalone `params.archived_version: true` remains
  supported unless a page sets `version_banner: false`.

### Changed

- Optional first-party JavaScript chunks load with `defer` in document order. The action registry and core APIs are available to `hooks/body-end.html` as soon as the hook runs.
- HTML preloads the active Paper or Slate UI font with stock technical typography. Built-in Landing pages can preload the visible local Hero image for the reader’s color mode and viewport. Print omits both hints. The published Font Awesome faces use `font-display: swap`.
- Print resolves relative links and namespaces local IDs in linear passes over complete HTML tokens. Nested Book aggregates link omitted chapters to their published reader pages. Navigation caches reuse site and section data across pages in the same edition and space.

- **Inline language suggestions.** The language name links directly to the
  translation within a single sentence in the reader's preferred language.
  Put `{{ .Language }}` once in each custom `language_suggest_message` and
  `language_suggest_action`. The first places the link and the second names
  it for screen readers. A missing or repeated placeholder warns and falls
  back to the language name for that string.
- **Opt-in language and version notices.** To keep the v1.9.0 behavior, set
  `language_suggest: true` and `version_banner: all` under `params.ui`. Both
  now default to `false`. With `language_suggest: home`, the suggestion appears
  only on the homepage and language choices on interior pages still record
  the reader's preference. Front matter `language_suggest: true | false`
  overrides the site setting.
- **Compact, whole-card Landing `cards`.** `layouts/_partials/landing/sections/cards.html`
  and `assets/css/td/landing.css` now arrange each card in two compact bands: a
  header row pairing the optional icon/media badge with the title block
  (`h3` title above an optional `meta` subtitle), followed by an optional
  description row below. Cards with `url` (or `href`) stretch their heading link
  across the whole card while keeping inline links in the description
  independently clickable, and omit the redundant bottom action link
  (`link_label` / arrow row); unlinked cards stay static without hover lift.

### Fixed

- **Markmap keyboard notes.** Pressing Enter or Space while the page scrolls
  to a focused note button now keeps the note open. Escape returns focus to
  the button.
- **Chapter links.** On `/chapter/lesson/`, `../` leads to `/chapter/` in HTML,
  Print and Markdown. Explicit source links such as `../_index.md` still
  resolve from the source file.
- **Footnote exports.** A long word in a footnote no longer causes a file
  lookup that can stop Markdown and LLMS exports. Links inside the footnote
  still resolve.
- **Landing link names.** Blank titles no longer produce empty card headings.
  Cards and icon-only actions use the item's text or destination when their
  usual label is blank.
- **Site upgrade checks.** When Hugo publishes the default edition in a
  subdirectory, `--check-appearance` checks that edition's localized entry
  pages even if the site root only redirects there.

## [1.9.0] — 2026-12-05

Sites can publish multiple editions and audience spaces in one Hugo build.
Readers can search within an edition, compare versions or translations side by
side, and share a link to the version they are reading.

### Added

- **Language suggestions.** Multilingual HTML pages can offer an existing
  translation in the reader’s preferred language. An explicit choice or a
  dismissal for one target language lasts up to 365 days on the same origin.
  Set `params.ui.language_suggest: false` or the page key
  `language_suggest: false` to disable it.
- **Share a version-specific address.** `params.ui.version_link: true` enables
  `copy_version_link` on versioned pages. A page can override `version_link`.
  Mark shared sections `version_shared: true` to keep their ordinary address.
  Configure the host's version-prefix routes before enabling the action.

- **Version-aware SEO indexing, `hreflang="x-default"`, and Schema.org JSON-LD.**
  `seo/state.html` unifies indexing decisions across `<meta name="robots">`,
  `<link rel="canonical">`, `hreflang`, and `sitemap.xml`:
  - Native non-default versions consolidate `<link rel="canonical">` to the
    same-role, same-language, same-origin indexable HTML counterpart in
    `role.defaultVersion` (falling back to the newest intermediate indexable
    version when the default counterpart is absent or ineligible, or keeping
    its own URL when no newer eligible counterpart exists), and
    omit non-self-canonical pages from `sitemap.xml` and `hreflang`.
  - `params.ui.noindex` (and front matter / `cascade` `noindex`) emits
    `noindex, follow` in production HTML, preserves self-canonical URLs, and
    excludes pages from `sitemap.xml` and `hreflang` while keeping reader
    language switchers intact (`noindex: false` opts a child page back in).
  - Pages with two or more indexable, self-canonical HTML translations emit
    `hreflang="x-default"` in both `<head>` and `sitemap.xml`, preferring the
    role's default language (including `/en/…` under
    `defaultContentLanguageInSubdir: true`) or the first available translation
    in Hugo language order. Each XML alternate must have its own sitemap row.
    Sites with Markdown and no interactive HTML can advertise the Markdown URL.
    Sitemap discovery uses the published role, version and language maps and
    respects custom filenames, disabled maps and language-specific hosts.
  - Non-production sitemaps are empty. Older-home redirects and Print emit
    `noindex, nofollow`. Print points to its edition’s interactive HTML when
    available, or to itself. Blog archive page 1 follows the edition canonical
    policy. Later pages keep their own URL and omit hreflang. Open Graph and
    JSON-LD identify the actual page even on paginated archives.
  - HTML, social cards and JSON-LD share the first nonblank description from
    explicit plain text, a summary with markup removed, or the site description.
    Author bylines accept names, objects with a string `name`, and lists mixing
    the two. Invalid entries produce a warning and the other authors still render.
  - `layouts/_partials/schema.html` replaces legacy `itemscope`/`itemprop`
    microdata with a single `<script type="application/ld+json">` `@graph`
    (`WebSite`, `TechArticle`, `BlogPosting`, `ProfilePage`, `CollectionPage`,
    `WebPage`, and multi-item `BreadcrumbList`) on interactive HTML pages only.

- **Repository links and commit provenance.** Set `params.repo` to the content
  repository URL. OINK recognizes GitHub, GitLab (including JiHuLab), Gitea,
  Forgejo (Codeberg), Gitee and GitCode. Self-hosted instances can specify
  `platform` in the map form. Existing Docsy `github_*` settings keep GitHub
  routes, including on enterprise hosts.
  - Page actions, the navbar, and the Command Palette use the resolved page
    settings. A page or cascade can hide the repository links with `repo: false`.
    A separate product issue action requires an explicit product repository.
  - Local Git commit links identify the site's content repository, including
    on pages whose edit links point upstream. Unattributed commits show the
    last-modified date alone.
  - Custom routes can override or disable individual actions. URLs are checked
    before rendering. Placeholders are expanded once and escaped for their
    position in the URL.

- **QR codes in the share bar.** Add `qr` to `params.ui.share` or a page's
  `share` list to let readers scan its permalink with a camera or a QR app.
  Hugo generates the image locally. Click the address beneath the code to copy
  it. With JavaScript disabled, the address stays selectable and the code can
  still be scanned.

- **Native Hugo roles (audience spaces) and version Duo View.** Build public and
  internal manuals as Hugo roles in one project without forcing every role to
  share the project's full language and version matrix:
  - Additional roles derive their available versions, languages and entry
    pages from published content. The default role retains its configured
    sites, including home pages built entirely from Landing data. Empty
    matrix sites drop out of language and version menus, `hreflang`, and local
    search, and redirect their HTML homes (including bare `/<role>/` roots under
    `defaultContentLanguageInSubdir`) to the role's entry page.
  - `params.ui.roles.<role>` configures localized `label`, Font Awesome `icon`,
    `listed` (whether public role switchers list the space), and `index`
    (`noindex, nofollow` plus an empty `<urlset>` in `sitemap.xml`).
    `params.ui.role_menu` overrides the localized **Space** menu title.
  - A role switcher (in `role → language → version` order across the navbar,
    compact subnav, mobile drawer, footer dock, and Command Palette
    `switch_role`) resolves exact peers, default-version/translation peers, and
    entry fallbacks. Its compass opens the Space menu on hover, focus, or tap.
    The menu names the current space and uses each role's configured icon.
  - Cross-role links resolve explicit role names and search sparse editions
    and languages in the same order as the Space switcher. Cross-origin choices
    retain the target origin. Listed-to-unlisted links warn once per source and
    authored URL.
  - Menu entries (`params.roles`), Command Palette commands, page context links,
    and `params.versions` entries accept a `roles` allowlist evaluated before
    URL resolution. Malformed allowlists skip the item. Even with the home output
    disabled, prefixed roles confine their search indexes under
    `/<role>/`. Unlisted roles keep separate browsing histories, including
    when the default role occupies the site root. The Google search script
    at `js/chunks/google-search.js` is static.
  - With `params.ui.compare: true`, **Duo View** adds version comparison (`V`
    and `compare_versions`) alongside translation comparison (`B` and
    `compare_translations`) within the same role, using transitive
    `(version, language)` counterpart discovery, linked language and version
    menus in the right pane header, independent `language`/`version` preferences,
    and in-place `B`↔`V` axis switching. The open picker meets the pane
    divider, marks the current choice with a check, and follows the host
    preset and color mode. Keyboard users can find a choice by name or
    language tag. Each language name carries its own language and direction.

- **Native Hugo versions.** Build versioned manuals and translations together.
  Logical page links, Markdown exports, language and version menus, and search
  follow the reader's version. A native version can redirect its home to its
  manual and mark archived pages through cascade. Separately hosted archives
  remain available in the same menu, and a long version list scrolls.
  A link into a configured same-host archive keeps its address even when
  the current manual contains a page with the same content path.
  On every site, internal links resolve through aliases, relative URLs and
  published outputs such as `/_print/docs/` and `/docs/install/index.md`.
  Links to generated `llms.txt`, `navigation.json` and RSS feeds open the copy
  published by the selected edition. Search, backlinks, blog and release
  lists, and document exports use the edition’s own pages when Hugo lends
  content through `sites.complements`.
  A retired section in the default edition displays a page-level archive
  notice. Multiline reference definitions and list-item code fences retain
  their meaning in Markdown exports. Links with backticks in their labels or
  titles resolve to the same documents as in HTML. Single-version menus apply
  the deployment path once, and relative links in components stay page-relative.
  Missing source links report their content file under `params.links.missing`
  (`warn`, `error` or `ignore`).

- **Highlighted `capabilities` code visuals.** A `visual.type: code` panel now
  accepts `code` and `lang` just like `code-plate`, highlighted with Chroma at
  build time, while `lines` keeps its per-line prefix colors for terminal
  output. Missing or conflicting inputs, or a blank or non-string `code` value,
  warn and omit the visual without dropping the item. Print renders the source
  as plain text, and custom shells that load `chrome` plus `landing` receive
  the dark Chroma syntax palette.

### Changed

- **Parallel local-search builds.** The ordinary HTML shell prepares listed
  pages' records on their render workers. One worker assembles the stock
  index in its own site. A keyed `templates.Defer` inserts the dialog. Cached
  or deferred consumer calls, custom index assets, Hugo server and HTML build
  statistics use synchronous assembly.
  The fallback reuses normal HTML content and switches to an independent
  HTML markup scope when another output is active. Search entries preserve
  block spacing and UTF-8 offsets. The stock writer counts serialized bytes,
  keeps metadata and body separately, and writes each JSON array in page
  order. Above 2 MiB, nonempty ref/body pairs go into the page-text resource.

- **Keyboard navigation.** `C` switches to the next space or opens command
  mode on a single-space site. `V` compares versions when a counterpart is
  available and otherwise cycles the version menu. A literal backslash opens
  commands, including when typed with Option on a macOS keyboard.

- **Stylesheets by layout and reader action.** Landing and Expo have separate
  stylesheets. A site offering the six presets loads the palette stylesheet.
  Duo View fetches its dialog styles on open, preserving their cascade
  position before project overrides. Visiting more layouts can add files to
  a session. Custom shells retain the named `chrome`, `landing`, `search` and
  `compare` bundles. Call `partial "head-css.html" .` per page in a custom head.

- Per-page Markdown and section `llms-full.txt` reuse the rendered document
  within the same site, language, version and role.

- Mermaid, local PlantUML, Markmap, Draw.io and map zoom place their article
  controls at the top right (top left in RTL). Hover or keyboard focus reveals them.
  Touch and forced-colors modes show them at rest. The Mermaid and PlantUML
  viewer has labelled Diagram and Source views. A successful drawing leaves
  the article clear of the source row. Failed rendering or an unavailable
  viewer keeps source accessible in place. The buttons leave static diagrams
  fully visible, and editable images keep their original links.

### Fixed

- Root-relative links from a translation can reach articles, aliases and
  document outputs published only in the default language at that address.
  Strict link checking accepts these links and keeps their query or fragment.
- Share QR images publish in their own space. Opening the Command Palette or
  browsing history dismisses the code. Tapping either Duo View article closes
  the language and version menus.
- Production sitemap indexes and robots directives advertise only maps with
  eligible entries. An edition whose pages all consolidate to a newer
  canonical URL keeps its empty sitemap file.
- A space with one edition resolves configured links and versioned exports
  against the project’s full matrix. Reader navigation uses an available
  HTML home. Sections without a published URL keep separate chapter pagers.
  An edition that omits its taxonomy pages keeps term labels and author names
  readable without empty links.
- Multiple whole-book figure indexes can collect the same targets without
  recursively rendering each other. Section LLMS bundles include the Markdown
  body of nested Landing pages.
- Custom blog layouts control their own pagination. Open Graph accepts a
  single audio or video URL as well as a list. ReDoc preserves query strings
  and fragments on site-relative specification URLs.
- Legacy `compare/targets.html` translations retain their current version,
  **B** shortcut and palette action. Switching axes from the right iframe
  keeps keyboard focus in the reader.
- An Expo home loads its gallery styles. Blog homes retain the home navbar.
  The legacy Hugo `_internal` Open Graph, Twitter and Schema template names
  forward to their metadata partials.
- A version-menu entry for the current manual preserves local and translated
  links. A missing menu translation on a single-version site falls back to
  the language home. Extensionless static files resolve under a deployment
  prefix. A host-owned file path keeps its root when absent from static mounts.
- Menu destinations are cached per site. Fast search builds retain the
  assembled index per role, version and language. Relative URL builds and
  Hugo server use synchronous rendering. Indexing download steps and math
  uses the HTML markup scope even when another output is active.
- Descriptions decode HTML entities once. The Docsy repository aliases accept
  `github_branch: HEAD`, `github_subdir: .` and a product URL with a fragment.
  A narrower preset menu preserves choices offered by other languages.

- Explicit audience-space links open the article published at the requested
  address, including under a deployment subpath. Static directory indexes and
  enabled Hugo aliases satisfy body links in strict builds. Markdown and
  LLMS exports resolve source filenames with nested parentheses to their slugs.
- A local-search index requested by a Print layout reads HTML field anchors
  while the page and its enclosing section continue to render as Print.
- Landing pages and sections recognize the layout name regardless of case
  in structured data, the compact navbar and local search. A non-home Landing
  page of type `docs` honors `landing_search: false`.

- Language and version menus return to the corresponding home when a peer
  publishes only Markdown or uses `build.render: link`. Only published HTML
  translations appear in hreflang and source-language notices. A missing HTML
  home is omitted from the fallback options. Per-site XML sitemaps preserve
  Hugo’s page metadata and publish alternate links to indexable HTML peers.
  Reader search indexes published HTML, and agent indexes skip unwritten Markdown. Long language
  menus scroll in the navbar and footer, and the version menu label follows
  the page language.
- Native editions share logical navigation IDs and honor explicit section
  order. Navigation indexes keep the children of unpublished groups. Section
  Markdown and content links skip pages configured with `build.render: link`
  or `never`. Archive notices stay visible when the default edition has no
  HTML destination.
  External archive page links retain the language and role directories.
- Links written with a translated slug resolve in the selected edition and
  deployment path, including across language-specific hosts. HTML and
  Markdown retain the published page, Print or Markdown address.
- ECharts loads its engine on pages with an `#echarts` heading anchor.
- The Mermaid and local PlantUML viewer preserves the width and reading position
  of the theme's article column, including in Expo and synchronized Duo View.
  **Copy source** shows the latest result for the open diagram and keeps the
  button wide enough through retries. Feedback resets after 1.5 seconds or
  when the viewer closes.
- Static sidebar group labels now sit between their parent row and the links
  they introduce. They use the navigation type size at medium weight, and a
  font-relative gap above the label marks each group. The sidebar rail
  breaks at the label, so each group keeps its own length of rail. This
  replaces the horizontal rule.
- Invalid site and page `keyboard_nav` values (including explicit `null` page
  overrides) now warn once and fall back to enabled across the keyboard
  runtime, shortcut hints, and browsing history. An invalid `dark_mode.enable`
  warns and inherits the validated `show_menu` value instead of aborting the
  build.
- Core and action scripts run synchronously ahead of `hooks/body-end.html` even
  when a site overrides `script-resource.html` to defer optional chunks.
  Single-key shortcuts yield to text fields inside open shadow roots, the
  comparison reader's close shortcut continues to work when focus is on a radio
  button or range slider, and site-owned bundles can load `keyboard-nav.js` or
  `command-palette.js` independently with the same input guards.
- EPUB and PDF publication tools resolve deployment prefixes containing spaces
  or Unicode text, reject unsupported `BookManifest` schema versions in both
  packagers and artifact checkers, and report invalid page records or missing
  base-URL hosts. EPUB preserves literal percent escapes in local filenames
  when embedding media.
- `bin/migrations/oink06.py` restricts `--paths` selections to `contentDir` or
  Hugo-verified project content mounts and per-language content directories
  (across both root config files and `config/_default/` directories, with theme
  imports disabled), deduplicates overlapping selections, and accepts symlinked
  site paths. Multi-site `report --sites` runs exit with status `2` when two
  distinct sites share the same directory name instead of overwriting an
  earlier entry. The migration CLI also runs on Python 3.11, preserving
  escaped table separators in its Markdown reports.
- Gallery and FileTree list migration converts only the marked list—including a
  child list separated from its parent by a blank line or preceded by a sibling
  list with a different bullet—while leaving ambiguous blocks and indented code
  intact with a finding at the marker line. Literal `{.gallery}` and
  `{.filetree}` markers inside raw HTML blocks remain untouched, and quoted
  markers inside blockquotes are reported for manual migration.

## [1.8.0] — 2026-11-28

Paper looks as it did in 1.6.0 again. Its 1.7.0 refresh grows into a preset
of its own, News, beside a new GitHub preset, so a Style menu can offer six
looks in two rows over the three color modes. Ink and News
split along one line, the written page and the printed one, and Ink, News
and Terminal each get a dark mode of their own.

### Breaking changes

- **Social posts are `> [!SOCIAL]` callouts.** The `social` shortcode from
  1.7.0 is removed. A quoted post is now a blockquote: its title names the
  author with the handle as a code span, and a block attribute line under it
  carries `avatar`, `date`, `url` and `platform`. The source reads as a
  quotation on GitHub, in an editor preview or in Obsidian, the Markdown and
  LLMS outputs keep it as written, and footnotes, Image Zoom and the other
  hooks apply to the body. A card without `platform` shows no icon at any
  depth (the shortcode drew X on a top-level card), and nesting deeper than
  one quoted post no longer warns. The card's markup drops
  `.td-social__name` and `.td-social--nested`; a nested card is
  `.td-social .td-social`. A page that still calls the shortcode fails with
  `template for shortcode "social" not found`;
  `python3 bin/migrations/oink06.py migrate --site <dir> --only social --write`
  rewrites every call, including an opening tag wrapped over several lines,
  keeps the author plain text (no Markdown or autolinks, as the shortcode
  printed it) and writes `platform="x"` where the old default applied. It
  reports any call it cannot express, together with the card around it;
  `python3 bin/migrations/oink06.py check --site <dir>` lists whatever
  remains. `content/markdown-escape-inline.html`, used only by the
  shortcode, is gone.

### Added

- **News** (`preset: news`, experimental): the printed page, grown from
  1.7.0's Paper and Typora's Newsprint theme. Press black `#161616` on grey
  newsprint `#f0eee8` with one spot blue `#1f4f7a`, flat, with no radius or
  shadow. Text is a book serif with Song for Han; headlines are heavy Times
  New Roman over Songti's Black weight (bold Hei on Windows), and the
  wordmark is a Didot masthead where installed. The title sits over a
  double rule, the description becomes a deck (italic in Latin) and the
  date line an uppercase line between hairlines; each section opens under
  a thick-and-thin rule, the site header closes on a double rule,
  quotations are pull quotes between rules, tables are open between two
  ink hairlines, and the current navigation row takes a black rule and bold
  type. Prose links are underlined at text weight. Navigation, search,
  menus and lists are set in the text serif too, so the page reads as one
  sheet, and the interface loses its rounding. No font file ships. Dark
  News is a darkroom: silver type on `#0f0f0f`, links and accent in
  safelight orange `#f2804a`, and a faint orange glow in one corner of the
  window.
- **GitHub** (`preset: github`, experimental): Markdown as GitHub renders a
  README, light and dark. GitHub's system and code stacks, 16px/1.5 prose,
  semibold headings with h1/h2 hairlines, underlined links, the neutral code
  chip and grey blocks (a titled block is a file box), fully ruled zebra
  tables that shrink to their content, the GFM alert colors on callouts, a
  0.25em `hr`, the NavList bar on the current sidebar row and green primary
  buttons. Values come from github-markdown-css 5.9.0 and
  @primer/primitives 11.10.0 (both MIT). Three values move for contrast:
  the dark primary hover (`#268838`), the light selected-tab underline
  (`#bc4c00` instead of coral) and the dark focus ring, which keeps the link
  blue. Han emphasis keeps OINK's upright Kai.
- Both new presets come with their labels, `ui_preset_news` and
  `ui_preset_github`, in all 32 locales, and with giscus comment palettes
  in light and dark.
- `OINK Kai` gains a bold face that names only installed bold Kai (Kaiti SC
  Bold on Apple systems), so Kai headings and bold Han emphasis draw a real
  bold. A browser that finds no bold Kai moves bold text on to the next
  family, so every stack now names a second `local()`-only alias, `OINK Kai
  Synth`, the regular Kai alone, right after it: elsewhere the regular face
  still answers with a synthesized bold.
- The Style legend reads "Style (T)" and the Color legend "Color (Y)" when
  keyboard navigation is on; the hint hides when a reader turns single-key
  shortcuts off and on devices without hover.
- A Landing `capabilities` tile with `visual.type: components` may name a
  `preset`. When the Appearance menu offers that preset, the tile becomes a
  button that switches the style (`button[data-td-preset-select]` in a
  `role="group"` board) and follows the reader's choice; Print, Markdown and
  a preset the menu does not offer keep the static tile, and a name that is
  not a preset warns.

### Changed

- **Paper returns to its 1.6.0 look.** Canvas `#f7f6f3` and ink `#21201c`,
  IBM Plex Sans for headings as well as prose with the platform Hei for Han,
  link blue as the accent again (selected rows, the outline cursor and
  selections), semibold prose links, inline code at its usual weight, a
  hairline quote rule, and the 1.6.0 print, typeset-copy and comment
  palettes. Shared 1.7.0 typography stays: upright Kai for Han emphasis,
  keycaps, quieter list markers, tabular figures and untracked CJK
  headings. News grew out of 1.7.0's Paper; a site that wants 1.7.0's clay
  accent back on Paper sets `theme_color: '#9b4a28'` and
  `theme_color_dark: '#de8460'`, since `theme_color` still replaces the
  accent in every preset.
- The Appearance trigger shows the reader's color choice whenever the menu
  offers Color: a sun for Light, a moon for Dark and a half-filled circle
  for System, which stays while the system flips between modes. A menu that
  offers only Style shows a palette. The head script sets
  `data-td-color-mode` before paint so the icon never flashes. Style lays out
  three, five or six presets in three columns (the panel widens to 24rem),
  and the mode buttons are cards with the same gap, so six styles stand in
  the columns of the three modes; two or four presets keep two columns. On
  a phone's bottom sheet each of those buttons stacks its icon over its
  name, so the longest name fits at 320px. The
  menu lists presets in one order: Paper, Slate and GitHub over Ink, News
  and Terminal. The color group is labelled Color rather than Color mode;
  the Chinese catalogs keep 明暗, which already names it.
- **Ink is the written page.** Ink `#241a10` and vermilion `#a8321b` on
  warm paper `#f3ead7` that darkens toward the window's edges, replacing
  1.7.0's white page and crimson accent. Latin is Palatino everywhere
  (Palatino Linotype or Book Antiqua on Windows, URW Palladio or P052 on
  Linux): the navigation, search, menus and lists, the page title and the
  Landing hero upright, sections in its chancery italic, all headings at
  text weight with a faint ink bleed. Han takes Kai in headings and the
  interface and Fangsong in the text, through a new `local()`-only alias
  `OINK Fangsong`, or Song where they are missing. A section opens under a
  brush stroke that runs dry, `hr` is one tapered stroke and a quotation
  hangs from a fading vermilion stroke. Chinese `strong` takes vermilion
  emphasis dots instead of bold, Blog posts and Book chapters open on a
  vermilion initial, the current navigation row carries a vermilion dot,
  and prose links are underlined in vermilion. Table and callout labels
  lose their uppercase. Print and typeset copy set headings in Kai. Dark
  Ink is gold and silver writing on indigo-violet paper `#1b1730`: silver
  type, gold headings and accent `#dcb766`. Sites that chose `ink` in 1.7.0
  see a different page.
- `check-presets.py` checks text contrast at the extreme of a shaded
  canvas, which Ink and News name `--td-preset-canvas-edge`, as well as on
  the flat canvas, and ties that edge to the shade the stylesheet paints.
  It compares the pre-paint canvas map with every preset's stylesheet
  exactly and reads the preset names from the resolver.
- **Dark Terminal is a phosphor screen, used with restraint**: pale
  grey-green type `#c9d2cc` on `#050806`, phosphor green `#3dff7a` kept for
  headings (with a faint glow), links, the accent and a green cursor bar on
  the current navigation and search row, amber `#e5b45a` for heading marks,
  emphasis and quotation rules, faint scan lines, and a syntax palette that
  keeps its parts apart: keywords green, strings amber, numbers cyan, names
  pale, comments dim. Light Terminal is unchanged.
- Maintained consumer sites move to the six-style menu
  (`preset_menu: [paper, slate, github, ink, news, terminal]`) with the
  release that ships it; `update-consumers.py --check-appearance` expects six
  for a later tag and the four of v1.7.0 and older.
- The theme no longer declares a minimum Hugo version: `min_version` leaves
  `theme.toml` and `module.hugoVersion.min` leaves `hugo.yaml`. Hugo only
  warned on that setting; CI builds and checks with the current release.
- **Audio and video files play through one progress bar.** 1.7.0 painted the
  accent under Chromium's native timeline and hung a second strip below the
  player in Firefox and Safari, so a reader saw two bars. The media runtime
  now removes `controls` and draws the theme's own row: play, elapsed time,
  a single seek bar, duration, a speed button (1×, 1.25×, 1.5×, 2×, 0.75×),
  mute with a volume bar that unfolds on hover or focus (touch screens and
  narrow rows leave volume to the device), and for video a captions toggle,
  shown on as a tinted chip, and full screen with the row kept under the
  picture.
  The bar is one track in three colors, played time in the accent over
  buffered time in a deeper neutral over the unloaded rest, with played
  time at least 3:1 against both neutrals in every preset and mode. Each
  preset shapes it: a pill in Paper and Slate, GitHub's 8px bar,
  square-cut rules in Ink and News, and in Terminal a block cursor over a
  buffer tinted with its accent. Arrow keys seek 5 s, a narrow row gives the bar its own line,
  clicking a video toggles playback, and the row stays left to right on RTL
  pages. Eight `ui_media_*` labels join all 32 locales. Without JavaScript
  the native controls remain; `.td-media__progress` is gone.

### Fixed

- Dark Paper's framed tables show their header band again. The frame and
  the band both took `#1f1e1a` in dark mode, so the band the light page
  draws disappeared; the dark header now takes the tertiary ground,
  `#262420`.

## [1.7.0] — 2026-11-28

OINK 1.7.0 adds six content components, typeset rich-text copy, a sheet of 29
single-key shortcuts with local browsing history and an adjustable reading
width, and a typography pass that gives each visual preset its own Chinese
arrangement. Readers who used the 1.6.0 shortcuts should read the moved keys
under Changed; sites should note that typeset copy is on by default and that
Paper's accent changed.

### Added

- Six content components, each with a native or minimal form and a defined
  result in HTML, Print, Markdown/LLMS and RSS:
  - **Timeline**: a Markdown definition list followed by `{.timeline}` renders
    as an axis with a marker column. CSS only; requires Goldmark definition
    lists, which Hugo enables by default. A `{.timeline}` separated from its
    list by a blank line warns; the check skips code fences of any length.
  - **Update**: a heading marked `{.update date="2026-11-23" tags="A, B"}` is a
    changelog entry. The heading is unchanged (TOC, anchor, search, Print IDs);
    a metadata line with `<time>` and neutral tag chips follows it, and its
    items stay separated in plain-text copy, search, feeds and screen readers.
    An invalid date or tag warns and is dropped; an unquoted full date, which
    makes Goldmark leave the whole attribute block in the heading text, warns
    too.
  - **Video**: a block image whose destination is a video file renders a
    native player with `caption`, `num`, `poster`, `track`, `width`, `height`;
    `autoplay=true` makes a muted loop that `js/chunks/media.js` plays only
    while visible and never under reduced motion. YouTube, Bilibili and Vimeo
    URLs render link cards; platforms listed in the new `params.video_embeds`
    load a sandboxed player in place after a click, from IDs and start times
    the theme validated (a start time it cannot read warns and starts at 0).
    No platform request happens before the click.
  - **Audio**: a block image whose destination is an audio file renders a
    titled native player with `caption`, `id` and `preload`. The first six
    players preload metadata and later ones nothing; players written in the
    page are counted before players inside shortcode bodies. Local audio and
    video use the page accent to show elapsed playback time, and
    `js/chunks/media.js` keeps one audible player at a time.
  - **Social**: the `social` shortcode quotes a post (X by default; Bluesky,
    Mastodon, Threads, Weibo, Zhihu, Telegram, LinkedIn, or `none`, the
    default for a nested quote) entirely from the page, with a Markdown body
    that composes images, galleries and one nested quoted post. The quote
    makes no platform request; a reader's browser loads any remote avatar or
    attachment the author supplies. A static avatar missing from the
    project's `static/`, or one whose path climbs above the site root, warns
    with the suppressible ID `social:avatar-static`. Hugo's own `x` shortcode
    is untouched.
  - **Map**: a `map` fence renders a numbered place list with OpenStreetMap
    links in HTML, Print and RSS; Markdown and LLMS keep the source fence.
    With `params.map` set to `enable: true`, an HTTPS `tiles` template and the
    `attribution` its service requires, HTML adds an interactive map through
    vendored Leaflet 1.9.4. The theme names no tile service. Templates may use
    `{s}`, `{r}` and `{-y}` besides `{z}`, `{x}` and `{y}`, and only `{s}` may
    vary in the host; any other placeholder warns and the template is
    ignored. Optional `attribution_url` links the credit, `subdomains` (a
    quoted string) chooses the `{s}` values, `dark_tiles` serves dark mode,
    and `loading: click` waits for a button that names every tile host before
    any request. Values are trimmed and unknown keys warn. Failing
    `dark_tiles` fall back to the dimmed light tiles; failing light tiles or
    Leaflet hide the map and keep the list. A finger keeps scrolling the page,
    a mouse or pen drags the map, and a popup opened with Enter takes keyboard
    focus.
  The image hook and image resolver now share `content/resource-lookup.html`;
  image output is unchanged. Draw.io detection skips video-card posters,
  social avatars and map thumbnails.

- Typeset copy. A selection copied out of article prose now leaves the page as
  clean rich text: semantic tags with a small inline style sheet drawn from the
  preset's print palette, in pixel sizes, without the page canvas, heading
  anchors, copy buttons, line numbers or other interface. A browser's own
  serialization inlined the canvas color as a background on every block, which
  rich-text editors such as WeChat's kept as grey boxes, and carried the dark
  palette out of dark mode. Selecting the whole page copies the article alone;
  a phrase inside one line travels as bare markup; a source line break between
  two CJK characters no longer pastes as a space; ordered lists keep their
  numbers when a selection starts midway; code blocks keep their token colors,
  and a dark code card stays dark. `text/plain` is unchanged. It is on by
  default; `params.ui.rich_copy: false`, or the same key in front matter,
  keeps the browser's behavior. The runtime is `js/chunks/rich-copy.js`.

- Twenty-nine single-key shortcuts in three groups, shown as a three-column
  sheet:
  - **Navigation**: `W`/`S` (and `↑`/`↓` in the tree) move through the
    sidebar, `A`/`D` collapse or expand a section, `Enter` or `Space` opens the
    focused page, `Q`/`E` page through the sidebar order, `K`/`J` jump between
    headings, `X` cycles languages, `R` cycles top-level sections, `V` cycles
    versions, `H` opens the browsing history and `G` goes to the language home
    page (on the home page it returns to the top).
  - **Actions**: `F` or `/` searches, `C` or `\` opens the commands, `U` edits
    the page, `N` creates a child page, `I` files a docs issue, `O` expands or
    collapses everything that folds, `P` prints, and `[` and `]` hand the page
    to ChatGPT or Claude. Each runs the page's registry action and stays inert
    where the page does not offer it.
  - **View**: `B` opens the duo view, `Z` toggles Zen Mode, `M` opens the
    Markdown source, `T` cycles the offered presets, `Y` cycles Light, Dark and
    System, `L` switches the index layout form on pages with
    `blog_index_toggle`, `;` cycles Expo and gallery layouts, `,`/`<` and
    `.`/`>` resize gallery tiles in 20 px steps, `-` and `=` (or `+`) narrow and
    widen the reading column, and `'` opens the shortcut sheet.
  Fullwidth punctuation from CJK input methods (`【`, `】`, `；`, `，`, `。`,
  `‘`, `’` and the like) runs the same shortcuts. Shortcuts yield to text
  fields, the map canvas and a focused audio or video player; non-text
  controls such as gallery radios and range sliders no longer suppress them
  after a click.
- The shortcut sheet opens in the browser top layer from `'` or a click on the
  bottom-bar `?` button, from anywhere on the page, including Zen Mode and
  `footer_style: none` pages. Hovering or focusing `?` previews the same
  sheet above the footer; the dialog adds an **Enable shortcuts** switch. A
  shortcut the current page cannot run keeps its row, dimmed and marked
  unavailable for screen readers, including `-`/`=` on a viewport too narrow
  to resize. The sheet is a per-language template; the dialog closes on a
  second `'`, `Escape`, the close button or a backdrop click, and coordinates
  with other open surfaces.
- Readers can turn off the global single-key shortcuts from the sheet or from
  the focus stop after "Skip to content". The choice persists across languages
  on the same site and also covers the Command Palette's `/` and `\`, Duo
  View's `B` and the sheet's own `'`; `Cmd/Ctrl+K` and `Escape` keep working.
- Browsing history. `H`, or the Command Palette's new "Browsing history"
  command (`browse_history`), opens an overlay on the palette surface that lists
  the pages this reader opened on the site, newest first, without the page
  being read: typing filters by title and path, `Enter` opens a page
  (`Ctrl`/`Cmd`+`Enter` in a new tab), `Shift`+`Delete` forgets one, and
  "Clear history" empties the list. Up to 100 entries live only in the
  browser's `localStorage` under `td-history:` plus the site's base path, so
  sites sharing an origin keep separate lists, also when the base path holds
  URL-encoded characters. Returning to a page with Back updates its order.
  The runtime ships with the keyboard chunk, so `keyboard_nav: false` records
  nothing.
- `O` folds or unfolds everything at once: sidebar and right-rail groups,
  `<details>` blocks such as collapsible callouts, file trees and "more" lists,
  and shortened code blocks. If anything is folded it opens all, otherwise it
  closes all; the reader's own location stays open in the sidebar and the
  reading position holds still. Popover menus are not touched.
- `-` and `=` change the reading column in 100 px steps from its rendered
  width, between 600 px and the column's container. The choice persists in
  `localStorage` (`td-shell-article-w`), is restored before paint, and
  overrides `page_width` and the Book measure on screen; a step that reaches
  the page's own width returns to it and forgets the choice.
- The action manifest gains the language home (`home`) for `G`.
- All 32 catalogs gained 16 labels for shortcuts, the reader preference and
  history, and six for the new content components; each catalog now has 264
  keys.
- Markmap replaces the boxed "Fit to window" button below the SVG with quiet,
  borderless icon controls in the bottom-right corner for **Fit to window** and
  **Download SVG**, which exports a self-contained SVG with resolved theme
  colors and background.
- ECharts fences can use a site's own theme: define it on
  `window.OinkEchartsThemes` under the name the fence's `theme` gives, and each
  chart registers it before drawing, inside the chart's error guard. ECharts
  loads only when a chart comes on screen, so a site script had no point at
  which to call `echarts.registerTheme()` itself.

### Changed

- Shortcuts that moved since 1.6.0: Zen Mode moves from `H` to `Z` (`H` is
  the browsing history), languages move from `L` and `Y` to `X` (`L` now
  switches the index layout and `Y` the color mode), `T` cycles presets
  instead of the color mode, `G` goes home instead of opening the focused tree
  item (`Enter` and `Space` remain), and the home page `N` section alias is
  gone (`J` remains). The Command Palette keeps `\` (beside `C`) for commands.
- The Command Palette's `/` and `\` also work from CJK input methods (`、`,
  `／`, `＼`) and on layouts that produce them with Shift or AltGraph.
  Reopening search clears a leftover `>` command prefix, and a key pressed
  during the 240 ms close fade reopens the palette instead of typing into the
  hidden field. In the palette, the history overlay and Duo View, an `Escape`
  that cancels an input-method composition stays with the input method,
  including the keyCode 229 keydown Safari sends right after the composition
  ends; an interrupted composition no longer leaves `Escape` dead.
- Refreshed vendored browser libraries in `VENDOR.json`: Mermaid `12.4.0`
  (with its `THIRD_PARTY_NOTICES`), Swagger UI `5.36.0`, ReDoc `3.2.0`,
  asciinema-player `3.19.0`, `@plantuml/core` `1.2026.10`, and `@markmap/*`
  `1.1.1`.
- Paper is an ivory sheet with a clay accent. The canvas moves from the grey
  `#f7f6f3` to `#faf9f5`, with ink `#1f1e1c` and surfaces to match, and the
  preset now sets its own accent (`#9b4a28`, dark `#de8460`) for selected rows,
  the outline cursor, selections and the quote rule. Links stay blue, and a
  published `theme_color` still replaces the accent. Dark Paper keeps its
  canvas. A site that wants the previous blue accent sets
  `theme_color: '#2b5f8c'`.
- Paper sets links in running text at the weight of the sentence with a
  hairline underline, instead of semibold without one, and inline code at
  weight 400 on its chip; bold code stays semibold. Ink links keep their
  underline and drop the extra weight. Terminal inline code is weight 400.
  In both presets the underline now applies to running text only: paragraphs,
  table cells, captions, and items of plain, stepped or task lists. Links in
  component lists, such as card titles, Book contents and file tree entries,
  no longer take it in Ink.
- Each preset sets Chinese in its own arrangement, from fonts already on the
  reader's system; no CJK file ships. Paper sets Song headings in a system
  serif (Charter, Iowan Old Style, Cambria, Georgia) over Plex Sans text with
  Hiragino Sans GB before the platform Hei. Ink sets Inter and Hei headings
  over system-serif and Song prose at 17 px. Slate stays Inter and Hei.
  Terminal sets prose in IBM Plex Mono too and keeps Plex Sans in print.
  Emphasis, citations and quotations use Kai through `OINK Kai`, a
  `local()`-only face limited to CJK code points, so Han is never slanted
  while Latin keeps its italic; Terminal colors emphasis instead. New roles:
  `--td-emphasis-font-family`, `--td-heading-emphasis-font-family` and
  `--td-quote-font-family`; Print restates all three from the print face. An
  explicit `params.ui.fonts.ui` or `fonts.body` still reaches the headings in
  every preset unless `fonts.heading` names its own face.
- Table figures use tabular numerals, and a table's header band takes rounded
  top corners in Slate, except inside a tab panel or titled block. Dark mode
  uses grayscale font smoothing so light text keeps its drawn weight.
- A bare `<kbd>` in Markdown draws the keycap the `kbd` shortcode draws,
  instead of Bootstrap's inverse bar. List markers take the tertiary ink.
- Headings in Chinese, Japanese and Korean passages sit at zero tracking in
  every preset; the negative tracking each preset applies remains for Latin.
  Prose takes `text-autospace: normal` and `text-wrap: pretty` where the
  browser supports them.
- Ink headings use weight 700, the heaviest the platform CJK faces carry, and a
  one-pixel rule above second-level headings instead of two. Ink and Terminal
  quotes take the preset's accent rule, as they already did in print.
- Terminal's `##` and `###` heading marks are set light and slightly apart, so
  the hashes no longer fuse at the heading's weight.

### Fixed

- Closing the Command Palette returned focus to the element it came from and
  thereby reopened the navbar language or version menu around it. Focus now
  returns without opening a hover menu, also after the history overlay, Duo
  View and the shortcut sheet close.
- The sidebar section switcher, previous/next links and blog gallery links
  include their visible text in their accessible names for voice control.
- `kbd` ignores named parameters, as its warning says, instead of rendering
  their values as keys.
- A table that occupies a whole tab panel reaches both panel edges. Wide
  tables can still scroll within the panel.
- Asciinema `markers` reach the player as `[time, label]` pairs. The theme
  spread them into one flat list, which asciinema-player 3.18 rejects, so a
  recording with markers showed only its link. Labels are trimmed and keep
  their colons; empty items after a comma are skipped.
- `.td-blog-card__image` sets `height: auto`, so an image's intrinsic
  dimensions never stretch a card.
- The archived-version banner (`params.archived_version`) is styled: a tinted
  band with an archive icon and `role="note"`, covering dark mode, forced
  colors, print and right-to-left pages. The Print output's printable-section
  notice, which shares the `td-page-notice` class, is styled too. An archived
  site without `params.version` now warns once and omits the banner instead of
  rendering an empty element.
- The `params.ui.taxonomy_icons` comment in `hugo.yaml` describes both icons of
  a taxonomy (`taxonomy` and `term`) and both override forms.

## [1.6.0] — 2026-11-23

OINK 1.6.0 remains on the `v1` Go module path (`github.com/pgsty/oink`) while
shipping deliberate breaking changes to stay compatible with Hugo 0.170 and
drop Sass, Bootstrap's JavaScript bundle, and Lunr. Review the breaking changes
and [upgrade guide](https://oink.pgsty.com/docs/admin/upgrade/) before updating
existing sites.

### Breaking changes

- Make the stylesheet plain CSS. The theme contains and compiles no Sass: its
  stylesheet is the layer files under `assets/css/td/`, which Hugo concatenates
  in the order `layouts/_partials/css/layers.html` lists. A site build needs
  only the Hugo binary, in any edition, and the module no longer requires
  Hugo's Extended edition. The conversion changed no rule: the production
  stylesheet is byte-identical to the last one compiled from Sass, and the
  regression fixture's other 682 output files differ only in the stylesheet
  path. Published 1.5.1 fails on Hugo 0.170 with
  `TOCSS-DART: … You need to install Dart Sass`.
- Publish stylesheets under `/css/` instead of `/scss/`: `css/main.css`,
  `css/fontawesome.css` and `css/redoc.css`. A site layout that named the old
  paths must follow.
- Retire the three SCSS hooks. `assets/scss/_variables_project.scss`,
  `_variables_project_after_bs.scss` and `_styles_project.scss` are ignored
  and each warns once per build. Put site rules in `assets/css/project.css`,
  then `assets/css/project/*.css` in path order, as plain CSS; the theme
  publishes them as one stylesheet after its own. Sass variables such as
  `$primary` and the legacy Sass font variables no longer reach the theme;
  override the corresponding custom properties and rules instead. Convert a
  hook by hand: keep the site's own rules as plain CSS, and restate each Sass
  variable the site changed as the custom property or rule it produced.
- A site that compiled the theme's SCSS partials in its own templates must ask
  for a stylesheet by name instead; the partials were never a public interface.
- Stop loading Bootstrap's JavaScript. The theme ships neither
  `bootstrap.bundle.js` nor Popper, `window.bootstrap` is undefined, and
  `data-bs-toggle`, `data-bs-dismiss` and Bootstrap's other script hooks do
  nothing. A site whose own layouts or content use a Bootstrap script
  component (collapse, modal, offcanvas, tooltip, popover, carousel, dropdown
  or tab) must supply its own script. For Landing channel changes, migrate
  `shown.bs.tab` listeners to `td:tab-shown`. It bubbles from the newly
  visible panel. For version-menu styles, change `.td-version-menu .dropdown-menu`
  to `.td-version-menu__list`.
- Stop loading Lunr. `window.lunr` is undefined on OINK pages, and
  `OinkSearchEngine.create` takes `(documents, maxResults)` without the Lunr
  argument. A site that used the theme's copy of Lunr must load its own.

### Added

- Add `id` to the `field` shortcode. It replaces the anchor generated from the
  field name, so a reference page can keep an established anchor such as
  `guc-work-mem`. An empty or non-string value, one with whitespace (including
  leading/trailing or Unicode whitespace), quotes, `<`, `>` or `&`, or one
  another field on the page already uses warns and keeps the generated anchor.
- Add `partial "css/bundle.html" "<name>"`, which returns a theme stylesheet
  as a resource. `main` is the stylesheet of every OINK page. For a site-owned
  shell that does not load it: `chrome` (tokens, typography, palettes, navbar
  and appearance controls), `landing` (Landing sections, loaded after
  `chrome`), `search` (the command palette) and `compare` (Duo View). Each is
  published one directory below the site root so its `../webfonts` references
  resolve. An unknown name warns.
- Add `bin/check-stylesheets.py`. It checks that every layer is listed and
  exists, that no layout calls a stylesheet compiler, and that probe sites
  built with an empty `PATH` publish the layers in order.
- Add dedicated Print layouts for home, landing, section, and single pages
  (`index.print.html`, `landing.print.html`, `section.print.html`,
  `single.print.html`) backed by a shared `print/page-id.html` anchor helper
  that also covers pages without a backing file.

### Changed

- Replace the local search engine. One engine scans the index text and builds
  no index in the browser; the first English query no longer waits for one.
  Configuration, index files and front matter keys are unchanged. A word
  matches at a word boundary, so `port` no longer finds "support"; it still
  matches longer words it begins, other inflections, and, from five
  characters, the inside of a compound. A run of Chinese, Japanese or Korean
  characters matches as overlapping bigrams, so `连接池超时` needs no space, and
  a letter or digit beside such a run starts a new piece. Symbol runs such as
  `->>` are searchable. Spelling fallback counts a transposition as one edit
  and highlights the word it found. Ranking orders complete matches by the
  fields that hold the query, scaled by `search_boost` and by 1.5 for an
  adjacent phrase, then by BM25 per section. A phrase no longer outranks every
  other match, and function words such as "how" or `如何` are not required of
  a page.
- Record search entries below heading level. Every anchored field, from the
  `fields` shortcode or a `{.fields}` table, carries
  `data-td-search-entry="<name>"`, and local search opens it by name: a query
  for a parameter lands on its definition instead of the heading above it. Any
  rendered element (including custom elements) with an `id` and a non-empty
  quoted or unquoted `data-td-search-entry` is recorded the same way, including
  entries nested inside headings; one without an id or a title warns and is
  skipped. Entries join `sections` in document order, and the page text is
  divided among headings and entries. The `headings` index field still lists
  headings only.
- Split a local-search index larger than 2 MiB. The index keeps titles,
  headings, anchors, keywords and descriptions, and the page text moves to
  `offline-search-body.<lang>.json`. The palette shows results from the index
  first and adds the text when it arrives. Text up to 8 MiB loads by itself;
  larger text, or any size under Save-Data, loads when the reader chooses
  "Search page text". An index within 2 MiB is published as before, byte for
  byte. No key is added; `offline_search_index` still reduces what is indexed.
  A tool that read `body` from a large index must read the second file. Adds
  the `ui_search_body_load` and `ui_search_body_loading` strings in all 32
  locales.
- Raise the module baseline to Go 1.27.4 and Hugo 0.169.0. Refresh the
  documentation test dependencies and maintainer build lock to current
  compatible releases.
- Stop pinning Hugo. Development and checks use the installed release, CI
  installs the current one, as a consumer would, and documentation no longer
  prescribes a release.
- Version links open above the bottom bar and expand in the phone drawer.
  Tab and the up/down arrows reach the links. Escape closes the list first.
  Landing `download` shows labelled channels in HTML and switches them
  without a fade once the Landing script loads.
- Keep top navbar items on a single line at every width: when horizontal space
  runs tight beside the brand, fixed desktop sidebar, and utility controls,
  entries that define an icon automatically collapse to icon-only mode first
  (`params.icon: false` or `"none"` opts an entry out of icons and keeps its
  single-line label), and any entries that still do not fit fold into a
  trailing `…` overflow disclosure panel (`ui_nav_more`) with their full icon,
  label, and child links.
- Proofread and tighten all 32 native interface catalogs (`i18n/*.yaml`,
  bringing the schema to 242 keys after adding `ui_nav_more`, `comments_title`,
  `comments_error`, `ui_search_body_load`, and `ui_search_body_loading`, and
  dropping three unused strings) for idiomatic phrasing and real-font UI widths,
  widening the Appearance panel and Page Actions dropdown cleanly (while staying
  viewport-clamped at 200% zoom), resetting positive `letter-spacing` for
  cursive RTL scripts (`ar`, `fa`), fixing release asset copy-error labels and
  trailing periods in print notices, and verifying template key references in
  `bin/check-i18n.py`.
- Make the six Giscus preset stylesheets (`giscus-{paper,ink,terminal}-{light,dark}.css`)
  self-contained so comment frames render consistently without host variables.
- Read authored blog summaries through Hugo's `RawSummary` API. Accept Hugo
  0.169.0's improved plain-text spacing and resulting word counts in goldens.
  Update publication CI to Pandoc 3.13, EPUBCheck 5.4.0, Java 27 and Chrome
  headless shell 157.0.8103.50.
- Refresh local browser dependencies: DocSearch 5.2.0, Mermaid 12.3.0,
  KaTeX 0.19.1, Swagger UI 5.34.1, ReDoc 3.1.0, Asciinema 3.18.0,
  Infographic 0.2.20, Pako 3.0.3, idb-keyval 6.3.0, and Viz.js 3.31.0
  (Graphviz 16.1.0). Font Awesome 7.3.1 and the other current stable assets
  remain pinned. Preserve Mermaid's dagre/default/classic defaults.
- Migrate Markmap to the scoped 1.1.0 parser, renderer and view. Its local ESM
  graph replaces the legacy autoloader, standalone D3, highlight.js and
  WebFontLoader; MathJax renders map formulas on demand. Map options now use
  `foldLevel` (root depth 0), `wrapWidth`, `levelGap`, `siblingGap`, and
  `colorDepth`. Old option names warn and are ignored. Paragraphs, code blocks
  and tables become notes; raw HTML is dropped. Dedicated Print keeps source.
- Load ReDoc as a local ES module in a separate document for each specification.
  Its router and stylesheet cannot change article anchors or other instances.
  Disable telemetry and retain a direct specification link. ReDoc 2 option
  overrides and custom styles must be migrated to its version 3 API.
- Record maintainer-only, locked builds for Markmap, Pako and the SVG loader,
  including bundled-package license inventories. Ordinary sites still build
  with Hugo alone and no dependency downloads.
- Load the Asciinema, ECharts, Infographic and Markmap engines when a reader
  approaches a component instead of with the page. A page names each engine
  without requesting it; a component on screen, within a short scroll below,
  or anywhere above the reader fetches its engine and mounts, one further down
  waits, and a hidden one waits until it is shown. On a page with a chart, a
  megabyte of ECharts no longer stands between the parser and the shell
  runtime. Until it mounts, a player is its recording link and a map is its
  source. Browser printing shows the declared options or DSL of a chart or
  infographic that has not mounted, as the Print output does, and so does an
  engine that cannot load. A site that tests for a rendered chart, player or
  map must scroll it into view first.
- Render a sidebar branch the current page is not in once per build and reuse
  it, for sites below `sidebar_cache_limit`. Output is byte-identical and the
  active state is still rendered at build time. A 449-page documentation tree
  builds in 1.7 s instead of 4.3 s; the bilingual documentation site spends
  17% less CPU time.
- Request the giscus script when a reader comes within a scroll of the
  comments, or is already past them, instead of with the page. A visit
  returning from GitHub sign-in and a site that sets `loading: eager` still
  request it at once.
- Publish only the woff2 KaTeX faces, and a stylesheet that names only those.
  A site with one formula published every face three times, 1.1 MB in all;
  it now publishes 0.3 MB. The woff and ttf copies stay in the module.
- Re-encode a blog article's featured image as WebP in the `banner`, `hero`
  and `wash` modes and request it with `fetchpriority="high"`. A bundled PNG
  cover used to keep its format at 1600 or 1800 pixels wide. An animated
  source keeps its frames.

### Removed

- Remove Sass from the theme: the SCSS sources under `assets/scss/`, the
  vendored SCSS of Bootstrap, Font Awesome, Inter and IBM Plex Sans, and with
  them every Sass variable, mixin and override layer. Bootstrap 5.3.8 remains
  as plain CSS under `assets/css/td/bootstrap/`, with the theme's palette.
- Remove the vendored Bootstrap script bundle and the Popper it embedded,
  with Popper's licence file and `VENDOR.json` entry.
- Remove the vendored `katex.min.js`. Hugo renders formulas at build time and
  Markmap renders its own with MathJax, so no page loaded the script. The
  KaTeX stylesheet and fonts stay.
- Remove the vendored Lunr script, its licence file and `VENDOR.json` entry.
  `assets/js/third_party/` no longer exists.

### Fixed

- Open a collapsed desktop sidebar when the pointer reaches its edge during the
  collapse animation. Keep Duo View's first scroll key working when a pane
  finishes loading an image or font at the same time.
- Include the visible Esc key in the localized search close-button name and
  expose its Escape shortcut, preserving speech-input access under axe 4.14.
- Preserve Duo View's language-menu focus when browser media-query rendering
  precedes the resize callback, including both sides of the 899/900px breakpoint.
- Preserve literal punctuation in Markmap source without double HTML escaping;
  retain appearance, fit controls, hidden-container recovery and source fallback.
  Give SVG links accessible names and visible keyboard focus through animated
  folding and redraws, make notes keyboard-accessible, and use document font
  measurements for Firefox layout. Keep open notes synchronized with appearance,
  hide their floating panels in browser print, and restore the complete source if
  a note chunk cannot load. Finish focus-induced scrolling before opening a note,
  and give note links the article's accessible color and an underline. Restore
  note focus after print or trigger redraws, register included Markmap fences on
  their host page, accept CRLF front matter, and warn once per legacy option.
- Restrict the local ReDoc reader frame to same-origin specifications unless it
  is embedded by a same-origin `.td-redoc__frame` with the matching authored URL.
- Support SVG anchor links (`SVGAElement`) inside Duo View panes, and yield
  reader keyboard shortcuts while an in-pane ARIA dialog is open.
- Isolate Asciinema initialization, fetch and recording parse errors and retain the recording
  link, so one failed player cannot prevent other components from mounting.
  Keep that link usable with JavaScript disabled or a missing player bundle.
- Render sibling chapters in the listing page's own output format when
  `book-figures`, `book-tables`, `book-equations` or `book-examples` collects
  their numbered targets. Repeated builds now produce identical Print and
  Markdown chapter output; the `wordCount` metadata of a Print chapter could
  differ from one build to the next.
- Publish the Markmap entry module once. A production build also published an
  unfingerprinted `markmap.js` of 345 KB that no page requested.
- Crop and lazy-load the linked thumbnails of term pages. Tag, category, author
  and series lists sent each post's original image into a 250×125 frame, and a
  phone downloaded it for a row it does not display.
- Skip settled diagrams before measuring them on a scroll frame, lay out the
  page outline once when it is built instead of once per heading, and leave
  the root style alone while the footer is off screen.
- Blur behind the phone drawer only while it is open. The closed scrim kept a
  full-viewport `backdrop-filter`.
- Key page-scoped `partialCached` calls by base URL and language as well as the
  page, and deduplicate repeated configuration and retired-SCSS warnings once
  per build with `warnidf` (including across mixed LTR/RTL and multihost
  builds).
- Escape titles and URLs in the Book Markdown table of contents, omit
  Print-excluded chapters from aggregate links, scope Book target identity by
  source kind, `hugo.Context.MarkupScope` (`td-block/<scope>`), and shortcode
  ordinal so targets preserve stable IDs across nested shortcodes, parallel
  chapters, and whole-Book Print renders, and refuse `book_figures.py --write`
  when its output is not idempotent.
- Validate additional author input: code-block class tokens, release-asset and
  download URLs, quick links, and notices under a base path; separate `<dt>`
  and `<dd>` terms during local-search text extraction.
- Fix runtime edge cases in appearance, footer collapse, keyboard navigation,
  search scope, command palette (including preserving the "Loading page text"
  status while split-index body text loads alongside search-tail extensions),
  asset lists, diagrams, and Duo View.
- Sync required minimum `go` directive bumps in `bin/update-consumers.py` when
  upgrading consumer sites across theme releases that raise Go's minimum
  version.


## [1.5.1] — 2026-11-06

### Changed

- Rename the translation reader to Duo View (双列视图) in all 32 locales, including
  its entry, Command Palette action and keyboard help; `params.ui.compare` and
  `compare_translations` are unchanged. With keyboard navigation, `B` now also
  closes the reader from its toolbar or either pane.
- Present Sync Scroll as a labelled switch, and explain reduced sync quality
  with an orange exclamation mark whose note opens on hover, focus or tap and
  distinguishes a partial heading match from pages without common headings.

### Fixed

- Keep RSS page summaries in RSS format state while the page feed is rendered,
  so home-feed rendering cannot restore stale HTML state into static output.
- Restrict blog archive pagination and head `prev`/`next` links to HTML, keeping
  Print to one complete aggregate instead of repeating it for every archive page.
- Fail a Duo View pane that remains blank through its 15-second document timeout,
  while ignoring the iframe's initial blank load and preserving readable slow pages.
- Show the approximate-sync note only when headings actually differ: matched
  headings that cannot scroll to the reading line no longer raise it on tall
  viewports, and a map no shared heading can anchor says it follows overall
  reading progress.
- Let Escape close Duo View from a closed language menu, and return focus to the
  element that had it when the view opened instead of the header entry.
- Reveal hidden tab panels for fragment links inside a pane, and remeasure sync
  on OINK tab changes.
- Stop offering Duo View on blog archive pages after the first and for
  translations whose build policy writes no HTML (`build.render: link`).
- Keep the selected and hover states of the Duo View language menu options.
- Treat a pane as ready once its article is parsed, with a loading note until
  then, so slow images no longer delay or discard it; failed panes offer Retry.
- Keep the follower pane in step during continuous trackpad or momentum
  scrolling instead of trailing until the owner stops; discrete jumps still ease.
- Give the Duo View entry its own icon instead of the sidebar toggle's glyph,
  and show a plain label instead of a one-option menu for a single translation.
- Let scroll keys move the reading pane right after Duo View opens, before
  focus enters a pane.
- Remember the last chosen target language and Sync setting for later openings,
  and restore the visible pane and both reading positions on reload or
  back/forward return to the view.
- Keep ordinary builds usable for positional shortcode arguments, invalid Book
  numbers, missing manual-link references, and malformed Landing records.
- Namespace nested shortcode and Markdown component IDs together with their
  references, so copy and chart controls target their own content.
- Sort RSS before limiting entries, omit undated publication dates, and render
  static component HTML instead of raw Markdown while preserving summary boundaries.
- Preserve keyboard focus during copying, feedback, comparison loading and Expo
  navigation; allow Escape to dismiss hover menus and keyboard access to anchors.
- Restore mobile utilities on navbar-only pages, remove closed-drawer shadows,
  duplicate Book TOC numbering, empty TOC controls, and prose list-style leakage.
- Preserve populated taxonomy-rail controls and join version page links without
  repeating the current deployment prefix.
- Keep navigation JSON IDs and section-index lookup keys independent of language
  and deployment prefixes, preserving explicit order on subpath deployments.
- Localize blog pagination and breadcrumbs in all 32 locales, correct appearance
  and translation strings, and accept language codes in the translation-notice schema.
- Apply the shared URL policy to Landing links, retain fluid section spacing,
  hide repeated marquee rows from assistive technology, and preserve focus,
  print links, forced-color navigation and RTL font roles.
- Rank a search term repeated in its strongest field above a passing mention in
  the same field, without crossing field tiers, instead of falling back to title
  order; literal identifiers such as `top_k` were affected most (#60).
- Read page descriptions through `.Description` rather than `.Params.description`,
  which Hugo 0.169.0 deprecates.

## [1.5.0] — 2026-11-04

### Added

- Add an opt-in Bilingual View with `params.ui.compare`: discover actual
  same-origin HTML translations of Docs, Book and blog pages and load two
  existing pages in a full-window reader. Shared heading IDs drive optional
  synchronized scrolling; each pane retains its own content components. Support
  language selection, keyboard exit, reading-position restoration and load
  failures. No new content layout, output format or language-pair build is
  required. A language can set `params.ui.compare: false` to opt out; it is then
  neither a host nor a target.
- Open the reader from an icon entry beside the page actions, the Command Palette
  action `compare_translations`, or `B` when keyboard navigation is enabled.
  One label is used throughout: "Bilingual View", with "Open bilingual view" on
  the entry, in all 32 interface catalogs.
- Keep the reading area dominant below 900 CSS pixels: one toolbar row and one
  pane switcher that also holds the target-language menu, leaving at least
  160 CSS pixels of text at 400% zoom. Right-to-left hosts mirror the pane order;
  forced-colors mode marks the selected pane by border.
- Reopen the reader after a reload or back/forward restore onto its history
  entry, so Back still closes it.

### Changed

- With `params.ui.compare` enabled, production builds render Google Analytics
  through a theme template that initializes only the host page, so comparison
  panes are not counted. Such sites no longer use an override of Hugo's
  `google_analytics.html` partial. Scripts in `hooks/head-end.html` run in panes
  and can test `window.OinkComparePane`. Sites without the setting are unchanged.
- `bin/check-compare.py` classifies every browser runtime by its behavior in
  comparison panes; a new runtime must declare it.

### Fixed

- Bind reader restoration to its existing history entry. Back cancels a pending
  reload restore, Forward reopens the reader without adding a history stop, and
  an automatic restore cannot replace a queued user reopen.
- Preserve language-menu focus, open state and the selected pane when crossing
  the 900px layout boundary, including right-to-left hosts.

## [1.4.0] — 2026-10-26

### Added

- Add explicit `.expand` table reading, independent of `.wide`: a direct corner
  action appears on desktop hover/focus and stays visible on touch. A native
  dialog preserves the original table, text size, links and selection, and
  restores reading position and focus on close. No-JS and static outputs keep
  complete inline tables; browser printing restores an open table first.
- Add `.wide` as the author-facing marker for technical table layout, preserving
  the existing styling and compatibility with `.td-table--wide`.
- Upgrade local search with mixed CJK/English terms, literal technical
  identifiers, complete-match and phrase ranking, real section anchors and
  context, and one result per page. Add an accessible current-section filter
  to the existing palette, with explicit partial-match states. Preserve
  index scopes, exclusions, keyword/page weights, commands and IME behavior.
- Share Mermaid and local PlantUML reading controls: pan/zoom, fit, original
  source viewing/copy and standalone SVG download, with keyboard/touch access
  and failure feedback. Defer engines and serial rendering until diagrams
  approach the viewport; retain readable source for early browser printing.
  Keep PlantUML Blob-image isolation and the existing pinned local engines.
- Render PlantUML locally with the pinned MIT `@plantuml/core` 1.2026.9
  engine and Viz.js 3.24.0. Enabling PlantUML without a server now uses the
  two bundled browser assets only on pages with diagrams; consumers need no
  Java, Graphviz, npm install or rendering service. Preserve explicit server
  configurations, source text on failure, and follow the reader's color mode.
  Fix double escaping of arrows, quotes and ampersands in PlantUML fences.
- Add opt-in divided card lists (`.td-cards-list`, `cards variant="list"`),
  compact steps (`.td-steps-compact`, `steps variant="compact"`), and single-line
  command strips (`.td-code-command`). Unsupported command layouts warn and
  retain the regular block without changing source text or output content.
- Add `blog_index: gallery` as the fourth blog index view. Linked post covers
  use Expo's row geometry with wall, seamless, and masonry card modes, a size
  slider, and reader preferences independent of albums. Preserve date order,
  pagination, and external article links across the four views.
- Keep gallery titles available through keyboard focus, visible touch captions,
  missing-image placeholders, and a no-JavaScript grid. Resize and image-load
  handling preserve usable spacing, including captions beneath narrow tiles.

### Changed

- Refine Cards, disclosures, Tabs, code controls, tables, Fields, badges,
  steps, Landing actions, and shell rows across all four visual presets.
  Share surface and spacing rules, keep labels fixed during press feedback,
  reserve localized copy-feedback width, and enlarge touch controls. Preserve
  Paper/Slate rounding and Ink/Terminal flat geometry without new JavaScript
  or dependencies.
- Standardize maintained sites and theme development on Hugo Extended 0.168.0.
  Remove warning-fatal build flags and the old Hugo compiler matrix. Keep
  diagnostics visible; accept Hugo's upstream LibSass deprecation warning.
  Negative checkers verify the specific warning and safe output directly.
- Pin the module minimum and development/CI toolchain to Go 1.27.3.
- Refresh current fixture examples and output goldens for the 0.168.0 baseline.

### Fixed

- Reveal nested tabs when following a fragment link and keep equations and
  page-context controls within narrow reading columns.
- Keep diagrams readable after resizing and printing, including Markmap fit
  controls and independent Infographic surfaces.
- Keep clipboard fallback usable inside active dialogs.
- Remove decorative heading tails from the Paper preset.
- Align native table captions with column labels, add vertical padding inside
  the table frame, and keep long captions clear of the corner expand action.

## [1.3.2] — 2026-10-18

Restore the Hugo-only build promised to ordinary OINK consumers.

### Fixed

- Remove the mandatory Dart Sass dependency introduced in 1.3.1. Main and
  ReDoc styles use Hugo Extended's built-in LibSass again; preserve project
  variable/style hooks and the dark Chroma palette.
- Restore Hugo Extended 0.166.0 as the minimum and default development/strict
  CI version. Hugo 0.168.0 can build with its upstream LibSass deprecation
  warning; no external compiler is required and no warnings are hidden.
- Verify both compiler versions without Sass on `PATH`, including ReDoc and
  consumer SCSS hooks. Keep all independent readability and FileTree fixes
  from 1.3.1, including the corrected download-channel selector.

## [1.3.1] — 2026-10-18

Readability repairs and an opt-in FileTree comment layout, with a refreshed
Hugo and Sass toolchain.

### Changed

- Advance the minimum to Hugo Extended 0.168.0. Validate this release with
  Go 1.27.2 and Hugo Extended 0.168.0; CI follows the latest stable Go and Hugo
  releases and records the versions used. The module's Go minimum remains 1.27.0.
- Refresh homepage and RSS output goldens for Hugo's generator-tag placement
  and automatic summaries that extend to preserve balanced HTML containers.
- Compile main and ReDoc styles with standalone Dart Sass 1.105.2, preserving
  project-variable hooks and the separate Font Awesome stylesheet. Install
  Dart Sass on `PATH` before building. The four known Bootstrap/import-scope
  language deprecations are scoped out; other warnings remain publication-fatal.
- Load the dark Chroma palette with Sass modules and correct the adjacent
  download-channel selector for Dart Sass.

### Fixed

- Keep Markmap node text readable across light/dark modes and visual presets,
  while retaining dark text for print.
- Keep the fixed right rail above the footer, including pages without a
  sidebar and content reflows from tabs, blog view changes, and loaded media.
- Add `.td-table--wide` for technical tables that need intact identifiers and
  bounded descriptions inside a horizontal scroll region. Ordinary tables,
  field lists, and static outputs retain their existing layout.

- Add `wrap=true` to FileTree fences for complete long comments, including
  unbroken identifiers. The default `wrap=false` preserves compact rows;
  filenames, folding, divider controls, mobile stacking, and Print behavior
  retain their existing contracts. Invalid values warn and fall back to false.

### Contributors

Thanks to [@imbajin](https://github.com/imbajin) for reporting and contributing
these readability repairs, together with fixtures, tests, and bilingual docs:

- [#48](https://github.com/pgsty/oink/pull/48): Markmap text colors across appearances.
- [#50](https://github.com/pgsty/oink/pull/50): fixed TOC clearance above the footer.
- [#52](https://github.com/pgsty/oink/pull/52): complete FileTree comments, integrated
  behind the optional `wrap` parameter.
- [#54](https://github.com/pgsty/oink/pull/54): readable technical table widths,
  integrated through the explicit `.td-table--wide` modifier.
- [Documentation #11](https://github.com/pgsty/oink.pgsty.com/pull/11): companion
  design contracts and regression coverage.

## [1.3.0] — 2026-10-15

Resource-backed Expo albums with shared navigation, an original-image viewer,
and reader-controlled layouts. This release also improves navigation, Landing,
and aggregate Print output across the maintained consumer sites.

### Added

- Add `type: expo` for resource-backed image albums, with shared shell navigation,
  icon controls for wall, masonry cards and seamless layouts, and tile sizing.
- Add original-size image viewing with automatic fit, bounded expansion and manual zoom,
  original-file and album-location links, default GIF playback and motion controls.
- Add pointer dragging and scoped WASD panning, QE/HL navigation, JK zoom,
  R reset and F expansion shortcuts to the album viewer.
- Keep album images and metadata in Print, Markdown, LLMSFULL and RSS outputs;
  include native accessible names in all 32 interface catalogs.
- Remember reader layout and size across albums, with a segmented mode selector,
  motion button and inline size slider. Keep appearance in navigation and omit
  article actions from Expo pages.
- Swipe between fitted images on touch screens and double-click to alternate
  between the initial fit and a closer look in the album viewer. The viewer shows
  the cached grid preview while an original loads and warms neighbouring images.

### Fixed

- Ignore explicit Docs navigation in home-root and non-Docs/Book trees; mark
  uncached current pages and expand their content ancestors from resolved page
  identity, including page-only nodes and custom URLs.
- Scope `data/docs_nav.json` by resolved content identity across sidebar, pager
  and navigation JSON, including custom URLs, nested roots and separate Docs/Book
  trees. Unlisted roots retain their content-tree navigation.
- Register Expo viewer closure with the shared surface coordinator.
- Keep closed Appearance menus from taking focus during a coordinated close.
- Give Draw.io a modal host with a localized, keyboard-accessible Close button,
  backdrop dismissal and focus restoration. Cross-origin editor keys remain
  under editor control.
- Indent optional Book sidebar headings from their owning navigation row,
  including its chapter number and icon, instead of using one fixed offset.
- Let fixed and flow outlines grow within bounded widths on wide screens,
  keeping the visible rail and reserved column synchronized during resizing.
- Apply responsive outline widths immediately so a shrinking viewport cannot
  make the article repeatedly narrow and rebound near its maximum width or
  a text-wrapping boundary. Keep the rail's collapse slide and fade.
- Resolve Expo albums to their own top-level section in the sidebar and root
  switcher instead of labelling the home tree with the first site section.
- Name the viewer's previous and next buttons as image steps in all 32 catalogs,
  and mirror their arrow keys and hints in right-to-left languages.
- Keep focused Expo tiles visible in seamless walls and above wall captions.
  Album covers and cards follow the preset radius and gain hover and focus
  states; viewer arrows mirror in right-to-left languages.
- Lay out card albums without one forced reflow per image, and load the first
  album tiles eagerly.
- Stabilize Expo's document scrollbar space so albums near the viewport height
  cannot oscillate between two layouts; opening the viewer preserves grid width.
- Escape image and Gallery source URLs as HTML attributes after URL validation,
  preserving quotes and ampersands without creating extra attributes in HTML,
  Print, and RSS output.
- Preserve query parameters and fragments in Draw.io editor URLs. Accept editor
  messages only from the configured iframe and origin, ignore malformed data,
  and reject exports that are not PNG or SVG image data URLs.
- Close Page Actions when keyboard focus leaves the menu, and make its first
  item focusable immediately when opening with ArrowDown.
- Keep Appearance's expanded state correct when a dialog is closed and
  reopened before its queued close event arrives.
- Align taxonomy output goldens with the compact foldable sidebar leaf repair.

- Give the releases layout an explicit aggregate Print template so release
  sections consistently include every release body instead of an index list.
- Include Markdown headings rendered inside Tabs and other Markdown shortcodes
  in aggregate Print namespaces, even when absent from Hugo page fragments.
- Decode encoded heading fragments exactly once in aggregate Print output,
  preserve literal plus and percent characters, and match HTML-escaped IDs.
- Let consumers mark custom HTML IDs with `data-td-print-local` so aggregate
  Print namespaces their IDs and local links without changing ordinary pages
  or single-page Print deep links.
- Scope Landing Markdown code IDs per section and field, apply shared content
  styles and capabilities, and reject explicit duplicate IDs before publication.
- Generate configured Landing RSS feeds through the shared static renderer,
  keeping advertised alternate URLs reachable.
- Omit reading-sidebar drawer controls on stock 404 pages even when root
  cascade settings assign a Docs or Book type.
- Preserve explicit navigation for root-level manuals assigned to a Docs or
  Book sidebar, including manifest ancestry, current entries and page order.
- Namespace generated tab IDs in aggregate Print output so links stay in their
  own chapter; distinguish nested tab containers within a page.
- Contain wide tables in keyboard-scrollable Print browser previews while
  expanding their viewports for paper output and keeping RSS static.
- Make Landing code plates keyboard-focusable in WebKit as well as browsers
  that automatically focus scroll containers.
- Resolve relative links against their original HTML pages before aggregating
  Print content, including quoted raw HTML attributes; preserve non-link
  attributes even when they contain text identical to an actual `href`.
- Give Book and Docs Landing pages one working navigation drawer, and load its
  runtime when a site supplies a custom homepage or Landing body.
- Reserve space for mobile navbar controls beside longer menus, and underline
  page annotation links so they remain distinguishable without color.
- Validate explicit empty or malformed native equation numbers before target
  registration, and render their ordinary-build fallback without a fake label.
- Match generated schemas to supported boolean shorthand and nested page
  fields. Honor empty quick-link lists, keep the documented sidebar-root
  fallback, and validate taxonomy page widths through the shared resolver.
- Remeasure code blocks after tab activation, allow search from nonmodal
  Appearance, and preserve modal keyboard ownership. Close the root switcher
  before its drawer, restore Landing search focus to a visible control, and
  keep preset selection in the Palette usable for another action.
- Keep Expo anchors unique through hash/suffix collisions, validate explicit
  metadata including false values, and clear stale images during viewer changes.
  Separate album prose from image headings in Markdown and LLMSFULL.
- Render the description once in single-page Print and load local KaTeX
  styles for mathematics included from section descendants.
- Keep unnumbered block math with generic attributes out of Book numbering.
  Empty tabs emit no container; missing cross-reference targets retain plain
  text; conflicting figure captions consistently prefer `caption` over `title`.
- Speed up `backlinks-index.html` with in-place map accumulation, cache
  `expo/config.html` and `comments-state.html` per page, and honor empty
  `params.ui.quick_links: []` lists.
- Clean up Draw.io modal listeners when the editor closes.
- Resolve explicit `--sites` project roots with nested `site/` directories in
  `bin/update-consumers.py`, including projects whose root `go.mod` belongs to a
  separate Go application.

### Changed

- Name the accepted image-album layout Expo. Replace the Muse draft with the
  bilingual Expo contract and content-model decision in the documentation site.

- Use Hugo Extended 0.166.0 as the minimum and sole development, CI, and
  release-test baseline. Advance the baseline with stable Hugo releases;
  discontinue older-Hugo compatibility testing and adaptation.
- Consumer inventory also includes primary `site/` directories and reports
  classic `themes/oink` consumers for separate submodule or source-copy updates.
- Reviewed source directories without Git can be selected with `--sites`.
  Retained vendor snapshots bypassed by Hugo configuration no longer block
  published-module upgrades.
- `--check-appearance`, together with `--check`, validates the Paper default
  and all four style controls on freshly rendered consumer entry pages.

## [1.2.0] — 2026-10-05

Four visual styles with local fonts and independent appearance controls.
Hugo Extended 0.160.1 remains the compatibility floor.

### Added

- Add local Paper (default) and Slate visual presets with an opt-in Appearance
  menu, independent persisted mode/style state, keyboard and mobile controls,
  and local IBM Plex Sans. Set `params.ui.preset: slate` to retain the previous
  appearance; `params.ui.preset_menu` defaults to false.
- Add explicit Ink and Terminal experiments: black/white/red typography and
  mono/teal/amber controls with sans prose, scoped geometry, Giscus and print
  palettes. Select them with `preset` or an explicit `preset_menu` list;
  `true` retains Paper/Slate plus the site default. No additional font files.

- A guarded consumer upgrade tool, `bin/update-consumers.py`, for read-only
  inventory, explicit module updates, exact-version checks without local
  workspaces, and opt-in vendor refresh. The tool preserves unrelated work,
  reports skipped or failed sites, and never commits, pushes, or deploys.

### Fixed

- Show the current light/dark state on sun/moon controls, including system
  changes. Simplify Appearance to Style/Light groups and two-column style
  buttons with colored icons, without preview tiles or experiment badges.
- Improve the shared Mermaid dark edge-label contrast while preserving authored
  theme variables and mode-only chart palettes.

- Show a page description or excerpt for CJK keyword-only search matches,
  keeping synonym lists out of result summaries.
- Normalize Windows and mounted source paths before deriving repository actions;
  suppress edit/history/create-child links when a mapping still yields an
  absolute, drive-qualified, or parent-escaping path.
- Keep outline tracking consistent for literal heading IDs containing malformed
  percent sequences, including requested headings near the page end.
- Reject snapshot destinations that overlap any input or the theme before
  cleanup, including the running tools checkout when a different theme is
  selected; continue consumer inventory after individual discovery failures.
- Close PDF publication's indirect network and navigation paths with a
  flag-dependent CSP, sandbox, refresh rejection, and symlink boundary checks.
- Keep Landing content visible without JavaScript and preserve authored metric
  formatting after animation. Restore clipboard fallback focus and selection
  direction, keep shortcuts out of other dialogs (including fixed ARIA dialogs),
  and separate Draw.io Edit from Zoom.
- Align explicit sidebar, pager, and NAVJSON behavior for empty navigation,
  hidden subtrees, and manual references. Use page-specific pagination
  canonicals and emit language alternates only for actual translations.
- Preserve explicit featured images even when equal to inherited values;
  ignore malformed resource alt metadata with a warning. Validate diagram
  endpoints before loading runtimes, reject backslash URL separators, and
  preserve source when disabled.
- Match build-time KaTeX classes to the vendored CSS on the Hugo 0.160.1
  compatibility floor. Check processed image dimensions without fixed hashes,
  normalize insignificant KaTeX measurement precision in output goldens, and
  wrap numbered-equation captions on narrow screens.
- Preserve code examples nested in Markdown lists during migration, including
  literal quote/fence markers inside those examples; document
  actual plural catalog shapes and the theme's inline CSP requirements.

## [1.1.0] - 2026-09-20

OINK 1.1.0 adds native interface catalogs, reliable navigation state, and
site-owned search extensions, with no required migration from 1.0.0.

### Added

- A committed `OinkSidebar` disclosure API with late-consumer readiness and
  optional site-owned persistence, shared by clicks, cached-path hydration,
  and responsive aside relocation (#41).
- A query-aware `OinkCommandPalette.registerSearchTail` hook for trusted site
  scripts, with native rendering, cancellation, and explicit focus handoff (#40).
- Every locale name shipped by Docsy now has a complete native OINK interface
  catalog at the same level as English and Chinese: 31 upstream-compatible
  locale files plus generic `zh`, with the same 194 messages in each. The owning
  checker pins that locale set and rejects missing, extra, duplicate, malformed
  plural, placeholder-drifted, hidden-bidi, and unreviewed English-fallback values;
  the old mechanical `--sync` fallback path is gone. The runtime check uses
  the concrete `zh-CN` locale for non-default generic `zh`, preserving the
  0.160.1 floor; Hugo 0.160.x cannot resolve bare `locale: zh` in that
  base-plus-regional-catalog configuration, while 0.161.0 and newer can.

### Fixed

- Sidebar readiness now waits for cached-path hydration and shell relocation,
  including DOMContentLoaded listeners registered after the disclosure API.
- Pending Palette actions block entry into native choice menus until they
  settle, preventing a stale action from closing an unusable choice view.
- Collapsed right-side TOC panels leave the focus order and accessibility tree;
  focus transfers between the hide and restore controls, while relocated aside
  contents remain usable in the mobile sidebar.
- Group-only navigation supports parent, fold, and child keyboard movement;
  previous/next page shortcuts continue to skip non-link group labels.
- Mobile drawer focus trapping excludes inert and hidden descendants, so a
  folded final group cannot let Tab escape into the document.
- Image Zoom no longer inserts hidden preview instructions into copied article
  text or rich-text fragments. Buttons retain the image description and localized
  action in their accessible names; authored images and captions are unchanged.
- Explicit root-menu exclusions now apply to self-root sections as well as
  top-level sections; the current linkable root remains a location marker (#43).
- Hidden sidebar content is isolated from focus and assistive technology,
  while desktop hover restore and mobile drawer transitions remain usable (#41).
- Pointer-focused reading containers stay quiet after unrelated keys; keyboard
  focus and the skip-link destination retain visible indicators (#44).
- Divider sections retain their child navigation and Print content, with no
  dead links for unpublished group indexes. Cached group navigation remains
  usable without JavaScript, and explicit trees resolve under bilingual
  subpath deployments (#42).
- A breadcrumb crumb standing for a generated taxonomy page now shows the same
  localized label the taxonomy head renders (`标签`, `作者`) instead of Hugo's
  English plural title.
- Cached sidebars now key reusable markup by language, navigation root, and the
  page-effective layout settings that change their output. A Book page with
  page-specific headings bypasses the shared cache, while every cached tree
  remains visible without JavaScript. Initial active-path hydration also
  suppresses its own transitions, so accessibility checks never sample a
  low-contrast intermediate state.
- Dedicated Docs and Blog Print output no longer renders the site navbar or
  interactive theme initialization. All dedicated Print surfaces now contain
  only the static document and the runtimes that static content requires.
- Plain page Print and overlapping Book Print aggregates no longer race on the
  page's `tdBookAggregate` Store flag. One per-page cached coordinator now
  renders and exposes the distinct plain and Book variants in a fixed order;
  page-local and aggregate tabs keep their original IDs as well.
- Invalid `book-toc drafts` input now keeps the documented default after its
  warning instead of assigning the rejected value back to the renderer.
- Redoc local specification paths are consistently rooted under `static/`.
  Leading and non-leading slash forms resolve to the same URL under both root
  and subpath deployments; valid remote HTTP(S) URLs remain unchanged.
- A non-string Landing `preview.source` now warns and omits only that section
  instead of continuing into a string operation and aborting an ordinary
  preview build.
- `params.ui.scroll_spy` and the page-level `scroll_spy` override no longer
  emit an unused patch runtime. OINK's normal shell runtime already tracks the
  active outline heading. Both keys remain accepted as quiet compatibility
  no-ops throughout 1.x and may be removed only in a future breaking release.

### Changed

- Taxonomy pages (`/tags/`, `/categories/`, `/authors/`, `/series/`) are no
  longer a row of filter chips. Both levels share one head: the taxonomy page
  opens with the whole-taxonomy glyph in a tinted tile, the localized name,
  and a term count; a term page opens with the term's title and its localized
  page count (`ui_taxonomy_pages`, using each locale's CLDR plural forms), plus
  a kicker back to the taxonomy where no breadcrumb renders. Under the head
  the taxonomy page lays its terms out as a grid of one-line cards, most-used
  first: the term glyph (an author's small portrait), the term, its page
  count, the whole card a link. The rail on taxonomy and term pages now leads
  with a taxonomy switcher (`ui_taxonomies_title`): one row per declared
  taxonomy with glyph, name, and term count, linking to its index page, the
  current one marked. A taxonomy page scopes its clouds to the whole site and
  omits its own; before, its rail was empty because the clouds counted only
  descendants of the taxonomy page itself. The "All" chip and
  `shell/taxonomy-filter.html` are gone; term pages stay row lists.
- Rendered-output and namespace checkers build a fresh strict fixture by
  default; an explicit `--public` is now the only reuse path. Every
  checker-owned Hugo subprocess has a 120-second ceiling, while duplicate
  warning-fatal builds were reduced from one per invalid row to one named
  canary per validation family. The measured suite fell from 735 Hugo calls
  (305 strict) to 614 (184 strict) without dropping per-case diagnostics or
  fallback/output assertions.
- Maintainer validation uses path-independent sibling Make targets. Confirmed
  unused Store flags, translation keys, and duplicate checker code were removed
  without shrinking compatibility partials, search providers, or migration
  tooling.

## [1.0.0] - 2026-08-29

OINK 1.0.0 declares the current component, configuration, content, output, and
maintainer contracts stable. This entry rolls up every theme change after
0.8.0; upgrading from 0.8.0 requires no content or configuration migration.

### Fixed

- Single-page Print keeps the same page-local heading and footnote IDs as the
  ordinary HTML page. Multi-page section and whole-Book Print continue to add
  source-page namespaces, so repeated anchors remain unique in aggregates.
- Book sidebar numbers no longer shrink, clip, or wrap when a long title uses
  the remaining row width. The owning checker now guards both the layout rule
  and its compiled CSS.

### Changed

- The Hugo Module and its module-mode CI fixture now use Go 1.27, matching the
  official Hugo Themes update workflow. The intervening 0.8.2 release lowered
  the directive to Go 1.26 for the previous upstream builder; moving it back to
  1.27 changes module admission only, not templates, assets, or rendered output.
- CI uses one pinned Hugo Extended 0.165.0 toolchain for theme, publication,
  site, and browser checks. Hugo Extended 0.160.1 remains the declared consumer
  compatibility floor rather than a second CI matrix leg.
- The project README now leads with OINK Starter, records the capability and
  compatibility boundaries, links representative production sites, and
  explains the architectural boundary from Docsy.
- Hugo Themes gallery media now uses optimized 3:2 landing-page captures. Theme
  metadata uses the OINK wordmark, expands discovery tags and features, and
  records Docsy as the Apache-2.0 original.

## [0.8.2] - 2026-08-29

### Fixed

- The Hugo Module now declares Go 1.26 instead of 1.27. OINK contains no Go
  source and needs no 1.27 language or module feature; the lower directive lets
  the official Hugo Themes builder import the release under its pinned Go 1.26
  toolchain with `GOTOOLCHAIN=local`, without changing theme behavior or the
  Hugo Extended 0.160.1 compatibility floor.

## [0.8.1] - 2026-08-29

### Fixed

- Single-page Print keeps the same page-local heading and footnote IDs as the
  regular page. Only multi-page section and whole-Book aggregates add a source
  page namespace to avoid collisions between repeated anchors.
- Book sidebar numbers stay atomic when the title wraps: the fixed number cell
  no longer shrinks, clips, or inherits overflow wrapping from a long title.

### Changed

- Continuous integration now installs one pinned Hugo Extended toolchain,
  0.165.0, for theme, publication, site, and browser checks instead of running
  the theme suite across a Hugo version matrix. The declared 0.160.1 consumer
  compatibility floor is unchanged.
- The project README now leads with OINK Starter, the current capability and
  compatibility matrices, representative production sites, and the explicit
  architectural differences from Docsy. Hugo Themes gallery media now shows
  the 0.8 landing page at the required 3:2 sizes with a smaller indexed-PNG
  footprint.
- Theme metadata uses the OINK wordmark, expands its discoverability tags and
  feature list, and records Docsy as the original Apache-2.0 theme.

## [0.8.0] - 2026-08-27

### Added

- Opt-in static backlinks (knowledge-graph proposal, stage G1): with
  `params.ui.backlinks: true` — or the prefix-free front matter key
  `backlinks`, which a section can cascade — every page lists the pages
  that link to it as an aside group in the right rail, beside the table of
  contents and the taxonomy clouds: what is on this page, what points at
  this page. The group wears the rail family's head, icon, and metrics, is
  expanded by default, shows the first eight entries, and folds the rest
  behind a native details disclosure so a heavily referenced page cannot
  swallow the rail; each entry carries its source's description as a hover
  title, and below the `xl` breakpoint the group moves into the sidebar
  drawer with its siblings. The per-language reverse index derives at
  build time from ordinary Markdown links and `ref`/`relref` in raw
  source: fenced and inline code are stripped first, duplicate references
  merge into one edge, self links, external links, and same-page anchors
  never count, fragments drop for page identity, and languages stay
  isolated. No runtime, no new syntax; the group renders only when pages
  actually link in, sorted by stable page path. The per-page Markdown
  output carries the same list through the same shared resolver; RSS and
  the print output format omit it like the rest of the rail. Unresolvable
  destinations are dropped silently — a documented gap, not a link
  checker. An invalid value warns, falls back to off, and fails
  `--panicOnWarning`. `bin/check-backlinks.py` owns the contract.
- Opt-in `NAVJSON` output format: a machine-readable navigation tree
  (`navigation.json`), one file per language at the language root, enabled
  through the site's `outputs.home`. The tree serializes the same authority
  chain the sidebar and pager read — the explicit `data/docs_nav.json` tree
  for docs/book sections when it exists, the weighted content tree
  everywhere else — with child selection shared through the new
  `shell/nav-children.html` partial the flattened reading chain also
  consumes. Array order is the contract; `weight` is never serialized.
  Manual-link placeholders appear as `external`/`link` nodes the way the
  sidebar shows them; dividers and never-rendered pages are omitted with
  their children kept. The format owns `schema/nav.v1.schema.json` (a
  hand-authored, versioned contract artifact outside the generated
  configuration schemas' drift gate), and `llms.txt` lists the file for its
  own language. `bin/check-agent-indexes.py` validates schema compliance,
  URL resolution, language isolation, determinism, the explicit-tree order
  (manual links included), and that the docs subtree flattens to exactly the
  LLMSFULL bundle's page sequence — two template paths, one authority.
- Opt-in `LLMSFULL` output format: a per-top-level-section full-text bundle
  (`llms-full.txt`) for agents, concatenating the same semantic Markdown as
  the per-page output in sidebar reading order, one file per language. A
  section enables it in its `_index` front matter `outputs`; the theme never
  adds it to a site's output set. Enabling it below the top level warns and
  emits nothing, so ordinary preview keeps working while `--panicOnWarning`
  blocks publication. `llms.txt` lists the enabled bundles for its own
  language. `bin/check-agent-indexes.py` owns the contract: language
  isolation, source integrity, weight order, per-page equivalence,
  determinism, discovery, and the nested-section negative case. The per-page
  Markdown body moved into the shared `content/markdown-document.md` partial
  (byte-identical output, proven by the unchanged markdown goldens) so the
  two outputs cannot drift apart.

### Fixed

- A `data/docs_nav.json` node without a `children` key crashed the build
  with a reflection error from inside the sidebar walker. Authored data
  degrades instead of erroring: a childless node now renders as the leaf it
  is.

## [0.7.1] - 2026-08-26

### Security

- Swagger UI no longer contacts the online validator. The vendored bundle
  defaults `validatorUrl` to `https://validator.swagger.io/validator` and
  only skips it for localhost spec URLs, so every deployed `swagger` page
  quietly sent its spec URL to a third party -- against the theme's
  zero-implicit-network promise. The initializer now pins
  `validatorUrl: null`, and it moved out of the shortcode's inline
  `<script>` into the stable `js/chunks/swagger-init.js` chunk
  (one initializer per page, any number of containers).
- The two configured URL surfaces that bypassed the shared URL policy now go
  through it: `params.ui.page_context_menu.links` entries and
  `params.url_latest_version` used to reach `href` via `safeURL` unchecked,
  so a `javascript:` URL in site configuration rendered as a clickable
  script. Both now warn and drop an unsafe link; custom links also skip
  entries without a string, non-blank name or a string URL, a non-array
  `links` value warns and is ignored, and the menu separator only renders
  when a valid link survives. The archived-version banner additionally
  HTML-escapes the URL at its `safeHTML` sink -- the shared policy clears the
  scheme and host, but a quote in an otherwise valid URL would still break
  out of the attribute without escaping.
- Landing hero `media.ratio` and `media.max_width` were interpolated into a
  `safeCSS` style attribute unvalidated, so front matter `sections` -- an
  author-level input -- could inject arbitrary CSS with zero warnings.
  `ratio` now accepts exactly two `<number>(fr|px|rem|em|%)` tracks (the
  documented `'1fr 240px'` shape), `max_width` a plain CSS length; anything
  else warns and is ignored.

### Fixed

- Invalid configuration values warn and fall back instead of stopping an
  ordinary build or silently emitting broken output, per the diagnostics
  contract. `blog_index_size`, `sidebar_expand_levels`,
  `sidebar_menu_truncate`, and `offline_search_summary_length` crashed
  `hugo server` on a non-numeric value; `sidebar_width_min/max` accepted
  CSS-injection text (emitted as `ZgotmplZpx`) and negatives with zero
  warnings; `blog_index_columns`/`section_index_columns` fed fractions into
  CSS `repeat()`; `sidebar_item_overflow`, `sidebar_menu_foldable`,
  `print.toc`, `sidebar_cache_limit`, `print.section_break_wordcount`,
  `offline_search_max_results`, and `blog_index_size: 0` changed behavior
  silently. All of them now resolve through the shared validator (a new
  `int` kind checks the whole-number lexical form and casts through float so
  the value is read as base-10 -- Hugo's string-to-int cast is base-0, which
  would read `010` as octal 8 and overflow-error on very long input), a min
  above its max falls back to the 220/480 pair, and every
  case is in the check-params invalid matrix (warn on normal builds, fail
  under `--panicOnWarning`).
- Asciinema, ReDoc, and Swagger respect the output contract. Their
  shortcodes rendered the full interactive component into every output:
  page Markdown/LLMS carried `td-*` markup and JSON config, RSS the same,
  print rendered dead containers -- and a page-level print output loaded the
  full player runtime. All three now read the output format like the other
  sixteen gated shortcodes: Markdown and RSS get a plain link line, print a
  static labelled link, and only interactive HTML registers the runtime
  flags (scripts.html additionally gates the three runtime loads on the
  interactive output, since a Page Store can carry values across a page's
  output renders). The asciinema numeric parameters (`speed`, `startAt`,
  `cols`, `rows`, `idleTimeLimit`, marker times) validate lexically and
  warn instead of failing the build on author input, and the cast/spec URLs
  of all three now pass the shared URL policy. Covered by a new
  `fixtures/media-embeds` fixture with HTML/print/Markdown/RSS goldens and a
  four-state component check with runtime absence assertions.
- The landing capabilities `rules` bars now render at their authored widths:
  the template emitted `--w` per bar but the stylesheet hardcoded the
  fallback rhythm and never read it. Widths validate as CSS lengths (bad
  entries warn and keep the default), `rules` must be an array, and the
  capabilities `columns` and marquee `rows` counts validate as whole numbers
  instead of crashing the build on a bad string.
- The generated configuration schemas match what Hugo actually parses. The
  hugo.yaml reader kept trailing inline comments inside scalar values, so
  eleven defaults shipped as comment-contaminated strings (`print.toc` was
  the string `"true # section print views..."` instead of boolean `true`),
  and four comment blocks attached to the wrong key. The parser now strips
  unquoted trailing comments, the misattached blocks are separated, and the
  front matter schema no longer advertises keys read only by migration
  warnings (`release`, `upstream_attribution`, `downstream_modified`) or the
  navbar menu-entry `columns`; regeneration self-checks these invariants so
  the drift gate cannot re-approve the bug it compares against.

### Changed

- The shared-scenarios checker survives a wedged Hugo instead of spending a
  run on it. Hugo can deadlock under `--panicOnWarning`: the panic is raised
  while the warning logger still holds its mutex, the lock is never released,
  and the next goroutine to reach the logger blocks forever
  (gohugoio/hugo#9380, fixed in 0.92.0 and seen again on 0.164.0 and
  0.165.0). It is a scheduling race, reproduced once in 240 local runs at
  `GOMAXPROCS=2` and never at higher parallelism, which is why it read as
  noise: it passed on the same commit forty minutes earlier and again on a
  rerun. The per-build ceiling drops from ten minutes to two -- still roughly
  twenty times the slowest build on a cold CI cache -- and a build that wedges
  is retried once, loudly, naming the command. A build that wedges twice still
  fails the run, because a timeout that reproduces is a result rather than
  noise, and a timeout is not a return code, so retrying one cannot weaken
  what the case asserts. The ten-minute ceiling did not cause any of this; it
  revealed it, because a six-hour hang reads as a stuck runner while a bounded
  one reads as a bug.

## [0.7.0] - 2026-08-25

### Added

- A Mermaid diagram can be opened at its own size. Mermaid never overflows a
  narrow column, it *shrinks* to fit it, so `overflow-x` never offered a way
  back: on a 390px phone the sequence diagram in the theme's own
  documentation rendered at 35% of its natural width, with 14px labels
  arriving as five. Hovering a diagram -- or reaching it with the keyboard --
  now reveals a control in its corner that renders the diagram a second time
  into a dialog at full size, panned by dragging, zoomed with the wheel, a
  two-finger pinch, or `+`/`-`, and reset with `0`. A diagram that would have
  to shrink below half size to fit opens at 1:1 at its starting corner
  instead of as a thumbnail, because a fitted view of an unreadable diagram
  is the problem, not the fix; zooming back out always reaches the whole
  diagram, however large it is. Nothing is downloaded for it, there is no
  switch to set, and the viewer is its own dialog rather than a second mode
  bolted onto Image Zoom's.
- A theme color. `params.ui.theme_color` takes a `#rgb`/`#rrggbb` hex and
  tints the shell's accent *grounds*: the selected sidebar row and the greyed
  ground its neighbours take under the pointer, hover washes, the outline pill
  and its travelling rail and dot, tag and chip hovers, a content card's
  hovered edge, a share button's hover fill, text selection, focus rings, and
  each root's mark in the sidebar switcher. Ink that belongs to the shell
  rather than to the prose follows it as well -- the outline anchors the
  viewport is standing over, and a Book chapter's headings under the pointer
  or keyboard focus. It deliberately leaves the reading surface alone -- prose
  links, external URLs and inline code keep the brand palette in every section
  -- so a colored section is a quiet signal of place rather than a recolor of
  the text.
  Front matter `theme_color` overrides the site value per page, and a section
  root writes it into its `cascade` to give a whole section its own identity,
  the way a site keeps a navy Docs beside a violet Blog. The optional
  `theme_color_dark` carries the dark palette; when omitted the dark accent
  derives by lightening the light color toward white in 4% steps until it
  reads AA body text on the theme's dark canvas, so a derived palette is
  never unreadable. Hovers derive by the same lightening move.
  The implementation is one head-emitted `style` element declaring three
  custom properties -- `--td-accent`, `--td-accent-rgb`, `--td-accent-hover`
  -- which every accent ground already resolves through. With neither key set
  the head carries no style element at all; an invalid value warns and keeps
  the default palette; a `theme_color_dark` with no `theme_color` to pair with
  warns and is ignored, so a page is colored in both modes or in neither; and
  the emitted block is formatted from parsed integer channels only, so no
  author text can reach the style element. The theme also
  reads the chosen colors against its own canvases: a palette below AA body
  text (4.5:1) still ships, but warns with a suppressible id, so the
  publishing gate catches an unreadable accent while a deliberate palette
  stays one config line away.
- `params.ui.fonts` reaches the theme's seven typography roles from
  configuration. A site that wants a different face no longer needs to mount
  SCSS or add a stylesheet: `ui` is the main face, and because
  `--td-body-font-family` and `--td-heading-font-family` resolve through it,
  one line moves chrome, prose and headings together. The other keys --
  `body`, `heading`, `code`, `display`, `meta`, `print` -- narrow from there.
  The key names faces and never loads them: a family must be one the reader
  already has or one the site declared in an `@font-face` of its own, so a
  normal build still downloads nothing and every list should end in a generic
  family. Values are gated to plain font family syntax -- quoted names, bare
  identifiers, a leading hyphen, and names spelled in any script -- and the
  emitted `:root` block is rebuilt from the matched parts. A boolean, an
  unknown role, or an unsafe value warns and is dropped on its own, leaving
  the rest of the map in force; a site that sets nothing gets no style element
  at all. The block renders after the stylesheet, which is what lets an
  authored face outrank the `params.ui.typography` preset at equal
  specificity.
- An opt-in `BookManifest` output records the existing Book sequence, stable
  page/heading/numbered-object targets, per-page HTML and Markdown, and xrefs
  without guessing publication metadata or changing default builds. The theme
  repository now ships generic `book-epub.py` and `book-pdf.py` publication
  steps plus EPUB/PDF artifact checkers. EPUB packaging consumes the same
  whole-Book Print semantics through pinned Pandoc and EPUBCheck gates; PDF
  rendering uses an explicit Chrome/Chromium binary, a temporary loopback
  server with a script-blocking Content Security Policy, offline-by-default
  resource validation, A4 output and CSS page numbers. Missing, out-of-tree,
  and remote resources fail unless an explicit opt-in applies; that opt-in
  permits only passive HTTP(S) media, never local-file schemes or remote
  scripts. Existing artifacts are never replaced implicitly.

- One media-result contract behind every resolved image. The content
  resolver, the representative (featured) resolver, and Landing media now
  answer "where is it, how big is it, can Hugo process it" in one shared
  shape (`_funcs/media-result.html`) instead of three private ones. Landing
  items gain from it directly: an `image:` or image `icon:` that names a page
  bundle or global asset resolves to that resource and ships its intrinsic
  `width`/`height` -- an explicit authored pair still wins verbatim, and only
  as a pair, while static files and remote URLs never pretend to carry
  metadata they did not provide. The full `fig` source form is now pinned as
  a numbered container whose parameters deliberately exclude processing;
  a processed numbered image is a native block image with `num`.
- Generated configuration schemas. `bin/generate-config-schema.py` projects
  `schema/site-params.schema.json` and `schema/front-matter.schema.json` from
  the two existing authorities -- `hugo.yaml`'s defaults with their comment
  documentation, and `check-params.py`'s template read-point scan -- for
  editor completion and hover help. The schemas are generated artifacts,
  never a second configuration authority: CI regenerates them and fails on
  drift, and the front-matter schema deliberately carries no type constraints
  because several keys accept a bare-boolean opt-out beside their site type.

### Changed

- A `mermaid` fence renders through a figure, not through the code block's
  `<pre>`. It keeps its source in a `<script type="application/json">` beside
  an empty stage -- the shape `echarts` and `infographic` already use -- and a
  runtime owns when the diagram is drawn. That is what makes the three
  entries around this one possible: the source is still readable after
  Mermaid has run. The diagram is now centred, and the code frame it never
  earned is gone: Mermaid emits `width="100%"` with a `max-width` at the
  diagram's own size, so anything narrower than the column used to sit
  against the start edge with up to 300px of empty bordered box beside it.
  There is deliberately no alignment attribute; a diagram is a figure, and no
  reader wanted one flush right. Markdown, RSS and Print carry the source
  block that `echarts` and `infographic` already emit there -- Print had been
  carrying a `<pre class="mermaid">` no runtime ever reached, set to
  `font-size: 0`, so a printed diagram was a blank gap. A page whose Mermaid
  asset fails to arrive falls back to the same source block rather than to an
  empty figure.
- Switching colour scheme re-renders the diagrams instead of reloading the
  page. The old runtime reloaded on every theme change on any page holding a
  diagram, citing a Mermaid limitation from the 8.x era; Mermaid 11
  re-initializes cleanly, and the stage holds its height across the swap so
  the page does not collapse under the reader.
- Book numbers and captions read in the prose face. The sidebar chapter number
  and the in-prose `Figure`/`Table`/`Equation`/`Example` labels were set in the
  bundled `IBM Plex Mono`, which ships a Latin subset only: a Chinese label
  split across two faces mid-sentence, the digits in Plex and the character in
  whatever monospace fallback the reader had. They now inherit the surrounding
  face and keep their weight, with `tabular-nums` holding the sidebar column
  aligned. A Book no longer carries typography of its own; it reads as Docs
  does, and a site that wants technical labels back sets them from its own
  stylesheet.
- First-party browser behavior now publishes as stable capability chunks under
  `js/chunks/`; page flags select script tags instead of creating one
  concatenated bundle for every feature combination. Execution order and the
  fixed action/core layers remain unchanged, while cache identities grow with
  capabilities rather than with `2^N` page combinations.
- Font Awesome's compiled distribution is a separately fingerprinted
  `scss/fontawesome.css` resource, loaded before the consumer-specific main
  stylesheet. An ordinary theme or site CSS edit no longer invalidates the
  vendor bytes. Fingerprinted URLs make immutable caching safe when the
  deployment host supplies an appropriate cache policy; the theme does not
  claim control over host response headers.
- Visual checker ownership follows the rendered surface: geometry, computed
  color, sizing and spacing assertions live in the documentation site's
  Playwright suites, while source checkers keep forbidden-input and
  non-observable topology contracts. This removes brittle CSS-value grep from
  the theme gate without weakening browser coverage.
- Whole-Book Print propagates child mathematics to the aggregate KaTeX asset
  gate. Print code children inherit paper-edge wrapping, Bootstrap column
  resets are scoped to direct `.row` children instead of matching KaTeX
  `col-align-*`, and numbered equations use the full paper width with their
  caption below. Chrome 131+ also receives centered CSS page numbers. These
  fixes came from rendered EPUB/PDF publication review and leave screen layout
  unchanged.
- Google Analytics is limited to interactive HTML output; Print and machine
  outputs no longer request analytics during rendering or packaging.
- Inline code is crimson ink, not a grey pill. Following Blowfish, prose
  `code` reads in a semibold monospace crimson on a hairline wash -- an order
  of magnitude lighter than the old tint, enough that a run of adjacent tokens
  in one table cell stays countable without turning the paragraph into a field
  of lozenges. Crimson rather than a blue, so a page dense in identifiers
  reads as code and prose instead of code and links. Bold code
  (`` **`code`** ``) deepens within the same crimson: staying inside one hue
  keeps it emphasis rather than a second category. `--bs-code-color` joins the
  same family, so Landing narrative fields agree with prose. None of it
  follows a theme color -- code ink is a reading convention.
- The sidebar root switcher draws each root's mark in that section's own
  theme color. It is the one place a reader compares the sections against
  each other, so it is the one place the colors appear side by side; the
  labels stay body text, and the navbar keeps a single resting tone and picks
  up the current section's accent only on hover.
- The selected sidebar row reads as the theme color instead of as grey. At
  10% even a saturated violet renders as a warm neutral, so the accent ground
  moved to 14% in light and 16% in dark. Where accent ink sits on a wash of
  the same accent -- a hovered solid badge, the outline pill -- the readable
  pairing is tighter than the page canvas suggests, which is what the shipped
  palettes are tuned against.
- Taxonomy chips are quiet at rest and light up on the pointer. The solid
  slug fill became a pale neutral ground with muted ink, and hover glides the
  whole chip into the section's accent instead of the fixed copper it used
  before.
- The series strip is one disclosure the width of the bar. The whole row
  toggles rather than the part counter alone, the text caret became the
  theme's own chevron parked at the end of the row and rotating on open, the
  member list starts at the bar's leading edge instead of hanging off the
  counter, and each member is a full-width target with its ordinal drawn by
  the link, so a row is clicked rather than a word. The term link stays a
  sibling of the disclosure -- a focusable descendant of a summary is a nested
  interactive control -- and is laid over a ghost copy of its own text that
  reserves the width inside the summary.

- Link hover leaves the muted navy for a vivid azure. The resting color is
  unchanged; the hover target moves from a half-step within the navy to
  `#1d6fc4`, the Tailwind move where saturation does as much of the work as
  lightness, held at the brightest step that still reads AA body text on the
  sky canvas (4.62:1) and the white surfaces (5.09:1). The 150ms glide on the
  shared colors curve, and the dark palette, are unchanged.
- The navbar's dropdown panels breathe in and out instead of popping. A 100ms
  fade with a 4px settle rides the shared hover curve in both directions; the
  runtime still toggles only `hidden`, with `transition: display
  allow-discrete` holding the exit and an `@starting-style` block feeding the
  entry. Browsers without discrete display transitions keep today's instant
  toggle, and reduced motion zeroes the duration tokens.
- The series strip is a panel now, not a stack of links. It is translucent over
  a blur rather than an opaque card, because a `hero` article paints its
  featured image behind exactly this band and a solid ground punched a hole
  through the picture; on a plain article the tint resolves to the page's own
  ground, so one treatment serves both. The bar carries the series' taxonomy
  icon beside its name and its part counter as a soft pill in tabular figures,
  with a hairline ruling it off from the reading order below -- on one surface,
  not a second ground stacked inside the first. Each ordinal sits at the end of
  a fixed square track, so the titles hold a straight edge where a two-digit
  part used to shove every row after the ninth to the right, and a member title
  now carries its own weight on its own element instead of inheriting the prose
  rule that thickens links in running text -- thirty-five parts read as a
  reading order rather than thirty-five shouted links. The members themselves
  became cells on one adaptive grid: `auto-fit` tracks at a readable minimum
  measure, so the same markup is one column on a phone and several on a wide
  desk with no template threshold for a particular series length, and cell
  order stays DOM order, which keeps tab order and visual order identical.
  Hover and the reader's own place borrow the two grounds sidebar navigation
  already uses for those states, so a series panel and the tree beside it agree
  about what "under the pointer" and "you are here" look like; the current
  member adds a filled ordinal and a heavier title, so the cue is never colour
  alone. A cell's margin reset is scoped through the list, because the prose
  rule that spaces `ol` items carries two classes and a type and had been
  adding 4px of rhythm to every cell that the component never asked for.
- Print expands a closed disclosure again in browsers that hide one through
  `::details-content`. Forcing `display` on the children left the subtree out
  of layout, so a collapsed series strip, file tree or callout printed as its
  summary alone.
- The sidebar agrees with itself about what being somewhere looks like. The
  row naming the section you are in was the one row that lifted to the link
  colour when selected, because nothing outranked the selected-ink rule --
  every other top-level row keeps body text and lets the selected ground say
  it. It now does the same: a place, not a link to one. The ink travels as a
  token the row sets and the link reads, so the two rules that used to express
  that intent no longer have to win a specificity contest to agree.
  Everything that answers "which section" is drawn in that section's own
  colour rather than the brand's: the mark on that row, the mark in the
  switcher's closed trigger, the tick beside the root you are in, the rail
  down an open branch, and a selected row's ink wherever it does lift. A site
  with no theme color sees the brand accent throughout, as before -- except
  the root row, which stops turning blue when you are standing on it.

### Fixed

- The Book publication job renders its PDF. It never had: `chrome-headless-shell`
  needs unprivileged user namespaces for its zygote sandbox, and Ubuntu 24.04
  -- what `ubuntu-latest` now resolves to -- restricts them through AppArmor,
  so the job aborted with "No usable sandbox" on the first run it ever had on
  a runner; EPUB packaging and epubcheck had already passed above it. CI now
  relaxes that one sysctl before rendering, which leaves Chrome's own sandbox
  on. `bin/book-pdf.py` is untouched: `--no-sandbox` would have weakened the
  render for every consumer to work around a single runner image.
- A Mermaid diagram inside a tab that is not the open one renders at its
  proper size. Docsy's `startOnLoad` ran after the tab runtime had set
  `panel.hidden`, and inside `display: none` every text measurement returns
  zero, so Mermaid wrote `max-width: 16px` into the SVG and -- having marked
  it processed -- never recomputed it; revealing the tab did not recover it.
  The theme's own Mermaid page shipped one such squashed diagram. Diagrams
  are now drawn before anything hides them, and a stage that has no box when
  its turn comes waits for one through a `ResizeObserver`, the same recovery
  ECharts already relies on here. `visibility: hidden` and
  `content-visibility: hidden` were never affected, which is why a folded
  callout was always fine.
- An image `src` that resolves to a non-image resource degrades instead of
  detonating. The resolver warned "dropping the image" and then read fields
  off the resource it had just dropped, stopping the build -- the one path
  the media fixtures never walked. It now drops to the same empty `src` the
  URL policy uses, and every invalid-media fixture newly asserts the
  ordinary build stays alive, which is what had let the crash hide behind a
  passing warning check.
- `theme_color: false` opts a page out of an inherited section color -- the
  theme's bare-boolean idiom, inherited dark half included, silent because it
  is deliberate. Every other non-hex value now warns: a numeric `0` used to
  vanish into the resolver's `default` on the way to the warning, violating
  the "non-hex warns" contract, and `true` warned only by the accident of its
  spelling. Negative fixtures pin all three shapes.
- The featured-banner heading takes its full measure back on phones. The
  page-title band reserved 5rem of clearance for the floating actions button,
  but a banner page parks that button on the artwork -- the heading below it
  was holding a 390px Chinese title to ~278px and wrapping one orphaned
  character per line. A banner heading now drops the reservation; a browser
  test measures both languages at 360 and 390px.
- CI hardening: the theme-unit matrix gains Hugo 0.165.0 (verified locally:
  strict fixture build plus every Hugo-consuming checker), `v*` tags now run
  the full suite so a release carries its own green, every job has a timeout,
  and the shared-scenarios checker bounds each Hugo subprocess -- a wedged
  build once idled a CI job for six hours before cancellation ever spoke.
- Housekeeping: dead selectors left behind by retired markup are gone
  (`.td-shell-toc__title`, the sidebar-footer language-selector wrapper, the
  retired image shortcode's `.td-figure__image`, two `.td-navbar` scopes from
  the Docsy era), SCSS entry-point comments point at the pages that exist
  today instead of a retired information architecture, and an unreachable
  test expression lost its dead branch.
- The outline's lit range reads in the section's accent, not just its cursor.
  `docs-shell.js` marks every heading the viewport stands over; those entries
  now take the same theme-color ink the rail's lit line and travelling dot
  already carry, and the cursor entry alone keeps the pill ground, so the ink
  and the line tell one story instead of two.
- The cursor pill is the same height on every outline row. The first and last
  entries trim the padding that would push the list off the body's edges, and
  the pill -- drawn inside the link box -- silently shrank with them; each
  trimmed side now compensates by the 5px the box no longer carries.

## [0.6.1] - 2026-08-22

### Changed

- The home page's navbar takes the soft boundary a hero page already had. A
  landing opens on artwork over a ruled grid, and the shell's bottom rule cut
  a hard line straight across that composition -- the one surface where the
  bar has no article column to separate itself from. `.td-home .td-site-header`
  now drops the rule and the scrolled shadow and resolves into a short wash
  below the bar instead, keeping the translucent background and backdrop blur.
  Every other surface is untouched.

### Fixed

- A pinned navbar occupies the band the shell reserved for it. Fixed rails
  clear `--td-shell-nav-h` (the 50px navbar height), and the auto-hide band
  reserves exactly that, but a pinned `.td-site-header` measured 51px: its
  bottom rule sat below the band rather than inside it. Every surface that
  pins the bar therefore started its article column one pixel under the fixed
  outline rail, so the breadcrumb row and the outline heading beside it never
  quite lined up. The header now takes `height: $td-navbar-min-height` under
  border-box sizing, with the container and nav row inheriting it, so the rule
  is drawn inside the reserved band and the two rows share a baseline again.
- A stored blog index form no longer blanks a section that publishes one form.
  `prepaint.html` writes the reader's `td-blog-index` choice onto the root
  element of every shell page, and the `html[data-td-blog-index=…]` rules
  applied to any `.td-blog-posts` they found -- so a reader who cycled to
  cards or table anywhere, then opened a section whose `blog_index_toggle` is
  off, had the one form that section emitted hidden in favour of markup that
  was never rendered: the index kept its title and description and listed
  nothing. The index now declares what it published (`data-td-blog-forms="all"`,
  emitted only under the toggle) and the reader-choice rules are scoped to it,
  so a single-form section always shows its form and a stored choice still
  governs every index that carries all three.
- The blog table's date column keeps its gap. `.td-blog-table td` sets the
  cells' padding, and an element-and-class selector outranks the bare
  `.td-blog-table__date` that declared the 1rem separating a date from the
  title beside it -- so the declaration never landed, and any locale whose
  dates run longer than the ISO default (`February 14, 2026`, `2026年01月02日`)
  rendered them butted straight against the title. Both the date's trailing
  gap and the tag column's leading one now sit on the base rule, at the
  specificity that wins.

## [0.6.0] - 2026-08-20

### Added

- The immersive blog presentation. A Blowfish-style reading page -- a
  full-bleed hero opening, no chrome but the outline, every blog component in
  its usual place below the fold -- is not a new shell or type but four
  orthogonal front-matter keys on the ordinary blog shell, written per page
  or once per section in a cascade. `featured_image` gains the `hero` mode:
  the blog baseof paints the page's resolved image as the shell's own
  decorative backdrop, masked out before the text starts, with the opening
  moved down to give it the top of the viewport -- and because the shell
  paints it, a section index opens its list under the same hero as its pages,
  which is what turns the release section into a hero-headed archive. A
  navbar over a hero renders as an overlay in normal flow, on a fading
  contrast scrim, that scrolls away with the image and reserves no height.
  Two new parameters carry the rail: `ui.toc_style: flow` swaps the
  viewport-pinned outline for a wider in-flow one that starts with the
  article and pins only on scroll -- deliberately independent of the
  hero, so a section keeps one rail whether or not each page carries an
  image -- and `ui.toc_taxonomies: false` removes the right-rail term clouds,
  with a rail left holding nothing rendering nothing at all. The flow rail's
  resting place aligns with the article's info line, or its description where
  a page has no info line, measured by docs-shell.js because a title wraps to
  an unknown number of lines; without JavaScript it starts where the article
  starts. The remaining key already existed (`sidebar_enabled`), and the blog
  shell renders no breadcrumb of its own -- see below -- so the recipe needs
  no key for it. Every switch degrades rather than errors, and nothing about
  the page's type, pager sequence, feeds, or lists changes.

- The blog article head, recomposed. Under the title: one info line -- the
  date, the localized author-and-section phrase, the word count and the
  minutes when `reading_time` is on, and, when front matter `upstream_link`
  names the material the page is derived from (the same per-page fact the
  annotation attributes), a localized *Read More* link to the original, gated
  by the shared URL policy. Then the page's
  terms as a bare badge row -- the taxonomy's name moves to the group's
  `aria-label` instead of a visible `Tags:` prefix -- then the byline: no
  label, just each author's portrait beside their name and the profile's
  one-line bio, the whole pair linking to the profile. Then the series strip,
  and the description leads the body below them. Three strings join the 32
  locales for the line (`post_word_count`, `post_reading_minutes`,
  `post_read_original`) and three leave it unused (`post_byline_by`,
  `post_posts_in`, `ui_series_next`); the reading-time chip's class gains its
  missing `td-` prefix (`td-reading-time`). List rows, cards, and term
  archives share one metadata line -- date, one localized author-and-section
  phrase, word count and minutes, and, on rows, the post's tags as trailing
  badges on the same line -- so `post_meta_by_in` and `post_meta_in` drop
  their embedded date; a card reduces the line to the date and the author,
  its own tags row carrying the rest. And because an article reads
  as a standalone piece rather than a place in a tree, the blog shell now
  renders no breadcrumb by default; `breadcrumb: true` on a page or cascade
  turns it back on.

- The featured image on the article itself. The theme resolved one image per
  page and rendered it in list rows and social cards, but never on the post,
  so authors wrote the hero by hand: across the eleven consuming sites, 559
  articles open with a literal `[![featured](...)](...)` above their first
  paragraph, duplicating the `images` value the front matter already carries.
  `params.ui.featured_image` renders it instead -- `banner` frames it above the
  title in a fixed 16:9 figure so a run of articles keeps one rhythm, `wash`
  lays it behind the article header at a tenth of its opacity, masked to
  nothing before the text starts, so a post takes a colour from its subject
  without spending any contrast on it. It draws from
  `featured-image-resolve.html` like every other consumer, so the image at the
  top of an article and the image its card carries cannot disagree, and it adds
  no runtime, no Page Store flag, and no bundle member. The default is `none`
  and blog articles are the only pages that call it, so a site that renders
  nothing today renders exactly the same bytes. Front matter `featured_image`
  turns one page or, in a cascade, one section on or off; an article with no
  image renders nothing in either mode, because a section can carry the switch
  for posts that do not all carry art.
- Multiple authors, with profiles and bylines, from one taxonomy declaration.
  `taxonomies: {author: authors}` is the entire switch -- the theme adds no
  parameter. An author's profile is the term page: `title` is the display
  name, `description` the one-line introduction, the body the long one, and
  the avatar whatever `featured-image-resolve.html` selects for that page, so
  `images:` and a bundled portrait follow the same rules an article's featured
  image follows and a bilingual profile is an `_index.zh.md` beside it. There
  is deliberately no `data/authors` second authority to disagree with the
  page. An article head renders portraits and linked names in the order the
  page listed them -- `GetTerms` preserves the front matter sequence, so
  `authors:` is both the set and the order -- a list row renders the names,
  and the blog feed declares `xmlns:dc` and emits one `<dc:creator>` per
  author per item beside the untouched site-level `managingEditor`. Names are
  separated by CSS gap rather than punctuation, because a connector word is a
  per-locale decision and there are 32 of them. A term a post names but no one
  gave a profile page still bylines: link title, initial, archive link. The
  0.4 `author:` string remains Markdown-capable where `authors` is absent;
  neither form warns about the other, and both share the article-info date.
  Because the byline is now the author surface, the generic taxonomy chip row
  skips the reserved plurals `authors` and `series` unless a site names them
  in `params.taxonomy.page_header`.
- A page-end share bar, behind `params.ui.share`. The page end had no way to
  hand an article on: a reader who finished a post could rate it, see where it
  came from, page to the next one, and comment, but the one thing a reader
  actually does with a good post -- send it to someone -- had no affordance at
  all, so every site grew its own. `params.ui.share` takes a list drawn from
  sixteen targets -- `x`, `bluesky`, `mastodon`, `facebook`, `linkedin`,
  `reddit`, `hackernews`, `telegram`, `whatsapp`, `line`, `pinterest`, `weibo`,
  `chatgpt`, `claude`, `email`, and `copy` -- and is empty by default; a section
  cascade scopes the bar to the tree that wants it, a page's own list replaces
  the inherited one, and `share: false` opts one page out. An unknown target
  warns and is dropped. Only a regular page renders the bar -- a list, a term,
  and the home page have no single thing being shared -- and print, Markdown,
  and RSS carry none of it.

  Each entry is the endpoint that platform itself documents, and they disagree
  about how a permalink and a title reach a compose box, so the catalog names
  the shape rather than repeating the argument order: the URL alone, the URL
  and the title as separate parameters, the title before the URL, one merged
  `Title URL` string for a plain-text compose box, Pinterest's pin (whose
  `media` image comes from `featured-image-resolve.html`, so a pin and the
  page's own social card cannot disagree), and an assistant prompt naming the
  permalink. `chatgpt` and `claude` are that build-time permalink and nothing
  more -- not the `open_chatgpt` / `open_claude` actions the runtime rewrites
  to the live browser URL, which is why those stay behind
  `page_context_menu.assistant_links` and these two do not. Discord is absent
  on purpose: it publishes no share-intent URL at all, so `copy` stands in for
  it rather than the theme guessing at a private scheme.

  The bar itself is one centred row of rounded-square tiles, each on a quiet
  tint of its own that floods with the theme colour under the pointer: no
  heading over it, and no rule of its own, because whatever follows it at the
  page end already draws the hairline that closes the article. The name it does not show lives on the
  group's `aria-label`, so it is still announced as Share.

  What the bar does *not* do is the reason it can exist here at all. There is
  no share count, no platform SDK, no iframe, and no third-party script or
  stylesheet, which is what those three normally arrive as: one request per
  page to a company the reader never chose, on every page, whether or not
  anyone shares anything. Every target is a plain `<a href>` intent link
  carrying only the page's own permalink and title, with no campaign
  parameters attached, plus one local copy button. Nothing is fetched when the
  site builds or when the page loads; the only request a share can cause is
  the navigation the reader starts by clicking. A build with every target
  enabled passes `bin/check-output-security.py` with no `--third-party`
  allowance, and `bin/check-shell.py` now proves that on each run.
- `copy_link`, a built-in action that copies the page's canonical URL. The
  share bar renders it, and because it is a registry action rather than a
  widget the Command Palette carries it on every page of every site -- the
  half of the share bar that turns out to be useful even where no bar is
  configured.
- Upstream attribution in the page annotation. A site that vendors third-party
  documentation had to reimplement the notice itself: the two keys OINK
  shipped, `upstream_attribution` and `downstream_modified`, rendered a bare
  link and a fixed sentence, so every consumer wrote its own partial with the
  project name, copyright, and licence hard-coded and untranslatable. The
  annotation now resolves its lines from front matter through
  `annotation-items.html` and renders one attribution line that names the work,
  the copyright, the licence, and whether the page was changed, each linked and
  each translated. `upstream_modified` adds no second line: the verb carries
  the indication the licence asks for -- material is credited, or *adapted
  from* its source -- and the credit gains a link to the page's commit history.
  `upstream_link` is the one per-page fact; `upstream_name`,
  `upstream_copyright`, `upstream_license` (an SPDX identifier resolved
  through the new `data/licenses` table), `upstream_notice`, `upstream_ref`,
  and `upstream_modified` resolve from site params, the `data/upstreams` entry
  named by `upstream_source`, or the page, most specific last -- so a vendored
  tree declares its constants once in a cascade and each page adds a line.
  Because the constants normally cascade, a page inside such a tree that
  carries no `upstream_link` warns and emits no attribution;
  `upstream_link: ""` is the deliberate opt-out. An incomplete attribution or
  unknown SPDX identifier likewise warns and emits no legal notice, while a
  non-boolean `upstream_modified` warns and falls back to unmodified. Strict
  builds reject each warning with `--panicOnWarning`.
- A translation notice. `params.ui.translation_notice` takes the language code
  of the authoritative version; a page in another language that has a
  translation there says so and links to it, and `translation_notice: false`
  opts out a page written natively in this language. No front matter is needed
  for the common case. It is the annotation's one inferred line, so it is the
  one that carries a guard: a page with no authored text of its own -- a
  generated taxonomy or term list, a section index that is only a title and a
  child list -- has nothing to be a translation of and never shows it. The theme names no language in the
  string, and the switch cascades, so a partly translated site scopes the
  claim to the trees where it holds instead of asserting it site-wide.
- Three forms for the blog index, and a reader-side cycle between them.
  `params.ui.blog_index: cards` renders a blog section's list page as a grid
  of the shared content cards -- `params.ui.blog_index_columns` wide, two
  between the md and xxl breakpoints, one below md -- instead of the row
  list, which stays the default; `blog_index: table` renders the whole
  section as one compact table, a row per post with the date, the linked
  title, and the post's tags right-aligned as term-page badges, horizontal
  rules only, no pagination -- the form for a section whose point is scanning
  many entries at once. A card opens with a 16:9 crop of the lead image
  through Hugo's `.Fill`, then the date and author -- then the post's tags as badges,
  each linking to its term page, then a three-line summary. The list and
  cards forms are one flat run, newest first, sharing pagination
  (`blog_index_size`) and `manual_link` external semantics; the metadata
  line's dates make year headings redundant, so there are none. Front matter
  `blog_index` on the blog root, or its cascade, overrides the site value per
  section, and `params.ui.blog_index_toggle` puts every form in the document
  with one toolbar control, left of the feed button, that cycles list, cards,
  table: all three share the current paginator slice, the published form still
  decides the first paint, a stored choice wins after it, and hidden forms load
  no images. A table published without the toggle remains a complete archive.
  Term and taxonomy pages keep the row list.
- Article series. Declaring the taxonomy -- `taxonomies: {series: series}` --
  is the whole switch: no theme parameter, no metadata file, no cover model.
  The term page `content/series/<name>/_index.md` is the introduction, and a
  `_index.zh.md` beside it makes the pair bilingual. An article names
  `series: [<name>]` and may add `series_weight` to place itself, and gets a
  strip above its body: one closed `<details>` line naming the series and its
  position -- part M of N -- that expands to the whole reading order, one
  member per line, and prints expanded. No JavaScript, no bundle member. Reading
  order is the theme's own, because a term page cannot supply it: an unweighted
  term arrives newest first, a mixed one puts unweighted members before weight
  1, and the taxonomy weight reaches neither `Page.Weight` nor `GroupByParam`.
  `series-pages.html` resolves it once -- weighted members ascending, the rest
  by ascending date, `Path` breaking a tie -- and the strip and the term page
  both read it, so they can never disagree about which article is part 2. A
  series term page therefore changes from reverse-date to reading order, which
  is the feature. A member of several series shows one strip, for the first
  term it names, and its scalar
  `series_weight` applies to every membership; a series of one shows none.
  `series` and `authors` both stay
  out of the default taxonomy chips row, since each has a surface of its own.
  A series is a reading path through articles that stand alone: numbering,
  cross-references, and aggregate output remain Book's.

### Changed

- Chrome links glide into the link color. Navbar entries, dropdown rows,
  utility and dock triggers, and the footer's text links now share one hover
  vocabulary: text and glyph fade to the link color while the soft ground
  fades in beneath them, on the 150ms Tailwind colors curve
  (`--td-shell-ease-color`) instead of a hard background swap. Every other
  anchor sitewide — article links, sidebar and TOC entries, cards, badges,
  pagers — inherits the same colors transition from the base layer, so any
  hover that changes color, background, or border glides instead of
  snapping. Reduced motion zeroes the shared duration tokens, so the fades
  collapse to instant changes there.
- A lazy image inside the zoom trigger reserves its box before it loads.
  The trigger's `fit-content` width and its image's `inline-size: 100%`
  chased each other in a circle that resolved to zero, so below-the-fold
  figures collapsed and then jumped as their images arrived; the image now
  keeps its own attribute-driven size under a `max-inline-size` clamp.
- The auto-hidden navbar keeps its slot. With `navbar_autohide` the bar no
  longer collapses into a floating overlay that reclaims its height: the
  sticky band stays in the layout in both states, so the article title and
  table of contents sit exactly where a visible navbar would put them, and
  revealing simply fades the bar in over its own band instead of covering
  content. Hero pages keep their overlay bar and ignore the policy. The
  content start line moves down a touch (`--td-shell-content-top` 2.5rem to
  2.75rem, hero offset `clamp(150px, 32vh, 360px)`), and the hero navbar is
  now solid through its control row with the wash fading in over a band
  below the bar, so the featured color never touches the search box.
- **Breaking.** Dropdown panels are one column of icon-and-title rows. The
  0.5 mega panel is retired together with its `columns` menu parameter --
  setting `columns` now emits a targeted warning and the panel keeps its
  single moderate-width column -- and menu `description` values are
  configuration data that no dropdown or drawer renders. The Home/Landing
  drawer rows adopt the docs drawer's quiet vocabulary (14px rows, soft
  hover pill, primary-dim active state), and the footline's four dock
  triggers share one 14px glyph size.
- The compact navbar keeps its tree centered and gains a phone drawer entry.
  Between lg and md the icon links sit true-centered between the brand and
  the full utility cluster -- search, version, language, theme, GitHub --
  with no menu button. Below md those utilities leave for the footline dock
  as before, and Home and explicit Landing pages -- the navbar-only
  surfaces -- add one drawer entry beside search that opens the full
  labelled menu tree. Other widths and surfaces render no drawer entry.
- Taxonomy chips wear their taxonomy. A term badge -- the article's page-end
  row, the blog meta line, cards, the table's tag column -- is now a solid
  brand chip with the label knocked out of the fill, led by a glyph that says
  which classification it names: `folder` for a category, `tag` for a tag,
  `cube` for a module, `user-pen` for an author, `book` for a series,
  `shapes` for anything else. The whole classification wears the plural of
  the same glyph -- `folder-open`, `tags`, `cubes`, `users`,
  `book-bookmark` -- on the right-rail cloud head, and only there: cloud
  chips and the term-archive filter chips stay text plus count, since a glyph
  repeated beside an announced taxonomy is noise. One partial
  (`taxonomy-icon.html`) owns the vocabulary; `ui.taxonomy_icons` still
  overrides per plural, now with either one string for both surfaces or a
  `taxonomy`/`term` map, and an unusable icon warns and keeps the built-in.
- The index metadata unit is a sentence plus a badge line. List rows and
  cards put every taxonomy's terms -- taxonomies in alphabetical order, each
  badge wearing its term glyph -- on one wrapping line under the meta
  sentence, instead of a tags-only run inside it. Cards leave out `authors`,
  already named in the sentence, and their sentence now carries the word
  count and minutes under the same `reading_time` switch that governs
  everywhere else.
- The global utilities live in the bottom bar. Version, language, theme,
  and the keyboard cheat sheet move from the sidebar footer to a persistent
  icon dock at the end of the footline, opening upward on every rendered
  footer style; the sidebar keeps only navigation. The GitHub link stays in
  the navbar and the fat footer rather than repeating in the dock, and the
  footline version trigger is icon-only while its menu keeps the full
  configured labels.
- Release facts are one URL. The 0.5 `release` map -- product, version, repo,
  tag, date, prev, checksums -- declared seven things a GitHub release URL
  already carries or the page already knows, so front matter is now
  `release_url: https://github.com/<owner>/<repo>/releases/tag/<tag>` and
  nothing else: owner, project, and tag come out of the URL, the date is the
  page's own. The card keeps the four links the URL alone can name -- the
  release, both source archives, and the repository -- and drops the declared
  checksum and comparison links; checksum tables under a note are unchanged.
  The releases index sheds its product filter and grouping
  (`release_products`, `release_group_by_product`) and simply lists every
  page of the section, two lines per entry: the parsed `project tag` -- or
  the page's own title when there is nothing to parse -- with the date
  beside it, and the description under it. The removed map and both removed
  index keys warn naming their replacement.
- Page-end order is now Share, Feedback, Annotation, Pager, Comments. Share
  leads because it is the only block that points outward, and because a reader
  who has decided to pass a page on has decided it before being asked how the
  page went. Sites that enable neither share nor feedback see no change.
- `upstream_attribution` is now `upstream_link` and needs the companion keys
  above; `downstream_modified` is now `upstream_modified`. Both old names warn
  and name their replacement, so strict builds fail without taking down an
  ordinary preview.
- `time_format_blog` and `time_format_default` now default to ISO `2006-01-02`.
  Sites that prefer localized prose dates can retain explicit format strings.
- The theme mounts `data/`, which it did not before, so the licence table
  reaches consuming sites. A site's own `data/licenses.yaml` merges over it.
- The outline's cursor pill is fainter. It shared `--td-shell-primary-dim`
  with the sidebar's current-page marker, but the outline already says where
  the reader is twice -- accent colour and the lit rail -- so the pill only
  needs a breath of tint: `--td-shell-toc-pill-bg`, at roughly half the
  shared value's opacity in both themes.

### Fixed

- The language switch no longer leaves the site. Its links were absolute
  `baseURL` permalinks, so a build viewed anywhere other than its configured
  host -- `public/` behind a local static server, a deploy preview, a LAN
  address -- sent the reader to the configured domain instead of the
  translation, while every other internal link stayed put. Language targets
  are now relative whenever all languages share one scheme, host, and base
  path, and absolute only for a site that gives a language its own `baseURL`.
  `hreflang` alternates keep the absolute form they require.
- Mounted content outside Hugo's working directory no longer leaks an absolute
  build-machine path into GitHub Edit, History, or Create Child links. A site
  may map such a source explicitly with `path_base_for_github_subdir`; without
  that mapping the three source-derived actions stay unavailable while issue
  actions continue to work.
- Invalid or incomplete upstream attribution now warns and emits no legal
  notice at all. Its source, notice, and licence URLs share the theme URL
  policy; unsupported schemes are refused, and a non-boolean
  `upstream_modified` really falls back to unmodified.
- Blog index toggles now render the table from the current paginator slice
  instead of repeating the complete archive on every generated page.
- Incomplete Algolia configuration emits no container, stylesheet, or script.
  Draw.io loads only on pages with PNG/SVG candidates, and language-neutral
  feature bundles are shared across translations.
- Page actions, pager state, language targets, and section-index children no
  longer repeat site-wide work for each consumer or scan the whole site when a
  page-local collection is authoritative.
- The outline dot no longer detaches from the accent line under fast
  scrolling. The dot was tuned to arrive before the range on purpose -- 150ms
  with a hard ease-out against the clip's 250ms ease-in-out -- so the accent
  would read as dragged behind it, but a fast scroll retargets both every
  frame and the "lead" became a visible gap between the dot and the line it
  is supposed to cap. No pair of separate transitions can close that gap:
  retargeting two curves every frame lets them drift, and mid-drift the dot
  sits pinned to nothing. The dot now has no motion schedule of its own. The
  accent is lit by the path's dash pattern, the dash's start and length are
  registered custom properties animated on the overlay, and the dot's offset
  along the same path is *computed* from those in-flight values -- start plus
  none or all of the lit length -- so the line positions the dot and it caps
  the lit line at every frame of every animation. The only thing the script
  chooses is the end: a 0/1 selector with a fast transition of its own, so a
  change of reading direction is one quick flick of the dot along the lit
  line to its other end. The script registers the three properties with
  `CSS.registerProperty` -- an `@property` rule would not survive the CSS
  minifier -- and an engine without registered properties snaps the rail
  into place, still glued. The line's own chase is retuned for the same
  reason the dot was: it moved at 250ms ease-in-out, and a fast scroll
  retargets that transition on every heading it passes, which restarts an
  ease-in-out into the slow opening of its curve each time -- the lit line
  fell whole entries behind the links the list had already coloured. It now
  moves at the base duration with a hard ease-out, which makes its progress
  up front, so every retarget advances the line at once and it stays under
  the entries being highlighted however fast the page scrolls.
- Field anchors a reader can actually derive. Every Fields entry already
  carried an id and a self-link, but the slug came from `anchorize`, Goldmark's
  rule for prose headings, which *deletes* punctuation rather than converting
  it. Field names are identifiers, and the ones worth linking to are the
  punctuated ones: `params.ui.typography` anchored as
  `#field-paramsuitypography`, `pg.exporter.port` as `#field-pgexporterport`,
  `data-*` as `#field-data-`. The anchor existed and no one could guess it, so
  in practice a parameter could not be linked from outside the page without
  first reading the generated HTML. The slug now lowercases the name and
  collapses each run of punctuation into a single hyphen, trimming what is left
  at the ends: `#field-params-ui-typography`, `#field-pg-exporter-port`,
  `#field-data`. `_` stays a word character, because configuration keys carry
  meaning in it, and Unicode letters survive, so `搜索模式` still anchors as
  itself. Names made only of word characters -- `offline_search`, `page_width`,
  `enable` -- are byte-identical to before; the anchors that change are the ones
  that were unusable. Duplicate names keep their positional `-2`, `-3` suffixes,
  and print and RSS still emit no entry anchors at all.
- Give each field description its own render scope. The scope prefixes every id
  a nested render hook generates inside a shortcode body, so it has to be unique
  per body -- and `fields` derived it from the field name, which is not: `a.b`
  and `ab` collapse to one scope, so two `field` bodies containing a code block
  emitted the same `td-code-…-fence-0` id. The scope is now the entry anchor,
  which the anchor registry has already made unique, so the one allocation
  answers both questions. Generated ids inside field descriptions change shape
  accordingly (`…-fields0---dry-run-fence-0` becomes `…-field-dry-run-fence-0`);
  they are generated, not authored, and nothing links to them.
- Show the brand mark beside a wordmark. A site that set `params.wordmark`
  rendered the wordmark *instead of* its logo in the navbar, the docs sidebar
  brand row, and the mobile subnav, with the mark demoted to a fallback that
  only appeared in the icon-mode range -- so a site whose wordmark is set in
  type, as wordmarks usually are, showed no mark at all at reading widths. The
  lockup is now the other way round, which is how a lockup degrades: the mark
  is the constant half and always renders, and the text half -- the wordmark,
  or the site title when there is none -- is what collapses when the row runs
  out of room. `td-nav-logo--fallback` and `td-shell-subnav__logo-fallback`
  are gone with the behaviour they named.
- Numbered examples frame their body. `eg` drew a caption bar and then left the
  listing outside it, so an example read as two unrelated blocks; the figure is
  now one framed unit whose caption is the header and whose body sits inside,
  with a single code block flush against the frame instead of drawing a second
  border.
- Refuse footnotes that cannot resolve. Hugo renders a shortcode body as its own
  Goldmark document, so `[^25]` in a `tbl`, `eg`, `card`, `tab`, `field`, or
  `include` body printed literally when the definition sat on the page, and
  built a second footnote list with colliding `fn:N` ids when it sat in the
  body. Both now warn and remain literal, naming the native form; strict builds
  reject the warning. A table, image, or fence carrying `{num=… caption=…}`
  keeps its content in the page document,
  where footnotes number and link like any other page footnote. Footnote-shaped
  text inside code is untouched.
- List numbered Book objects in document order. The order key was derived from
  each target's source position, but Hugo renders a position as a quoted
  string, so the `file:line:col` match never fired and every target fell back
  to its ordinal -- which counts shortcodes and render hooks separately. A
  chapter that wrote one figure as `fig` and the next in native `{num=…}` form
  therefore listed Figure 1-2 before Figure 1-1 in the list of figures. The
  quotes now come off before matching. Identity stays keyed on the ordinal,
  which is what a print aggregate -- rendering the page from a string, with
  line numbers short by the front matter -- can still match.
- Namespace footnote IDs in whole-Book print. Goldmark numbers footnotes per
  page, so `fn:1` and `fnref:1` were emitted once per chapter into the single
  print document: a book whose chapters each carry references produced
  duplicate IDs, and every backlink resolved to whichever chapter happened to
  render first. The aggregate now prefixes them with the page the way it
  already prefixed heading IDs, leaving numbered `fig`/`tbl`/`eq`/`eg` anchors
  byte-stable.

## [0.5.0] - 2026-08-18

The component API v5 release. Content written for 0.4 needs migration:
`bin/migrations/oink06.py report --sites <dir>` inventories a site and
`… migrate --site <dir> --write` rewrites it. Configuration keys renamed here
fail the build with the new name rather than being silently ignored.

### Fixed

- Keep a landing FAQ question on one line of its own. The `<summary>` is a flex
  row holding the question and the toggle glyph, so a question carrying inline
  Markdown -- code, a link, emphasis -- spread each fragment across the row as a
  separate flex item. The question is now wrapped in one element that grows and
  wraps as text. In the navbar, text that sits beside a utility icon (the GitHub
  star count, the alternate-site label) took the 1rem icon box instead of the
  menu label's size and weight, and the alternate-site label had no gap after
  its icon. The sun glyph also carried the regular weight while the moon it
  swaps with carried the solid one.
- Share the featured image a page actually shows. Hugo's `opengraph.html`,
  `twitter_cards.html`, and `schema.html` resolve their images through the
  embedded `_partials/_funcs/get-page-images.html`, which the theme never
  reached -- so a post whose image came from the theme's own resolver rendered
  a thumbnail, emitted no `og:image`, and degraded to `twitter:card: summary`,
  the small text-only card on X and no preview on LinkedIn. The theme now
  overrides that one helper, so all three metadata templates stay Hugo's while
  `featured-image-resolve.html` decides for them: one precedence, one URL
  policy, one resource lookup, consumed by the blog list, the blog row, and the
  card metadata alike. A site deployed under a subpath is fixed with it -- Hugo
  reads a leading slash as the host root and the theme reads it as the site
  root, so the rendered image and the card used to disagree, and
  `featured-image.html` re-resolved an already-resolved href into a doubled
  prefix. `bin/check-output.py` now requires a card URL to name a file the build
  shipped and `og:image`, `twitter:image`, and `twitter:card` to agree. The card
  contract is one representative image, so every source kind consistently uses
  the first `images` entry. SVG and other non-processable Resources are framed
  without calling Hugo's raster-only `Fill` operation.
- Reach the dark palettes the vendored runtimes already ship. Swagger UI keys
  its own 256-rule dark theme on `html.dark-mode`, and Algolia DocSearch
  redefines its whole `--docsearch-*` token set under `html[data-theme='dark']`;
  the theme set neither, so both stayed on their light palettes over a dark
  page -- and because `.swagger-ui` paints no canvas of its own, that left its
  body text at 1.86:1. The resolved colour mode is now mirrored onto both
  switches, at first paint and on every later toggle, rather than forking
  either vendored stylesheet. Markmap has no such palette to reach: it
  highlights fenced code with highlight.js' light-only `default.min.css` and
  renders bare token spans without the `.hljs` wrapper, so the stylesheet's own
  background never lands and eight of its ten token groups sat below AA on the
  dark canvas, the worst at 1.85:1. Those roles are mapped onto the same
  github-dark values the code blocks use, so a snippet reads the same inside a
  mind map as in a fence. `bin/check-namespace.py` records both vendor switches
  next to the asciinema `--term-*` exception and fails if either mirror is
  dropped.
- Restore readable blockquote text inside highlighted Markdown in dark mode:
  the light Chroma palette is emitted at the root so code stays legible on
  sites without dark mode, and GitHub's dark style declares `GenericEmph`
  (`.ge`) with a font style but no colour, so the light near-black `#1f2328`
  survived onto the dark code canvas at a 1.22:1 contrast ratio. The dark
  palette now carries an explicit layer reset, and `bin/check-code-blocks.py`
  compares the two palettes property by property instead of only comparing
  which selectors exist.
- Scope the landing code plate to the dark palette. The plate keeps a dark
  canvas in both site themes, but carried no `data-bs-theme`, so in light mode
  the root Chroma palette painted light-mode token colours onto it -- YAML keys
  at 2.53:1 and punctuation at 1.22:1. `bin/check-landing.py` now requires every
  always-dark landing surface to declare its colour scheme locally.
- Restore the asciinema player's palette: the 1.0 namespace sweep renamed the
  player's own `--term-*` custom properties to `--td-term-*`, so
  `asciinema-player.css` fell back to its built-in black terminal inside the
  theme's light window chrome. These properties are the runtime's API, like
  Giscus' `data-*` attributes, and `bin/check-namespace.py` now records the
  exception and fails if the theme stops setting them.

### Changed

- Build the local search index and runtime under `hugo server` by default
  (`offline_search_on_serve`), so a preview behaves like the deployed site. Set
  it false on a site large enough for the indexing cost to slow the preview.
- Move repository checks, migration utilities, and measurement tools from
  `scripts/` to `bin/`; this is a tooling-path change and does not alter the
  Hugo Module surface.
- Consolidate the theme's local implementation notes into six current
  contracts and remove prose-only contract checks that duplicated behavioral
  tests and rendered goldens.
- Load authored task-list and raw-icon accessibility repair only on pages whose
  rendered content needs it; theme-generated icons carry their own semantics.
- Keep Draw.io configuration in `#td-drawio-config`, scan content images only,
  and fetch each distinct PNG/SVG source once per page.
- Make corpus/site build tools ignore only a vendored OINK copy while retaining
  other vendored dependencies, and tolerate Git fsmonitor sockets in worktree
  snapshots.
- Move public documentation, examples, tutorials, and case studies to
  `oink.pgsty.com`. Keep the checker suite's self-contained `tests/site/` as the
  only in-repository fixture, with its content, media, layout overrides, and
  output goldens isolated from the public documentation site.

### Removed

- **Breaking.** `default_featured`, in every position it was accepted: site
  params, a section `_index.md`, and a page's own front matter. Hugo's `images`
  already spans all three levels -- on the page, through a section `cascade`,
  and site-wide as `params.images` -- so the theme kept a second vocabulary for
  a question Hugo answers. Two of the old entry points also collided with each
  other: `params.default_featured` and `params.images` were both site-wide
  defaults, but only the first quietly gave every blog row a thumbnail. Replace
  a section default with `cascade: { images: [<path>] }` on its `_index.md`, a
  page default with `images: [<path>]`, and a site default with
  `params.images`; `default_featured: false` becomes `images: []`, which drops
  the inherited default for a page or a whole section. A bundled featured
  resource still applies, and without one the site card remains the metadata
  fallback. Both legacy registries fail the build and name the replacement.
- Drop the unused `code/namespace-html.html` partial and unemitted styles for
  retired Docsy taxonomy demos/pages and article teasers, the old `.td-sidebar`
  Algolia result layout, and the superseded `.td-main` flex shell.

- **Breaking.** The `image` shortcode. Every image is now the Markdown image
  `![alt](src)`, optionally followed by an attribute line carrying `#id`,
  `num`, `caption`, `width`, `height`, `link`, `command`, and `options`. One
  render hook resolves page resources, section resources, global assets, and
  static or remote paths for markdown images, `fig`, and configuration image
  sources alike. `bin/migrations/oink06.py migrate --only image` rewrites
  existing calls.
- **Breaking.** The Prism highlighting path, `params.prism_syntax_highlighting`,
  `static/js/prism.js`, and `static/css/prism.css`. Prism could not coexist
  with the attributes this theme's code blocks are built on — `tab`, `group`,
  `value`, `num`, and `caption` all require Chroma — so any site using tabs or
  numbered examples failed the build the moment it opted in, while every site
  paid 55 KB of published assets whether it enabled Prism or not. Chroma with
  `params.highlight_classes` is the only highlighter.
- **Breaking.** The `{.filetree}` and `{.gallery}` list markers, the
  `filetree`/`filetree-file`/`filetree-folder` and `gallery`/`gallery-image`
  shortcodes, `code-group`/`code-tab`, Docsy's `tabpane`/`tab`, `doc-cards`,
  `nav-cards`, Docsy's `card`/`cardpane`, `doc-carousel`, `imgproc`,
  `readfile`, `example`, `alert`, `pageinfo`, and `details`. (`card` survives
  as the child of `cards`, with a different contract.) Every replacement is
  listed in the public
  [component contract](https://oink.pgsty.com/docs/design/components/).
- **Breaking.** `{{< badge outline= >}}`. There is one badge appearance.
- **Breaking.** `{{< book-figures kind= >}}` in favour of `book-tables`,
  `book-equations`, and `book-examples`.
- **Breaking.** The 0.x compatibility layer and the Docsy leftovers no site
  used. Gone: the 18 `_partials/home/**` adapters, `home-data.html`, and
  `outputformat.html` (call `landing/**` and read `tdOutputFormat` from the
  page store); the `td/code-dark`, `td/color-adjustments-dark`, and
  `td/gcs-search-dark` Sass shims and the never-imported `td/extra/` files;
  the Docsy community page (`layouts/community/`, `docs/community.html`,
  `community_links.html`, `params.links`, front matter `contributingUrl`, the
  `community_*` i18n keys) together with the `.td-box` box variants
  (`td/_boxes.scss`) and the paint-by-number palette classes (`td/_colors.scss`,
  `$td-box-colors`); the dead partials `taxonomy_terms_clouds.html`,
  `code/markdown-escape.html`, and `td/render-heading.html` (the remaining
  `taxonomy_terms_*` partials are `taxonomy-terms-*`); `params.algolia_docsearch`
  (fails the build naming `params.search.algolia`); the `home` data `footer`
  key as a footer source (fails the build naming `data/footer/<lang>.yaml`);
  the implicit `hero → metrics → capabilities → principles → cta` landing order
  when `data/home` has no `sections` (fails the build asking for `sections`);
  and `body_class: td-no-left-sidebar` as a second way to hide the sidebar
  (fails the build naming `ui.sidebar_enabled: false`). Build errors and
  `warnf` messages no longer point at documentation URLs of the old site
  information architecture.

### Added

- Landing section `preview`: a Markdown `source` beside what the theme
  renders from it. The rendered pane is the real renderer (`RenderString`
  through the site's hooks — callouts, `{.steps}`, adjacent-fence tabs, and
  fences all appear as on a docs page and register their runtimes); the
  source pane is Chroma-highlighted Markdown on the terminal surface. Markdown
  output emits the source as a fence; RSS omits Landing sections. Pane labels
  are theme i18n
  (`ui_preview_source`, `ui_preview_rendered`). `hero.align: center` is a
  text-only centred hero (the copy widens, the title balances; combining it
  with `hero.image` fails the build).
- Native Markdown forms for every content primitive, so most components no
  longer need a shortcode: `> [!TYPE]` callouts with optional folding and an
  `{icon=}` attribute; `{.steps}` and `{.cards}` list markers; the
  `{.fields}`, `{.matrix}`, `{.full-width}`, `{caption=}`, `{#id num=}`, and
  `{tab=}` table attributes; ```` ```filetree ````, ```` ```gallery ````,
  ```` ```echarts ````, ```` ```infographic ````, and ```` ```checksums ````
  data fences; adjacent fences with `{tab= group= value=}` for code tabs; and
  the numbered Book forms for figures, tables, equations, and examples. The
  29 remaining shortcodes are the full forms for the cases a Markdown block
  cannot express. The public
  [component contract](https://oink.pgsty.com/docs/design/components/) is the
  authoring guide.
- One block-attribute policy shared by every render hook
  (`content/attributes.html`): allowlisted keys are consumed, `class` is token
  validated, `data-*` and `aria-*` pass through, and `style`, `on*`, and
  unknown keys fail the build.
- A content migration toolkit, `bin/migrations/oink06.py`, with
  `report` / `migrate` / `check` modes. It is dry-run by default and
  idempotent; `tests/migrations/` covers it.
- `bin/check-namespace.py`: every class the theme generates starts with
  `td-`, every data attribute with `data-td-`, every CSS custom property with
  `--td-`, and every JavaScript global with `Oink`. Third-party markup and the
  documented unprefixed author markers are allowlisted; nothing else is.
- Four-state goldens (HTML, print, Markdown, RSS, `llms.txt`) over 30 surfaces
  of the fixture site, plus output-structure, duplicate-ID, bundle-graph, and
  output-security checks.
- A heading render hook of the theme's own: every heading carries its id and
  a hover-revealed self-link (`.td-heading-self-link`, label
  `ui_heading_self_link`), and heading block attributes follow the shared
  policy. Sites no longer need a `render-heading.html` that calls
  `td/render-heading.html` (that partial is gone). Print and RSS output strip
  the self-link.
- CI builds a small consumer site in Hugo Module mode (the fixture site
  mounts the theme through a classic `themes/` symlink), so module-only path
  resolution such as the `include` shortcode's `os.ReadFile` is covered.

### Changed

- **Breaking.** Configuration keys converge on three rules ahead of the 1.0
  API freeze: a boolean
  switch is the bare feature name (`ui.annotation: true`, not
  `ui.annotation.enable` or `ui.annotation_enabled` — the only `_enabled`
  suffixes left are `ui.navbar_enabled`, `ui.sidebar_enabled`, and
  `ui.sidebar_root_enabled`, whose bare names would collide with sibling
  keys); a single-key map is flattened to a scalar, and the maps that stay
  (`comments`, `ui.feedback`, `ui.page_context_menu`, `ui.dark_mode`,
  `plantuml`, `drawio`, …) also accept a bare boolean; and a front matter key
  is the site key with its `ui.` prefix dropped, without exception. Keys are
  snake_case, positive, and named for what they do; camelCase survives only
  where a value is passed straight to an external runtime
  (`comments.giscus.*`, `mermaid.*`). Every old key or shape fails the build
  with its replacement rather than being silently ignored
  (`_partials/config-legacy.html` for site configuration,
  `_partials/front-matter-legacy.html` for pages), so upgrading is a matter
  of following the build errors one by one:

  | Old | New |
  | --- | --- |
  | `offlineSearch`, `offlineSearchIndex`, `offlineSearchMaxResults`, `offlineSearchOnServe`, `offlineSearchSummaryLength` | `offline_search`, `offline_search_index`, `offline_search_max_results`, `offline_search_on_serve`, `offline_search_summary_length` |
  | `ui.showLightDarkModeMenu: "enable-only (experimental)"` | `ui.dark_mode` (`true`, or `{ enable, show_menu }`) |
  | `ui.scrollSpy.disable` | `ui.scroll_spy` (inverted) |
  | `ui.no_left_sidebar` | `ui.sidebar_enabled` (inverted) |
  | `ui.breadcrumb_disable` | `ui.breadcrumb` (inverted) |
  | `print.disable_toc` | `print.toc` (inverted) |
  | `disable_click2copy_chroma` | `ui.code_copy` (inverted) |
  | `ui.readingtime.enable` | `ui.reading_time` |
  | `ui.ul_show` | `ui.sidebar_expand_levels` |
  | `Taxonomy.taxonomyCloud`, `.taxonomyCloudTitle`, `.taxonomyPageHeader` | `taxonomy.cloud`, `.cloud_title`, `.page_header` |
  | `ui.annotation.enable`, `ui.image_zoom.enable`, `ui.keyboard_nav.enable` | `ui.annotation`, `ui.image_zoom`, `ui.keyboard_nav` (bare booleans) |
  | `ui.typography.preset` | `ui.typography` (`technical` \| `system`) |
  | `ui.pager.types` | `ui.pager_types` |
  | `markmap.enable` | `markmap` |
  | `content_width` (`slim` \| `norm` \| `wide`) | `reading_width` (`slim` \| `normal` \| `wide`) |
  | `ui.docs_root` | `ui.docs_sidebar_root` |
  | front matter `context_menu` | `page_context_menu` |
  | front matter `params.ui.image_zoom.enable` | `image_zoom` |
  | front matter `hide_readingtime: true` | `reading_time: false` |
  | front matter `hide_feedback: true` | `feedback: false` |
  | front matter `exclude_search`, `excludeSearch` | `search_exclude` |
  | front matter `assistant_links` | `page_context_menu: { assistant_links: … }` |
  | front matter `manualLink`, `manualLinkTitle`, `manualLinkTarget`, `manualLinkRelref` | `manual_link`, `manual_link_title`, `manual_link_target`, `manual_link_relref` |
  | front matter `params.ui.<key>` (any) | `<key>` |
  | `github_url` | `github_repo` (the edit, history, and issue links are derived from it) |
  | `rss_sections` | removed; it was never read |

  `ui.code_copy: false` sets the site-wide *default* only: a fence that names
  `copy` explicitly still gets what it asks for (the old key silently overrode
  an explicit author value). Every theme default is now declared in the
  theme's `hugo.yaml` with its value range in a comment (`offline_search`,
  `offline_search_summary_length`, `ui.breadcrumb`, `ui.reading_time`,
  `ui.dark_mode`, `ui.docs_sidebar_root`, `ui.sidebar_icon_policy`,
  `ui.section_index_columns`, `print.toc`, `print.section_break_wordcount`,
  `markmap`, `plantuml.enable`, `drawio.enable`, `github_branch` were
  previously template-only fallbacks), except `ui.quick_links` and
  `ui.taxonomy_icons`, whose defaults are derived and documented as such;
  the template fallbacks for `ui.sidebar_expand_levels` (2) and
  `ui.sidebar_menu_truncate` (2000) now match the declared values. The
  unloaded Docsy `click-to-copy.js` runtime and its styles are gone.
  `bin/check-params.py` enforces the key rules and the legacy-key errors.

  Rule 3 has no exceptions any more. Every `params.ui.*` setting that a page
  may override — the Docsy sidebar family (`sidebar_menu_compact`,
  `sidebar_menu_foldable`, `sidebar_expand_levels`, `sidebar_width_*`,
  `sidebar_item_overflow`, `sidebar_headings`, `sidebar_enabled`),
  `section_index`, `section_index_columns`, `lastmod_commit`, `breadcrumb`,
  `scroll_spy`, `code_copy`, `keyboard_nav`, `book_draft_banner` — is read
  through one helper (`ui-param.html`) that takes the bare key from front
  matter or a cascade (`section_index: cards`), not `params.ui.section_index`.
  Front matter never carries a `ui:` block; one that does fails the build
  naming the bare key. Front matter `page_context_menu` mirrors the site key
  (a boolean, or `{ enable, assistant_links }`), replacing the top-level
  `assistant_links` page key. The last camelCase front matter keys,
  `manualLink`, `manualLinkTitle`, `manualLinkTarget`, and `manualLinkRelref`,
  are `manual_link`, `manual_link_title`, `manual_link_target`, and
  `manual_link_relref`; `bin/migrations/oink06.py migrate --only
  frontmatter` rewrites all of these page keys.
- **Breaking.** One naming namespace. Classes the theme generates are `td-`
  prefixed (`leaf`, `has-child`, `active-path`, `is-open`, `is-active`,
  `is-hidden`, `is-disabled`, `landing-header`, `landing-nav`,
  `landing-container`, `article-meta`, `pageinfo`, `nav-*`, `taxonomy-*`,
  `ul-N`, and the landing subsystem's `oink-*` set are gone); data attributes
  are `data-td-*`; CSS custom properties are `--td-*` (`--oink-*` and
  `--term-*` are gone); the ECharts extension point is
  `window.OinkEchartsFunctions`. The site header and nav are now
  `td-site-header` / `td-site-nav` / `td-site-container` — they style every
  page, not only a landing page, and the old names said otherwise.
  `check-namespace.py` keeps it that way.
- **Breaking.** Callout labels are namespaced i18n keys (`callout_note`,
  `callout_tip`, …). The theme no longer claims bare top-level keys such as
  `note`, `example`, or `quote` that a consuming site is just as likely to
  want. All 32 locales are updated.
- **Breaking.** The `swaggerui` shortcode is `swagger`, matching every other
  multi-word shortcode name.
- Three JavaScript bundles instead of one per flag combination. `js/actions.js`
  (the action registry and its two dependencies) and `js/core.js` (Bootstrap
  and the interactive shell) are byte-identical on every page, so a reader
  crossing pages with different feature sets keeps one cached copy; only a
  small `js/page-<key>.js` varies. ECharts is its own `<script>` rather than a
  megabyte inside an uncacheable bundle, matching how every other large vendor
  runtime already shipped. The per-page bundle name is derived from its members
  instead of a hand-maintained 21-argument `printf`, so adding a runtime can no
  longer collide two different feature sets on one file name. Over the fixture
  site this is 3.2 MB of JavaScript down to 1.8 MB.
- Print output loads 7.9 KB instead of 100 KB: it keeps the action runtime its
  "click to print" control needs and drops Bootstrap, the navbar, the sidebar,
  the palette, and the scroll spy, none of which a print view can use.
- Both sidebar sources — the content tree and an explicit `data/docs_nav.json`
  tree — render through one row partial, `shell/sidebar-node.html`. The two
  walkers keep their own tree traversal; everything a reader can see is now
  written once instead of being kept in sync by a check script.
- Every shortcode validates its parameters through
  `content/shortcode-params.html`, and the contract check fails if a new one
  does not. `asciinema`, `redoc`, `swagger`, `param`, `comment`, and `steps`
  previously accepted any parameter silently.
- Build failures follow one shape: `<component>: <subject> <expectation>;
  got <value> at <position>`, lower case throughout, one preposition for the
  location, and configuration errors naming the full `params.` path. The
  contract check enforces it.
- `llms.txt` reads the configured `params.ui.docs_section` instead of a
  hard-coded `docs`, and lists documentation pages with their descriptions
  rather than only top-level sections.
- Documentation is named for its subject rather than the internal planning
  document it came from: `navigation-contract.md`, `reading-release-contract.md`,
  `landing-contract.md`, `book-contract.md`, `keyboard-nav-contract.zh.md`,
  `docs-shell-contract.zh.md`, and `migration-{navigation,components,docs-shell}.md`.
  The check scripts and JavaScript tests are renamed to match. One-time
  site-specific migration work orders are no longer published with the theme.
- **Breaking.** Open Sans is gone (18 woff2 subsets, 652 KB, published to
  every site for a print-only body face). `--td-print-font-family` keeps its
  role but follows the body role in both presets; `$td-print-font-name` and
  `$td-enable-webfonts` no longer exist. A site that wants a different face
  on paper sets the role in its own stylesheet.
- Shell motion runs on three duration tokens (`--td-motion-duration-fast`
  100ms, `--td-motion-duration` 150ms, `--td-motion-duration-slow` 250ms)
  declared in `shell/_tokens.scss`; every transition and animation of the
  shell, page actions, language/version selectors, taxonomy, skip link, and
  footer toggle draws from them, and `prefers-reduced-motion: reduce` zeroes
  the tokens instead of maintaining a per-selector opt-out list that drifted
  (12 selectors covered 42 rules; four files had no guard at all).
- `bin/migrations/oink06.py` gains a `frontmatter` transform (run first)
  that rewrites the 0.5.0 page-key renames in YAML front matter and cascades —
  `manualLink*`, `context_menu`, `hide_readingtime`, `hide_feedback`,
  `exclude_search`/`excludeSearch`, `content_width`, `assistant_links`,
  `annotation: {enable}`, and any `ui:` block (lifted to bare keys) — with
  findings for anything it will not guess at; TOML/JSON front matter is
  reported, not rewritten. Dry-run over the eleven in-house sites: 628 files,
  0 findings, idempotent.
- The giscus palettes ship as `assets/css/giscus-{light,dark}.css` and are
  published only on pages that render comments; they are also the default
  `comments.giscus.lightTheme` / `darkTheme`, so a site no longer points at
  `/css/giscus-oink-*.css` itself (those files are gone). Set a giscus
  built-in theme name or a stylesheet URL to override.
- The theme no longer uses `.Scratch`: the blog list and the search input
  use variables and the page store, and DocSearch mounts on one
  `#td-docsearch` container instead of two hard-coded ids paired with a
  `mod 2` counter. Configuring more than one search backend fails the build
  instead of warning.
- Unify the shell chrome on Font Awesome. `shell/icon.html` now dispenses one
  FA class pair per semantic name as
  `<i class="td-shell-icon td-shell-icon--<name> fa-solid fa-…">` instead of
  inline lucide SVG, so the sidebar, navbar, TOC, page actions and Command
  Palette share one icon family and one sizing model (`--td-shell-icon-size`
  sets the box; the glyph em derives from it, chevrons a step smaller). Role
  classes are unchanged, so CSS hooks and `dark-mode.js` keep working; the
  page-action menu takes its icons from the action registry, so it and the
  palette always show the same glyph.
- Refresh docs and blog typography: Inter for UI and prose, borderless inline
  code, quiet code cards with a hover-revealed Copy control, Mintlify-style
  field rows, a page-end pager of two text links, and a rule above card
  section indexes.
- `{{< fields >}}` and the `{.fields}` table produce one rendering, and every
  entry gets a `#field-<name>` anchor.

### Fixed

- The action manifest now precedes the synchronous action-registry bundle, and
  browser runtimes read the `data-td-*` names that templates actually emit.
  Page actions, Command Palette rows and search, command-only code copying,
  collapsible code blocks, localized disclosure labels, feedback identity,
  Giscus palettes, Image Zoom labels, and Asciinema timer labels therefore
  work in the rendered DOM rather than only in hand-written unit-test mocks.
- The Quick Start includes the three consuming-site Goldmark prerequisites;
  `bin/check-site-markup.py` verifies their resolved Hugo configuration.
  The content migration checker now fails closed on missing, empty, unreadable,
  or non-UTF-8 targets, and JSON front matter is parsed rather than brace-counted.
- Legacy front-matter errors also run for Markdown, RSS, and aggregate print
  rendering; an empty or scalar `ui` key fails with the bare page-key rule, and
  the removed sidebar body class names the valid `sidebar_enabled` replacement.
- Data-fence and unknown-callout hooks retain accepted `data-*` / `aria-*`
  attributes, chart `full` values are strict booleans, Swagger/ReDoc instances
  have unique IDs without replacing `window.onload`, and configured shell or
  featured images pass through the shared URL policy.
- Print aggregates render each page once through `partialCached`. Nested
  `RenderString` calls no longer put a temporary ID scope in the shared Page
  Store: automatic code IDs are namespaced after rendering, explicit IDs stay
  unchanged, and final documents still reject duplicates. Concurrent Book and
  section print outputs therefore cannot leak scopes into one another.
- Landmarks: `<main>` no longer carries the redundant `role="main"`, and the
  sidebar `<aside>` no longer repeats the inner `<nav>`'s "Section navigation"
  label, so assistive technology lists one navigation landmark instead of two
  with the same name.
- `CLAUDE.md` documented `params.ui.shell_types` as `docs, blog, swagger`; the
  declared default has been `[docs, book, blog, swagger]` since Book shipped.
  `check-params.py` now asserts that every `params.X (default V)` in
  `CLAUDE.md` / `README.md` matches `hugo.yaml`.

- The table render hook runs in the print and RSS outputs, so a table keeps its
  caption, number, and scroll container outside interactive HTML.
- Folded (`[!TYPE]-` / `[!DETAILS]`) callouts get symmetric summary padding:
  the print-only static title rule no longer zeroes the `<summary>` bottom
  padding, and the open state keeps the static callout's title-to-body rhythm.
- The image resolver labels its errors by the caller — a Markdown image says
  `image`, not `shortcode` — so a failure names something the author can find.
- Book `fig` sources resolve through the shared image resolver, and
  configuration image sources are held to the same URL policy as content.
- The navbar renders on the home page; callout titles meet contrast; Gallery
  items are Zoom-eligible on the same terms as other images; the tabs runtime
  keeps its run boundaries, unique peer IDs, and print titles; FileTree honours
  `prefers-reduced-motion`.
- README no longer advertises carousels, which the theme does not have.

## [0.4.2] - 2026-08-16

### Added

- Refine FileTree with validated Font Awesome icon overrides, semantic colors,
  stateful folders, and one author-controlled code-font `#` comment instead of
  dedicated owner/group/mode fields. The terminal-window surface uses strictly
  equal-height single-line rows and a pointer- and keyboard-resizable divider;
  narrow names truncate while long comments remain horizontally scrollable.
- Reduce the shared navbar height to 50px and add opt-in
  `params.ui.navbar_autohide`, with section-cascade and page overrides. On
  mouse-driven devices at 768px and above the hidden bar returns from a
  corner-safe top-edge reveal zone or keyboard focus without reflowing the
  page; touch-only devices and the complete drawer-width tier keep it visible.
- Add the PRD 7 Docs/Blog shell and page-end system: global sidebar-root
  switching, count-sorted taxonomy tag panels, a stable Annotation override,
  compact root-aware Previous/Next cards, and one-click structured feedback
  that can hand detailed reports to the page's Giscus discussion.
- Accept `y` as a global alias for the `l` language switch, and `n` as a
  homepage-only next-section alias for `j`.

### Changed

- Replace the legacy configurable Yes/No response fragments and the unreleased
  endpoint/Worker prototype with structured `docs_feedback` events, optional
  fixed reasons, local per-language state, and a Giscus details link.
- Make Blog Previous/Next links follow the exact rendered sidebar sequence,
  including the Blog root, instead of a separate `PrevInSection` branch.

### Fixed

- Keep explicitly authored leaf-page icons visible in the starter sidebar by
  using the `all` icon-density policy. The sparse `groups` policy remains
  available as an explicit opt-in.
- Keep each Docs/Blog root landing as the first selectable W/S and Q/E entry,
  including sites that provide an explicit `data/docs_nav.json` order. A
  `sidebar_root_for: self` root now links to itself unless the legacy
  `sidebar_root_link_self: false` behavior is explicitly requested.
- Align the collapsed left/right rail restore controls with the breadcrumb and
  page-action row, outside the hidden navbar's corner-safe reveal area.
- Restore the sidebar's bottom utility dock at every rail and drawer width,
  with language/version anchored left and theme/GitHub anchored right. Its
  menus open upward on hover, while the mobile header carries a full search
  field with `/` hint immediately before the close control.
- Remove the empty breadcrumb band from top-level Docs and Blog pages: their
  title now starts at the content top while the page-action split button stays
  fixed on the original context-row coordinate.
- Keep a rendered navbar visible below 768px even when auto-hide or keyboard
  reading mode is active. Its phone utility edge contains only search and the
  relevant menu opener; the other global tools live in the drawer footer.

## [0.4.1] - 2026-08-14

### Added

- Add a Book-specific `content_width` presentation API with `slim`, `norm`,
  and `wide` modes. The default `norm` measure aligns prose, code, tables, and
  figures while remaining independent from the outer `page_width` shell.
- Add a non-heading `example` caption shortcode for labeled code/data samples,
  plus a reusable local-data `contributors` shortcode that renders an
  accessible, responsive GitHub contributor wall with Markdown, print, and RSS
  fallbacks.
- Let Landing Hero data cap its responsive display-title size with a validated
  `title_size` CSS length.
- Make the action-oriented keyboard shortcuts available on every interactive
  page, including the homepage: `l` cycles languages, `t` toggles the theme,
  and `f` / `c` open search or command mode. Add `r` to cycle through Home and
  the unique same-origin top-level routes registered in the navbar; shell-only
  tree, outline, pager, and reading-mode keys remain scoped to shell pages.

### Fixed

- Keep article reading-time metadata off Book chapters, where numbered
  structure and whole-Book output make the per-page estimate misleading.
- Keep Book sidebar numbers in a compact column and left-align the title text
  after it instead of letting both spans divide the row and visually center
  chapter labels.
- Align `j` / `k` heading jumps with native right-rail TOC navigation by using
  the computed root `scroll-padding-top` and target scroll margin. Navbar
  heights authored in `rem` are no longer misread as pixel values that leave
  headings hidden beneath the sticky header.
- Make the rendered sidebar tree the authoritative `q` / `e` order whenever it
  is available. Blog navigation now crosses a column boundary through the next
  column landing page before its first post, independent of date pager order;
  tree edges no longer fall through to another navigation family.
- Namespace automatic enhanced-code IDs with their enclosing alert and tab
  identities when Hugo resets fence ordinals in nested Markdown fragments.
  Copy, collapse, viewport, and line-anchor targets now remain unambiguous
  across repeated alerts and text tabs; authored public IDs stay unchanged.

## [0.4.0] - 2026-08-14

### Added

- Ship all five PRD 5 Scenario Components tracks in one consolidated release;
  the original 0.4/0.5/0.6 milestones remain design history rather than public
  tags.
- Add the Reading & Release track: a sidebar-tree-order sequential pager
  for docs and generic book pages (with blog time order preserved), matching
  same-origin `rel=prev/next` head links, a server-side Goldmark passthrough hook
  for local KaTeX/MathML, and a strict parameter-free `eq` display-math escape
  hatch for sites that cannot yet enable passthrough.
- Add local-first GitHub release facts, cards, lists, and checksum asset tables
  with one conditional copy runtime. Add a validated
  `data/download/<key>.yaml` model and `download` shortcode for rolling and
  pinned channels, including explicit pending-release behavior.
- Generalize the data-driven homepage renderer into a reusable `layout: landing`
  shell for regular pages, with inline and language-aware local data sources,
  the existing section family, and new pricing, comparison, command, steps,
  timeline, code, case-study, download, and bar-chart sections.
- Add a conditional `landing.js` progressive-enhancement runtime for reveal,
  count-up, copy, theme-image, and compact-menu behavior. Keep server-rendered
  content complete without JavaScript and make CSS-only marquees pausable,
  reduced-motion safe, forced-colors legible, and duplicate-track inert.
- Add the Book capability package on the existing docs shell: `book_*` chapter
  metadata, draft labels and optional notices, active-page sidebar headings,
  stable `fig`/`tbl`/numbered-`eq` targets, current-language `xref`, Book-wide
  figure lists and tables of contents, and opt-in whole-Book print HTML with
  document-local cross-chapter links and collision-free heading IDs.
- Add a dry-run-first, idempotent Book migration tool with reproducible TPME,
  DDIA v1/v2, and pg-internal recipes. JSON reports preserve conversion counts,
  skipped ambiguities, and a diff digest; focused checks cover dry-run, write,
  zero-change second runs, rendered target numbers, alternatives, duplicate IDs,
  and missing fragments.
- Freeze all three PRD 5 human contracts and their machine companion, bilingual
  migration guidance, root/subpath fixtures, 32-locale labels, and dual-Hugo
  checks for the complete HTML/print/Markdown/RSS behavior.

- Single-key keyboard navigation (PRD 6), on by default on docs, blog, and
  swagger shells and configurable via `params.ui.keyboard_nav.enable` (site,
  section cascade, or page front matter; a non-boolean value fails the
  build). `w`/`s` move the sidebar focus in one step from the current page's
  item (inside the tree `↑`/`↓` continue); `a`/`d` (and `←`/`→`, RTL-aware)
  collapse and expand groups through the existing chevrons, acting on the
  current page's item straight away; `Enter`, `Space`, or `g` opens the
  focused page; `Escape` returns to the content. The keyboard focus is a
  row-level tint one step stronger than the active pill, not an outline box.
  `j`/`k` jump to the next or previous section of the page outline with a
  fast, fixed 100ms ease-out glide (rapid repeats advance the queued outline
  cursor; heading-less pages fall back to the same short animation, and
  reduced motion gets instant steps); `q`/`e` go to the previous or next page
  following the sidebar tree order, `rel=prev/next` head links, or the blog
  pager. `h` toggles a chrome-free reading mode that hides both rails and
  the footer (remembered per session across page flips); `l` cycles through
  the available languages; `t` flips light and dark; `f` and `c` open the
  Command Palette in search and command mode. All bindings yield to inputs,
  IME composition, held modifiers, and open dialogs, and the `?` key stays
  reserved for a future shortcut help overlay.
- A collapse arrow at the right edge of the fat footer's copyright line
  hides or restores the link grid above it. The choice persists in
  localStorage, defaults to expanded, and localizes its labels through the
  new `ui_footer_collapse` / `ui_footer_expand` keys.
- Render the site navbar on every layout, including docs, blog, swagger, and
  taxonomy pages. The new `navbar_enabled` switch (default `true`) can turn it
  off globally via `params.ui.navbar_enabled`, per section via a front-matter
  cascade, or per page; disabling it restores the previous chrome (mobile
  subnav, sidebar brand and search rows, TOC-rail utility buttons, sidebar
  footer utilities). The navbar has exactly two states: full, and a compact
  state below `lg` that keeps every item visible as a right-aligned icon —
  there is no separate mobile menu, and the `navbar_accordion_single_open`
  parameter is retired. Menu parents are plain links that open their panel on
  hover or keyboard focus (no disclosure caret); the version selector, the
  language selector, and the theme control (with a System/Light/Dark picker)
  are Font Awesome icon triggers sharing one popover style; search is a
  magnifier icon opening the Command Palette. On shell pages below `md` an
  extra icon opens the sidebar drawer.
- Introduce `footer_style` (default `fat`) with the same site, cascade, and
  page override chain: `fat` renders the four-column footer grid above the
  copyright line on every layout, `slim` keeps only the line, and `none`
  removes the footer; an unknown value fails the build. Fat-footer data now
  lives in `data/footer/<lang>.yaml` (or single-language `data/footer.yaml`),
  with the legacy `data/home/<lang>.yaml` `footer` key still honored — note
  that sites using the legacy key now get the fat footer site-wide, where it
  was previously homepage-only. A fat footer without data degrades to slim.

### Changed

- Consolidate the legacy `home/` partial family behind thin adapters to the
  canonical Landing registry; keep existing homepage data and deliberate local
  partial escape hatches compatible while deprecating Docsy block shortcodes
  for new Landing work.
- Reuse the download facts in Landing pages, add local navbar/footer facts for
  GitHub stars and an alternate site, and support one-to-four-column navbar mega
  menus without runtime fact retrieval or a second data model.
- Extend the parameter-free `eq` escape hatch without breaking it: no parameters
  remains unnumbered and registers no target, while an explicit quoted `num`
  selects the numbered Book equation form; identity and caption fields are
  rejected unless that number is present.
- Preserve Docsy's `params.copyright` string/map contract and Hugo's top-level
  `copyright` fallback for the left side of the bottom bar. Replace OINK's
  ICP-specific `params.footer_icp` and `params.footer_icp_url` fields with one
  inline-Markdown `params.footer_center_info` string. It defaults to
  `Powered by Oink`; an explicit empty string hides the center region. The
  former ICP fields are no longer read.
- Make `docs`, `book`, and `blog` sequential reading types by default; allow a
  site type list or boolean `pager: false` page override. Explicit
  `data/docs_nav.json`, link-only pages, and sidebar dividers now share one
  flattened navigation projection with the pager.
- Extend the content-primitives contract with Release Assets, full-width
  contained tables, semantic numbered figures/tables/equations, cross
  references, Book indexes, strict parameter/URL/ID/i18n validation, print
  containment, repeated-render behavior, and plain non-HTML fallbacks.

- **`/` now opens the Command Palette in full search mode** (it previously
  opened the command-only mode); the new `\` shortcut opens command-only
  mode, and the `>` prefix keeps working inside the palette. Palette command
  listings now mirror the navbar control order — version, language, theme,
  then GitHub — with configured site commands after the built-ins, and the
  empty command-only listing keeps this order instead of sorting
  alphabetically.
- Move the page actions from the collapsible TOC-rail group to a Fumadocs-style
  split button in the breadcrumb row: an icon-only primary copies the page's
  Markdown (flipping to a green check), and the caret disclosure lists ten
  actions — reading items (copy, assistants, view markdown, view history)
  above a separator, acting items (edit, create child page, create docs or
  project issue, print entire section) below, plus configured custom links.
  `create_child_page`, `create_project_issue`, and `print_section` are now
  first-class registry actions surfaced in the Command Palette too; the
  page-level `print` action is retired in favor of Cmd/Ctrl+P. On the blog
  root and its first-level sections the primary becomes the RSS link. Pages
  without a Markdown output render a labeled dropdown-only button. Top-level
  section pages keep their one-crumb breadcrumb so the row stays anchored.
- The TOC collapse toggle is a three-line glyph inline with the group title
  (now labeled "Content"), aligned with the taxonomy group heads, which carry
  configurable icons (`params.ui.taxonomy_icons`, with folder/tags defaults);
  the whole header row highlights as one item, and in the sidebar drawer the
  group keeps a static three-line icon so it reads like the taxonomy heads.
- Scope the sidebar root switcher to the current top-level section: the
  dropdown appears only when a descendant section opts in with
  `sidebar_root_for: self`, listing the section itself (the default) plus each
  opted-in descendant. Sibling top-level sections belong to the navbar, and a
  section without switchable descendants renders a plain, unboxed link to its
  landing page — flush with the tree's top-level rows — instead of a
  single-entry dropdown. Taxonomy term pages adopt their members' shared top
  section for both the sidebar tree and the root link, so following a docs tag
  keeps the docs navigation instead of falling back to the site-wide tree. Blog leaf pages no longer show an RSS
  icon — feeds belong to the blog root and its sections. Fix the blank seam
  between the sidebar's lower edge and the footer while scrolling.

- Pin the navbar to the viewport edges on shell pages: the brand logo sits in
  the top-left corner above the sidebar (matching its 16px content inset) and
  the utility controls sit in the top-right above the TOC rail, instead of
  drifting with the centered 1280px landing container. The landing page and
  other non-shell layouts keep the centered container. In the control row the
  search icon moves before the version selector, separating the site's own
  menu entries from the fixed controls and keeping version and language
  adjacent.
- Blog sections in the generic sidebar tree now start expanded, so with the
  default `sidebar_menu_foldable: true` their collapse chevrons appear and
  every section is open until the reader folds it; an explicit
  `sidebar_expanded: false` in a section's front matter starts it collapsed
  (an `isset` check keeps that explicit false from being swallowed).
- Redesign the Fields component as a Mintlify-style stacked list: each entry
  puts the field name on its own header row followed by inline `type`,
  `required`, and `default` pills, with the description below and hairline
  dividers between entries, replacing the boxed name/value columns. The
  `required` and `default` metadata labels are now untranslated API vocabulary
  in every locale and output format (the `ui_field_default` i18n key is
  removed; `ui_field_required` remains for the action registry), and the
  Markdown fallback writes the literal `required` / `default:` words. An
  absent default still emits nothing while an explicit `""` stays visible.
- Upgrade the vendored Font Awesome Free assets from 6.7.2 to 7.3.1, use its
  official OpenAI and Claude icons for the assistant actions, and follow the
  upstream WOFF2-only web-font distribution instead of retaining legacy TTFs.
- Refresh the remaining outdated browser runtimes: DocSearch 5.0.1, Mermaid
  11.16.1, KaTeX 0.18.4, Highlight.js 11.12.0, Swagger UI 5.32.13,
  Asciinema Player 3.17.0, ECharts 6.1.0, AntV Infographic 0.2.19, Pako
  3.0.1, External SVG Loader 1.7.1, and the existing custom Prism
  language/plugin bundle on Prism 1.30.0. The SVG Loader artifact continues to
  embed the exact idb-keyval 6.2.0 code shipped by that upstream bundle.
- Publish the pre-minified Asciinema and AntV Infographic runtimes separately
  with fingerprinting and SRI so Hugo does not transform their runtime shims a
  second time during a production build.

### Fixed

- Supply an environment-aware default `robots.txt`, deterministic multilingual
  multi-output 404 document, functional `{.full-width}` table rendering,
  card-style section indexes, configurable last-commit subject/hash/omission,
  first-class non-linking `sidebar_divider` rows, and a search-keyword extension
  hook that avoids copying the search metadata partial.
- Preserve the sticky mobile subnav offset for deep anchors, contain wide
  tables and long KaTeX displays inside the article canvas, and keep print
  tables free of interactive wrappers.

- Render the shared OpenAI and Claude icon descriptors in both the page-action
  rail and Command Palette instead of keeping custom inline SVGs on only one
  surface.
- Replace the deprecated `.Page.IsNode` call in the blog shell with
  `not .IsPage`, keeping builds free of Hugo 0.163+ deprecation notices.

## [0.3.0] - 2026-08-12

### Breaking changes

- **Remove jQuery.** The theme no longer loads jQuery on any page. It was
  previously fetched render-blocking in `<head>` for every request, and the
  third-party inventory listed it as part of the UI foundation, so a consuming
  site's own scripts may have relied on the global `$`. Sites that do must now
  bundle jQuery themselves through project JavaScript. No theme feature
  requires it.
- **Remove `static/js/tabpane-persist.js`.** `assets/js/code-tabs.js` took over
  the legacy persistence contract, keeping the `td-tp-persist` storage key and
  data attribute, so authored tab content is unaffected. Sites that referenced
  the published file path directly must drop that reference.
- **Apply body and heading typography roles directly to content.** Sites that
  previously restyled raw `body` or heading selectors should move to the
  corresponding `--td-*-font-family` role or the established Sass variable.

### Added

- Add one-level Hugo Menu dropdowns on desktop and matching mobile accordions,
  preserving independent parent navigation, keyboard operation, active paths,
  external-link safety, and flat-menu compatibility.
- Add `all`, `groups`, and `none` sidebar icon-density policies. The absent
  compatibility default remains `all`; the starter example opts into
  `groups`.
- Add local-search keywords, positive boost multipliers, canonical exclusion,
  root/section/type grouping metadata, deterministic breadcrumbs and icons,
  language-separated size budgets, and identical boost behavior in Lunr and
  CJK substring ranking.
- Upgrade the existing local-search dialog to a Command Palette with empty,
  text, and `>` command modes, plus quick links, grouped page results,
  context-aware actions, localized safe site commands, choice actions, and a
  shared page-action registry.
- Add `/` as a command-first Palette shortcut outside editable controls. It
  opens with the `>` prefix, preserves the existing Cmd/Ctrl-K entry point,
  and returns focus to the pre-shortcut element when closed.
- Complete the shared page-action set with Open in ChatGPT, Open in Claude, and
  View edit history. Assistant prompts resolve the current browser URL at
  activation time, including its deployed host, query string, and fragment;
  repository history uses the same source path as Edit this page. The outbound
  assistant actions are disabled by default and require
  `params.ui.page_context_menu.assistant_links: true`.
- Add a bilingual PRD 4 migration reference and machine-checked root/subpath
  starter fixtures.
- Run the browser runtime tests in CI. `tests/js/` covers the shell, Command
  Palette, search engine, action registry, and surface coordination; until now
  no workflow executed it, so the only automated check on that code was that
  Hugo could bundle it.
- Add validated `badge`, `kbd`, `fields`, and `filetree` content primitives
  with semantic HTML, responsive presentation, and dedicated print and Markdown
  fallbacks. A standalone public `icon` shortcode remains deferred; components
  may use a private, allowlisted icon registry for their own decoration.
- Add opt-in native-dialog Image Zoom plus the shared `gallery` primitive,
  with page-level overrides, lazy media metadata, keyboard and focus handling,
  and page-store-driven runtime loading.
- Add validated `technical` and `system` typography presets plus public
  `--td-*-font-family` roles for UI, body, headings, code, display text,
  metadata, and print output. Existing Docsy and Bootstrap Sass font variables
  seed the new roles, and the system preset does not request OINK brand fonts.
- Add a typography-token boundary check and representative docs, blog, and
  print fixtures to the minimal example site.
- Add enhanced fenced code surfaces with filenames, language labels, copy,
  wrapping, long-block collapse, and deterministic transcript-command copying;
  add `code-group` for synchronized, deep-linkable alternatives while retaining
  legacy `tabpane` persistence.

### Changed

- Rename the reader-facing Copy Markdown and View Markdown actions to Copy text
  and View source. Their stable action IDs and Markdown-output requirements do
  not change.
- Route landing, shell, navigation, footer, content-card, search, print, and
  Asciinema font choices through semantic typography roles while preserving the
  default technical appearance.
- Give code stacks explicit Sarasa and Noto CJK monospace fallbacks instead of
  relying on the browser's generic `monospace` fallback.
- Keep off-site navigation out of `llms.txt`. Menu entries whose host differs
  from the site's own are navigation chrome rather than content, and listing
  them diluted an index meant for agents. Page-backed and same-host entries are
  unchanged.

### Fixed

- Link the `llms.txt` a site actually publishes. The Markdown output advertised
  the index unconditionally, so a site enabling the `markdown` output format
  without `LLMS` emitted a dangling link on every Markdown page. Each language
  now links its own index instead of pointing every translation at the default
  language's file.
- Localize the archived-version banner and the giscus `noscript` block, which
  were hardcoded English on every site. This also closes an unclosed `<p>` the
  banner emitted whenever `url_latest_version` was unset.
- Strip single-quoted and bare `data-zoom-src` attributes from print and
  Markdown output; only double-quoted values were removed before.
- Percent-encode the query that `search.js` places in the search URL. A query
  containing `&` was previously truncated at that character.
- Wait for the Asciinema terminal font before fitting terminal output, avoiding
  incorrect geometry when the custom font finishes loading after the player.
- Resolve product roots by content type when docs and blog share a type, and
  keep configured internal command URLs under the active deployment subpath.

### Performance

- Read the recorded `tdOutputFormat` page-store value instead of re-deriving the
  active output format, and cache the shell configuration and search dialog per
  language. On a 576-page build this cut `shell/config.html` from 151.9ms to
  22.1ms, `chrome-enabled.html` from 141.9ms to 49.6ms, and removed 3930 calls
  to `outputformat.html`, which is retained as a deprecated shim for consumer
  sites. Generated output is byte-identical.
- Case-fold search fields once when the engine is created rather than on every
  keystroke. A CJK query previously re-allocated a lowercase copy of the whole
  corpus per character typed; on an 800-document corpus this is 3.44ms to
  0.34ms per keystroke.
- Drop jQuery and the superseded `offline-search.js` runtime, which the Command
  Palette replaced. On the measured project-site snapshot this removed about
  88 KB from a typical documentation page's combined CSS and JavaScript; exact
  totals vary as later candidate assets change.

### Removed

- Remove `assets/js/offline-search.js`. The Command Palette replaced it and the
  runtime-isolation checks already asserted that it must not be bundled.

## [0.2.1] - 2026-08-10

### Fixed

- Normalize configurable docs and blog section paths with the documented
  `strings.Trim STRING CUTSET` argument order instead of resolving both roots
  to the site home.
- Keep docs and blog shell selection type-based, so a site can place content
  outside the configured root path while assigning `type: docs` or
  `type: blog` through front matter cascades.

## [0.2.0] - 2026-08-10

### Breaking changes

- **Rename `default_featured_image` to `default_featured`.** There is no
  compatibility alias. Update site parameters, page front matter, and section
  cascades. The implicit theme placeholder was also removed: entries without a
  page image or explicit default now render as text-only cards.
- **Require explicit Algolia credentials.** Sites that enable
  `params.search.algolia` must provide `appId`, `apiKey`, and `indexName`. OINK
  no longer falls back to Docsy's public example index and the build fails with
  a configuration error when any value is missing.
- **Remove legacy `base.js` navbar and Bootstrap widget hooks.** The obsolete
  `.js-navbar-scroll`, navbar-overflow, tooltip, and popover initializers are no
  longer run by the theme. Consumer layouts that still use those Docsy-era
  hooks must initialize the behavior in project JavaScript.
- **Change the English TOC label from `Content` to `On this page`.** The i18n
  key is unchanged, but sites with text snapshots or label-dependent tests may
  need to update their expected copy.

### Added

- Responsive landing-page media, linked component boards, and wordmark support
  across the landing navigation, docs shell, mobile subnav, and footer.
- The Markdown-first `steps` shortcode and polished, theme-aware Asciinema
  terminal frames.
- Theme-aware giscus styling and expanded documentation for hero and featured
  image configuration.
- Configurable shell content types and docs/blog section paths through
  `params.ui.shell_types`, `params.ui.docs_section`, and
  `params.ui.blog_section`.
- Complete 89-key i18n schemas for every bundled locale, including a generic
  `zh` catalog; untranslated OINK-only labels use explicit English fallbacks.
- Font Awesome Regular face support alongside the existing Solid and Brands
  faces.
- Theme CI for the minimum and current supported Hugo versions, translation-key
  parity checks, and contribution templates.

### Changed

- Refined blog imagery and summaries, section indexes, taxonomy rail groups, RSS
  navigation, page actions, link styling, and version-menu alignment.
- Trusted ECharts callback blocks no longer emit redundant warnings.
- Taxonomy “All” links now derive a common content section when possible and
  otherwise fall back to the taxonomy index instead of hard-coding `/blog/`.
- Public source comments for the OINK shell now describe behavior in English;
  shortcode templates include concise purpose and parameter headers.
- README quick-start configuration now distinguishes theme-provided features
  from site-enabled output formats and search/theme policy.
- The remaining td-site-header, mobile-menu, and language-menu behavior in
  `base.js` now uses the native DOM directly.
- Document the Google search dark-mode stylesheet as an explicit consumer
  opt-in.

### Removed

- Removed unreachable legacy navbar/Bootstrap widget code from `base.js` and
  unused Font Awesome v4 compatibility fonts.

### Fixed

- Added the ARIA presentation role required by tabpane list wrappers, removing
  `aria-required-children`, `aria-required-parent`, and `listitem` violations.
- Preserve OINK light and dark brand tokens when the stock Bootstrap RTL
  stylesheet is loaded after the main theme stylesheet.
- Guard color-theme storage access and always clear prepaint animation locks
  when browsers or sandbox policy deny `localStorage`.
- Replaced decorative nested `main` and `aside` elements on the landing page
  with neutral containers.
- Replaced the print view's inline `onclick` handler with the shared,
  CSP-compatible print action.
- Guard sidebar td-active-path lookup for consumer sites that do not provide the
  optional navigation data map.

## [0.1.0] - 2026-08-10

- First reviewed OINK release after the Docsy fork, requiring Hugo Extended
  0.160.1 or newer.
- Added class-based light/dark syntax highlighting, unified page actions,
  responsive shell rails, improved footer/hero/blog layouts, and accessibility
  repairs.

[1.10.0]: https://github.com/pgsty/oink/compare/v1.9.2...v1.10.0
[1.9.2]: https://github.com/pgsty/oink/compare/v1.9.1...v1.9.2
[1.9.1]: https://github.com/pgsty/oink/compare/v1.9.0...v1.9.1
[1.9.0]: https://github.com/pgsty/oink/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/pgsty/oink/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/pgsty/oink/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/pgsty/oink/compare/v1.5.1...v1.6.0
[1.5.1]: https://github.com/pgsty/oink/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/pgsty/oink/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/pgsty/oink/compare/v1.3.2...v1.4.0
[1.3.2]: https://github.com/pgsty/oink/compare/v1.3.1...v1.3.2
[1.3.1]: https://github.com/pgsty/oink/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/pgsty/oink/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/pgsty/oink/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/pgsty/oink/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/pgsty/oink/compare/v0.8.0...v1.0.0
[0.8.2]: https://github.com/pgsty/oink/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/pgsty/oink/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/pgsty/oink/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/pgsty/oink/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/pgsty/oink/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/pgsty/oink/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/pgsty/oink/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/pgsty/oink/compare/v0.4.2...v0.5.0
[0.4.2]: https://github.com/pgsty/oink/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/pgsty/oink/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/pgsty/oink/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/pgsty/oink/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/pgsty/oink/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/pgsty/oink/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/pgsty/oink/releases/tag/v0.1.0
