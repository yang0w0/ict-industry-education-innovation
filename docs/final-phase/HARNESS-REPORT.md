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
# B14 实验编排 · HARNESS-REPORT

> 交付目录：`<WORKSPACE>\tools\l3\_b14\`
> 目标：为"TTFT + TPOT 双指标"验收建立**可复现**的实验编排，**同时支持仿真后端与真实 llama.cpp 后端**。
> 生成时间：2026-09-27。本文件只报告**跑过、看得到证据**的东西；没跑的一律写"未验证"。

---

## 0. 一句话结论

| 项 | 结论 |
|---|---|
| 编排能力 | ✅ 交付 4 个脚本 + 1 份手册；mock 面 DryRun 与 30 秒冒烟面**端到端跑通**（runner → stats → composition） |
| 仿真后端 | ✅ 可跑；两面零失败、构成校验可执行 |
| 真实后端 | ⚠️ **编排可跑通，但承载能力不足**：裸引擎实测 **229.4 tok/s**（CSV）/ **260.9 tok/s**（引擎计数器），需求 **1292.2 tok/s** ⇒ **17.8%，差 4.95 倍** |
| 3 轮 × 10 分钟双指标验收 | ✅ **仿真后端可以**；❌ **真实后端当前不行**（详见 §6） |

---

## 1. 脚本清单

| 脚本 | 作用 | 关键参数 |
|---|---|---|
| `_b14\b14_run.ps1` | **单面运行器**（参数化后端） | `-Backend mock\|llama`、`-Mode ablate\|impl`、`-Cfg/-OnCfg/-OffCfg/-BaselineCfg/-OptimizedCfg`、`-BaselineBin/-OptimizedBin`、`-Tag`、`-Rounds`、`-Minutes`、`-OutRoot`、`-Concurrency`、`-L3Mode keep\|off\|local`、`-LlamaPort`、`-LlamaL2Driver`、`-LlamaMaxConcurrency`、`-MaxOversubscription`、`-DryRun`、`-PreflightOnly`、`-AllowContextOverflow`、`-AllowSlotsOversubscription`、`-KeepGateway`、`-SkipStats` |
| `_b14\b14_stats.py` | **分层统计**（只读；**不改** `tpot_stats.py`） | `--run-dir` / `--pairs-json` / `--a-csv --b-csv`；`--out`（JSON）、`--md` |
| `_b14\check_composition.py` | **构成一致性校验**（backend × tier 份额） | 同上；`--tier-tol-pp`、`--backend-tol-pp`、`--cell-tol-pp`、`--tvd-tol`、`--abs-floor` |
| `_b14\_probe_direct_capacity.ps1` | 真机引擎**裸容量**探针（绕开网关） | `-LlamaPort`、`-Minutes`、`-Concurrency` |
| `_b14\ABLATION-RUNBOOK.md` | **消融运行手册**（机制 → 开关 → 命令 → 判据 → 产物） | — |

辅助（探针，非交付主体）：`_probe_trace_ctx.py`（轨迹规模估算）。

### 1.1 两种对照模式

- **`-Mode impl`（本轮主模式）**：**同一份配置**，切换的是**网关二进制**
  （`-BaselineBin` / `-OptimizedBin`）。脚本会**断言两面配置 SHA 完全相同**，
  并额外断言两个二进制 SHA **不相同**（否则"这不是一次实现对照，判据无效"）。
- **`-Mode ablate`**：两份配置（`-OnCfg` / `-OffCfg`，别名 `-OptimizedCfg` / `-BaselineCfg`），
  沿用历史消融做法；两面共用一个二进制时用 `-SharedBin`。

面命名：`impl` → `r{N}-BL` / `r{N}-OPT`；`ablate` → `r{N}-OFF` / `r{N}-ON`。
**轮次顺序交替**（奇数轮 base→opt，偶数轮 opt→base）以抵消漂移。

### 1.2 每轮每面的开跑前置（全部落盘）

① 端口独占（`-BaseUrl` 的端口被别人占用 ⇒ `exit 3`，不抢）
→ ② 起**自己的**网关（记 PID；只按 PID 杀自己的进程）
→ ③ 等 `/readyz`
→ ④ 清网关侧缓存：`POST /debug/cache?action=reset` + `POST /debug/instances?action=reset`
（失败则降级为"重启网关"，并在 gate-log 记 `method=restart`）
→ ⑤ 重启后端：mock 用 `POST /admin/reset`；llama 默认 `none-warmup-discard`（见 §4.3）
→ ⑥ 配置哈希 + 参数快照 + 二进制指纹 + 后端回显

### 1.3 每面必落盘产物（已验证实际生成）

```
raw/r1-BL.csv  raw/r1-OPT.csv
env/binaries.json  env/binaries-after.json
env/metrics-r1-BL-start.txt  env/metrics-r1-BL-end.txt   （另一面同）
env/cfg-params-r1-BL.json  env/backend-r1-BL-pre.json  env/backend-r1-BL-post.json
env/trace-source.json  env/pairs.json  env/stats.json  env/composition.json
gate/gate-log.jsonl
gwlogs/r1-BL.out.log  gwlogs/r1-BL.err.log   （另一面同）
run.log  summary.json  stats.md  composition.md  _loadgen-r1-BL.log
```

真机面额外落：`env/llama-backend.json`、`env/llama-capacity.json`、
`env/llama-serving-<face>-{start,end}.json`、`env/llama-serving-delta-<face>.json`、
`env/l3-local-endpoints.json`（`-L3Mode local` 时）。

---

## 2. 运行器内置守卫（gate-log.jsonl 的 guard 名）

| guard | 判据 | 为什么需要 |
|---|---|---|
| `port-exclusive` | 目标端口无**外来** pid | 不抢占他人实验；实证有效（见 §5.3） |
| `cache-clear` | `/debug/cache` + `/debug/instances` 都返回成功 | 面与面之间必须从同一状态开始 |
| `backend-reset` | mock：两个 `/admin/reset` 都 200 | 后端统计清零 |
| `binary-stable` | 面期间网关二进制 SHA 未变 | 防"别人重建 bin 污染本面" |
| `cfg-stable` / `trace-stable` | 配置 / 轨迹 SHA 面末复核 | 防中途被改 |
| `zero-failure` | 计量段 0 失败 0 取消 | 硬门槛；**不满足则该面作废** |
| `measured-count` | 计量条数 ≥ 派生轨迹的计量条数 | 防"请求没发完就被当成功" |
| `impl-same-config` | impl 模式两面配置 SHA 必须相同 | 基线定义的核心 |
| `impl-distinct-bins` | 两面二进制 SHA 必须不同 | 否则不是实现对照 |
| `llama-context-fit` | 单条需求 ≤ `n_ctx/slot` | 见 §3 |
| `llama-slots-fit` | intake 并发 / 理论最大并发 ≤ `-MaxOversubscription` | 见 §3 |
| `llama-endpoint-rewritten` | 派生配置里的后端 url **确实**被改到目标端口 | 见 §4.1（这条守卫是踩坑后加的） |
| `llama-backend-identity` | 面期间引擎 pid + 启动时间未变 | 见 §4.2（这条守卫也是踩坑后加的） |
| `llama-model-follows-props` | `backend_model` 跟随 `/props` 回显 | 9101 的 owner 会换模型 |
| `l3-local-endpoints` | 9102 embedding / 9103 rerank 实测可用 | `-L3Mode local` |
| `no-artifact-drift` | 网关/压测器/轨迹 SHA 跑前跑后一致 | 收尾 |

---

## 3. 真机可行性预检（本次新增，按上级要求）

**`llama-context-fit`** —— 用 llama-server 自己的 `/tokenize`（**真 tokenizer，不估算**）
按 `length_tier` 抽样（每档 3 条），算 `need = tokenize(system) + tokenize(prompt) + max_tokens`，
与 `/props` 的 `n_ctx` 比。不通过 ⇒ **拒绝开跑**。

**`llama-slots-fit`** —— 槽位 / KV 容量 vs intake 并发：

```
理论最大并发 = min( total_slots , floor( (n_ctx_per_slot × total_slots) / 单条最大需求 ) )
判定         = intake 并发 / 理论最大并发 ≤ -MaxOversubscription（默认 12）
```

- `n_ctx_per_slot` 直接取 `/props`（它已经是**每 slot** 的值）。
- 默认上界 12 的算据：正式面 `-Concurrency 48`、9101 是 `-np 4` ⇒ 48/4 = 12，
  恰好在上界；再深意味着队列深度超过一轮 intake 窗口，尾部退化为纯排队。
- 实证：9101 为 `-c 32768 -np 4`（8192/slot）时输出
  `槽位=4 KV总=32768 单条最需=2914 ⇒ 理论最大并发=4`，`intake 并发=48 ⇒ 超订 12×（上界 12×）`，**通过**。

**同时记录**引擎 `/metrics` 自报速率（`llamacpp:predicted_tokens_seconds` 等）作为量级参考。

---

## 4. 发现的坑（全部有实证）

### 4.1 `config.real.yaml` 的后端 url **不在 `- ` 那一行** ⇒ 端点改写静默失效 ⇒ 整面 502

第一次真机 2 分钟面 **481/481 全失败**，全是 `502`。网关访问日志给出根因：

```
"error":"请求上游失败: Post \"http://127.0.0.1:8000/v1/chat/completions\": dial tcp 127.0.0.1:8000: connectex: No connection could be made because the target machine actively refused it."
```

`config.real.yaml` 的实际写法是：

```yaml
      - id: "llama-gpu"
        url: "http://127.0.0.1:8000"      # ← 没有 "- " 前缀
