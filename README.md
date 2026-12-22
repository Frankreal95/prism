# Prism

Prism v6.1.0 is a design skill for Claude Code, Codex, Gemini, and Cursor.

- **[Apple-grade product websites](skill/references/launch.md)** combine scroll-driven cutaways with multi-state showcases so visitors can see how a product works.
- **[Native editable PowerPoint and Keynote decks](examples/case1-saas-board-ppt/after-prism.pptx)** let you revise text, shapes, and charts directly in the PPTX.
- **[Institutional financial and equity research reports](docs/assets/equity-deck-showcase.png)** pair detailed financial tables with valuation ranges and sensitivity analysis.
- **[Interactive H5 data reports](examples/case2-ai-pitch-html/after-prism.html)** let readers adjust assumptions and see savings and payback periods update instantly.

[![v6.1.0](https://img.shields.io/badge/version-v6.1.0-171717.svg)](pyproject.toml)
[![Regression tests](https://img.shields.io/badge/tests-pytest-171717.svg)](tests/)
[![MIT](https://img.shields.io/badge/license-MIT-171717.svg)](LICENSE)
[![Claude Code · Codex · Gemini · Cursor](https://img.shields.io/badge/agents-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20Gemini%20%C2%B7%20Cursor-171717.svg)](skill/SKILL.md)

[简体中文](README.zh-CN.md) · [★ Star Prism on GitHub](https://github.com/Frankreal95/prism)

## Install in 5 seconds · Pick one

1. **With [skills.sh](https://skills.sh/docs)**

   ```bash
   npx skills add Frankreal95/prism
   ```

2. **With Git**

   ```bash
   git clone https://github.com/Frankreal95/prism.git && bash prism/install.sh --all
   ```

3. **Ask your AI agent**

   > Install the Prism design skill from Frankreal95/prism on GitHub.

## What's new in v6.1.0

Choose modification, reference replication or original design. Run [doctor.py](skill/scripts/doctor.py) to check package integrity and use [Folio](skill/references/folio.md) to compare drafts. All eight hard boundaries remain in place. Scroll narratives check both stage and document assets.

[Review receipts](skill/references/delivery.md) bind the delivery, inputs and renders. HTML review output defaults to a sibling directory. Supply `--reference` for replication or `--before` for modification. Re-render and review legacy scores.

`machine_status` reports PASS, FAIL or UNAVAILABLE. The v5 `all_passed` flag means no hard failure was detected. Missing fact lists and PPTX editability inferred only from object counts remain unverified. Use `--require-complete` to return exit code 3 for UNAVAILABLE. Check appearance, interaction, exports and target-app editing separately.

## Visual proof

### HTML before and after

![A purple-gradient AI pitch page next to Prism’s dark decision memo with source metrics and a clear decision.](docs/assets/hero-compare.png)

The rebuilt pitch keeps the source facts and adds a working ROI simulator. [HTML source](examples/case2-ai-pitch-html/after-prism.html) · [Verification](examples/case2-ai-pitch-html/after-audit.json)

### Institutional Equity Research PPTX

A **4-swimlane Gantt schedule**, a **sum-of-the-parts (SOTP) three-line table**, and a **football field valuation chart**. The deck is **100% native editable OOXML** with **0 rasterized slides** and zero embedded screenshots.

[![Two Institutional Equity Research slides showing a four-swimlane Gantt schedule and an editable SOTP table beside a football field valuation chart.](docs/assets/equity-deck-showcase.png)](docs/assets/equity-deck-showcase.png)

| Lookup payload | Median cold lookup | v4.9.2 regression suite |
|:---|:---|:---|
| **< 2 KiB** of JSON | **1.09 ms** in the v3.1 benchmark | **425 tests passing** |

## What's New in v4.6–v4.9.2

- **v4.9.2 · Color fidelity and deeper geometry checks.** Palettes add vivid fill and graphic roles so brand hues keep their identity on large blocks and charts while text stays readable. Checks now catch SVG text collisions both initially and after interactions, avoid false dead-control reports on custom active classes, surface near-miss snippets on missing numeric facts, and flag out-of-order steps split across the fold (`D-step-order`).

- **v4.6 · One medium contract.** `--medium` applies across `lookup`, `palette`, `diagnose`, `inspect`, and `verify`. The Keynote `role="stage"` protocol places native editable text and a scrim over a text-free backdrop.
- **v4.7 · Interactive color.** `--p-action*` and companion tokens cover default, hover, pressed, focus, and disabled states. The existing `swatch.html` shows all five with hue-tinted shadows.
- **v4.8 · Institutional equity preset.** `institutional-equity` pairs warm ivory, deep navy, and copper with layouts for dense research tables, Gantt schedules, valuation charts, and sensitivity callouts. [Brand preset](skill/brands/institutional-equity.yaml)
- **v4.8 · Forge hooks.** Upstream analysis recomputes key figures and records facts, unknowns, and kill switches in the brief. For interactive `Operate` HTML, the downstream 3-Proof Cap-3 audit checks focus and live announcements in a browser, then fixes and retests up to three proven issues. [Skill workflow](skill/SKILL.md)
- **v4.9.1 · [Best Guidance, Never a Cage](skill/references/art-direction.md).** Make the subject recognizable in three seconds. Spend at least 80% of the effort on composition, typography, custom illustration, and interaction.
- **v4.9.1 · HTML checks.** `B-contrast` samples rendered pixels behind text on CSS gradients and background images. `B-geometry` allows optical margins down to −16 px when the element stays in bounds and its text remains clear of overlaps and obstructions.
- **v4.9 · Semantic and stateful checks.** `B-facts` catches swapped values, missing signs, and reversed comparisons. `B-liveness` changes inputs before testing reset. Keyboard focus rings reach at least 3:1 contrast on both page and card backgrounds.

## Use Prism on your first job

> Use Prism to turn this earnings brief into an editable PowerPoint deck. Use institutional-equity, preserve every figure and unit, and verify the finished PPTX.

For an executive report or dashboard, give the agent the source material and the decision the reader needs to make. Prism uses that brief to guide layout, solve accessible OKLCH palettes, and check facts, geometry, contrast, and live controls before delivery. [Full skill guide](skill/SKILL.md)

Try the [editable board deck](examples/case1-saas-board-ppt/after-prism.pptx) or [interactive market report](examples/case3-market-report-html/after-prism.html). Open the [case gallery](docs/index.html) in a browser from your checkout for before/after comparisons.

<details>
<summary>Runtime setup, CLI, and benchmark notes</summary>

Install the runtime with Python 3.9 or later. Use Node.js for the `npx` route and LibreOffice and Poppler for slide and print previews.

```bash
python3 -m pip install python-pptx "Pillow>=10.1" PyYAML playwright jsonschema
python3 -m playwright install chromium
```

The Git installer links your checkout to the selected agents. Replace `--all` with `--claude`, `--codex`, `--antigravity`, or `--cursor` to select one target. Use `--copy` to copy the skill or `--dry-run` to preview. For Gemini CLI, select `gemini-cli` with `npx skills`. [Installer](install.sh)

Run these commands from the repository root.

```bash
python3 skill/scripts/prism.py env
python3 skill/scripts/prism.py lookup --surface ppt --intent "kpi trend" --brand keynote-signal
python3 skill/scripts/prism.py palette --intent "portfolio review" --medium live --swatch swatch.html
python3 skill/scripts/prism.py palette --from existing.pptx --swatch remaster.html
python3 skill/scripts/prism.py diagnose out.pptx --brief brief.json --medium projector
python3 skill/scripts/prism.py verify out.pptx --facts facts.json --medium projector
python3 skill/scripts/prism.py inspect out.pptx --brief brief.json --out-dir inspection
```

Pipe the `lookup` command to `wc -c` to check the payload size. The 1.09 ms median covers the first call to `prism.lookup()` in 25 fresh processes on v3.1, including catalog and brand YAML parsing.

The v4.9.2 release regression was run with `python3 -m pytest -q -k 'not test_privacy_guard_no_private_terms_emails_or_home_paths'`. The privacy guard runs separately on tracked files.

</details>

<details>
<summary>Release history (v4.1 – v4.5)</summary>

**Craft Lexicon, Micro-Physics & Multimodal Taste Ingestion (v4.5)**

- **Context-Routed Craft Lexicon (`cards/craft-lexicon.yaml`)**: 21 measurable elevation directives across 4 families (Spatial & Figure-Ground, Optical Typography & Micro-Craft, Perceptual Signal & Information Scent, Tactile Continuity & State Physics). `lookup` automatically routes up to 6 `craft_directives` by surface, medium, axes and `--track fresh|elevate_in_place` while staying under `< 2 KiB`, excluding live-HTML tactics from PPTX and print/static/projector surfaces.
- **Micro-Physics CSS & 4 Visual-Safety Diagnostics**: `cards/motion.css` ships damped ease-out/spring curves (`--p-ease-out`, `--prism-spring`, `--prism-snap`), tactile press (`scale(0.97)`), `@media (hover: hover)` guards, overlay `overscroll-behavior: contain` and a 1-frame `.p-no-transition` theme-switch lock. `diagnose` adds four deterministic DOM checks: `D-font-fallback` (stack-aware CJK+Latin width probe + `document.fonts` errors, waivable `major`), `D-placeholder-box` (empty grey media slots while exempting dashed recessed slots and `aria-hidden="true"`, waivable `major`), `D-transition-all` (duration `> 0` CSSOM scan, `minor`) and `D-overlay-overscroll` (live scrollable overlays missing `overscroll-behavior: contain`, `minor`).
- **Multimodal `palette --from` & `deconstruct --grid/--pick`**: `palette --from` now accepts `.pptx`, `.html`/`.htm`, images (`.png`/`.jpg`/`.jpeg`/`.webp` via pure-Pillow `< 15 ms` OKLab k-means) and `http(s)://` URLs (hardened Playwright capture with proxy passthrough, multilingual consent dismissal, lazy-load settle, `drawn >= 15%` canvas/video pixel fallback and `untrusted_source_data` tagging). `deconstruct` adds `--grid out.png` (magenta coordinate overlay), repeatable `--pick x,y` (3×3 average RGB/hex/OKLCH) and compact Taste DNA JSON (`palette_oklch`, character-weighted `type_scale`, `surface_tokens`, `used`/`unused` keyframes and hover diffs).

**Dual-Mode OKLCH Color Engine (v4.4–v4.5)**

`palette` now has two entry modes that share one solver and one guarantee set (contrast, lightness steps, CVD separation):

- **Fresh mode — `palette --intent "<topic>"`** for 0→1 work. Hues are seeded from the topic, the reader's action and the axes, then solved into A/B/C schemes (details below).
- **Remaster mode — `palette --from <deck.pptx|page.html|img|url>`** for mature sources and visual references. It extracts the source's semantic hues, keeps what each hue means, calibrates them into WCAG-verified jewel tones and builds a 4-layer architectural system: `ground` / `surface` / `anchor-dark` (header and conclusion band) / `recessed` (wells and secondary lanes). The output adds `source_palette` and the anchor/recessed layers as `--p-anchor-dark` and `--p-recessed` variables; `--swatch` shows the source next to A/B/C. `--from` is exclusive with `--anchor`.

**Track E · Architectural Remaster (v4.3–v4.4)**

`diagnose` on a `.pptx` now returns `baseline_triage`. A source with an average of at least 18 native shapes per slide, no full-slide rasters and nothing out of bounds is marked `elevate_in_place`; anything else is marked `rebuild`, with the measured reason in both cases.

`elevate_in_place` routes to **Track E**: render the original first, then edit it in place (`Presentation(src.pptx)` or the DOM) with information density locked.

- **Preserve:** spatial topology, swimlane flow, module density and the business meaning of each semantic hue.
- **Elevate thoroughly:** canvas hierarchy, header navigation, the jewel palette, micro-charts and component finish.
- **Forbidden both ways:** tearing down the skeleton, and a font-swap "paint job" that changes nothing else.

**Physics & multi-state audit (v4.2–v4.3)**

`diagnose` and `verify` append `--query` to any query already on the HTML path. This example opens the grid view on tab 2. The optional currency map applies when the title and primary heading together identify one mapped locale.

```sh
python3 skill/scripts/prism.py diagnose 'out.html?view=grid' --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
```

- On a long page, `B-sticky-seam` reports gaps over 2 px and up to 16 px between adjacent pinned bars at mid-scroll. The report names both elements and gives their coordinates. The browser returns to the top before operating controls. Track R requires visual review of top and mid-scroll screenshots of the same state after `diagnose`.
- `B-geometry` measures text collisions inside the visible bounds of each scroll container. `B-liveness` exercises each enabled control and checks reset after changing state.
- `B-facts` checks visible SVG labels, signs and comparators. Terms in each tuple or `must_include` list must share a row or card. Speaker notes require explicit `scope: notes`. See [Cross-media art direction](skill/references/art-direction.md).
- PPTX `B-contrast` follows Z-order: a transparent text box is measured against whatever is already painted beneath it, not against the slide background.
- `D-carditis` counts only card-sized bordered containers (at least 13% of slide width and 12% of height). Lines, connectors, arrows, freeforms and small badges no longer inflate `boxed_per_view`.
- Three waivable minor diagnostics cover scroll panels with more content below and no bottom fade (`D-scroll-clip`), more than three vivid hue groups in the top 160 px of UI chrome (`D-chrome-chroma`), and repeated numbers or unexpected currency tokens (`D-copy-hygiene`). `R-nested-card` also reports more than three distinct positive corner radii.

**Dynamic multi-hue palettes (v4.1)**

`prism.py palette` derives three palettes per job instead of reusing one: **A** light-ground counterpoint (recommended), **B** tinted-paper analogous pair plus one contrasting gem hue, **C** dark stage (crisp white for print and projector). It infers 2 hues (70:30), 3 (60:25:15) or 4 (equal, each paired with a ● ▲ ■ ◆ marker) from the topic, the reader's action and the axes. A standard-library OKLCH solver guarantees body ink ≥ 10.5:1, muted ink ≥ 4.8:1 and every hue ≥ 4.5:1 on ground and surface. With 2–3 hues it keeps a lightness step of at least 0.06. Under simulated protanopia and deuteranopia, clipped and quantised to the 8-bit sRGB a display shows, any two hues stay at least 0.06 apart in OKLab. Without a brand anchor it avoids the default violet band and rotates away from hues used in the last three ledger entries. `--swatch` writes an offline A/B/C preview page. Every scheme ships `--p-*` CSS variables (roles, tints, `-fill-ink` and `--p-focal`), the swatch's charts paint only through them, so `recolor B` is a variable swap rather than a rebuild. A brief with `palette_k` widens `D-hue-noise` to `max(3, k+2)`.

Also in v4.1: `B-hidden-at-rest` now flags first-screen `h1`–`h3` and `main`/`article`/`section` paragraphs that rest below 0.85 opacity; first screen means any overlap with the full viewport, so off-canvas items are exempt. The blind-review prompt scores `narrative` with a five-link reader test (claim → mechanism → evidence → impact → limits) for complete Read / Operate reports; covers and one-page promos are not docked for the links they do not carry. It also flags `100vh` filler and figures split across pages.

</details>

[MIT License](LICENSE)
