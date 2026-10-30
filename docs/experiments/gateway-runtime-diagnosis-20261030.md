# 网关运行时诊断：秒级"handler 前等待"的定位、对上一轮报告的更正与未决项

日期：2026-10-30。作者角色：工程执行代理。状态：**本轮完成定位与更正；根因未被完全确认；未做修复后正式对照；已交付并实测「Accept 返回前」观测层**。范围：仅 Mock，不接真实上游。

本轮前段不改 M0/M7/M11/M12/M13 的生产代码，新增文件全部在 `tests/tail-opt/`，文档改动在 `docs/experiments/` 与 `docs/interfaces/tests.md`。

本轮**后段**（第 3 点）补齐了上一轮缺的那层观测：M0 新增 `metrics.accept_timing`（缺省关闭）、M11 新增 `AcceptTiming` 与 `/debug/accept-timing`、M12 在该开关打开时显式建监听器并走 `srv.Serve`、M14 的 loadgen 协议升到 `loadgen_m14_v2`（新增客户端建连完成时刻列）。**这是观测层，不是修复**：开关关闭时默认路径逐位不变，打开时也只多计时、不改排队、调度、转发与超时。所有数字都从原始证据重算，脚本入口见第十二节。

**复核轮（本文件的后续修订，同日）**做了三件事：① 按当前被测工具链 Go 1.27 的 `net/http` 源码逐项核对观测层的计时语义，撤回三条错误结论、收紧两处过强推断（见 8.2、8.3）；② 核对"观测开关是否改变传输行为"，**发现并修复了两处此前未被识别的实际差异**（3 分钟 keepalive 覆盖、包装 `net.Conn` 丢失 `closeWriter`/`io.ReaderFrom`）；③ 把客户端时间戳与配对量改成准确名称，并在原始轨迹上按新口径重算（1857 配对 / 正 218 / 零 1625 / 负 14）。**根因与 50/30 目标仍未确认；本轮没有做任何性能修复。**

本文中的 `<artifacts-root>` 为项目外实验产物根目录占位符；复现时替换为本机绝对目录。原始大数据不随源码上传。

---

## 〇、结论摘要

1. **秒级等待被定位到一段具体窗口**：客户端把请求写完之后，到网关的 `Accept` 返回之前。客户端自身的连接获取／拨号／写请求在尾部样本上合计只有 **0.00–1.08 ms**（12 组范围；秒级异常 10 组为 **0.58–1.08 ms**）；网关 `Accept` 之后的全部路径（`accept→active`、`active→handler`）在尾部样本上都是 **0.00 ms**。因此这 4.7–14.6 秒既不在客户端，也不在 handler 里。
2. **最强的关联证据（本轮新增）**：12 组矩阵里**出现 TCP 传输失败的 10 组，恰好就是"尾部 100% 为连接首请求且 ingress 秒级"的 10 组**；没有传输失败的 2 组（`r1-140`、`r3-150`）的 ingress 尾部中位数分别只有 **0.00 ms** 与 **223.77 ms**。"连接被拒绝"与"连接在 accept 前排队数秒"高度相关，二者的 10/12 组完全对应。但**backlog 溢出本身没有被直接观测**（Windows 上内核 accept 队列深度不可读，见第 8.2 节），因此它仍是**待验证的机制**，不是已证实的结论。
3. **日志开销在「未复现」的运行里是次要项，但这不足以排除原异常的日志根因**：整条访问日志占网关 CPU **5.41%**，其中每请求约 32 kB 的逐候选选点证据**构造**只占 **0.77%**。**注意**：这份 profile 取自**本轮未复现异常**的运行（120 RPS、GOMAXPROCS=1、观测开启），因此它只能说明"在那次运行里日志不是主要开销"，**不能**用它排除原异常运行中的日志根因——原异常运行当时并未采集 profile。CPU profile 里当时最大的单项是 SSE 逐块写回（`WSASend` 占 40.73%）。
4. **没有认定"accept 循环被饿死"**。网关自己的 `ConnContext` 打点在 `Accept` **返回之后**才取，因此**尚未定位到内核 accept 队列**；本轮只能证明"等待发生在 `Accept` 返回之前"，不能把它进一步拆成"内核队列里排队"与"应用没被调度"这两者。**（本轮复核补充）** 按 Go 1.27 的 `net/http` 源码，`ConnContext` 是在 `Serve` 接收循环里**同步**调用的（`Accept` 返回 → `ConnContext` → `newConn`/`StateNew` → `go c.serve`），所以 `gateway_accept_to_connctx_ns` **不测量**连接 goroutine 的调度等待；该机制在当前打点下**未测**。
5. **本轮未能复现该异常**：在相同协议、相同二进制、相同轨迹、相同预热下，120 RPS 复现尝试 6 轮、160 RPS 2 轮，秒级前等待与传输失败**一次都没有出现**（过载型 503 复现了）。因此按任务书判据（"只有短预检支持修复有效，才执行正式对照"），**本轮没有修改生产实现，也没有执行修复后的正式对照**。
6. **（后段新增）缺失的观测层已交付并实测**：网关侧新增 `gateway_accept_wait_ns` / `gateway_accept_gap_ns` / `gateway_accept_to_connctx_ns` / `gateway_accept_return_to_active_ns` / `gateway_accept_return_unix_ns` 与只读端点 `GET /debug/accept-timing`；客户端（loadgen v2）新增 `connection_established_unix_ns`（**客户端 `Dial` 成功返回后的时间戳**）。两端按 `request_id` 配对得到的是「客户端 Dial 返回后取样时刻到服务端 Accept 返回取样时刻的**跨进程墙钟差**」，在一次 120 RPS／GOMAXPROCS=1 的实测中：**总配对 1857（连接级，不是 10000 个请求）、正差 218、零差 1625、负差 14**；有符号分位数（最近秩）P50 0.000 ms、P90 0.508 ms、P99 24.317 ms、最小 −11.792 ms、最大 192.980 ms、均值 1.311 ms。Accept 调用历时 P50 8.364 ms / P90 15.731 ms / P99 56.921 ms / 最大 871.438 ms；Accept 返回 → 首次 StateActive **P99 33.0 ms、最大 55.9 ms**。**口径纠正（本轮复核）**：① 该墙钟差只是**辅助代理量**，不是内核 accept 队列驻留时间的直接测量，也不是严格非负的时长（负差必须保留）；② `gateway_accept_to_connctx_ns` 是"Accept 返回 → 接收循环同步调用 ConnContext"的间隔，**不是**连接 goroutine 的调度等待代理量——本报告初版把它读成"连接 goroutine 被调度"是**错的**，据此得出的"连接 goroutine 拿不到 CPU 这一机制不成立"也**不成立**（那段窗口根本没被测量）；③ `gateway_accept_wait_ns` 大（最大 871 ms）只说明"这次 `Accept()` 调用耗时长"，不能据此断言"连接尚未到达"。
7. **（复核轮新增）观测开关曾改变传输行为，已修复**：① 包装层原先显式设置 3 分钟 TCP keepalive 周期——Go 1.27 的 `net/http` 早已没有 `tcpKeepAliveListener`，`net.Listen` 的默认 keepalive idle 实测为 **15 s**，旧包装器把它改成了 **180 s**；现已移除该显式设置，并加对照测试钉住。② 包装 `net.Conn` 丢失了 `net/http` 服务端实际依赖的两个可选接口：`closeWriter`（每次关闭连接都要发 FIN 半关闭，断言失败则退化为 RST）与 `io.ReaderFrom`（`(*response).ReadFrom` 的 splice/sendfile 路径）；现已转发。TLS 相关接口不转发（当前是明文 TCP 部署）。详见 8.3。
8. **（复核轮新增）复核后的验证结论**：`go test ./...`（全量 18 个包）与 `go build ./...` 通过；结构校验通过；`tests/tail-opt` 统计回归 44 项通过；端到端冒烟（开关关/开各一次）通过。`tests/run-all.ps1` **仍被本机签名策略拦截（未通过）**——已如实记录，未改策略、未绕过、未去下载标记；`go test ./...` 是独立命令，不受该拦截影响。详见第十一节与 8.5。

---

## 一、证据来源与核验

### 1.1 二进制与轨迹（哈希核对）

被测二进制与上一轮矩阵完全同一份字节（`<artifacts-root>/tail-stability-20261029\bin`）：

| 二进制 | SHA-256 | 字节 |
| --- | --- | ---: |
| gateway.exe | `ed99ba861bb665ff8fd37f2273c5c9dd5d553584a58b36a3705f1c0c1a56f62b` | 31 371 264 |
| mock.exe | `ae725904fe59fe59a2178d9b0fc0e5f6c54398859fcf81ac404cb9f53863247a` | 10 085 376 |
| loadgen.exe | `d88db1f000fe49aa9909879b02b7aec60365de114c21be221ea594af1814fcae` | 10 639 360 |

`go version -m`：`maas-smart-gateway v0.1.1-0.20261029093736-b7f6249cafdc+dirty`，`vcs.revision=b7f6249cafdcd0e33574ee632c292c918f4d6a3c`，`vcs.modified=true`。与 `tail-stability-matrix-20261029/protocol.json` 登记值逐项一致。

