# C32/C64 原生前缀检查点

**Stock APC 不可行。96 和 112 两档保留 800-token 页的私有复制在地址模型上可行，原生安装与恢复阻塞，首字收益未测。** 冷开场逐请求核对得到每个活跃副本有 118 个正文前共同 token，C32 两端各 16 条、C64 两端各 32 条，其余两端空闲。两份 joint-MTP2 窗口 manifest 的 19011–19014 均为真实 Qwen、双草稿、32 槽、0.41，四端归档预算均为 17.92 GiB。800 和 FA2 的直接启动摘录来自 19011，另三端有相同配置及模型、未独立归档每端最终 kernel stride。FP32 recurrent 的 FA2 predicate 是 `{16,32,64}`，800 只可按 16 或 32 分片，归档没有实际所选值。96/112 都没有 stock 整页命中。调小 `--block-size` 仍会被混合页下限顶回，align 会用等长逻辑页配平。即使设想短页，112 也只能用 16，96 可用 16 或 32。私有复制保留 800，因此 112 即使用 32 也只需复制最后一个 kernel subpage 的 16 个有效 token。 开场证据（原始记录路径 `../../analysis/opening-prompt-prefix.json`） · 四端预算（原始记录路径 `../../analysis/joint-mtp2-kv41-ka-kv-capacity.json`） · 启动（原始记录路径 `../hybrid-prefix-startup.json`） · 平台对齐（原始记录路径 `../hybrid-prefix-native.json`） · predicate（原始记录路径 `../low-prefix-native-paths.json`）

| Native 环节 | 现有证据与阻塞 |
| --- | --- |
| Attention 私有地址 | 按各层自己的 group 取源和目标首个物理页 ID。令 kernel stride 为 `k`、页 ID 为 `b`、前缀位置为 `t`，则展开后的 subpage ID 应为 `b*(800/k)+t//k`，页内 token 为 `t%k`。在 block-major、每个 subpage 内 K/V 相邻的视图中，字节偏移为 `b*3,276,800 + (2*(t//k)+plane)*k*2048 + inner`，其中 NHD 的 `inner=(t%k)*2048+head*512`，HND 为 `(head*k+t%k)*512`。这两个布局由 CPU fixture 验证。实际复制应使用 runner 最终 K/V tensor 的 shape、stride、storage_offset 和映射，不从 namespace 或 GDN 页 ID 猜地址。归档有 FA2 writer 874、block table 58–65 和 runner 7074–7082 线索，缺展开/slot 映射实现及 7168 起 hybrid stride rewrite 与 FA2 读写实参的闭环。 |
| GDN 提取与恢复 | `gdn_attn.py:179–218,266–291,349–353,387–400` 先对表做 `mamba_get_block_table_tensor`，普通 prefill 读变换后第 0 列，混合批剥离 decode，`context_lens > 0` 才加载初始态。Qwen GDN 1363–1372 用该索引写 conv，1513–1532 同索引读、条件清零并写回 FP32 SSM。必须让一个真实 leader 的 forward **恰好停在 P**，全量 prefill 后的 conv/SSM 已覆盖 P。目标必须先拿到私有页，按目标恢复步实际索引安装两种状态，再提交 P 到 scheduler、worker、positions 和 metadata。归档缺该 helper 展开、align split 函数体、以及跨步迁移时的源/目标状态索引。单凭写者存在无法证明 stock 会停在 P 或能恢复。 |
| MTP2 与回滚 | 一层 MTP 重复 forward 两次。GDN spec 表取前三列，conv 用首列，SSM 用完整表并受 accepted count 约束。manager 1021–1033 对未确认草稿保守减去 reserve 后才回收旧状态，runner 1284–1333、4160 另有进度校正。P 时只能保存已提交的 prefill态，沿用后续原生 accepted/rollback 和私有 speculative 页。须验证 0/1/2 草稿接受、取消、抢占重入及页代际失效，且核对 MTP 首次 propose 是否需要被跳过的 target hidden states/移位 token 来建 draft KV。单层 KV 容量仅为字节估计，不能把同位置 target KV 当 draft KV。 |
| Stock API | 已知整页 APC 按整块计数，salt 只参与哈希，不能注入 P。可读的最近入口是原生 KV connector：scheduler 616–621 接收 external matched token，675–678 支持等待异步 load，761–771 可以分配目标页；runner 7341 注册 `copy_kv_blocks` host transfer。摘录没有证明 stock connector 能表达同端的不足一页 P、按层装入 conv/SSM、通过 align 校验且在第一次 suffix 元数据/forward 前提交。当前没有可签字的 stock API 路径。仅当该契约成立才值得接下一阶段，否则需要 job-local scheduler/worker 集成。 |

原生地址与索引（原始记录路径 `../low-prefix-native-paths.json`） · 运行路径（原始记录路径 `../hybrid-prefix-runtime-paths.json`） · 整块发布及 Mamba guard（原始记录路径 `../hybrid-prefix-scheduler.json`） · MTP 源摘录（原始记录路径 `../mtp-multistep-source.json`）

