---
name: prism
description: >-
  Anti-slop design for native editable PPTX (PowerPoint, Keynote), HTML dashboard, executive report. OKLCH palettes and WCAG checks.
  棱镜设计引擎。按材料与受众设计可编辑 PPT、交互 HTML，配色、像素体检、场景诊断与独立盲审。触发：升级 PPT 质感、框架级 HTML、bolder、quieter、distill、recast、recolor、adapt。
---

# Prism（棱镜）v4.8 · Amplifier, Never a Cage

八项硬边界见 Node 4。取舍遵从用户要求、品牌、读者任务与媒介。融合、重构或推翻透镜须写理由。

`prism.py` 即 `python3 "$PRISM/scripts/prism.py"`（`PRISM`=技能目录），输出 JSON。`PRISM_HOME` 默认 `~/.prism/`。

## Node 0 · 分诊与能力探测

| 轨道 | 触发 | 做法 |
|---|---|---|
| **S 外科微调** | 局部或精修动词 | 跳开题与 `lookup`，保原设计系统，只复验受影响区 |
| **M 标准构建** | 默认 | Node 1→6 全链路 |
| **X 方向比选** | “挑方向”或重磅 0→1 | 3 个真实首屏同屏对比，`compare` 防换皮，选定再做 |
| **R 只读审片** | 体检、评审 | `diagnose` 后实看同查询 HTML 首屏和中段截图，核对吸顶栏、文字、面板下沿再 `inspect`（中段取 40%，单屏注明无滚动） |
| **E 原位升维** | 结构化 PPTX/HTML，`baseline_triage.recommended_track == "elevate_in_place"` 或已有空间流/泳道/语义色 | Render-First 渲原页 PNG 实看再规划。原位改 `Presentation(src.pptx)` 或 DOM。**保空间拓扑、泳道流向、密度与语义色，重塑层次、页眉、色板、组件。禁空白重建、拆骨、换皮。** |

精修动词：`bolder`（放大反差）、`quieter`（收敛装饰）、`distill`（减字删框）、`recast`（换主角形态）、`recolor <A|B|C>`（只换 `--p-*`）、`adapt <social|print>`（导出社媒 PNG/打印 PDF）。

```bash
prism.py env # 依赖、宿主、生图路由与水印提示
prism.py pref set image_provider host  # host | local-image | licensed | unset
prism.py palette --brief brief.json [--medium live|static|print|projector|social] [--k auto|2|3|4] [--anchor "#HEX"] --swatch swatch.html
prism.py palette --from <pptx|html|img|url> [--medium social] --swatch swatch.html
prism.py deconstruct <img|html|url> [--grid g.png] [--pick x,y]
prism.py adapt <social|print> out.html --out out.png [--size 1080x1440] [--grayscale]
```

`image_route` 顺序为偏好、宿主生图、local-image、授权真图。`watermark_caution` 非空查水印。`--medium` 通用 `palette/lookup/diagnose/inspect/verify`（与 `--axes medium=` 冲突报错）。

## Node 1 · 盘点、Reframe、色系、一次选择

1. **盘点原件**。查条款、表、图和出处，保单位、分母、截点、冲突版本与例外。`extract-ir <input> --out ir.json` 抓数字行，余从原件补。
2. **双通道 Reframe**。含糊或缺读者动作才重写。brief 列动作、机制、证据、轴、`unknowns`，对用户用白话隐去术语与工具名。
3. **多色系**。`palette --swatch` 出 A（浅底互补，推荐）/ B（纸底宝石色）/ C（深墨，print/projector 用脆白）。`k`=2/3/4，过对比度/灰度/色盲。品牌用 `--anchor`，重配用 `--from <pptx|html|img|url>`。方案或 `palette_k` 入 brief。
4. 0→1、无品牌/锚色/参考图、未说“直接做/你定”、宿主能等，全中才发 2–3 个白话方向 × A/B/C 色卡，标 `[推荐: 1A]`。否则按推荐做。
5. **开头 4 行契约**。① 主角与读者动作 ② 模式与视觉方向 ③ 色系+字体声部 ④ 事实来源与 `unknowns`。
6. `Persuade`（路演/发布/社媒→强记忆点，`task=persuade`）｜`Operate`（工作台→首屏即工作区，`audience=operator,session=daily`）｜`Read`（研报/政策→60–72ch 口径可溯，`task=learn|decide,session=read`）｜`Experience`（图解/作品集→主视觉主导，`task=explore`）。

“打印/A4/公文”推断 `medium=print`，“投影/教室”用 `projector`，“社媒/小红书/3:4 海报”用 `social`。

## Node 2 · 双轨骨架 → 因果检索 → 防撞脸