轨迹与预热（冻结源 `<artifacts-root>/tail-boundary-source-20261029`）：

| 文件 | SHA-256 | 与上一轮 protocol 登记 |
| --- | --- | --- |
| measured.jsonl | `07b74070a56f81ee7b138c6a607fd32e4b1d7c2d90e252f035edfda18a9877d8` | 一致 |
| warm.jsonl | `b2968ebfb01d8b58cacdc933414d914343a6c16063e8d0256b564fb3a411b922` | 一致 |
| trace-120.jsonl（复用） | `576174381f7b566f8559376d66029d248708a1de5a691df818398c63a079fa90` | 一致 |

本轮所有复现尝试**原地复用** `tail-stability-matrix-20261029/trace-{120,160}.jsonl`，不重新生成、不复制（135 MB/档的重复轨迹因此没有产生）。

### 1.2 复现尝试与原矩阵的逐项一致性核验

这是"没复现"这个事实能站得住的前提：逐项比对后，两者在**所有影响行为的输入**上完全一致。

| 核对项 | 原矩阵（2026-10-29） | 本轮复现尝试 | 结论 |
| --- | --- | --- | --- |
| 网关配置语义哈希 | `c2338cdb8cb21ab4db4f91fdce79af06dc4ab0540303ebeceef260b1b7a341f1` | 同一哈希 | 一致 |
| 客户端协议清单（`requests.csv.manifest.json` 全字段） | — | 仅 `base_url` 端口、`run_id`、`trace_timeout_ns`（173 s vs 115 s）三项不同 | 一致 |
| 预热摘要 | 56 请求 / 60 s / 0 失败 / 并发 64 | 56 请求 / 60 s / 0 失败 / 并发 64 | 一致 |
| Mock 启动参数 | `frozen.mock_cmd`（438/876 ms、tpot 9.5 ms、512 inflight、queue 16/4 ms/400 ms、weak 曲线） | 同一函数 | 一致 |
| Mock 有效参数（`/admin/status` 采样） | node-1..4 的 `max_inflight=512`、`queue_threshold=16`、`tpot_batch_profile=weak`、`tpot_duration_ns=9500000` | 同上 | 一致 |
| 客户端并发 / 拨号并发 / 连接预热 / 截止 | 4096 / 128 / 0 / 30 s | 4096 / 128 / 0 / 30 s | 一致 |
| 网关 / 客户端 GOMAXPROCS | 1 / 1 | 1 / 1 | 一致 |
| 每节点在途曲线（Mock 自报） | 4 节点 inflight 峰值均达 512，`waiting` 峰值 43–56 | 同量级（`waiting` 峰值 29–56） | 一致 |
| 网关侧指标（`/metrics`） | `backend_rejected_total`（已达并发上限）合计 12 743 | 合计 12 813 | 同量级 |

### 1.3 工具入口（本轮新增，均在 `tests/tail-opt/`）

| 脚本 | 作用 |
| --- | --- |
| `diagnose_gateway_runtime.py` | 从原始客户端 CSV + 网关访问日志重算：请求账、传输失败分类、尾部定义、客户端单调时钟窗口分解、网关侧窗口、首请求占比、503 复检账 |
| `run_gateway_diagnosis.py` | 复现/诊断运行器：原地复用冻结轨迹、按需注入管理密钥（`/debug/pprof/*` 需要）、可选 pprof 采集、可选就地精简日志 |
| `compact_for_report.py` | 把网关访问日志就地精简成"逐请求必要字段"，并记录每请求原始日志字节数（用字节数回答"日志体量"，不用保留正文） |
| `test_gateway_runtime_diagnosis.py` | 13 项统计回归：分位数语义、缺测与零值分离、传输失败分类、尾部定义、客户端窗口可加性 |

后段为观测层新增的能力（同一文件内）：`run_gateway_diagnosis.py` 增加 `--enable-accept-timing` / `--accept-timing-capacity` / `--accept-timing-backlog-ms`，并在每轮结束时抓取 `GET /debug/accept-timing` 存档；`compact_for_report.py` 的保留字段里加上 5 个 Accept 侧字段，因此精简后的日志仍能复算连接侧窗口。

---

## 二、对 2026-10-29 报告的六条更正

原报告 `docs/experiments/tail-stability-20261029.md` 的历史结果与结论保留；本节只更正口径，并在原报告末尾追加了指向本文件的说明。

### 更正 1：`ingress_ms` 不是"请求发出后到 handler"，也不是"accept 排队"

- **原表述**：把 `ingress_ms` 当作"客户端已发出请求、网关 handler 尚未开始"之间的时间，并据此讨论"accept 队列排队数秒"。
- **代码事实**：`tools/loadgen/main.go:2296-2298` 在 **`client.Do` 之前**取 `ready := time.Now()` 并写进 `X-Client-Ready-Unix-Nano`；`internal/api/server.go:482-486` 用 `start - ready_stamp` 算出 `ingress_ms`。因此该字段**包含**连接获取、拨号、写请求等待，并使用跨进程墙钟。
- **更正后的表述**：`ingress_ms` = **客户端 ready 时刻 → 网关 handler 开始**的跨进程墙钟差，内部包含客户端侧全部等待。
- **依据（本轮新增的定量拆分）**：客户端侧单调时钟窗口显示，尾部样本的 `GetConn→GotConn`（连接获取/拨号）P50 只有 **0.00–1.08 ms**（12 组范围；秒级异常的 10 组为 **0.58–1.08 ms**），写请求段 P50 ≈ **0.0 ms**；即客户端侧等待合计约 1 ms，**不构成秒级部分**。

### 更正 2：GOMAXPROCS 1→4 只支持"网关并行度影响异常"，不支持"accept 循环被饿死"

- **原表述**：报告在推断段直接写"单 P 运行时下，Go 的 accept 循环被在途流式请求饿死，新连接在 accept 队列里排队数秒"。
- **更正后的表述**：该对照只证明**网关进程 CPU 并行度是影响因素**。本轮补充两点：(1) 网关现有 `ConnContext` 打点在 `Accept` **返回之后**才取，**无法测量内核中、`Accept` 返回前的等待**，因此"内核 accept 队列"这一层**尚未定位**；(2) 与之并存的、更直接的证据是**"TCP 拒绝"与"秒级前等待"在 12 组里的完全对应**（见第三节 3.4）；它与"监听 backlog 溢出"一致，但 **backlog 长度本身没有被直接观测**，因此该机制仍属**待验证**。
  - **同日补充**：第 (1) 点描述的是**当时**的证据状态。该层观测已在同日交付并实测（见第八节）：现在能同时量到 Accept 侧窗口与客户端建连取样时刻，并配对出「客户端 Dial 返回后取样 → 服务端 Accept 返回取样」的跨进程墙钟差。**更正本身不变**：原报告的"accept 循环被饿死"依然只是推断。

### 更正 3：尾部"连接首请求"占比是 **10/12** 组，不是 11/12

- **原表述**：正文表格列出 12 组的占比（10 组 100%、`r1-140` 6%、`r3-150` 39%），但结论段写"在 12 组里的 11 组"。
- **更正后的表述**：**10/12 组的尾部 100% 是连接首请求**；两个例外是 `r1-first_token-140rps`（**6.00%**）与 `r3-first_token-150rps`（**39.36%**）。原文"11/12"是计数错误。
- **依据**：用 `diagnose_gateway_runtime.py` 从原始客户端 CSV 与网关访问日志按 `request_id` 重新配对后逐组重算（不是手工替换数字）。逐组结果见第三节 3.1 表。

### 更正 4：`status=0` 必须按错误明细分类，本数据集里它们**全部**是 TCP 拒绝

- **原表述**：报告写作"TCP 传输失败"/"TCP 拒绝"，但没有读取错误文本，也没有给出分类口径。
- **更正后的表述**：`status=0` 只表示"未取得 HTTP 状态"。本轮按错误文本逐条分类：12 组合计 **2517** 条传输失败，**全部**为
  `dial tcp 127.0.0.1:<port>: connectex: No connection could be made because the target machine actively refused it.`
  即 **TCP 主动拒绝**（Windows 侧监听 backlog 溢出时的典型表现之一；本轮**未**直接观测 backlog 长度，故此处只作分类，不作因果）。分类器保留 `connection_reset` / `eof` / `dial_timeout` / `unknown` 等类别；**没有错误明细的样本会被标为 `unknown`，不会被统一写成 TCP 拒绝**。分布：`r1-120` 57、`r1-150` 535、`r1-160` 512、`r2-120` 50、`r2-140` 180、`r2-150` 206、`r2-160` 351、`r3-120` 53、`r3-140` 172、`r3-160` 401；`r1-140` 与 `r3-150` 为 0。

### 更正 5：503 `wait_timeout` 且复检未耗尽，只能证明"窗口结束前没有拿到准入"

