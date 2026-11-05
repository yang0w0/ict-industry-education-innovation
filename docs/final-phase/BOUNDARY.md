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
# BOUNDARY.md —— 能力边界：真机 vs 仿真、llama.cpp vs vLLM/SGLang

> 配套文件：`REAL-ENGINE.md`（本构建能力清单）、`REAL-ABLATION.json`（逐项消融原始数据）
> 全部结论基于 `<WORKSPACE>\tools\l3\_real\` 下的原始日志与 JSON。

---

## 0. 先划清三条"测量面"

本机的测量面有**三层**，混淆它们是这类实验最大的错误来源：

| 测量面 | 端口/工具 | 能看到什么 | 看不到什么 |
|---|---|---|---|
| **引擎内部（离线进程）** | `llama-bench.exe`、`llama-batched-bench.exe` | 纯 prefill/decode 吞吐、批大小影响、KV 类型、offload 层数；**无 HTTP、无调度、无排队** | 真实 TTFT、排队、准入、缓存路由、前缀命中率 |
| **引擎端到端（HTTP）** | `llama-server.exe` + `/v1/chat/completions`、`/slots`、`/metrics`、`/props` | 真实 TTFT/TPOT、slot 排队、前缀命中（`cache_n`/`prompt_n`）、投机解码接受率、VRAM | 网关侧策略的任何差异（除非把网关接上） |
| **网关侧（仿真 Mock）** | 9001/9002 上的 Mock 进程 | 选点、准入、排队算法、缓存路由、预算与降级逻辑 | 真实 batching/KV/投机解码/prefill-decode 分离的任何物理事实 |

---

## 1. **只能**在真实后端上验证的指标

以下指标**在仿真 Mock 上无论怎么测都不成立**，因为它们是**引擎的物理行为**，不是调度器可以"决定"的东西：

### 1.1 真实连续批处理（Continuous Batching）
- **实测证据**：`llama-batched-bench` 的 `speed_tg` 随 `npl` 变化：pl=1 → **79.11 tok/s**，pl=32 → **1103.73 tok/s**（13.95×）。
- 为什么 Mock 测不了：Mock 只能用**假定的**批处理模型（例如"吞吐 = 并发 × 单流速率"或某个经验曲线）来猜，无法产生"同一时刻 batch 内 N 条序列共享一次 forward"这个事实。**Mock 上的"批处理收益"是输入假设的回声，不是测量。**
- 真实数字：`llama-batched-bench` pl 1/2/4/8/16/32 → speed_tg 79.11 / 119.94 / 193.49 / 287.17 / 791.56 / 1103.73 tok/s。

### 1.2 KV cache 的真实占用与量化代价
- **实测证据**：`--cache-type-k/v f16` VRAM 3486 MiB vs `q8_0` 3052 MiB，**省 434 MiB**，代价 TPOT +5.2%（7.94 → 8.38 ms）。434 MiB 与理论值吻合（32768 tok × 28 层 × 2 × 2 kv_head × 128 dim × 2 B ≈ 917 MB，q8_0 减半 ⇒ 预期省 ≈437 MiB）。
- 为什么 Mock 测不了：Mock 里的"KV 占用"是配置项或公式，不是分配器实际向 CUDA 申请到的字节数；**Mock 永远不会 OOM，因此也永远测不出"KV 被压爆"这条边界**。
- 真机 OOM 边界实测：`-np 32 -c 131072` 时 VRAM 已 **6814 / 8188 MiB**（free 1143 MiB）⇒ 槽位路线被显存封顶。

### 1.3 投机解码（Speculative Decoding）
- **实测证据**：1.5B target + 0.5B draft，`--spec-type draft-simple --spec-draft-n-max 8`；响应多出 `"draft_n": 396, "draft_n_accepted": 272`（接受率 **68.7%**）。
- **反直觉结论：本机 GPU 上是负收益** —— 单请求 TPOT 7.50 → 10.59 ms（**+41%**）；聚合并发解码 209.23–273.74 tok/s vs 无投机 340.90 tok/s（**−19.7% ~ −38.6%**）。
- 为什么 Mock 测不了：接受率是**两个真实模型在同一提示下的逐 token 一致性**，只能实测。任何"投机解码加速 1.5–2×"的说法在 Mock 上都是**凭空假设**，而且**本机实测方向是反的**。

### 1.4 Prefill/Decode 分离（Disaggregation）
- **实测结论：本构建完全不支持**（见 `REAL-ENGINE.md` §2：help 全文 + `llama-server-impl.dll` 字符串扫描，`disagg`/`kv_transfer`/`nixl`/`mooncake`/`paged_attn`/`radix` 命中数**全为 0**）。
- 因此该能力**在真机上也未能验证**，更不可能在 Mock 上验证。Mock 上任何"PD 分离"的收益都只是**仿真出来的**。

### 1.5 GPU offload 的真实收益
- **实测证据**：`-ngl 99` vs `-ngl 0`：prefill **2.79×**（1469.51 → 4102.21 tok/s），decode **2.75×**（26.46 → 72.72 tok/s）。
- Mock 无法体现"同样的代码在 CPU 与 GPU 上差 2.75×"。

### 1.6 前缀缓存的真实机制与"1 token"效应
- **实测证据**：命中时 `cache_n=1893 / prompt_n=1`；冷启动时 `cache_n=0 / prompt_n=1894 / prompt_ms=311.1`，命中后 `prompt_ms≈10.3–11.8`（**约 28×**）。
- 为什么 Mock 测不了：Mock 只能模拟"命中/未命中"这个布尔量；**它无法产生"命中后只把 1 个 token 放进 KV"这个物理后果**，而这个后果恰恰推翻了"并发压爆 KV"的整条推理（见 §3）。

---

## 2. **仿真 Mock 上也能测**的指标（网关侧）

这些是**调度策略**层面的事，与引擎物理无关，Mock 完全够用，而且**应该**在 Mock 上做，因为真机成本高且不可控：

| 类别 | 具体内容 | 为什么 Mock 够用 |
|---|---|---|
| **选点 / 路由** | 请求分派到哪个实例（轮询、最小负载、亲和、KV 感知） | 只要 Mock 能维护"每实例当前负载/缓存内容"的抽象状态，路由决策就与真实引擎无关 |
| **准入控制** | 队列长度上限、超时丢弃、优先级、限流 | 纯策略；真机上瓶颈是 `-np`（引擎硬上限），但**策略本身**可在 Mock 上穷举 |
| **排队与调度** | FIFO / SJF / 优先级 / 批合并 | 纯算法 |
| **缓存路由** | 前缀指纹、缓存命中预测、single-flight 合并 | 可用 Mock 的哈希表模拟；**但命中的物理收益必须回真机标定**（见 §3 警告） |
| **降级与预算** | 超时降级、缩短输出、模型降级 | 策略层 |
| **多实例编排** | 扩缩容决策、实例健康摘除 | 策略层 |

**⚠️ 关键纪律**：Mock 上可以测"**策略是否按预期做决策**"，但**不能测"该决策带来多少 ms 收益"**。收益数字**必须**来自真机标定。一个在 Mock 上"提升 30% 命中率"的策略，在真机上可能**收益为 0**（本机就是这种情况，见 §3）。

---

## 3. **本机最重要的一条机制结论**（可复用）

> **llama.cpp 的 prompt cache 存放在 `--cache-ram`（默认 8192 MiB）这块独立的 RAM 缓存中，与 slot 的 KV 池是分离的。命中后请求只把新增的 1 个 token 放进 slot 的 KV。**

**实测证据链**：
1. `--cache-ram` 帮助原文：`set the maximum cache size in MiB (default: 8192, -1 - no limit, 0 - disable)`。
2. 命中响应逐字：`"cache_n": 1893, "prompt_n": 1` —— 1893 个 prompt token **全部**来自缓存，真正进 KV 的只有 **1** 个。
3. 并发 32 时命中率仍为 **1.000**，`cache_n` 中位恒为 1868、`prompt_n` 中位恒为 1，**日志无 eviction / context shift**。

**推论（直接推翻一条常见的网关设计假设）**：
- 「`32 并发 × 1856 token = 59,392 token > 32,768 KV` ⇒ KV 会被压爆 ⇒ 网关应做 KV-aware 准入以保住热前缀」——**这个算式不成立**。命中路径下 KV 实际占用只有 `4 slot × (1+32) token`。
- 要复现 KV 压力**必须** `cache_prompt=false` 或冷缓存。二者都是**配置/流量形态**问题，**不是网关选点能解决的问题**。
- 所以：**"KV-aware 准入"在 llama.cpp 上打不到前缀缓存这一层。** 网关若基于这个假设做亲和路由，收益为 0。

**推论 2（前缀亲和路由的收益上限）**：
- 轨迹里只有 **4 个不同的 system 段**（每个 ≈1856 token），而实例只有 2 个 ⇒ **每个实例在开跑几秒内就把 4 个前缀全部缓存住**，此后**任何**路由策略都命中，**两个臂同时享受同一收益，不产生 ON/OFF 差**。
- 实测支持：并发 4/8/16/32 下命中率 0.900 / **1.000** / **1.000** / **1.000**。⇒ **低并发下"前缀亲和路由"在本轨迹上没有可测收益。**

**推论 3（真正可动的杠杆在哪）**：
- 前缀缓存的巨大收益是**引擎侧的、默认开启的**：c=32 时 cache ON vs OFF → TTFT p50 **1221.46 vs 5428.56 ms（4.44×）**、聚合解码 **314.61 vs 85.98 tok/s（3.66×）**、TPOT **12.00 vs 38.31 ms（3.19×）**。
- 但 TTFT 的**涨幅**全部来自**排队**：cache ON 时 `prompt_ms` 中位全程只有 7–22 ms（prefill 从未堵），而 TTFT p50 从 27.6 ms(c=1) 涨到 13802 ms(c=32)，且 `ttft_min` 全程保持 22–27 ms 可证。
- ⇒ **网关的真实抓手是"准入 + 排队"（`-np` 是引擎侧硬上限），不是"前缀亲和"。** 且实测表明**降排队与降 TPOT 在真机上不冲突**：TPOT p50 在缓存开启时几乎与并发无关（c=8→32 为 11.73→12.00 ms）。

**推论 4（唯一被高并发暴露出的真实网关杠杆 —— 惊群）**：
- 把 `-np` 提到 16/32 后，前缀命中率**不再是 100%**（np=16/32 冷启动那一波落到 **0.75–0.86**），`prompt_n` 回涨。
- 根因：**同前缀请求同时到达时的惊群（thundering herd）** —— 多个 slot 在同一时刻都发现缓存尚未就绪，于是**各自独立 prefill**。
- ⇒ **这是网关真正能动、且真机上可测的一个杠杆：single-flight / 前缀排队合并 / 首请求预热点。** 低并发测不出来，只有高并发才暴露。

---

## 4. llama.cpp 相对 vLLM / SGLang **缺什么**，网关能否替代

| 能力 | vLLM | SGLang | **llama.cpp（本构建 b11201）** | 网关能否替代？ |
|---|---|---|---|---|
| **PagedAttention / 分页 KV** | ✅ 核心特性 | ✅ | ❌ `paged_attn` 字符串命中 **0**；KV 按 slot 整体分配（`n_ctx_slot`） | **不能**。没有分页就无法做跨请求的 KV 块级共享与细粒度淘汰；网关拿不到块表，无法介入。**只能靠"多开实例 + 网关分流"粗粒度绕开。** |
| **RadixAttention / 前缀树共享** | ⚠️ 有限 | ✅ 核心特性 | ❌ `radix` 命中 **0**。llama.cpp 用 `--cache-ram` 的**整前缀匹配** + `-sps`（`--slot-prompt-similarity`，默认 0.10）近似 | **部分可替代**：网关可做**前缀指纹 → 实例亲和**，但收益上限受 §3 限制（本轨迹上为 0）。**无法替代细粒度共享。** |
| **Prefill/Decode 分离（PD 分离）** | ✅ | ✅ | ❌ **完全不支持**（§1.4） | **不能**。网关最多做"请求级分流"（把长 prompt 请求与短请求分到不同实例），**不是** KV 的 prefill→decode 传递。属于**另建系统**，不是网关功能。 |
| **Continuous Batching** | ✅ | ✅ | ✅ **有**（`-cb`，默认开；`-np`） | 不需要替代。 |
| **Chunked Prefill** | ✅ 显式开关 | ✅ | ✅ **有**（`-b`/`-ub`，默认 2048/512；无独立布尔开关） | 不需要替代。 |
| **前缀缓存** | ✅ | ✅ | ✅ **有**（`--cache-prompt`，默认开；`--cache-ram` 8192 MiB） | 不需要替代，但**机制不同**（见 §3）。 |
| **投机解码** | ✅ | ✅ | ✅ **有**（`--spec-type`，默认 none） | 不需要替代；但**本机实测为负收益**。 |
| **多实例张量并行** | ✅ | ✅ | ⚠️ 仅 `--rpc`（ggml RPC 远程设备注册），**不是** vLLM 式的 TP 编排 | 不能替代。 |
| **显式 metrics/可观测** | ✅ | ✅ | ✅ `/metrics`（Prometheus，含 `llamacpp:prompt_tokens_total`、`tokens_predicted_total`、`n_busy_slots_per_decode`）、`/slots`、`/props`、`/health` | 不需要替代。**注意 `/metrics` 需显式 `--metrics`（默认 disabled），`/slots` 默认 enabled。** |
| **Embedding / Rerank 端点** | ⚠️ 需另起 | ⚠️ | ✅ **本构建自带**：`--embeddings`（实测 `/v1/embeddings` dim=512）、`--reranking`（实测 `/v1/rerank` 返回 `relevance_score`） | 不需要替代。 |

### 4.1 一句话总结差距
llama.cpp 在**单机推理**这一层是完整的（批处理、分块 prefill、前缀缓存、投机解码、offload、可观测全都有），**真正缺的是"服务化 / 分布式"那一层**：
- **缺分页 KV（PagedAttention）** ⇒ 无法做块级 KV 复用与细粒度淘汰；
- **缺基数树前缀共享（RadixAttention）** ⇒ 只有整前缀匹配；
- **缺 PD 分离** ⇒ 无法把 prefill 与 decode 放到不同实例；
- **缺张量并行编排** ⇒ 无法跨卡扩展单模型。

**网关能替代的部分**：请求级的分流、准入、排队、实例亲和、single-flight 去重（§3 推论 4）。
**网关替代不了的部分**：以上四项全部。它们需要在**引擎内部**改，网关看不到 KV 块表、拿不到 prefill 中间态、也没有 KV 传输通道。

---

## 5. CPU-only 构建下：什么能外推、什么**绝对不能**外推

本机原始分发包 `<WORKSPACE>\tools\l3\llamacpp\`（b11175）是 **CPU-only**（无 `ggml-cuda.dll`/cudart）。虽然本轮已改用 CUDA 构建，但 CPU 数据仍有一份，必须严格划界：

### ✅ **可以外推**（机制性、比例性结论）
| 结论 | CPU 实测 | GPU 实测 | 可外推的理由 |
|---|---|---|---|
| 前缀缓存命中把 `prompt_n` 降到 1 | `cache_n=1025, prompt_n=1` | `cache_n=1893, prompt_n=1` | **机制**，与后端无关 |
| 前缀缓存大幅降低 TTFT | 8356.12 → 61.34 ms（136×） | 5428.56 → 1221.46 ms（4.44×） | 方向一致，倍率不同但**机制**同一 |
| `cache_n`/`prompt_n` 语义、`--cache-ram` 与 slot KV 分离 | 一致 | 一致 | 代码路径同一 |
| 命中率在并发下不退化、无驱逐 | — | 1.000（c≤32） | 机制性 |
| `-b`/`-ub` 越大 prefill 越快 | — | 1.94×（llama-bench） | 机制性 |

### ❌ **绝对不能外推**
| 项目 | 原因 |
|---|---|
| **任何绝对延迟数字**（TTFT、TPOT、prompt_ms） | CPU 与 GPU 差 2.75×（decode）/ 2.79×（prefill），且排队行为完全不同 |
| **任何绝对吞吐数字**（tok/s） | CPU 聚合解码 ≈ **23 tok/s** vs GPU **344–792 tok/s**，差 15–34× |
| **VRAM 占用与 OOM 边界** | CPU 构建**根本不进显存**，`nvidia-smi` 看不到该 PID；KV 量化省显存这类结论**完全无法**在 CPU 上得出 |
| **`-ngl` 的作用** | CPU 构建下 `-ngl` **完全不生效**（`--list-devices` 返回 `(none)`），恒等于 `-ngl 0` |
| **投机解码收益** | 负收益的**成因**（GPU 上 batch=1 的 kernel 启动开销占主导）在 CPU 上不成立；CPU 上 draft 模型省下的算力占比不同，**必须重新测** |
| **首字延迟/TPOT 的比值关系** | CPU 上 TPOT 40.73 ms、GPU 上 7.94 ms，两者瓶颈不同（CPU 是算力，GPU 是显存带宽），**比值不可迁移** |
| **"该配置能否承载 X tok/s"** 一类容量结论 | 完全不可迁移 |

### 一条最容易被误用的
> **"前缀缓存减少的 prefill token 比例"可以外推**（1894→1，即 99.95% 的 prompt token 被省下）；
> **但"由此省下的毫秒数"绝对不能外推**（CPU 省下 8289 ms，GPU 只省下 300 ms）。

---

## 6. 环境重建备忘（网络与构建）

| 事项 | 实测结论 |
|---|---|
| `api.github.com` | ✅ 可达（HTTP 200），可查 release 元数据 |
| `github.com/.../releases/download/...`（**资产 CDN**） | ❌ **被墙**：`release-assets.githubusercontent.com` 不可达，curl/HEAD 对原始 URL **一律 15 s 超时** |
| `https://ghfast.top/<原始 github 下载 URL>` | ✅ **可用**，实测 1.5–6.2 MB/s |
| `https://gh-proxy.com/<原始 github 下载 URL>` | ✅ 可用 |
| `ghproxy.net` / `hub.gitmirror.com` | ❌ 不可用 |
| 本机是否有 CUDA 运行时 | ❌ 无：全盘未搜到系统级 `cudart64*.dll` / `cublas*.dll` / nvrtc，CUDA Toolkit 未安装；`<MODELS>\.tools\llama\` 只有 `ggml-cuda.dll` 而无运行时，实测 `--list-devices` 返回 `(none)` |
| **需要的两个包** | `llama-b11201-bin-win-cuda-13.4-x64.zip`（145.3 MB）+ `cudart-llama-bin-win-cuda-13.4-x64.zip`（403.9 MB），解包到**同一目录** |
| **更省的备选** | `llama-b11201-bin-win-vulkan-x64.zip` **仅 31.5 MB**，**不需要 cudart**，实测 `Vulkan0: ... (7956 MiB, 7188 MiB free)` 同样可 `-ngl 99` |
| **中文路径坑** | PowerShell 向原生 exe 传 `<MODELS>\...` 会被**转码损坏**（`llama_bench: error: failed to load model '<ABS>\????7\...'`）。**解决：建 ASCII 目录联接** `New-Item -ItemType Junction -Path <ABS>\dsh_llm -Target '<MODELS>'`，之后一律用 `<ABS>\dsh_llm\*.gguf`。（`llama-server.exe` 经 `Start-Process -ArgumentList` 启动则不受影响。） |
| 控制台编码 | python 加 `-X utf8`；命令输出 `2>&1 \| Out-File <log> -Encoding UTF8` 再读 |

---

## 7. 结论：本项目该在哪里测什么

| 要验证的东西 | 该在哪测 | 理由 |
|---|---|---|
| 网关选点 / 准入 / 排队 / 缓存路由 / 降级策略 | **Mock（9001/9002）** | 纯策略，Mock 可穷举、可复现、零成本 |
| 策略带来的**实际 ms / tok/s 收益** | **必须真机标定** | Mock 上是输入假设的回声 |
| 批处理 / 分块 prefill / KV 量化 / offload 的收益 | **真机**（`llama-batched-bench`、`llama-bench`） | 引擎物理行为 |
| 负载承载能力（能否零失败跑完轨迹） | **真机**（`llama-server` + 并发压测） | 实测：**不能**，见 `REAL-ABLATION.json` G 项 |
| PD 分离 / PagedAttention / RadixAttention | **本机无法验证** | llama.cpp 不支持；需换 vLLM / SGLang |
| 网关 single-flight 去重（惊群） | **真机高并发 + Mock 策略** | 真机暴露现象（命中率 1.000→0.75），Mock 验证策略 |

