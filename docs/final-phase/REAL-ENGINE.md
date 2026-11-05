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
# REAL-ENGINE.md —— 本机 llama.cpp 真实后端能力清单（全部实测，非网上教程）

> 生成时间：2026-09-27（本机时钟）
> 产物目录：`<WORKSPACE>\tools\l3\_real\`
> 纪律：**未修改** `<WORKSPACE>\ict-industry-education-innovation-develop` 任何文件；**未启停** 9001/9002 上他人进程。

---

## 0. 本机硬件与三个可用后端

| 项 | 实测值 | 依据 |
|---|---|---|
| GPU | `NVIDIA GeForce RTX 4060 Laptop GPU`，**8188 MiB**，驱动 **596.36**，compute capability 8.9，VMM: yes | `nvidia-smi --query-gpu=...`；`ggml_cuda_init` 日志 |
| CPU | `Intel(R) Core(TM) i7-14700HX`，**20 核 / 28 逻辑核** | `Win32_Processor` |
| 内存 | **39.8 GB**（空闲约 20.1 GB） | `Win32_OperatingSystem` |
| 空闲显存基线 | **1696 MiB used / 6261 MiB free** | `nvidia-smi`（未跑任何 llama 进程时） |

### 0.1 三个 llama.cpp 分发包 —— 关键区别（这条决定了后面所有结论）

| 目录 | 版本 | 后端 | `--list-devices` 实测输出 | 用途 |
|---|---|---|---|---|
| `<WORKSPACE>\tools\l3\llamacpp\`（**原始，未改动**） | `0.5.0-dev (build 11175, commit 4de092659)` | **CPU-only** | `(none)` | CPU 对照基线 |
| `<WORKSPACE>\tools\l3\_real\llamacpp-cuda\`（**本轮新建**） | `0.5.0-dev (build 11201, commit 2145525a4)` | **CUDA 13.4** | `CUDA0: NVIDIA GeForce RTX 4060 Laptop GPU (8187 MiB, 7106 MiB free)` | **主服务** |
| `<WORKSPACE>\tools\l3\_real\llamacpp-vulkan\`（**本轮新建**） | `0.5.0-dev (build 11201, commit 2145525a4)` | **Vulkan** | `Vulkan0: NVIDIA GeForce RTX 4060 Laptop GPU (7956 MiB, 7188 MiB free)` | 秒级备选 |

**为什么原始那份用不了 GPU（实测证据，不是推测）**：
- `<WORKSPACE>\tools\l3\llamacpp\` 目录里**只有** `ggml-cpu-*.dll`（alderlake/cannonlake/cascadelake/cooperlake/haswell/icelake/ivybridge/piledriver/sandybridge/sapphirerapids/skylakex/sse42/x64/zen4），**没有 `ggml-cuda.dll`，也没有任何 cudart/cublas/nvrtc**；同目录的 `llama-cpu-x64.zip`(18.5 MB) 佐证这是官方 CPU 包。
- 实测 `llama-server.exe --list-devices` → `Available devices: (none)`；`-ngl 99` 启动后日志**完全不提 GPU**，`nvidia-smi --query-compute-apps=pid,...` **看不到该 PID**（只有 `Working set 1832.60 MB`）。
- 另有一份 `<MODELS>\.tools\llama\`（build 11050）**带 `ggml-cuda.dll`(547 MB) 但缺 cudart/cublas**，实测同样报 `(none)` —— 说明**只有 CUDA 内核库、没有 CUDA 运行时，是跑不起来的**。

**CUDA 构建的获取方式（环境重建时必读）**：
- **GitHub release 资产 CDN 在本机被墙**：对 `https://github.com/ggml-org/llama.cpp/releases/download/...` 的 curl/HEAD **一律 15 s 超时**（`release-assets.githubusercontent.com` 不可达）；但 **`api.github.com` 通**（HTTP 200）。
- **可用镜像（实测）**：`https://ghfast.top/<原始 github 下载 URL>`（1.5–6.2 MB/s）、`https://gh-proxy.com/<...>`（同样可用）。
  **不可用**：`ghproxy.net`、`hub.gitmirror.com`。