- **原表述**："实际排队 P50 ≈ 2000.3 ms（打满 `max_wait_ms` 窗口），而实际复检次数只有 81–312，远低于预算 2001。因此这些拒绝不是复检预算耗尽，是'在等待窗口内确实没有容量'。"
- **更正后的表述**：复检未耗尽只能证明**在等待窗口结束前没有获得派发机会**，**不能**单独证明整个窗口持续没有容量。复检是事件/节拍驱动的：实测 2000 ms 窗口里复检只发生 **P50 2–7 次、最大 26–127 次**（`queue_pick_calls` 最大 27–128），远低于 1 ms 节拍的名义频次，因此"复检次数少"同样与"复检循环本身跑得慢"一致。
- **逐组复检账（重算）**：

| 组 | HTTP 503 | `queue_reject` | `queue_wait_ms` P50 | 复检次数 P50 / 最大 | 达到预算(≥2001)的条数 | `queue_pick_calls` 最大 | 带显式容量原因的条数 |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| r1-120 / r2-120 / r3-120 | 0 | — | — | — | 0 | — | — |
| r1-140 | 0 | — | — | — | 0 | — | — |
| r1-150 | 230 | wait_timeout | 2000.0 | 4 / 26 | **0** | 27 | 55 |
| r1-160 | 600 | wait_timeout | 2000.0 | 2 / 36 | **0** | 37 | 131 |
| r2-140 | 42 | wait_timeout | 2000.0 | 7 / 35 | **0** | 36 | 11 |
| r2-150 | 436 | wait_timeout | 2000.0 | 3 / 125 | **0** | 126 | 73 |
| r2-160 | 714 | wait_timeout | 2000.0 | 2 / 44 | **0** | 45 | 119 |
| r3-140 | 70 | wait_timeout | 2000.0 | 2 / 28 | **0** | 29 | 10 |
| r3-150 | 626 | wait_timeout | 2000.0 | 3 / 29 | **0** | 30 | 111 |
| r3-160 | 718 | wait_timeout | 2000.0 | 2 / 127 | **0** | 128 | 126 |

附加事实：只有 **14%–26%** 的 503 记录了显式的 `queue_capacity_reason`（"已达并发上限"），其余没有记录容量原因——"没有容量"这个归因对多数 503 而言**连逐请求字段都没有**。

### 更正 6：TPOT 在当前路由下封顶，**不代表任何路由都无法改善**

- **原表述**：容易被读成"任何路由改动都无法改善 TPOT"。
- **更正后的表述**：在 120–160 RPS 这个带里，Mock 的 weak 曲线已封顶（每节点全请求在途 > 56），因此**该负载带下** TPOT 指标看不见路由改动；这不等于路由没有优化空间。可动的区间在每节点在途 6–56（对应 8–16 RPS 的候选档，上一轮探针实测 2/4/8 RPS 下在途 12–44、TPOT 相差 13.8%–33.5%）。要做 TPOT 收益验收必须另冻一个落在该区间的负载档，并单独满足一万条样本。

---

## 三、秒级等待被定位到了哪里

### 3.1 逐组重算结果（原始数据，12 组矩阵）

尾部的定义：每个请求内先按客户端 TTFT 排序，取最慢 `ceil(N×1%)` 个**成功**请求（`N` 为该组成功数）。

| 组 | offered | 成功 | 传输失败（分类） | HTTP 错误 | 尾部 n | 尾部首请求占比 | ingress P50 (ms) | 客户端 conn_wait P50 (ms) | 客户端 server_think P50 (ms) | accept→active P50 (ms) |
| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| r1-120 | 10000 | 9943 | connection_refused 57 | — | 100 | **100.00%** | 6599.4 | 1.02 | 10951.7 | 0.00 |
| r1-140 | 10000 | 10000 | — | — | 100 | **6.00%** | 0.00 | 0.00 | 9074.0 | 0.00 |
| r1-150 | 10000 | 9208 | connection_refused 535 | 200×27, 503×230 | 93 | **100.00%** | 14094.3 | 1.08 | 18307.9 | 0.00 |
| r1-160 | 10000 | 8845 | connection_refused 512 | 200×43, 503×600 | 89 | **100.00%** | 14084.3 | 1.05 | 18132.3 | 0.00 |
| r2-120 | 10000 | 9950 | connection_refused 50 | — | 100 | **100.00%** | 4804.1 | 1.06 | 12241.9 | 0.00 |
| r2-140 | 10000 | 9778 | connection_refused 180 | 503×42 | 98 | **100.00%** | 7445.5 | 0.78 | 15164.4 | 0.00 |
| r2-150 | 10000 | 9358 | connection_refused 206 | 503×436 | 94 | **100.00%** | 7300.4 | 0.79 | 15129.6 | 0.00 |
| r2-160 | 10000 | 8912 | connection_refused 351 | 200×23, 503×714 | 90 | **100.00%** | 12375.5 | 0.58 | 17210.5 | 0.00 |
| r3-120 | 10000 | 9947 | connection_refused 53 | — | 100 | **100.00%** | 4706.8 | 1.02 | 12272.4 | 0.00 |
| r3-140 | 10000 | 9758 | connection_refused 172 | 503×70 | 98 | **100.00%** | 6980.9 | 1.08 | 14626.3 | 0.00 |
| r3-150 | 10000 | 9374 | — | 503×626 | 94 | **39.36%** | 223.8 | 0.00 | 9794.9 | 0.00 |
| r3-160 | 10000 | 8851 | connection_refused 401 | 200×30, 503×718 | 89 | **100.00%** | 14557.4 | 1.02 | 18260.7 | 0.00 |

**"尾部首请求占比"是 100% 的组恰好是 10 组**——更正 3 的逐组依据。

### 3.2 客户端侧：等待不在客户端

客户端（`tools/loadgen/protocol.go`）在**同一进程内**用 Go 单调时钟记录了几个窗口，本轮把它们拆出来单独统计（`diagnose_gateway_runtime.py` 的 `client_windows`）：

| 窗口 | 定义 | 尾部 P50（12 组范围） | 尾部 P50（秒级异常 10 组） |
| --- | --- | ---: | ---: |
| `prep` | StartedAt → ready 戳（构造请求体） | ≈ 0 ms | ≈ 0 ms |
| `conn_wait` | `GetConn` → `GotConn`（连接池等待**或**拨号） | **0.00–1.08 ms** | **0.58–1.08 ms** |
| `write_phase` | 拿到连接 → 请求写完 | ≈ 0–0.5 ms | ≈ 0–0.5 ms |
| `server_think` | 请求写完 → 客户端读到首字节 | **9.07–18.31 s** | **10.95–18.31 s** |

尾部样本的 `conn_wait` 最大值为 **1.1–6.0 ms**，即便算上全量样本，最大值也只有 **5.5–13.5 ms**。**客户端没有等连接，也没有等拨号**——`conn_wait` 不可能是那几秒的来源。

### 3.3 网关侧：等待不在 handler 里

网关在同一进程内用单调时钟记录：

| 字段 | 定义 | 尾部 P50（12 组） | 全量最大值（r1-120） | 全量最大值（12 组范围） |
| --- | --- | ---: | ---: | ---: |
| `gateway_accept_to_active_ns` | `Accept` 返回 → 请求头解析完（Go 1.27 `net/http` 在 `readRequest` 之后才置 `StateActive`） | **0.00 ms** | **4528.7 ms** | 11.9–4528.7 ms（次高仅 47.7 ms） |
| `gateway_active_to_handler_ns` | 解析完 → handler 开始 | **0.00 ms** | 1.6 ms | 1.0–3.6 ms |

尾部样本 `accept→active` 的 P50 是 **0.00 ms**：一旦连接被 `Accept`，请求头解析与 handler 进入都是即时的。`accept→active` 的全量最大值 4528.7 ms 只出现在 `r1-120` 一组，其余 11 组均 ≤ 47.7 ms。

### 3.4 相减得到定位，以及"传输失败 = 同一现象"

把 3.2 与 3.3 合起来：尾部请求的**写请求时刻**与**handler 开始时刻**之间相差 4.7–14.6 s，而这段里的网关侧分段全是 0。因此：

> **秒级等待落在 `[客户端把请求写完 → 网关的 Accept 返回]` 这段窗口里。**
> 这段窗口内只有两个成分：内核的监听 backlog（含 loopback 投递）与 `Accept` 返回之前的调度延迟。
> **网关现有打点无法区分这两者——它从 `Accept` 返回之后才开始计时。因此"内核 accept 队列"这一层尚未定位。**

**本轮新增的关键关联**：把"是否存在传输失败（TCP 拒绝）"与"尾部 ingress 是否秒级 / 尾部是否 100% 首请求"逐组对照：

| | 有 TCP 拒绝的组 | 无 TCP 拒绝的组 |
| --- | --- | --- |
| 组数 | 10 | 2（`r1-140`、`r3-150`） |
| 尾部首请求占比 | 全部 100% | 6.00% / 39.36% |
| 尾部 ingress P50 | 4706.8–14557.4 ms | **0.00 ms** / 223.8 ms |

