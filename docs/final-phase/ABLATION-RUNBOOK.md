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
# B14 消融运行手册（ABLATION-RUNBOOK）

> 目的：一张**可执行**的清单，覆盖"每次只改一个机制"。每一行都给出
> `机制 → 开关（命令行/配置键）→ 运行命令 → 判据 → 产物路径`。
>
> **开关名来源纪律**：下表每一个引擎侧开关都**逐字取自本机实测的
> `llama-server --help` 抓取件**：`<WORKSPACE>\tools\l3\_real\02-help-E-server.txt`
> （版本 `0.5.0-dev (build 11175, commit 4de092659)`，Clang 20.1.8，Windows x86_64）。
> 行号写在"来源"列里，可复核。**凡本机 `--help` 里不存在的开关，一律写"待实测确认"或"本机不存在"，
> 绝不照抄网上教程。** 网关侧开关一律取自仓库配置/接口文档，并标注文件与行号。
>
> ⚠️ 本机 llama.cpp 是 **CPU-only 分布构建**（`00-devices-E.log` 输出
> `Available devices: (none)`），因此 **`-ngl` 不生效**，所有引擎侧绝对延迟
> **不得外推到 GPU**。

---

## 0. 前置：每一步都通用的四条纪律

| # | 纪律 | 落地 |
|---|---|---|
| 1 | **每次只启用一个机制** | 其它机制保持上一面的取值；改用 `-Tag` 区分面，绝不覆盖历史目录 |
| 2 | 每轮每面开跑前清状态 | `POST /debug/cache?action=reset` + `POST /debug/instances?action=reset`（**业务密钥** `Bearer sk-dev-local-only`，实测 `/debug/*` 走 `s.authorize` 而非 `authorizeAdmin`；传 admin 密钥会 401 而静默失效） |
| 3 | 参数与指纹全落盘 | `env/binaries.json`、`env/binaries-after.json`、`env/cfg-params-<face>.json`、`env/backend-<face>-pre.json`、`env/llama-backend.json` |
| 4 | 判据只看**双指标** | TTFT 与 TPOT 的 **P99**（外加 P95 参考），且**必须**同时给 backend × tier 分层；`tier 构成必须逐格相等` |

运行器：`<WORKSPACE>\tools\l3\_b14\b14_run.ps1`（本手册所有运行命令都走它）。
统计：`_b14\b14_stats.py`；构成门禁：`_b14\check_composition.py`。

**通用运行骨架**（把 `<...>` 换成下表的取值）：

```powershell
# 仿真后端（每面 30 秒冒烟）
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend mock -Mode impl -Tag <TAG> `
  -BaselineBin <repo>\bin\<BASE>.exe -OptimizedBin <repo>\bin\<OPT>.exe `
  -OptimizedCfg <CFG> -L3Mode off -Rounds 1 -Minutes 0.5

# 真机后端（正式面：完整冻结轨迹）
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode impl -Tag <TAG> `
  -BaselineBin <repo>\bin\<BASE>.exe -OptimizedBin <repo>\bin\<OPT>.exe `
  -OptimizedCfg <repo>\config\config.real.yaml `
  -ModelPath '<MODELS>\qwen2.5-1.5b-q4km.gguf' `
  -LlamaPort 9101 -LlamaL2Driver memory -L3Mode off -Rounds 3 -Minutes 0
```

> ⚠️ **真机面的当前阻断项**：9101 上的 `llama-server` 是 `-c 8192 -np 4`
> ⇒ **n_ctx/slot = 2048**，而冻结轨迹单条需求实测 **1975~2914 token**
> （system 段 1856 + prompt 20~23 + max_tokens 96/192/384/1024）
> ⇒ 抽样 12 条里 **9 条超限（75%）**。运行器会用 `/tokenize` 做预检并**拒绝开跑**
> （gate `llama-context-fit`）。修法：由 9101 的 owner 用 `-c 32768 -np 4` 重启。

---

## 1. 引擎侧（llama.cpp）机制消融

### 1.1 Continuous Batching（连续批处理）

