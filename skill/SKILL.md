---
name: prism
description: "棱镜设计引擎（Prism）v4.6。从原材料和读者任务推导原生可编辑 PPT 或真交互 HTML，生成多色系，检查硬边界与 AI 味，独立盲审后交付。触发词：prism、棱镜、升级 PPT 质感、框架级 HTML、像素体检、场景诊断、配色、bolder、quieter、distill、recast、recolor、adapt。"
---

# Prism（棱镜）v4.6 · Amplifier, Never a Cage

八项硬边界见 Node 4。其余取舍服从用户要求、品牌、读者任务与媒介。可融合、重构或推翻任何透镜，须写理由。

`prism.py` 指 `python3 "$PRISM/scripts/prism.py"`（`PRISM`=本技能目录），输出 JSON。状态存 `~/.prism/`（`PRISM_HOME` 可改）。

## Node 0 · 分诊与能力探测

| 轨道 | 触发 | 做法 |
|---|---|---|
| **S 外科微调** | 局部或精修动词 | 跳开题与 `lookup`，保原设计系统，只复验受影响区 |
| **M 标准构建** | 默认 | Node 1→6 全链路 |
| **X 方向比选** | “挑方向”或重磅 0→1 | 3 个真实首屏同屏对比，`compare` 防换皮，选定再做 |
| **R 只读审片** | 体检、评审 | `diagnose` 后，同查询滚动 HTML 须实看首屏、中段两张截图，核对吸顶栏、文字与面板下沿再 `inspect`（中段取 40%，单屏注明无滚动） |
| **E 原位升维** | 结构化 PPTX/HTML：`baseline_triage.recommended_track == "elevate_in_place"` 或已有空间流/泳道/语义色 | Render-First：原页渲 PNG 实看再规划。原位改 `Presentation(src.pptx)` 或 DOM，锁信息密度，禁空白重建。**保空间拓扑、泳道流向、密度与语义色，重塑层次、页眉、色板与组件；禁拆骨亦禁换皮。** |

精修动词：`bolder`（放大反差）、`quieter`（收敛装饰）、`distill`（减字删框）、`recast`（换主角形态）、`recolor <A|B|C>`（只换 `--p-*`）、`adapt <social|print>`（导出社媒 PNG/打印 PDF）。

```bash
prism.py env                           # 依赖、宿主、生图路由与水印提示
prism.py pref set image_provider host  # host | local-image | licensed | unset
prism.py palette --brief brief.json [--medium live|static|print|projector|social] [--k auto|2|3|4] [--anchor "#HEX"] --swatch swatch.html
prism.py palette --from <pptx|html|img|url> [--medium social] --swatch swatch.html
prism.py deconstruct <img|html|url> [--grid g.png] [--pick x,y]
prism.py adapt <social|print> out.html --out out.png [--size 1080x1440] [--grayscale]
```

`image_route` 按偏好、宿主生图、local-image、授权真图选源；`watermark_caution` 非空查水印。统一 `--medium` 贯穿 `palette/lookup/diagnose/inspect/verify`（与 `--axes medium=` 冲突报错）。

## Node 1 · 盘点 → 双通道 Reframe → 色系 → 一次选择

1. **盘点原件**：定位条款、表格、图与出处，保单位、分母、截点、冲突版本与例外。`extract-ir <input> --out ir.json` 抓数字行，余从原件补。
2. **双通道 Reframe**：含糊或缺读者动作才重写。内部 brief 列动作、机制、证据、轴与 `unknowns`；对用户用白话，隐去术语与工具名。
3. **动态多色系**：`palette --swatch` 出 A（浅底互补，推荐）/ B（纸底+宝石色）/ C（深墨舞台；print/projector 改脆白），`k`=2/3/4，对比度、灰度阶与色盲已解；品牌色用 `--anchor`，既有稿/参考图用 `--from <pptx|html|img|url>`。选中方案或 `palette_k` 入 brief。
4. 0→1、无品牌/锚色/参考图、未说“直接做/你定”、宿主能等回复，全中才发白话卡：2–3 方向 × A/B/C 色卡，标 `[推荐: 1A]`。否则按推荐做。
5. **开头 4 行契约**：① 主角与读者动作；② 模式与视觉方向；③ 色系+字体声部；④ 事实来源与 `unknowns`。
6. **表面模式**：`Persuade`（路演/发布/社媒→强记忆点，`task=persuade`）｜`Operate`（工作台→首屏即工作区，`audience=operator,session=daily`）｜`Read`（研报/政策→60–72ch 口径可溯，`task=learn|decide,session=read`）｜`Experience`（图解/作品集→主视觉主导，`task=explore`）。