**完全一一对应。** 这把"TCP 拒绝"与"秒级前等待"绑成同一个现象：两者在 12 组里同进同出。**机制层面**，"监听 backlog 溢出"是与之相符的解释（backlog 溢出时 Windows 对新连接回 RST，客户端看到 `connection refused`；而已排队等待被 accept 的连接则等上数秒）——但 **backlog 长度没有被直接观测**（Windows 上无 `/proc/net/tcp`，本轮也没能直接读队列深度），因此这一句是**与数据一致的机制假设**，不是已证实的因果。上一轮报告把这两件事分别写成"传输失败"与"ingress 延迟"，没有把它们并起来。

### 3.5 尚未排除的替代解释

- **"客户端的写请求其实没有立刻到达服务端"**：在 loopback 上不太可能，但本轮**没有**直接测量（没有内核侧抓包）。若客户端写完后数据仍在协议栈里排队，则这段等待的一部分会落在客户端侧网络栈——本轮的客户端窗口测量到的是"写调用返回"，不是"对端收到"。
- **"网关的 accept 循环被饿死"**：与"内核 backlog 迟迟不把连接交给应用"两种解释都能解释现有数字。本轮的 goroutine 快照（第五节）显示 accept 循环经常处于 `[runnable]` 但**未运行**，与"应用侧调度延迟"一致，但快照取自**没有复现**的运行，不能作为原矩阵那几秒的证据。
- **"网关 CPU 打满"**：**没有被观测证实**。原矩阵网关 `process_cpu_seconds_total` 65.84 s / 约 110 s 墙钟 ≈ **0.6 核**，本轮复现轮次 46.89 s ≈ 0.43 核，都远未饱和。**但这只说明"平均 CPU 未饱和"**：平均值不排除**瞬时**调度停顿、阻塞或长尾（尤其是 GOMAXPROCS=1 时，单核被某个长任务占住就会表现为整进程停顿）。本轮**没有**采集到原异常时刻的瞬时证据，因此**不能**用平均 CPU 排除瞬时调度/阻塞问题。

---

## 四、日志开销核查（以 CPU profile 为据）

任务书要求"重点核查日志开销，但不得预设它就是根因"。本轮用项目已有的、经鉴权的 `/debug/pprof/profile` 采集了 15 s CPU profile（`repro-cpu-120rps/repro-r1-120rps/pprof-cpu.bin`），采样 5.18 s（占 15 s 的 **34.53%**，即该窗口网关用了约 0.35 核）。

| 项 | flat | cum | 说明 |
| --- | ---: | ---: | --- |
| `runtime.cgocall` | 52.32% | 52.70% | Windows API 调用（socket / 文件） |
| `syscall.WSASend` | — | **40.73%** | 经 `net/http.(*response).Flush` → `bufio.Flush` → `net.Conn.Write`，即**每个 SSE 块一次写系统调用** |
| `net/http.(*conn).serve` | — | 77.22% | 入站连接处理 |
| `internal/api.(*Server).pipeStream` | — | 61.58% | 流式转发 |
| **`internal/api.(*Server).logAccess`** | — | **5.41%** | **整条访问日志**（构造 + JSON 序列化 + 写文件） |
| `encoding/json.Marshal` | — | 7.92% | 其中绝大部分来自上面的访问日志 |
| **`internal/api.(*Server).recordDecisionEvidence`** | — | **0.77%** | **每请求约 32 kB 的逐候选选点证据构造** |
| `internal/api.(*Server).buildLookup` | — | 8.49% | 缓存键构造与查询 |
| `internal/routing.(*Scheduler).Pick` | — | 1.74% | 选点 |
| `internal/api.(*sseVisibilityObserver).Observe` | — | 2.90% | SSE 可见内容判定 |

**结论（回答任务书第 3 问）**：

- **在这次采样的运行里，日志不是主要开销**：整条访问日志占网关 CPU 5.41%；即便把它整体关掉（`routing.log_decisions=false` 只关掉证据构造，收益更小），也只释放约 **0.019 核**。**边界（复核轮补充）**：这份 profile 采自**本轮未复现异常**的运行，因此它只能排除"日志是**那次**运行的主要开销"，**不能**排除"日志是**原异常运行**的根因"——原异常运行当时并没有 profile。任务书要求"不得预设它就是根因"，本轮同样**不能**反过来预设它**不是**根因。
- 上一轮报告"每请求约 32 kB 的选点证据"确实存在，但它的**构造**只占 0.77%，**序列化 + 写文件**合计 5.41% 量级。**`compact_evidence.py` 只在实验结束后折叠日志**，不减少实验期间的构造/序列化/写入成本——这一点上一轮说得对，但**该成本本身很小**（同样只对这次采样成立）。
- 真正的 CPU 大头是**流式写回**：每块一次 `WSASend`，占 40.73%。这是流式语义的固有代价（本轮未评估其可优化性，也**未**据此改动任何实现）。
- 日志体量（每请求访问日志字节数）由 `compact_for_report.py` 以 `access_log_bytes` 字段保留：本轮实测原始访问日志约 **19.5 kB/请求**（195 MB / 10000），折叠后约 **5.3 kB/请求**；上一轮报告的"约 32 kB"是同类量级的上界估计。

---

## 五、运行时调度证据（goroutine 普查）

本轮在**未复现异常**的运行上每 5 s 采一次 goroutine 快照（每轮 12 次），逐轮汇总为 `goroutine-census.json`。

| 指标 | 快照序列（t≈0 s → 55 s） |
| --- | --- |
| goroutine 总数 | 131 → 6326 → 7285 → 7575 → 7616 |
| **runnable（可运行但未运行）** | 1 → **977** → **1095** → **1205** → **1121** |
| IO wait | 61 → 2183 → 2644 → 2710 → 2794 |
| select | 67 → 3164 → 3490 → 3656 → 3696 |
| 入站 `net/http.(*conn).serve` | 0 → 1578 → 1862 → 1862 → 1862 |
| 上游 `persistConn.readLoop` / `writeLoop` | — → 969/1581 → 1011/1872 → 1137/2052 → 1050/2052 |
| 阻塞在互斥量上的 goroutine | **0** |

**accept 循环（goroutine 110，`net/http.(*Server).Serve` → `net.(*TCPListener).accept` → `internal/poll.(*FD).Accept`）的状态**：在检查的 5 份快照里有 **3 份是 `[runnable]`**——即已被 netpoller 唤醒、但**在单 P 上排着队没有拿到执行机会**；另 2 份是 `[IO wait]`（停在 `Accept` 上等待连接）。

这说明：

- **存在"持续 runnable 却无法执行"的 goroutine**（任务书第 5 问的回答：**是**）。数量级是 ~1000。
- 这些 runnable goroutine 主要停在 `internal/poll.runtime_pollWait`（网络唤醒），即**上游 SSE 读取循环被频繁唤醒**；它们与 accept 循环在同一个单 P 上竞争。
- **没有发现锁竞争**：0 个 goroutine 阻塞在互斥量上；本轮**没有**证据支持"锁竞争"这一候选方向。
- **没有发现明显的 GC 或文件写入阻塞**：profile 里 `go_gc_duration_seconds_sum` 为 0.0005 s 量级（原矩阵 0.00054 s，本轮 0），访问日志写入不在 CPU 热点里。

**限制（必须写明）**：这些快照取自**没有复现秒级等待**的运行，因此它们证明的是"单 P 下确实存在千级 runnable 积压、accept 循环确实会排队等待"，**不能**直接作为原矩阵那 4.7–14.6 秒的证据。

---

## 六、复现尝试与结果（事实记录）

### 6.1 尝试清单

| 轮次 | 档位 | 网关 GOMAXPROCS | 采集 | 结果目录 |
| --- | ---: | ---: | --- | --- |
| 预检 1 轮 | 120 RPS × 10000 | 1 | 无 | `precheck-gp1-120rps` |
| 复现 2 轮 | 120 RPS × 10000 | 1 | CPU profile（t=8 s 起 15 s） | `repro-cpu-120rps` |
| 复现 3 轮 | 120 RPS × 10000 | 1 | goroutine 快照 ×12/轮 | `repro-goroutine-120rps` |
| 复现 2 轮 | 160 RPS × 10000 | 1 | goroutine 快照 ×12/轮 | `repro-goroutine-160rps` |

客户端与 Mock 一律 GOMAXPROCS=1；轨迹原地复用；配置语义哈希与原矩阵相同（复现轮次额外注入了管理密钥以启用 pprof，除此之外不改配置）。

### 6.2 结果

口径说明：ingress 一列为**尾部**（最慢 1% 成功请求）的 P50 与最大值；TTFT P99 与 accept→active 最大值为**全量成功请求**口径。