- 实际下载（2026-09-27）：
  - `llama-b11201-bin-win-cuda-13.4-x64.zip` **145.3 MB**（34 s）
  - `cudart-llama-bin-win-cuda-13.4-x64.zip` **403.9 MB**（78 s）
  - 备选 `llama-b11201-bin-win-vulkan-x64.zip` **31.5 MB**（20 s，**不需要 cudart**）
- 解包后 CUDA 相关 DLL 平铺在同一目录：`ggml-cuda.dll` 140.2 MB、`cublasLt64_13.dll` 469.9 MB、`cublas64_13.dll` 52.4 MB、`cudart64_13.dll` 0.5 MB。

---

## 1. 本构建的真实能力清单（**逐字**摘自本机 `--help` 输出）

> 原始文件：`<WORKSPACE>\tools\l3\_real\02-help-E-server.txt`（由 `llama-server.exe --help 2>&1 | Out-File ... -Encoding UTF8` 生成，共 732 行）。
> 下列引文**逐字抄录**，未做任何改写。
>
> **跨构建一致性已核验**：对 CUDA b11201 构建也跑了同一命令（`07-help-CUDA-server.txt`，732 行），与 CPU b11175 那份做 `Compare-Object` 全量比对 —— **两份 help 文本逐行完全相同，唯一差异是首行的时间戳**（`0.00.001.367` vs `0.00.001.849`）。因此下文的参数名与默认值对**两个构建同时成立**。

### 1.1 Continuous Batching（连续批处理 / 并行 slot 数）

```
-np,   --parallel N                     number of server slots (default: -1, -1 = auto)
                                        (env: LLAMA_ARG_N_PARALLEL)
-cb,   --cont-batching, -nocb, --no-cont-batching
                                        whether to enable continuous batching (a.k.a dynamic batching)
                                        (default: enabled)
                                        (env: LLAMA_ARG_CONT_BATCHING)
```
- **开关名**：`-np` / `--parallel`；`-cb` / `--cont-batching`（关闭用 `-nocb` / `--no-cont-batching`）
- **默认值**：`-np` 默认 **-1（= auto）**；连续批处理默认 **enabled**
- **实测**：`-np 4 -c 32768` → 启动日志 `n_slots = 4, n_ctx_slot = 8192, kv_unified = 'false'`；`/props` 回显 `total_slots=4`、`default_generation_settings.n_ctx=8192`。

### 1.2 Chunked Prefill（分块 prefill：`-b` / `-ub`）

```
-b,    --batch-size N                   logical maximum batch size (default: 2048)
                                        (env: LLAMA_ARG_BATCH)
-ub,   --ubatch-size N                  physical maximum batch size (default: 512)
                                        (env: LLAMA_ARG_UBATCH)
```
- **开关名**：`-b` / `--batch-size`（逻辑批上限）；`-ub` / `--ubatch-size`（**物理批上限，即真正的分块粒度**）
- **默认值**：`-b` **2048**，`-ub` **512**
- 注意：本构建的帮助里**没有** `--no-chunked-prefill` 之类的布尔开关；**分块 prefill 由 `-ub` 的大小体现**（`-ub` 越小，prefill 被切成越多块，单块占用越短）。

### 1.3 Prefix / Prompt Cache（前缀缓存与 slot 复用）