“打印/A4/公文”推断 `medium=print`，“投影/教室”推断 `projector`，“社媒/小红书/3:4 海报”推断 `social`。

## Node 2 · 双轨骨架 → 因果检索 → 防撞脸

先用材料和读者动作定顺序、同屏依据与状态变化，再按需检索，**可零透镜**。定量结论有证据才进标题。

- **Track 2 双轨与 `unknowns` 护栏**：专业高密内容走提纯骨架（保密度与证据链）；业余/少字传播走极简原型（`html-social-*` 锁 3:4 安全区）+ 真图或原生矢量补全，禁占位框。缺数/缺规格一律写进 `unknowns` 并显式标注，严禁编造。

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
prism.py lookup --explain <id>     # 机制、工艺、R1–R6、D-*、R-*、hard:<check>、透镜卡、brand:<name>
```

- 输出 <2048 B：≤3 机制、0–2 透镜、品牌摘要、`resolved`、`craft_directives`（≤6 条 v4.5 工艺），余列 `omitted`。
- `evidence` 键对应卡片 `applicable_when`，全获支持才入选；`--flags` 排除始终生效。
- 内置品牌 `editorial-research`、`obsidian-precision`、`keynote-signal`，自定义放 `brands/*.yaml`。账本近 3 条同底色附 `avoid_recent`。

```bash
prism.py ledger add out.html [--project P] [--mode Persuade]   # 交付后记录指纹；另有 list / check
prism.py compare a.html b.html c.html                          # Track X 两两比对
```

指纹取 1440×900 首屏：OKLab 色距 `<0.06` 同色，32×20 边缘骨架相关 `>0.75` 同骨。`is_reskin` 或 `is_clone` 为真即重搭骨架。

## Node 3 · 全力承诺构建 + Craft Floor

- **双媒介原生**：PPT 用原生文本、表格、图表，每个 run 同时声明 Latin 与 East Asian 字体，讲稿放备注。HTML 用语义元素承载证据，控件须有真实输入输出。
- **Track 3 Keynote `role="stage"` 协议**：发布会 PPT 生图只产**无字舞台底图**（`assets` 记 `role="stage"`，预留负空间，禁烘焙文字与伪 UI），上方叠原生 `a:gradFill` 渐隐 Scrim 稳对比度，再叠原生可编辑大字标题、材质微距原生矢量引线与双字体层（`ppt-keynote-hero-stage` / `ppt-keynote-spec-anchor`）。
- **空间先于边框**：留白与字阶能分层就不加框、不套卡；定制 `::selection`、`scrollbar-color`、`tabular-nums`。
- **色角色绑定 `--p-*`**：HTML 颜色只引用 `--p-ground/surface/ink/muted/line/focal/c1…ck(-tint/-fill-ink)`，正负语义色另设；不用数字上标当状态签，灰度可读。
- **正文全链路**：`Read`/`Operate` 正文答全 5 问：结论→机制→证据→影响→边界与未知；术语首现附白话释义。
- **版面**：正文块禁 `min-height:100vh/900px`；`<figure>` 加 `break-inside:avoid`；首屏标题与正文禁从 `opacity<1` 渐入。
- **字体与动效**：标题/正文/数据各列主字体 → 三平台 CJK → 通用族。动画只放 `prefers-reduced-motion: no-preference`，`@media print` 还原终态，见 `cards/motion.css`。
- **按证据选图**：人物/物件/现场用授权真图并署名；数量/因果用原生图表/SVG；氛围/舞台图按 `image_route` 生成并注“示意”，禁真人肖像、占位框。
- **放手做**：`diagnose` 连报 2 轮同类结构问题或宿主看不到图，改逐屏截图核对。

## Node 4 · 统一机械安检 `diagnose`

```bash
prism.py diagnose out.html --brief brief.json [--medium social] [--assets assets.json] [--viewports 1440x900,1920x1080,1512x982] --out diagnosis.json
prism.py diagnose 'out.html?view=grid' --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
prism.py verify out.pptx --facts facts.json [--medium print]   # 只要硬边界
```

**硬边界（不可豁免，失败码 1）**：`B-facts` 事实覆盖｜`B-contrast` 正文 4.5:1、大字 3:1、压图字实测｜`B-geometry` 溢出遮挡，碰撞按裁剪后可见文字测｜`B-liveness` PPTX 原生对象、HTML 可用控件真变化（跳禁用态）｜`B-viewport` 三视口无横溢且居中｜`B-sticky-seam` 非打印长页中段相邻吸顶/固定栏留 1–16px 缝｜`B-assets` 署名、示意图注、无占位｜`B-hidden-at-rest` 内容默认透明或首屏静止不透明度 <0.85。

**AI 味反射（HTML，可豁免）**：`R-eyebrow` 宽字距大写眉标｜`R-template-punct` 中点串/尾箭头/装饰圆点｜`R-accent-word` 标题单词换色/斜体｜`R-nonseq-num` 非步骤 01/02/03｜`R-nested-card` 卡套卡、同款卡 ≥6 或圆角 >3 档｜`R-crowded-head` 标题贴上块｜`R-mono-costume` 非代码用等宽｜`R-claude-default` 无品牌落入暖纸+衬线+陶土｜`R-sibling-clone` 与账本近 3 条色骨皆同。

**诊断**：major 含 `D-motion`、`D-cjk-fonts`、`D-font-fallback`、`D-placeholder-box`（豁免虚线槽与 `aria-hidden`）。minor 含 `D-scroll-clip`、`D-chrome-chroma`、`D-copy-hygiene`、`D-transition-all`、`D-overlay-overscroll`。`palette_k` 放宽 `D-hue-noise` 至 `max(3,k+2)`。

- `--waive ID:理由` 可重复。`R-*` 理由须 ≥24 字符、含实词、不复用；`B-*` 一律拒绝。
- 事实默认 `scope: "visible"`，讲师提示写 `"scope": "notes"`；支持 `value`/`text`/`must_include`（可含 `{"regex":"…"}`）。static/print/projector/social 的控件记不适用。
- 素材清单：`{"assets":[{"id":"p1","kind":"licensed","role":"evidence","license":"CC BY 4.0","credit":"摄影者"}]}`，生成图写 `"kind":"generated","role":"concept|stage","caption":"示意"`；`id` 对 HTML id/`data-asset` 或 PPTX 形状名。
- 修后重跑，硬失败清零、major 已修或豁免才交付，三轮未解 major 列待办。

## Node 5 · 独立盲审 `inspect`

```bash
prism.py inspect out.html --brief brief.json [--medium social] --out-dir inspect_out
prism.py inspect --scores inspect_out/scores.json
```

接触表顶部 480px 缩略图，下方逐页 A–H×1–6 网格（HTML 每 900px 一页，打印按 PDF 分页，PPTX 经 LibreOffice）；`page_facts` 给空白率与字数。

审阅：缩略图 3 秒写主角与矛盾 → 换牌测试（无关行业仍成立则 `brand_swap_passed=false`）→ 五维 `hook/narrative/typography/contrast/finish` 各 0–10 分，附页格、观察与改法。`narrative` 按 5 环测试，有释义术语不扣分；大片空白与切断的 `<figure>` 记入 `finish`。

- `preserve` 必填 1–2 条：返工不能磨平的辨识度做法。
- `disposition`：`ship`（≥42/50 且换牌通过）｜`fix`（按页格返工，保 preserve）｜`rebuild`（<30、换牌失败或模板化，重搭）｜`recapture`（截图异常，不耗轮次）。
- 制作者填 `reviewer: "self"`，自评满分也要独立审阅者填 `"blind"`；`status: independent_pass` 才通过，最多两轮。

## Node 6 · 结果先行交付 + 反应闭环

1. 首行给结果与一句核心变化；安检与盲审一行带过，不贴流水账。
2. **How it went / 未知与边界**：2–4 行写做到什么、未核实项与可能错处；未解列待办。
3. 末尾 ≤3 条“接下来可以做”，第 1 条标 `[推荐]` 并写所得与代价；回编号或动词进 Track S。
4. 交付 HTML 后 `ledger add`。用户明确说出稳定偏好才 `pref add "原话" --scope <范围>`。
