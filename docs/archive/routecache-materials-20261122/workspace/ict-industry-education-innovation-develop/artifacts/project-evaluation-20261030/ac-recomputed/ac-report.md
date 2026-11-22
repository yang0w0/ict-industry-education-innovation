# 直连基线（A）对当前网关（C）冻结 Mock 性能对照

本报告只描述下面写明的那一套仿真协议。它的结论**不能**外推到真实推理引擎、
其他后端参数、其他轨迹或其他负载档位。

## 1. 协议摘要

- 版本：Git HEAD `6d20fc388baf8169e16ac3b28a25598932c980fa`；工作区 有未提交修改，补丁与二进制 SHA-256 见 `protocol.json`。
- C 臂配置模板：`config\final.example.yaml`（SHA-256 `1f8a509b832bfd860185afbe31e37434127d692b98fdbefdb507741f25b6b01c`），外加下列已登记的标定：
  - server.listen -> the round's ephemeral loopback port
  - auth.api_keys / auth.admin_api_keys -> the local test keys (no real credential)
  - models -> one model named 'mock' with four endpoints on this round's four Mock ports
  - collector.metrics_label_filters -> [model_name=mock] (the Mock's -model-name is mock)
  - routing.max_concurrency_per_instance -> 512 (the Mock's own -max-inflight; the templates ship a demo placeholder)
  - routing.queue -> enabled / short 2048 / long 2048 / max_wait 2000ms / retry_interval 1ms (only when the template omits it)
  - routing.admission -> disabled (only when the template omits it; no admission rejection the direct arm cannot experience)
  - routing.input_isolation -> disabled (only when the template omits it)
  - cache.l2.driver -> memory (no Redis service exists in this local experiment; one gateway process, so the hit semantics are the same)
  - cache.l3 -> disabled and its environment placeholders removed (this round measures the L3-off main path)
- 后端：4 个 Mock，基础延迟 [438, 876, 438, 876] ms，每工作单位 9500000 ns，准入上限 512，批量曲线 weak；两臂同参数、同实例数、同资源限制。
- 负载：每臂每轮 10000 条正式请求，速率 [80.0] RPS，开环固定到达计划（轨迹 `at_ms`），并发上限 4096。
- 轨迹 SHA-256：`{'80': {'path': 'trace-80.jsonl', 'sha256': 'd021e9093cc3d1d1a69ddc562c2f49d706b9d75fc1575b2da63a1ea31fac9bf8', 'arrival': 'fixed open-loop schedule: at_ms = round(index * 1000 / rate)', 'request_bodies': 'frozen source records; only i / at_ms / warmup are rewritten'}}`；源轨迹 SHA-256：`07b74070a56f81ee7b138c6a607fd32e4b1d7c2d90e252f035edfda18a9877d8`。
- 阶段：预热（the complete frozen warm trace, concurrency 64, fully drained before the measured clock）与正式计量分离，预热不进入统计；排空 in-flight requests drain for 30s after the last dispatch。
- 判定：nearest-rank (the repository-wide convention)；client-side first non-empty content; the first byte is reported separately and never mixed in；same-request first-to-last content window divided by (completion_tokens - 1); cache replays are excluded；HTTP 200 and request_state=completed; failures stay in the denominator and are reported next to the latency。

## 2. 逐轮逐臂审计

| 轮 | 臂 | RPS | 计划 | CSV行 | 成功 | 失败 | 成功率 | 身份审计 | 响应ID | 日志配对 | 派发滞后P99 ms |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| 1 | direct_rr | 80 | 10000 | 10000 | 10000 | 0 | 100.00% | True | 0 | 0 | 0.98 |
| 1 | gateway_delivery | 80 | 10000 | 10000 | 10000 | 0 | 100.00% | True | 10000 | 10000 | 0.98 |
| 2 | direct_rr | 80 | 10000 | 10000 | 10000 | 0 | 100.00% | True | 0 | 0 | 0.99 |
| 2 | gateway_delivery | 80 | 10000 | 10000 | 10000 | 0 | 100.00% | True | 10000 | 10000 | 1.03 |
| 3 | direct_rr | 80 | 10000 | 10000 | 10000 | 0 | 100.00% | True | 0 | 0 | 0.98 |
| 3 | gateway_delivery | 80 | 10000 | 10000 | 10000 | 0 | 100.00% | True | 10000 | 10000 | 1.00 |

### 终态与失败分类

| 轮 | 臂 | RPS | 终态分布 | HTTP错误 | 连接拒绝 | reset | EOF | 超时 | 未知传输错误 | HTTP200但输出不完整 |
| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | direct_rr | 80 | {'completed': 10000} | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 1 | gateway_delivery | 80 | {'completed': 10000} | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2 | direct_rr | 80 | {'completed': 10000} | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2 | gateway_delivery | 80 | {'completed': 10000} | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | direct_rr | 80 | {'completed': 10000} | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | gateway_delivery | 80 | {'completed': 10000} | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## 3. 到达、吞吐与在途

| 轮 | 臂 | RPS | offered RPS | 实际派发速率 | 成功吞吐 RPS | 计划跨度 ms | 客户端在途(收尾) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | direct_rr | 80 | 80.01 | 80.01 | 80.01 | 124988 | 0 |
| 1 | gateway_delivery | 80 | 80.01 | 80.01 | 80.01 | 124988 | 0 |
| 2 | direct_rr | 80 | 80.01 | 80.01 | 80.01 | 124988 | 0 |
| 2 | gateway_delivery | 80 | 80.01 | 80.01 | 80.01 | 124988 | 0 |
| 3 | direct_rr | 80 | 80.01 | 80.01 | 80.01 | 124988 | 0 |
| 3 | gateway_delivery | 80 | 80.00 | 80.01 | 80.00 | 124988 | 0 |

## 4. TTFT（客户端首个非空正文，毫秒）

| 轮 | 臂 | RPS | 全体 n | P50 | P95 | P99 | 首字节P99(另报) | 精确命中 n/P99 | 合并 n/P99 | 本请求后端生成 n/P99 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| 1 | direct_rr | 80 | 10000 | 4172.11 | 7784.46 | 7785.37 | 7628.81 | 0/— | 0/— | 10000/7785.37 |
| 1 | gateway_delivery | 80 | 10000 | 4172.19 | 7785.28 | 7786.53 | 7630.31 | 0/— | 0/— | 10000/7786.53 |
| 2 | direct_rr | 80 | 10000 | 4172.39 | 7784.43 | 7785.41 | 7628.79 | 0/— | 0/— | 10000/7785.41 |
| 2 | gateway_delivery | 80 | 10000 | 4172.29 | 7785.47 | 7786.80 | 7630.53 | 0/— | 0/— | 10000/7786.80 |
| 3 | direct_rr | 80 | 10000 | 4172.22 | 7784.48 | 7785.38 | 7628.78 | 0/— | 0/— | 10000/7785.38 |
| 3 | gateway_delivery | 80 | 10000 | 4172.33 | 7785.51 | 7786.98 | 7630.60 | 0/— | 0/— | 10000/7786.98 |

## 5. TPOT（毫秒 / Mock 输出工作单位）

主生成口径只纳入**确有本请求后端生成且计时有效**的请求；缓存回放不计入生成统计，
也不把它的零值填进分母。

| 轮 | 臂 | RPS | 生成样本 n | 客户端TPOT P50/P95/P99 | Mock decode P50/P95/P99 | 缓存回放 n | 回放占比 |
| ---: | --- | ---: | ---: | --- | --- | ---: | ---: |
| 1 | direct_rr | 80 | 10000 | 19.171 / 19.202 / 19.216 | 19.437 / 19.469 / 19.482 | 0 | 0.00% |
| 1 | gateway_delivery | 80 | 10000 | 19.175 / 19.209 / 19.228 | 19.441 / 19.475 / 19.494 | 0 | 0.00% |
| 2 | direct_rr | 80 | 10000 | 19.172 / 19.199 / 19.213 | 19.439 / 19.466 / 19.480 | 0 | 0.00% |
| 2 | gateway_delivery | 80 | 10000 | 19.174 / 19.214 / 19.234 | 19.440 / 19.480 / 19.500 | 0 | 0.00% |
| 3 | direct_rr | 80 | 10000 | 19.173 / 19.199 / 19.215 | 19.440 / 19.465 / 19.482 | 0 | 0.00% |
| 3 | gateway_delivery | 80 | 10000 | 19.177 / 19.218 / 19.233 | 19.443 / 19.484 / 19.499 | 0 | 0.00% |

## 6. 生成子集的工作量对照（两臂是否可比）

| 轮 | 臂 | 生成样本 n | prompt_tokens P50/P95 | completion_tokens P50 |
| ---: | --- | ---: | --- | ---: |
| 1 | direct_rr | 10000 | 1469 / 2971 | 512 |
| 1 | gateway_delivery | 10000 | 1469 / 2971 | 512 |
| 2 | direct_rr | 10000 | 1469 / 2971 | 512 |
| 2 | gateway_delivery | 10000 | 1469 / 2971 | 512 |
| 3 | direct_rr | 10000 | 1469 / 2971 | 512 |
| 3 | gateway_delivery | 10000 | 1469 / 2971 | 512 |

## 7. 每节点请求量与后端在途

在途÷max_inflight 是准入槽占比，不是 GPU 利用率。

| 轮 | 臂 | RPS | 节点 | 请求数 | 平均在途 | 槽占比均值 | 后端 waiting 均值 ms |
| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |
| 1 | direct_rr | 80 | node-1 | 2500 | 262.51 | 51.27% | 8.01 |
| 1 | direct_rr | 80 | node-2 | 2500 | 318.00 | 62.11% | 8.01 |
| 1 | direct_rr | 80 | node-3 | 2500 | 262.83 | 51.33% | 8.00 |
| 1 | direct_rr | 80 | node-4 | 2500 | 318.59 | 62.22% | 8.00 |
| 1 | gateway_delivery | 80 | node-1 | 2717 | 292.28 | 57.09% | 8.59 |
| 1 | gateway_delivery | 80 | node-2 | 2234 | 283.71 | 55.41% | 7.13 |
| 1 | gateway_delivery | 80 | node-3 | 2745 | 289.41 | 56.53% | 8.95 |
| 1 | gateway_delivery | 80 | node-4 | 2304 | 286.82 | 56.02% | 7.28 |
| 2 | direct_rr | 80 | node-1 | 2500 | 262.41 | 51.25% | 8.01 |
| 2 | direct_rr | 80 | node-2 | 2500 | 317.77 | 62.06% | 7.99 |
| 2 | direct_rr | 80 | node-3 | 2500 | 262.77 | 51.32% | 8.00 |
| 2 | direct_rr | 80 | node-4 | 2500 | 318.69 | 62.24% | 8.01 |
| 2 | gateway_delivery | 80 | node-1 | 2732 | 289.85 | 56.61% | 8.49 |
| 2 | gateway_delivery | 80 | node-2 | 2215 | 282.51 | 55.18% | 7.21 |
| 2 | gateway_delivery | 80 | node-3 | 2737 | 292.86 | 57.20% | 9.00 |
| 2 | gateway_delivery | 80 | node-4 | 2316 | 286.37 | 55.93% | 7.36 |
| 3 | direct_rr | 80 | node-1 | 2500 | 262.45 | 51.26% | 8.01 |
| 3 | direct_rr | 80 | node-2 | 2500 | 317.98 | 62.11% | 8.00 |
| 3 | direct_rr | 80 | node-3 | 2500 | 262.76 | 51.32% | 8.00 |
| 3 | direct_rr | 80 | node-4 | 2500 | 318.47 | 62.20% | 7.99 |
| 3 | gateway_delivery | 80 | node-1 | 2604 | 280.49 | 54.78% | 8.51 |
| 3 | gateway_delivery | 80 | node-2 | 2290 | 290.94 | 56.82% | 7.30 |
| 3 | gateway_delivery | 80 | node-3 | 2810 | 286.68 | 55.99% | 8.82 |
| 3 | gateway_delivery | 80 | node-4 | 2296 | 296.28 | 57.87% | 7.38 |

## 8. 改善比例（(A − C) ÷ A），逐轮

| 轮 | RPS | TTFT P50 改善 | TTFT P95 改善 | TTFT P99 改善 | 生成TPOT P50 改善 | 生成TPOT P99 改善 | Mock decode P99 改善 | A失败率 | C失败率 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 80 | -0.00% | -0.01% | -0.01% | -0.02% | -0.06% | -0.06% | 0.00% | 0.00% |
| 2 | 80 | 0.00% | -0.01% | -0.02% | -0.01% | -0.11% | -0.10% | 0.00% | 0.00% |
| 3 | 80 | -0.00% | -0.01% | -0.02% | -0.02% | -0.09% | -0.09% | 0.00% | 0.00% |

逐轮结果之间不平均 P99。上表每格都是**同一轮内** A 与 C 的比值；
下表的“逐轮中位数”是这些**比值**的中位数，不是各轮 P99 的平均值。

- TTFT P99 逐轮改善比值：-0.01%, -0.02%, -0.02%；中位数 -0.02%。
- 生成 TPOT P99 逐轮改善比值：-0.06%, -0.11%, -0.09%；中位数 -0.09%。

## 9. 限制

- 结论只适用于本协议：Mock 后端参数、冻结轨迹、负载档位、两臂配置与缓存初始状态。
- TTFT 的单位是毫秒；TPOT 的单位是**毫秒 / Mock 输出工作单位**。Mock 输出工作单位、
  SSE 内容事件与真实 tokenizer token 是三个不同的量，不能互换，也不能当成真实模型 token 性能。
- 直连臂没有缓存、没有调度、没有亲和；这正是赛题 Baseline 的定义，因此两臂差异包含
  网关的**全部**已启用能力，不能归因到某一个单独杠杆。
- 直连臂的 Mock 不回传 request id，身份由 trace index 与固定目标保留；该臂的网关日志配对为空。
- 本轮没有真实推理上游；没有任何结论可外推到真机性能。
