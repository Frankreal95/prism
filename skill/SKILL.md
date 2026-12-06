---
name: prism
description: "棱镜设计引擎（Prism）v4.5。从原材料和读者任务推导原生可编辑 PPT 或真交互 HTML，生成多色系，检查硬边界与 AI 味，独立盲审后交付。触发词：prism、棱镜、升级 PPT 质感、框架级 HTML、像素体检、场景诊断、配色、bolder、quieter、distill、recast、recolor、adapt。"
---

# Prism（棱镜）v4.5 · Amplifier, Never a Cage

八项硬边界见 Node 4。其余取舍依次服从用户要求、品牌、读者任务与交付媒介。可融合、重构或推翻任何透镜，须写理由。

`prism.py` 指 `python3 "$PRISM/scripts/prism.py"`（`PRISM`=本技能目录），输出 JSON。状态存 `~/.prism/`（`PRISM_HOME` 可改）。

## Node 0 · 分诊与能力探测

| 轨道 | 触发 | 做法 |
|---|---|---|
| **S 外科微调** | 点名局部或精修动词 | 跳过开题与 `lookup`，保原设计系统，只复验受影响区 |
| **M 标准构建** | 默认 | Node 1→6 全链路 |
| **X 方向比选** | “挑方向”或重磅 0→1 | 3 个真实首屏同屏对比，`compare` 防换皮，选定再做 |
| **R 只读审片** | 体检、评审 | 跑 `diagnose` 后，同一查询状态的滚动 HTML 必须实看首屏、中段两张视口截图，核对吸顶栏、文字和面板下沿，再做 `inspect`。长页中段取文档高度 40%，最多滚到底；单屏注明无滚动范围 |
| **E 原位升维** | 结构化 PPTX/HTML：`baseline_triage.recommended_track == "elevate_in_place"` 或已有空间流、泳道、语义色 | Render-First：原页渲成 PNG，实看再规划。原位改 `Presentation(src.pptx)` 或 DOM，锁信息密度，禁空白重建。**保空间拓扑、泳道流向、密度与语义色，重塑画布层次、页眉、珠宝色板、微图与组件；禁拆骨亦禁换皮。** |

精修动词：`bolder`（放大反差）、`quieter`（收敛装饰）、`distill`（减字删容器）、`recast`（换主角形态或叙事）、`recolor <A|B|C>`（只换 `--p-*` 切色系，零重建）、`adapt <pptx|html|print|social>`。

```bash
prism.py env                           # 依赖、宿主、生图路由与水印提示
prism.py pref set image_provider host  # host | local-image | licensed | unset
prism.py palette --brief brief.json [--k auto|2|3|4] [--anchor "#HEX"] --swatch swatch.html  # A/B/C 色系
prism.py palette --from <pptx|html|img|url> --swatch swatch.html
prism.py deconstruct <img|html|url> [--grid g.png] [--pick x,y]
```

`image_route` 按偏好、`local-image`、宿主生图、授权真图选源；`watermark_caution` 非空查水印。

## Node 1 · 盘点 → 双通道 Reframe → 色系 → 一次选择

1. **盘点原件**：定位条款、表格行列、图与出处，保留单位、分母、时间截点、冲突版本和例外。`extract-ir <input> --out ir.json` 抓含数字的行，其余条款从原件补。
2. **双通道 Reframe**：含糊或缺读者动作才重写。内部专业 brief 列读者动作、机制、证据、轴。对用户用白话，隐去轴名、术语与工具名。
3. **动态多色系**：`palette --swatch` 按主题、读者、轴与账本出 A（浅底互补对撞，推荐）/ B（纸底+宝石色）/ C（深墨舞台；print/projector 改脆白），`k`=2（70:30）/3（60:25:15）/4（等分+●▲■◆），对比度、灰度阶与色盲已解；品牌色用 `--anchor`。0→1 用 `--intent`；既有稿或参考图/网页用 `--from <pptx|html|img|url>`。选中方案或 `palette_k` 写进 brief。
4. 0→1、无品牌/锚色/参考图、未说“直接做/你定”、宿主能等回复，全中才发一张白话卡：2–3 个方向 × A/B/C 色卡，标 `[推荐: 1A]`，回编号或“直接做”即开工。否则免问按推荐做。缺的事实列未知，不编造。
5. **开头 4 行设计契约**：① 主角与读者动作；② 表面模式与视觉方向；③ 色系方案+字体声部；④ 事实来源与未知项。“高级”须落成可见决定。
6. **表面模式校准审美野心**：