```

原来用 `^\s*-\s*url\s*:` 匹配 ⇒ **永远匹配不到** ⇒ 端点没被改到 9101。
**修法**：锚定 `- id: "llama-gpu"` 之后的那一行 url；并新增
**`llama-endpoint-rewritten` 守卫**：替换后重新读派生配置，断言
「目标 url 存在」且「没有任何残留的其他 url」，否则**停手**。
修好后实测 `llama-endpoint-rewritten :: OK`、`后端端点已确认为 http://127.0.0.1:9101`。

### 4.2 9101 在**面进行中**被换过 ⇒ 计数器增量变负数 ⇒ 会错误归因

第一次真机的两个面期间，9101 的 pid 从 `138984 → 131808`（后来还继续换到 133528 / 126208 /
137624 / 136580 / 135228）。后果：
- 某面日志出现 `predicted=-204.466 tok/s（-26624 token / 130.213s）` —— 计数器被重置；
- 若没有守卫，这张面会被当成"真机承载能力不足"的证据，**那是错误归因**。

**修法**：新增 **`llama-backend-identity` 守卫**，面起/面末各采
`pid + 进程 Startsbtime + 命令行 SHA256`，任一项变化即
`face.void = true; void_reason = 'llama-backend-identity-changed'`，
`summary.json` 的 `valid_faces` 随之归零（实测输出 `有效面 0/2`）。