**Forge × Prism · Node 1–2**。复杂 0→1、buy-side 或 `Operate` 先做轻量 Forge 穿透。脚本确定性复算，区分长期与近端赔率，将 `facts`、`unknowns`、Kill-Switches（`kill_switches`）锁进 `brief.json`。

按材料和读者动作定顺序、同屏依据与状态变化，再检索（**可零透镜**）。定量结论有证据才进标题。

- **Track 2 双轨与 `unknowns`**。专业高密提纯骨架，保密度与证据链。业余/少字传播用极简原型（`html-social-*` 锁 3:4 安全区）配真图或原生矢量，禁占位框。缺数/规格进 `unknowns` 并显式标注，禁编造。

```json
{"reader":{"action":"决定能否动用资金","success":"指出缺的数字","decision_basis":"两期余额与第七条"},
 "axes":{"audience":"exec","task":"decide","medium":"print"},"palette_k":2,
 "evidence":{"has_start_end_baseline":"余额表第 1、8 行"},
 "facts":[{"id":"restriction","value":"动用前须书面同意"}],"unknowns":["受限金额"]}
```

轴：`audience` exec·operator·expert·public｜`task` decide·scan·explore·learn·persuade｜`medium` live·static·print·projector·social｜`density` sparse·medium·dense｜`session` glance·read·daily｜`tone` warm·neutral·precise。

```bash
prism.py lookup --surface ppt --brief brief.json [--medium projector] [--track fresh|elevate_in_place] --intent "balance change"
prism.py lookup --surface html --axes "task=decide,medium=social" [--flags no_drivers] [--brand keynote-signal]
prism.py lookup --explain <id> # 机制、工艺、R1–R6、D-*、R-*、hard:<check>、透镜卡、brand:<name>
```

- 输出 <2048 B，含 ≤3 机制、0–2 透镜、品牌摘要、`resolved`、`craft_directives`（≤6 条 v4.5 工艺），余列 `omitted`。
- `evidence` 键对应卡片 `applicable_when`，全获支持才入选；`--flags` 排除始终生效。
- 内置 `editorial-research`、`institutional-equity`、`obsidian-precision`、`keynote-signal`。读取或自定义 `brands/*.yaml`。账本近 3 条同底色附 `avoid_recent`。

```bash
prism.py ledger add out.html [--project P] [--mode Persuade] # 交付后记指纹，另有 list/check
prism.py compare a.html b.html c.html # Track X 两两比对
```

指纹取 1440×900 首屏。OKLab 色距 `<0.06` 同色，32×20 边缘相关 `>0.75` 同骨。`is_reskin` 或 `is_clone` 为真即重搭。

## Node 3 · 构建与 Craft Floor

- **双媒介原生**。PPT 原生文本、表格、图表，逐 run 声明 Latin 与 East Asian 字体，讲稿进备注。HTML 证据用语义元素，控件有真实输入输出。
- **Track 3 Keynote `role="stage"`**。发布会 PPT 生图只产**无字舞台底图**（`assets` 记 `role="stage"`，留负空间，禁烘焙文字和伪 UI）。叠原生 `a:gradFill` 渐隐 Scrim 稳对比度，再叠可编辑大字标题、材质微距原生矢量引线、双字体层（`ppt-keynote-hero-stage` / `ppt-keynote-spec-anchor`）。
- **空间先于边框**。留白和字阶能分层就不加框套卡。定制 `::selection`、`scrollbar-color`、`tabular-nums`。
- HTML 色绑 `--p-ground/surface/ink/muted/line/focal/c*`，正负色另设。`--p-action`（`-ink/-hover/-active`、`--p-focus-ring`、`--p-disabled-*`）仅给可点击控件。升层用 `--p-shadow-*`，打印无阴影。状态签禁数字上标，灰度可读。
- `Read`/`Operate` 正文答结论→机制→证据→影响→边界与未知，术语首现附白话释义。
- 正文块禁 `min-height:100vh/900px`，`<figure>` 用 `break-inside:avoid`，首屏标题与正文禁从 `opacity<1` 渐入。
- 标题/正文/数据各列主字体 → 三平台 CJK → 通用族。动画仅用 `prefers-reduced-motion: no-preference`，`@media print` 还原终态，见 `cards/motion.css`。
- 人物/物件/现场用授权真图并署名，数量/因果用原生图表/SVG，氛围/舞台按 `image_route` 生成并注“示意”，禁真人肖像、占位框。
- `diagnose` 连报 2 轮同类结构问题或宿主看不到图，改逐屏截图核对。

## Node 4 · `diagnose` 安检

