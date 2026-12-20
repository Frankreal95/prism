# Launch · 分镜与舞台

> 仅在 **Track C** 明确触发时加载。

## 0. 适用与退出条件

用户明确要求滚动叙事、产品发布官网、沉浸揭示或逐幕拆解，选定叙事方向，或要求按有效 `storyboard.json` 构建或复验，均可触发。

以下任一项单独出现都不触发 Track C。
`task=persuade`、深色底、Hero 图、产品页、`position: sticky`、有 `animation`、长页、`tone=precise`、发布会 PPT。

`medium` 只表达媒介，禁增 `--medium launch`。长报告、比较页、交互仪器走 **M**，官网微调动效走 **S**，仅体检走 **R**。

## 1. 写出观看路径

用三句话定下观看路径。禁套 VERA 五幕 ID 或强制暗场。

- 首帧 3 秒内，观众必须认出什么？
- 哪一次核心变化，最能解释产品或主张的价值？
- 最后一幕停驻时，观众应该记住什么？

**自然文档流 + 局部 sticky 舞台**是 Track C 的正式架构。先排阅读顺序，再圈出需要连续镜头推演、拆解或锚点交接的段落。仅在这段（如中段声学拆解）挂载 `[data-prism-story]`，其 `acts` 共 2–12 幕（推荐 3–6 幕）。

遇到价值主张、需要停留细读的规格参数或独立交互探索区，必须停止导演，回归稳定的自然文档流。单屏只讲一件事。最大字号给用户体验与核心主张，产品型号退居次位。探索项按需展开，默认屏只呈现入口与当前选择。

跨章节允许明暗呼吸，如深暗影棚 → 浅色大字规格 → 深色定格。`forbidden_polarity_flips` 默认 `true`，`D-stage-polarity` 只约束单个连续局部舞台内部的相邻幕。

## 2. 锁定舞台与分镜

镜头、幕序与动效写入独立的 `storyboard.json`（见 `schemas/storyboard.v1.schema.json`）。

```bash
prism.py storyboard check storyboard.json \
  --assets assets.json \
  --lock storyboard.lock.json
```

硬检查（任一失败退出码 `2`，不写 lock）：`S-schema`、`S-stage`、`S-act-id`、`S-range`、`S-hero`、`S-asset-ref`、`S-ground-conflict`、`S-motion-fallback`、`S-transition`。  
软提示（仅记录于 `advisories`，退出码 `0`）：`S-short-act`、`S-repeat-enter`、`S-repeat-hero`、`S-act-count`、`S-no-continuity`、`S-repeat-transition`。

锁定 `profile`、`driver`、`reduced_motion`、`stage`、`acts[].id/end/hero/enter/assets`、`transitions[].from/to/device/carrier/span`、`bookend` 与可选的 `pack_spec`。不锁 `acts[].intent` 与 `assets[].src`。变更方向须审阅 diff 后重锁。

CLI `--storyboard` 优先于 `brief.json` 中的引用。

```json
{"experience":{"profile":"launch","storyboard":"storyboard.json"}}
```

## 3. 生成或选择同源资产

以基准图锁定产品身份、材质、主光方向与舞台底色。派生镜头只改构图与动作。禁翻转时 `pack_spec.ground` 与 `stage.ground` 须一致。预留叠字安全区，生成图按 `B-assets` 在 `assets.json` 登记图注或“示意”。

## 4. 构建原生页面

- 语义 HTML 先行。仅用原生滚动位置驱动局部时间线，禁止劫持 `wheel` 或引入虚拟滚动。
- `prefers-reduced-motion: reduce` 与打印须完整呈现核心信息。
- `enter` 只表达动作语义（如 `separate`），CSS 与阻尼由页面实现。
- `hero` 与 `assets` 分离：同一底图可服务多幕，主角可切换为原生 SVG 图解或关键数据。

## 5. 导演台本与跨幕转场

可选 `transitions[]`：每对相邻幕一条 `{from,to,device,carrier,span:[a,b],why?}`，`a < 边界 end < b`；`device` 开放填写，`cut` 必须写 `why`。可选 `bookend` 写开头锚点与收尾召回。每个幕边界先回答：**留下什么（carrier）、离开什么、进来什么**。禁止 `opacity = active ? 1 : 0` 开关式硬切，`diagnose` 会报 `D-hard-cut`（major）。

| 资产能力 | 可选转场 |
|---|---|
| 单张主图 | camera-push 推近 + 文字层交叠 |
| 三张匹配图 | 同轴同光匹配剪辑 + 短交叉淡化 |
| 分层图 | 拆解 / 重组，主体轮廓作 carrier |
| SVG 字标 | 字标缩放、描边、同轴交接 |

**示范范式（非强制模板）**：Logo 放大 → 同轴 `rotateY` 翻转交接 → 回到产品定格。

实现：`actTimeline(p, acts, transitions)` 返回每幕 `active/transitioning/inProgress/outProgress/v`；`v` 驱动透明度，`transitioning` 写 `data-transitioning`（`motion.css` 在转场窗内保持双幕可见）；仅 `active` 幕去掉 `inert`，交互所有者始终唯一。共享物体用 `carry(fromRect,toRect,t)` 插值。

## 6. 逐幕验证

```bash
prism.py diagnose out.html \
  --brief brief.json \
  --storyboard storyboard.json \
  --story-lock storyboard.lock.json \
  --assets assets.json \
  --out diagnosis.json
```

无分镜且未指定 `--scroll-scan` 时不增加分镜采样或 `story`。启用分镜须先校验契约与锁，非法或漂移返回 `2`（`invalid` 或 `contract_changed`），通过后附 `story` 摘要。

阅读与规格区禁止在跳转落点后立即淡出。实点导航，落定后下滚 120 px，原目标或正文隐藏、有效透明度低于 0.5 会报 `D-read-stability`（major）。将落点提前至稳定区，或把正文移回自然流。

## 7. 分镜盲审

看首屏，按 `act_ids` 逐幕对照 `transitions/*.png` 边界胶片条，核对主角、叙事推进、光源与材质连续性、文字遮挡及极性跳变。按[导演卡](../cards/jobs-director.md)执行三问一票否决，任一答“否”禁止 ship。用 `inspect` 记录观察、页格与 `preserve` 项，返工时保留有效的辨识度做法。

## 8. 失败时降级

- 资产不足或身份漂移时，减少镜头数量与运动复杂度，优先保证单张高质量主视觉成立；
- `sticky` 或滚动叙事不可达时，恢复普通文档流纵向分段；
- 若分镜契约不再适合当前内容，主动更新 `storyboard.json` 并重新执行 `storyboard check --lock`，禁止静默绕过。
