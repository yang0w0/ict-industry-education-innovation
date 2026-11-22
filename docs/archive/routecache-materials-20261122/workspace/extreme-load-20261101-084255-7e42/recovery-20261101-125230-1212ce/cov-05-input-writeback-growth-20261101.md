# cov-05 O 目标输入与写回增长：离线推导

结论：在目标请求实际满足审计约定的单 user 消息、对应冻结源码运行且无其他写入的条件下，Evidence 为空，每个进入 profile 的任务恰对应 1 个 profile entry，而非长 Evidence 多 chunk。若进一步满足每个计划物理请求最多触发一次成功回源写回，累计 source/warm/formal 触发的 Put 尝试分别最多 4/68/1508；这些是明确条件下的计数上限，非实际写回成功数、独立 point 数或磁盘字节预测。目标未执行，这些条件需要运行时身份、实际输入和写入来源核验。

## 输入阶段：直接读取与离线静态计数

本分析对目标三个明文 trace 仅作 JSON 读取、哈希、计数，无解压和请求：

| 阶段 | 数量及标注 kind | phase 内计划 at_ms 首/末 | prompt UTF-8 总数 / 最大单条 | 各阶段唯一 prompt |
| --- | --- | --- | --- | --- |
| source | 4 novel | 0 / 3000 | 270 / 78 B | 4 |
| warmup | 32 novel + 32 semantic_rewrite | 0 / 5250 | 6940 / 165 B | 64 |
| formal | 1440 novel | 0 / 59958 | 97117 / 93 B | 1440 |

三阶段共 1508 条、逐字不同 1508 条，阶段两两 exact prompt 交集为零；字节总和 104,327 B。逐字不同不证明 semanticRecordKey 归一后的 ID 不重复，也不证明运行时均 MISS。每阶段 at_ms 独立归零，不能直接串接为墙钟时间；source、warmup 和 formal 的异步 profile 完成可能延迟至后续阶段或 drain。

三个 trace SHA-256 依次为 `892e6b75363b11cf36f5ac0bfb8380736b16c46f5b3e6f6e4b028acd1f3704f2`、`d5fbf9fcf6fdfcf5713a8dda0534474871ce6ff7b8b6489df666013c3e6e73de`、`0760c7ac7fda84ebc373118a5c7ab0d0594671d20859151d4a27b594a6a93caa`，均与 `main/finite-inputs/l1-cov-05/manifest.json` 一致。计划 formal 每条 at_ms 为精确有理时刻向下取整的结果，不等同实际到达。

## 由请求语义到 entry 的条件推导

- `tests/l3-acceptance/extreme_load_audit.py:177` 规定被审计请求的 `messages` 恰等于一个 user 消息，其 content 为 trace prompt。实际请求仍须独立审计，不能从计划自动推断。`semantic.go:2407` 将 tool/function 消息拼成 Evidence；因此按此合同 Evidence 为 `""`。
- `semantic.go:2342-2378` 中 `semanticEvidenceChunks("", ...)` 返回空，`semanticProfileEntries` 回退为一个空 Evidence，生成且仅生成 1 个 entry；这一结论不依赖 chunk token 大小。不要误将 user question 的字符数当作证据分块长度。若实际出现 tool/function 消息，推导立即失效，按实际 Evidence 的 rune 分块重新计算。
- `semantic.go:873-905` 对空响应、抑制、关闭及队列满可不接受任务；`semantic.go:1075-1111` profile 可能因 embedding 失败、取消或 Put 失败而不成功。单 worker 处理任务，`semantic.go:4023` 一次 Put 只提交一个 point。`server.go:2350-2381,2865-2880` 的流式结束分支在成功提取完整 payload 时调用一次 StoreSemantic，并在唯一静态 flush 调用后返回；非流式分支 `server.go:1483` 单独调用。
- 因此在单 user、每个目标物理请求最多一次成功写回触发、没有其他物理客户端或后台写入口、初始 collection 为空、未跨窗复用任务的全部前提下，计划阶段投入上限是 source 4、warmup 64、formal 1440，累计 4、68、1508 条 Put 尝试；在异步延迟和排队条件下，不应把“阶段投入”当作该阶段已经落库的数量。重试重新进入网关、额外初始化写入、重复任务或不满足单 user 合同均需重新计数。
- 点的身份在 `semantic.go:2303` 基于多 scope、归一化问题和 Evidence；同 ID 的重复写入可覆盖，不能从 1508 个独立 prompt 推出恰有 1508 个不同 point 或 version。response、时间和延迟顺序会影响审计版本数；成功数、实际队列接受数、去重、向量/值大小均待运行证据。

## 目标配置与字节范围

`cov-05-o-target-preview-v1.json` 是不可执行预览，SHA-256 `d49558e3cfd261ae3f55b9a4147864616864396dbab48b132a82ace0aebaefb2`，声明 collection 512 维、目标 1508 请求、seed 2026110101、Mock 输出 20–80 work units；它不是实际 runtime 配置或实际生成量。source/capture 的 6032 sources、12064 versions 是审计接受上限，不是数据库写入前的物理点数限额。单个原始 prompt 的 104,327 B 总量仅计 user 文本，不能推导 answer、512 维数值 JSON、Qdrant WAL/段、native/base64、日志或压缩后磁盘 allocated 字节。

参考窗 `batches/f1-l1-cap-03-r1-o/run/native-stack/business.yaml` 使用 chunk_tokens=2048、overlap=256、context_window=32768、profile_queue_capacity=1024、max_entries=10000；这是已有参考配置，最终目标有效配置与二进制仍需按 preview 绑定核实。队列 1024 是瞬时容量，不是整个 60s 能成功入队的总次数上限。单 worker 和超时不构成固定完成速率保证。

代码 `internal/cache/semantic.go` 当前 SHA-256 `31be8fd9b0d5e4fed0d68bbf021dd2a21097c8de78e2571a9b8a5f777141cb1b` 与目标 preview 选定源码一致，但这本身不能证明 gateway 可执行文件由该源码编译。preview 中资源 binary 的内容未在本轮重算；实际 plan、runtime 配置、网络身份及 C 审核均尚未建立。

本报告不认为条件 1508 条 point 尝试直接构成可用字节增长预测。需结合 B 的 scroll 和全阶段 allocated 模型、响应 payload/编码、索引及日志，并由 C 按原“保守预测、非严格上界”审查。本分析未启动服务、负载、测试或解压，未修改历史文件。