| 模式 | 场景 → 尺度 | 常落轴 |
|---|---|---|
| `Persuade` | 路演、发布 → 大胆色彩、强记忆点 | `task=persuade` |
| `Operate` | 工作台、看板 → 克制表面，首屏即工作区 | `audience=operator,session=daily` |
| `Read` | 研报、政策、教材 → 60–72ch 行宽，口径可溯 | `task=learn\|decide,session=read` |
| `Experience` | 热点图解、作品集 → 主视觉主导 | `task=explore` |

“打印/A4/公文”推断 `medium=print`，“投影/教室”推断 `projector`。

## Node 2 · 原创骨架 → 可选因果检索 → 防撞脸

先用材料和读者动作定顺序、同屏依据与状态变化，再按需检索，**可零透镜**。定量结论有证据才进标题。

```json
{"reader":{"action":"决定能否动用资金","success":"指出缺的数字","decision_basis":"两期余额与第七条"},
 "axes":{"audience":"exec","task":"decide","medium":"print"},"palette_k":2,
 "evidence":{"has_start_end_baseline":"余额表第 1、8 行"},
 "facts":[{"id":"restriction","value":"动用前须书面同意"}],"unknowns":["受限金额"]}
```

轴：`audience` exec·operator·expert·public｜`task` decide·scan·explore·learn·persuade｜`medium` live·static·print·projector｜`density` sparse·medium·dense｜`session` glance·read·daily｜`tone` warm·neutral·precise。

```bash
prism.py lookup --surface ppt --brief brief.json [--track fresh|elevate_in_place] --intent "balance change"
prism.py lookup --surface html --axes "task=decide,medium=projector" [--flags no_drivers] [--brand keynote-signal]
prism.py lookup --explain <id>     # 机制、工艺、R1–R6、D-*、R-*、hard:<check>、透镜卡、brand:<name>
```

- 输出 <2048 B：≤3 机制、0–2 透镜、品牌摘要、`resolved`、`craft_directives`（≤6 工艺指令），余列 `omitted`。
- `evidence` 键对应卡片 `applicable_when`，前提全获支持才入选；`--flags` 排除始终生效。
- 内置品牌 `editorial-research`、`obsidian-precision`、`keynote-signal`，自定义放 `brands/*.yaml`。
- 账本近 3 条同底色家族附 `avoid_recent`；用户指定风格优先。

```bash
prism.py ledger add out.html [--project P] [--mode Persuade]   # 交付后记录指纹；另有 list / check
prism.py compare a.html b.html c.html                          # Track X 两两比对
```

指纹取 1440×900 首屏：OKLab 色距 `<0.06` 同色，32×20 边缘骨架相关 `>0.75` 同骨。`is_reskin`（换色不换骨）或 `is_clone`（色骨皆同）为真即重搭骨架。

## Node 3 · 全力承诺构建 + Craft Floor

- **双媒介原生**：PPT 用原生文本、表格、图表，每个 run 同时声明 Latin 与 East Asian 字体，讲稿放备注。HTML 用语义元素承载证据，控件须有真实输入输出。
- **空间先于边框**：留白与字阶能分层就不加框，不套卡片；定制 `::selection`、`scrollbar-color`、`tabular-nums`。
- **色角色绑定 `--p-*`**：HTML 颜色只引用选中方案的 `--p-ground/surface/ink/muted/line/focal/c1…ck(-tint/-fill-ink)`，正负语义色另设；不用数字上标充当状态签，转灰度后结构可读。
- **正文全链路**：`Read`/`Operate` 正文答全 5 问：结论 → 机制 → 证据 → 影响 → 边界与未知。术语首现附白话释义，不删深度。
- **版面**：正文块禁 `min-height:100vh/900px`；`<figure>` 加 `break-inside:avoid`；首屏标题与正文禁从 `opacity<1` 渐入。
- **三声部字体**：标题、正文、数据各列主字体 → 三平台 CJK 字体 → 通用族。
- **动效**：动画只放 `prefers-reduced-motion: no-preference`，`@media print` 还原终态，见 `cards/motion.css`。
- **按证据选图**：人物、物件、现场用授权真图并署名；数量、时间、因果用原生图表/SVG；氛围按 `image_route` 生成并注“示意”，禁真人肖像、占位框。
- **放手做**：`diagnose` 连报 2 轮同类结构问题或宿主看不到图，改逐屏截图核对。

## Node 4 · 统一机械安检 `diagnose`

