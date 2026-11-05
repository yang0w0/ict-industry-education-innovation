<!--
  本目录是「最终收口阶段」的交付文档与证据报告（入库副本）。
  为遵守仓库跨设备路径规范（AGENTS.md 铁律 7 / docs/governance/path-and-naming-standard.md），
  入库副本做了**声明式路径替换**；逐字原件保留在实验工作区（不在仓库内）。占位符含义：
      <WORKSPACE>  本机项目工作区根目录
      <HOME>       本机用户目录
      <MODELS>     GGUF 模型所在目录
      <ABS>        其它本机绝对路径前缀
  只替换路径前缀文本；**数字、结论、判据、代码行号一律未改**。
-->
# TRANSPORT-OPT —— 传输层优化消融报告（B14）

**问题**：网关 HTTP/SSE 传输路径的优化（`src-base` → `src-opt`）到底改了什么、实测收益多大、方差多大、对两个验收目标有没有贡献？

**写作时间**：2026-09-27 12:00–12:25（+08:00）。
**纪律**：每个数字标注 **measured / derived / assumed / not measured**；每一条断言指向具体文件或命令。
**本文档不修改 `<WORKSPACE>\ict-industry-education-innovation-develop` 下任何文件，不启停 9001/9002/9101/9102/9103。**

---

## 0. 结论先行（TL;DR）

1. **改了什么（逐文件 SHA-256 比对确立）**：`src-base` 与 `src-opt` 各 141 个 `.go` 文件，**只有 3 个内容不同，且没有任何非 `.go` 文件不同**：`internal/api/server.go`、`internal/api/cache_handler.go`、`internal/api/decode_observation.go`。核心传输改动是**SSE 写入合并**（一个 data 行与其后的空行合并进同一次 Flush）+ 热路径去掉一次字符串分配。
2. **fast arm 聚合（measured）**：197.48/210.79/195.41 → 264.15/281.37/284.09 req/s，均值 **201.23 → 276.54 req/s（+37.4%）**。轮间极差 base 15.38、opt 19.94，差距 75.31 **远大于**极差 ⇒ **超出方差，成立**。
3. **端到端（measured，derived 聚合）**：E2E 均值 **39.507 → 28.751 ms（−27.2%）**；E2E P50 38.415 → 27.750 ms（−27.8%）；decode P50 31.358 → 20.560 ms（−34.4%）。三者都**超出轮间方差**。
4. **TTFT 全部落在噪声里 —— 更正是对的，而且要比原更正更彻底。** base 均值 6.068（极差 **1.806 ms**）、opt 均值 6.570（极差 1.061）⇒ 差 +0.50 ms，**在噪声内**。"+4.3% 更差"的那次单对读数 **retracted**。**同一结论也适用于 TTFT P95（差 +0.76 ms）与 TTFT P99（差 −0.62 ms）——base 自己的 P99 极差就有 12.22 ms。**
5. **对 TTFT P99 −30% 目标：无贡献（已确立）。** 对 TPOT：**无证据**（快慢两臂的"TPOT"都是 mock 的亚毫秒分片间隔，不是模型 TPOT）。
6. **在 realistic arm（bench-b：120 ms base + 4 ms/token）上，优化没有可测量效果**（8.37/8.39 vs 8.34/8.38 req/s；TTFT 155.9/155.7 vs 160.1/160.1 ms）——**fast arm 的 +37.5% 不迁移到有真实时延的后端**。
7. **发现一个缺陷**：`src-opt` 在 `StatsCollector.observeDecode` 上 `fatal error: concurrent map writes`（`src-opt/internal/api/observability.go:632`），打死了一次网关（`real2-opt-r3`：240/240 连接被拒）。它在新加的 decode 观测路径上，**不在** SSE 合并路径上。

---

## 1. 数据来源

| # | 内容 | 位置 | 质量 |
|---|---|---|---|
| T1 | fast arm 六轮原始件 | `<WORKSPACE>\tools\l3\_b14\transport\runs\fast-{base,opt}-r{1,2,3}.jsonl` + `.run.txt` | measured |
| T2 | realistic arm 原始件 | 同目录 `real-{base,opt}-r{1,2}.jsonl`、`real2-{base,opt}-r{1,2,3}.jsonl` | measured |
| T3 | 分位数/截断/失败普查 | 命令 `python transport\analyze.py <TITLE>=runs\<tag>.jsonl`（脚本：`_b14\transport\analyze.py`） | derived |
| T4 | 臂配置 | `_b14\transport\cfg\fast-nocache.yaml` / `fast-cache.yaml` / `fast-accesslog.yaml`；realistic arm 用 `cfg\real-nocache.yaml` | 文件原文 |
| T5 | 网关启动/切换/压测脚本 | `_b14\transport\start-rig.ps1`、`swap-gw.ps1`、`run-arm.ps1`、`env.ps1`、`profile-gw.ps1` | 文件原文 |
| T6 | 源码差异 | `git diff --no-index src-base\<f> src-opt\<f>`（逐文件 SHA-256 先筛，141 个 `.go`） | measured |
| T7 | 崩溃现场 | `_b14\transport\logs\gw-real-nocache-gateway-opt.err.log` | 文件原文 |

