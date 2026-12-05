---
name: prism
description: "棱镜设计引擎（Prism）v4。从原材料和读者任务推导原生可编辑 PPT 或真交互 HTML：分诊改动粒度，按表面模式定审美尺度，机械安检硬边界与 AI 味，独立盲审后交付。触发词：prism、棱镜、升级 PPT 质感、框架级 HTML、像素体检、场景诊断、bolder、quieter、distill、recast、adapt。"
---

# Prism（棱镜）v4.0 · Amplifier, Never a Cage

硬边界只有七项（Node 4）；其余取舍依次服从用户要求、品牌、读者任务与交付媒介。模型可融合、重构或推翻任何透镜，写明理由即可。

下文 `prism.py` 指 `python3 "$PRISM/scripts/prism.py"`（`PRISM`=本技能目录），输出 JSON。依赖 python-pptx、Pillow、PyYAML、jsonschema、Playwright Chromium；PPTX 审片另需 LibreOffice、Poppler。本机状态存 `~/.prism/`（`PRISM_HOME` 可改到技能目录外）。

## Node 0 · 分诊与能力探测

| 轨道 | 触发 | 做法 |
|---|---|---|
| **S 外科微调** | 点名局部或精修动词 | 跳过开题与 `lookup`，保住原设计系统，只复验受影响区 |
| **M 标准构建** | 默认 | Node 1→6 全链路 |
| **X 方向比选** | “给我挑方向”或重磅 0→1 | 3 个真实首屏同屏对比，`compare` 防换皮，选定再做完整版 |
| **R 只读审片** | 体检、评审 | 只跑 `diagnose`/`inspect` 给证据与裁决，不改源文件 |

精修动词：`bolder`（放大尺度反差与色彩承诺）、`quieter`（收敛装饰与强调色面积）、`distill`（减字删冗余容器）、`recast`（换主角形态或叙事，事实不变）、`adapt <pptx|html|print|social>`（换媒介或尺寸）。

```bash
prism.py env                           # 依赖、宿主、生图技能、image_route、watermark_caution
prism.py pref set image_provider host  # host | local-image | licensed | unset
```

`image_route` 依次按已存偏好、`local-image`、宿主生图、授权真图选源；`watermark_caution` 非空时查生成图四角水印，有则换下一来源。

## Node 1 · 零摩擦盘点 + 一次人话提问

1. **盘点原件**：定位条款、表格行列、图与出处，保留单位、分母、时间截点、冲突版本和非数字例外。`extract-ir <input> --out ir.json` 抽 PPT/HTML/Markdown/文本线索，但主要抓含数字的行，非数字条款从原件补。
2. **提问纪律**：材料够用或用户说“直接做/你定”→ 0 提问。确有决定骨架的缺口 → 只问 1 次，≤3 个人话问题，每题附推荐默认项，回“直接做”即开工。缺的事实列为未知项，绝不编造。
3. **开头 4 行设计契约**：① 主角与读者动作；② 表面模式与视觉方向；③ 底色+主色+字体声部；④ 事实来源与未知项。“高级/大气/简洁”必须落成可见决定（底色、主色、尺幅反差、主角形态），不写形容词。
4. **表面模式校准审美野心**：

| 模式 | 场景 → 尺度 | 常落轴 |
|---|---|---|
| `Persuade` | 路演、发布 → 大胆色彩、强记忆点 | `task=persuade` |
| `Operate` | 工作台、看板 → 克制表面，首屏即工作区 | `audience=operator,session=daily` |
| `Read` | 研报、政策、教材 → 60–72ch 行宽，口径可回溯 | `task=learn\|decide,session=read` |
| `Experience` | 热点图解、作品集 → 主视觉主导，界面退后 | `task=explore` |

“打印/A4/公文”推断 `medium=print`，“投影/教室”推断 `projector`。

## Node 2 · 原创骨架 → 可选因果检索 → 防撞脸

先用材料和读者动作定顺序、同屏依据与状态变化，再按需检索，**可以零透镜**。定量结论有证据才写进标题。