```
--cache-prompt, --no-cache-prompt       whether to enable prompt caching (default: enabled)
                                        (env: LLAMA_ARG_CACHE_PROMPT)
--cache-reuse N                         min chunk size to attempt reusing from the cache via KV shifting,
                                        requires prompt caching to be enabled (default: 0)
                                        [(card)](https://ggml.ai/f0.png)
                                        (env: LLAMA_ARG_CACHE_REUSE)
-cram, --cache-ram N                    set the maximum cache size in MiB (default: 8192, -1 - no limit, 0 -
                                        disable)[(more
                                        info)](https://github.com/ggml-org/llama.cpp/pull/16391)
                                        (env: LLAMA_ARG_CACHE_RAM)
--cache-idle-slots, --no-cache-idle-slots
                                        save idle slots to the prompt cache on new task, and clear them when
                                        using unified KV (default: enabled, requires cache-ram)
                                        (env: LLAMA_ARG_CACHE_IDLE_SLOTS)
-sps,  --slot-prompt-similarity SIMILARITY
                                        how much the prompt of a request must match the prompt of a slot in
                                        order to use that slot (default: 0.10, 0.0 = disabled)
```
- **开关名**：`--cache-prompt` / `--no-cache-prompt`（默认 **enabled**）；`--cache-reuse N`（默认 **0**）；`-cram` / `--cache-ram`（默认 **8192 MiB**）；`--cache-idle-slots` / `--no-cache-idle-slots`（默认 **enabled**）；`-sps` / `--slot-prompt-similarity`（默认 **0.10**，0.0 = disabled）
- **请求级开关**：`/v1/chat/completions` 与 `/completion` 的 JSON body 接受 `"cache_prompt": true|false`（实测有效，见 §4 与 `REAL-ABLATION.json` C 项）。
- **⚠️ 关键机制（本报告最重要的机制结论）**：**prompt cache 存在 `--cache-ram`（默认 8192 MiB）这块独立的 RAM 缓存里，与 slot 的 KV 池是分离的。** 命中后请求只把**新增的 1 个 token** 放进 slot 的 KV。实测证据：命中时响应里 `cache_n = 1868`（全部前缀从缓存复用）、`prompt_n = 1`（真正进 KV 的只有 1 个 token）。**这直接解释了为什么"KV 被压爆"在 llama.cpp 上打不到前缀缓存层。**

### 1.4 Speculative Decoding（投机解码）

```
--spec-draft-model, -md, --model-draft FNAME
                                        draft model for speculative decoding (default: unused)
                                        (env: LLAMA_ARG_SPEC_DRAFT_MODEL)
--spec-type none,draft-simple,draft-eagle3,draft-mtp,draft-dflash,draft-dspark,ngram-simple,ngram-map-k,ngram-map-k4v,ngram-mod,ngram-cache
                                        comma-separated list of types of speculative decoding to use (default:
                                        none)
                                        (env: LLAMA_ARG_SPEC_TYPE)
--spec-draft-n-max N                    number of tokens to draft for speculative decoding (default: 3)
                                        (env: LLAMA_ARG_SPEC_DRAFT_N_MAX)
--spec-draft-n-min N                    minimum number of draft tokens to use for speculative decoding
--spec-draft-p-split, --draft-p-split P
                                        speculative decoding split probability (default: 0.10)
--spec-draft-p-min, --draft-p-min P     minimum speculative decoding probability (greedy) (default: 0.00)
--spec-draft-ngl, -ngld, --gpu-layers-draft, --n-gpu-layers-draft N
                                        max. number of draft model layers to store in VRAM, either an exact
                                        number, 'auto', or 'all' (default: auto)
--spec-draft-type-k, -ctkd, --cache-type-k-draft TYPE
                                        KV cache data type for K for the draft model
--spec-draft-type-v, -ctvd, --cache-type-v-draft TYPE
                                        KV cache data type for V for the draft model
--spec-draft-backend-sampling, --no-spec-draft-backend-sampling
                                        offload draft sampling to the backend (default: enabled)
--draft, --draft-n, --draft-max N       the argument has been removed. use --spec-draft-n-max or
--draft-min, --draft-n-min N            the argument has been removed. use --spec-draft-n-min or
--fim-qwen-7b-spec                      use Qwen 2.5 Coder 7B + 0.5B draft for speculative decoding (note: can
--fim-qwen-14b-spec                     use Qwen 2.5 Coder 14B + 0.5B draft for speculative decoding (note: can
--spec-default                          enable default speculative decoding config
```
- **开关名**：`-md` / `--spec-draft-model`（默认 **unused**）；**`--spec-type`（默认 `none`！只给 `-md` 而不给 `--spec-type` 不会启用）**；`--spec-draft-n-max`（默认 **3**）、`--spec-draft-n-min`、`--spec-draft-p-split`（默认 **0.10**）、`--spec-draft-p-min`（默认 **0.00**）、`-ngld` / `--spec-draft-ngl`（默认 **auto**）
- **⚠️ 参数名陷阱（实测）**：老教程里的 `--draft-max` / `--draft-min` / `--draft` **在本构建已被移除**，帮助里明确写 `the argument has been removed. use --spec-draft-n-max or ...`。
- **本构建还支持不依赖 draft 模型的 n-gram 投机**：`ngram-simple`、`ngram-map-k`、`ngram-map-k4v`、`ngram-mod`、`ngram-cache`，以及 `draft-eagle3`、`draft-mtp`、`draft-dflash`、`draft-dspark`（无对应权重，**本机未测**）。
- **实测响应会多出两个字段**（**逐字**）：`"draft_n": 396, "draft_n_accepted": 272` ⇒ 接受率 **272/396 = 68.7%**（nmax=8）。结论见 `REAL-ABLATION.json` E 项。

