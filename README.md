<h1 align="center">
  <a href="https://oink.pgsty.com/">
    <img src="https://raw.githubusercontent.com/pgsty/oink/main/images/logo.svg" alt="OINK" width="420">
  </a>
</h1>

<p align="center">
  <strong>Open. Indexed. Navigable. Knowledge.</strong><br>
  A local-first Hugo theme for engineering documentation, blogs, books, albums, and API references.
</p>

<p align="center">
  <a href="https://oink.pgsty.com/"><img alt="Website" src="https://img.shields.io/badge/website-oink.pgsty.com-17385c?style=flat-square"></a>
  <a href="https://github.com/pgsty/oink/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/pgsty/oink?display_name=tag&amp;sort=semver&amp;style=flat-square"></a>
  <a href="https://github.com/pgsty/oink/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/pgsty/oink/ci.yml?branch=main&amp;label=CI&amp;style=flat-square"></a>
  <a href="theme.toml"><img alt="Hugo theme" src="https://img.shields.io/badge/Hugo-theme-ff4088?logo=hugo&amp;logoColor=white&amp;style=flat-square"></a>
  <a href="https://github.com/pgsty/oink/blob/main/LICENSE"><img alt="Apache 2.0" src="https://img.shields.io/github/license/pgsty/oink?label=license&amp;style=flat-square"></a>
</p>

<p align="center">
  <a href="https://oink.pgsty.com/docs/start/"><strong>Get started</strong></a> ·
  <a href="https://oink.pgsty.com/book/"><strong>OINK Hands-On</strong></a> ·
  <a href="https://github.com/pgsty/oink-starter">Starter</a> ·
  <a href="https://oink.pgsty.com/docs/components/">Components</a> ·
  <a href="https://oink.pgsty.com/case/">Live Cases</a> ·
  <a href="https://oink.pgsty.com/skill.md">Agent Skill</a> ·
  <a href="https://oink.pgsty.com/zh/">中文文档</a>
</p>

<a href="https://oink.pgsty.com/">
  <img src="https://github.com/user-attachments/assets/85bca80f-b020-486f-944b-44847650c863" alt="OINK documentation homepage (oink.pgsty.com) in the Paper preset">
</a>

**Write plain Markdown. Run `hugo`. Ship a complete knowledge site.** OINK is built for technical documentation that has outgrown a README—product manuals, engineering blogs, multi-chapter books, photo albums, OpenAPI specs, and landing pages—maintained by engineers rather than a front-end team. Everything it needs ships inside the Hugo Module: no Node.js, npm, Sass, bundler, or CDN.

## Why OINK

- **Hugo is the whole toolchain.** Stylesheets are plain CSS, and fonts, icons, search, and diagram runtimes are vendored, so offline and air-gapped builds just work.
- **Markdown that reads anywhere.** Callouts (`> [!NOTE]`), tabs (`{tab="…"}`), parameter tables (`{.fields}`), steps, cards, and diagram fences still read as plain Markdown on GitHub and in editors.
- **Six visual styles, each with its own dark mode.** Paper, Slate, GitHub, Ink, News, and Terminal; readers switch style (`T`) and color mode (`Y`) independently.
- **One shell for many kinds of site.** Docs, Blog, Book, Expo albums, OpenAPI references, Releases & Downloads, and 22 data-driven Landing sections share one navigation and design.
- **Search and keyboard built in.** Local BM25 full-text search (unspaced CJK, split indexes), a `Cmd/Ctrl + K` palette, single-key shortcuts, and 32 native interface locales.
- **Outputs for readers and agents.** Progressive HTML, whole-section Print, RSS, per-page Markdown, `llms.txt`, and `navigation.json`; third-party network features stay off until configured.

