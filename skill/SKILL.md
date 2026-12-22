---
name: prism
metadata:
  version: "6.1.0"
description: >-
  Anti-slop design for native editable PPTX (PowerPoint, Keynote), HTML dashboard, executive report, SVG poster, interactive instrument, kinetic motion. OKLCH palettes and WCAG checks.
  棱镜设计引擎。按材料与受众设计可编辑 PPT、交互 HTML、海报、交互仪器与动效，配色、像素体检、场景诊断与独立盲审。触发：升级 PPT 质感、框架级 HTML、bolder、quieter、distill、recast、recolor、adapt。
---

# Prism（棱镜）v6.1 · 设计与交付

先确定读者要看懂什么、完成什么，核对交付尺寸、应用、锁定内容、事实与资产。按用户目标选择方法，已有好稿先留可还原副本。只读意见、构思和取消请求不触发制作。

## Node 0 · 按意图分流

- **modify 局改**。冻结同状态改前图，列出可改区域和不变量。只动指定对象，复查周边重排与其他状态。
- **replicate 复刻**。冻结参考、尺寸、像素比、状态与授权素材。同尺寸叠图比主轮廓、网格、文字基线、光影与操作，注明替代与偏差。复刻和局改按保真审阅。
- **original 原创**。参考只作启发时从材料里找一个独有动作或证据。换掉题材仍通用时再想一个方向。网页、发布叙事、演示可分别选 web、launch、deck。混合任务按区域分流，守住局改范围。

| 轨道 | 用法 |
|---|---|
| **S 精修** | 局改保原设计系统，跳过开题与检索。bolder 增反差、quieter 收装饰、distill 减字、recast 换主角、recolor 换色、adapt 导出 |
| **M 标准** | 按需走 Node 1–6 |
| **X 比选** | 用同一真实片段比较不同观看或操作方式，按需用 compare 和[本地选稿](references/folio.md) |
| **R 只读** | 体检后实看同查询 HTML 首屏与中段截图，查吸顶、文字、面板下沿 |
| **E 原位升维** | elevate_in_place 先 Render-First 看 PNG，再就地改 Presentation(src.pptx) 或 DOM。保空间拓扑、泳道、密度与语义色，禁空白重建 |
| **C Launch** | 明确要求产品发布叙事或逐幕揭示，读[观看路径](references/launch.md)。仅连续舞台用分镜契约 |

下文 `prism.py` 指 `python3 "$PRISM/scripts/prism.py"`，PRISM 指技能目录。先按需用同目录 doctor.py 与 `prism.py env` 查能力、素材路由与水印。PRISM_HOME 默认为 `~/.prism`。

## Node 1 · 材料与方向

盘点数字、单位、分母、期间、出处、冲突与例外。`extract-ir <input> --out ir.json` 提取数字行，其余回原件核对。区分示意、未知和实证。用户未定方向时，可试最难的片段，不凑版本数。需要灵感才读[开题](references/start.md)、[案例](references/cases.md)或可选[场景](references/scenes.md)。

```bash
prism.py palette --brief brief.json --swatch swatch.html
prism.py palette --from <pptx|html|img|url> --swatch swatch.html
prism.py deconstruct input.png --grid grid.png --pick 20,40
prism.py adapt social out.html --out out.png --size 1080x1440
```

按品牌选 `--anchor`，核 2–4 色的对比度、灰度与色盲表现。live、static、print、projector、social 共用 `--medium`。

## Node 2 · 先定读者动作，再检索

复杂 0→1、buy-side 或 `Operate` 先用 Forge 脚本复算，分长期与近端赔率，将 `facts`、`unknowns`、Kill-Switches（`kill_switches`）锁进 `brief.json`。

按需用[导演卡](cards/jobs-director.md)比较创意与直接展示的得失。定量标题须有依据。高密简报、仪器、海报和动效可读[艺术指导](references/art-direction.md)。读者动作决定同屏依据与交互。

```bash
prism.py lookup --surface ppt --brief brief.json --track elevate_in_place
prism.py lookup --surface html --axes "task=decide,medium=live"
prism.py lookup --explain <id>
```