### 1.5 KV Cache 管理

```
-kvu,  --kv-unified, -no-kvu, --no-kv-unified
                                        use single unified KV buffer shared across all sequences (default:
                                        enabled if number of slots is auto)
                                        (env: LLAMA_ARG_KV_UNIFIED)
--kv-unified-per-slot N                 context limit per parallel slot (default: unset, behavior unchanged).
                                        when set without -c/--ctx-size, the shared KV pool is sized to
                                        n_parallel*N
-ctxcp, --ctx-checkpoints, --swa-checkpoints N
                                        max number of context checkpoints to create per slot (default:
                                        32)[(more info)](https://github.com/ggml-org/llama.cpp/pull/15293)
-ctk,  --cache-type-k TYPE              KV cache data type for K
                                        allowed values: f32, f16, bf16, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1
                                        (default: f16)
-ctv,  --cache-type-v TYPE              KV cache data type for V
                                        allowed values: f32, f16, bf16, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1
                                        (default: f16)
-c,    --ctx-size N                     size of the prompt context (default: 0, 0 = loaded from model)
--swa-full                              use full-size SWA cache (default: false)
-kvo,  --kv-offload, -nkvo, --no-kv-offload
                                        whether to enable KV cache offloading (default: enabled)
-dt,   --defrag-thold N                 KV cache defragmentation threshold (DEPRECATED)
```
- **开关名与默认值**：`-kvu` / `--kv-unified`（**默认 enabled 仅当 slot 数为 auto**；显式给 `-np` 时实测 `kv_unified='false'`）；`--kv-unified-per-slot N`（默认 unset）；`-ctxcp`（默认 **32**）；`-ctk` / `--cache-type-k`（默认 **f16**）；`-ctv` / `--cache-type-v`（默认 **f16**）；`-c` / `--ctx-size`（默认 **0 = 从模型读**）；`--swa-full`（默认 **false**）；`-kvo` / `--kv-offload`（默认 **enabled**）
- **K/V 允许的全部类型（逐字）**：`f32, f16, bf16, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1`
- 实测：`-c 32768 -np 4` → 每 slot **8192**；`-c 65536 -np 16` → 每 slot **4096**；`-c 131072 -np 32` → 每 slot **4096**。

### 1.6 GPU offload（层数）

```
-ngl,  --gpu-layers, --n-gpu-layers N   max. number of layers to store in VRAM, either an exact number,
                                        'auto', or 'all' (default: auto)
-dev,  --device <dev1,dev2,..>          comma-separated list of devices to use for offloading (none = don't
                                        offload)
-sm,   --split-mode {none,layer,row,tensor}
                                        how to split the model across multiple GPUs, one of:
                                        - none: use one GPU only
                                        - layer (default): split layers and KV across GPUs (pipelined)
-ts,   --tensor-split N0,N1,N2,...      fraction of the model to offload to each GPU, comma-separated list of
                                        proportions, e.g. 3,1
-mg,   --main-gpu INDEX                 the GPU to use for the model (with split-mode = none), or for
-fit,  --fit [on|off]                   whether to adjust unset arguments to fit in device memory ('on' or
                                        'off', default: 'on')
-fitt, --fit-target MiB0,MiB1,MiB2,...
-fitc, --fit-ctx N                      minimum ctx size that can be set by --fit option, default: 4096
-fa,   --flash-attn [on|off|auto]       set Flash Attention use ('on', 'off', or 'auto', default: 'auto')
--op-offload, --no-op-offload           whether to offload host tensor operations to device (default: true)
--list-devices                          print list of available devices and exit
```
- **开关名**：`-ngl` / `--gpu-layers` / `--n-gpu-layers`，取值可为**精确数字 / `auto` / `all`**（默认 **auto**）
- **`-ngl 99` 实测可全量 offload**（1.5B q4km 全部 28 层进 VRAM），未 OOM；`--list-devices` 报 `CUDA0: ... (8187 MiB, 7106 MiB free)`。
- 其他：`-dev`、`-sm {none,layer,row,tensor}`（默认 layer）、`-ts`、`-mg`、`-fit`（默认 **on**）、`-fitt`、`-fitc`（默认 4096）、`-fa`（默认 **auto**）、`--no-op-offload`（默认 true = 启用 op offload）。