```bash
prism.py diagnose out.html --brief brief.json [--assets assets.json] [--viewports 1440x900,1920x1080,1512x982] --out diagnosis.json
prism.py diagnose 'out.html?view=grid' --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
prism.py verify out.pptx --facts facts.json [--medium print]   # 只要硬边界
```

**硬边界（不可豁免，失败退出码 1）**：`B-facts` 页面与备注事实覆盖｜`B-contrast` 正文 4.5:1、大字 3:1、压图字实测｜`B-geometry` 溢出、遮挡，碰撞按祖先滚动区裁剪后的可见文字测量｜`B-liveness` PPTX 原生对象、HTML 可用控件真实变化，跳过明确禁用态｜`B-viewport` 三视口无横溢且居中｜`B-sticky-seam` 非打印长页中段相邻吸顶或固定栏间留 1–16px 缝隙｜`B-assets` 署名、示意图注、无占位｜`B-hidden-at-rest` 内容默认透明，或首屏标题/正文静止不透明度 <0.85。

**AI 味反射（HTML，可豁免）**：`R-eyebrow` 宽字距大写眉标｜`R-template-punct` 中点串、尾箭头、装饰圆点｜`R-accent-word` 标题单词换色/斜体｜`R-nonseq-num` 非步骤 01/02/03｜`R-nested-card` 卡套卡、同款卡 ≥6 或正圆角混用超过 3 档｜`R-crowded-head` 标题贴上一区块｜`R-mono-costume` 非代码用等宽｜`R-claude-default` 无品牌落入暖纸+衬线+陶土｜`R-sibling-clone` 与账本近 3 条色骨皆同。

**诊断**：major 含 `D-motion`、`D-cjk-fonts`、`D-font-fallback`、`D-placeholder-box`（豁免虚线槽与 `aria-hidden`）。minor 含 `D-scroll-clip`、`D-chrome-chroma`、`D-copy-hygiene`、`D-transition-all`、`D-overlay-overscroll`。`palette_k` 放宽 `D-hue-noise` 至 `max(3,k+2)`。

- `--waive ID:理由` 可重复。`R-*` 理由须 ≥24 字符、含实词、不同规则不复用；`B-*` 一律拒绝。
- 事实默认 `scope: "visible"`，讲师提示写 `"scope": "notes"`；支持 `value`/`text`/`must_include`（可含 `{"regex":"…"}`）。static/print/projector 的控件记为不适用。
- 素材清单：`{"assets":[{"id":"p1","kind":"licensed","role":"evidence","license":"CC BY 4.0","credit":"摄影者"}]}`，生成图写 `"kind":"generated","role":"concept","caption":"示意"`；`id` 对应 HTML id/`data-asset` 或 PPTX 形状名。
- 修后重跑，硬失败清零、major 已修或豁免才交付，三轮未解 major 列待办。

## Node 5 · 独立盲审 `inspect`

```bash
prism.py inspect out.html --brief brief.json --out-dir inspect_out
prism.py inspect --scores inspect_out/scores.json
```

接触表顶部 480px 缩略图，下方逐页 A–H×1–6 网格（HTML 每 900px 一页，打印按 PDF 分页，PPTX 经 LibreOffice）；`page_facts` 给空白率与字数。

审阅：缩略图 3 秒写主角与矛盾 → 换牌测试（换无关行业骨架仍成立则 `brand_swap_passed=false`）→ 五维 `hook/narrative/typography/contrast/finish` 各 0–10 分，附页、格、观察与改法。`narrative` 按 5 环读者测试，有释义的术语不扣分；大片空白与切断的 `<figure>` 记入 `finish`。

- `preserve` 必填 1–2 条：返工不能磨平的辨识度做法。
- `disposition`：`ship`（≥42/50 且换牌通过）｜`fix`（按页格返工，保护 preserve）｜`rebuild`（<30、换牌失败或骨架模板化，重搭不打补丁）｜`recapture`（截图异常，不耗轮次）。
- 制作者填 `reviewer: "self"`，自评满分也要独立审阅者填 `"blind"`；`status: independent_pass` 才算通过。最多两轮，仍未过交人工裁定。

## Node 6 · 结果先行交付 + 反应闭环

1. 首行给可打开的结果与一句核心变化；安检与盲审一行带过，不贴流水账。
2. **How it went / 未知与边界**：2–4 行说明做到什么、未核实或默认值与可能错处；未解列待办。
3. 末尾最多 3 条“接下来可以做”，第 1 条标 `[推荐]` 并写所得与代价；回编号或动词进 Track S。
4. 交付 HTML 后 `ledger add`。用户明确说出稳定偏好才 `pref add "原话" --scope <范围>`。