| 组 | offered | 成功 | 传输失败 | HTTP 错误 | 尾部 ingress P50 / 最大 (ms) | accept→active 最大 (ms) | TTFT P99 (ms) | 复检次数最大 |
| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: |
| reprog-r1-120 | 10000 | 10000 | 0 | — | 112.4 / 414.7 | 1328.2 | 7892.0 | 0 |
| reprog-r2-120 | 10000 | 10000 | 0 | — | 72.5 / 430.7 | 1224.8 | 7904.5 | 0 |
| reprog-r3-120 | 10000 | 10000 | 0 | — | 130.8 / 611.7 | 24.2 | 7893.8 | 0 |
| reprog160-r1-160 | 10000 | 9190 | 0 | 503×810 | 0.5 / 657.7 | 18.5 | 9783.8 | 29 |
| reprog160-r2-160 | 10000 | 9161 | 0 | 503×839 | 0.5 / 729.3 | 23.2 | 9782.5 | 61 |

- **120 RPS 共 6 轮、60 000 个请求：全部成功，0 条传输失败，ingress 尾部中位数在 72–131 ms 量级（对比原矩阵 4707–14557 ms）。**
- **160 RPS 共 2 轮：0 条传输失败，ingress 尾部最大 657.7 / 729.3 ms；过载型 503 复现了（810 / 839 条，原矩阵 600 / 714 条）。**
- 也就是说：**过载行为可复现，接收入口塌陷不可复现。**

### 6.3 已排除的差异项

见 1.2 的逐项核对：二进制哈希、配置语义哈希、客户端协议清单、预热摘要、Mock 启动与有效参数、并发/拨号/预热/截止、GOMAXPROCS、每节点在途曲线、网关侧拒绝计数——**全部一致**。

### 6.4 尚未排除的差异项（本轮的诚实边界）

- **宿主环境的 socket / IO 状态**（Windows 动态端口范围当前为 49152 起 13193 个；TIME_WAIT 累积情况）没有被登记进原矩阵的 protocol.json，因此**无法核对 2026-10-29 与今天的差异**。
- 原矩阵**没有记录**网关的 `process_cpu_seconds_total` 时间序列、goroutine 快照与 pprof，因此无法比对"当时的调度积压"与"今天"的差别。
- 原矩阵的网关日志由**与今天不同版本的 `compact_evidence.py`** 折叠（其行内分隔符带空格，今天的版本不带），说明当时的工具集与当前工作区不完全一致；折叠只影响磁盘占用，但**当时是否还有别的未登记差异，无法从证据回答**。

---

## 七、为什么本轮没有做修复

任务书的判据是"根据实测证据选择一个最小修复，在相同资源条件下验证"，并明确"若证据不足，不修改生产实现"。本轮落在后一条：

1. **异常未复现**（6 轮 120 RPS + 2 轮 160 RPS），因此不存在"修复前有异常、修复后没有"的对照基础；"只有短预检支持修复有效，才执行正式对照"这一前置条件不成立。
2. 证据指向的方向是**"单 P 下的可运行 goroutine 积压让 accept 循环排队"**，对应的候选杠杆是**收缩上游连接池以降低 goroutine 数量**（M0 `upstream.max_conns_per_host` / `max_idle_conns_per_host`）。这是**配置默认值**变更，属于跨模块契约面，且在没有复现、没有对照的情况下改动它，等于用一个未验证的猜测替换一个已知的坏现象。
3. 本轮**没有**任何证据支持"证据构造/日志写入热点""锁竞争"这两个候选方向（profile 分别给出 0.77% 与 0 条阻塞）。

因此本轮**没有修复**，交付的是：**口径更正 + 定位 + 已排除的解释 + 剩余不确定性 + 下一项最小实验**，而不是一个未经验证的补丁。

**唯一的生产代码改动是观测层（第八节）**，它不属于"修复"，理由有三条，缺一不可：

- 它**不改变任何行为**：开关缺省关闭时默认路径逐位不变；打开时也只增加计时与日志字段，不触碰排队、调度、转发与超时。
- 它**不能被当成修复的证据**：观测层只是让下一轮复现时能判定秒级落在哪一段，本身不改变任何指标。
- 它**满足任务书"可增加最小诊断开关，但默认行为保持原状"**的要求，并按铁律 3/4 在同一次改动里登记了 M0/M11/M12/M14 四份接口文档。

若把它当成修复，就会犯"用观测替换解释"的错误——所以本报告的结论仍然是：**根因未确认，未做修复后正式对照，无 50/30 结论**。

---

## 八、Accept 前观测层（已交付）与实测基线

### 8.1 交付内容

上一轮把"缺哪一层证据"写成了下一项实验的第一步。现在这一层已经落地，**并且它是可开关的观测层，不是修复**：

| 模块 | 交付物 | 开关 |
| --- | --- | --- |
| M0 | `metrics.accept_timing`（`enabled` / `capacity` / `backlog_sample_interval_ms`） | 缺省关闭；缺省时老配置逐位不变 |
| M11 | `AcceptTiming`：包装监听器、记录 Accept 侧窗口、内核 accept 队列深度探针（Linux 读 `/proc/net/tcp`）、只读端点 `GET /debug/accept-timing` | 同上 |
| M12 | 开关打开时显式 `net.Listen` 并走 `srv.Serve`（`ListenAndServe` 内部自 listen，外部拿不到 Accept 之前的窗口）；启动日志新增 `accept_timing` 字段 | 同上 |
| M14 | loadgen 协议 `loadgen_m14_v1` → `v2`，尾部追加 `connection_established_observed` / `connection_established_unix_ns`（TCP 建连完成的墙钟时刻） | 恒定输出；旧列顺序与语义未变 |

登记位置（铁律 3/4）：`docs/interfaces/config.md`（M0）、`docs/interfaces/api.md`（M11）、`docs/interfaces/gateway.md`（M12）、`docs/interfaces/tooling.md`（M14），四处「对外接口」与「变更记录」均已在同一次改动里更新。

新增访问日志字段（只记在**连接的第一个请求**上；keep-alive 复用不重复上报；HTTP/2 不出现）：

| 字段 | 含义 |
| --- | --- |
| `gateway_accept_wait_ns` | 本次 `Accept()` 调用在包装层测得的**调用历时**（可能含等待连接到达、系统调用返回与调度因素） |
| `gateway_accept_gap_ns` | 相邻两次 Accept **返回取样时刻**之间的间隔 |
| `gateway_accept_to_connctx_ns` | Accept 返回取样时刻 → `Serve` 接收循环**同步**调用 `ConnContext` 的间隔。**不含**连接 goroutine 的启动或调度等待 |
| `gateway_accept_return_to_active_ns` | Accept 返回 → 该连接首次 StateActive（含接收循环后续工作、连接 goroutine 启动与调度、请求读取等） |
| `gateway_accept_return_unix_ns` | Accept 返回的墙钟时刻。**不是连接标识**：同一时钟粒度内批量接受的不同连接会共享同一时间戳 |

### 8.2 实测基线（120 RPS、网关 GOMAXPROCS=1、观测开启）

证据目录 `<artifacts-root>/gateway-accept-timing-20261030\run-paired-120rps`（10000 请求全部成功、0 传输失败）。客户端建连取样时刻覆盖率 **10000/10000**，服务端 Accept 返回时刻 **1857** 行（= 新建连接数），两端按 `request_id` 配对 **1857** 行。**这是连接级配对，不是 10000 个请求的配对。**

| 量 | P50 | P90 | P99 | 最大 | 均值 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **跨进程墙钟差**（客户端 Dial 返回后取样 → 服务端 Accept 返回取样，ms） | 0.000 | 0.508 | 24.317 | 192.980 | 1.311 |
| Accept 调用历时（服务端 `Accept()` 调用，ms） | 8.364 | 15.731 | 56.921 | 871.438 | — |
| Accept 返回 → 接收循环同步调用 ConnContext（µs） | 0 | 0 | 0 | 545.5 | 4.9 |
| Accept 返回 → 首次 StateActive（ms） | 0 | 0.525 | 32.976 | 55.920 | 0.879 |

上表第一行的符号分布：**总配对 1857、正差 218、零差 1625、负差 14**（最小 −11.792 ms）。上表分位数用仓库统一的**最近秩**口径；本报告初版引用的是线性插值口径（P99 18.416 ms），差异只来自**分位数方法**，不是数据差异——旧脚本**没有**截断或过滤负差。

另有一次同条件的独立运行（`run-120rps-endpoint`）从 `/debug/accept-timing` 端点取到：`accepts=2009`、`accept_wait_ns` P99 = 1045.85 ms / 最大 13047.10 ms、`accept_to_connctx_ns` P99 = 507.1 µs / 最大 691.5 µs、`kernel_accept_queue.supported=false`（Windows 上没有 `/proc/net/tcp`，队列深度**不可直接观测**，本实现明确报不支持而不是给 0）。

**这组数字支持三件事，也纠正两件事**：