```bash
prism.py diagnose out.html --brief brief.json [--medium social] [--assets assets.json] [--viewports 1440x900,1920x1080,1512x982] --out diagnosis.json
prism.py diagnose 'out.html?view=grid' --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
prism.py verify out.pptx --facts facts.json [--medium print]   # 只要硬边界
```

**硬边界（不可豁免，失败码 1）**：`B-facts` 事实覆盖｜`B-contrast` 正文 4.5:1、大字 3:1、压图字实测｜`B-geometry` 溢出遮挡，碰撞按裁剪后可见文字测｜`B-liveness` PPTX 原生对象、HTML 可用控件真变化（跳禁用态）｜`B-viewport` 三视口无横溢且居中｜`B-sticky-seam` 非打印长页中段相邻吸顶/固定栏留 1–16px 缝｜`B-assets` 署名、示意图注、无占位｜`B-hidden-at-rest` 内容默认透明或首屏静止不透明度 <0.85。

**AI 味反射（HTML，可豁免）**：`R-eyebrow` 宽字距大写眉标｜`R-template-punct` 中点串/尾箭头/装饰圆点｜`R-accent-word` 标题单词换色/斜体｜`R-nonseq-num` 非步骤 01/02/03｜`R-nested-card` 卡套卡、同款卡 ≥6 或圆角 >3 档｜`R-crowded-head` 标题贴上块｜`R-mono-costume` 非代码用等宽｜`R-claude-default` 无品牌落入暖纸+衬线+陶土｜`R-sibling-clone` 与账本近 3 条色骨皆同。

**诊断**：major 含 `D-motion`、`D-cjk-fonts`、`D-font-fallback`、`D-placeholder-box`（豁免虚线槽与 `aria-hidden`）。minor 含 `D-scroll-clip`、`D-chrome-chroma`、`D-copy-hygiene`、`D-transition-all`、`D-overlay-overscroll`。`palette_k` 放宽 `D-hue-noise` 至 `max(3,k+2)`。

- `--waive ID:理由` 可重复。`R-*` 理由 ≥24 字符、含实词、不复用。`B-*` 禁豁免。
- 事实默认 `scope: "visible"`，讲师提示写 `"scope": "notes"`；支持 `value`/`text`/`must_include`（可含 `{"regex":"…"}`）。static/print/projector/social 的控件记不适用。
- 素材清单：`{"assets":[{"id":"p1","kind":"licensed","role":"evidence","license":"CC BY 4.0","credit":"摄影者"}]}`，生成图写 `"kind":"generated","role":"concept|stage","caption":"示意"`；`id` 对 HTML id/`data-asset` 或 PPTX 形状名。
- 修后重跑，硬失败清零、major 修或豁免才交付，三轮未解 major 列待办。

交互 `Operate` HTML 在 `diagnose` 后跑 **Forge 3-Proof UI Audit Gate**。验 overlay tab-order、filter/close 后 focus return、`aria-live`。每条缺陷给 Contract + Runtime（浏览器实测）+ Single Deterministic Correction。回查源码去重，最多修 3 条（Cap-3），同探针和 `diagnose` 复验。

## Node 5 · 独立盲审 `inspect`

```bash
prism.py inspect out.html --brief brief.json [--medium social] --out-dir inspect_out
prism.py inspect --scores inspect_out/scores.json
```

接触表顶部 480px 缩略图，下方逐页 A–H×1–6 网格（HTML 每 900px，打印按 PDF 分页，PPTX 经 LibreOffice）。`page_facts` 给空白率与字数。

缩略图 3 秒写主角与矛盾。换牌至无关行业仍成立则 `brand_swap_passed=false`。`hook/narrative/typography/contrast/finish` 各 0–10 分，附页格、观察、改法。`narrative` 按 5 环，有释义不扣术语分。大片空白和截断 `<figure>` 计入 `finish`。

- `preserve` 必填 1–2 条返工须保的辨识度做法。
- `disposition` 为 `ship`（≥42/50 且换牌通过）｜`fix`（按页格返工，保 preserve）｜`rebuild`（<30、换牌失败或模板化，重搭）｜`recapture`（截图异常，不耗轮次）。
- 制作者填 `reviewer: "self"`，独立审阅者填 `"blind"`。仅 `status: independent_pass` 通过，最多两轮。

## Node 6 · 交付与反馈

1. 首行给结果和核心变化。安检与盲审用一行。
2. **How it went / 未知与边界**。2–4 行写完成项、未核实项与可能错处，未解列待办。
3. 末尾 ≤3 条下一步，第 1 条标 `[推荐]`，写所得与代价。回编号或动词进 Track S。
4. 交付 HTML 后 `ledger add`。用户明示稳定偏好才 `pref add "原话" --scope <范围>`。