```json
{"reader":{"action":"核对两期余额并决定能否动用资金","success":"能指出缺的数字","decision_basis":"两期余额与合同第七条"},
 "axes":{"audience":"exec","task":"decide","medium":"print"},
 "evidence":{"has_start_end_baseline":"余额表第 1、8 行"},
 "facts":[{"id":"restriction","value":"动用前须取得书面同意"}],
 "unknowns":["受限金额"]}
```

轴：`audience` exec·operator·expert·public｜`task` decide·scan·explore·learn·persuade｜`medium` live·static·print·projector｜`density` sparse·medium·dense｜`session` glance·read·daily｜`tone` warm·neutral·precise。

```bash
prism.py lookup --surface ppt --brief brief.json --intent "balance change"
prism.py lookup --surface html --axes "task=decide,medium=projector" [--flags no_drivers] [--brand keynote-signal]
prism.py lookup --explain <id>     # 机制、R1–R6、D-*、R-*、hard:<check>、透镜卡（含 skeleton）、brand:<name>
```

- 输出 <2048 B：≤3 条机制、0–2 张透镜、品牌摘要、`resolved` 裁定（`winner`/`both`/`ask`），省掉的列在 `omitted`。
- `evidence` 键对应卡片 `applicable_when`，前提全获正面支持才入选；`--flags` 排除始终生效。
- 内置品牌 `editorial-research`、`obsidian-precision`、`keynote-signal`，自定义照 `brands/*.yaml` 放入。
- 账本最近 3 条同一底色家族时附 1 行 `avoid_recent`；用户明确要的风格永远优先。

```bash
prism.py ledger add out.html [--project P] [--mode Persuade]   # 交付后记录指纹
prism.py ledger list [--last 8]
prism.py ledger check out.html [--last 3]
prism.py compare a.html b.html c.html                          # Track X 三方向两两比对
```

指纹取 HTML 的 1440×900 首屏：OKLab 色距 `<0.06` 为同色，32×20 边缘骨架相关 `>0.75` 为同骨。`is_reskin`（换色不换骨）或 `is_clone`（色骨皆同）为真即重搭该方向骨架。

## Node 3 · 全力承诺构建 + Craft Floor

- **双媒介原生**：PPT 用原生文本、表格、图表，每个文字 run 同时声明 Latin 与 East Asian 字体，讲稿放备注。HTML 用语义元素承载证据，控件只在有真实输入输出时出现；多平台裁切从同一源出。
- **空间先于边框**：留白与字阶能分层就不加框，不套卡片。
- **定制默认表面**：`::selection`、`scrollbar-color`、数字 `tabular-nums`。
- **三层色角色**：中性底 / 身份色 / 语义色；语义色指向具体状态，不用数字上标充当状态签，转灰度后结构仍可读。
- **三声部字体**：标题、正文、数据各列主字体 → macOS/Windows/Linux CJK 字体 → 通用族。
- **动效**：内容默认可见，动画只放 `prefers-reduced-motion: no-preference`，`@media print` 还原终态，见 [cards/motion.css](cards/motion.css)。
- **按证据选图**：人物、物件、现场用授权真图并保留可见署名；数量、时间、因果用原生图表/SVG；氛围、概念按 `image_route` 生成并注“示意”，禁真人肖像、占位框和 `role: evidence`。
- **放手做**：强模型默认放手做；`diagnose` 连续 2 轮报同类结构问题或宿主看不到图时，改逐屏截图核对。

## Node 4 · 统一机械安检 `diagnose`

```bash
prism.py diagnose out.html --brief brief.json [--assets assets.json] [--viewports 1440x900,1920x1080,1512x982] --out diagnosis.json
prism.py verify out.pptx --facts facts.json [--medium print]   # 只要硬边界
```

