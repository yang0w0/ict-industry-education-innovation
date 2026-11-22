仅已complete且语义启用、producer/manifest SHA/完整argv/PID/closure一致的窗口日志纳入。arm标签不限B，支持S。未闭合日志不读；非语义/待完成/验证失败均保留分母。

C32|t16_s16：4窗口，N=2804；slot驻留P55/P95/P99=45.894/115.239/222.671ms，mean=52.2557089871612ms。

C128|t16_s16：4窗口，N=4967；slot驻留P55/P95/P99=103.786/385.981/1459.505ms，mean=144.4294672840749ms。

包含整份provider日志与warmup。slot驻留含batch/调度，不是HTTP调用、纯CPU计算或网络耗时；取消提及不证明物理停止。system_clock-relative并非monotonic，负跨度/倒退invalid，未配对和重复均保留。不得用不同总体/时钟分位数相减补HTTP阶段；8/12/16或slots单窗仅作描述性筛选，不自动形成稳定收益或40/30验收。