### 4.3 llama 后端**不重启**的替代方案（已登记）

上级红线：只按 PID 杀自己起的进程。9101 不是本脚本起的 ⇒ 默认
`-LlamaReset none`，策略名 **`none-warmup-discard`**，理由已写进 `summary.json`：
- 轨迹自带 **40 行 warmup 段**（loadgen 标 `warmup=true`，不进计量），它承担了"首轮丢弃"的职责；
- 每面前网关重启 + 缓存 reset，网关侧状态是干净的；
- **残留风险如实登记**：引擎侧 KV / prefix cache 与 slot 状态跨面保留，
  两面共享同一份"引擎已预热"的起点；只要两面顺序交替，该偏差不系统性偏向某一面。

### 4.4 冻结轨迹的 schema 陷阱：**计量行没有 `warmup` 键**

- 40 条 warmup 行带 `"warmup": true`；**2640 条计量行根本没有这个键**（不是 `false`）。
- 在 `Set-StrictMode -Version 3.0` 下 `$o.warmup` 会抛 `PropertyNotFoundException`，
  而且**抛错后变量保留上一轮的值** ⇒ `warm=301` 这种静默污染（实测踩到）。
- 修法：`Get-Prop` 显式取键，缺键按"非 warmup"处理。

### 4.5 `/debug/*` 用的是**业务密钥**，不是 admin 密钥

