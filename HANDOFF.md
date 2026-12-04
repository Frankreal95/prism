# Prism · 2026-12-04

Codex / 小CC 完成技能升级、三组对照案例及本地展示页。技能改动见 [SKILL.md](skill/SKILL.md#visual-gravity--五维像素自审)。已用 `rsync -a` 同步安装目录，前后核对了安装目录的私有品牌文件 的 SHA-256。未新增付费调用。

## 成品与核验

[打开本地展示页](../../brain/21991156-859d-4c38-a72e-23ba225a0c8b/scratch/prism_visual_100x/showcase.html)

产物目录为 `../../brain/21991156-859d-4c38-a72e-23ba225a0c8b/scratch/prism_visual_100x/`。其中 `metrics.json` 存六份 CLI 诊断，`astra_audit.json` 存制作者的五维评分，`verification.json` 存浏览器、原生图表和下载回读结果。展示页内嵌的四份 PPTX 与同目录的工作文件逐字节一致，方便从不直接提供 PPTX 的本机预览器下载。

- 指定的 pytest 在本机环境中 85 项通过。六份文件的四项硬边界共计 24/24 通过。
- 12 月 1 日闭门问询与 12 月 3 日公开听证分别标注。摄影示意使用原生矢量。留存曲线取自 KuaiRand 随机曝光日志，按两条视频的正播放记录分别计算累计观看时长达标率；样本选择、分子、分母和出处在案例的 `facts.json` 中。
- 新闻页另有单张 A4 打印稿。每份 PPTX 有四张 2400 × 1350 实际渲染图及 PDF。展示页逐项验证了十种对照视图、四个下载和本地证据链接。Git 无提交或推送。

## Gemini 像素审阅

Gemini 接手时只读以下 PNG。独立审阅结果待 Gemini 回执。以下路径均相对于上面的产物目录。

- 新闻页首屏及全页在 `case1_jensen/{baseline,prism}-{1440x900,full}.png`。
- 摄影讲义在 `case2_photo_ppt/{baseline,prism}-renders/slide-{1,2,3,4}.png`。
- 导演分镜在 `case3_video_ppt/{baseline,prism}-renders/slide-{1,2,3,4}.png`。

## 2026-12-04 · Prism v3.1 / Nuclear Edition

Codex 完成动态效果、跨平台 CJK 字体声明、资产出处与压图文字对比度检查。命令入口在 [prism.py](skill/scripts/prism.py)。本地 [像素审阅](skill/scripts/prism_review.py) 支持 HTML、打印分页和真实 PPTX，每维证据绑定页码与格子。自评和独立评分分别记录，最多两轮。技能目录已同步，安装处私有品牌文件前后 SHA-256 相同。既有文字预算格式已在读取层兼容。

[旗舰案例目录](../../brain/21991156-859d-4c38-a72e-23ba225a0c8b/scratch/prism_nuclear_demo/) 含交互报道、前后拖动对比、三种独立构图和审阅包。编辑采用有来源的单点市值纪录，八个时间节点分别链接原文。人物照片字节与 Commons 源记录一致。

- 106 项 pytest 全部通过。6 份 v1 输出逐字节一致，安装版本的 96,000 组场景查询最大为 2,047 B，包含末尾换行。
- 案例五项硬检查、十项事实全部通过，诊断发现与豁免均为零。两页接触表、提示及 schema 位于案例的 `inspect_out/`。
- 两个页面均经 18420 端口实测，HTTP 200，图片错误、浏览器错误及失败请求均为零。八个时间节点、拖动与键盘控制、来源换行、首屏底行像素及 A4 打印均有实测记录。复核结果在 `verification.json`。
- 新付费调用、Git 提交与推送均为零。独立审美裁定待 Gemini 查看三张平台 PNG 和接触表。
