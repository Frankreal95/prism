# Prism 棱镜

Prism v6.1.0 是面向 Claude Code、Codex、Gemini 和 Cursor 的 AI 设计技能。

- **[Apple 级产品官网](skill/references/launch.md)** 随页面滚动逐层展示产品剖面，演示不同工作状态下的运作方式。
- **[原生可编辑的 PowerPoint 与 Keynote 演示文稿](examples/case1-saas-board-ppt/after-prism.pptx)** 以 PPTX 交付，文字、形状和图表都能继续编辑。
- **[机构级财务与股票研究报告](docs/assets/equity-deck-showcase.png)** 用财务明细表、估值区间图和敏感性分析呈现研究依据。
- **[交互式 H5 数据报告](examples/case2-ai-pitch-html/after-prism.html)** 让读者调整假设，实时查看每年能省多少钱、多久能回本。

[![v6.1.0](https://img.shields.io/badge/version-v6.1.0-171717.svg)](pyproject.toml)
[![回归测试](https://img.shields.io/badge/tests-pytest-171717.svg)](tests/)
[![MIT](https://img.shields.io/badge/license-MIT-171717.svg)](LICENSE)
[![Claude Code · Codex · Gemini · Cursor](https://img.shields.io/badge/agents-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20Gemini%20%C2%B7%20Cursor-171717.svg)](skill/SKILL.md)

[English](README.md) · [★ 在 GitHub 给 Prism 点 Star](https://github.com/Frankreal95/prism)

## 5 秒安装 · 三选一

1. **用 [skills.sh](https://skills.sh/docs) 安装**

   ```bash
   npx skills add Frankreal95/prism
   ```

2. **用 Git 安装**

   ```bash
   git clone https://github.com/Frankreal95/prism.git && bash prism/install.sh --all
   ```

3. **让 AI 安装**

   > 请从 GitHub 仓库 Frankreal95/prism 安装 Prism 设计技能。

## v6.1.0 的变化

按局改、参考复刻和原创分流。用 [doctor.py](skill/scripts/doctor.py) 自检随附文件，用[选稿工具](skill/references/folio.md)比较作品。八项硬边界继续生效，滚动叙事同时核对舞台和文档素材。

[审阅](skill/references/delivery.md)绑定交付目录、输入与渲染图。HTML 默认把审阅目录放到交付目录旁。复刻提供 `--reference`，局改提供 `--before`。旧评分须重新绑定并审阅。

`machine_status` 取 PASS、FAIL 或 UNAVAILABLE。v5 的 `all_passed` 仅表示未检出硬失败。缺事实清单、仅盘点 PPTX 对象时，相关检查记为未核实。加 `--require-complete` 可让 UNAVAILABLE 返回退出码 3。视觉、功能、导出和目标应用编辑性各自核验。

## 实物展示

### HTML 改造前后

![左侧是紫色渐变的 AI 融资页，右侧是 Prism 重做的暗色决策简报，凸显原始数据和待决事项。](docs/assets/hero-compare.png)

改造后保留原始事实，并加入可操作的 ROI 模拟器。[HTML 源文件](examples/case2-ai-pitch-html/after-prism.html) · [验证结果](examples/case2-ai-pitch-html/after-audit.json)

### 机构股票研究 PPTX

**四泳道甘特排期**、**SOTP 分部估值三线表**和**橄榄球场估值图**。源文件 **100% 为原生可编辑 OOXML**，**0 张栅格化幻灯片**，未嵌入任何截图。

[![两页机构股票研究幻灯片，分别为四泳道甘特排期、并列展示的 SOTP 三线表与橄榄球场估值图。](docs/assets/equity-deck-showcase.png)](docs/assets/equity-deck-showcase.png)

| 单次检索输出 | 冷检索中位数 | v4.9.2 发布回归 |
|:---|:---|:---|
| **< 2 KiB** JSON | **1.09 ms**（v3.1 基准） | **425 项测试通过** |

## v4.6–v4.9.2 有什么新变化

- **v4.9.2 · 色相保真与更深层几何检查。** 色板新增大面积填充与图形两档角色色，让品牌色在色块和图表中保留辨识度，正文仍守住可读对比度。检查现会捕捉初始与交互后的 SVG 文字碰撞，避免自定义选中类名误判死控件，在数字事实缺失时提示近似命中片段，并标出跨首屏倒序的步骤（`D-step-order`）。

- **v4.6 · 统一媒介契约。** `lookup`、`palette`、`diagnose`、`inspect`、`verify` 共用 `--medium`。Keynote 舞台用 `role="stage"` 登记无字底图，上叠原生遮罩和可编辑文字。
- **v4.7 · 交互配色。** `--p-action*` 及配套变量覆盖默认、悬停、按下、焦点、禁用。原 `swatch.html` 内可试五态与带色相的阴影。
- **v4.8 · 机构投研品牌。** `institutional-equity` 用暖象牙底、深海军蓝和铜色呈现密集研究表格、甘特图、估值图与敏感性指标。[品牌预设](skill/brands/institutional-equity.yaml)
- **v4.8 · Forge 上下游联动。** 上游分析以脚本复算关键数字，把事实、未知项与证伪条件写进 brief。下游对交互式 `Operate` HTML 执行 3-Proof Cap-3，实测焦点和实时播报，最多修复并复验三条已证实的缺陷。[技能流程](skill/SKILL.md)
- **v4.9.1 · [Best Guidance, Never a Cage](skill/references/art-direction.md)** 让读者三秒内认出题材，把至少 80% 的精力留给构图、排字、定制图解与交互手感。
- **v4.9.1 · HTML 检查** `B-contrast` 采样 CSS 渐变与背景图上文字下方的实际像素。`B-geometry` 允许用最低 −16 px 的负边距做视觉对齐，前提是元素未越界，文字无重叠、无遮挡。
- **v4.9 · 语义与状态检查。** `B-facts` 检出数值错配、正负号遗漏和比较符反转。`B-liveness` 先改变输入，再验证重置。键盘焦点环在页面和卡片底色上的对比度均达到 3:1 以上。

## 用 Prism 做第一个任务

> 用 Prism 把这份财报简报做成可编辑的 PowerPoint，使用 institutional-equity，保留每个数字和单位，交付前验证 PPTX。

做高管报告或仪表板时，把原材料和读者需要做的决定交给智能体。Prism 依据任务推导版式和 OKLCH 色板，并在交付前核验事实、布局、对比度与控件是否可用。[完整技能指南](skill/SKILL.md)

可查看[可编辑董事会汇报 PPTX](examples/case1-saas-board-ppt/after-prism.pptx)或[交互式市场报告](examples/case3-market-report-html/after-prism.html)。Clone 后用浏览器打开[案例展厅](docs/index.html)可拖动查看改造前后。

<details>
<summary>运行依赖、命令行与基准口径</summary>

运行依赖使用 Python 3.9 或更高版本。`npx` 安装需要 Node.js，预览幻灯片和打印稿需要 LibreOffice 与 Poppler。

```bash
python3 -m pip install python-pptx "Pillow>=10.1" PyYAML playwright jsonschema
python3 -m playwright install chromium
```

Git 安装默认把本地仓库软链接到指定智能体。将 `--all` 换成 `--claude`、`--codex`、`--antigravity` 或 `--cursor` 可只装一个。`--copy` 改为复制，`--dry-run` 可预览。使用 Gemini CLI 时，在 `npx skills` 中选择 `gemini-cli`。[安装脚本](install.sh)

以下命令在仓库根目录运行。

```bash
python3 skill/scripts/prism.py env
python3 skill/scripts/prism.py lookup --surface ppt --intent "kpi trend" --brand keynote-signal
python3 skill/scripts/prism.py palette --intent "portfolio review" --medium live --swatch swatch.html
python3 skill/scripts/prism.py palette --from existing.pptx --swatch remaster.html
python3 skill/scripts/prism.py diagnose out.pptx --brief brief.json --medium projector
python3 skill/scripts/prism.py verify out.pptx --facts facts.json --medium projector
python3 skill/scripts/prism.py inspect out.pptx --brief brief.json --out-dir inspection
```

在 `lookup` 命令后接 `| wc -c` 可测输出大小。1.09 ms 是 v3.1 在 25 个新进程中首次调用 `prism.lookup()` 的中位数，计入目录与品牌 YAML 解析。

v4.9.2 发布回归使用 `python3 -m pytest -q -k 'not test_privacy_guard_no_private_terms_emails_or_home_paths'`。隐私守卫单独扫描 Git 已跟踪文件。

</details>

<details>
<summary>版本历史（v4.1 – v4.5）</summary>

**工艺词表、微交互物理与多模态品味摄取（v4.5）**

- **场景路由精准工艺词表（`cards/craft-lexicon.yaml`）**：21 条可验证工艺指令，覆盖空间图底、光学排版、感知信号与触觉连续四大族。`lookup` 按媒介、场景轴与 `--track fresh|elevate_in_place` 在 `< 2 KiB` 预算内自动注入最多 6 条 `craft_directives`，且严格禁止将实时交互条款路由到 PPTX 或打印/静态/投影页面。
- **微交互物理 CSS 与 4 项确定性 DOM 诊断**：`cards/motion.css` 升级阻尼曲线（`--p-ease-out`、`--prism-spring`、`--prism-snap`）、按压反馈 `scale(0.97)`、`@media (hover: hover)` 保护、浮层 `overscroll-behavior: contain` 与切主题单帧 `.p-no-transition` 锁。`diagnose` 新增四项可豁免诊断：`D-font-fallback`（栈感知中英探针 + `document.fonts` 错误检测，避免三平台 CJK 字体栈误报，major）、`D-placeholder-box`（拦截灰框占位，硬豁免虚线退避槽与 `aria-hidden="true"`，major）、`D-transition-all`（仅当 `transitionDuration > 0` 触发，minor）与 `D-overlay-overscroll`（实时页可滚浮层缺 `overscroll-behavior: contain`，minor）。
- **多模态 `palette --from` 与 `deconstruct --grid/--pick`**：`palette --from` 扩展支持 `.pptx`、`.html`/`.htm`、图片（`.png`/`.jpg`/`.jpeg`/`.webp`，纯 Pillow `< 15 ms` OKLab k-means）与 `http(s)://` 网址（Playwright 四重加固：代理透传、多语种 Cookie 横幅消噪 + 懒加载唤醒、Canvas/Video `drawn >= 15%` 截图采样回退、外部文本 `untrusted_source_data` 隔离）。`deconstruct` 新增 `--grid out.png`（洋红像素坐标网）、可重复 `--pick x,y`（3×3 均值取色）与紧凑 Taste DNA JSON（`palette_oklch`、字符加权 `type_scale`、`surface_tokens`、真假 `keyframes` 分离与 hover 差分）。

**双模 OKLCH 色彩引擎（v4.4–v4.5）**

`palette` 现在有两种入口，共用同一个求解器和同一套保证（对比度、明度阶、色盲区分度）：

- **新建模式：`palette --intent "<主题>"`**，用于 0→1 新作。按主题、读者动作和场景轴定种子色相，再解出 A/B/C 三套方案（详见下文）。
- **重制模式：`palette --from <deck.pptx|page.html|img|url>`**，用于已有成熟稿或参考图/网页。它提取来源的语义色相并保留每个颜色的业务含义，校准为通过 WCAG 验证的珠宝色，再搭出四层建筑式色彩系统：`ground` 底色 / `surface` 卡面 / `anchor-dark` 压舱色（页眉与结论带）/ `recessed` 退避槽（凹槽与次级泳道）。输出额外附 `source_palette`，以及 `--p-anchor-dark`、`--p-recessed` 两个变量；`--swatch` 把原稿色与 A/B/C 并排展示。`--from` 与 `--anchor` 互斥。

**Track E · 建筑式原位升维（v4.3–v4.4）**

对 `.pptx` 运行 `diagnose` 时会返回 `baseline_triage`。平均每页原生形状 ≥ 18、没有整页位图且没有越界形状的原稿判为 `elevate_in_place`，其余判为 `rebuild`，两种结果都附实测理由。

`elevate_in_place` 进入 **Track E**：先把原稿渲染出来实看，再原位修改（`Presentation(src.pptx)` 或 DOM），锁定信息密度。

- **保留：** 空间拓扑、泳道流向、模块密度，以及每个语义色的业务含义。
- **彻底升级：** 画布层次、页眉导览、珠宝级色板、微图表与组件精致度。
- **两头都禁：** 既不能拆毁骨架，也不能只换字体敷衍刷漆。

**物理与多状态审计（v4.2–v4.3）**

`diagnose` 和 `verify` 会把 `--query` 追加到 HTML 路径已有的查询参数后。下面的命令会检查网格视图的第二个标签页。可选的币种映射只在网页标题和主标题合计指向一个已配置地区时生效。

```sh
python3 skill/scripts/prism.py diagnose 'out.html?view=grid' --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
```

- 长页滚到中段时，`B-sticky-seam` 会报告相邻吸顶栏或固定栏之间大于 2 px 且不超过 16 px 的缝隙，并给出两个元素、坐标和滚动位置。检查后回到页首操作控件。Track R 在 `diagnose` 后必须实看同一页面状态的首屏和中段两张视口截图。
- `B-geometry` 根据各层滚动容器裁剪后的可见文字检测碰撞。`B-liveness` 逐个操作可用控件，先改值，再验证重置。
- `B-facts` 核对可见 SVG 文字、正负号和比较符。`fact_tuples` 和 `must_include` 按行或卡片核对，备注需显式声明 `scope: notes`。参见[跨媒介艺术指导](skill/references/art-direction.md)。
- PPTX 的 `B-contrast` 按 Z 序取底：透明文本框对照它下方已绘制的内容测对比度，而不是幻灯片背景。
- `D-carditis` 只统计卡片尺寸的描边容器（宽 ≥ 页宽 13%、高 ≥ 页高 12%）。线条、连接线、箭头、自由曲线和小徽标不再抬高 `boxed_per_view`。
- 三项可豁免的 minor 诊断分别检查面板下方还有内容却缺渐隐提示（`D-scroll-clip`）、顶部 160 px 的控件出现超过三组高彩度色相（`D-chrome-chroma`）、相邻数字重复或币种与标题地区不符（`D-copy-hygiene`）。卡片混用超过三档正圆角也会触发 `R-nested-card`。

**v4.1 的动态多色系**

`prism.py palette` 每次按题目现算三套色系，不复用固定模板：**A** 浅底互补对撞（默认推荐），**B** 带主色相的纸底，用一对邻近色加一枚对比宝石色，**C** 深墨舞台（打印与投影改为脆白底）。它根据主题、读者动作和场景轴自动选色数：2 色按 70:30，3 色按 60:25:15，4 色等分并给每色配 ● ▲ ■ ◆ 形状标记。纯标准库的 OKLCH 求解器保证正文 ≥ 10.5:1、注释 ≥ 4.8:1，每个通道色对底色与卡片 ≥ 4.5:1。2–3 色时明度差 ≥ 0.06。模拟红色盲与绿色盲并裁剪、量化为显示器实际呈现的 8-bit sRGB 后，任意两色的 OKLab 色差仍 ≥ 0.06。没给品牌锚色时，它避开默认紫靛区间，并排开账本最近 3 条用过的色相。`--swatch` 生成离线 A/B/C 并排预览页。每套方案都附 `--p-*` CSS 变量（角色色、tint、`-fill-ink` 与 `--p-focal`），色卡图表也只通过变量上色，所以 `recolor B` 只换变量，不用重建。brief 写 `palette_k` 后，`D-hue-noise` 阈值放宽为 `max(3, k+2)`。

v4.1 还有两项改动。`B-hidden-at-rest` 现在也拦首屏 `h1`–`h3` 及 `main`/`article`/`section` 段落静止时不透明度低于 0.85 的情况；首屏指与完整视口有交集，屏外轮播项不算。盲审提示对 Read / Operate 完整报告按“结论 → 机制 → 证据 → 影响 → 边界”五环读者测试给 `narrative` 打分，封面与单张宣传页不机械套用，同时标出 `100vh` 撑出的空白和跨页断开的图。

</details>

[MIT 许可证](LICENSE)