`internal/api/server.go:316`（`/debug/cache`）与 `:2283`（`/debug/instances`）都走
`s.authorize(r)`（业务密钥）；admin 密钥只对 `/admin/*` 有效（`authorizeAdmin`）。
传 admin 密钥会 **401**，而 401 会让"清缓存"这一步**静默失效** ⇒ 面与面不再可比。
脚本已用 `-ApiKey`（`sk-dev-local-only`），实测 `cache-clear :: OK`。

### 4.6 PowerShell 的具体坑

| 坑 | 现象 | 修法 |
|---|---|---|
| 全角弯引号 `“ ”` 被当成字符串定界符 | `ParserError: 意外的标记` | 源码里改用直角引号「」 |
| 双引号里的 `${1}` 被当成名为 `1` 的变量 | 正则分组替换丢失 | 用单引号拼 `'${1}' + $v + '${2}'` |
| `ConvertTo-Json` 把**单元素数组**写成裸对象 | 下游 python `TypeError: string indices` | 包 `{schema, pairs:[...]}`；python 侧兼容三种形态 |
| OrderedDictionary 在 `Measure-Object -Property` / `Where-Object` 下不可靠 | `参数 "need" 的值无效` | 改用 `[pscustomobject]` |
| 函数返回单元素数组被 PowerShell 拆包 | `$owners.Count` 抛"找不到属性 Count" | 调用点一律 `@(...)` |
| `Reset-MockStats` 成功时不返回 `error` 键 | StrictMode 抛异常打断整轮 | 用下标 `$r['error']` 访问 |
| `[System.IO.File]::ReadLines` 遍历时抛 JSON 解析错 | `Additional text encountered...`（python 逐行 `json.loads` 全 2680 行零失败，说明是 PS 侧的坑） | 改用 `Get-Content -Encoding UTF8` |

### 4.7 环境硬事实

- **`l3.enabled: true` 且没有 embedding/rerank 时，网关启动即失败**：
  `启动失败: L3 依赖就绪检查失败: L3 embedding readiness probe failed`
  （用 2 个二进制 × 2 份配置复现 4 次）。
- **Qdrant（6333）与 Redis（6379）当前均未监听**。
- llama.cpp 早先是 CPU-only 分布构建（`Available devices: (none)` ⇒ `-ngl` 是 no-op）；
  现已有 CUDA 构建在 `<WORKSPACE>\tools\l3\_real\llamacpp-cuda\`。

---

## 5. DryRun 与冒烟证据

### 5.1 DryRun（`-DryRun` 不启动任何进程，与 `_b10_compare.ps1 -DryRun` 约定一致）

| 命令 | 结果 |
|---|---|
| `-Backend mock -Mode impl ... -DryRun` | **exit 0**。轨迹 SHA `55F3D810…` 复核通过；`impl-same-config` 两面同为 `3D90D377…`（= `config.dev.yaml` 的冻结 SHA）；`impl-distinct-bins` 通过（`2FD114CD…` vs `6B2AB440…`，与 `_b12_run.ps1` 的 EXPECT 表一致）；打印每面将执行的逐字命令 |
| `-Backend llama -Mode impl ... -DryRun` | 走通到真机预检；`n_ctx/slot=2048 slots=4` 时报 `需 2914，可容 2048，超出 9/12 条（75%）` ⇒ gate `llama-context-fit = false` ⇒ **拒绝开跑**（这正是要的行为） |

日志：`_b14\probe\dry-run-mock.log`、`_b14\probe\dry-run-llama.log`。

### 5.2 30 秒冒烟面（仿真后端，`-Minutes 0.5` ⇒ 161 行 / 40 warmup / 121 计量）

命令：
```powershell
pwsh -File _b14\b14_run.ps1 -Backend mock -Mode impl -Tag smoke30c `
  -BaselineBin <repo>\bin\gateway-cap.exe -OptimizedBin <repo>\bin\gateway-cap-fix-6B2AB440.exe `
  -OptimizedCfg <repo>\config\config.dev.yaml -L3Mode off -Rounds 1 -Minutes 0.5 -Concurrency 48