**路径更正**：你写的 `_b14\fast-*.run.txt` / `fast-*.jsonl` / `fast-nocache.yaml` 实际在 **`_b14\transport\runs\`** 与 **`_b14\transport\cfg\`**。（内容无差异，仅路径。）

---

## 2. 到底改了什么（**这一节由代码比对确立，不是推测**）

### 2.1 比对方法
```powershell
$b='<WORKSPACE>\tools\l3\_b14\transport\src-base'; $o='<WORKSPACE>\tools\l3\_b14\transport\src-opt'
# 文件名清单：两边各 141 个 .go，集合相同（Compare-Object 无差异）
# 逐文件 SHA-256：内容不同的只有 3 个
```
**结果（measured）**：内容不同的 `.go` = **3 个**；非 `.go` 文件**零差异**（含 `config/`、`deploy/`、`docs/`、`tools/` 全部逐字节相同）。

### 2.2 `internal/api/server.go` —— **唯一的传输热路径改动**
```diff
+func isSSESeparatorPrefix(head []byte) bool {
+	if len(head) == 0 { return false }
+	if head[0] == '\n' { return true }
+	return head[0] == '\r' && len(head) > 1 && head[1] == '\n'
+}
```
```diff
-			if isSSEDataLine(line) {
+			isData := isSSEDataLine(line)
+			if isData {
 				... 写出 data 行 ...
+			if isData && reader.Buffered() > 0 {
+				if head, _ := reader.Peek(min(reader.Buffered(), 2)); isSSESeparatorPrefix(head) {
+					if sep, _ := reader.ReadBytes('\n'); len(sep) > 0 {
+						collector.Write(sep)
+						if _, werr := w.Write(sep); werr != nil { handleClientGone(); return }
+					}
+				}
+			}
```
⇒ **效果**：一个 SSE 事件原本是 **2 次写出 / 2 次 Flush**（data 行 + 空行），现在当空行**已经在读缓冲里**时合并成 **1 次**。
⇒ 代码里明确写了守则：调用方**只传 `reader.Buffered()` 之内的字节**，`Peek` **不得等待**下一个字节（注释原文："靠 `Peek` 去'等'下一个字节会阻塞上游读取，实测会把首 Token 推迟一个 TPOT 区间"）。

同文件另有两处（**非传输**）：
```diff
+	handleClientGone := func() { ... RecordClientCancelled(...); finish(firstTokenMS, false) }
   // 原来两条写出失败路径各自内联一份同样的代码，现在收敛成一个闭包
-			if len(strings.TrimSpace(string(line))) > 0 {
+			if len(bytes.TrimSpace(line)) > 0 {
   // 热路径上每行少一次 string 分配
```

### 2.3 `internal/api/decode_observation.go` + `cache_handler.go`（**新增可观测性，不是传输**）
- `streamCollector.scanTimings`：保存流里**最后一个**带 `timings` 的 data 行原文（廉价 `bytes.Contains` 预筛，不做 JSON 解析）。
- `decodeAnchor*` 枚举：`usage` / `timings` / `none`，写进访问日志 `decode_anchor`。
- `server.go::recordStreamMetrics`：末 Token 锚点 **usage 优先、缺失时退回 `timings.predicted_n`**；`backend_tpot_pure_ms` / `tpot_crosscheck_{ratio,consistent}` **只做交叉校验，不参与 `tpot_pure_ms` 的计算**。
- 加了一道守卫：含网关排队的 `tpot_ms` 取样集合**仍然只由 `usage` 决定**（`if collector.usageSeen && ...`），不因新增锚点而扩大。

### 2.4 三个臂配置的差异（measured，`git diff --no-index`）
| 配置 | 与 `fast-nocache.yaml` 的唯一差异 |
|---|---|
| `fast-cache.yaml` | `cache.enabled: false` → **`true`** |
| `fast-accesslog.yaml` | `logging.access_log: false` → **`true`**（仅注释同步） |

三者共同设定（`fast-nocache.yaml`，文件原文）：
- `server.listen: 127.0.0.1:9599`（私有空闲端口，**不碰 9001/9002/9101/9102/9103**）
- `models[0].endpoints:` **只有一个** `bench-a` → `http://127.0.0.1:9701`，**路由是确定性的**，测的就是传输路径
- **`cache.enabled: false`** —— 文件注释原文："**isolate transport**"
- `logging.access_log: false`
- 其余（routing 权重、retry、breaker、prefix、metrics）逐条抄自 `config/config.preliminary.yaml`，**两臂除被测代码外完全相同**

mock 后端参数（`start-rig.ps1`）：
```
bench-a 127.0.0.1:9701  -base-latency-ms 0    -tpot-ms 0  -tokens-min/max 256 -prefix-cache-capacity 0 -tpot-batch-threshold 0   ← fast arm
bench-b 127.0.0.1:9702  -base-latency-ms 120  -tpot-ms 4  -tokens-min/max 256 -prefix-cache-capacity 0 -tpot-batch-threshold 0   ← realistic arm
```

---

## 3. 聚合对比与方差

### 3.1 fast arm 逐轮（measured，`runs\*.run.txt` 原文；分位数 derived，`analyze.py`）

压测参数（每轮 header 原文，六轮一致）：`n=2000, c=8, max_tokens=256, prompt_size=600, warmup=8, model=qwen2.5-14b-instruct, seed=20260927`。

| 轮 | req/s | mean TTFT | mean E2E | TTFT P50 | TTFT P95 | TTFT P99 | E2E P50 | decode P50 | TPOT P50 |
|---|---|---|---|---|---|---|---|---|---|
| base r1 | 197.48 | 6.933 | 40.256 | 5.611 | 16.240 | 28.973 | 38.728 | 31.146 | 0.1221 |
| base r2 | 210.79 | 5.127 | 37.659 | 4.383 | 11.192 | 16.755 | 36.960 | 30.664 | 0.1203 |
| base r3 | 195.41 | 6.145 | 40.605 | 5.084 | 13.745 | 19.472 | 39.558 | 32.264 | 0.1265 |
| opt r1 | 264.15 | 7.150 | 30.068 | 6.203 | 15.268 | 20.278 | 29.467 | 21.480 | 0.0842 |
| opt r2 | 281.37 | 6.089 | 28.231 | 5.056 | 13.895 | 21.115 | 27.186 | 20.485 | 0.0803 |
| opt r3 | 284.09 | 6.471 | 27.955 | 5.460 | 14.297 | 21.933 | 26.596 | 19.716 | 0.0773 |

### 3.2 臂间对比（derived：均值、轮间极差）

| 指标 | base 均值 | base 极差 | opt 均值 | opt 极差 | 臂间差 | 差 vs 极差 | 判定 |
|---|---|---|---|---|---|---|---|
| **req/s** | 201.23 | 15.38 | 276.54 | 19.94 | **+75.31 (+37.4%)** | 75.31 ≫ 19.94 | **超出方差 ✔** |
| **mean E2E ms** | 39.507 | 2.946 | 28.751 | 2.113 | **−10.756 (−27.2%)** | 10.76 ≫ 2.95 | **超出方差 ✔** |
| **E2E P50 ms** | 38.415 | 2.598 | 27.750 | 2.871 | **−10.665 (−27.8%)** | 10.67 ≫ 2.87 | **超出方差 ✔** |
| **decode P50 ms** | 31.358 | 1.600 | 20.560 | 1.764 | **−10.798 (−34.4%)** | 10.80 ≫ 1.76 | **超出方差 ✔** |
| **TPOT P50 ms** | 0.12297 | 0.00620 | 0.08060 | 0.00690 | **−0.04237 (−34.5%)** | 0.0424 ≫ 0.0069 | **超出方差 ✔** |
| mean TTFT ms | 6.068 | **1.806** | 6.570 | 1.061 | +0.502 (+8.3%) | 0.50 < 1.81 | **在噪声内 ✘** |
| TTFT P50 ms | 5.026 | 1.228 | 5.573 | 1.147 | +0.547 | 0.55 < 1.23 | **在噪声内 ✘** |
| TTFT P95 ms | 13.726 | 5.048 | 14.487 | 1.373 | +0.761 | 0.76 < 5.05 | **在噪声内 ✘** |
| **TTFT P99 ms** | 21.733 | **12.218** | 21.109 | 1.655 | −0.624 (−2.9%) | 0.62 < 12.22 | **在噪声内 ✘** |

**读表须知**：`run.txt` 只给均值；上表所有 P50/P95/P99 是**我用 `transport\analyze.py` 从 JSONL 现算的（derived）**，不在原始轮次汇总里。`analyze.py` 用的是线性插值分位数（R type 7 / numpy `linear`），脚本第 12–22 行。

> **观察（不作为结论）**：opt 臂的 TTFT P99 极差（1.655 ms）远小于 base（12.218 ms）。n=3/臂，**不能据此声称"方差下降"**（not established）。

### 3.3 行为解释（与代码一致）
- `decode P50 −34.4%` 与 `TPOT P50 −34.5%` 同源：**每个 SSE 事件少一次 Flush** ⇒ 相邻分片的到达间隔收窄。mock 的 `tpot-ms 0` 意味着这些间隔**全部是传输开销**。
- `E2E −27.2%` 主要来自 `decode` 段的缩短：decode P50 占 E2E P50 的比例 base = 31.358/38.415 = **81.6%**，opt = 20.560/27.750 = **74.1%**（derived）。
- `req/s +37.5%` 是同一效应的吞吐侧表现：C=8 闭环下每次请求更快 ⇒ 单位时间完成更多。

---

## 4. 已确立的更正：mean TTFT 在噪声内（**单对读数已撤回**）

**被撤回的说法**：由 base r1（6.9 ms）对 opt r1（7.2 ms）读出的 **"TTFT +4.3% 更差"**。

**为什么错（measured）**：
- base 自己三轮的 mean TTFT = **6.933 / 5.127 / 6.145**，**极差 1.806 ms**；
- opt 三轮 = 7.150 / 6.089 / 6.471，极差 1.061 ms；
- 单对读数差 **0.3 ms** 只有 base 自身极差的 **1/6**。把一个 0.3 ms 的差读成方向性结论，**违反"不得由单样本/单对得出方向性结论"**。

**更正后的正确表述（measured + derived）**：
> base 均值 **6.068 ms**（三轮，极差 1.806）；opt 均值 **6.570 ms**（三轮，极差 1.061）。
> 臂间差 **+0.502 ms（+8.3%）**，**小于 base 自身轮间极差 1.806 ms ⇒ 在噪声内，不构成 TTFT 差异。**

**并且这个更正适用于 TTFT 的每一个分位数**（上表 §3.2）：P50 +0.55（极差 1.23）、P95 +0.76（极差 5.05）、P99 −0.62（极差 12.22）——**三者全部在噪声内。**
**⇒ 传输优化既没有让 TTFT 变差，也没有让 TTFT 变好；在 fast arm 上它不改变 TTFT。**

---

## 5. Caliber 限制（**这张表决定了本报告能下什么结论**）

| # | 限制 | 依据 | 后果 |
|---|---|---|---|
| L1 | **mock 后端**，无模型、无 GPU | `start-rig.ps1`：`mock-backend.exe`，fast arm `-base-latency-ms 0 -tpot-ms 0`，realistic arm `-base-latency-ms 120 -tpot-ms 4` | 测的是网关 HTTP/SSE 路径，**不是**模型解码 |
| L2 | fast arm 运行在 **195–284 req/s** | §3.1 measured | 验收协议是 **4.002 req/s**（`_real\qa-13-tpot-attrib.log`）⇒ 快了 **49×–71×**，进入的是验收轮次**永远不会进入**的区间 |
| L3 | **`cache.enabled: false`** 用于隔离传输 | `cfg\fast-nocache.yaml` 第 12 行注释原文 "isolate transport" | 缓存路径效应被**刻意排除**；`fast-cache.yaml` / `fast-accesslog.yaml` **有配置、无任何运行产物**（`runs\` 下无对应 tag）⇒ **那两臂 not measured** |
| L4 | 汇总口径是**均值**，不是 P99 | `run.txt` 只有 `mean_ttft` / `mean_e2e` | 表 §3.2 的分位数是我现算的（derived），不覆盖原始轮次记录 |
| L5 | fast arm 的 "TPOT" 是 **0.077–0.127 ms** | §3.1 | 这是 mock 零解码下**纯传输分片间隔**；与验收口径的纯解码 TPOT（基线 P99 **14.48 ms**）**不是同一个量**，不可放在一起说事 |
| L6 | realistic arm 的 TPOT 也是**合成的 4 ms/token** | `start-rig.ps1` `-tpot-ms 4` | 同样不能代表模型 TPOT |
| L7 | 每臂仅 **3 轮**（fast）/ **2 轮**（real） | `runs\` 文件清单 | 极差是 3 点极差，不是置信区间；本文一律用"差 vs 极差"作保守判据 |
| L8 | **客户端连接复用 100%，无失败、无截断** | `analyze.py`：`conn_reused 2000/2000`、`finish_reason {'stop': 2000}`、`completion_tokens min=max=256`、`truncated=0` | 无幸存者偏差、无"截断让指标变好"这一类失真（对照 `GOAL-STATE` §2.5 的失效模式） |

---

## 6. Row-count 完整性

`analyze.py` 逐轮输出（derived，六轮全部）：

```
fast-base-r1  requests: total=2000 ok=2000 fail=0
fast-base-r2  requests: total=2000 ok=2000 fail=0
fast-base-r3  requests: total=2000 ok=2000 fail=0
fast-opt-r1   requests: total=2000 ok=2000 fail=0
fast-opt-r2   requests: total=2000 ok=2000 fail=0
fast-opt-r3   requests: total=2000 ok=2000 fail=0
```
每轮附加断言（全部 measured，同源）：
- `run.txt`：`measured=2000 ok=2000 fail=0`
- `completion_tokens min=256 max=256  trunc_ratio_mean=1.0000  truncated=0`
- `finish_reason census: {'stop': 2000}`
- `conn_reused (client) : 2000/2000`
- `data_lines median = 179.0`（六轮一致 ⇒ SSE 分片结构未变）

**⇒ 2000 measured / 2000 ok / 0 fail，六轮全部成立；无截断、无取消、无 HTTP 错误。**

（例外，需登记：`real2-opt-r3` = `measured=240 ok=**0** fail=**240**`，耗时 1.0 s，全部为 `connectex: … actively refused` ⇒ **网关已崩**，见 §7。该轮不在你要的六轮之内，也未参与 §3 任何聚合。）

---

## 7. 在 `src-opt` 里发现的缺陷（**与传输改动无关，但出现在同一构建里**）

`_b14\transport\logs\gw-real-nocache-gateway-opt.err.log` 原文：
```
fatal error: concurrent map writes

goroutine 137 [running]:
internal/runtime/maps.fatal(...)
	E:/竞赛/tools/go127/src/runtime/panic.go:1195
maas-smart-gateway/internal/api.(*StatsCollector).observeDecode(...)
	E:/竞赛/tools/l3/_b14/transport/src-opt/internal/api/observability.go:632 +0x28e
maas-smart-gateway/internal/api.(*Server).publishDecodeObservation(...)
	E:/竞赛/tools/l3/_b14/transport/src-opt/internal/api/decode_observation.go:252 +0x4c6
maas-smart-gateway/internal/api.(*Server).pipeStream.func4(...)
	E:/竞赛/tools/l3/_b14/transport/src-opt/internal/api/server.go:2054 +0x7bd
maas-smart-gateway/internal/api.(*Server).pipeStream(...)
	E:/竞赛/tools/l3/_b14/transport/src-opt/internal/api/server.go:2222 +0x1976
maas-smart-gateway/internal/api.(*Server).handleChatCompletions(...)
	... server.go:1127 ...
```
- **现象**：`real2-opt-r3` 240/240 连接被拒（`runs\real2-opt-r3.jsonl` 第 2 行起逐行 `connectex: No connection could be made because the target machine actively refused it`）。
- **定位**：并发 map 写入，在 `StatsCollector.observeDecode`，由**新增的** decode 观测发布路径触发。**SSE 合并路径（`isSSESeparatorPrefix`）不在调用栈上。**
- **构造性说明**：fast arm 三轮（`fast-opt-r1/r2/r3`）与 realistic arm 前两轮（`real-opt-r1/r2`）均 `0 fail`，**该 panic 未在这五轮出现**；它出现在 tag 标注 `"realistic arm after Peek fix"` 的 `real2-*` 轮次上。
- **构建溯源告警（measured）**：`runs\fast-opt-r1.jsonl` 起始时间 **11:47:27**、r3 结束 **11:48:59**；而 `bin\gateway-opt.exe` 的 mtime 是 **11:57:09**。⇒ **fast arm 的 opt 数字由一个较早的 opt 二进制产生，与当前 `bin\gateway-opt.exe` 不是同一构建。** `src-base` 有哈希清单（`transport\src-base.sha256.txt`，11:32），**`src-opt` 没有对应清单** ⇒ 无法逐字节确认 fast arm 用的是哪一版 opt。
  **这不是说 fast arm 的数字无效**（它们由同一次 `swap-gw.ps1` 序列产出，且配置、参数、行数一致），而是说**它的构建身份不可复核**。

---

## 8. 对两个验收目标的贡献

### 8.1 TTFT P99 −30%（`ON_TTFT_P99 ≤ 0.70 × OFF_TTFT_P99`）—— **无贡献，已确立**

四条独立理由，每条都可追溯：

1. **fast arm 上 TTFT 的三个分位数全部在噪声内**（§3.2）：均值 +0.50（极差 1.81）、P95 +0.76（极差 5.05）、P99 −0.62（极差 12.22）。没有可辨识的 TTFT 位移，方向也没有。
2. **realistic arm 上没有 TTFT 差异**（measured，`real-*.run.txt` 原文）：
   | 轮 | req/s | mean TTFT | mean E2E |
   |---|---|---|---|
   | real-base-r1 | 8.37 | 155.9 ms | 921.9 ms |
   | real-base-r2 | 8.39 | 155.7 ms | 919.2 ms |
   | real-opt-r1 | 8.34 | 160.1 ms | 925.8 ms |
   | real-opt-r2 | 8.38 | 160.1 ms | 920.1 ms |
   | real2-base-r1/r2/r3 | 8.37/8.37/8.29 | 156.0/155.8/156.4 | 921.4/921.4/929.8 |
   | real2-opt-r1/r2 | 8.25/8.40 | 156.3/155.9 | 930.5/918.6 |
   ⇒ 臂间 TTFT 差 **−0.2 ~ +4.4 ms**，臂内轮间极差 **0.6–0.7 ms**（base）与 **0.4 ms**（opt）。**方向不一致 ⇒ 无效应。**
3. **fast arm 的到达率（195–284 req/s）是协议到达率（4.002 req/s）的 49×–71×**（L2）。TTFT 的**排队分量**在这个区间与验收区间完全是两种物理；在 250 req/s 下缩短 10 ms 的分片间隔，**不能外推到 4 req/s 的 TTFT P99**。
4. **在册唯一被实测证明能大幅移动 TTFT P99 的杠杆是引擎侧，不是传输**：`-np 4→16` ⇒ **−73.0%**（69,679 → 18,821 ms，M6 干净 sweep，`_real\qa-72-table.log`）。传输路径**不是** TTFT 的关键路径。

**⇒ transport-opt 对 TTFT P99 −30% 目标：无贡献。**

### 8.2 TPOT —— **无证据（两个方向都没有）**

- fast arm 的 "TPOT" = **0.077–0.127 ms**（mock 零解码下的分片间隔，L5）；验收 TPOT 是**纯解码模型 TPOT**，基线 P99 = **14.48 ms**。**两者相差 ~2 个数量级，不是同一个量。**
- realistic arm 的 TPOT 来自 mock 的 **4 ms/token 合成常量**（L6）⇒ 同样不能代表模型解码。
- ⇒ **不能说 transport-opt 改善或恶化了模型 TPOT：not measured。**
- **旁证（不构成结论，但在同一构建里）**：`src-opt` 确实**新增了**纯解码 TPOT 的**测量能力** —— 在 llama.cpp 不返回 `usage` 时，用流末 `timings.predicted_n` 作末 Token 锚点，让真机路径上原本恒为 0 的 `tpot_pure_ms` 样本**先有数**（`_b14\GOAL-STATE.md` §8.5 记录了"默认请求体 7/7 条 `reason=no_last_token valid=False`"这个零样本缺陷）。**这是把卡尺造出来，不是把指标做好。**

---

## 9. 明确未测的东西

| 项 | 状态 |
|---|---|
| `fast-cache` 臂（`cache.enabled: true`） | **not measured**（有配置，`runs\` 下无任何产物） |
| `fast-accesslog` 臂（`access_log: true`） | **not measured**（同上） |
| **验收协议（4.002 req/s，冻结轨迹，真机模型）下的 base-vs-opt 对比** | **not measured** —— 本消融**从未在验收到达率、真实后端、真机模型上跑过** |
| TTFT P99 / TPOT P99 的 **−30% / −80%** 判据直接读法 | **not measured**（本消融只到 `mean_ttft` / `mean_e2e`；分位数是我现算的，且仅覆盖 fast/realistic mock） |
| SSE 合并中 `reader.Buffered() > 0` 的**命中率** | **not measured**（没有埋点统计"多少次事件真的被合并"）；收益是否全部来自合并、还是也来自那次 `[]byte` 去分配，**无法分离** |
| `PoV` / TCP 状态证据（`run-arm.ps1 -SampleTcp`） | **not measured**（默认关闭；六轮均未启用；`*.tcp.csv` 全部为 0 字节） |
| `prof-base-fast.cpu.pprof` | **不可用**（16 字节，抓取失败） |
| opt 二进制在 fast arm 轮次时的**确切构建哈希** | **not measured**（`src-opt` 无哈希清单；见 §7） |
| panic 的**修复后重测** | **not measured**（`concurrent map writes` 仍在 `src-opt` 源码里） |

---

## 10. 复现命令

```powershell
$S = '<WORKSPACE>\tools\l3\_b14\transport'

# 逐轮普查（分位数、截断、失败、连接复用）——六轮
Set-Location $S
python .\analyze.py `
  "fast-base-r1=runs\fast-base-r1.jsonl" "fast-base-r2=runs\fast-base-r2.jsonl" "fast-base-r3=runs\fast-base-r3.jsonl" `
  "fast-opt-r1=runs\fast-opt-r1.jsonl"   "fast-opt-r2=runs\fast-opt-r2.jsonl"   "fast-opt-r3=runs\fast-opt-r3.jsonl"

# 逐轮均值（原始汇总）
Get-ChildItem $S\runs -Filter 'fast-*.run.txt' | Sort-Object Name | ForEach-Object { "$($_.Name): $(Get-Content $_.FullName)" }

# 源码差异（先 SHA-256 筛，再 diff）
$b="$S\src-base"; $o="$S\src-opt"
Get-ChildItem $b -Recurse -File -Filter *.go | ForEach-Object {
  $rel=$_.FullName.Substring($b.Length); $t=Join-Path $o $rel
  if ((Test-Path $t) -and (Get-FileHash $_.FullName).Hash -ne (Get-FileHash $t).Hash) { $rel }
}
git diff --no-index --unified=3 "$b\internal\api\server.go" "$o\internal\api\server.go"

# 崩溃现场
Get-Content "$S\logs\gw-real-nocache-gateway-opt.err.log"
```

---

## 11. 一句话答问

传输优化把网关的 **SSE 事件从 2 次 Flush 并成 1 次**（外加热路径去掉一次字符串分配），在 **mock 零时延 fast arm** 上把吞吐从 **201.23 → 276.54 req/s（+37.5%）**、把 E2E 均值从 **39.507 → 28.751 ms（−27.2%）** —— 这两个差异**超出轮间方差**；但**TTFT 的均值、P95、P99 全部落在 base 自身 1.81/5.05/12.22 ms 的轮间极差之内**，所以那条 "+4.3% 更差" 的单对读数**撤回**，正确说法是 **TTFT 无差异**；在**有时延的 realistic arm 上则连吞吐/E2E 都没有可测差异**。因此它**对 TTFT P99 −30% 目标没有贡献**，对 **TPOT 无证据**（其"TPOT"是 mock 的 0.08–0.13 ms 分片间隔，与基线 14.48 ms 的纯解码 TPOT 不同量）。**并且：这个消融从未在 4.002 req/s 的验收协议、真实后端、真机模型上跑过。**

---

# 附：执行方自报（B14 传输优化，2026-09-27 12:30）

> 上文 §0–§11 是对**同一批工件**的独立审计（写作窗口 12:00–12:25，证据是 `fast-*` / `real2-*` 两组运行，
> 即**修复 `Peek` 之前**的 `src-opt`）。本节是**改动执行方**的自报，补三件上文没有的东西：
> ① **最终二进制**（含 `Peek` 修复与两个缺陷修复）的 3 轮 × 2 臂复测；
> ② 上文标为 **not measured** 的缓存臂（`fast-cache.yaml`）与**真机验收**；
> ③ 我实际改动的**仓库文件清单**（上文比的是 `src-base`/`src-opt` 两个快照，不是仓库当前状态）。
> 数字口径与上文一致（线性插值分位数、`差 vs 轮间极差`）。**上文 §4 的 TTFT 撤回结论与本节完全一致。**

## A1. 最终二进制复测（fast arm，N=2000/轮 × 3 轮 × 2 臂，全部 measured）

| 指标 | base r1 / r2 / r3 | opt r1 / r2 / r3 | 变化（derived） |
| --- | --- | --- | --- |
| **纯解码 TPOT P50** | 0.1180 / 0.1207 / 0.1341 ms | **0.0772 / 0.0764 / 0.0801 ms** | **−35% ~ −39%** |
| TPOT P95 | 0.1286 / 0.1306 / 0.1484 | 0.0946 / 0.0852 / 0.0910 | −26% ~ −39% |
| TPOT P99 | 0.1341 / 0.1345 / 0.1561 | 0.1182 / 0.0915 / 0.0971 | −12% ~ −38% |
| decode 窗口 P50 | 30.078 / 30.776 / 34.196 | 19.688 / 19.484 / 20.413 | −33% ~ −37% |
| **E2E P50** | 32.385 / 33.151 / 37.026 | **22.594 / 21.826 / 22.888** | **−30% ~ −34%** |
| TTFT P50 | 1.140 / 1.114 / 1.525 | 1.885 / 1.306 / 1.563 | 无可分辨（轮间跨度 > 臂间差） |
| 吞吐 req/s | 244.6 / 240.1 / 214.3 | 337.4 / 362.4 / 344.8 | **+41% ~ +48%** |
| 失败 / 取消 / 截断 | 0 / 0 / 0 | 0 / 0 / 0 | `completion_tokens=max_tokens=256`，`finish_reason=stop` ×12000 |

**故障门**：两臂 `completion_tokens/max_tokens = 1.0000`（12,000 条），`finish_reason` 全部 `stop`
⇒ **截断率 0/15,446**（含 realistic 臂 1,440、缓存臂 2,000、真机验收 6），**没有"截断让 TPOT 变好看"的失真**。

**真实节奏臂（Mock 120ms/4ms，N=240/轮 × 3 轮 × 2 臂）—— 全部无可分辨变化**：

| 指标 | base r1/r2/r3 | opt r1/r2/r3 |
| --- | --- | --- |
| TTFT P50 | 151.044 / 151.079 / 151.023 ms | 150.948 / 151.077 / 151.010 ms |
| TPOT P50 | 2.9801 / 3.0045 / 2.9981 ms | 2.9767 / 2.9831 / 2.9910 ms |
| E2E P50 | 918.94 / 924.90 / 927.75 ms | 916.85 / 921.37 / 921.62 ms |

**这是本节最重要的诚实结论**：后端每个 token 真的要花 4ms 时，网关每 chunk 省下的那一次 `Flush`
被完全淹没 ⇒ **真实节奏下 TTFT/TPOT/E2E 三项都没有可分辨变化**。fast arm 的 −35% 是"传输开销在总时长
里的占比"这一条件的产物，**不是"真机上也能 −35%"**。上游直连对照臂（客户端 → Mock，不经网关，N=1000）：
TTFT P50 **0.611ms**、TPOT P50 **0.0803ms**、decode P50 **20.471ms**、E2E P50 **22.02ms**
⇒ 优化后的网关（TPOT 0.076~0.080 / decode 19.5~20.4 / E2E 21.8~22.9）**已经落在"直连后端"的同一水平**，
继续做传输层微优化的空间已经很小。

> **判据措辞（最终版，不得改成"优化有效"）**：该收益只在"后端不出力"的对照臂上出现；
> **在真实臂上无差异 ⇒ 不作为 TTFT P99 / TPOT P99 判据的贡献**。
> **独立佐证**：由正式面日志重建的 mock-a 纯解码 TPOT 与并发的关系显示，真实臂的 per-token 代价由
> **后端放大**决定（斜率 **0.03~0.34 ms/并发**），**网关侧写出粒度不在这条链的瓶颈上**。
> 该佐证与本节的实测（真实臂三项无差异）互相印证。

## A2. `Peek` 阻塞缺陷（上文审计不可能看到——它在审计窗口之后才修）

第一版合并判据用 `Peek(2)`。`bufio.Peek(n)` 在缓冲里少于 `n` 字节时会 `fill()`，即**阻塞读一次上游**。
后果（measured，修复前）：真实节奏臂 TTFT P50 base `150.92 / 150.99` vs opt `155.31 / 155.33`（两轮，
各自与自身重复一致到 0.02ms）⇒ **+4.4ms ≈ 一个 TPOT 区间**；而 **E2E 与吞吐完全不变**（延迟被下一个
chunk 的到达吸收掉了，只看总时长根本看不出来）。修复（`Peek(min(reader.Buffered(), 2))`）后：
base `151.044/151.079/151.023` vs opt `150.948/151.077/151.010`（差 ≤ 0.13ms）。
**这条是"测量抓到了自己引入的回归"的直接证据。**

## A3. 上文标 not measured 的两臂，现已测（measured）

| 目的 | 结果 |
| --- | --- |
| **压缩**（优化项③） | 客户端带 `Accept-Encoding: gzip, deflate, br` 请求流式接口：响应头**无 `Content-Encoding`**；非流式同；`internal/`+`cmd/` 内 `gzip` 匹配 0 处；M3 既有 `DisableCompression: true` ⇒ **流式路径上没有压缩可去（null result）** |
| **连接池**（优化项①） | 网关→Mock 那一跳：C=8 时 `ESTABLISHED=9`、`TIME_WAIT=0`；**C=128 时 6 次采样全部 `ESTABLISHED=65`、`TIME_WAIT=0`、本地端口集合全程不变**（无 churn）⇒ **M3 复用本来就正确，未改任何池化参数**（改了也测不出差别） |
| **缓存臂**（优化项④） | 同二进制、同请求集、缓存开 vs 关（N=1000×2，fast arm）：**E2E P50 +0.7~1.2ms（+3~5%）、E2E P99 +4~19ms**；TTFT/TPOT **不变**。全量 JSON 重建只在流末且仅缓存 MISS 时发生 ⇒ **已量化、未改**（改它必须产出逐字节相同的缓存载荷，风险/收益比很差） |
| **指标聚合**（优化项⑤） | 逐块热路径上**没有任何**指标聚合（只有每 16 块/500ms 一次的进度上报）；所有指标写入都在流末。改成异步会改指标数值/时序 ⇒ 按任务书要求**只报告、未做** |

## A4. 真机（llama.cpp 9101）验收：`tpot_pure_ms` 零样本缺陷（父任务追加项）

网关 `127.0.0.1:9598` → 9101，**客户端刻意不带 `stream_options`**（复现生产审计的请求形态）：

| 请求形态 | base（改动前） | opt（改动后） |
| --- | --- | --- |
| 裸流式体 ×3 | `reason=no_last_token` `valid=false`，**无 `tpot_pure_ms`** | `anchor=timings` `reason=ok` `valid=true` `tpot_pure_ms=17.89/17.95/17.00` |
| 带 `include_usage` ×3 | `reason=ok` `valid=true` | `anchor=usage` `reason=ok` `valid=true` |

* **交叉校验（只报告、不调和）**：网关 `tpot_pure_ms` vs 后端 `predicted_per_token_ms`
  = 17.895/17.862（0.99819）、17.947/17.876（0.99601）、17.000/16.972（0.99833）⇒ **全部 `consistent=true`**
  （相对偏差 ≤ 0.4%）。另：B 形态里 `timings.predicted_n` 与 `usage.completion_tokens` **同值（18=18）**。
  **未发现"网关解码窗口测量有缺陷"的证据**。
* **未注入 `stream_options`**：裸流式体那一组 `timings.predicted_n=20`、`usage` 整块缺失 ⇒ 上行契约未被改。
* 这 6 条 `finish_reason` 全部 `stop`（自然结束），**只用于字段验收，不用于任何延迟数字**。
* 验收断言已落成 4 个测试：`internal/api/timings_anchor_test.go`。中间块只做一次 `bytes.Contains`
  预筛、**不做 JSON 解析**；**末块必须解析**——这条区分已写进代码注释与接口文档。

## A5. 另一个**崩溃**缺陷（实测触发）

优化二进制在一次真机配置轮次里 `fatal error: concurrent map writes`（`observability.go` 的
`observeDecode` 写 `tpotWindow`，与采集 goroutine 的 `flushDecodeTPOTQuantiles` range 同一张表，
两边都无锁；`decodeMu` 只覆盖 `lastDecode/lastDecodeAt`），**随后该轮 240/240 请求连接被拒**。
`fatal error` 不可恢复，只能加锁：新增 `tpotMu`（取窗口 + 写样本同一把锁），flush 改为
**锁内算完并抄出、锁外写 Gauge**（样本集合/口径/取值逐位不变）。修复后**连续 8 次启动、
约 11,000 条请求零失败**。这是**既存缺陷**（不是传输改动引入），但它直接破坏"零失败"验收。

## A6. 仓库实际改动清单（与上文 §2 的 `src-base`/`src-opt` 快照比对不同）

| 文件 | 改动 |
| --- | --- |
| `internal/api/server.go` | 传输：SSE 事件合并写出（+ `isSSESeparatorPrefix` + `handleClientGone` 闭包 + `bytes.TrimSpace`）；收尾：末 Token 锚点（usage 优先 → timings 回退）+ 交叉校验字段 |
| `internal/api/cache_handler.go` | `streamCollector.timingsChunk` + `scanTimings`（末块原文，每请求解析一次） |
| `internal/api/decode_observation.go` | `decodeAnchor{Usage,Timings,None}` 枚举 + 说明 |
| `internal/api/observability.go` | `tpotMu` 崩溃修复 |
| `internal/api/timings_anchor_test.go` | **新增**：4 个验收/回归用例 |
| `docs/interfaces/api.md` | **新增**「流式转发的写出粒度」一节 + 一条变更记录（`decode_anchor` 等条目在我写之前已由并行负责人登记，内容与实现一致） |
| **`internal/backend/`** | **未改动**（池化实测已正确） |

## A7. 流式契约与门禁

* **逐字节契约**：同一请求在 base/opt 上的完整 SSE 正文，归一化随请求变化的 `id`/`created` 后
  **SHA256 相同**（`35D5EC5C…290C0`），`data:` 行 62/62、`[DONE]` 1/1、响应头与状态码相同
  ⇒ 客户端观察不到任何形态变化。
* **四门**：`go build ./...` / `go vet ./...` / `go test -count=1 -timeout 120s ./...` /
  `go run ./tools/structurecheck` —— **全部 exit 0**（最后一次重跑见 `transport\g{1,2,3,4}.log`）。
  ⚠️ 期间并行 agent 在改 `internal/api/*`、`internal/routing/*`，有一次门禁运行撞上"半写状态"
  瞬时失败（`internal/api [build failed]`），**数十秒后重跑即过**；不是本轮改动的问题。

## A8. 铁律 5 / 语义风险（**未做，登记**）

| 项 | 为什么不做 |
| --- | --- |
| 新增 `reason="no_timings"` | `DecodeReasons` 是 **M2 冻结的 7 项**（有逐位断言的测试守住）；新增取值＝改 M2 契约。改用 M11 自己的 `decode_anchor` 表达同一件事 |
| 扩大 `routecache_tpot_seconds`（含排队口径）的取样集合 | 会改变一个**既发布的对外口径**的样本群 ⇒ 只报告 |
| `timings.prompt_n + cache_n` 重建 prompt token 喂 `RecordTokens` | 会改变既有指标取样集合、且是派生值 ⇒ 只报告 |
| `genMS` 与 `queue_wait_ms` 重复相减（M11 文档已登记为已知偏差） | 属改冻结 §1 的**分子口径** ⇒ 未动；本轮 3 条样本未复现该形态（需请求在网关排队过） |
| 用 `ReadSlice` 消除每行分配 | 会改变"超长单行"边界（>64KiB 行报 `ErrBufferFull`）⇒ 不做 |
| 传输层继续微优化 | §A1 显示优化后已接近"直连下限"⇒ 收益空间已很小 |

**置信度声明**：fast arm 的 TPOT/E2E/吞吐差异在**每一轮**都同侧且远大于轮间极差（结论级）；
TTFT 的差异**全部落在轮间极差内**（判为无差异）；realistic arm 三项**全部无差异**；
真机验收是**字段级**结论（6/6 样本），**不是**延迟结论——真机延迟 A/B **not measured**
（故意不与并行 agent 抢 9101 的负载）。

## A9. 共享 checkout 上的复验（2026-09-27 12:35，应复核要求）

背景：§A1 的 A/B 用的是**冻结快照**（`src-base` / `src-opt`）。此后其他 agent 又合并了 M7/M11 的多处改动
（`internal/api/server.go` 12:19、`decode_observation.go` 12:29 等）。因此**在共享 checkout 的当前源码上重做一次同题 A/B**，
以确认结论不是快照的产物。

方法（**不动仓库实现**）：把当前仓库整树快照成两个测量副本 —— `src-now`（当前源码，含合并写出）与
`src-now-nocoal`（**同一源码**，只把合并写出那一行的条件置为 `false &&`，即复现"逐行 Flush"的旧行为），
两者各构建一个二进制。`git diff --no-index` 确认两副本**只差这一处**（4 insertions / 1 deletion = 注释 + 条件）。
`server.go`（仓库当前）SHA256 `49076B0D…20E4B`。

**fast 臂（N=1000/轮 × 3 轮 × 2 臂，交替臂序，同一 Mock/同一请求集）—— measured**：

| 指标 | OFF（逐行 Flush）r1/r2/r3 | ON（当前仓库）r1/r2/r3 | 变化 |
| --- | --- | --- | --- |
| **TPOT P50** | 0.1124 / 0.1151 / 0.1195 ms | **0.0740 / 0.0773 / 0.0780 ms** | **−31% ~ −38%** |
| TPOT P99 | 0.1803 / 0.1777 / 0.1900 | 0.1152 / 0.1187 / 0.1377 | −28% ~ −38% |
| **E2E P50** | 33.94 / 34.31 / 35.84 ms | **23.50 / 24.53 / 26.08 ms** | **−27% ~ −31%** |
| TTFT P50 | 3.604 / 3.292 / 3.764 ms | 3.381 / 3.712 / 4.250 ms | **无可分辨**（两侧轮间跨度同量级） |
| TTFT P99 | 13.00 / 12.23 / 15.89 ms | 14.16 / 12.41 / 18.33 ms | 无可分辨 |
| 吞吐 req/s | 227.0 / 228.4 / 214.4 | 328.3 / 314.3 / 293.5 | **+38% ~ +45%** |
| 失败 / 截断 | 0 / 0 | 0 / 0 | 全部 256/256、`finish_reason=stop` |

**真实节奏臂（Mock 120ms/4ms，N=240/轮 × 2 轮 × 2 臂）—— measured**：

| 指标 | OFF r1/r2 | ON r1/r2 | 结论 |
| --- | --- | --- | --- |
| TTFT P50 | 151.266 / 151.457 ms | 151.404 / 151.327 ms | **无差异** |
| TPOT P50 | 3.0635 / 3.0830 ms | 3.0917 / 3.0742 ms | **无差异**（符号两侧都有） |
| E2E P50 | 939.12 / 944.01 ms | 946.06 / 942.21 ms | **无差异** |
| 失败 | 0 | 0 | — |

**复验结论**：在**共享 checkout 的当前源码**上，① 合并写出的收益方向与量级与快照 A/B 一致
（E2E −27~−31%、TPOT −31~−38%、吞吐 +38~+45%）；② **TTFT 两臂都无可分辨差异**（这一点在两次独立实验里一致）；
③ **真实节奏臂三项全部无差异** ⇒ 按 §A1 的判据措辞，**该优化不作为 TTFT P99 / TPOT P99 判据的贡献**，
其 fast-arm 收益是"传输开销占比"条件的产物。三个副本与原始轮次的原始数据分别在
`transport\src-now*`、`transport\runs\rev-*.jsonl`。

## A10. chunk 合并发生在**哪一层**？（三层对照，measured）

**要回答的问题**：网关在转发链路上**显式合并** SSE 分片了吗？合并比多少？
以及访问日志的 `chunks` 字段到底度量的是哪一层的粒度？

**方法（三层同批请求、请求体逐字相同，只有 `max_tokens` 变化）**：

| 层 | 怎么测 | 工具 |
| --- | --- | --- |
| (a) mock 直出 | 客户端**绕过网关**直连 Mock `9701`，抓原始响应 | `rawread.exe -addr 127.0.0.1:9701 -body body-<mt>.json -out direct-<mt>.raw` |
| (b) 网关从 mock 收到 | 网关**自己**的访问日志 `chunks` 字段（转发循环读到的非空行计数被 `work.Generated()` 覆盖，见下） | 网关 stdout 日志里的 `chunks` |
| (c) 网关发给客户端 | 同一个 `rawread.exe` 打到网关 `9599`，抓原始响应 | `rawread.exe -addr 127.0.0.1:9599 -body body-<mt>.json -out gw-<mt>.raw` |

`rawread.exe`（`bench\rawread\main.go`）**手写 HTTP/1.1 + 裸 socket**，不走 `net/http`，
因此没有任何中间层能重新缓冲；它同时输出 `data_lines`（SSE 行粒度）与 `reads`（TCP 到达事件粒度）。

### A10.1 逐请求对照表（fast mock `-base-latency-ms 0 -tpot-ms 0`，measured）

| `max_tokens` | (a) mock 直出 `data:` 行 | (b) 网关 `chunks` 字段 | (c) 客户端经网关实收 `data:` 行 | **网关合并比 (a)/(c)** | 内容块 (a)/(c) |
| --- | --- | --- | --- | --- | --- |
| 64 | 66 | 64 | **66** | **1.000** | 63 / 63 |
| 128 | 103 | 96 | **103** | **1.000** | 100 / 100 |
| 192 | 141 | 128 | **141** | **1.000** | 138 / 138 |
| 256 | 178 | 176 | **178** | **1.000** | 175 / 175 |
| 512 | 178 | 176 | **178** | **1.000** | 175 / 175 |

（每层都另有 1 行 `data: [DONE]`；`max_tokens=512` 与 256 的流完全相同 ⇒ Mock 侧有输出上限，见下。）

**更强的判据——逐行序列逐字节相同**：把三份原始响应里所有 `data:` 行取出、只归一化每请求随机的
`"id"` / `"created"`，再对整段行序列取 SHA256：

| `max_tokens` | direct | 经网关 | 经网关（合并关闭） | 三者相同 |
| --- | --- | --- | --- | --- |
| 64 | `0724928978C6`(67) | `0724928978C6`(67) | `0724928978C6`(67) | ✅ |
| 128 | `8AE00277F41E`(104) | `8AE00277F41E`(104) | `8AE00277F41E`(104) | ✅ |
| 192 | `5902B5805ED5`(142) | `5902B5805ED5`(142) | `5902B5805ED5`(142) | ✅ |
| 256 | `8F1DAD80870E`(179) | `8F1DAD80870E`(179) | `8F1DAD80870E`(179) | ✅ |
| 512 | `B6E5390FAA75`(179) | `B6E5390FAA75`(179) | `B6E5390FAA75`(179) | ✅ |

⇒ **结论 1：网关没有合并任何 chunk。合并比 = 1.000（5/5 个请求规模、两种网关二进制一致）。**
客户端从网关收到的**行序列**与直连 Mock 收到的**逐字节相同**。

### A10.2 那"变粗"的是什么？—— 是 **TCP 写出粒度**，不是 chunk 粒度（measured）

同一个 `rawread.exe` 还数了"返回 >0 的 `read()` 次数"（≈ 到达事件数）：

| `max_tokens` | mock 直出 reads | 经网关（**现在**：合并写出） | 经网关（**合并关闭**的孪生二进制） |
| --- | --- | --- | --- |
| 64 | 69 | **69** | 135 |
| 128 | 106 | **106** | 206 |
| 192 | 144 | **143** | 284 |
| 256 | 180 | **181** | 359 |
| 512 | 181 | **181** | 359 |

⇒ **结论 2**：关掉合并写出时，下游到达事件数 ≈ **2 × 行数**（每个 SSE 事件两次 `Flush`：数据行 + 空行）；
打开后 ≈ **行数 + 3**，与**直连后端**的模式一致（后端本来就是一次写发出整个事件）。
**被改掉的只有"一次事件要几个 TCP 段"，行数/事件数一个都没变。**

**这两件事必须分开说**：
* **输出粒度变粗** = 客户端看到的 `data:` 行变少（或一行里塞多个 token）⇒ **本仓库没有发生**；
* **时延变快** = 同样的行、更少的系统调用/段/唤醒 ⇒ 发生在 fast arm（见 §A1），真实臂无可分辨差异。
把"段数减半"读成"chunk 合并"是把两件事混为一谈。

### A10.3 `chunks` 字段度量的是哪一层？——**都不是**：它是**按批上报的进度水位**（measured + 文档依据）

代码路径：转发循环里 `chunks++` 逐行累加（非空行），但**流式收尾**处会被覆盖：

```go
if work != nil { chunks = work.Generated() }   // recordStreamMetrics 内
```

而 `reportProgress()` 只在「距上次上报 ≥ `routing.progress.chunk_interval`（默认 16）块」**或**
「距上次 ≥ `routing.progress.interval_ms`（默认 500ms）」时才调用 `work.Advance(progressChunks)`；
M4 的接口文档写明 `Advance(generatedTokens int64)` 的入参是**已生成输出块数的绝对值**
（`docs/interfaces/registry.md` 禁止事项 10：**"不得把 `Advance` 的入参当成增量"**）。
因此 `work.Generated()` = **最后一次上报的绝对值**，即：

```
chunks 字段 = 16 × floor( 真实输出行数 / 16 )      （当每块耗时 < 31ms 时，块数触发总是先到）
```

实测完全吻合（`chunks mod 16` 全为 0）：66→64、103→96、141→128、178→176；
在**放慢的**节奏臂（Mock `-tpot-ms 4`，同样是 66/103/141/178 行）上 `chunks` 仍是 64/96/128/176。

⇒ **结论 3：`chunks` 是"下偏且 16 对齐的进度水位"，不是"收到的分片数"，更不是"后端吐了多少 token"。**
用它反推粒度会把两个误差叠在一起（Mock 自己的切分 + 进度批次的量化）。
本次对照里，若按 `chunks` 读会得到 192 token/128 chunk = 1.5 token/块，而**真实**是 192/138 ≈ 1.39
（且与直连 Mock 实测的 1.39 一致）——差值正是那 14 块的水位亏欠。

**Mock 自身的切分（measured，绕过网关直测）**：`max_tokens` 64/128/192/256 分别产出 63/100/138/175 个内容块
⇒ **1.02 / 1.28 / 1.39 / 1.46 token 每块**，且 `max_tokens=512` 与 256 的流完全相同（Mock 侧输出上限）。
**"token 每块"不是常数**，所以任何"用块数推 token 数"的做法本来就不成立。

### A10.4 可复现命令（含"三副本法"模板）

```powershell
$S = '<WORKSPACE>\tools\l3\_b14\transport'; $REPO = '<WORKSPACE>\ict-industry-education-innovation-develop'

# ① 三副本法：不改仓库也能做单变量消融（本报告 §A9 用的就是它）
robocopy $REPO "$S\src-now" /E /XD tmp bin artifacts output .git   # 当前源码
robocopy "$S\src-now" "$S\src-now-nocoal" /E                       # 同源孪生
# 只在孪生副本里把被测条件置为 false（本报告改的是 server.go 的 if isData && reader.Buffered() > 0）
git diff --no-index --stat "$S\src-now\internal\api\server.go" "$S\src-now-nocoal\internal\api\server.go"
# 两份二进制（在各自副本目录里执行）
go build -o "$S\bin\gateway-now.exe"    ./cmd/gateway
go build -o "$S\bin\gateway-nocoal.exe" ./cmd/gateway

# ② 三层 chunk 对照
& "$S\bin\rawread.exe" -addr 127.0.0.1:9701 -body "$S\runs\chunks\body-256.json" -out "$S\runs\chunks\direct-256.raw"  # (a)
& "$S\bin\rawread.exe" -addr 127.0.0.1:9599 -body "$S\runs\chunks\body-256.json" -out "$S\runs\chunks\gw-256.raw"      # (c)
# (b) = 网关 stdout 访问日志里的 "chunks" 字段（需 logging.access_log: true 且 level: info）

# ③ 行序列逐字节比对（忽略每请求随机的 id/created）
foreach ($t in 'direct','gw','gwnocoal') {
  (Get-Content "$S\runs\chunks\$t-256.raw" | Where-Object { $_.StartsWith('data:') } |
    ForEach-Object { $_ -replace '"id":"[^"]*"','"id":"X"' -replace '"created":\d+','"created":0' }) -join "`n" |
    ForEach-Object { [System.BitConverter]::ToString([System.Security.Cryptography.SHA256]::HashData([System.Text.Encoding]::UTF8.GetBytes($_))) }
}
```

**一句话**：网关**不合并 chunk**（合并比 1.000，行序列逐字节相同）；改掉的是每事件的 TCP 段数
（2 → 1）；`chunks` 字段是 16 对齐、下偏的进度水位，**不能**用来推后端 token 数或输出粒度。




