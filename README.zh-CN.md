<div align="center">

# Prism 棱镜

**别再用死模板给前沿大模型戴手铐。**<br>
给 AI 智能体的设计物理原理、标杆透镜与硬核验收闸门，让它直接交付原生可编辑 PPTX 与真交互 HTML。

[![License: MIT](https://img.shields.io/badge/license-MIT-171717.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-171717.svg)](pyproject.toml)
[![Agent Skill](https://img.shields.io/badge/agent%20skill-Claude%20Code%20·%20Codex%20·%20Antigravity%20·%20Cursor-171717.svg)](skill/SKILL.md)
[![Tests: 336 passing](https://img.shields.io/badge/tests-336%20passing-171717.svg)](tests)

**v4.5** · [English](README.md) · **简体中文** · [交互式前后对比页](docs/index.html)

</div>

<p align="center">
  <img src="docs/assets/hero-compare.png" alt="左：紫色渐变 AI 落地页；右：同一组事实经 Prism 重建为暗色决策备忘录" width="100%">
</p>

| `< 2 KiB` | `1.09 ms` | `0% → 100%` | `100%` | `336` |
|:---:|:---:|:---:|:---:|:---:|
| 单次检索占用的上下文（不用整包加载约 335 KB 技能语料） | 冷启动检索中位数（n=25），热调用 0.02 ms | 3 个案例的硬边界通过率（0/3 → 3/3） | 原生可编辑 PPTX（0 张整页位图）与真交互 HTML（0 个死控件） | 回归测试全部通过（`pytest`，v4.5） |

## 为什么模板会拖累前沿模型

模板就是模具：固定类名、锁死版式、套用别人的审美。弱模型套上去显得平庸，强模型套上去也一样平庸。Prism 不做模具，做的是透镜。

- **放大器宪章：只放大，不设笼。** Prism 提供像素级物理规律（WCAG 对比度、字阶比、强调色面积配额），以及写明成立机制和 `when_not_to_use` 避坑警报的标杆透镜。不规定任何类名，不借用任何品牌色值。模型可以融合、重构甚至推翻任何一条参考。
- **材料与读者优先（Material-First + Audience-First）。** 先读原件与委托，把读者动作、必须同看的证据和成功条件写进第二次生成指令，再据此起草。遇到表达难点时可用 `lookup --brief`，只返回材料满足前提的透镜，结果可以为空。
- **硬边界与软镜像分离。** `verify` 只拦客观错误：事实缺失、对比度低于 4.5:1、溢出、文字重叠或被遮挡、整页位图、点了没反应的按钮、三个视口下横向溢出或不居中、内容要等 JavaScript 才显现或首屏文字静止不透明度低于 0.85。任何一项不过就退出码 1。审美相关的指标（色彩占比、强调色配额、字阶、卡片数）只作为遥测数据返回，由模型对照截图自己判断。

## 工艺词表、微交互物理与多模态品味摄取（v4.5）

- **场景路由精准工艺词表（`cards/craft-lexicon.yaml`）**：21 条可验证工艺指令，覆盖空间图底、光学排版、感知信号与触觉连续四大族。`lookup` 按媒介、场景轴与 `--track fresh|elevate_in_place` 在 `< 2 KiB` 预算内自动注入最多 6 条 `craft_directives`，且严格禁止将实时交互条款路由到 PPTX 或打印/静态/投影页面。
- **微交互物理 CSS 与 4 项确定性 DOM 诊断**：`cards/motion.css` 升级阻尼曲线（`--p-ease-out`、`--prism-spring`、`--prism-snap`）、按压反馈 `scale(0.97)`、`@media (hover: hover)` 保护、浮层 `overscroll-behavior: contain` 与切主题单帧 `.p-no-transition` 锁。`diagnose` 新增四项可豁免诊断：`D-font-fallback`（栈感知中英探针 + `document.fonts` 错误检测，避免三平台 CJK 字体栈误报，major）、`D-placeholder-box`（拦截灰框占位，硬豁免虚线退避槽与 `aria-hidden="true"`，major）、`D-transition-all`（仅当 `transitionDuration > 0` 触发，minor）与 `D-overlay-overscroll`（实时页可滚浮层缺 `overscroll-behavior: contain`，minor）。
- **多模态 `palette --from` 与 `deconstruct --grid/--pick`**：`palette --from` 扩展支持 `.pptx`、`.html`/`.htm`、图片（`.png`/`.jpg`/`.jpeg`/`.webp`，纯 Pillow `< 15 ms` OKLab k-means）与 `http(s)://` 网址（Playwright 四重加固：代理透传、多语种 Cookie 横幅消噪 + 懒加载唤醒、Canvas/Video `drawn >= 15%` 截图采样回退、外部文本 `untrusted_source_data` 隔离）。`deconstruct` 新增 `--grid out.png`（洋红像素坐标网）、可重复 `--pick x,y`（3×3 均值取色）与紧凑 Taste DNA JSON（`palette_oklch`、字符加权 `type_scale`、`surface_tokens`、真假 `keyframes` 分离与 hover 差分）。

## 双模 OKLCH 色彩引擎（v4.4–v4.5）

`palette` 现在有两种入口，共用同一个求解器和同一套保证（对比度、明度阶、色盲区分度）：

- **新建模式：`palette --intent "<主题>"`**，用于 0→1 新作。按主题、读者动作和场景轴定种子色相，再解出 A/B/C 三套方案（详见下文）。
- **重制模式：`palette --from <deck.pptx|page.html|img|url>`**，用于已有成熟稿或参考图/网页。它提取来源的语义色相并保留每个颜色的业务含义，校准为通过 WCAG 验证的珠宝色，再搭出四层建筑式色彩系统：`ground` 底色 / `surface` 卡面 / `anchor-dark` 压舱色（页眉与结论带）/ `recessed` 退避槽（凹槽与次级泳道）。输出额外附 `source_palette`，以及 `--p-anchor-dark`、`--p-recessed` 两个变量；`--swatch` 把原稿色与 A/B/C 并排展示。`--from` 与 `--anchor` 互斥。

## Track E · 建筑式原位升维（v4.3–v4.4）

对 `.pptx` 运行 `diagnose` 时会返回 `baseline_triage`。平均每页原生形状 ≥ 18、没有整页位图且没有越界形状的原稿判为 `elevate_in_place`，其余判为 `rebuild`，两种结果都附实测理由。

`elevate_in_place` 进入 **Track E**：先把原稿渲染出来实看，再原位修改（`Presentation(src.pptx)` 或 DOM），锁定信息密度。

- **保留：** 空间拓扑、泳道流向、模块密度，以及每个语义色的业务含义。
- **彻底升级：** 画布层次、页眉导览、珠宝级色板、微图表与组件精致度。
- **两头都禁：** 既不能拆毁骨架，也不能只换字体敷衍刷漆。

## 物理与多状态审计（v4.2–v4.3）

`diagnose` 和 `verify` 会把 `--query` 追加到 HTML 路径已有的查询参数后。下面的命令会检查网格视图的第二个标签页。可选的币种映射只在网页标题和主标题合计指向一个已配置地区时生效。

```sh
python3 skill/scripts/prism.py diagnose 'out.html?view=grid' --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
```

- 长页滚到中段时，`B-sticky-seam` 会报告相邻吸顶栏或固定栏之间 1–16 px 的缝隙，并给出两个元素、坐标和滚动位置。检查后回到页首操作控件。Track R 在 `diagnose` 后必须实看同一页面状态的首屏和中段两张视口截图。
- `B-geometry` 根据各层滚动容器裁剪后的可见文字检测碰撞。`B-liveness` 跳过明确禁用的控件。
- PPTX 的 `B-contrast` 按 Z 序取底：透明文本框对照它下方已绘制的内容测对比度，而不是幻灯片背景。
- `D-carditis` 只统计卡片尺寸的描边容器（宽 ≥ 页宽 13%、高 ≥ 页高 12%）。线条、连接线、箭头、自由曲线和小徽标不再抬高 `boxed_per_view`。
- 三项可豁免的 minor 诊断分别检查面板下方还有内容却缺渐隐提示（`D-scroll-clip`）、顶部 160 px 的控件出现超过三组高彩度色相（`D-chrome-chroma`）、相邻数字重复或币种与标题地区不符（`D-copy-hygiene`）。卡片混用超过三档正圆角也会触发 `R-nested-card`。

## v4.1 的动态多色系

`prism.py palette` 每次按题目现算三套色系，不复用固定模板：**A** 浅底互补对撞（默认推荐），**B** 带主色相的纸底，用一对邻近色加一枚对比宝石色，**C** 深墨舞台（打印与投影改为脆白底）。它根据主题、读者动作和场景轴自动选色数：2 色按 70:30，3 色按 60:25:15，4 色等分并给每色配 ● ▲ ■ ◆ 形状标记。纯标准库的 OKLCH 求解器保证正文 ≥ 10.5:1、注释 ≥ 4.8:1，每个通道色对底色与卡片 ≥ 4.5:1。2–3 色时明度差 ≥ 0.06。模拟红色盲与绿色盲并裁剪、量化为显示器实际呈现的 8-bit sRGB 后，任意两色的 OKLab 色差仍 ≥ 0.06。没给品牌锚色时，它避开默认紫靛区间，并排开账本最近 3 条用过的色相。`--swatch` 生成离线 A/B/C 并排预览页。每套方案都附 `--p-*` CSS 变量（角色色、tint、`-fill-ink` 与 `--p-focal`），色卡图表也只通过变量上色，所以 `recolor B` 只换变量，不用重建。brief 写 `palette_k` 后，`D-hue-noise` 阈值放宽为 `max(3, k+2)`。

v4.1 还有两项改动。`B-hidden-at-rest` 现在也拦首屏 `h1`–`h3` 及 `main`/`article`/`section` 段落静止时不透明度低于 0.85 的情况；首屏指与完整视口有交集，屏外轮播项不算。盲审提示对 Read / Operate 完整报告按“结论 → 机制 → 证据 → 影响 → 边界”五环读者测试给 `narrative` 打分，封面与单张宣传页不机械套用，同时标出 `100vh` 撑出的空白和跨页断开的图。

技能指南控制在 12 KiB 内，涵盖分诊、构建与审阅。小改可以跳过大部分步骤。[技能指南](skill/SKILL.md)

| 节点 | 做什么 | 对应命令 |
|---|---|---|
| **0 · 分诊** | 五条轨道：**S** 外科微调（精修动词 `bolder` · `quieter` · `distill` · `recast` · `recolor` · `adapt`）、**M** 标准构建、**X** 用户要求时才出 3 个方向同屏比选、**R** 只读审片、**E** 建筑式原位升维（`diagnose` 返回 `baseline_triage: elevate_in_place` 时进入；`rebuild` 转 M）。能力探测自动选生图来源。 | `env`、`pref`、`compare`、`diagnose`、`palette --from` |
| **1 · 盘点** | 门控双通道改写：对内写专业 brief，对用户只说人话。`palette --swatch` 出 A/B/C 三套色系（0→1 用 `--intent`，Track E 用 `--from`）。只有同时满足四个条件才发 1 张零黑话选择卡并标 `[推荐: 1A]`：0→1 新作、无品牌参考、用户没说“直接做”、宿主能等回复；否则 0 提问。开头 4 行设计契约和表面模式（`Persuade` · `Operate` · `Read` · `Experience`）决定审美野心尺度。 | `palette` |
| **2 · 骨架先行** | 先从材料起原创骨架，再按需做 `< 2 KiB` 因果检索（可以 0 透镜）。最近 3 次 HTML 交付落在同一底色家族时，本地指纹账本让检索多返回 1 行 `avoid_recent`。 | `lookup`、`ledger` |
| **3 · 构建** | 原生 PPTX 对象且每个文字 run 声明中西文字体；HTML 用真控件；颜色绑定 `--p-*`；正文答全读者 5 问；禁 `100vh` 撑空白；按证据需要选图。 | — |
| **4 · 机械安检** | 8 项不可豁免的硬边界（`B-*`）、9 项可豁免的 AI 味反射检查（`R-*`）及场景诊断（`D-*`）。豁免 `R-*` 须写至少 24 字符的具体理由。 | `diagnose`、`verify` |
| **5 · 独立盲审** | 接触表带 480px 三秒缩略图与 A1–H6 网格，换牌测试，必填 `preserve` 保留锁，四态裁决 `ship` · `fix` · `rebuild` · `recapture`。 | `inspect` |
| **6 · 结果先行交付** | 首行给可打开的结果，接着如实写 How it went 与未知边界，末尾最多 3 条“接下来可以做”（如 `recolor B`），第 1 条标 `[推荐]`。 | `pref add`、`ledger add` |

硬边界：`B-facts`、`B-contrast`（PPTX 按 Z 序取底）、`B-geometry`（含文字遮挡与滚动容器裁剪）、`B-liveness`、`B-viewport`、`B-assets`、`B-hidden-at-rest`、`B-sticky-seam`。
反射检查（HTML）：`R-eyebrow`、`R-template-punct`、`R-accent-word`、`R-nonseq-num`、`R-nested-card`、`R-crowded-head`、`R-mono-costume`、`R-claude-default`、`R-sibling-clone`。

## 谁适合用 Prism？

装好后直接把口令说给你的 AI 智能体。下表的提升数字均来自下方案例的实测审计，不是预估。

| 人群 | 直接可用的口令 | 不用 Prism 会出什么问题 | 实测提升 |
|---|---|---|---|
| **咨询顾问与分析师** | `用 prism 把 q3-board.pptx 重排成高管级 deck，所有数字一个不能丢，保持原生可编辑，品牌用 keynote-signal。` | 灰字配灰底，对比度不到 4.5:1；整页罗列要点；截图直接糊成整页 | 对比度违规 **8 → 0**；原生对象 **26 → 50**；整页位图 0 张 |
| **创业者与独立开发者** | `用 prism 把这个融资落地页改成投资人能自己调参数的决策推演台，品牌用 obsidian-precision。` | 紫色渐变、emoji 功能卡；筛选按钮和 CTA 点了没反应 | 死控件组 **3/3 → 0/7**；高饱和紫色像素占比 **64.2% → 0%** |
| **多智能体搭建者** | `交付前用 prism verify 带 facts.json 检查产物，所有未通过的硬边界都修完再交。` | 整本设计规范塞进上下文；评审只会说“看着还行”，没有退出码 | 检索上下文 **< 2 KiB（对比约 288 KB）**；冷启动 **1.09 ms**；任一项不过就退出码 1 |
| **品牌团队** | `用 prism 加载我们的品牌 yaml，强调色只用来标状态并守住面积配额，最后报告 brand_accent_share。` | 品牌色要么完全缺席，要么铺满背景，什么都不突出 | 案例 1 品牌强调色占比 **0% → 2.29%**，在 keynote-signal 的 ≤ 10% 配额内 |

## 三个案例：改造前后对比

每组前后版本必须包含的事实完全相同（双方覆盖率都是 100%）。打开 [`docs/index.html`](docs/index.html) 可以拖动滑块对比。

### 案例 1 · SaaS 董事会季度汇报 → 原生 PPTX（`keynote-signal`）

四页灰色要点页重建为董事会叙事：一个核心数字、增长、单位经济、一项决策。[`before.pptx`](examples/case1-saas-board-ppt/before.pptx) · [`after-prism.pptx`](examples/case1-saas-board-ppt/after-prism.pptx)

<table>
  <tr><th width="50%">改造前 · 模板</th><th width="50%">改造后 · Prism</th></tr>
  <tr><td><img src="docs/assets/case1-before-1.png" alt="案例 1 改造前 第 1 页"></td><td><img src="docs/assets/case1-after-1.png" alt="案例 1 改造后 第 1 页"></td></tr>
  <tr><td><img src="docs/assets/case1-before-2.png" alt="案例 1 改造前 第 2 页"></td><td><img src="docs/assets/case1-after-2.png" alt="案例 1 改造后 第 2 页"></td></tr>
  <tr><td><img src="docs/assets/case1-before-3.png" alt="案例 1 改造前 第 3 页"></td><td><img src="docs/assets/case1-after-3.png" alt="案例 1 改造后 第 3 页"></td></tr>
  <tr><td><img src="docs/assets/case1-before-4.png" alt="案例 1 改造前 第 4 页"></td><td><img src="docs/assets/case1-after-4.png" alt="案例 1 改造后 第 4 页"></td></tr>
  <tr><td><code>all_passed: false</code> · 8 处对比度违规（最低 1.456:1）· 24 形状 / 1 表 / 1 图</td><td><code>all_passed: true</code> · 0 处对比度违规 · 48 形状 / 1 表 / 1 图 · 0 张整页位图</td></tr>
</table>

### 案例 2 · AI 公司 A 轮融资页 → 暗色决策推演台（`obsidian-precision`）

紫色渐变落地页（emoji 卡片、点不动的筛选按钮）重建为决策备忘录，带分阶段上线闸门和可用的 ROI 推演器。[`before.html`](examples/case2-ai-pitch-html/before.html) · [`after-prism.html`](examples/case2-ai-pitch-html/after-prism.html)

<table>
  <tr><th width="50%">改造前 · AI 紫</th><th width="50%">改造后 · Prism</th></tr>
  <tr><td><img src="docs/assets/case2-before.png" alt="案例 2 改造前"></td><td><img src="docs/assets/case2-after.png" alt="案例 2 改造后"></td></tr>
  <tr><td><code>all_passed: false</code> · 8 处对比度违规（最低 1.356:1）· 3 个控件组全是死的 · 高饱和像素 64.16%</td><td><code>all_passed: true</code> · 0 处对比度违规 · 7 个控件组 0 个失效 · 中性色像素 100%</td></tr>
</table>

### 案例 3 · 市场经济研报 → 研究机构级长文简报（`editorial-research`）

灰色文字墙重建为研究机构风格的长文：衬线大标题、关键指标条、分章导航和可交互图表。[`before.html`](examples/case3-market-report-html/before.html) · [`after-prism.html`](examples/case3-market-report-html/after-prism.html)

<table>
  <tr><th width="50%">改造前 · 文字墙</th><th width="50%">改造后 · Prism</th></tr>
  <tr><td><img src="docs/assets/case3-before.png" alt="案例 3 改造前"></td><td><img src="docs/assets/case3-after.png" alt="案例 3 改造后"></td></tr>
  <tr><td><code>all_passed: false</code> · 3 处对比度违规（最低 2.112:1）· 字阶比 1.50 · 0 个交互组</td><td><code>all_passed: true</code> · 0 处对比度违规 · 字阶比 4.67 · 3 个真交互控件组</td></tr>
</table>

### 实测量化对比账本

数据原样取自 `examples/case*/before-audit.json` 与 `after-audit.json`（由 `prism.py verify --facts facts.json --brand …` 生成）。

| 指标 | 案例1 前 | 案例1 后 | 案例2 前 | 案例2 后 | 案例3 前 | 案例3 后 |
|---|---:|---:|---:|---:|---:|---:|
| **`all_passed`** | false | **true** | false | **true** | false | **true** |
| 事实覆盖率（必含事实数） | 100% (9) | 100% (9) | 100% (9) | 100% (9) | 100% (11) | 100% (11) |
| 对比度违规（< 4.5:1） | 8 | **0** | 8 | **0** | 3 | **0** |
| 最差对比度 | 1.456 | — | 1.356 | — | 2.112 | — |
| 几何完整性 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 |
| 三视口适配 · 静态可见 | — | — | 通过 · 通过 | 通过 · 通过 | 通过 · 通过 | 通过 · 通过 |
| 原生形状 / 表格 / 图表 | 24 / 1 / 1 | 48 / 1 / 1 | — | — | — | — |
| 死控件组 / 控件组总数 | — | — | 3 / 3 | **0 / 7** | 0 / 0 | 0 / 3 |
| *遥测：* UI 强调色占比 | 0% | 2.29% | 64.16% | 0% | 0% | 0.01% |
| *遥测：* 中性色占比 | 100% | 97.71% | 35.84% | 100% | 100% | 99.99% |
| *遥测：* 字阶比 | 3.14 | 16.80 | 4.33 | 4.33 | 1.50 | 4.67 |
| *遥测：* 词数 | 228 | 351 | 125 | 473 | 415 | 524 |

`examples/` 中的公司和数字均为虚构，改造前文件是可复现的基线。背景面积采样会遮掉文字和 SVG，所以案例 2 的标题对强调色面积的贡献为 0%。首屏焦点诊断会另行采样可见前景，判断标题、指标或图形是否突出。

## 一键安装

```bash
git clone https://github.com/Frankreal95/prism.git prism && cd prism
./install.sh --all          # 一次装进 Claude Code、Codex、Antigravity、Cursor
python3 -m pip install python-pptx "Pillow>=10.1" PyYAML playwright jsonschema && python3 -m playwright install chromium
```

| 参数 | 安装位置 |
|---|---|
| `--claude` | `~/.claude/skills/prism` |
| `--codex` | `~/.codex/skills/prism` |
| `--antigravity` | `~/.gemini/antigravity/skills/prism` |
| `--cursor` | `~/.cursor/skills/prism` |
| `--all` | 以上全部 |

默认以软链接指向你本地的仓库；加 `--copy` 改为复制，`--force` 覆盖已有安装，`--dry-run` 只预览不改动。装好后，对智能体说一句“用 prism”就能用。

## 命令行参考

```bash
python3 skill/scripts/prism.py extract-ir  deck.pptx --out ir.json        # 锁定标题、指标与事实元组（.pptx/.html/.md/.txt）
python3 skill/scripts/prism.py lookup      --surface ppt --intent "kpi trend" --brand keynote-signal   # 前 3 个透镜，< 2 KiB JSON
python3 skill/scripts/prism.py deconstruct ref.png --grid grid.png --pick 120,80   # Taste DNA、洋红刻度网与 3x3 取色（.pptx/.html/图/URL）
python3 skill/scripts/prism.py verify      out.pptx --facts facts.json --brand keynote-signal          # 硬闸门，不过则退出码 1
python3 skill/scripts/prism.py lookup      --surface ppt --axes "audience=exec,task=decide,medium=projector"   # 场景因果模式，恒 < 2048 B
python3 skill/scripts/prism.py lookup      --explain focal-isolation                                   # 单条完整因果或工艺记录
python3 skill/scripts/prism.py lookup      --surface ppt --brief brief.json --track elevate_in_place --intent "balance change"
python3 skill/scripts/prism.py diagnose    out.pptx --brief brief.json --out diagnosis.json            # 一次测量同时完成硬检查与场景诊断
python3 skill/scripts/prism.py palette     --brief brief.json --swatch swatch.html [--k auto|2|3|4] [--anchor "#0F766E"]   # A/B/C 色系
python3 skill/scripts/prism.py palette     --from <deck.pptx|page.html|ref.png|https://...> --swatch swatch.html   # 提取来源/参考色重制
python3 skill/scripts/prism.py env                                         # 依赖、宿主、生图路由
python3 skill/scripts/prism.py pref        set image_provider local-image  # host | local-image | licensed | unset
python3 skill/scripts/prism.py ledger      add out.html --project q3 --mode Persuade                    # 记录本地视觉指纹
python3 skill/scripts/prism.py compare     a.html b.html c.html            # 方向之间查换皮与撞脸
python3 skill/scripts/prism.py inspect     out.html --brief brief.json --out-dir inspect_out          # 接触表 + 审阅提示
python3 skill/scripts/prism.py inspect     --scores inspect_out/scores.json                          # 校验评分并给出裁决
```

PPTX 与打印分页审阅使用本地 LibreOffice 和 Poppler，`soffice` 与 `pdftoppm` 需在 PATH 中。

| 命令 | 输入 | 输出 |
|---|---|---|
| `extract-ir` | `.pptx`、`.html`、`.md`、`.txt` | 标题、要点、指标词元、事实元组 |
| `lookup` | `--surface ppt\|html`、`--intent`、`--flags`、`--brand` | 前 3 个透镜 + 品牌规则，紧凑 JSON |
| `deconstruct` | `.pptx`、`.html`、图片（`.png`/`.jpg`/`.webp`）、`http(s)` 网址或设计系统目录；可选 `--grid OUT.png`、`--pick X,Y` | 色彩占比、字体、留白、容器数、Taste DNA JSON（`palette_oklch`、`type_scale`、`surface_tokens`、`keyframes`、`hover_diffs`），可选洋红坐标网与 3×3 像素取色 |
| `verify` | `.pptx` 或 `.html`、`--facts`、`--brand`、`--medium`、HTML 的 `--query` | 硬边界与遥测。打印 HTML 可指定 `--medium print`。 |
| `lookup --axes` 或 `--brief` | 场景轴及可选的 `--track fresh\|elevate_in_place`、意图、标志与品牌，brief 可声明透镜前提的正面证据 | 最多展开 3 条机制，返回 0–2 张透镜、最多 6 条 `craft_directives`、品牌摘要和全部适用裁定。UTF-8 含换行小于 2048 字节。 |
| `lookup --explain` | 机制 id、工艺 id、`R1`–`R6`、`D-*`、`R-*`、`hard:<检查名>`、透镜卡 id 或 `brand:<名>` | 单条完整记录（透镜卡含 `skeleton`，工艺词条含 `observable_gate`） |
| `diagnose` | `.pptx` 或 `.html`、`--brief`、`--axes`、`--facts`、`--assets`、`--brand`、`--viewports WxH[,WxH…]`、`--query`、`--locale-currency`、可重复的 `--waive ID:理由` | 返回所有硬失败、未豁免的发现（含 `D-font-fallback`、`D-placeholder-box`、`D-transition-all`、`D-overlay-overscroll`）和豁免理由。硬检查失败时退出码为 1，豁免 `R-*` 须写至少 24 字符的具体理由。 |
| `inspect` | `.html` 或 `.pptx`、`--brief`、`--out-dir`，或 `--scores FILE` | 离线渲染接触表（含 480px 三秒缩略图）、每页空白率与字数、审阅提示与评分 schema。评分须带页码格子证据、`preserve` 与 `disposition`；最多两轮；只有盲审 `ship` 且 ≥ 42/50 才得 `independent_pass`。 |
| `env` | — | 依赖（Python 包、Chromium、LibreOffice、Poppler、Node）、识别到的宿主、生图技能、`image_route`、水印提醒。 |
| `pref` | `list [--scope]`、`set KEY VALUE`、`unset KEY`、`add TEXT --scope S [--evidence]` | 设置存 `~/.prism/preferences.json`，带范围的偏好存 `~/.prism/preferences.jsonl`。 |
| `ledger` | `add FILE.html [--project] [--mode]`、`list [--last 8]`、`check FILE.html [--last 3]` | 指纹（底色家族、调色板、标题字体、32×20 边缘骨架）存 `~/.prism/ledger.jsonl`。 |
| `compare` | 两个或以上 `.html` | 两两给出 OKLab 色距与骨架相关系数，以及 `is_reskin` / `is_clone`。 |
| `palette` | `--brief`、`--axes`、`--intent`、`--k auto\|2\|3\|4`、`--count 1–3`、`--anchor #HEX`、`--from <pptx\|html\|img\|url>`、`--swatch FILE.html`、`--out` | A/B/C 方案：底色、卡片、正文、注释、细线、焦点色，每个色相的 hex/洗色/实底字色/对比度/OKLCH，`css_vars`，账本排斥说明与 `brief_hint.palette_k`。`--from`（与 `--anchor` 互斥）从 `.pptx`、`.html`、图片（Pillow OKLab k-means）或网址（加固 Playwright）提取语义色并重制，另给 `source_palette` 与压舱/退避层。 |

本机状态存放在 `~/.prism/`（可用 `PRISM_HOME` 改到技能目录之外），不进仓库。

Brief 包含 `reader`、`axes`、`evidence`、`facts`、`unknowns`。其中事实默认核对可见文字，指定 `"scope":"notes"` 可专查 PPT 备注。单独传完全未标作用域的旧 `--facts` 文件时，沿用案例审计的历史口径。[Brief 示例与工作流](skill/SKILL.md)

Prism 内置 `editorial-research`（研究机构白纸 + 钴蓝）、`institutional-equity`（暖象牙底 + 深海军蓝与铜色）、`obsidian-precision`（近黑底 + 单一天蓝强调）和 `keynote-signal`（炭黑 + 信号黄，面积 ≤ 10%）。自定义品牌按同一 schema 往 `skill/brands/` 放一个 YAML 文件即可。

**复现 KPI：** `lookup` 输出大小可以用 `python3 skill/scripts/prism.py lookup --surface ppt --intent "kpi trend" --brand keynote-signal | wc -c` 测（< 2048 字节）。约 335 KB 是 `skill/` 下除 `__pycache__` 以外全部文件的字节数（v4.5 为 335,729 字节）。1.09 ms 是 25 次全新进程中 `prism.lookup()` 首次调用（含目录与品牌 yaml 解析）的中位数，测于 v3.1，v4.0–v4.5 始终保持 `< 2 KiB`。测试数来自 `python3 -B -m pytest -q -p no:cacheprovider`（v4.5 为 336 passed）。

## 许可证

[MIT](LICENSE)