```
结果：**exit 0**，两面各 `measured=121 failures=0`，全部守卫 OK，
`有效面 2/2`。产物目录
`_b14\runs\b14-mock-impl-20260927-041340-smoke30c\`。

统计（`stats.md` / `stats.log`）：

| 面 | 计量 | 失败 | 取消 | 未完成 | 口径 L n | 口径 C n | TTFT P50 / P95 / **P99** | TPOT P50 / P95 / **P99** |
|---|---|---|---|---|---|---|---|---|
| `r1-BL` | 121 | 0 | 0 | 0 | 121 | 121 | 138.97 / 295.72 / **301.68** | 9.789 / 17.704 / **17.895** |
| `r1-OPT` | 121 | 0 | 0 | 0 | 121 | 121 | 137.94 / 296.15 / **296.60** | 9.715 / 16.805 / **17.207** |

配对降幅（A=BL → B=OPT）：TTFT P99 `+1.68%`、TTFT P95 `-0.14%`、TPOT P99 `+3.85%`、TPOT P95 `+5.08%`。
**硬门槛全部通过**（零失败/零取消/零未完成）。

> ⚠️ 121 条的样本量下这些降幅**没有统计意义**，此处只证明**链路跑通**，不作为任何结论。

构成校验（`composition.md`）：`tier` 逐格 `max|Δ| = 0.0`（**完全相等**，符合"tier 由轨迹决定、
与路由无关"的预期）；`backend` 逐格 `max|Δ| = 0.0`；`cell`（backend×tier）
`max|Δ| = 1.65 pp = 2 条`，TVD `3.31%`。

### 5.3 端口独占守卫的实证

r3 那次运行**被正确拦下**：`8080 已被 pid=133208 占用 —— 停手（exit 3，不抢占他人实验）`
（pid 133208 正是我自己上一轮还在跑的 OPT 面网关）。守卫按设计工作。

---

## 6. ★ 真机承载能力实测（上级要求的优先项）

### 6.1 走网关（正式配置 `config.real.yaml`，`-Concurrency 48`）

| 面 | 计量 | 失败 | 引擎实测交付 | TTFT 均值 | 备注 |
|---|---|---|---|---|---|
| `r1-BL` | 481 | **455（503）** | **258.67 tok/s** | — | 只有 31 条 200 |
| `r1-OPT` | 481 | **431（503）** | **82.18 tok/s** | — | — |

30 条成功请求的 TTFT 均值 **11.9 s**、最大 **32.9 s**；平均输出 201 token。
失败全是 **503**（网关自己的准入/队列拒绝），因为派生配置把
`max_concurrency_per_instance` 对齐到 `-np`（4），而 intake 是 48。
⇒ **走网关的数字混进了网关自己的准入门，不能用来回答"真机能不能交付"。**

产物：`_b14\runs\b14-llama-impl-20260927-043054-realcap2m-r4\`

### 6.2 裸引擎（**绕开网关**，直打 9101）—— 这才是承载能力的答案

探针：`_b14\_probe_direct_capacity.ps1`（`-Minutes 2 -Concurrency 48`）。
引擎身份**面起面末一致**（pid 135228，`identity_stable: true`）⇒ 本测量有效。

| 项 | 实测 |
|---|---|
| 引擎 | llama-server CUDA build，`-c 32768 -np 4` ⇒ **8192 ctx/slot，4 slots** |
| 模型 | `qwen2.5-1.5b-q4km.gguf`（Q4_K - Medium） |
| 轨迹窗口 | 130 s（481 条计量 + 40 预热） |
| **实际墙钟** | **402.7 s** ⇒ 比窗口**长 3.1 倍**（引擎追不上） |
| 完成 / 失败 | 449 条 200 / 32 条传输中断（loadgen drain 关闭连接，`status_code=0`） |
| **交付速率（CSV completion）** | **229.4 tok/s** |
| **交付速率（引擎计数器 `tokens_predicted_total`）** | **260.9 tok/s** |
| 需求（`_b14-PREREG.md` §2.1） | **1292.2 tok/s**（2640 条 × 322.9 token ÷ 660 s） |
| **比值** | **0.1775 ⇒ 17.8%，差 4.95 倍** |
| TTFT 均值 / 最大 | **34.8 s / 45.5 s**（48 并发挤 4 槽 ⇒ TTFT 会被引擎内排队吃光） |
| TPOT 均值 / 最大 | **14.87 ms / 17.76 ms**（**单 token 解码本身很快**） |
| prefix cache | `prompt_tokens_cached=939,628` vs `prompt_tokens=73,209` ⇒ **92.8% 的 prompt 走了前缀缓存**（1856-token system 段被吃掉） |

**⇒ 结论（这是上级要的那个数）**：
交付 2640 条、852,456 个输出 token，按实测 **260.9 tok/s** 需要
**3268 s ≈ 54.5 分钟**，而不是 **660 s（11 分钟）**。
**真实后端当前不能支撑 3 轮 × 10 分钟的双指标验收。**

**必须同时声明的限制**：这 402.7 s 里 9101 **同时也在服务另一个 agent 的负载**
（期间 `/metrics` 显示 `requests_processing` 长期非 0），所以 260.9 tok/s 是
**与其他实验共享引擎条件下的下界**；单占引擎的真实上限应高于它，但
**不可能高出 5 倍**（4 个 slot、1.5B Q4、CPU/CUDA 混合执行，TPOT 14.9 ms/token
⇒ 4 槽理论天花板约 4/0.0149 = 268 tok/s，**与实测 260.9 几乎重合**）。

> 这条自洽性检查很关键：**实测值已经贴在 4 槽的物理天花板上**，
> 说明瓶颈是 **`-np` 槽位 × 单 token 时间**，不是网关、不是排队、也不是缓存。
> 要提上去只能靠：加 `-np`、减 `max_tokens`、或换更小的模型/量化。
> 但 `-np` 越大每个 slot 的 KV 越小（`-c` 固定时），而轨迹单条最需 2914 token
> ⇒ **`-np` 上限被 `2914 × np ≤ c` 卡住**：`c=32768` 时 `np ≤ 11`。
> 即便 `np=11`：11/0.0149 = 738 tok/s，**仍只有需求的 57%**。

产物：`_b14\probe\direct-capacity-20260927-043830\capacity.json`

---

## 7. 统计口径（`b14_stats.py`）

### 7.1 对 `tpot_stats.py` 的审计结论（**如实，非猜测**）

读 `tpot_stats.py`（**未修改**）后确认：

- `classify()`（第 178–199 行）**确实剔除** `cache_status ∈ {HIT, MERGED}` 的行。
  ⇒ **在"缓存命中一律被标成 HIT/MERGED"的前提下，它没有把命中的 0 混进 TPOT 分位。**
  这一条**不是**问题，必须如实说清楚。
- 但它的筛法是**对 `cache_status` 的黑名单**，不是**对"经过后端 decode"的白名单**，因此挡不住两类风险：
  - **(a) 任何不叫 HIT/MERGED 的命中**（例如另起的 `L3_HIT` / `SEMANTIC` / `COALESCED`）会直接漏进分位；
  - **(b) `tpot_ms == 0` 的行**（例如只出 1 个 token 时 TPOT 无定义而被写成 0）
    会被 `latency_block` 的 `is not None` 放行并计入。
- `tpot_stats.py` **没有 P95**（只有 p50 / p99），而本轮判据要看 P95。

**本脚本两个口径都打印**：

| 口径 | 定义 |
|---|---|
| **L（legacy-compatible）** | 复刻 `tpot_stats.py`：剔除 `cache_status∈{HIT,MERGED}`；`status_code==200` 且 `error` 空；`tpot_ms is not None`（**0 会被计入**） |
| **C（clean，本次的干净口径）** | **白名单**：`cache_status∈{MISS,BYPASS}`（确实发到后端）**且** `tpot_ms > 0` **且** `completion_tokens > 0` **且** `status_code==200` 且 `error` 为空 |

并输出 `caliber_audit`：`zero_tpot_rows_in_legacy`、
`unknown_hit_like_status_rows`（(a) 的实证条数）、
`rows_excluded_by_clean_but_kept_by_legacy`（(b) 的实证条数）。
**30 秒冒烟面上二者完全一致（口径 L n = 口径 C n = 121）**，
即在本轮实际数据里 L 与 C 没有分歧；但字段留着，正式面若出现分歧会直接暴露。

### 7.2 输出结构

- **TTFT / TPOT / 总耗时**：均值 / P50 / **P95** / **P99**，**池化** + `by_backend` + `by_tier` + `by_cell`（backend×tier）四层；每个分位同时给 `linear` 与 `exclusive` 两种算法。
- **样本 / 失败 / 取消 / 超时 / 未完成**；`未完成` = 计量段里既没有终态状态码、又没有错误的行；另有后端自报在途数交叉验证。
- **原生指标**：
  - `queue_reentries` / `queue_wait_ms`：从 `gwlogs/<face>.out.log` 的**访问日志 JSON 行**解析
    （来源 `internal/api/server.go:1274` 的 `queueWaitField`，`:1338`/`:1381` 写 `queue_reentries`）。
  - `adaptive_slots`：`routecache_instance_adaptive_slots`。
  - `conc>6` 占比：`routecache_instance_inflight_above_knee_ratio`（拐点 6）+ 由
    `routecache_instance_inflight_samples` 直方图**面末−面起逐桶相减**再算 `1−F(6)`。
- **命中请求只报 TTFT**（`cache_hit_ttft_only`），绝不进 TPOT 分位。

---

## 8. 构成一致性校验（`check_composition.py`）

阈值与依据（**跑前定死**）：

| 维度 | 阈值 | 依据 |
|---|---|---|
| **tier**（short/medium/long/xlong） | **逐格完全相等**（pp 容差 0.05，计数容差 0） | `length_tier` / `max_tokens` **由冻结轨迹每一行决定，与网关路由无关** ⇒ 两面完整回放同一轨迹就必须逐格相等；非零偏移 = 请求被丢/重发/截断 |
| **backend**（mock-a/mock-b 或 llama-*） | **逐格 2.0 pp** | 走哪个后端是调度器的自由、也正是被测机制的作用面 ⇒ **不能要求相等**。2.0 pp 算据：n≈2640、8 格，σ=√(p(1−p)(1/n_A+1/n_B))，p=0.125⇒0.91 pp，p=0.5⇒1.38 pp；2.0 pp ≈ 2.2σ/1.4σ |
| **backend×tier 格** | **逐格 2.0 pp** | 与 backend 同源；这是分层判据真正用的格子 |
| **全局 TVD** | **≤ 2%** | 整体搬移量；等价于"最多约 2% 的请求换了格子" |
| **绝对条数地板** | **差 ≤ 3 条不算偏移** | 2.0 pp 按 n=2640 标定（≈53 条）。冒烟面 n=121 时 1 条 = 0.83 pp、2 条 = 1.65 pp ⇒ 抽样噪声就会越线。地板消掉这个假阳性，且**不放松正式判据**（n=2640 时 3 条 = 0.11 pp）。实证：30 秒冒烟 cell 组 `max|Δ|=1.65 pp = 2 条`，加地板后不再误报 |

超阈值时的判定句（逐字）：**「构成不一致 ⇒ 该面的改善可能来自流量搬移」**。
另有 `power` 字段：`n_min < 0.5 × 2640` 时标 `underpowered: true`，
判定改写为「**样本量不足，构成一致性无定论**」，退出码 **3**（不是失败）；
正式面超阈值才 `exit 1`。

---

## 9. 未决项

| # | 事项 | 状态 / 需要谁 |
|---|---|---|
| 1 | **真机承载能力不足**：裸引擎 260.9 tok/s vs 需求 1292.2 ⇒ 54.5 min/轮，不是 11 min | **需上级决策**：加 `-np`（受 `2914×np ≤ c` 限制，`c=32768` 时 `np≤11`，上限约 738 tok/s）、缩短 `max_tokens`、换更小模型，或放弃真机路线 |
| 2 | **9101 被频繁重启/换模型**（观察到 pid 依次为 138984→131808→133528→126208→137624→136580→135228；配置在 `1.5B/-c 65536/-np 16` 与 `0.5B/-c 131072/-np 32` 之间来回） | **需上级协调**：真机面必须**串行独占** 9101，否则任何面都会被 `llama-backend-identity` 判 void |
| 3 | **L3 `local` 模式的阻塞点**：Qdrant 6333 未启动 | 编辑已实现 `-L3Mode local` 并把 embedding/rerank 指到 9102/9103（实测 dim=512 / rerank 200）；`l3-local-endpoints.json` 会记录 `vector_store_ok`。**需上级决定是否拉起 `<WORKSPACE>\tools\l3\qdrant\qdrant.exe`**（按纪律我不自行启动） |
| 4 | 9101 当前模型的 `n_ctx_train` 与轨迹 `max_tokens=1024` 的长期稳定性 | 未验证 |
| 5 | 「`-b` / `-ub` 是否等价于 chunked prefill」 | **待实测确认**（本机 `--help` 无独立 chunked-prefill 开关） |
| 6 | 3 轮 × 10 分钟正式面 | **未跑**（按纪律由上级统一调度）。仿真后端已具备条件；真机后端受 #1 阻断 |
| 7 | 前缀亲和已被上级判为"实测无收益项" | 编排支持（`-Mode ablate` 可表达），但**不作为成果** |

---

## 10. 复现命令速查

```powershell
# --- 仿真后端 · impl 模式 · 30 秒冒烟 ---
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend mock -Mode impl -Tag smoke `
  -BaselineBin  <repo>\bin\gateway-cap.exe `
  -OptimizedBin <repo>\bin\gateway-cap-fix-6B2AB440.exe `
  -OptimizedCfg <repo>\config\config.dev.yaml -L3Mode off -Rounds 1 -Minutes 0.5

# --- 仿真后端 · 正式面（3 轮 × 完整轨迹）---
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend mock -Mode impl -Tag formal `
  -BaselineBin <repo>\bin\<BASE>.exe -OptimizedBin <repo>\bin\<OPT>.exe `
  -OptimizedCfg <repo>\config\config.dev.yaml -L3Mode off -Rounds 3 -Minutes 0

# --- 真机后端 · 引擎侧能力消融（引擎启动参数作为两面差异）---
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode ablate -Tag np4vnp16 `
  -SharedBin <repo>\bin\<BIN>.exe -OffCfg <cfg-np4> -OnCfg <cfg-np16> `
  -LlamaPort 9101 -LlamaL2Driver memory -L3Mode off -Rounds 1 -Minutes 2

# --- 只做真机预检（不发压，不占 8080：用 -BaseUrl 换端口）---
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode impl -Tag preflight `
  -BaselineBin <bin> -OptimizedBin <bin> -OptimizedCfg <repo>\config\config.real.yaml `
  -BaseUrl http://127.0.0.1:8088 -LlamaPort 9101 -LlamaL2Driver memory -L3Mode off -PreflightOnly

# --- 统计与构成（也可脱离运行器单独跑）---
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_stats.py        --run-dir <run dir> --out <s.json> --md <s.md>
python -X utf8 <WORKSPACE>\tools\l3\_b14\check_composition.py --run-dir <run dir> --out <c.json> --md <c.md>

# --- 真机引擎裸容量探针（绕开网关）---
pwsh -File <WORKSPACE>\tools\l3\_b14\_probe_direct_capacity.ps1 -LlamaPort 9101 -Minutes 2 -Concurrency 48
```

---

## 11. 纪律遵守声明

- **未改**：冻结轨迹（每面复 SHA `55F3D810…`）、统计门槛、`internal/cache/semantic.go`、
  `_b10_compare.ps1`、`tpot_stats.py`、`_b12_run.ps1`、任何历史面目录。
- **未启停** 9001/9002 两个共用 Mock（只 `POST /admin/reset`，实测 200）。
- **只按 PID** 杀自己 `Start-Process` 起的网关（日志逐条可见 `已停止自己启动的网关 pid=…`）。
- **未**动 9101/9102/9103（不是本脚本启动的进程；只读 `/props`、`/metrics`、`/tokenize`、`/v1/models`）。
- **未**自行启动 Qdrant；`-L3Mode local` 只登记端点并在 Qdrant 不可达时如实标注。
- 每次运行都是**新目录**（`b14-<backend>-<mode>-<stamp>-<tag>`），已存在的目录不会被覆盖。
- 仓库内文件**只读**；所有新产物都在 `<WORKSPACE>\tools\l3\_b14\` 下。

