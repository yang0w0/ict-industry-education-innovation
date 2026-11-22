# 本轮入口与复核

[RESULT.md](RESULT.md)：race PASS、规则v2冻结、资源NO-GO、ABBA NOT_RUN。

- race复现方式、隔离child环境及原错误保留：[race/RACE-RESULT.md](race/RACE-RESULT.md)。
- 精确判定表与合成测试：[adjudication/RULES-v2.md](adjudication/RULES-v2.md)。
- 原始最终库存：`final-resource/stock-current.json`。16条根记录为14唯一根，别将alias重复计入字节。
- 运行工具适配规格：[runner/README.md](runner/README.md)。因NO-GO没有实现/调用launcher。
- 后处理规格：[analysis/README.md](analysis/README.md)。没有生成实际性能指标或假设收益。

只读重核并重建本轮封存索引：`python -B seal_results.py`。它不发压、不改原候选或账本；仅更新本轮汇总/索引。不要调用旧实验activate或把已存在快照当成未来准入。

资源扫描用retained AIPerf venv、PYTHONUTF8=1运行resource_preflight.py；如需复核必须将save输出导向新建目录，禁止覆盖本轮初始/最终快照。该脚本仅调用保留的inventory/check，不预留、不扣账、不启动服务；原预测/原13根均不改。无需通过新的扫描来改变本轮NO-GO。

本轮不推送、不部署、不替换B24、不追加任何性能臂。后续只读空间审查提示见NEXT-STEP-PROMPT.md。
