---
name: prism
description: "棱镜设计引擎（Prism）。从原材料和读者的具体任务推导原生可编辑 PPT 或 HTML 的结构，用可选的因果机制和标杆透镜解决表达难点，再按实际交付媒介核验事实、对比度、几何、可编辑性或交互。触发词包括 prism、棱镜、升级 PPT 质感、框架级 HTML、像素体检、场景诊断。"
---

# Prism（棱镜）v3.1 · Material-First + Audience-First

事实覆盖、WCAG 对比度、几何完整、原生可编辑性或真实交互构成硬边界。其余设计取舍依次服从用户要求、品牌身份、读者任务与交付媒介。品牌规定强调色的色相，场景决定它用于什么、放在哪里、用多少。

`PRISM` 指本技能目录。CLI 输出 UTF-8 JSON。PPT 核验依赖 python-pptx、Pillow，HTML 核验需要 Playwright Chromium，品牌查询需要 PyYAML，评分校验需要 jsonschema。

## Step 0 · 读原件与委托，写第二次生成指令

在生成或调用 `lookup` 前，完成两件事。

1. 盘点原始材料。定位关键条款、表格行列、图和出处，识别证据形态与可证明的关系，保留单位、分母、时间截点、冲突版本和非数字例外。可用 `extract-ir <input> --out ir.json` 提取 PPT、HTML、Markdown 或文本的线索。自动事实元组主要抓含数字的行，非数字条款需从原件补入。
2. 明确读者要做的可观察动作（`reader.action`）、怎样判断成功（`reader.success`）、做判断时必须看见哪些依据（`reader.decision_basis`）。把证据位置、须同屏的依据、读者动作、未决问题及成功条件写进**第二次生成指令**，让生成模型据此搭原创骨架。

例如，某份材料只给了期初、期末余额和合同限制，第二次指令可以这样写：“请让审批人在同一页核对两期余额和合同限制，并指出哪笔款项可动用。两行沿用原件的日期和单位，条款旁标注编号。缺少受限金额时，把它列为批准前需要补齐的数字。”

可选的 `brief.json` 把同一判断带入检索和诊断。以下示例中，余额有来源，变动原因待查。

```json
{
  "reader": {
    "action": "核对两期余额并决定能否动用资金",
    "success": "能引用限制条款，指出批准前缺少的数字",
    "decision_basis": "账表的期初、期末余额与合同第七条"
  },
  "axes": {"audience": "exec", "task": "decide", "medium": "print"},
  "evidence": {"has_start_end_baseline": "余额表，第 1 和第 8 行"},
  "facts": [{"id": "restriction", "value": "动用前须取得书面同意"}],
  "unknowns": ["受限金额", "两期之间可加总的变动项"]
}
```

`reader` 的三个字段填写非空文本。按实际情况填写下列轴，缺失轴留空。显式 `--axes` 可覆盖 brief 中同名轴。

| 轴 | 取值 |
|---|---|
| `audience` | `exec · operator · expert · public` |
| `task` | `decide · scan · explore · learn · persuade` |
| `medium` | `live · static · print · projector` |
| `density` | `sparse · medium · dense` |
| `session` | `glance · read · daily` |
| `tone` | `warm · neutral · precise` |

## Step 1 · 原创骨架与可选查询

先用材料和读者动作决定顺序、同屏依据与状态变化。定量结论的数字有证据时才写进标题。定性判断用文字说清，画廊或探索页可用描述性标题。遇到具体表达难点时再检索，**可以使用零张透镜**。

```bash
python3 "$PRISM/scripts/prism.py" lookup --surface ppt --brief brief.json --intent "balance change"
python3 "$PRISM/scripts/prism.py" lookup --explain precomputed-scenarios
```

- `evidence` 的键对应 `cards/*.jsonl` 中的 `applicable_when`。值优先写原文位置，布尔值也可声明已核实或缺乏的特征。已有特征清单可传已核实的特征名数组，或包含 `feature` 和 `source` 的记录数组。只有全部前提获正面支持，透镜才有资格入选。仅有两期余额时，桥图缺少可加总的驱动项。`--flags no_drivers` 等排除条件始终生效。
- 因果查询最多展开 3 条机制、附 0–2 张透镜和品牌摘要。UTF-8 输出含换行严格小于 2048 字节。`resolved` 保留适用的裁定，`winner` 给胜者 ID，`both` 的 `ids` 给两个 ID，`ask` 指出缺少的裁定轴。`lookup --explain <id>` 可取回机制全文、冲突规则、诊断规则或 `brand:<name>`。有 `omitted` 时列出因空间省去的项。
- 可单独使用 `--axes "task=decide,medium=projector"` 查询场景机制。原有 `lookup --surface ppt --intent "kpi trend" --brand keynote-signal` 返回 v1 透镜与品牌规则。内置品牌为 `editorial-research`、`obsidian-precision`、`keynote-signal`，自定义包沿用 `brands/*.yaml` 的结构。

## Step 2 · 生成、渲染，每版运行一次 diagnose

PPT 用原生文本、表格和图表，每个可见文字 run 显式声明 Latin 和 East Asian 字体。HTML 用语义元素承载证据，只在读者需要操作且有真实输入输出关系时提供控件。渲染成品后，让读者的成功条件指导目视核对，并对当前版本执行一次诊断。

```bash
python3 "$PRISM/scripts/prism.py" diagnose out.html --brief brief.json --out diagnosis.json
```