**复制预算。** TP=1、BF16 cache。16 个 target attention 层每层 `2×P×4×256×2` B，P=96/112 为 393,216 / 458,752 B。48 个 GDN 层每层按完整一行计，BF16 conv `(4−1+2)×10,240×2 = 102,400` B，FP32 SSM `48×128×128×4 = 3,145,728` B，合计 155,910,144 B 跨层，不复制 28,672 B/层 padding 或另外两页 speculative 状态。若原生证明只有 3 行 conv 有效且重置其它行安全，单个接收请求可减 1,966,080 B；当前仍按五行。右侧为若另需一层 MTP BF16 attention、且有 P 个有效位置时的估计上限，hidden-state 暂存未含。

| 接收请求数 | P=96 target / 含 MTP 上限（B） | P=112 target / 含 MTP 上限（B） |
| --- | ---: | ---: |
| 单个 | 162,201,600 / 162,594,816 | 163,250,176 / 163,708,928 |
| C32 每活跃端 15 | 2,433,024,000 / 2,438,922,240 | 2,448,752,640 / 2,455,633,920 |
| C32 四端合计 30 | 4,866,048,000 / 4,877,844,480 | 4,897,505,280 / 4,911,267,840 |
| C64 每活跃端 31 | 5,028,249,600 / 5,040,439,296 | 5,060,755,456 / 5,074,976,768 |
| C64 四端合计 62 | 10,056,499,200 / 10,080,878,592 | 10,121,510,912 / 10,149,953,536 |

表中每个量是独立复制的源逻辑读量，也是目标写量，故读写合计乘二。若以后四端均满 32 槽，满覆盖 124 个接收者的 target 写为 20,112,998,400 / 20,243,021,824 B，读写合计 40,225,996,800 / 40,486,043,648 B。即使融合广播把源的物理读取压到每端约一份，目标写量仍在，实际显存流量与耗时未知。直接复制复用正常私有页，原地 pin 源必须计入占用和 preemption 生命周期。若源要先继续执行，独立快照每端约 155 MiB 额外驻留及一次额外读写，未验证预算余量。维持四端 32 槽、800 页、原有权重/采样和全量 prompt usage。原生 KV 容量和 TTFT 净收益仍待验证。

**发布条件。** 只从同租户本轮自然到达的真实请求中取 leader。按可信租户、job、副本、模型/adapter、完整 tokenizer 结果和位置精确匹配，拒绝未知上下文/隔离证据；不改变 prompt 或 usage。GPU 完成事件先于就绪发布，消费端先完成复制再排 suffix。失败或无就绪项走原生全量 prefill，取消/抢占时检查代际并释放 pin。stock 的同调度步 guard 明确拒用当步生成的 GDN 缓存；本设计也不能给在首次发布前已编入同一次 forward 的请求计覆盖。开场到达早于首个客户端完成只能说明没有已完成前驱，不能推出 worker 何时有 P 检查点。只有省下的后缀入队前计算收益大于等待、复制与拆批成本才可能改善 TTFT。C32/C64 理论最高免重算 token 位分别为 2,880/3,360、5,952/6,944；没有据此计入已命中或收益。

**主聊天下一条原生读证。** 从已安装 `local-input/scheduler.py` 导出 SHA-256、293 起完整 `_mamba_block_aligned_split` 和 609–810 连续代码，先追 external match=96/112 在 800/align 下是否从分配、异步完成分支一路变成 suffix 前有效 `num_computed_tokens`。若被整页取整或拒绝，记录实际分支即关闭 stock 路线。若存活，再从相同安装包沿 runner 7341 所指 `distributed/kv_transfer/kv_connector/utils.py::copy_kv_blocks` 核查是否能在首次 suffix 前装入对齐后的 GDN 私有槽与 attention 切片。

CPU 复验用 `python -B engine-decode/low-prefix-checkpoint/check_layout.py`。它只验证假设布局的字节范围、尾部保留、私有页隔离与载荷计算。

主聊天已读取 D52 安装版调度器。对短于 800 token 的完整请求，`_mamba_block_aligned_split` 的最后整页边界为零，外部匹配长度 96 或 112 不会在此处被取整。同步与异步分支均保留 `num_computed_tokens`。GDN 在上下文长度大于零时按实际状态行读取已存状态，因此复制缺失会导致错误恢复。已安装的 `copy_kv_blocks` 只接受块 ID 和主机/设备方向，接口中没有前缀偏移或设备内部分片。常规 offloading 按整块匹配，simple CPU offload 也依赖池中已发布的块哈希。本次没有测得 96/112-token GDN 检查点发布、跨私有槽恢复数值一致性或首字收益。生产性能数字仍取完整模型配对。调度器及复制接口（原始记录路径 `../low-prefix-native-external.json`） · GDN 恢复（原始记录路径 `../low-prefix-native-suffix.json`） · 存储块粒度（原始记录路径 `../low-prefix-native-offload-granularity.json`）