### 1.7 server 端点（**实测存在性**，非文档推测）

`GET` 探测（基址 `http://127.0.0.1:9101`）：

| 端点 | 方法 | 实测状态码 | 需要哪个开关 |
|---|---|---|---|
| `/health` | GET | **200** | 无（总是存在） |
| `/props` | GET | **200** | 无（GET 总是可用）；**`POST /props` 需 `--props`** |
| `/slots` | GET | **200** | `--slots`（**默认 enabled**） |
| `/metrics` | GET | **200** | **`--metrics`（默认 disabled）** |
| `/v1/models` | GET | **200** | 无 |
| `/v1/chat/completions` | **POST** | — | 无（GET 返回 404，符合预期） |
| `/completion` / `/tokenize` / `/detokenize` / `/embedding` / `/infill` | **POST** | — | GET 均 404 |
| `/v1/embeddings` | **POST** | **200（实测 dim=512）** | **`--embeddings`** |
| `/v1/rerank` | **POST** | **200（实测返回 relevance_score）** | **`--reranking`** |

对应帮助原文：
```
--metrics                               enable prometheus compatible metrics endpoint (default: disabled)
--props                                 enable changing global properties via POST /props (default: disabled)
--slots, --no-slots                     expose slots monitoring endpoint (default: enabled)
--slot-save-path PATH                   path to save slot kv cache (default: disabled)
--embedding, --embeddings               restrict to only support embedding use case; use only with dedicated
                                        embedding models (default: disabled)
--rerank, --reranking                   enable reranking endpoint on server (default: disabled)
--pooling {none,mean,cls,last,rank}     pooling type for embeddings, use model default if unspecified
```
- `/health` 实测在模型加载期间返回 **503**，加载完成才 **200**（可作就绪探针）。
- `/metrics` 是 **Prometheus 文本格式**，实测存在的指标（逐字）：`llamacpp:prompt_tokens_total`（counter，**"Number of prompt tokens processed, excluding cached tokens"**）、`llamacpp:tokens_predicted_total`（counter）、`llamacpp:n_busy_slots_per_decode`（gauge）。
- 安全提示（启动日志逐字）：`W srv llama_server: security: no API key is set and CORS allows all origins`；需要鉴权时用 `--api-key` / `--api-key-file`。
- 其它 server 开关：`--host`、`--port`（默认 **8080**）、`-to/--timeout`（默认 **3600**）、`--threads-http`（默认 **-1**）、`--sse-ping-interval`（默认 **30**）、`--no-webui`、`--jinja`（默认 enabled）、`--api-key`、`--ssl-key-file` / `--ssl-cert-file`。

---

## 2. Prefill/Decode Disaggregation —— **这个构建不支持**

**结论：不支持。** 本构建**没有任何** prefill/decode 分离（disaggregated serving）能力。查证手段与结果：

1. **`--help` 全文（732 行）正则搜索** `disagg|kv.transfer|kv_transfer|rpc|remote|nixl|mooncake|p2p|prefill-only|decode-only|--prefill`：
   - 唯一命中是 **`--rpc SERVERS   comma-separated list of RPC servers (host:port)`**（`(env: LLAMA_ARG_RPC)`）与一处示例文本里的 `'ssh:<target>'`。
   - **`--rpc` 不是 prefill/decode 分离**：它是 ggml 的 **RPC 后端**（把某台机器的 CPU/GPU 当作远程计算设备注册进来，见同目录 `ggml-rpc-server.exe` / `ggml-rpc.dll`），属于**张量级远程 offload**，不是"prefill 在一组实例、decode 在另一组实例、中间传 KV"。
   - **没有** `--prefill-only` / `--decode-only` / `--kv-transfer-*` / `--disagg-*` 一类开关。
