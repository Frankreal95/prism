# 需要匿名比较时

常规创作可跳过。已经满意的原稿先保留。若要测增益，先固定问题、素材、制作资源、打磨机会、评席和成功条件，再生成匿名稿。已见原稿的修订另列。一个独立任务只算一次。多张截图和多席意见都不增加题数。

```sh
python3 -B skill/scripts/audition.py prepare run1 --original first.html --candidate second.html --a a1.png a2.png --b b1.png b2.png --seats 3 --task "哪一件更便于准确判断变化？"
python3 -B skill/scripts/audition.py tally run1 votes.json --checks checks.json
python3 -B skill/scripts/odds.py 12 9
```

输入为两份源件和相同数量、对应尺寸一致的实物截图。新目录只创建一次。各席只看自己的 seat-N 子目录，遵循其中给出的看图顺序。不能分享私有映射、源件或其他席的意见。图片重编码去元数据，仍须目检内容不暴露作者。脚本不派单。需实操或观看影片时另提供同等的本地匿名体验，并说明截图票的范围。

votes.json 是各席 ballot.json 填好后组成的数组。保留 case 和 seat。art、task、overall 分别填编号字符串、tie 或 none。proof 按两个编号分别记录图上独有细节，reason 记理由。未看清或认出系列需剔除，说明缺席。checks.json 由核验实物的人独立填写，格式如 `{"original":{"status":"pass","evidence":"回读单元格并复算"},"candidate":{"status":"unknown","evidence":"未实操"}}`，状态 pass、fail、unknown。未提供则待验。工具检查的是记录与文件一致性，证词真实性和实物判定仍需复核。

每项须超过预定席位的一半。缺票不补，双退重做。合格原稿在平局或无多数时优先。审美升级只有候选在美术与综合两项均过半，任务项候选胜或明确平手，且必要检查通过时才建议选用。美术落败、未获多数和缺失任务结论不会触发自动替换。建议只服务于这一类比较，不约束模型的创作选择。硬错稿不能直接入选。任何建议都不会写回原稿。经用户或独立复核推翻误报后，另存证据重算。不要把评委的喜好写入下次创作要求。

odds 参数为独立二选一总题数、胜题数。平局、双退、缺席另报。单侧 95% 精确下界仅在独立同分布的二元试验下有统计含义。偏好胜负比不等于美感质量倍数。小样本用于找问题。新模型可不用旧方法，以同题对照检验哪些帮助仍有用。
