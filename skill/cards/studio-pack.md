# Studio Pack · 棚拍资产工艺卡

> 同组舞台图必须像**同一产品、同一影棚、同一次拍摄**的连续镜头。本卡配合 `assets.json` 的可选 `pack_spec` 使用，旧清单无需改写。

## 1. 六层一致性锚点

| 层次 | 必须锁定 | 对应字段 |
|---|---|---|
| 身份 | 轮廓、关键结构比例、分件边界 | `identity` + `reference_assets` |
| 材质 | 表面质感、粗糙度、配色分区 | `materials` |
| 光照 | 主光方向、光源面积感、相对色温与轮廓光 | `lighting`（方向提示，非物理反推） |
| 环境 | 舞台底色 `#RRGGBB`、黑位/白位与边缘纯净度 | `ground` + `edge_mode` |
| 构图 | 主体尺度、视轴、画布比例与文字安全区 | `camera` + `canvas` + `subject_box` + `safe_rect` |
| 媒介 | 无文字、无水印、无伪 UI，留给原生 HTML 叠字 | `constraints` |

每次派生镜头只允许修改 **`SHOT DELTA` 与构图**，不得让模型重写材质、光向或底色。

## 2. 先主图后派生顺序

1. 生成或取得一张**主视觉基准图**（hero）。
2. 人工确认产品身份、材质与光照方向成立。
3. 将基准图 ID 写入后续镜头的 `reference_assets`。
4. 用 `prism.py asset-prompt --assets assets.json --id <id>` 编译 7 段提示词，逐张派生拆解、特写或组合镜头。
5. 跑 `prism.py asset-prompt --assets assets.json --check-pack` 完成跨图底色、漂移与留白体检。
6. 体检通过后再接入页面，并在渲染截图中复核真实边缘融底。

## 3. 参考图 vs 纯文本降级边界

- 宿主或管线支持参考图时，优先传入 `reference_assets`。
- 若路由仅支持纯文本提示（如无参考图能力的 `local-image`），或基准图本身尚无 `reference_assets`，编译结果会显式标注：
  `identity_lock: "prompt_only"`、`identity_verification: "manual_required"`。
- **严禁宣称“相同 seed / 相同提示词”即可保证工业产品造型一致。** 纯文本出图必须经过人工结构核验；如身份漂移严重，应减少镜头数，优先保住单张高质量主视觉。

## 4. 归一化坐标与 `safe_rect` 留白规范

- `subject_box` 与 `safe_rect` 统一采用 `[x0, y0, x1, y1]`，以图片**左上角为原点**，全部归一化至 `[0, 1]`，且须满足 `x0 < x1`、`y0 < y1`。
- `subject_box` 是预期主体包围框（用于边缘采样时排除主体），不等同于真实像素分割。
- `safe_rect` 是预留给原生 HTML 标题/图注的负空间：`D-pack-safe-space` 在明度 `P95 - P05 > 0.18` **且**高梯度像素占比 `> 12%` 时给出 `minor` 构图提示。它不替代页面最终叠字的 `B-contrast` 硬门槛。

## 5. 边缘融底实操要点

- `solid`：生图时强调四周边缘接近纯色 `pack_spec.ground`，避免暗角骤变或亮边；体检取短边 `5%` 外围带，排除 `subject_box` 与高纹理小块后计算 OKLab 色差（`>0.035` `minor`，`>0.065` 且至少两条边明显偏离 `major`）。
- `transparent`：透明素材必须按目标 `ground` 做 **Alpha 合成**后再体检，禁止把透明像素的底层 RGB 误读为黑底。
- 有效背景样本不足时返回 `inconclusive`，不得当作通过。
- 页面上即使源图达标，CSS 滤镜、混合模式、二次压缩、`object-fit: contain` 或错误的容器底色仍会露出矩形接缝。需在真实渲染截图中沿边缘内外对比（连续 `>= 80 CSS px` 且色差 `> 0.035` 占比 `>= 60%` 报 `D-pack-seam`）。
- 所有生成图仍须遵守 `B-assets` 的“示意”图注或舞台溯源要求，不因填了 `pack_spec` 自动放行。