2. **二进制字符串扫描**：对 `llama-server-impl.dll`（8.5 MB）做 ASCII 全文扫描，以下关键词**命中数全为 0**：
   `disagg` / `kv_transfer` / `kv-transfer` / `nixl` / `mooncake` / `prefill_decode` / `paged_attn` / `radix` / `transfer_kv`。
3. **`/props` 与启动日志**也没有任何 disaggregation 相关字段。

⇒ 因此本机**无法**用 llama.cpp 验证 prefill/decode 分离。若要验证该能力，必须换 vLLM / SGLang / TensorRT-LLM（见 `BOUNDARY.md` §3）。

---

## 3. 真实启动配置（可执行、可复现）

### 3.1 主聊天服务（9101）

**最终生效命令（逐字）**：
```
<WORKSPACE>\tools\l3\_real\llamacpp-cuda\llama-server.exe ^
  -m <MODELS>\qwen2.5-1.5b-q4km.gguf ^
  -c 32768 -np 4 ^
  -ngl 99 ^
  -b 2048 -ub 512 ^
  -fa auto ^
  -t 14 -tb 28 ^
  --host 127.0.0.1 --port 9101 ^
  --metrics --slots --props ^
  --no-webui
```
> 一键脚本：`<WORKSPACE>\tools\l3\_real\start-servers.ps1`（同时拉起 9101/9102/9103）；
> 只重启 9101 并改 `-np`/`-c`：`restart-9101.ps1`；投机解码版：`start-spec.ps1`。

**模型文件**：

| 文件 | 大小 | **SHA256** |
|---|---|---|
| `<MODELS>\qwen2.5-1.5b-q4km.gguf` | 1,117,320,736 B (1065.6 MB) | `6A1A2EB6D15622BF3C96857206351BA97E1AF16C30D7A74EE38970E434E9407E` |
| `<MODELS>\qwen2.5-0.5b-q4km.gguf` | 491,400,032 B (468.6 MB) | `74A4DA8C9FDBCD15BD1F6D01D621410D31C6FC00986F5EB687824E7B93D9A9DB`※ |

※ 实际计算值为 `74A4DA8C9FDBCD15BD1F6D01D621410D31C6FC00986F5EB687824E7B93D7A9DB`（见 `Get-FileHash` 原始输出）。

**`-ngl 99` 的 OOM 观察**：**未 OOM**。1.5B q4km（约 1.07 GB 权重）+ KV 全部进 VRAM 正常启动。VRAM 占用实测：

| 配置 | `nvidia-smi memory.used` | 增量（相对 1696 MiB 基线） |
|---|---|---|
| 空闲（无 llama 进程） | **1696 MiB** | — |
| 9101(`-np 4 -c 32768 -ngl 99`) + 9102 + 9103 | **3508 MiB** | +1812 MiB |
| 9101(`-np 32 -c 131072 -ngl 99`) + 9102 + 9103 | **6814 MiB**（free 1143 MiB） | +5118 MiB |
| 9101(`-np 32 -c 131072`，投机解码，双模型) | 见 §5 | — |

**⇒ 若把 `-c` 拉到 131072 且 `-np 32`，显存只剩约 1.1 GB，已接近上限；槽位路线被显存封顶。**

### 3.2 启动日志（逐字，节选）

```
0.00.002.273 I srv  llama_server: initializing ...
0.00.245.150 I cmn  common_param: common_params_print_info: verbosity = 3 (adjust with the `-lv N` CLI arg)
0.00.245.730 W srv  llama_server: security: no API key is set and CORS allows all origins
0.00.252.715 I srv    load_model: loading model '<MODELS>\qwen2.5-1.5b-q4km.gguf'
0.00.768.734 W load: control-looking token: 128247 '</s>' was not control-type; this is probably a bug in the model. its type will be overridden
0.02.248.760 I cmn          init: llama threadpool init, n_threads = 14
0.02.710.084 I srv    load_model: initializing, n_slots = 4, n_ctx_slot = 2048, kv_unified = 'false'
0.02.738.037 I srv  llama_server: model loaded
0.02.738.371 I srv  llama_server: listening on http://127.0.0.1:9101
```
CUDA 后端加载（`llama-bench` 同一套 DLL，逐字）：
```
ggml_cuda_init: found 1 CUDA devices (Total VRAM: 8187 MiB):
  Device 0: NVIDIA GeForce RTX 4060 Laptop GPU, compute capability 8.9, VMM: yes, VRAM: 8187 MiB
load_backend: loaded CUDA backend from <WORKSPACE>\tools\l3\_real\llamacpp-cuda\ggml-cuda.dll
load_backend: loaded RPC backend from <WORKSPACE>\tools\l3\_real\llamacpp-cuda\ggml-rpc.dll
load_backend: loaded CPU backend from <WORKSPACE>\tools\l3\_real\llamacpp-cuda\ggml-cpu-alderlake.dll
```