- `diagnose` 在同一次测量中完成硬边界检查和场景诊断，`boundary_checks` 给出各项结果与失败明细。打印 HTML 在导航前启用 print CSS，按打印视图核验可见事实、对比度和几何。静态、打印及投影 HTML 的控件记为不适用。只需硬边界报告时，可单独使用 `verify <out> --facts facts.json`，打印 HTML 加 `--medium print`。
- Brief 的事实默认 `scope: "visible"`。PPT 的教师提示、出处等可显式声明 `"scope": "notes"`，只查演讲者备注。事实支持 `value`、`text` 或 `must_include`，后者可含 `{"regex":"…"}`。`--facts` 与 brief 一起使用时合并检查。单独传完全未标 scope 的旧 `--facts` 文件沿用历史 PPT 口径，可同时查页内文字与备注。显式标注任一事实后，其余事实默认按可见页核验。
- 硬失败置顶，退出码为 1。审美发现给出实测值、场景影响、修订动作及置信度，启发式发现结合实际渲染判断。`--waive D-id:理由` 记录完整理由，硬失败不可豁免。诊断报告保留全部未豁免发现。
- 按读者的原任务走一遍，修订后重新诊断。硬失败清零、每项 major 已修复或有明确豁免时可交付。三轮仍未解决的 major 随交付列为待办。

### Visual Gravity · 五维像素自审

**Amplifier, Never a Cage.** 像审杂志跨页、NYT 图解或 Keynote 主视觉一样审实际截图。五问用来发现表达机会，模型自选构图、媒介和解法。比例是起点，材料或读者任务需要例外时写明理由。

1. **三秒钩子**　遮住正文看三秒，读者能否指出主角及其面对的矛盾？试让主锚点与正文形成 ≥2.5 倍的尺度反差。
2. **叙事图解**　哪段关系值得画出来？让时间、因果、空间或留存关系决定专用 SVG、原生矢量图或图表的画法；读者应能直接从图中取得一项判断。
3. **三种文字声部**　标题用编辑感衬线或紧排无衬线领读，清晰的正文承接解释，等宽或等宽数字对齐时间和量值。检查三者能否各司其职。
4. **表面与对比**　按使用场景选亮、暗或暖底，可从 ≥80% 中性色起步。克制的信号色应指向特定含义，转灰度后仍能读出结构。
5. **出版级收尾**　按目标尺寸逐页检查裁切、标签相撞、页边与留白；在实际打印页或可编辑文件里复核分页、文字、图形和数据。

需要对比时，同尺寸并看两版，每维各记 0–10 分、一处可指认的像素证据及薄弱处。自评单列，硬边界仍由 `diagnose` 核验。

### 按证据选择图像

1. 人物身份、物件形态、现场光线需要真实授权照片。清单填写 `kind: licensed`、来源、授权与署名，成品在照片旁保留读者可见的 credit。
2. 数量、时间与因果关系使用原生图表、SVG 或矢量图解。让每个标记对应材料中的量或事件。
3. 氛围与概念可以用生成图。本地可用 `local-image`，在线可用当前宿主的原生图像生成能力；不可用时以文字做主视觉。禁止占位框、生成真人肖像，以及给生成图设置 `role: evidence`。生成图旁写“示意”或“illustration”。

`diagnose out.html --brief brief.json --assets assets.json` 会核对可见署名、示意图注与实际压图文字的 4.5:1 对比度。清单格式如下，生成图改用 `"kind":"generated","role":"concept","caption":"光线示意"`。图片 id 对应 HTML 的 id 或 data-asset，可另指定 selector；署名默认在同一 figure，跨区署名可指定 caption_selector。PPTX 的 id 对应图片形状名，重名时另填页码 slide。核对的是实际渲染与标注；授权来源和照片身份须回原始授权页确认。

```json
{"assets":[{"id":"portrait","kind":"licensed","role":"evidence","license":"CC BY 4.0","credit":"摄影者 / 出版者"}]}
```

### 三个声部与动效

HTML 标题、正文、数据分别核对实际生效的字体栈，包括 SVG 标签与纯数字。每个声部都先列主字体，再列 macOS、Windows、Linux 的 CJK 字体，最后列通用族。例如标题用 `"Songti SC", SimSun, "Noto Serif CJK SC", serif`，正文用 `"PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif`，数据用 `Menlo, Consolas, "PingFang SC", "Microsoft YaHei", "Noto Sans Mono CJK SC", monospace` 并启用等宽数字。
[10 行动效示例](cards/motion.css)给出分批入场与 SVG 描线。默认呈现完整内容，只在 `@media (prefers-reduced-motion: no-preference)` 启用动画，并在 `@media print` 还原终态。`diagnose` 用 `D-motion`、`D-cjk-fonts` 标出需要修订的位置。

### 本地像素审阅

`inspect out.html --brief brief.json --out-dir inspect_out` 输出编号接触表、五维审阅提示和评分 schema。HTML 每 900px 分页，打印 brief 按实际 PDF 分页；PPTX 通过本机 LibreOffice 和 Poppler 渲染。图片与字体请放本地，渲染无需模型或网络 API。
将评分存为同目录的 `scores.json`，运行 `inspect --scores inspect_out/scores.json`。每维需填写 0–10 分、页码、A1–H6 坐标与具体观察。低于 42/50 时 CLI 按页、行、列列出返工动作。同目录重渲后进入第二轮；仍低于门槛时交人工裁定。制作者填 `self`，即使满分也需交独立审阅者填 `blind`。目录内的本地评分回执支持重复提交与轮次追踪。
