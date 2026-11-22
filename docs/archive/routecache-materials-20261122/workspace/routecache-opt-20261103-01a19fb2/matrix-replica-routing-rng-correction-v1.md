# 多副本路线 RNG 事实补正

旧路线正文与JSON保留原字节，SHA分别为 ba4626ef80aee9b06a8f571fb38fbb10b29837bbcc031d2d0debcd0d39e9e219、2d4250036619f6dac70e5b4c0147065144fe2adccbc0f4e6aaaa1136a6bcb1ad。

我此前把源码中存在的 request-keyed RNG 分支用于当前运行，并称三副本同 seed 能保持每请求 N/J 不随路由改变，这个未经条件限定的结论不正确。本补正优先于该断言；原条件表与假设不是实测，也没有因此变成当前 seed 的重放。

已独立读取 C4、C8 两臂共四份 lifecycle.jsonl 的实际 Mock PROCESS_PREPARED argv：均使用 rng-seed=2026110101；均未传 deterministic-request-seed，也未传 seed。当前绑定的 Mock 源 main.go:1251 将 deterministic-request-seed 默认设为 false，:1321直接将 flag 值写入 Engine；:260–267 的 requestInt 在 false 分支调用共享 randInt。因此当前是 legacy shared RNG，而非 request-keyed 模式。

相同 legacy seed 只约束初始 PRNG 状态。缓存跳过生成、不同副本的请求归属、到达/执行先后以及只有超过排队门限才进行的 queue draw，都会改变消费顺序。因此不能保证同一个标签请求在 D/O 或不同路由上得到相同 N/J。所有真实比较仍须报告实际生成/缓存交付工作量、输出长度分布以及逐请求 TPOT 的真实分母。

固定 N、固定 J 或使用已观察长度向量的离线轨迹只能是条件投影，不能称为实际 legacy seed 的精确重放，也不能据其推导正式 P99或达标。只有未来确实启用且独立冻结 request-keyed 模式时，seed+purpose+messages 不含 nodeID 的源码性质才可支持相应逐请求不变性；本任务不切换该 flag、不改变 Mock 规则、不重压或改写旧成绩。

本补正仅收紧多副本收益假设的证据边界，不改变原 Goal、六档主线、v16候选、账本、保护或 C8 无效状态。附件 JSON 绑定四份实际 argv 所在原件与源文件 SHA，原文和所有旧输出保留。