**硬边界（不可豁免，失败退出码 1）**：`B-facts` 可见页与备注事实覆盖｜`B-contrast` 正文 4.5:1、大字 3:1、压图文字实测｜`B-geometry` 溢出、碰撞、文字被遮挡｜`B-liveness` PPTX 原生对象、HTML 控件真实变化｜`B-viewport` HTML 屏幕三视口无横溢且居中｜`B-assets` 署名、示意图注、无占位｜`B-hidden-at-rest` 内容默认 `opacity:0` 依赖 JS 才显现。

**AI 味反射（HTML，可豁免）**：`R-eyebrow` 宽字距全大写眉标｜`R-template-punct` `A · B · C` 中点串、尾箭头 `→`、装饰圆点｜`R-accent-word` 标题单词换色或斜体｜`R-nonseq-num` 非步骤区块的 01/02/03｜`R-nested-card` 卡片套卡片或同款卡 ≥6｜`R-crowded-head` 标题贴上一区块多于贴自身正文｜`R-mono-costume` 非代码短标签用等宽｜`R-claude-default` 未指定品牌时落入暖纸+衬线+陶土色｜`R-sibling-clone` 与账本最近 3 条色骨皆同。

**场景诊断 `D-*`**：按轴触发，给实测值、影响、修法与置信度；含 `D-motion`、`D-cjk-fonts`。

- `--waive ID:理由` 可重复。`R-*` 理由须 ≥24 字符、含非套话实词、不同规则不复用；`B-*` 一律拒绝。
- 事实默认 `scope: "visible"`，讲师提示写 `"scope": "notes"` 只查备注；支持 `value`/`text`/`must_include`（可含 `{"regex":"…"}`）。打印按 print CSS 核验；static/print/projector 的控件记为不适用。
- 素材清单：`{"assets":[{"id":"portrait","kind":"licensed","role":"evidence","license":"CC BY 4.0","credit":"摄影者"}]}`，生成图写 `"kind":"generated","role":"concept","caption":"光线示意"`；`id` 对应 HTML id/`data-asset` 或 PPTX 图片形状名。授权真伪仍须回原始页确认。
- 修后重跑；硬失败清零、major 已修或已豁免才交付，三轮未解的 major 列为待办。

## Node 5 · 独立盲审 `inspect`

```bash
prism.py inspect out.html --brief brief.json --out-dir inspect_out
prism.py inspect --scores inspect_out/scores.json
```

接触表顶部为 480px 缩略图，下方逐页 A–H×1–6 网格（HTML 每 900px 一页，打印按 PDF 分页，PPTX 经 LibreOffice）；`page_facts` 给每页空白率与字数。离线渲染，缺本地资源即报错。

审阅：缩略图看 3 秒写下主角与矛盾 → 换牌测试（换成无关行业名称骨架仍成立则 `brand_swap_passed=false`）→ 五维 `hook/narrative/typography/contrast/finish` 各 0–10 分，附页、格、观察与改法。

- `preserve` 必填 1–2 条：最有辨识度、返工时不能磨平的做法。
- `disposition`：`ship`（≥42/50 且换牌通过）｜`fix`（按页格返工，保护 preserve）｜`rebuild`（<30、换牌失败或骨架模板化，重搭骨架不打补丁）｜`recapture`（截图异常，重截不耗轮次）。
- 制作者填 `reviewer: "self"`，自评满分也要独立审阅者填 `"blind"`；`status: independent_pass` 才算盲审通过。最多两轮，第二轮仍未过交人工裁定。

## Node 6 · 结果先行交付 + 反应闭环

1. 首行给可打开的结果（路径或本机预览链接）和一句核心变化；不贴工具流水账，安检与盲审结论一行带过，未解项列待办。
2. 末尾给最多 3 条“接下来可以做”，第 1 条标 `[推荐]`，写清得到什么与代价，如 `1. [推荐] 出 Web/1200×630/1080×1350 传播图，约 1 轮`、`2. bolder / quieter / distill`、`3. adapt pptx`。用户回编号或动词即进 Track S。
3. 交付 HTML 后 `ledger add`。用户明确说出稳定偏好才记 `prism.py pref add "原话" --scope <范围> [--evidence 出处]`，只在该范围生效。
