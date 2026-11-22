# 重构后一分钟回归短测

日期：2026-11-16。状态：PASS（仅本次固定真值 Mock 短测）。

AIPerf 0.13.0，64 并发，网关全开，发压窗口 60 秒；实际首末派发跨度 59.940 秒，最后响应于窗口后 2.269 秒排空。包含依赖启动、预热、客户端初始化、回收和审计的控制器总耗时 111.48 秒。

- 主测 2651 个请求，REPEAT 1325、NEW 1326；另有 4 条预热，不计入主测。
- HTTP/SSE 错误、取消、真值答案不符、错误复用、NEW 复用均为 0。
- 正确 L3 HIT 1136，MISS 1515；正确 HIT 占全部请求 42.85%，占 REPEAT 85.74%。
- 实际 wire 在途峰值 64，输入前缀完整，未循环样本；AIPerf 原始线记录与原生 TTFT/TPOT 核对无差异。

| 指标 | 结果 |
| --- | ---: |
| 平均 TPOT | 10.04 ms/Mock 输出单位 |
| TPOT P99 | 25.46 ms/Mock 输出单位 |
| TTFT P50 | 235.31 ms |
| TTFT P95 | 471.42 ms |
| TTFT P99 | 532.63 ms |
| 原生成功 RPS | 42.57 |
| 全请求正确 L3 命中率 | 42.85% |
| HTTP/SSE 错误率 | 0 / 2651 |

TPOT 包含 HIT 回放零值，按每请求首末非空正文间隔除以 127 后取全请求均值。输出为 128 个 Mock 工作单位、回源 16 个正文 SSE 事件；不等同真实 tokenizer 生成速度。

## 身份与负载

当前工作树以 `89594e77068d8f1a3480d8ffe5c8dc80a85b4e2b` 为基线，包含本次未提交的核心重构。实测网关 SHA256：`e9471451dc895b96d44fcb31c05340c69299ec335bee2e24ee86faf18aef8cf7`。编译前后及短测结束核对生产源码哈希一致，见 [冻结清单](manifest.json)。

使用 `long01/C64B` 相同配置及真值 fixture，哈希已核对；真实 GPU embedding/reranker，四个生成 Mock。两快节点基础 prefill 120 ms、TPOT 8 ms，两慢节点 260 ms、14 ms；queue-threshold 16、queue-slope 40 ms、max-queue-delay 1500 ms、max-inflight 200、prefix-cache-capacity 0、固定每请求输出 128，种子逐节点 20261114–20261117。其他后端实测参数和计数保存在 节点快照（原始记录路径 `runs/C64R/nodes-before.json`）。

本轮使用全新隔离缓存及结果目录，没有覆盖前次长测。Metadata epoch 峰值为 65，超过配置并发的累计统计边界为 0.0449 ms；原始 wire 在途峰值仍为 64，两种口径分别保留。

## 收尾与结论边界

9 个自有顶层进程全部退出，无强杀；四个 Mock 在途均归零，10 个试验端口已释放，运行锁已释放。见 [收尾回执](closed.json)。

本轮未发现功能性错误或错误复用。单个 60 秒窗口不能证明所有功能和长期稳定性，也没有同期重构前对照，不能据此证明性能完全无回退或再次宣称 40/30 达标。

完整结果（原始记录路径 `results.json`） · 逐请求审计（原始记录路径 `runs/C64R/requests-audited.json`） · [AIPerf 原生指标](runs/c64r/aiperf/profile-export-aiperf.json)