See [Highlights](https://oink.pgsty.com/docs/about/features/) for every capability and the setting that turns it on, and [how OINK compares](https://oink.pgsty.com/docs/about/#comparison) with Docsy and MDX-based tools.

## Components

<!-- readme-cards:components -->
**27 components, loaded on demand.** Each component has its own guide across HTML, print, Markdown and RSS; scripts load only where used.

### Writing & structure

<p align="center">
<a href="https://oink.pgsty.com/docs/components/callout/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-callout-dark.svg"><img alt="Callouts: &gt; [!NOTE] · 10 types" src="https://oink.pgsty.com/readme/component-callout.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/code/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-code-dark.svg"><img alt="Code Blocks: Chroma · lines · copy · fold" src="https://oink.pgsty.com/readme/component-code.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/tabs/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-tabs-dark.svg"><img alt="Tabs: fences with {tab=}" src="https://oink.pgsty.com/readme/component-tabs.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/table/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-table-dark.svg"><img alt="Tables: captions · numbers · matrix" src="https://oink.pgsty.com/readme/component-table.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/fields/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-fields-dark.svg"><img alt="Fields: a table plus {.fields}" src="https://oink.pgsty.com/readme/component-fields.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/steps/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-steps-dark.svg"><img alt="Steps: a list plus {.steps}" src="https://oink.pgsty.com/readme/component-steps.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/badge/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-badge-dark.svg"><img alt="Badge: inline status, five tones" src="https://oink.pgsty.com/readme/component-badge.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/kbd/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-kbd-dark.svg"><img alt="Kbd: key names and chords" src="https://oink.pgsty.com/readme/component-kbd.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/include/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-include-dark.svg"><img alt="Includes: files, params, build notes" src="https://oink.pgsty.com/readme/component-include.svg" width="32%"></picture></a>
</p>

### Diagrams, charts & math

<p align="center">
<a href="https://oink.pgsty.com/docs/components/mermaid/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-mermaid-dark.svg"><img alt="Mermaid: local diagram runtime" src="https://oink.pgsty.com/readme/component-mermaid.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/plantuml/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-plantuml-dark.svg"><img alt="PlantUML: local or server UML" src="https://oink.pgsty.com/readme/component-plantuml.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/drawio/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-drawio-dark.svg"><img alt="Draw.io: diagrams that stay editable" src="https://oink.pgsty.com/readme/component-drawio.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/echarts/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-echarts-dark.svg"><img alt="ECharts: echarts data fence" src="https://oink.pgsty.com/readme/component-echarts.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/infographic/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-infographic-dark.svg"><img alt="Infographic: declarative data fence" src="https://oink.pgsty.com/readme/component-infographic.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/markmap/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-markmap-dark.svg"><img alt="Markmap: mind maps from headings" src="https://oink.pgsty.com/readme/component-markmap.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/filetree/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-filetree-dark.svg"><img alt="FileTree: filetree data fence" src="https://oink.pgsty.com/readme/component-filetree.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/math/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-math-dark.svg"><img alt="Math: KaTeX at build time" src="https://oink.pgsty.com/readme/component-math.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/map/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-map-dark.svg"><img alt="Maps: map fence · local Leaflet" src="https://oink.pgsty.com/readme/component-map.svg" width="32%"></picture></a>
</p>

### Media & showcase

<p align="center">
<a href="https://oink.pgsty.com/docs/components/image/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-image-dark.svg"><img alt="Images: captions · sizing · zoom" src="https://oink.pgsty.com/readme/component-image.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/gallery/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-gallery-dark.svg"><img alt="Gallery: gallery data fence" src="https://oink.pgsty.com/readme/component-gallery.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/video/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-video-dark.svg"><img alt="Video: themed player · platform cards" src="https://oink.pgsty.com/readme/component-video.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/audio/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-audio-dark.svg"><img alt="Audio: themed player · single-active" src="https://oink.pgsty.com/readme/component-audio.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/asciinema/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-asciinema-dark.svg"><img alt="Asciinema: terminal casts, local player" src="https://oink.pgsty.com/readme/component-asciinema.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/social/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-social-dark.svg"><img alt="Social: &gt; [!SOCIAL] quoted post cards" src="https://oink.pgsty.com/readme/component-social.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/cards/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-cards-dark.svg"><img alt="Cards: a list plus {.cards}" src="https://oink.pgsty.com/readme/component-cards.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/timeline/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-timeline-dark.svg"><img alt="Timeline: definition list + {.timeline}" src="https://oink.pgsty.com/readme/component-timeline.svg" width="32%"></picture></a>
<a href="https://oink.pgsty.com/docs/components/update/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://oink.pgsty.com/readme/component-update-dark.svg"><img alt="Update: heading + {.update}" src="https://oink.pgsty.com/readme/component-update.svg" width="32%"></picture></a>
</p>
<!-- /readme-cards:components -->

## Quick start

You need **Git**, **Go** (only to fetch the Hugo Module), and **Hugo** in any edition; see [Compatibility](#compatibility).

```sh
brew install git go hugo   # macOS; elsewhere see gohugo.io/installation and go.dev/dl
```

### Build a site with an AI coding agent

Give a coding agent (Claude Code, Codex, or any agent that runs shell commands) the [`oink-site` skill](https://oink.pgsty.com/skill.md) ([中文](https://oink.pgsty.com/skill.zh.md)) and describe your site:

```text
Build a site with Hugo and the OINK theme, following the OINK site-building skill: https://oink.pgsty.com/skill.md
Use the OINK docs (https://oink.pgsty.com/docs/) and their examples, and make full use of OINK's features.
Site details: [name, directory, content and audience, topic, sections, format, style, domain, hosting…]
```

To install the skill once for every future session:

```sh
mkdir -p ~/.claude/skills/oink-site && curl -fsSL https://oink.pgsty.com/skill.md -o ~/.claude/skills/oink-site/SKILL.md   # Claude Code
mkdir -p ~/.codex/skills/oink-site && curl -fsSL https://oink.pgsty.com/skill.md -o ~/.codex/skills/oink-site/SKILL.md     # Codex
```

[Build a site from one prompt](https://oink.pgsty.com/book/01-start/) has ready-made prompts modeled on a personal blog, an open-source project site, a CLI manual, and a book. To move an existing Docsy site, see [Migrating from Docsy](https://oink.pgsty.com/docs/admin/upgrade/#from-docsy).

### Start from OINK Starter

[**OINK Starter**](https://github.com/pgsty/oink-starter) is a clean production template with Docs, Blog, Book, English/Chinese/French home pages, and GitHub Pages and Cloudflare Pages workflows: [Use this template](https://github.com/new?template_name=oink-starter&template_owner=pgsty) · [Live starter](https://pgsty.github.io/oink-starter/).

```sh
git clone https://github.com/pgsty/oink-starter.git
cd oink-starter
hugo server
```

Open <http://localhost:1313/>, press `/` to search, `T` / `Y` to switch style and color mode, and `'` to list every keyboard shortcut. Clone [`pgsty/oink.pgsty.com`](https://github.com/pgsty/oink.pgsty.com) the same way to browse the full reference site locally.

### Add OINK to an existing Hugo site

Initialize Hugo Modules (if your site does not already use them) and fetch the latest release:

```sh
hugo mod init github.com/example/docs
hugo mod get github.com/pgsty/oink@latest
```

Import OINK and enable the required Goldmark settings in your root `hugo.yaml`:

```yaml
module:
  imports:
    - path: github.com/pgsty/oink

# Hugo does not merge a theme module's Goldmark settings into the site.
markup:
  goldmark:
    renderer:
      unsafe: true
    parser:
      wrapStandAloneImageWithinParagraph: false
      attribute:
        block: true

params:
  offline_search: true
  ui:
    preset: paper
    dark_mode: true
    preset_menu: [paper, slate, github, ink, news, terminal]
```

Those Goldmark settings unlock native container shortcodes, block-image captions and sizing, `{.steps}`, `{.fields}`, `{.cards}`, and numbered Book targets. Commit `go.mod` and `go.sum`, and build for production with warnings visible:

```sh
hugo --cleanDestinationDir --gc --minify --environment production \
  --printPathWarnings
```

See [From scratch](https://oink.pgsty.com/docs/start/from-scratch/), [Add docs to a project](https://oink.pgsty.com/docs/start/add-docs/), and the [configuration reference](https://oink.pgsty.com/docs/customize/config/) for output formats and deployment.

## Documentation

| Resource | Purpose |
| --- | --- |
| [Get started](https://oink.pgsty.com/docs/start/) | Prerequisites, local clone, AI agent workflow, from-scratch setup, and adding `docs/` to a repo |
| [OINK Hands-On](https://oink.pgsty.com/book/) | A practical book: build a site from one prompt, then master every layer |
| [Authoring](https://oink.pgsty.com/docs/write/) | Write Docs, Blog, Book, Expo albums, Releases/Downloads, and OpenAPI pages |
| [Components](https://oink.pgsty.com/docs/components/) | Source-first examples and contracts across HTML, Print, Markdown, and RSS |
| [Customization](https://oink.pgsty.com/docs/customize/) | Brand, [visual styles](https://oink.pgsty.com/docs/customize/brand/#visual-presets), navigation, landing pages, languages, search, keyboard, and AI outputs |
| [Operations](https://oink.pgsty.com/docs/admin/) | Preview, deploy (GitHub Pages, Cloudflare, Read the Docs), upgrade, Docsy migration, SEO |
| [Design](https://oink.pgsty.com/docs/design/) | Maintainer contracts, architecture decisions, research, and active proposals |
| [Agent Skill](https://oink.pgsty.com/skill.md) | Machine-readable site-building skill for coding agents ([Simplified Chinese](https://oink.pgsty.com/skill.zh.md)) |

**Repositories:**
- [`pgsty/oink`](https://github.com/pgsty/oink) *(this repository)* — The Hugo Module: templates, plain CSS, vendored runtimes, checkers, and the content migration toolkit.
- [`pgsty/oink-starter`](https://github.com/pgsty/oink-starter) — Clean production template for new sites.
- [`pgsty/oink.pgsty.com`](https://github.com/pgsty/oink.pgsty.com) — Public bilingual documentation, tutorials, and case library.
- [`pgsty/oink-cli`](https://github.com/pgsty/oink-cli) — Optional Go CLI for site checks and upgrade previews; ordinary Hugo sites never require it.

## Built with OINK

OINK runs production sites ranging from two-page utilities to an eight-language documentation hub. Each card opens the live site.

<!-- readme-cards:cases -->
### Community

<p align="center">
<a href="https://hugegraph.apache.org/"><img alt="Apache HugeGraph" src="https://oink.pgsty.com/readme/case-apache-hugegraph.svg" width="32%"></a>
<a href="https://cortrix.ai/docs/"><img alt="Cortrix" src="https://oink.pgsty.com/readme/case-cortrix.svg" width="32%"></a>
<a href="https://gpuworks.readthedocs.io/release-26.12/"><img alt="GPUWorks" src="https://oink.pgsty.com/readme/case-gpuworks.svg" width="32%"></a>
<a href="https://rh-aiservices-bu.github.io/cai/"><img alt="Red Hat CAI" src="https://oink.pgsty.com/readme/case-redhat-cai.svg" width="32%"></a>
<a href="https://docs.cheesesec.com/"><img alt="CheeseSec Docs" src="https://oink.pgsty.com/readme/case-cheesesec-docs.svg" width="32%"></a>
<a href="https://xue.ringsaturn.me/docs/"><img alt="Xue" src="https://oink.pgsty.com/readme/case-xue.svg" width="32%"></a>
<a href="https://stashix.net/"><img alt="Stashix" src="https://oink.pgsty.com/readme/case-stashix.svg" width="32%"></a>
<a href="https://mapseekai.github.io/tasklane-web/"><img alt="Tasklane" src="https://oink.pgsty.com/readme/case-tasklane.svg" width="32%"></a>
<a href="https://agw-ai.dev/"><img alt="AGW" src="https://oink.pgsty.com/readme/case-agw.svg" width="32%"></a>
<a href="https://cassa.au/"><img alt="CASSA" src="https://oink.pgsty.com/readme/case-cassa.svg" width="32%"></a>
<a href="https://polla.dev/ssg-book/"><img alt="SSG Book" src="https://oink.pgsty.com/readme/case-ssg-book.svg" width="32%"></a>
<a href="https://www.vgbaike.com/dvw/"><img alt="Designing Virtual Worlds" src="https://oink.pgsty.com/readme/case-vgbaike-dvw.svg" width="32%"></a>
</p>

### PGSTY Ecosystem

<p align="center">
<a href="https://pigsty.io/"><img alt="pigsty.io" src="https://oink.pgsty.com/readme/case-pigsty-io.svg" width="32%"></a>
<a href="https://doc.pigsty.io/"><img alt="Pigsty Docs Archive" src="https://oink.pgsty.com/readme/case-doc-pigsty-io.svg" width="32%"></a>
<a href="https://doc.pg.center/"><img alt="PG.CENTER" src="https://oink.pgsty.com/readme/case-doc-pg-center.svg" width="32%"></a>
<a href="https://ext.pgsty.com/"><img alt="ext.pgsty.com" src="https://oink.pgsty.com/readme/case-pgext-cloud.svg" width="32%"></a>
<a href="https://piglet.run/"><img alt="Piglet" src="https://oink.pgsty.com/readme/case-piglet.svg" width="32%"></a>
<a href="https://barn.pgsty.com/"><img alt="Barn" src="https://oink.pgsty.com/readme/case-barn.svg" width="32%"></a>
<a href="https://sow.pgsty.com/"><img alt="sow.pgsty.com" src="https://oink.pgsty.com/readme/case-sow.svg" width="32%"></a>
<a href="https://silo.pgsty.com/"><img alt="silo.pgsty.com" src="https://oink.pgsty.com/readme/case-silo.svg" width="32%"></a>
<a href="https://vchord.pgsty.com/"><img alt="Vchord" src="https://oink.pgsty.com/readme/case-vchord.svg" width="32%"></a>
<a href="https://mooncake.pgsty.com/"><img alt="Mooncake" src="https://oink.pgsty.com/readme/case-mooncake.svg" width="32%"></a>
<a href="https://cloudexit.org/"><img alt="Cloud Exit" src="https://oink.pgsty.com/readme/case-cloudexit.svg" width="32%"></a>
<a href="https://vonng.com/"><img alt="VONNG" src="https://oink.pgsty.com/readme/case-vonng-com.svg" width="32%"></a>
<a href="https://ddia.vonng.com/"><img alt="DDIA" src="https://oink.pgsty.com/readme/case-ddia.svg" width="32%"></a>
<a href="https://feat.pgsql.cc/en/"><img alt="PG Feature Books" src="https://oink.pgsty.com/readme/case-feat-pgsql.svg" width="32%"></a>
<a href="https://fzb.vonng.com/"><img alt="Feng Zhenbiao Archive" src="https://oink.pgsty.com/readme/case-fzb.svg" width="32%"></a>
</p>

[Browse all 81 case studies](https://oink.pgsty.com/case/) · [Find a reference site by shape](https://oink.pgsty.com/docs/about/showcase/)
<!-- /readme-cards:cases -->

## OINK and Docsy

OINK began as a fork of [Docsy](https://github.com/google/docsy) and keeps its Apache-2.0 lineage, attribution, and Hugo content model. It is now an independent theme: the reading shells, navigation, search, styling, components, and outputs are its own, and configuration keys and front matter differ. Content from a Docsy site carries over, but it is not a drop-in replacement; follow [Migrating from Docsy](https://oink.pgsty.com/docs/admin/upgrade/#from-docsy) and preview automated rewrites with `python3 bin/migrations/oink06.py report --sites <dir>`.

## Compatibility

| Dependency | Policy |
| --- | --- |
| Hugo | Any edition, tested on `0.170+`. Only sites pinned to OINK 1.5.1 or older need Hugo Extended |
| Go | Only for Hugo Module resolution; not needed with an offline archive or Git submodule |
| Node.js | Not required to build or run an OINK site |
| Locales | Native OINK interface text for 32 locales, including generic `zh`. Each catalog has 294 keys and follows the schema and placeholders in `i18n/en.yaml`, with language-specific CLDR plural forms |

## Releases & license

[Releases](https://github.com/pgsty/oink/releases) ·
[Release notes](https://oink.pgsty.com/release/) ·
[Changelog](CHANGELOG.md) ·
[Issues](https://github.com/pgsty/oink/issues) ·
[Discussions](https://github.com/pgsty/oink/discussions)

Pin an exact release tag in `go.mod` for production, and read the [upgrade guide](https://oink.pgsty.com/docs/admin/upgrade/) before moving to a new release.

OINK is licensed under the [Apache License 2.0](https://github.com/pgsty/oink/blob/main/LICENSE) and derived from [Docsy](https://github.com/google/docsy). See [NOTICE](https://github.com/pgsty/oink/blob/main/NOTICE) for upstream attribution and [VENDOR.json](https://github.com/pgsty/oink/blob/main/VENDOR.json) for bundled third-party components, versions, licenses, and SHA-256 checksums.