v4.5 的 `craft_directives` 按需采用，可零透镜。品牌见 `brands/*.yaml`，含 `editorial-research`、`institutional-equity`、`obsidian-precision`、`keynote-signal`。用 `compare` 核实原创方案是否仅换皮。

## Node 3 · 原生构建

- PPT 优先原生文本、表格、图表，逐 run 声明 Latin 与 East Asian 字体，讲稿进备注。Keynote 无字底图登记为 stage，上叠原生遮罩、标题和矢量引线。用 check_core.py 对照独立清单，目标应用逐页改、存、重开。
- HTML 用语义元素和真实输入输出。色绑 `--p-ground/surface/ink/muted/line/focal/c*`。大面用 -vivid，图形用 -graphic。点击控件用 `--p-action`、`--p-focus-ring`、`--p-disabled-*`，升层用 `--p-shadow-*`。打印去阴影。
- Read / Operate 保留结论、机制、证据、影响和未知，术语首现附白话释义。正文禁强撑整屏，图表避免跨页。首屏关键文字静止可读，减弱动态和打印有完整终态。
- 人物、现场证据用授权真图并署名。数量与因果用原生图表。产品佩戴/场景可用授权或生成图并注“示意”，禁可识别真人肖像背书/名人相似/占位框。详见[制作与核验](references/studio.md)。

## Node 4 · 交付前硬失败清零

**八项硬边界不可豁免。** 修后重跑，硬失败清零、major 修复或有据豁免才交付。未核实项单列，必要检查缺失不能宣称通过。

| 边界 | 核对内容 |
|---|---|
| `B-facts` | 清单在可见正文或指定 notes 命中，另核来源与口径 |
| `B-contrast` | 正文 4.5:1、大字 3:1，压图字测实际像素 |
| `B-geometry` | 无越界、遮挡或可见文字碰撞 |
| `B-liveness` | PPTX 核心对象可编辑，HTML 逐控件实操，先改值再重置 |
| `B-viewport` | 目标视口无横溢且居中 |
| `B-sticky-seam` | 非打印长页中段相邻吸顶栏缝隙 ≤2px |
| `B-assets` | 来源、署名、示意图注、叠字与分幕曝光，轮播未测项另验 |
| `B-hidden-at-rest` | 内容默认可见，首屏静止不透明度 ≥0.85 |

```bash
prism.py diagnose delivery/index.html --brief brief.json --assets assets.json --out diagnosis.json
prism.py diagnose out.html --query 'tab=2' --locale-currency 'BR:BRL/R$,MX:MXN'
prism.py verify out.pptx --facts facts.json
```

`machine_status` 仅指机器检查。未供事实清单、未实测编辑性记 UNAVAILABLE。文本匹配只查覆盖。视觉、功能和导出另验。`all_passed` 仅表示未发现硬失败。

诊断建议包括 D-font-fallback、D-placeholder-box、D-scroll-clip、D-chrome-chroma、D-copy-hygiene、D-transition-all、D-overlay-overscroll。用 `--waive ID:理由` 记录取舍，R-* 理由至少 24 字符且不复用。

交互 `Operate` HTML 在 `diagnose` 后跑 **Forge 3-Proof UI Audit Gate**。验 overlay tab-order、filter/close 后 focus return、`aria-live`。每条缺陷给 Contract + Runtime + Single Deterministic Correction，去重后每次最多修 3 条（Cap-3），用同探针复验。

## Node 5 · 审阅实物

```bash
prism.py inspect delivery/index.html --out-dir audit
prism.py inspect --scores audit/scores.json
```

HTML 交付目录独立，审阅目录放在外部。复刻加 `--mode replicate --reference ref.png`，局改加 `--mode modify --before old.png`。看原尺寸画面和联系表，按页格写证据、改法与 preserve。原创换牌测试须明确记录。评分绑定交付文件、输入与渲染，变化后重审。

ship 至少 42/50。明确独审通过才填 final_independent_pass，工具无法证明独立性。返工选 fix 或 rebuild，失真选 recapture。两轮未解交人工。详见[交付](references/delivery.md)与[匿名比较](references/review.md)。

## Node 6 · 交付与反馈

列出结果、安检、独审、未知与待办。已有文件默认另存。偏好与账本按授权使用 `pref`、`ledger`，不自动外发、发布或改变宿主配置。