1. **（纠正，初版结论作废）** 初版把第三行读成"Accept 返回 → 连接 goroutine 被调度"，并据此断言"连接 goroutine 拿不到 CPU 这一机制不成立"。按 Go 1.27 `net/http` 源码，`ConnContext` 在 `Serve` 接收循环里是**同步**调用的（`Accept` → `ConnContext` → `newConn`/`StateNew` → `go c.serve`），所以这一行测的是**接收循环里调用 `ConnContext` 的那一小段**，与连接 goroutine 的调度**无关**。正确结论是：**"连接 goroutine 的调度等待"在当前打点下未测**——既不能说它不成立，也不能说它成立。
2. **（纠正，初版结论作废）** 初版把第一行称作"内核 accept 队列驻留时间"，并据此推断"非异常运行里内核队列驻留是毫秒级"。正确口径是「客户端 Dial 返回后取样时刻到服务端 Accept 返回取样时刻的**跨进程墙钟差**」，它只是**辅助代理量**：不是内核排队的直接测量，不是严格非负的时长（负差 14 对，最小 −11.792 ms），也不具备同进程单调时间间隔的保证。它在本宿主上还受墙钟粒度限制——服务端相邻不同 Accept 时间戳的最小间隔为 **502.6 µs**，1857 对里有 1625 对（87.5%）恰好为 0，**零差不能读成"零排队"**。
3. **纠正一处口径（初版已提、继续保留并收紧）**：`gateway_accept_wait_ns` **不是**内核排队时长的上界。它大（最大 871 ms）只说明"这次 `Accept()` 调用耗时长"（可能含等待连接到达、系统调用返回与调度因素），**不能**据此断言"连接尚未到达"，也**不能**据此断言"连接在内核队列里排了很久"。判定内核积压需要 Linux 上的队列深度，或配对出的跨进程墙钟差作为辅助代理量——两者不可混为一谈。
4. 因此**原矩阵那 4.7–14.6 秒的归属仍未判定**：既没有被这套新打点复现，也没有被它排除。下一轮复现时，它能直接回答"秒级落在哪一段"。

### 8.3 观测开关是否改变传输行为（本轮复核新增）

按当前被测工具链 Go 1.27 的源码逐项核对，**发现两处此前未被识别的实际差异，本轮已修复**：

| 项 | 核对结论 | 处理 |
| --- | --- | --- |
| `ListenAndServe` 与显式 `net.Listen`+`Serve` 的差异 | Go 1.27 的 `net/http` **已无 `tcpKeepAliveListener`**；`ListenAndServe` 内部只是 `net.Listen("tcp", addr)` + `s.Serve(ln)`，两者在传输层等价 | 观测层继续走显式 `net.Listen`+`Serve`（为了拿到 Accept 之前的窗口），不再声称存在 keepalive 差异 |
| TCP keepalive | `net.Listen` 的默认 `ListenConfig` 建立 keepalive：**实测 `TCP_KEEPIDLE` = 15 s**；旧包装层显式 `SetKeepAlivePeriod(3 * time.Minute)` 把它改成 **180 s**（已用独立探针程序实测确认：默认 15、加 3 分钟周期后 180） | **移除该显式设置**；新增对照测试 `TestAcceptTimingDoesNotChangeTCPKeepAlive`，断言包装路径与未包装路径的 `TCP_KEEPIDLE` 完全一致，且不等于 180 |
| 包装 `net.Conn` 丢失的可选接口 | `net/http` 服务端对 `c.rwc` 的断言共三处：`closeWriter`（`server.go` 的 `closeWriteAndWait`，每次关闭连接都用到，断言失败则不发 FIN、退化为 RST）、`io.ReaderFrom`（`(*response).ReadFrom`，走 splice/sendfile）、以及 TLS 相关的 `*tls.Conn`/`connectionStater`/`handshakeContexter`（当前为明文 TCP 部署，**没有调用方**）。旧包装层只内嵌 `net.Conn` 接口，前两处断言会**静默失败** | 转发 `CloseWrite` 与 `ReadFrom`；**不**转发 TLS 相关接口（不声称不存在的 TLS 能力） |
| Close / 地址 / deadline / 读写 / 错误传播 | 内嵌 `net.Conn` 直接透传 | 新增测试逐项断言（含关闭后写入必须报错） |
| Accept 出错 / 监听器关闭 / 服务退出清理 | 包装层不吞错误；`net/http` 的 `Serve` 仍以 `onceCloseListener` 包裹并 `defer l.Close()`；采样协程由根 ctx 取消即止 | 新增测试：关闭后 `Accept` 返回 `net.ErrClosed` |
| 观测数据有界性 / goroutine 泄漏 | 环形缓冲容量有界；`Start(ctx)` 只起一个受 ctx 管理的协程；`AcceptTiming` 无常驻连接 | 已核对，无需改动 |
| 管理端点鉴权 | `GET /debug/accept-timing` 走 `authorize`（**业务密钥**白名单），与 `/debug/latency-phases` 同级，不与 `/admin/*` 共用管理密钥 | 实测：无 key → 401、错 key → 401、**管理密钥 → 401（按设计，业务密钥与管理密钥分离）**、业务密钥 → 200 |
| HTTP/1 · HTTP/2 · TLS 支持范围 | HTTP/1 与明文 HTTP/2（`server.unencrypted_http2`）不变；**不提供 TLS**（配置中无 TLS 项） | 已在 `docs/interfaces/gateway.md` 与 `api.md` 写明 |

**观测开启不是零扰动**：每条连接会多若干次 `time.Now()` 取样、环形缓冲加锁以及 `ConnContext`/`ConnState` 钩子调用。不得声称观测路径与默认路径逐位等价。

### 8.4 一条不能忽略的日志局限（本轮复核新增）

访问日志**没有连接标识**。因此：

- `gateway_accept_return_unix_ns` **不能**当连接主键——同一时钟粒度内被批量接受的不同连接会共享同一个时间戳（本次 10000 请求的运行里，13 组时间戳各被 2–10 条记录共用）；
- 由 `(accept_return_unix_ns, accept_wait_ns, accept_gap_ns)` 拼出的"连接身份"**也不唯一**：本次运行里 10 个身份各对应 5 条记录，且这些记录的 `accept_return_to_active_ns` 互不相同（1.54 ms / 12.2 ms / 12.75 ms / 13.3 ms …），说明它们是**不同连接**被误并；
- 真正成立的约束是代码级的：`activations == 1` 保证 Accept 侧字段只落在**连接的首个请求**上（Go 1.27 的 `StateActive` 钩子每个请求都会触发，`(*conn).setState` 无条件调用钩子），实测 `request_ids_reported_more_than_once = 0`。

因此配对必须按 `request_id`；"去重后的连接数"只能作为**下界**看待，不能从日志字段反推。

---

### 8.5 端到端冒烟（本轮）

用本轮源码重建的二进制（`gateway.exe` / `mock.exe` / `loadgen.exe`，放在仓库外目录 `<artifacts-root>/gateway-accept-verify-20261030\bin`），同一冻结轨迹、同一 Mock 参数，开关关闭/开启各跑一次。

| 项 | 关闭 | 开启 |
| --- | --- | --- |
| 客户端请求行数 / 状态码 | 10000 / 全部 200 | 10000 / 全部 200 |
| 客户端建连取样时刻覆盖 | 10000/10000（缺测 0） | 10000/10000（缺测 0） |
| 网关记录里带 Accept 侧字段的条数 | **0** | 1921（其余 8135 条为 keep-alive 复用连接，**不带** Accept 字段） |
| 同一请求被上报多次 | 0 | 0 |
| `GET /debug/accept-timing`（无 key / 错 key / 管理密钥 / 业务密钥） | 401 / 401 / 401 / 200（`enabled=false`） | 401 / 401 / 401 / 200（`enabled=true`，含三组分位数与 `kernel_accept_queue.supported=false`） |

小样本复跑（只放行轨迹前 3 秒，64 个请求）同样通过：关闭态 0 条 Accept 侧字段，开启态 64 条，鉴权四种情形一致，64 个请求全部 200。

**说明**：仓库自带的 `run_gateway_diagnosis.py` 的 `--count` 只用来推算 `-trace-timeout` 预算，**不会**截断回放请求数——它总是回放整份冻结轨迹。因此上表的"关闭/开启"两轮实际各是 10000 请求的完整回放（**不是**小样本），这是本轮冒烟脚本行为与预期不符之处，已如实记录；小样本口径另行用 `-trace-send-for 3s` 补跑。**本轮没有追加 3×10000 或全档位性能实验，也没有重新生成任何既有大轨迹。**

---

## 九、下一项最小实验（按优先级）

