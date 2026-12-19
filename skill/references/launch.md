# Launch · 分镜与舞台

> 仅在 **Track C** 明确触发时加载。`SKILL.md` 不重复本文件细节，普通网页、研报、交互仪器与 PPT 绝不默认套用本流程。

## 0. 适用与退出条件

### 正触发条件（满足任一即可）
1. 用户明确要求滚动叙事、产品发布官网、沉浸式产品揭示或逐幕拆解体验；
2. 用户明确选择并授权叙事式创作方向；
3. 项目已提供有效 `storyboard.json`，要求按其构建或复验。

### 负触发禁区（以下 9 项单独出现时绝不触发 Track C）
`task=persuade`、深色底、Hero 图、产品页、`position: sticky`、有 `animation`、长页、`tone=precise`、发布会 PPT。

> 禁止新增 `--medium launch`。`medium` 只表达输出媒介（`live`/`static`/`print`/`projector`/`social`），叙事是创作策略而非媒介。
> 典型分流：长报告/比较页/交互仪器 → **M**；既有官网只改局部动效 → **S**；既有滚动页面只做体检 → **R**。

## 1. 写出观看路径

开工前先用三句话定下项目独有的叙事路径（**严禁**照抄 VERA 五幕 ID 或强制暗场）：

- 首帧 3 秒内，观众必须认出什么？
- 哪一次核心变化，最能解释产品或主张的价值？
- 最后一幕停驻时，观众应该记住什么？

`acts` 支持 2–12 幕（推荐 3–6 幕），可以是浅色瓷器 3 幕、精密光学 4 幕或旗舰声学 5 幕。

## 2. 锁定舞台与分镜

使用独立 sidecar 契约 `storyboard.json`（schema：`schemas/storyboard.v1.schema.json`），不要把镜头、幕序与动效参数塞进 `brief.json`。

```bash
prism.py storyboard check storyboard.json \
  --assets assets.json \
  --lock storyboard.lock.json
```

硬检查（任一失败退出码 `2`，不写 lock）：`S-schema`、`S-stage`、`S-act-id`、`S-range`、`S-hero`、`S-asset-ref`、`S-ground-conflict`、`S-motion-fallback`、`S-transition`。  
软提示（仅记录于 `advisories`，退出码 `0`）：`S-short-act`、`S-repeat-enter`、`S-repeat-hero`、`S-act-count`、`S-no-continuity`、`S-repeat-transition`。

工作流锁锁定：`profile`、`driver`、`reduced_motion`、`stage`、`acts[].id/end/hero/enter/assets`、`transitions[].from/to/device/carrier/span`、`bookend` 与 `assets.json` 的 `pack_spec`（若存在）。不锁定 `acts[].intent` 措辞与 `assets[].src` 路径。需要修改叙事方向时，先审阅 diff，再重新执行 `storyboard check --lock`。

可在 `brief.json` 中仅添加轻量引用（加载优先级：`CLI --storyboard > brief.experience.storyboard > 无`）：

```json
{
  "experience": {
    "profile": "launch",
    "storyboard": "storyboard.json"
  }
}
```

## 3. 生成或选择同源资产

1. 先生成或确认一张主视觉基准图，锁定产品身份、材质、主光方向与舞台底色；
2. 再基于基准图派生其余镜头，每张图只改构图与镜头动作；
3. 核对 `pack_spec.ground` 与 `stage.ground` 一致（若 `forbidden_polarity_flips` 为真），并预留原生叠字安全区；
4. 所有生成图仍在 `assets.json` 中按 `B-assets` 要求登记图注或“示意”说明。

## 4. 构建原生页面

- 语义 HTML 先行，**原生滚动位置是唯一事实来源**，禁止劫持 `wheel` 或引入第二套虚拟滚动；
- 静态可阅读性优先：`prefers-reduced-motion: reduce` 与打印模式必须完整呈现全部核心信息；
- `enter` 只表达动作语义（如 `present` / `separate` / `trace` / `converge`），具体 CSS 与阻尼参数留给页面实现；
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

未提供 `--storyboard` 且 `brief.json` 无 `experience.storyboard` 时，`diagnose` 不新增 `story` 字段、不增加额外采样。启用分镜时先做静态校验与锁核对；契约非法或发生漂移时返回退出码 `2`（`contract_status: "invalid" | "contract_changed"`），通过后在结果中附带 `story` 摘要块。

## 7. 分镜盲审

除首屏外，按 `act_ids` 逐幕并对照 `transitions/*.png` 边界胶片条确认：主角是否清晰、相邻幕是否有真实叙事推进、光源与材质是否连续、文字是否压住主体或发生极性跳变。使用 `inspect` 记录观察、页格与 `preserve` 项；未通过时保留有效辨识度做法再返工。

## 8. 失败时降级

- 资产不足或身份漂移时，减少镜头数量与运动复杂度，优先保证单张高质量主视觉成立；
- `sticky` 或滚动叙事不可达时，恢复普通文档流纵向分段；
- 若分镜契约不再适合当前内容，主动更新 `storyboard.json` 并重新执行 `storyboard check --lock`，禁止静默绕过。