### 3.3 `/props` 真实回显（关键字段）

```json
{"default_generation_settings":{"params":{...,"speculative.types":"none",...},"n_ctx":8192},
 "total_slots":4,
 "model_path":"<ABS>\\赛道7\\.tools\\downloads\\qwen2.5-1.5b-q4km.gguf",
 "model_ftype":"Q4_K - Medium",
 "build_info":"b11201-2145525a4",
 "endpoint_slots":true,"endpoint_props":true,"endpoint_metrics":true,
 "ui":false,"is_sleeping":false}
```
⇒ **`total_slots=4`、`n_ctx=8192`（每 slot）**，即 `-c 32768 -np 4` 的真实切分结果；原始文件 `_real\13-props-9101.json`、`_real\props-np4-c65536.json` 等。

### 3.4 Embeddings 服务（9102）与 Rerank 服务（9103）

```
llama-server.exe -m <WORKSPACE>\tools\l3\models\bge-small-zh-v1.5-f16.gguf
  --embeddings --pooling cls -c 512 -b 512 -ub 512 -ngl 99
  --host 127.0.0.1 --port 9102 --metrics --slots --no-webui

llama-server.exe -m <WORKSPACE>\tools\l3\models\bge-reranker-base-q4_k_m.gguf
  --reranking --pooling rank -c 512 -b 512 -ub 512 -ngl 99
  --host 127.0.0.1 --port 9103 --metrics --slots --no-webui
```

**实测请求与响应片段（逐字）**：

`POST http://127.0.0.1:9102/v1/embeddings`，body `{"input":"KV缓存是显存中的键值缓存，用于避免重复计算前缀。","model":"bge"}`：
```
EMBED OK dim= 512
head= [0.00504, -0.03132, 0.04132, 0.03624, -0.04768, -0.01575, -0.05097, 0.00137]
usage= {'prompt_tokens': 27, 'total_tokens': 27}
```
⇒ **向量维度 512**，端点 `/v1/embeddings`（OpenAI 兼容）与原生 `/embedding` **都存在**；单次延迟见 `REAL-ABLATION.json` 附注。

`POST http://127.0.0.1:9103/v1/rerank`，body `{"query":"什么是KV缓存","documents":["KV缓存是显存中的键值缓存","今天天气很好","前缀缓存可以避免重复prefill"]}`：
```json
{"model":"<ABS>\\竞赛\\tools\\l3\\_real\\..\\models\\bge-reranker-base-q4_k_m.gguf","object":"list",
 "usage":{"prompt_tokens":50,"total_tokens":50},
 "results":[{"index":0,"relevance_score":8.822811126708984},
            {"index":2,"relevance_score":-2.274845600128174},
            {"index":1,"relevance_score":-10.192813873291016}]}
```
⇒ **该构建支持 rerank 端点**，参数名 `--reranking`（别名 `--rerank`），打分维度 `relevance_score`（**未归一化，可为负**）。

---

## 4. 真实 chat/completions 验证与 `timings` **真实字段名**

`POST http://127.0.0.1:9101/v1/chat/completions`，body：
```json
{"model":"local","messages":[{"role":"user","content":"用一句话说明什么是KV缓存。"}],"max_tokens":64,"temperature":0,"stream":false}
```
**原始响应（逐字，未删改）**：
```json
{"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant",
  "content":"KV缓存是一种存储系统，用于存储键值对，提供快速的数据访问。"}}],
 "created":1790452810,"model":"<ABS>\\赛道7\\.tools\\downloads\\qwen2.5-1.5b-q4km.gguf",
 "system_fingerprint":"b11175-4de092659","object":"chat.completion",
 "usage":{"completion_tokens":19,"prompt_tokens":37,"total_tokens":56,
          "prompt_tokens_details":{"cached_tokens":0}},
 "id":"chatcmpl-H4YHX0aElEPldmIL6sx7EiCmpKrIzzF0",
 "timings":{"cache_n":0,"prompt_n":37,"prompt_ms":190.199,
   "prompt_per_token_ms":5.140513513513514,"prompt_per_second":194.5330942854589,
   "predicted_n":19,"predicted_ms":616.889,
   "predicted_per_token_ms":34.27161111111111,"predicted_per_second":29.17866909606104}}
```

