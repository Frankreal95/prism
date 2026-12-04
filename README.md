<div align="center">

# Prism

**Stop handcuffing frontier models with rigid templates.**<br>
Design physics, benchmark lenses and a hard verification gate for agent-built PPTX and HTML.

[![License: MIT](https://img.shields.io/badge/license-MIT-171717.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-171717.svg)](pyproject.toml)
[![Agent Skill](https://img.shields.io/badge/agent%20skill-Claude%20Code%20·%20Codex%20·%20Antigravity%20·%20Cursor-171717.svg)](skill/SKILL.md)

**English** · [简体中文](README.zh-CN.md) · [Interactive before/after showcase](docs/index.html)

</div>

<p align="center">
  <img src="docs/assets/hero-compare.png" alt="Left: purple-gradient AI landing page. Right: the same facts rebuilt by Prism as an obsidian decision memo." width="100%">
</p>

| `< 2 KiB` | `1.09 ms` | `0% → 100%` | `100%` |
|:---:|:---:|:---:|:---:|
| context per lookup, instead of loading the 162 KB skill corpus | median cold lookup (n=25); 0.02 ms warm | hard-boundary pass rate across the 3 example cases (0/3 → 3/3) | native editable PPTX (0 full-slide rasters) and live HTML (0 dead controls) |

## Why templates fail frontier models

A template is a mold: fixed class names, locked layouts, someone else's taste. It makes weak models look average and strong models look average too. Prism is a lens instead.

- **Amplifier Charter — amplifier, never a cage.** Prism ships pixel physics (WCAG contrast, type-scale ratios, accent area budgets) and benchmark lenses that state their mechanism and a `when_not_to_use` warning. Zero fixed class names, zero borrowed brand colors. The model may fuse, rebuild or overrule any lens.
- **Material-First + Audience-First.** Read the source and the commission. Write a second-pass prompt that names the reader's action, the evidence they need together and what success looks like. Draft from that prompt. An optional `lookup --brief` returns only lenses whose prerequisites the material supports, including an empty list.
- **Hard integrity boundary vs non-blocking telemetry mirror.** `verify` blocks on what is objectively wrong — missing facts, contrast below 4.5:1, overflow or overlapping text, rasterised slides, buttons that do nothing — and exits 1. Everything taste-related (color shares, accent budget, type scale, container count) comes back as telemetry for the model to judge against its own screenshots.

## Who is Prism for?

Install once, then say the prompt to your agent. Gains are measured on the example cases below, not projected.

| Who | Copy-paste prompt | What breaks without Prism | Measured uplift |
|---|---|---|---|
| **Consultants & Analysts** | `Use prism to rebuild q3-board.pptx into an executive deck. Keep every number, stay native-editable, brand keynote-signal.` | Grey-on-grey captions under 4.5:1, bullet dumps, screenshots pasted as whole slides | Contrast violations **8 → 0**; native objects **26 → 50**; 0 rasterised slides |
| **Founders & Indie Devs** | `Use prism to turn this pitch page into a decision simulator investors can play with. Brand obsidian-precision.` | Purple gradients, emoji feature cards, filter chips and CTAs that do nothing | Dead control groups **3/3 → 0/7**; saturated purple UI share **64.2% → 0%** |
| **Multi-Agent Builders** | `Before you hand off, run prism verify on the output with facts.json and fix every failed boundary check.` | Whole style guides stuffed into context; reviewers grading "looks fine" with no exit code | Lookup context **< 2 KiB vs 162 KB**; **1.09 ms** cold; `verify` exits 1 on any failure |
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
python3 skill/scripts/prism.py deconstruct page.html                       # measured fills, colors, whitespace and type sizes
python3 skill/scripts/prism.py verify      out.pptx --facts facts.json --brand keynote-signal          # hard gate; exit 1 on failure
python3 skill/scripts/prism.py lookup      --surface ppt --axes "audience=exec,task=decide,medium=projector"   # causal mode, always < 2048 B
python3 skill/scripts/prism.py lookup      --explain focal-isolation                                   # one full causal record
python3 skill/scripts/prism.py lookup      --surface ppt --brief brief.json --intent "balance change"
python3 skill/scripts/prism.py diagnose    out.pptx --brief brief.json --out diagnosis.json            # hard checks and scenario findings in one pass
```

PPTX and print-page inspection use local LibreOffice and Poppler (`soffice` and `pdftoppm` on PATH).

| Command | Input | Output |
|---|---|---|
| `extract-ir` | `.pptx`, `.html`, `.md`, `.txt` | headings, bullets, metric tokens, fact tuples |
| `lookup` | `--surface ppt\|html`, `--intent`, `--flags`, `--brand` | top 3 lenses + brand rules, compact JSON |
| `deconstruct` | `.pptx`, `.html`, or a design-system dir | color shares, fonts, whitespace, container counts |
| `verify` | `.pptx` or `.html`, `--facts`, `--brand`, `--medium` | Hard checks and telemetry. Use `--medium print` for print CSS. |
| `lookup --axes` or `--brief` | Scenario axes, optional intent, flags and brand. A brief also supplies positive evidence for lens prerequisites. | Up to 3 expanded mechanisms, 0–2 lenses, a brand digest and all applicable rulings. Less than 2048 UTF-8 bytes including the newline. |
| `lookup --explain` | mechanism id, `R1`–`R6`, `D-*` or `brand:<name>` | one full causal record |
| `diagnose` | `.pptx` or `.html`, `--brief`, `--axes`, `--facts`, `--assets`, `--brand`, `--waive D-id:reason` | All hard failures, unwaived findings and complete waiver reasons. A failed hard check exits 1. |
| `inspect` | `.html` or `.pptx`, `--brief`, `--out-dir`; or `--scores FILE` | Numbered local contact sheet, review prompt and schema. Five scored dimensions, page/cell evidence, two rounds and independent reviewer status. |

A brief carries `reader`, `axes`, `evidence`, `facts` and `unknowns`. Brief facts default to visible slide or page text. Set `"scope":"notes"` for a speaker-note requirement. An entirely unscoped standalone `--facts` file retains the legacy PPT matching used in the example audits. [Brief example and workflow](skill/SKILL.md)

Built-in brands: `editorial-research` (research white, cobalt), `obsidian-precision` (near-black, one sky accent), `keynote-signal` (charcoal + signal yellow, ≤ 10% area). To add your own, drop a YAML file with the same schema into `skill/brands/`.

**Reproduce the KPIs:** `lookup` output size is `python3 skill/scripts/prism.py lookup --surface ppt --intent "kpi trend" --brand keynote-signal | wc -c` (1,883 bytes). The 162 KB corpus is every file under `skill/` except `__pycache__`. The 1.09 ms figure is the median of 25 fresh-process `prism.lookup()` calls, including catalog and brand YAML parsing.

## License

[MIT](LICENSE)
