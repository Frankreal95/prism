<div align="center">

# Prism

**Stop handcuffing frontier models with rigid templates.**<br>
Design physics, benchmark lenses and a hard verification gate for agent-built PPTX and HTML.

[![License: MIT](https://img.shields.io/badge/license-MIT-171717.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-171717.svg)](pyproject.toml)
[![Agent Skill](https://img.shields.io/badge/agent%20skill-Claude%20Code%20·%20Codex%20·%20Antigravity%20·%20Cursor-171717.svg)](skill/SKILL.md)
[![Tests: 336 passing](https://img.shields.io/badge/tests-336%20passing-171717.svg)](tests)

**v4.5** · **English** · [简体中文](README.zh-CN.md) · [Interactive before/after showcase](docs/index.html)

</div>

<p align="center">
  <img src="docs/assets/hero-compare.png" alt="Left: purple-gradient AI landing page. Right: the same facts rebuilt by Prism as an obsidian decision memo." width="100%">
</p>

| `< 2 KiB` | `1.09 ms` | `0% → 100%` | `100%` | `336` |
|:---:|:---:|:---:|:---:|:---:|
| context per lookup, instead of loading the ~335 KB skill corpus | median cold lookup (n=25); 0.02 ms warm | hard-boundary pass rate across the 3 example cases (0/3 → 3/3) | native editable PPTX (0 full-slide rasters) and live HTML (0 dead controls) | regression tests passing (`pytest`, v4.5) |

## Why templates fail frontier models

A template is a mold: fixed class names, locked layouts, someone else's taste. It makes weak models look average and strong models look average too. Prism is a lens instead.

- **Amplifier Charter — amplifier, never a cage.** Prism ships pixel physics (WCAG contrast, type-scale ratios, accent area budgets) and benchmark lenses that state their mechanism and a `when_not_to_use` warning. Zero fixed class names, zero borrowed brand colors. The model may fuse, rebuild or overrule any lens.
- **Material-First + Audience-First.** Read the source and the commission. Write a second-pass prompt that names the reader's action, the evidence they need together and what success looks like. Draft from that prompt. An optional `lookup --brief` returns only lenses whose prerequisites the material supports, including an empty list.
- **Hard integrity boundary vs non-blocking telemetry mirror.** `verify` blocks on what is objectively wrong — missing facts, contrast below 4.5:1, overflow, overlapping or occluded text, rasterised slides, buttons that do nothing, off-centre or overflowing layouts across three viewports, content hidden until JavaScript runs or first-screen text faded below 0.85 opacity — and exits 1. Everything taste-related (color shares, accent budget, type scale, container count) comes back as telemetry for the model to judge against its own screenshots.

## Craft Lexicon, Micro-Physics & Multimodal Taste Ingestion (v4.5)

- **Context-Routed Craft Lexicon (`cards/craft-lexicon.yaml`)**: 21 measurable elevation directives across 4 families (Spatial & Figure-Ground, Optical Typography & Micro-Craft, Perceptual Signal & Information Scent, Tactile Continuity & State Physics). `lookup` automatically routes up to 6 `craft_directives` by surface, medium, axes and `--track fresh|elevate_in_place` while staying under `< 2 KiB`, excluding live-HTML tactics from PPTX and print/static/projector surfaces.
- **Micro-Physics CSS & 4 Visual-Safety Diagnostics**: `cards/motion.css` ships damped ease-out/spring curves (`--p-ease-out`, `--prism-spring`, `--prism-snap`), tactile press (`scale(0.97)`), `@media (hover: hover)` guards, overlay `overscroll-behavior: contain` and a 1-frame `.p-no-transition` theme-switch lock. `diagnose` adds four deterministic DOM checks: `D-font-fallback` (stack-aware CJK+Latin width probe + `document.fonts` errors, waivable `major`), `D-placeholder-box` (empty grey media slots while exempting dashed recessed slots and `aria-hidden="true"`, waivable `major`), `D-transition-all` (duration `> 0` CSSOM scan, `minor`) and `D-overlay-overscroll` (live scrollable overlays missing `overscroll-behavior: contain`, `minor`).
- **Multimodal `palette --from` & `deconstruct --grid/--pick`**: `palette --from` now accepts `.pptx`, `.html`/`.htm`, images (`.png`/`.jpg`/`.jpeg`/`.webp` via pure-Pillow `< 15 ms` OKLab k-means) and `http(s)://` URLs (hardened Playwright capture with proxy passthrough, multilingual consent dismissal, lazy-load settle, `drawn >= 15%` canvas/video pixel fallback and `untrusted_source_data` tagging). `deconstruct` adds `--grid out.png` (magenta coordinate overlay), repeatable `--pick x,y` (3×3 average RGB/hex/OKLCH) and compact Taste DNA JSON (`palette_oklch`, character-weighted `type_scale`, `surface_tokens`, `used`/`unused` keyframes and hover diffs).

## Dual-Mode OKLCH Color Engine (v4.4–v4.5)

`palette` now has two entry modes that share one solver and one guarantee set (contrast, lightness steps, CVD separation):

- **Fresh mode — `palette --intent "<topic>"`** for 0→1 work. Hues are seeded from the topic, the reader's action and the axes, then solved into A/B/C schemes (details below).
- **Remaster mode — `palette --from <deck.pptx|page.html|img|url>`** for mature sources and visual references. It extracts the source's semantic hues, keeps what each hue means, calibrates them into WCAG-verified jewel tones and builds a 4-layer architectural system: `ground` / `surface` / `anchor-dark` (header and conclusion band) / `recessed` (wells and secondary lanes). The output adds `source_palette` and the anchor/recessed layers as `--p-anchor-dark` and `--p-recessed` variables; `--swatch` shows the source next to A/B/C. `--from` is exclusive with `--anchor`.

## Track E · Architectural Remaster (v4.3–v4.4)

`diagnose` on a `.pptx` now returns `baseline_triage`. A source with an average of at least 18 native shapes per slide, no full-slide rasters and nothing out of bounds is marked `elevate_in_place`; anything else is marked `rebuild`, with the measured reason in both cases.

`elevate_in_place` routes to **Track E**: render the original first, then edit it in place (`Presentation(src.pptx)` or the DOM) with information density locked.

- **Preserve:** spatial topology, swimlane flow, module density and the business meaning of each semantic hue.
- **Elevate thoroughly:** canvas hierarchy, header navigation, the jewel palette, micro-charts and component finish.
- **Forbidden both ways:** tearing down the skeleton, and a font-swap "paint job" that changes nothing else.

## Physics & multi-state audit (v4.2–v4.3)

`diagnose` and `verify` append `--query` to any query already on the HTML path. This example opens the grid view on tab 2. The optional currency map applies when the title and primary heading together identify one mapped locale.

```sh
python3 skill/scripts/prism.py diagnose 'out.html?view=grid' --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
```

- On a long page, `B-sticky-seam` reports a 1–16 px gap between adjacent pinned bars at mid-scroll. The report names both elements and gives their coordinates. The browser returns to the top before operating controls. Track R requires visual review of top and mid-scroll screenshots of the same state after `diagnose`.
- `B-geometry` measures text collisions inside the visible bounds of each scroll container. `B-liveness` skips explicitly disabled controls.
- PPTX `B-contrast` follows Z-order: a transparent text box is measured against whatever is already painted beneath it, not against the slide background.
- `D-carditis` counts only card-sized bordered containers (at least 13% of slide width and 12% of height). Lines, connectors, arrows, freeforms and small badges no longer inflate `boxed_per_view`.
- Three waivable minor diagnostics cover scroll panels with more content below and no bottom fade (`D-scroll-clip`), more than three vivid hue groups in the top 160 px of UI chrome (`D-chrome-chroma`), and repeated numbers or unexpected currency tokens (`D-copy-hygiene`). `R-nested-card` also reports more than three distinct positive corner radii.

## Dynamic multi-hue palettes (v4.1)

`prism.py palette` derives three palettes per job instead of reusing one: **A** light-ground counterpoint (recommended), **B** tinted-paper analogous pair plus one contrasting gem hue, **C** dark stage (crisp white for print and projector). It infers 2 hues (70:30), 3 (60:25:15) or 4 (equal, each paired with a ● ▲ ■ ◆ marker) from the topic, the reader's action and the axes. A standard-library OKLCH solver guarantees body ink ≥ 10.5:1, muted ink ≥ 4.8:1 and every hue ≥ 4.5:1 on ground and surface. With 2–3 hues it keeps a lightness step of at least 0.06. Under simulated protanopia and deuteranopia, clipped and quantised to the 8-bit sRGB a display shows, any two hues stay at least 0.06 apart in OKLab. Without a brand anchor it avoids the default violet band and rotates away from hues used in the last three ledger entries. `--swatch` writes an offline A/B/C preview page. Every scheme ships `--p-*` CSS variables (roles, tints, `-fill-ink` and `--p-focal`), the swatch's charts paint only through them, so `recolor B` is a variable swap rather than a rebuild. A brief with `palette_k` widens `D-hue-noise` to `max(3, k+2)`.

Also in v4.1: `B-hidden-at-rest` now flags first-screen `h1`–`h3` and `main`/`article`/`section` paragraphs that rest below 0.85 opacity; first screen means any overlap with the full viewport, so off-canvas items are exempt. The blind-review prompt scores `narrative` with a five-link reader test (claim → mechanism → evidence → impact → limits) for complete Read / Operate reports; covers and one-page promos are not docked for the links they do not carry. It also flags `100vh` filler and figures split across pages.

The skill guide fits in 12 KiB and covers triage, construction and review. Small edits skip most steps. [Skill guide](skill/SKILL.md)

| Node | What happens | Backed by |
|---|---|---|
| **0 · Triage** | Five tracks: **S** surgical edit (refine verbs `bolder` · `quieter` · `distill` · `recast` · `recolor` · `adapt`), **M** standard build, **X** three directions compared side by side only on request, **R** read-only audit, **E** architectural remaster in place when `diagnose` returns `baseline_triage: elevate_in_place` (`rebuild` sends the job to M). A capability probe picks the image source. | `env`, `pref`, `compare`, `diagnose`, `palette --from` |
| **1 · Inventory** | A gated reframe: a professional brief internally, plain words to the user. `palette --swatch` generates A/B/C (`--intent` for 0→1, `--from` for Track E). Only a 0→1 job with no brand reference, no "just do it" and a host that can wait gets one jargon-free choice card marked `[recommended: 1A]`; otherwise zero questions. A four-line design contract and a surface mode (`Persuade` · `Operate` · `Read` · `Experience`) set the ambition. | `palette` |
| **2 · Skeleton first** | Original layout from the material, then an optional `< 2 KiB` causal lookup (zero lenses is allowed). A local fingerprint ledger adds one `avoid_recent` line when the last three HTML deliveries share a ground family. | `lookup`, `ledger` |
| **3 · Build** | Native PPTX objects with Latin + East Asian fonts per run; live HTML with real controls; colors bound to `--p-*`; body copy answers all five reader questions; no `100vh` filler; images chosen by what the evidence needs. | — |
| **4 · Mechanical gate** | 8 non-waivable hard boundaries (`B-*`), 9 waivable AI-reflex checks (`R-*`) and scenario diagnostics (`D-*`). Reflex waivers need a specific reason of at least 24 characters. | `diagnose`, `verify` |
| **5 · Blind review** | Contact sheet with a 480 px squint thumbnail and A1–H6 grid, a brand-swap test, a required `preserve` list and a four-way verdict: `ship` · `fix` · `rebuild` · `recapture`. | `inspect` |
| **6 · Result-first delivery** | Openable result on the first line, an honest *How it went / unknowns* note, then at most three "next" options (e.g. `recolor B`) with one marked `[recommended]`. | `pref add`, `ledger add` |

Hard boundaries: `B-facts`, `B-contrast` (PPTX follows Z-order), `B-geometry` (incl. occluded text and scroll-clipped bounds), `B-liveness`, `B-viewport`, `B-assets`, `B-hidden-at-rest`, `B-sticky-seam`.
Reflex checks (HTML): `R-eyebrow`, `R-template-punct`, `R-accent-word`, `R-nonseq-num`, `R-nested-card`, `R-crowded-head`, `R-mono-costume`, `R-claude-default`, `R-sibling-clone`.

## Who is Prism for?

Install once, then say the prompt to your agent. Gains are measured on the example cases below, not projected.

| Who | Copy-paste prompt | What breaks without Prism | Measured uplift |
|---|---|---|---|
| **Consultants & Analysts** | `Use prism to rebuild q3-board.pptx into an executive deck. Keep every number, stay native-editable, brand keynote-signal.` | Grey-on-grey captions under 4.5:1, bullet dumps, screenshots pasted as whole slides | Contrast violations **8 → 0**; native objects **26 → 50**; 0 rasterised slides |
| **Founders & Indie Devs** | `Use prism to turn this pitch page into a decision simulator investors can play with. Brand obsidian-precision.` | Purple gradients, emoji feature cards, filter chips and CTAs that do nothing | Dead control groups **3/3 → 0/7**; saturated purple UI share **64.2% → 0%** |
| **Multi-Agent Builders** | `Before you hand off, run prism verify on the output with facts.json and fix every failed boundary check.` | Whole style guides stuffed into context; reviewers grading "looks fine" with no exit code | Lookup context **< 2 KiB vs ~288 KB**; **1.09 ms** cold; `verify` exits 1 on any failure |
| **Brand Teams** | `Use prism with our brand yaml. Accent only marks state, within the accent budget. Report brand_accent_share.` | Brand color missing entirely, or smeared across backgrounds until nothing stands out | Case 1 brand accent share **0% → 2.29%**, inside keynote-signal's ≤ 10% budget |

## Three cases, before and after

Every pair keeps the same required facts (100% coverage on both sides). Open [`docs/index.html`](docs/index.html) for drag-to-compare sliders.

### Case 1 · SaaS board review → native PPTX (`keynote-signal`)

Four grey bullet slides rebuilt as a board narrative: one hero number, growth, unit economics, one decision. [`before.pptx`](examples/case1-saas-board-ppt/before.pptx) · [`after-prism.pptx`](examples/case1-saas-board-ppt/after-prism.pptx)

<table>
  <tr><th width="50%">Before · template</th><th width="50%">After · Prism</th></tr>
  <tr><td><img src="docs/assets/case1-before-1.png" alt="Case 1 before, slide 1"></td><td><img src="docs/assets/case1-after-1.png" alt="Case 1 after, slide 1"></td></tr>
  <tr><td><img src="docs/assets/case1-before-2.png" alt="Case 1 before, slide 2"></td><td><img src="docs/assets/case1-after-2.png" alt="Case 1 after, slide 2"></td></tr>
  <tr><td><img src="docs/assets/case1-before-3.png" alt="Case 1 before, slide 3"></td><td><img src="docs/assets/case1-after-3.png" alt="Case 1 after, slide 3"></td></tr>
  <tr><td><img src="docs/assets/case1-before-4.png" alt="Case 1 before, slide 4"></td><td><img src="docs/assets/case1-after-4.png" alt="Case 1 after, slide 4"></td></tr>
  <tr><td><code>all_passed: false</code> · 8 contrast violations (worst 1.456:1) · 24 shapes / 1 table / 1 chart</td><td><code>all_passed: true</code> · 0 contrast violations · 48 shapes / 1 table / 1 chart · 0 full-slide rasters</td></tr>
</table>

### Case 2 · AI Series-A pitch → obsidian decision simulator (`obsidian-precision`)

Purple-gradient landing page with emoji cards and dead filter chips rebuilt as a decision memo with rollout gates and a working ROI simulator. [`before.html`](examples/case2-ai-pitch-html/before.html) · [`after-prism.html`](examples/case2-ai-pitch-html/after-prism.html)

<table>
  <tr><th width="50%">Before · AI purple</th><th width="50%">After · Prism</th></tr>
  <tr><td><img src="docs/assets/case2-before.png" alt="Case 2 before"></td><td><img src="docs/assets/case2-after.png" alt="Case 2 after"></td></tr>
  <tr><td><code>all_passed: false</code> · 8 contrast violations (worst 1.356:1) · 3 of 3 control groups dead · 64.16% saturated UI pixels</td><td><code>all_passed: true</code> · 0 contrast violations · 0 of 7 control groups dead · 100% neutral UI pixels</td></tr>
</table>

### Case 3 · Market economics brief → research-house briefing (`editorial-research`)

A flat wall of grey text rebuilt as a long read with serif display, KPI strip, chaptered navigation and interactive charts. [`before.html`](examples/case3-market-report-html/before.html) · [`after-prism.html`](examples/case3-market-report-html/after-prism.html)

<table>
  <tr><th width="50%">Before · wall of text</th><th width="50%">After · Prism</th></tr>
  <tr><td><img src="docs/assets/case3-before.png" alt="Case 3 before"></td><td><img src="docs/assets/case3-after.png" alt="Case 3 after"></td></tr>
  <tr><td><code>all_passed: false</code> · 3 contrast violations (worst 2.112:1) · type scale ratio 1.50 · 0 interactive groups</td><td><code>all_passed: true</code> · 0 contrast violations · type scale ratio 4.67 · 3 live control groups</td></tr>
</table>

### Audit ledger

Copied from `examples/case*/before-audit.json` and `after-audit.json` (output of `prism.py verify --facts facts.json --brand …`).

| Metric | C1 before | C1 after | C2 before | C2 after | C3 before | C3 after |
|---|---:|---:|---:|---:|---:|---:|
| **`all_passed`** | false | **true** | false | **true** | false | **true** |
| Fact coverage (required) | 100% (9) | 100% (9) | 100% (9) | 100% (9) | 100% (11) | 100% (11) |
| Contrast violations (< 4.5:1) | 8 | **0** | 8 | **0** | 3 | **0** |
| Worst contrast ratio | 1.456 | — | 1.356 | — | 2.112 | — |
| Geometry integrity | pass | pass | pass | pass | pass | pass |
| Viewport fit (3 sizes) · hidden at rest | — | — | pass · pass | pass · pass | pass · pass | pass · pass |
| Native shapes / tables / charts | 24 / 1 / 1 | 48 / 1 / 1 | — | — | — | — |
| Dead / total control groups | — | — | 3 / 3 | **0 / 7** | 0 / 0 | 0 / 3 |
| *Telemetry:* UI accent share | 0% | 2.29% | 64.16% | 0% | 0% | 0.01% |
| *Telemetry:* neutral share | 100% | 97.71% | 35.84% | 100% | 100% | 99.99% |
| *Telemetry:* font scale ratio | 3.14 | 16.80 | 4.33 | 4.33 | 1.50 | 4.67 |
| *Telemetry:* word count | 228 | 351 | 125 | 473 | 415 | 524 |

All companies and figures in `examples/` are fictional, and the "before" files are reproducible baselines. Background-area telemetry masks text and SVG, so the Case 2 headline contributes 0% to that measure. The focal-anchor heuristic samples the visible foreground separately.

## Quick start

```bash
git clone https://github.com/Frankreal95/prism.git prism && cd prism
./install.sh --all          # Claude Code, Codex, Antigravity and Cursor in one go
python3 -m pip install python-pptx "Pillow>=10.1" PyYAML playwright jsonschema && python3 -m playwright install chromium
```

| Flag | Installs to |
|---|---|
| `--claude` | `~/.claude/skills/prism` |
| `--codex` | `~/.codex/skills/prism` |
| `--antigravity` | `~/.gemini/antigravity/skills/prism` |
| `--cursor` | `~/.cursor/skills/prism` |
| `--all` | all four |

The installer symlinks to your checkout by default. Add `--copy` to copy instead, `--force` to replace an existing install, or `--dry-run` to preview. After that, just ask your agent to "use prism".

## CLI reference

```bash
python3 skill/scripts/prism.py extract-ir  deck.pptx --out ir.json        # lock headings, metrics and fact tuples (.pptx/.html/.md/.txt)
python3 skill/scripts/prism.py lookup      --surface ppt --intent "kpi trend" --brand keynote-signal   # top-3 lenses, < 2 KiB JSON
python3 skill/scripts/prism.py deconstruct ref.png --grid grid.png --pick 120,80   # Taste DNA, magenta grid & 3x3 pixel pick (.pptx/.html/img/URL)
python3 skill/scripts/prism.py verify      out.pptx --facts facts.json --brand keynote-signal          # hard gate; exit 1 on failure
python3 skill/scripts/prism.py lookup      --surface ppt --axes "audience=exec,task=decide,medium=projector"   # causal mode, always < 2048 B
python3 skill/scripts/prism.py lookup      --explain focal-isolation                                   # one full causal or craft record
python3 skill/scripts/prism.py lookup      --surface ppt --brief brief.json --track elevate_in_place --intent "balance change"
python3 skill/scripts/prism.py diagnose    out.pptx --brief brief.json --out diagnosis.json            # hard checks and scenario findings in one pass
python3 skill/scripts/prism.py palette     --brief brief.json --swatch swatch.html [--k auto|2|3|4] [--anchor "#0F766E"]   # A/B/C palettes
python3 skill/scripts/prism.py palette     --from <deck.pptx|page.html|ref.png|https://...> --swatch swatch.html   # remaster source/reference hues
python3 skill/scripts/prism.py env                                         # dependencies, host, image route
python3 skill/scripts/prism.py pref        set image_provider local-image  # host | local-image | licensed | unset
python3 skill/scripts/prism.py ledger      add out.html --project q3 --mode Persuade                    # record a local fingerprint
python3 skill/scripts/prism.py compare     a.html b.html c.html            # flag reskins and clones between directions
python3 skill/scripts/prism.py inspect     out.html --brief brief.json --out-dir inspect_out          # contact sheet + review prompt
python3 skill/scripts/prism.py inspect     --scores inspect_out/scores.json                          # validate the review, get the verdict
```

PPTX and print-page inspection use local LibreOffice and Poppler (`soffice` and `pdftoppm` on PATH).

| Command | Input | Output |
|---|---|---|
| `extract-ir` | `.pptx`, `.html`, `.md`, `.txt` | headings, bullets, metric tokens, fact tuples |
| `lookup` | `--surface ppt\|html`, `--intent`, `--flags`, `--brand` | top 3 lenses + brand rules, compact JSON |
| `deconstruct` | `.pptx`, `.html`, image (`.png`/`.jpg`/`.webp`), `http(s)` URL, or a design-system dir; optional `--grid OUT.png`, `--pick X,Y` | Color shares, fonts, whitespace, container counts, Taste DNA JSON (`palette_oklch`, `type_scale`, `surface_tokens`, `keyframes`, `hover_diffs`), optional coordinate grid and 3×3 pixel samples |
| `verify` | `.pptx` or `.html`, `--facts`, `--brand`, `--medium`, HTML `--query` | Hard checks and telemetry. Use `--medium print` for print CSS. |
| `lookup --axes` or `--brief` | Scenario axes, optional `--track fresh\|elevate_in_place`, intent, flags and brand. A brief also supplies positive evidence for lens prerequisites. | Up to 3 expanded mechanisms, 0–2 lenses, up to 6 `craft_directives`, a brand digest and all applicable rulings. Less than 2048 UTF-8 bytes including the newline. |
| `lookup --explain` | mechanism id, craft id, `R1`–`R6`, `D-*`, `R-*`, `hard:<check>`, lens card id or `brand:<name>` | one full record (lens cards include their `skeleton`, crafts include `observable_gate`) |
| `diagnose` | `.pptx` or `.html`, `--brief`, `--axes`, `--facts`, `--assets`, `--brand`, `--viewports WxH[,WxH…]`, `--query`, `--locale-currency`, repeatable `--waive ID:reason` | All hard failures, unwaived findings (incl. `D-font-fallback`, `D-placeholder-box`, `D-transition-all`, `D-overlay-overscroll`) and waiver reasons. A hard failure exits 1. Reflex waivers require a specific reason of at least 24 characters. |
| `inspect` | `.html` or `.pptx`, `--brief`, `--out-dir`; or `--scores FILE` | Offline contact sheet with a 480 px squint thumbnail, per-page blank ratio and word count, review prompt and schema. Scores need page/cell evidence, `preserve` and a `disposition`; at most two rounds; `independent_pass` only for a blind `ship` ≥ 42/50. |
| `env` | — | Dependencies (Python packages, Chromium, LibreOffice, Poppler, Node), detected host, image skills, `image_route`, watermark caution. |
| `pref` | `list [--scope]`, `set KEY VALUE`, `unset KEY`, `add TEXT --scope S [--evidence]` | Settings in `~/.prism/preferences.json`; scoped preferences in `~/.prism/preferences.jsonl`. |
| `ledger` | `add FILE.html [--project] [--mode]`, `list [--last 8]`, `check FILE.html [--last 3]` | Fingerprints (ground family, palette, display font, 32×20 edge layout) in `~/.prism/ledger.jsonl`. |
| `compare` | two or more `.html` files | Pairwise OKLab palette distance and layout correlation, with `is_reskin` / `is_clone`. |
| `palette` | `--brief`, `--axes`, `--intent`, `--k auto\|2\|3\|4`, `--count 1–3`, `--anchor #HEX`, `--from <pptx\|html\|img\|url>`, `--swatch FILE.html`, `--out` | Schemes A/B/C with ground, surface, ink, muted, hairline, focal, per-hue hex/tint/on-fill/contrast/OKLCH, `css_vars`, ledger repulsion notes and `brief_hint.palette_k`. `--from` (exclusive with `--anchor`) extracts hues from `.pptx`, `.html`, images (Pillow OKLab k-means) or URLs (hardened Playwright) and adds `source_palette` plus anchor/recessed layers; the swatch shows source vs A/B/C. |

Local state lives in `~/.prism/` (override with `PRISM_HOME`, outside the skill directory) and is never part of the repository.

A brief carries `reader`, `axes`, `evidence`, `facts` and `unknowns`. Brief facts default to visible slide or page text. Set `"scope":"notes"` for a speaker-note requirement. An entirely unscoped standalone `--facts` file retains the legacy PPT matching used in the example audits. [Brief example and workflow](skill/SKILL.md)

Prism ships `editorial-research` (research white, cobalt), `institutional-equity` (warm ivory, navy and copper), `obsidian-precision` (near-black, one sky accent) and `keynote-signal` (charcoal + signal yellow, ≤ 10% area). To add your own, drop a YAML file with the same schema into `skill/brands/`.

**Reproduce the KPIs:** `lookup` output size is `python3 skill/scripts/prism.py lookup --surface ppt --intent "kpi trend" --brand keynote-signal | wc -c` (< 2048 bytes). The ~335 KB corpus is every file under `skill/` except `__pycache__` (335,729 bytes at v4.5). The 1.09 ms figure is the median of 25 fresh-process `prism.lookup()` calls, including catalog and brand YAML parsing; it was measured on v3.1, and v4.0–v4.5 keep `lookup` sub-2 KiB. The test count is `python3 -B -m pytest -q -p no:cacheprovider` (336 passed at v4.5).

## License

[MIT](LICENSE)