1. ~~**补齐缺失的观测层**~~ → **已完成**（见第八节）：Accept 侧窗口与客户端建连取样时刻都已可测，下一轮复现可直接判定秒级落在「Accept 调用耗时」「Accept 返回 → 首次 StateActive（含连接 goroutine 启动与调度、请求读取）」「客户端 Dial 返回 → 服务端 Accept 返回的跨进程墙钟差」这几段中的哪一段。**注意**：其中「连接 goroutine 的调度等待」目前**没有独立打点**，仍需靠「Accept 返回 → 首次 StateActive」这段混合窗口加上 goroutine 快照/runtime trace 间接判断。
2. **把"环境"登记进协议**：下一轮 protocol.json 必须记录 `netsh int ipv4 show dynamicport tcp` 的动态端口范围、每轮的 TIME_WAIT 计数、网关的 `process_cpu_seconds_total` 时间序列、goroutine 快照与 pprof 产物哈希。否则"能不能复现"这个问题永远只能靠猜。
3. **复现本身**：用**原 `run_stability_matrix.py`**、原冻结源目录与已核验二进制，跑 `--rates 120 --rounds 3 --count 10000`（与原矩阵逐位同源）。若仍不复现，则触发条件不在仓库输入里，应转去查宿主 socket/IO 状态与 Windows 版本差异。**复现时必须同时开启 Accept 前观测**（`--enable-accept-timing`），否则拿到的还是"算"出来的结论。**注意**：`run_gateway_diagnosis.py` 的 `--count` 只推算 `-trace-timeout`，不截断回放条数（见 8.5 的说明）。
4. **复现之后的最小修复候选（按证据强度排序）**：
   - (a) 收缩上游连接池（M0 `upstream.max_conns_per_host` / `max_idle_conns_per_host`），直接减少 transport goroutine 与唤醒次数，缩短可运行积压；代价是 `conn_wait_ms` 上升，需要同时盯失败率与 `conn_wait`；
   - (b) 把 accept 与请求处理解耦（例如在 M11 侧引入独立的 accept/交接阶段），让新连接的交接不排在流式请求之后；
   - (c) **不做**"直接把 GOMAXPROCS 提到 4""加机器""扩大 backlog"——这三项按任务书都不能替代根因修复。
5. **修复后的正式对照**（仅在 3 复现之后执行）：120 RPS、修复前/后各 3 轮 × 10000 请求、轮换运行顺序、网关 GOMAXPROCS=1、关闭 profiling；逐轮报告 offered、成功、错误类型、超时、输出不足、TTFT P50/P95/P99、客户端 TPOT 与 Mock decode ms/工作单位、派发滞后、连接与请求计时窗口、网关可观测入口窗口、每节点在途与排队、日志体量；**成功与失败请求分开统计**；失败/超时/漏样不得增加，且必须保留全部 offered 请求与身份审计。

---

## 十、事实 / 推断 / 未验证

### 事实（本轮直接测得或从原始数据重算）

- 尾部样本的客户端 `conn_wait` P50 为 0.00–1.08 ms（秒级异常 10 组 0.58–1.08 ms），尾部最大值 1.1–6.0 ms、全量最大值 5.5–13.5 ms；写请求段 ≈ 0；`server_think` P50 为 9.07–18.31 s（秒级异常 10 组 10.95–18.31 s）。
- 网关侧尾部 `accept→active` 与 `active→handler` 的 P50 都是 0.00 ms；全量 `accept→active` 最大值 4528.7 ms（r1-120，其余 11 组 ≤ 47.7 ms），全量 `active→handler` 最大值 1.0–3.6 ms。
- 12 组的尾部"连接首请求"占比：10 组 100.00%、`r1-140` 6.00%、`r3-150` 39.36%。
- 12 组合计 2517 条 `status=0`，全部为 TCP 主动拒绝；分布在 10 组，与"尾部 100% 首请求 + 秒级 ingress"的 10 组**完全一致**。
- 全部 503 的 `queue_reject` 为 `wait_timeout`；`queue_wait_ms` P50 = 2000.0 ms；复检次数 P50 2–7、最大 26–127；**达到预算 2001 的条数为 0**；仅 14%–26% 的 503 记录了显式容量原因。
- CPU profile（15 s，34.53% 单核）：`WSASend` 40.73%、`logAccess` 5.41%、`recordDecisionEvidence` 0.77%、`buildLookup` 8.49%、`Scheduler.Pick` 1.74%。
- goroutine 普查：goroutine 数最高 7616，runnable 977–1205，accept 循环在检查的 5 份快照中 3 份为 `[runnable]` 未运行，阻塞在互斥量上的 goroutine 为 0。
- 本轮复现尝试：120 RPS 6 轮全部 10000/10000 成功、0 传输失败；160 RPS 2 轮 503×810 / 503×839、0 传输失败。
- 复现尝试与原矩阵的输入一致性核验结果见 1.2。
- **（后段）Accept 前观测层的实测**（120 RPS、网关 GOMAXPROCS=1、观测开启、10000 请求全部成功）：客户端建连取样时刻覆盖 10000/10000（缺测 0、测得零值 0）；服务端 Accept 返回时刻 1857 行；按 `request_id` 配对 **1857** 行（连接级，一条连接只贡献一对：按 Accept 侧字段构造的连接身份自检无重复）。
  - **跨进程墙钟差**（客户端 Dial 返回后取样 → 服务端 Accept 返回取样）：**总配对 1857、正差 218、零差 1625、负差 14**；有符号分位数（最近秩）P50 0.000 ms、P90 0.508 ms、P99 24.317 ms、最小 −11.792 ms、最大 192.980 ms、均值 1.311 ms。按线性插值（旧脚本口径）P50 0.000 / P90 0.508 / P99 18.416 —— **旧脚本未截断、未过滤负差**，差别只来自分位数方法。
  - Accept 调用历时：P50 8.364 ms、P90 15.731 ms、P99 56.921 ms、最大 871.438 ms。
  - Accept 返回 → 接收循环同步调用 `ConnContext`：P50/P90/P99 均为 0，最大 545.5 µs；另一次独立运行的最大值 691.5 µs。**这一段不是连接 goroutine 的调度等待。**
  - Accept 返回 → 首次 StateActive：P50 0、P90 0.525 ms、P99 32.976 ms、最大 55.920 ms。
  - 内核 accept 队列深度：Windows 上 `supported=false`（无 `/proc/net/tcp`），本实现明确报"不支持"而不是给 0。
  - **（本轮复核补充）** 同一时钟粒度内批量接受的不同连接会共享同一个 Accept 墙钟时间戳（实测 13 组时间戳各被 2–10 条记录共用），因此 `gateway_accept_return_unix_ns` **不是连接标识**；客户端侧也出现 1 个建连取样时刻被 2 对共用。配对必须按 `request_id`，不能按时间戳 join。

### 推断（有证据支撑，但不是直接测量）

- "秒级等待发生在 `[请求写完 → Accept 返回]`"：由客户端单调窗口与网关侧窗口相减得出，**是本轮最硬的定位**。
- "TCP 拒绝与秒级前等待是监听 backlog 溢出的同一现象"：由 10/2 组完全一一对应得出，**未直接观测 backlog 长度**；因此它是**待验证的机制**，不是已证实的结论。
- "单 P 下千级可运行积压使 accept 循环排队"：由 goroutine 快照（取自未复现的运行）支持，**不能**直接解释原矩阵的那几秒。
- "日志开销不是那次未复现运行里的主要开销"：由 profile 支持（5.41% / 0.77%）。**不能**据此排除原异常运行的日志根因（原异常运行没有 profile）。
- **（本轮复核更正）** "连接 goroutine 调度延迟"这一解释**既未被证实也未被否证**：按 Go 1.27 `net/http` 源码，`ConnContext` 在接收循环里同步调用，`gateway_accept_to_connctx_ns` 测的是这一小段，**不包含**连接 goroutine 的调度等待。上一轮快照里的"accept 循环 `[runnable]` 未运行"在这台宿主上是否转化为连接侧延迟，**当前打点测不到**。
- **（本轮复核更正）** "非异常运行里的跨进程墙钟差是毫秒级"（P50 0.000 / P99 24.317 ms / 最大 192.980 ms，且 87.5% 为零差）：它只是辅助代理量，且分辨力受本机墙钟粒度限制，**不能**用来肯定或否定"内核队列长期积压"。

### 未验证 / 本轮不成立

- **内核 accept 队列**在 Windows 上**仍不能直接观测深度**（无 `/proc/net/tcp`）；能配对量出的是「客户端 Dial 返回后取样 → 服务端 Accept 返回取样」的**跨进程墙钟差**，两者不要混为一谈。
- **"连接 goroutine 的调度等待"未被测量**：`gateway_accept_to_connctx_ns` 不含这一段；`gateway_accept_return_to_active_ns` 又混入接收循环后续工作、连接 goroutine 启动与调度、请求读取等，二者都不能单独读成"调度延迟"。
- "accept 循环被在途流式请求饿死"**未被证实**：本轮只能证明等待发生在 `Accept` 返回之前。
- 异常**未能复现**，因此**没有**修复、**没有**修复后正式对照、**没有**任何 50/30 结论。
- **后段交付的是观测层，不是修复**：网关侧新增字段与端点在 `metrics.accept_timing.enabled` 打开时才有；客户端新增一列并把协议版本升到 `loadgen_m14_v2`。**因此本报告没有、也不会给出"修复有效"的结论**。
- 未做真实上游（真机）任何测量。
- `routing.log_decisions=false` 的单变量控制**未执行**：profile 已给出该开关能影响的量级（≤0.77% 构造 + 序列化部分），再做一次对照不会改变结论，且会额外占用已近上限的磁盘预算。
- 短时 runtime trace **未采集**：本轮用 goroutine 快照回答了"是否有持续 runnable 却无法执行的 goroutine"，trace 的边际信息量不足以改变"未复现"这一事实；trace 只应在复现之后采集才有意义。

