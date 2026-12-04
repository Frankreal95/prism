---
name: prism
description: "棱镜设计引擎（Prism）：赋能而不限死强模型的第一性原理设计先验、像素级标杆透镜（Lenses）与客观硬边界守门员。当需要把普通 PPT 重排升维成高管级原生可编辑 Deck、从零或基于 Proposal 做框架级 HTML 报告/推演台、把品牌包（editorial-research / obsidian-precision / keynote-signal 或自定义）与顶尖机构版式正交融合、或对现有 PPT/HTML 做像素级对比度与真交互体检时调用。触发词：prism / 棱镜 / 升级PPT质感 / 框架级HTML / 像素体检。"
---

# Prism（棱镜）— 赋能而不限死的设计推理引擎

> **核心宪章（Amplifier, Never a Cage）**：死模板是「模具」，而 **Prism（棱镜）** 不遮挡模型自身的光芒——只提供**像素级设计物理原理、顶尖作品拆解透镜（Lenses）与客观硬边界确认**，绝不锁死 CSS 类名或版式结构。你有权为了更好服务用户意图而融合、重构甚至推翻任何参考视角。

下文 `PRISM` 指本技能目录（`install.sh` 默认装到 `~/.claude/skills/prism`、`~/.codex/skills/prism` 等），脚本统一以 `python3 $PRISM/scripts/prism.py` 调用；依赖 `python-pptx`、`Pillow`、`PyYAML`、`playwright`（HTML 检查需 `playwright install chromium`）。

## 四步推理工作流（Draft-Before-Consult）

### Step 1 · 意图、受众与事实锁（Fact Lock）
1. 明确三个问题：**读者是谁？**（董事会 / 投资人 / 运营分诊 / 外部客户）**这页/站要促成什么决定或行动？** **哪些数字、口径、限定条件绝不能丢或篡改？**
2. 若输入为已有 `.pptx`、`.md` 或 `.html`，先跑：
   ```bash
   python3 $PRISM/scripts/prism.py extract-ir <input_path> --out ir.json
   ```
   锁定七元事实清单（主体、指标、数值、单位、期间、口径、限定脚注）与旧稿未解析对象清单。也可手写 `facts.json`：`[{"id":"arr","value":"$18.4M"}, {"id":"row","must_include":["NRR",{"regex":"\\b118%"}]}]`。

### Step 2 · 先立无参考原创骨架（Zero-Reference Original Thesis）
**在查阅任何参考 Lens 之前**，先完全基于用户材料独立形成你的结构方案：
- **PPT**：理清真实叙事弧，合并重复/草稿冗余页、拆分过载页；确保「只读每页主标题即可读通整份论证」；规划跨页版式节奏变化。
- **HTML**：先做宏观信息架构（IA）与状态拓扑，而非局部画卡片——明确采用哪种框架（高管决策模拟器 / 研究机构长卷 / 高密度分诊台 / 叙事发布会），定义核心交互与状态跃迁。

### Step 3 · 按需借力像素原理与标杆透镜（Targeted Lens Consultation）
针对具体表达难点按需检索（`<5ms`）：
```bash
python3 $PRISM/scripts/prism.py lookup --surface <ppt|html> --intent "<具体表达难点>" [--flags "<数据特征>"] [--brand keynote-signal]
```
- `principles/` 提供跨体裁的像素级定量物理（对比度、字阶比+补偿条件、色彩面积配额、图表信息增量）。
- `cards/*.jsonl` 只提供**实测物理区间 + 成立机制 + `when_not_to_use` 避坑警报**（**零固定类名、零外部色值**），标杆来源均为公开作品（Etsy / Spotify IR Deck、Linear、Stripe、Vercel、McKinsey、OWID）。若当前数据不满足 `applicable_when`，立即放弃该 Lens，切勿生搬硬套。
- 品牌包位于 `brands/*.yaml`：
  - `editorial-research` — 研究机构白纸：`#FFFFFF` / `#171717` / 钴蓝 `#1638A0`，零阴影、等宽数字。
  - `obsidian-precision` — 暗色精密：`#0B0D12` 底、`#13161E` 发丝面、`#F7F8F8` 墨、单一 `#38BDF8` 或 `#2EE6C4` 强调。
  - `keynote-signal` — 高管单色 + 信号黄：`#17181A` 炭黑 / `#FFFFFF` 日光 / `#FFE600` 焦点（面积 ≤10%，黄底上必须 `#171717` 墨）。
  - **品牌管身份色与签名元素，标杆只供结构启发**，二者正交组合；自定义品牌照同一 schema（`modes.<mode>.palette.accent` / `accent_budget` / `hard_prohibitions`）新增 yaml 即可。

### Step 4 · 原生交付、边界确认与物理镜像自检
- **PPT**：100% 原生可编辑 `python-pptx` 对象（文本框 + 原生表 + 原生图表，禁止整页位图），每个 run 显式声明 Latin + `<a:ea>` 东亚字体（如 `Helvetica Neue` + `PingFang SC`），旧页映射写入 Speaker Notes。macOS 上可用仓库根目录的 `scripts/render_pptx_mac.py` 经 LibreOffice 渲染 PNG 自查。
- **HTML**：语义化结构 + `:root` Token，每个可交互控件必须真实改变可见 DOM 状态，遵循正绿负红、诚实状态与无横向溢出原则。
- 交付前运行硬边界检查与像素物理镜像：
  ```bash
  python3 $PRISM/scripts/prism.py verify <output_path> --facts facts.json [--brand keynote-signal]
  ```
  - `boundary_checks`（事实 100% 覆盖、WCAG 对比度、零溢出/遮挡、原生可编辑/真交互）为**硬通过门**；
  - `aesthetic_telemetry`（色度面积占比、留白率、卡片数、品牌强调色占比等）为**非阻断镜像**，供你对照视觉截图自主判断是否需要精修。