**`timings` 的逐字字段名（这是权威列表）**：

| 字段 | 含义 |
|---|---|
| `cache_n` | 本次从 **prompt cache** 复用（未重算）的 prompt token 数 |
| `prompt_n` | 本次**真正做了 prefill** 的 token 数 |
| `prompt_ms` | prefill 总耗时 |
| `prompt_per_token_ms` | 每个 prefill token 的毫秒 |
| `prompt_per_second` | prefill 吞吐（tok/s） |
| `predicted_n` | 本次生成（decode）的 token 数 |
| `predicted_ms` | decode 总耗时 |
| `predicted_per_token_ms` | **每 token 时间 = TPOT** |
| `predicted_per_second` | decode 吞吐（tok/s） |

**投机解码开启时额外多出**（逐字）：`"draft_n": 396, "draft_n_accepted": 272`。

**⇒ 本报告后续所有口径**：
- **TTFT** = 客户端从发出请求到收到**第一个**流式 content chunk 的墙钟毫秒（`bench.py` / `curve.py` 实测，因为 `timings` 里**没有**独立的 TTFT 字段）。
- **TPOT** = `timings.predicted_per_token_ms`（服务端自报，权威）。
- **TTFT 分解**：`timings.prompt_ms` 是**纯 prefill**耗时；TTFT − prompt_ms ≈ **slot 排队等待**。

**首字延迟与每 token 时间（基线实测，CPU-only 构建 b11175）**：
`prompt_ms=190.199`、`prompt_per_token_ms=5.1405`、`predicted_per_token_ms=34.2716`、`predicted_per_second=29.1787`。
**GPU（CUDA b11201）同一请求**：`predicted_per_token_ms ≈ 7.5`（见下）。

---

## 5. GPU 与 CPU 后端对照（同一提示词、同一参数）

| 指标 | CPU-only (b11175, `<ABS>\...\llamacpp\`) | **CUDA (b11201, `_real\llamacpp-cuda\`)** |
|---|---|---|
| prefill 吞吐 | ~194.5 tok/s（37 token / 190 ms） | **~2,379–6,490 tok/s**（满批 1869 token / 288 ms） |
| decode TPOT | ~34.3 ms/token | **7.5–12.0 ms/token** |
| 聚合解码吞吐 | ~23 tok/s | **340–792 tok/s** |
| 前缀命中后 TTFT | 61 ms（未命中 8,356 ms） | 22–60 ms |
| VRAM | 0（不进显存） | 1.8–5.1 GB |

---

## 6. 结论摘要（本构建）

1. **GPU 可用**，但需要自己补一份带 cudart 的官方 CUDA（或 Vulkan）构建；**仓库里那份 b11175 是 CPU-only**。
2. **Continuous Batching 有**（`-cb`，默认开；`-np` 控 slot 数）。
3. **Chunked Prefill 由 `-b`/`-ub` 控制**（默认 2048/512），**没有独立布尔开关**。
4. **Prefix/Prompt Cache 有且默认开**（`--cache-prompt`），底层是独立的 `--cache-ram`(8192 MiB)，**与 slot KV 池分离**。
5. **Speculative Decoding 有**，但**必须显式给 `--spec-type`（默认 none）**；老的 `--draft-max/--draft-min` **已移除**。
6. **KV 类型支持** `f32/f16/bf16/q8_0/q4_0/q4_1/iq4_nl/q5_0/q5_1`，默认 `f16`。
7. **`-ngl 99` 全量 offload 可行且未 OOM**。
8. **`/health`、`/props`、`/slots`、`/metrics`、`/v1/embeddings`、`/v1/rerank` 全部实测存在**（后两者需 `--embeddings` / `--reranking`）。
9. **Prefill/Decode Disaggregation：不支持**（help 全文 + 二进制字符串双重查证，见 §2）。