---

## 十一、未执行的检查与阻断原因

| 检查 | 状态 | 原因 |
| --- | --- | --- |
| `tests/run-all.ps1` | **仍被签名策略拦截（未通过）** | 本机 `LocalMachine=RemoteSigned`，该脚本带 `Zone.Identifier`（113 字节下载标记）。本轮**再次实际重试**：Windows PowerShell 与 pwsh 7 均报 `SecurityError: 无法加载文件 ...\tests\run-all.ps1。文件 ... 未进行数字签名。`，退出码 1。**未**修改系统执行策略，**未**使用 Bypass／EncodedCommand／Invoke-Expression 绕过，**未**移除下载标记。聚合脚本的 8 个子套件中，`structure-gate.ps1`、`smoke-p0.ps1`、`p1-routing.ps1`、`p2-cache.ps1`、`p4-reliability.ps1` 同样带下载标记被拦；`p3-prefix.ps1` 与两个 Python 套件不带标记，可直接运行。**该套件整体没有通过。** |
| `go test ./...`（全量） | **通过**（本轮，独立执行） | 18 个包全部 ok（含 `internal/api`、`internal/config`、`tools/loadgen`、`cmd/gateway`）。它与 `tests/run-all.ps1` 是**两条独立命令**：脚本被拦不影响它的执行。 |
| `go build ./...` | **通过**（本轮） | 全仓构建通过。 |
| `go test`（受影响模块） | **通过**（本轮） | `go test ./internal/api/... ./internal/config/... ./tools/loadgen/... ./cmd/gateway/... -count=1` 全部 ok。 |
| `go vet ./internal/api/` | **通过**（本轮） | 无输出。 |
| 结构校验 `go run ./tools/structurecheck` | **通过**（本轮） | 17 个模块、6 个 agent 入口文件、8 项总纲章节均完整（`-root` 指向仓库根）。 |
| Python 统计回归 | **通过**（本轮） | `tests/tail-opt` 全量 **44 项**通过（本轮新增 `test_accept_pairing.py` 11 项 + 既有 33 项）。 |
| `tests/p2_singleflight.py` / `tests/contract_openai_sdk.py` | **未执行（环境前置缺失）** | 这两个套件需要**先起网关**（由被拦住的聚合脚本负责拉起）。本轮的小样本冒烟确实拉起了网关，但没有覆盖这两个套件的断言口径；单独补跑需要额外编排网关+Mock 生命周期，**未做**。 |
| 观测层端到端冒烟 | **通过**（本轮） | 见 8.5 节：开关关闭/开启各一次，同二进制、同轨迹、同 Mock 参数。 |
| 140–160 RPS 窄档扫描、调度消融 | 未执行 | 与本轮目标无关；且异常未复现，任何对照都缺少基础。 |
| 真实上游 / 真机 | 未执行 | 本轮范围明确为 Mock。 |

---

## 十二、复现入口

```powershell
# 1) 从原始证据重算口径（只读，不改任何既有证据）
python tests/tail-opt/diagnose_gateway_runtime.py '<artifacts-root>/tail-stability-matrix-20261029' `
  --out matrix-recount.json --markdown matrix-recount.md

# 2) 复现 / 诊断运行（原地复用冻结轨迹，不复制 135 MB 轨迹）
python tests/tail-opt/run_gateway_diagnosis.py --out <全新目录> `
  --binaries '<artifacts-root>/tail-stability-20261029\bin' `
  --trace '<artifacts-root>/tail-stability-matrix-20261029\trace-120.jsonl' `
  --warm '<artifacts-root>/tail-boundary-source-20261029\warm.jsonl' `
  --rate 120 --rounds 1 --count 10000 --gateway-gomaxprocs 1 --label repro `
  --admin-key 'sk-gateway-diagnosis-admin' --profile cpu --profile-delay 8 --profile-seconds 15 --trim-log

# 3) pprof 产物分析
go tool pprof -top -cum '<artifacts-root>/tail-stability-20261029\bin\gateway.exe' pprof-cpu.bin

# 4) 统计回归（不启动服务）
python -m unittest discover -s tests/tail-opt -p 'test_gateway_runtime_diagnosis.py' -v

# 5) 后段：开启 Accept 前观测层跑一轮（需要含观测层的新二进制）
python tests/tail-opt/run_gateway_diagnosis.py --out <全新目录> `
  --binaries '<artifacts-root>/gateway-accept-timing-20261030\bin' `
  --trace '<artifacts-root>/tail-stability-matrix-20261029\trace-120.jsonl' `
  --warm '<artifacts-root>/tail-boundary-source-20261029\warm.jsonl' `
  --rate 120 --rounds 1 --count 3000 --gateway-gomaxprocs 1 --label pairobs `
  --enable-accept-timing --accept-timing-backlog-ms 100 `
  --admin-key 'sk-gateway-accept-timing-admin' --trim-log

# 6) 两端配对：客户端 Dial 返回后取样 → 服务端 Accept 返回取样的跨进程墙钟差
#    （本轮已搬进仓库，正负差分列、有符号分位数、连接级身份自检）
python tests/tail-opt/pair_accept_window.py `
  '<artifacts-root>/gateway-accept-timing-20261030\run-paired-120rps\pairobs-r1-120rps'

# 7) 配对统计回归（不启动服务）
python -m unittest discover -s tests/tail-opt -p 'test_accept_pairing.py' -v

# 8) 仅统计 Accept 侧字段分布（旧脚本，只读）
python '<artifacts-root>/gateway-accept-timing-20261030\accept_window_stats.py' <网关访问日志>
```

证据目录：`<artifacts-root>/gateway-runtime-diagnosis-20261030\`（本轮前段新增，约 0.45 GiB；预算上限 512 MiB）。内含：

- `matrix-recount.json` / `.md`：12 组口径重算结果（含更正 3 的逐组占比与更正 4 的错误分类）。
- `matrix-reject-account.json` / `matrix-reject-summary.txt`：更正 5 的 503 复检账。
- `matrix-transport-errors.txt`：更正 4 的逐组错误分类与原始错误文本。
- `precheck-gp1-120rps/`、`repro-cpu-120rps/`、`repro-goroutine-120rps/`、`repro-goroutine-160rps/`：本轮 8 个复现轮次的原始产物（客户端 CSV、逐节点采样、`metrics.prom`、精简后的网关访问日志、goroutine 普查、CPU profile）。
- `repro-cpu-120rps/repro-r1-120rps/pprof-cpu.bin`：15 s CPU profile（原始产物，30 KB）。

后段的观测层证据目录：`<artifacts-root>/gateway-accept-timing-20261030\`（含 3 次真实运行、含观测层的新二进制、配对脚本）。内含：

- `bin/`：`gateway.exe`（含观测层，SHA-256 `93aabf37721c500ed5be7ec14be17ec6878c1ec306aff3569922eee404fa3857`）、`mock.exe`（与基线同哈希 `ae725904…`）、`loadgen.exe`（含建连时刻列，`2a4523feb2318046ba556a83827dbf095c452b1d4b8c14f5fb45d5e09ca6ddca`）。
- `run-paired-120rps/`：客户端 CSV + 精简网关日志（配对 1857 行）、`accept-timing.json`。
- `run-120rps-endpoint/`：一次独立运行，用于取 `/debug/accept-timing` 的聚合视图。
- `run-120rps/`：首次观测层运行（字段出现性验证）。
- `pair_accept_window.py` / `accept_window_stats.py`：两端配对与单侧统计脚本（**旧口径**，只读留档；本轮的新口径脚本已搬进仓库 `tests/tail-opt/pair_accept_window.py`）。

**本轮（复核轮）**的证据目录：`<artifacts-root>/gateway-accept-verify-20261030\`（新建，留存 75.2 MiB，预算上限 128 MiB）：

- `bin/`：本轮源码重建的 `gateway.exe` / `mock.exe` / `loadgen.exe`。
- `run-off/`、`run-on/`：观测关闭 / 开启各一轮 10000 请求回放，各留 `protocol.json`、`runs.json`、`run.json`、`gateway.json`、`verify-summary.json`、`measured/requests.csv`、`accept-timing.json`（紧凑核验摘要 + 客户端 CSV）。
- `smoke-small/off`、`smoke-small/on`：小样本（轨迹前 3 秒，64 请求）复跑，含完整网关日志与 `smoke-summary.json`。
- `small_smoke.py`：本轮的冒烟脚本。

本轮**未**删除任何既有实验数据；清理掉的只有本轮自己产生的东西：两次失败尝试的小样本目录，以及两轮完整回放里体积最大的原始网关日志与 Mock 日志（已先把核验结论固化进 `verify-summary.json`，随后用可恢复删除移出，属本轮自产、非既有证据）。**既有实验目录（`gateway-runtime-diagnosis-20261030`、`gateway-accept-timing-20261030`、`tail-stability-matrix-20261029`、`tail-boundary-source-20261029`）全部原样保留。**