| 项 | 内容 |
|---|---|
| 开关 | `-cb, --cont-batching` / `-nocb, --no-cont-batching` |
| 来源 | `02-help-E-server.txt:459` |
| 默认 | 帮助文本未标默认关闭 ⇒ **实测确认：默认启用**（llama.cpp server 长期默认开） |
| 基线面 | `-nocb`（关） |
| 优化面 | 默认（开）；显式写 `-cb` 更清楚 |
| 判据 | 同一 `-np` 下每 token 时间（TPOT）与吞吐；`llama-batched-bench` 对照。**看 TPOT P99 与 P95，不看 TTFT** |
| 产物 | `_b14\runs\b14-llama-impl-<stamp>-<TAG>\` 下 `raw\*.csv`（`tpot_ms`）、`env\metrics-*-{start,end}.txt` |
| 备注 | 仿真后端**永远测不到**：Mock 只有一条人为的线性放大规则 |

### 1.2 Chunked Prefill

| 项 | 内容 |
|---|---|
| 开关 | **本机不存在独立开关**。实测 `--help`（全文 grep `chunk`）**没有任何 chunked-prefill 选项** |
| 最近似的旋钮 | `-b, --batch-size N`（默认 **2048**，来源 `:30`）与 `-ub, --ubatch-size N`（默认 **512**，来源 `:32`）—— 它们决定单次前向处理的 token 上限，prompt 处理按它们切块 |
| 状态 | 「`-b`/`-ub` 在 server 多槽下是否等价于 chunked prefill」**待实测确认**（需要 `llama-batched-bench` + 长 prompt 实测 TTFT 尾部） |
| 基线面 | `-b 2048 -ub 512`（默认） |
| 优化面 | `-b 512 -ub 128`（更细的块） |
| 判据 | **长 prompt 的 TTFT P99** 是否下降、以及**短请求是否被长 prefill 阻塞**（short/medium 的 TTFT 不得被牺牲） |
| 产物 | 同上；重点看 `clean_caliber.ttft.by_cell` 里的 `*|long`、`*|xlong` 与 `*|short` |

### 1.3 Prefix / KV Cache 复用

| 项 | 内容 |
|---|---|
| 开关 | llama-server 的**同槽前缀复用是隐式行为**（无独立开关）；跨不同 prompt 的增量复用由 `--cache-reuse N` 控制（"min chunk size to attempt reusing from the cache via KV shifting"，来源 `:603`） |
| 另两个相关项 | `-lcs, --lookup-cache-static FNAME`（`:420`）、`-lcd, --lookup-cache-dynamic FNAME`（`:422`）—— 这两个是 **lookup decoding 的静态/动态缓存**，不是 KV prefix cache，**不要混用** |
| 基线面 | 不传 `--cache-reuse` |
| 优化面 | `--cache-reuse 256` |
| 判据 | 同前缀第二次请求的 `prompt_ms` / **TTFT P99** 降幅；配合网关侧 `prefix.enabled`（`config\config.dev.yaml:167`）与 `metrics_adapter: "llamacpp"`（`config\config.real.yaml:53`） |
| 关键前置 | llama-server **必须以 `--metrics` 启动**，否则 `/metrics` 返回 501、网关三路信号全不可用（`config.real.yaml:49-51` 记录了真机踩过的坑）；9101 当前**已带 `--metrics`** |
| 产物 | `env\llama-native-metrics-preflight.txt`（`llamacpp:*` 前缀缓存计数）+ 逐格 TTFT |

### 1.4 Speculative Decoding（投机解码）

| 项 | 内容 |
|---|---|
| 开关（draft 模型） | `-md, --model-draft FNAME`（`:376`，默认 unused） |
| 开关（草稿长度） | `--spec-draft-n-max N`（默认 **3**，`:349`）、`--spec-draft-n-min N`（`:351`） |
| 开关（类型） | `--spec-type none,draft-simple,draft-eagle3,draft-mtp,draft-dflash,draft-dspark,ngram-simple,ngram-map-k,ngram-map-k4v,ngram-mod,ngram-cache`（`:379`） |
| 一键模板 | `--spec-default`（`:732`） |
| 被移除的旧名 | `--draft/--draft-n/--draft-max` 与 `--draft-min/--draft-n-min` **已被移除**（`:404`、`:407` 明确提示改用 `--spec-draft-n-max/min`）⇒ **照抄旧教程会直接报错** |
| 基线面 | 无 `--spec-*`（`/props` 实测 `"speculative.types":"none"`） |
| 优化面 | `-md <MODELS>\qwen2.5-0.5b-q4km.gguf --spec-type draft-simple --spec-draft-n-max 3` |
| 判据 | **TPOT P99/P95 的加速比** + 草稿接受率；**看 TPOT，不看 TTFT** |
| 备注 | 本机是 CPU-only、无 GPU ⇒ 双模型会**争抢同一批 CPU 线程**，实测可能**变慢**。这是真实结论，不是缺陷。`-td/--spec-draft-threads`（`:312`）是必须一起调的旋钮 |

### 1.5 量化 / kernel

| 项 | 内容 |
|---|---|
| 权重量化 | **不是运行时开关**：换 GGUF 文件（`-m/--model FNAME`）。本机可用 `qwen2.5-1.5b-q4km.gguf`（1065.6 MB，`/props` 实测 `model_ftype: "Q4_K - Medium"`）与 `qwen2.5-0.5b-q4km.gguf`（468.6 MB） |
| 重跑量化 | 需要 `llama-quantize` 工具；本机 `<WORKSPACE>\tools\l3\llamacpp\` 里**只有 server** ⇒ 「本机不具备重新量化能力，只能换现成 GGUF」 |
| KV cache 量化（可运行时切换） | `-ctk, --cache-type-k TYPE`（`:76`）、`-ctv, --cache-type-v TYPE`（`:80`） |
| 硬件 kernel | `-fa, --flash-attn [on\|off\|auto]`（`:40`，默认 auto）；`-t/--threads`（`:8`）、`-tb/--threads-batch`（`:10`）；`--mlock`（`:92`附近）；`--numa`（`:107`） |
| 基线面 | 当前 9101 实际参数（逐字，取自 `Get-CimInstance Win32_Process`）：`-m <MODELS>\qwen2.5-1.5b-q4km.gguf -c 8192 -np 4 -b 2048 -ub 512 --host 127.0.0.1 --port 9101 --metrics --slots -ngl 99 -t 14 -tb 28 -fa auto --no-webui` |
| 优化面 | 换 `-ctk q8_0 -ctv q8_0`（省 KV 内存，**可能反而变慢**）；或换 0.5B 模型（**换模型 = 换被测对象，必须单独登记**） |
| 判据 | TTFT 与 TPOT **两条腿同时看**；`-ctk/-ctv` 必须同时报内存占用，否则"省了内存"无从证明 |
| 产物 | `env\binaries.json` 的 `model.sha256`（模型 SHA 必须逐面记录，换模型必须换 SHA） |

### 1.6 Prefill/Decode 分离、KV 迁移

| 项 | 内容 |
|---|---|
| 状态 | **本机不支持**。实测 `--help` 里没有任何 `--disaggregate*` / `--kv-transfer*` / `--pd-split*` 开关 |
| 处置 | **只登记契约 + 禁用配置**，判据写"**待实现能力**"，**绝不伪造结果** |

---

## 2. 网关侧机制消融

> 网关侧全部走 `Mode impl`（同一份配置、切换二进制）**或** `Mode ablate`（两份配置）。
> 开关名逐字取自仓库文件，行号可复核。**改代码属于别的模块时先停手报告**（铁律 5）。

### 2.1 prefix-cache-aware routing

| 项 | 内容 |
|---|---|
| 配置键 | `prefix.enabled`（`config\config.dev.yaml:167`）、`prefix.ttl_seconds`、`prefix.max_instances_per_prefix`（`:170`，默认 8） |
| 代码面 | M9 `internal/prefix/`；M7 的 `prefix_affinity` 权重（`config\config.dev.yaml:57`，默认 **0.20**；分档权重要看 `routing.output_pools.tiers.*`，`:129-132`） |
| 运行命令 | `-Mode impl -BaselineBin <关亲和版> -OptimizedBin <开亲和版> -OptimizedCfg config.dev.yaml -L3Mode off` |
| 判据 | 命中率（`cache_status` 分布）+ **TTFT P99**；**并看 TPOT P99 是否反向恶化**（亲和会把同前缀压到同一实例，可能抬高该实例在途） |
| 反向判据 | 若 `routecache_instance_inflight_above_knee_ratio` 上升而 TTFT 未降 ⇒ 亲和没赚到 |
| 产物 | `env\metrics-*-{start,end}.txt`、`stats.md` 的 `clean_caliber.ttft` |

### 2.2 predicted-latency routing

| 项 | 内容 |
|---|---|
| 配置键 | `routing.strategy`（取值 `weighted_cost` / `estimated_completion`，见 `_b10_compare.ps1:375-379` 的能力矩阵）、`routing.eta.*`（`config\config.dev.yaml:79-95`） |
| 相关指标 | `routecache_predicted_eta_seconds`、`routecache_predicted_wait_seconds`、`routecache_predicted_backend_total`（`internal\metrics\attribution_test.go:98-101`） |
| 判据 | **short/medium 的 TTFT 不得被 long/xlong 牺牲**；即 `by_cell` 里 `*|short`、`*|medium` 的 TTFT P99 降幅 ≥ 0 |
| 产物 | `stats.md` 的 `clean_caliber.ttft.by_cell` 逐格 |

### 2.3 KV-aware admission + 队列复检

| 项 | 内容 |
|---|---|
| 配置键 | `routing.max_concurrency_per_instance`（`config\config.dev.yaml:66`，默认 **32**）、`routing.amplification_guard.knee_inflight`（默认 **6**，`_b10_metrics.py:13`）、`routing.estimate.*` |
| 相关指标 | `routecache_queue_wait_seconds`、`routecache_queue_rejected_total`、`routecache_kv_capacity_rejected_total`、`routecache_admission_gate_total`、`routecache_admission_reserve_rejected_total`（`internal\metrics\attribution_test.go:152-160`、`:107`） |
| **`queue_reentries` 怎么读** | 它是**访问日志字段**（`internal\api\server.go:1274` 定义 `queueWaitField = "queue_wait_ms"`；同文件 `:1338`/`:1381` 写 `fields["queue_reentries"]`）。访问日志是 JSON 行写 **stdout**（`internal\accesslog\accesslog.go` 的 `Default()` 用 `os.Stdout`）⇒ 落在 `gwlogs\<face>.out.log`。`b14_stats.py` 的 `native.gwlog_queue` 就是解析它 |
| 判据 | `queue_reentries` 下降；**不出现"入队 → 拒 → 再入队"**；`queue_wait_ms` 的 P99 |
| 产物 | `stats.json` 的 `faces.<tag>.native.gwlog_queue` |

### 2.4 L3 两阶段（shadow → enforce）

| 项 | 内容 |
|---|---|
| 配置键 | `cache.l3.enabled`、`cache.l3.mode`（`"shadow"`）、`cache.l3.query_budget_ms`、`cache.l3.dense_candidates` / `sparse_candidates` / `fused_candidates` / `rerank_candidates`、`cache.l3.embedding.*`、`cache.l3.vector_store.*`（`config\config.dev.yaml:241-305`） |
| **本机现状（硬阻断）** | `qdrant 6333` 与 `redis 6379` **均未监听**；`cache.l3.embedding.endpoint` 为空 ⇒ `l3.enabled: true` 时网关**启动即失败**：`启动失败: L3 依赖就绪检查失败: L3 embedding readiness probe failed`（已用两种二进制 × 两份配置复现 4 次） |
| 运行命令 | 必须显式选 L3 状态：`-L3Mode off`（关，且替换会落进 `env\cfg-derivations.json`）或先把 embedding + qdrant 拉起来再用默认 `-L3Mode keep` |
| 判据 | 先过**安全门禁**（硬否定 / 精确率 / 召回 / 查询延迟 P95 ≤ 50ms，见 `config\config.dev.yaml:227`），**只有通过才 enforce**；命中与未命中**分别报 TTFT** |
| 红线 | **不得**把"L3 命中回放的 TPOT=0"写成 decode 加速。命中请求不进 TPOT 分位（`b14_stats.py` 的口径 C 是白名单 `cache_status∈{MISS,BYPASS}`） |
| 产物 | `stats.json` 的 `faces.<tag>.cache_hit_ttft_only`（命中**只报 TTFT**） |

---

## 3. 判据速查（与 `_b14-PREREG.md` §0 对齐）

| 档 | 判据 |
|---|---|
| 第二档 | **TTFT P99 降幅 ≥ 20%** 且 **TPOT P99 降幅 ≥ 20%** |
| 第三档 | **TTFT P99 降幅 ≥ 30%** 且 **TPOT P99 降幅 ≥ 20%** |
| 两档通用附加 | 每个 backend 的 TPOT P99 不得明显反向恶化；short/medium 的 TTFT 不得被 long/xlong 牺牲；**零失败、零取消、零未完成**；backend × tier 构成一致 |

硬门槛在 `b14_stats.py` 的 `pairs[].hard_gates` 里机器可读；构成门禁在
`check_composition.py` 的 `results[].composition_consistent` 里。

**判定顺序（不许跳步）**：

1. 两面 `hard_gates.both_faces_valid == true`（零失败/零取消/零未完成）。
   不满足 ⇒ **该面作废**，不得进入降幅比较。
2. `composition_consistent == true`。不满足 ⇒ **明确写"构成不一致 ⇒ 该面的改善可能来自流量搬移"**，
   不得直接归因给被测机制。
3. 再看 `drop_p99`（口径 C 为主，口径 L 同时打印）。
4. 再逐格检查 `by_cell_drop`：backend × tier 任一格的 TPOT P99 反向恶化超过阈值，
   或 short/medium 的 TTFT 变差 ⇒ 不达标（即使池化达标）。

---

## 4. 每面必落盘的产物清单

| 路径 | 内容 | 由谁产生 |
|---|---|---|
| `raw\<face>.csv` | 逐请求原始数据（32 列，含 `cache_status`/`length_tier`/`ttft_ms`/`tpot_ms`） | loadgen |
| `env\binaries.json` / `env\binaries-after.json` | 网关/压测器/轨迹/模型/llama dll 的 SHA256 + mtime + 字节数（跑前/跑后） | `b14_run.ps1` |
| `env\metrics-<face>-start.txt` / `-end.txt` | `/metrics` 快照（面起/面末），原生指标的唯一来源 | `b14_run.ps1` |
| `env\cfg-params-<face>.json` | 生效配置的叶子键快照（**文本抽取**，不是 YAML 解析；抽不到记 `missing`） | `b14_run.ps1` |
| `env\cfg-derivations.json`（列在 `summary.json` 的 face 记录里） | 每一处配置替换的 pattern/replacement/命中数 | `b14_run.ps1` |
| `env\backend-<face>-pre.json` / `-post.json` | 后端回显：Mock 用 `/admin/status`；llama 用 `/props` + 启动命令行 + pid | `b14_run.ps1` |
| `env\llama-backend.json` | 真机侧：`n_ctx/slot`、`total_slots`、`model_ftype`、上下文适配预检、impl dll SHA | `b14_run.ps1` |
| `env\trace-source.json` | 冻结轨迹 SHA + 派生短轨迹（若 `-Minutes > 0`）及其构成 | `b14_run.ps1` |
| `gate\gate-log.jsonl` | 所有守卫的机器可读结论（端口独占 / 二进制稳定 / 配置稳定 / 零失败 / 缓存已清 / 上下文适配 / impl 同配置断言 / 无产物漂移） | `b14_run.ps1` |
| `gwlogs\<face>.out.log` / `.err.log` | 网关 stdout（**访问日志 JSON 行在这里** ⇒ `queue_reentries` 的来源）/ stderr | `b14_run.ps1` |
| `run.log` | 运行器自己的 UTF-8 日志（控制台是 GBK，中文回显不可靠） | `b14_run.ps1` |
| `summary.json` | 机器可读总账：arms / faces / 指纹 / 配置 SHA / 轨迹 SHA / 有效面数 | `b14_run.ps1` |
| `env\stats.json` / `stats.md` | 双口径 TTFT/TPOT 分层统计 + 硬门槛 + 配对降幅 | `b14_stats.py` |

---

## 5. 本机 `--help` 全文里**不存在**的东西（防照抄）

| 常见教程里的名字 | 本机实测 | 正确做法 |
|---|---|---|
| `--chunked-prefill` | **不存在** | 用 `-b` / `-ub`，并标"待实测确认"等价性 |
| `--draft` / `--draft-max` / `--draft-min` | **已被移除**（`:404`/`:407` 有明确提示） | 用 `--spec-draft-n-max` / `--spec-draft-n-min` |
| `--prompt-cache` / `--prompt-cache-all` | **不存在** | KV 复用是隐式行为；跨 prompt 复重用 `--cache-reuse` |
| `--disaggregate-prefill` / `--kv-transfer-*` | **不存在** | 登记为"待实现能力"，不得伪造 |
| `--enable-prefix-caching`（vLLM 名） | **不存在**，且本机**无 WSL / torch 为 CPU 版 ⇒ vLLM/SGLang 不可用** | 只能做机制对照，不做实测 |
| `-ngl 99`（9101 实际在用） | 开关存在但**无 CUDA 后端**（`Available devices: (none)`） | 记为 no-op；绝对延迟**不得外推到 GPU** |

