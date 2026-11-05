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
# GATE-HARDENING —— B14 运行器/统计的截断门禁与环境身份加固

> 交付目录：`<WORKSPACE>\tools\l3\_b14\`
> 目标：让"零 5xx / 零 503 / 零取消 / 零未完成"**不再足以**读成通过；让一次运行必须能说出
> 它跑在什么环境上；让截断率事后可审计。
> **未改动**仓库 `<WORKSPACE>\ict-industry-education-innovation-develop`（全轮只读 + 执行其
> `bin\gateway-cap*.exe` 的 `-version` / `-check-config`）。
> 数字标记：**[实测]** = 本轮命令输出；**[推导]** = 由实测值算得；**[假设]** = 未验证；
> **未测量** = 没做，不插值。
>
> **v2 修订（上级裁决 2026-09-27）**：`上下文 clip` 与 `档位上限饱和` **拆成语义不同的两条判据**
> —— clip 是**真缺陷 ⇒ 作废面**；饱和**不是缺陷**，只判「两面饱得是否一样」，不等则**中止比较**。
> 详见 §3.1 / §3.1b / §5.1b；容差标定见 §5.6。

---

## 0. 一句话结论

| 项 | 结论 |
|---|---|
| 截断门禁 | ✅ 已实现并在**负向测试中真实触发**（run exit **4**、面作废、比较不产生） |
| 语义拆分 | ✅ `上下文 clip`（真缺陷⇒作废面）与 `档位上限饱和`（只判跨面剖面）已分开，**各有独立负向测试** |
| 正向不误伤 | ✅ mock 面 121 条、llama 干净面（24 条 + 80 条）与 **9101 真机面 241 条×2**：门禁 **clean**，run exit **0** |
| 环境身份 | ✅ 网关 SHA256/版本/schema 校验/源码新旧 + 后端**结构指纹** + 槽位/上下文 + 模型 SHA 全部落盘 |
| 重启检测 | ✅ 重启被我自己的编排在面进行中触发：`env-identity-stable :: !!`、`restart_detected=true`、**拒绝跨重启池化** |
| 指纹真值表 | ✅ 自证 8/8 + 实测（打 9102/9103）5/5 + 运行器集成负向 1/1 |
| 既有守卫 | ✅ **只扩展未削弱**：既有守卫名逐名核对无缺失，端口独占仍 exit 3，`-DryRun` / `-PreflightOnly` 仍 exit 0 |
| ★ 两条**能凭空造出通过**的路径 | ① 被 clip 污染的面配对干净面 ⇒ `TTFT P99 −99.8% / TPOT P99 −35.2%`；② 跨重启配对 ⇒ `TTFT −31.3% / TPOT −29.5%`。**TPOT 达标线只要 −20%** ⇒ 两条都"达标"。现在两条都被拒绝（§5.1 / §5.5） |
| ★ 9101 真机只读观测 | ✅ `clip = 0`（全部档位）；逐档饱和剖面 short 95.9% / medium 77.1% / long 10.4% / xlong 0%（n=73/48/96/24）。与 M6 的 long/xlong **数值有差异** ⇒ 作为发现上报，未自行调和（§5.7） |
| ⚠️ 标定发现 | 逐档饱和率的**固定 2pp 容差在健康对上会误报**（9101 同轨迹同上限的两面实测最大 Δ=4.17pp，n=48/24）⇒ 改为 **3σ 两比例 z 检验 + 3 条绝对地板**（§5.6） |

---

## 1. 先回答任务书里"你必须实测并报告"的那个问题：后端的真实形状

**这一节全部是抓下来的原文，不是照抄文档。** 原始输出：`gate-evidence\finish-reason-probe.txt`。

### 1.1 llama.cpp（实测 build `b11175-4de092659` = scratch；`b11201-2145525a4` = **9101 真机**）

| 场景 | 命令 | `finish_reason` | usage（实测） |
|---|---|---|---|
| 撞 `max_tokens`（`ignore_eos=true, max_tokens=8`，非流式） | `python -X utf8 scratch\probe_finish.py http://127.0.0.1:9199 short8` | **`"length"`** | `completion_tokens=8, prompt_tokens=31` |
| 同上，**流式**（网关/loadgen 实际走流式） | `... short8stream` | **`"length"`**（末块带 `delta:{}`），随后一个 `choices:[]` 的 usage 块 | `completion_tokens=8, prompt_tokens=31` |
| **上下文被用满**（prompt 2000 + max_tokens 96, n_ctx/slot 2048） | `python -X utf8 scratch\probe_clip.py http://127.0.0.1:9199 2000 96` | **`"length"`** | `completion_tokens=32, prompt_tokens=2016, total_tokens=2048` |
| prompt 本身超 n_ctx（prompt 2040 + 请求 96） | `... probe_clip.py http://127.0.0.1:9199 2040 96` | **HTTP 400**（无 finish_reason） | `{"code":400,"message":"request (2056 tokens) exceeds the available context size (2048 tokens)","type":"exceed_context_size_error"}` |

**两条关键实测事实**（它们决定了门禁的设计）：

1. **llama.cpp 对两种截断都报 `finish_reason:"length"`**：撞上限时 `completion == max_tokens`；
   上下文用满时 `prompt + completion` **恰好等于** `n_ctx`（实测 2016 + 32 = 2048）。
   ⇒ CSV 层面的「`completion>=max_tokens`」与「`prompt+completion>=n_ctx`」就是**逐行
   `finish_reason=="length"` 的等价物**（这是**实测等价**，不是假设）。
2. 任务书提到的第二种失败模式（slot 上下文小于 prompt）在本机实测就是
   `exceed_context_size_error` **HTTP 400**，不带 finish_reason。既有守卫
   `llama-context-fit` 正是拦这个（用 `/tokenize` 真分词，`need = system+prompt+max_tokens`）。

#### 1.1b **9101 真机**上的同形确认（上级授权的只读探测）

原始输出：`gate-evidence\finish-reason-probe-9101.txt`（3 条极小请求，每 ≤64 token；
**不改配置、不重启、不改轨迹**）：

| 场景 | `finish_reason` | usage | `system_fingerprint` |
|---|---|---|---|
| A `ignore_eos=true, max_tokens=4`（非流式） | **`length`** | completion 4 / prompt 30 | `b11201-2145525a4` |
| B 简单指令 `max_tokens=64` | **`stop`** | completion 3 / prompt 37 | 同上 |
| C 同 A 但**流式**（网关/loadgen 走流式） | **`length`** | completion 4 / prompt 30 | 同上 |

⇒ **9101（b11201）与 scratch（b11175）形状一致**：撞上限报 `length`、自然收尾报 `stop`、
流式同样报。这也顺带证明 `finish_reason` 不是写死的常量（**同一台 9101 上 A 报 length、B 报 stop**）：
本机 probe B 之所以在 scratch 上"证不出可变"，只因为 0.5B 模型连 8 token 都停不下来。

### 1.2 Mock 后端（实测 + 源码逐字对照）

| 观测 | 值 |
|---|---|
| `POST /v1/chat/completions`（9001，`max_tokens=16`） | `finish_reason`: **`"stop"`**，`usage.completion_tokens: 16`（**等于** max_tokens） |
| `/admin/status`（9001/9002） | `tokens_range: [1024,1024]`（两端相等 ⇒ 输出被**钉住**）、`kv_pool_tokens: 65536`、`base_latency_ms: 120/260`、`tpot_ms: 8/14` |
| 冒烟面 CSV（121 条计量行，`runs\b14-mock-impl-20260927-041340-smoke30c\raw\r1-BL.csv`） | **121/121 行 `completion_tokens == max_tokens`**（96/192/384/1024 四档逐档全等） |
| 源码 `services\mock-backend\main.go` | `fullResponse` 里 `finish := "stop"` **写死**；`streamResponse` 同；无任何 length 分支。长度：`completionTokens := e.randInt(tokensMin, tokensMax); if *req.MaxTokens > 0 && *req.MaxTokens < completionTokens { completionTokens = *req.MaxTokens }` |

> **⇒ Mock 不实现截断信号。** 它的 `finish_reason` **恒为 `"stop"`**，对本门禁的覆盖率是 **0**。
> 而且它每次都正好吐 `min(tokens_max, max_tokens)` 个 token（本机 `tokens_range=[1024,1024]`
> ⇒ 四档都被客户端上限钉住）——**"`completion>=max_tokens` ⇒ 截断"这条规则直接套到 mock 上
> 会把 100% 的正常行判成截断、把可用的仿真面全部打死**。
>
> **mock 面的门禁因此改用后端自报的输出长度契约**：`tokens_range=[tmin,tmax]`，
> `tmin==tmax` ⇒ 输出被钉住，`completion` 必须逐行等于 `min(tmax, max_tokens)`；
> 不符合契约 = 契约违背（作废）；未钉住时出现饱和才算截断。
> 覆盖率声明写进了产物：`env/backend-contract.json` 的 `gate_coverage`。

### 1.3 逐请求的 `finish_reason` 为什么拿不到（以及替代物）

| 来源 | 是否含 finish_reason | 证据 |
|---|---|---|
| loadgen CSV（`raw/*.csv`） | **不含** | 实测表头：`label,index,trace_index,kind,request_id,backend_id,cache_status,status_code,ttft_ms,tpot_ms,total_ms,prompt_tokens,completion_tokens,error,in_flight,started_at,warmup,dispatch_lag_ms,cache_layer,intent_id,expected_l3_hit,expected_answer_id,rewrite_kind,mutation,changed_slots,answer_fingerprint,length_tier,max_tokens` |
| 网关访问日志（`gwlogs/*.out.log`） | **不含** | 实测 `request` 行字段：`backend_id,cache_role,cache_status,client_ip,duration_ms,error,level,model,msg,path,request_id,retry_skipped_reason,route_explain,semantic_query_ms,status,stream,ts` |
| loadgen 源码（只读） | 只解析 `usage.prompt_tokens` / `usage.completion_tokens` | `tools/loadgen/main.go:2224 extractUsage`；全文 grep `finish_reason` 零命中 |

仓库只读 ⇒ **不能加列**。替代物就是 §1.1 实测等价的两条**逐行结构判据**（饱和 / 上下文 clip），
外加**后端能力探测**（下面 §3.2）把"这个后端到底会不会报 length"钉成证据。

---

## 2. 交付内容（改了什么）

| 文件 | 变更 |
|---|---|
| `b14_run.ps1` | 新增 §2b：`Invoke-HttpJson` / `Get-MockContract` / `Sha-Text` / `Get-StructFingerprint` / `Get-FinishReasonSignal` / `Get-GatewayBuildIdentity` / `Get-NewestSourceMtime` / `Get-BackendIdentity` / `Compare-Identity` / `Test-TruncationGate` / **`Test-SaturationProfile`**；`Invoke-Face` 增 ⑪b 截断门禁与 ⑪c 环境身份复核；主流程增环境身份前置、运行级饱和剖面门禁、`Get-Acceptance`、退出码 4；新产物 `env/environment-identity.json`、`env/backend-contract.json`、`env/mock-contract.json`、`env/truncation-<face>.json`、`env/identity-<face>-post.json`、`env/identity/`；`summary.json` 增 `saturation_profile_gate`；新增 6 个开关（见 §3.5） |
| `b14_stats.py` | 新增 `truncation_block()` / `load_run_context()`；`hard_gates` 增 `a_no_truncation`/`b_no_truncation`；`pairs[].workload_gate`（clip 率逐字相等 + **逐档饱和剖面 z 检验** + 逐档 ratio 漂移）；顶层 `run_acceptance` + `run_context`；`stats.md` 顶部**门禁横幅** + 逐档截断/饱和剖面表；**退出码 4** |
| `b14_identity.py` | **新增**（504 行）：后端结构指纹校验器，含 `--capture` / `--verify` / `--selftest` 真值表 |
| `backend-identity-expected.json` | **新增**：按端口分键的期望结构量（9102/9103/9199），供 `-BackendIdentityExpect` 与 `--expect-json` 共用 |
| `fixtures/` | **新增**：9102/9103 的 `/props` + `/v1/models` 实测抓取件（真值表用**真实数据**，不是编的） |
| `scratch/` | **新增**（测试脚手架，非交付主体）：`make_neg_traces.py`、`make_sat_traces.py`、`make_sat_traces2.py`、`make_clean_trace.py`、`probe_finish.py`、`probe_clip.py`、`probe_9101_finish.py`、`probe_sat_prompts.py`、`analyze_9101_profile.py`、`run_identity_tests.py`、`restart_probe.ps1`、故障注入轨迹 |
| `gate-evidence/` | **新增**：本轮每个验证的原始输出（43 个文件） |
| 顺带修的既有缺陷 | `run.log` 在 RUNBOOK §4 / HARNESS-REPORT §1.3 里列为产物，但 `Say` 只在文件**已存在**时追加，**没有任何地方创建它** ⇒ 从来没被写出来过。现在显式建空文件（只增不减）。 |

### 2.1 自测中**我自己**发现并修掉的缺陷（同类：判据本身坏了而无人察觉）

| # | 缺陷 | 后果 | 修法 |
|---|---|---|---|
| 1 | **两侧指纹规范化不一致**：运行器用 `ConvertTo-Json -Compress`（保持插入序），`b14_identity.py` 用 `sort_keys=True` | 同一个后端算出**两个不同指纹**（`57388e03…` vs `d9af6913…`），**跨工具核对直接失效** —— 与"第七类：判据没执行却被读成绿"同族 | 统一规范化（sorted keys + `,`/`:` 无空白），实测双侧同为 `d9af6913e2154745…` |
| 2 | 期望文件解析：只认 `all(isinstance(v,dict))` 才算"按端口分键的映射" | 这类文件通常带 `schema`/`note` 字符串键 ⇒ 误判成扁平结构 ⇒ **把所有结构量当 None 去比**，产出"期望全空"的**假拒绝** | 改为 `any(isinstance(v,dict))` + 键存在性判定 |
| 3 | `-check-config` 前置未设 `${MAAS_GATEWAY_LLAMA_MODEL}` | `config.real.yaml` 报"配置引用了未设置的环境变量"⇒ 把**正常配置**误判成过期二进制、整轮 exit 1 | 探测前设好该环境变量，并把输出**分类**：`schema_mismatch`（真失败）vs `prerequisite_missing`（只 WARN） |
| 4 | **逐档饱和率的 2pp 固定容差** | 在**一对完全健康的 9101 面**上误报（实测 Δ=4.17pp，纯采样噪声；n=48 时 SE≈8.8pp）⇒ 会逼人加放行开关，最终把门禁废掉 | 改为 **3σ 两比例 z 检验 + 3 条绝对地板**（§5.6） |
| 5 | `run.log` 从未被创建（既有缺陷） | RUNBOOK 承诺的审计轨迹不存在 | 显式建空文件 |

---

## 3. 门禁规则

### 3.1 ★ 语义拆分（v2）：`上下文 clip` 与 `档位上限饱和` **不是一回事**

> **上级裁决（2026-09-27）**：根因是"我把两种完全不同的现象塞进了一条规则"。
> 按 `completion >= max_tokens ⇒ 作废` 执行，**冻结轨迹的短档必然 100% 作废** ——
> 那不是"发现了一个问题"，那是**把轨迹的设计特性误判成缺陷**。

| 现象 | 判据 | 性质 | 处置 |
|---|---|---|---|
| **上下文 clip** | `prompt_tokens + completion_tokens >= n_ctx/slot` | **真缺陷**：后端**装不下**这份工作，模型被**上下文**砍断，而不是被请求自己声明的意图砍断 | **无条件坏样本 ⇒ 作废该面**（`n_context_clipped` / `n_bad_rows` / `truncation_rate`） |
| **档位上限饱和** | `completion_tokens >= max_tokens` | **不是缺陷**：`max_tokens` 是**请求自己声明的天花板** | **不作废面**；只参与「两面逐档饱和剖面是否一致」⇒ 不等则**中止比较**（§3.1b） |
| **mock 契约违背** | 与 `/admin/status.tokens_range` 自报契约不符 | **真缺陷**（后端违约） | **作废该面** |

饱和之所以**不可能**是"作废面"的依据（M6 在 1.5B 上实测冻结轨迹）：`short 96.00/96`
（**100% 饱和，47/48 被砍**）、`medium 176.21/192`（91.8%）、`long 303.60/384`（79.1%）、
`xlong 374.38/1024`（**仅 36.6%**）；M6 原话：「**短档 `max_tokens` 是硬约束（模型想说更多被砍），
长档基本不生效（自然 EOS）**」。本轮 9101 只读观测得到的剖面与之同向（§5.7）。

**被 clip 的行为什么必须让整面作废（而不是剔除后继续）**：`TPOT = decodeMS / max(completion_tokens-1, 1)`；
被 clip 的行分子（解码窗口）与分母同时被缩短但不是同一比例 ⇒ 剔除它们等于按"谁被 clip"做了
**非随机抽样**；两面被 clip 的构成未必相同 ⇒ 剩下的样本不再是同一份工作负载。

### 3.1b ★ 新判据：逐档**饱和剖面**跨面一致（判"是否可比"，不判"是否有效"）

- **同一档的 `max_tokens` 对所有面相同 ⇒ 饱和不改变工作量 ⇒ 两面仍可比**；
- **一旦某面的逐档饱和率与另一面不等 ⇒ 两面解码的 token 数不同 ⇒ 解码窗口不同 ⇒ TPOT 不可比
  ⇒ 中止比较**（**不是**作废面）。

判据（运行器 `Test-SaturationProfile` + `b14_stats.py` 的
`pairs[].workload_gate.saturation_profile_equal` 双重实现，同一套规则）：

```
逐档（short/medium/long/xlong）：
  若 |Δ饱和条数| <= 3                                  ⇒ ok（绝对条数地板，与 check_composition.py 同源）
  否则 z = |Δp| / sqrt(p_pool(1-p_pool)(1/na+1/nb))：
        z > 3.0（3σ）                                   ⇒ mismatch ⇒ **中止比较**
        否则且 |Δp| > 10pp                              ⇒ inconclusive（**不中止**，但必须写明"样本量不足"）
```

`n_saturated` 与 `n_context_clipped` **分开计数、绝不合并**（`per_tier[]` 里逐档都给
`n_saturated` / `saturation_rate` / `n_context_clipped` / `clip_rate` / `n_contract_violation`）。

**不加"把饱和当通过"的开关**（上级明确要求，也是本轮的设计立场）：饱和从来不是"通过与否"的问题，
所以不需要豁免开关；需要的是把「可比性」判据挂到**跨面**这一层，并且**落到退出码**。
三个放行开关（`-AllowTruncation` / `-AllowEnvDrift` / `-AllowIdentityUnverified`）
**都只允许"继续跑完留证据"，不会把作废的面变成有效面，也不会让验收通过**。

### 3.2 后端能力探测（`finish_reason` 到底活不活）

preflight 阶段对被测后端发**两条极小请求**并落盘 `env/backend-contract.json`：
A) `ignore_eos=true, max_tokens=4`（必然撞上限）；B) 正常请求。
- llama：A 回 `"length"` ⇒ `signal_present=true`。**`signal_required=true`**；
  若探测不到 ⇔ 门禁 **fail-closed**（`signal_ok=false`，除非 `-AllowIdentityUnverified`）。
- mock：A 回 `"stop"` ⇒ `signal_present=false`，且 `signal_required=false`
  （覆盖率 0，由契约判据替代）。**这一条如实写进产物，不假装 mock 面有 finish_reason 覆盖。**
- ⚠️ 诚实的限制：probe B 本意是证明"字段可变"，但本机 0.5B 模型连 `max_tokens=8` 都要撞上限
  ⇒ probe B 也回 `"length"`，**证不出"字段可变"**。代码里如实分开记 `signal_varies`；
  字段可变性的真实证据来自 **9101 的只读探测**（同一台机器上 A 报 length、B 报 stop，§1.1b）
  以及正常面观测（干净轨迹 80 条计量行 `sat=0`，即全部是 `"stop"`）。

**替代判据的失效条件（必须显式声明）**：逐请求 `finish_reason` 拿不到（§1.3），
所以 llama 的逐行判据是「`prompt+completion >= n_ctx/slot`」这条**替代判据**。它成立的
**可复核依据**是一行实测：`b11175`/`b11201` 在上下文用满时 `finish_reason=="length"` **且**
`prompt+completion == n_ctx`（2016+32=2048）⇒ 两者在该后端上互为等价。
**失效条件**（任一出现即必须重新标定，不得沿用）：
① 后端不再在上下文用满时报 `length`（此时 `finish_reason_signal.signal_present=false`，门禁按**未证实 fail-closed**）；
② 引擎的 KV 复用 / `n_keep` / 滑动窗口使 `prompt+completion` 与 `n_ctx` 不再是等式；
③ 网关改写请求（如按 `max_context` 截断）使 `usage.prompt_tokens` 不再等于引擎实际装载的 token 数。

### 3.3 环境身份（开跑前落盘，面末复核）

`env/environment-identity.json` 记录：

| 块 | 内容 |
|---|---|
| `gateway_builds.{base,opt}` | `sha256`、`bytes`、`last_write_time`、`-version` 原文与退出码、`-check-config` 的**退出码 + 明确分类**（`schema_mismatch` / `prerequisite_missing`）、`stale_vs_sources`（与仓库最新 `.go` 的 mtime 比较，`newest_source` 一并落盘） |
| `backend_identity_run_start` | **结构指纹**（见下）+ 进程（pid/启动时间/命令行 SHA）+ `/props`（model_path/alias/ftype/n_ctx/total_slots）+ 模型文件 SHA256 |
| `finish_reason_signal` | §3.2 的探测结果原文 |

**结构指纹 = sha256(canonical JSON of {n_embd, n_params, n_vocab, ftype, n_ctx_train})**，
`sort_keys=True, separators=(",",":")`，**不含任何名字或路径**。

> **为什么不能用模型名相等**（实测）：配置里写的是 `BAAI/bge-small-zh-v1.5` /
> `BAAI/bge-reranker-base`，而服务端 `GET /v1/models` 的 `id` 是 GGUF 路径：
> `<WORKSPACE>\tools\l3\_real\..\models\bge-small-zh-v1.5-f16.gguf` /
> `...\bge-reranker-base-q4_k_m.gguf`。**HuggingFace 的 `BAAI/` 前缀不在路径里**，
> reranker 也多出 `-q4_k_m` 后缀 ⇒ 任何"模型名逐字相等"的断言都会在**一台配置正确的
> 机器上失败**（假阴性），同时又挡不住"同名换文件"（假阳性）。
> 产物里显式写 `name_equality_used: false`，`observed_names` 只作人读证据。

**维度检查**：`--probe-embedding-url` 实测 embedding 向量维度并与自报 `n_embd` 比对（见 §5.3）。
**自洽检查**：`/props` 的 `n_ctx` 必须等于 `/v1/models` 的 `n_ctx`。

**判定：**
- 面末身份与本轮开始不一致 ⇒ `env-identity-stable :: !!` ⇒ 该面 **void**
  （`void_reason` 追加 `env-identity-drift`），除非 `-AllowEnvDrift`（显式覆盖，记录在案）。
- 检测到重启 ⇒ `env_identity_gate.restart_detected = true`、
  `cross_restart_pooling_allowed = false`，运行级验收给出「**拒绝跨重启池化**」理由；
  `b14_stats.py` 也会独立读 `summary.json` 的该门禁并复述同一理由（`exit 4`）。
- `-BackendIdentityExpect` 给了期望却对不上 ⇒ **抛错停手**（`BACKEND_IDENTITY_MISMATCH`），
  除非 `-AllowEnvDrift`。

### 3.4 运行级验收与退出码

`summary.json.acceptance`（运行器）与 `stats.json.run_acceptance`（统计，**独立复算**）
都把结论做成字段：`passed` / `reasons[]`。退出码：

| 码 | 含义 |
|---|---|
| 0 | 通过（截断门禁 clean + 环境身份一致 + 全部面有效） |
| 1 | 未处理异常 / 后端身份与声明不符（既有 + 新增） |
| 3 | 端口被占用 —— 不抢占他人实验（**既有，未改**） |
| **4** | **截断门禁 / 环境身份 / 有效面不足 ⇒ 不得被读成通过**（新增） |

`-PreflightOnly` 与 `-DryRun` 不产生测量 ⇒ `acceptance.passed = null`（**不是 true**），
`truncation_gate.executed = false`（**不是 ok**），exit 0 —— 留白被显式标记，不会被读成通过。

### 3.5 新增开关（都只增不减既有行为）

| 开关 | 作用 | **不会**做什么 |
|---|---|---|
| `-AllowTruncation` | 命中后继续跑完，留下诊断证据 | **不会**让该面变成有效面（仍 void，仍 exit 4） |
| `-AllowEnvDrift` | 身份漂移/期望不符时继续 | 记录在案，验收仍报理由 |
| `-AllowIdentityUnverified` | finish_reason 信号探测不到时继续 | 同上 |
| `-BackendIdentityExpect <json>` | 声明期望结构指纹（按端口分键） | 不给则只做可校验性检查 + 记录 |
| `-IdentityFixturesDir` | 指纹 fixture 目录 | — |
| `-FinishProbeMaxTokens` | 能力探测用的极小 max_tokens（默认 4） | 只影响探测，不影响压测 |

---

## 4. 既有守卫：**只扩展，未削弱**

| 检查项 | 状态 |
|---|---|
| 16 条既有守卫 | **逐名核对：一条不少，无一条被放宽、跳过或改写判据。** 脚本里实测的**既有守卫名**（20 个，含 HARNESS-REPORT 表里没列的 `csv-exists` / `ready` / `llama-port-fallback`）：`port-exclusive` / `cache-clear` / `backend-reset` / `binary-stable` / `cfg-stable` / `trace-stable` / `zero-failure` / `measured-count` / `csv-exists` / `impl-same-config` / `impl-distinct-bins` / `llama-context-fit` / `llama-slots-fit` / `llama-port-fallback` / `llama-endpoint-rewritten` / `llama-backend-identity` / `llama-model-follows-props` / `l3-local-endpoints` / `no-artifact-drift` / `ready`<br>（核对命令：`Select-String -Path b14_run.ps1 -Pattern "Write-Gate\s+'?([^']*)'?\s+'([a-z0-9\-]+)'"`，共 28 个唯一守卫名 = 20 既有 + 8 新增） |
| 新增守卫 | `gateway-build-identified`、`finish-reason-signal`、`mock-output-contract`、`backend-identity-fingerprint`、`truncation-free`、`env-identity-stable`、`env-identity-run-end`、**`saturation-profile-consistent`** |
| 端口独占 | ✅ 实测：8080 被占（我自己起的 listener，pid 100072）⇒ `exit 3`，日志 `!! 端口 8080 已被 pid=... 占用 —— 停手（exit 3，不抢占他人实验）`（`gate-evidence\port-exclusive.txt`）。另外两次**意外**验证：8099 被别的进程占用时同样 exit 3 |
| `-DryRun` | ✅ mock exit 0 / llama exit 0（`gate-evidence\dryrun-mock.txt`、`dryrun-llama.txt`）。唯一副作用说明：`-version` 与 `-check-config` 会**短暂拉起 CLI 子进程然后立刻退出**（不监听端口、不发压、不写仓库）；llama 的 `finish_reason` 生成探测在 DryRun 下**跳过**并标 `skipped` |
| `-PreflightOnly` | ✅ exit 0，且 `truncation="skipped: preflight-only"`、`acceptance.passed=null`（`gate-evidence\preflight-only.txt`） |

---

## 5. 验证矩阵（每条：命令 + 原始输出 + 判定）

所有原始输出在 `gate-evidence\`；每个面的完整运行日志在对应 `runs\<run dir>\run.log`。

### 5.1 负向测试（**强制项**）：截断门禁必须真实触发

#### NEG-2（主证据，同时证明**既有预检挡不住**）

**故障注入设计**：scratch 轨迹 `scratch\trace-neg2.jsonl`（由冻结轨迹裁剪 + 逐字段同构，
28 行 = 4 warmup + 24 计量，每档 6 条）。每档内被 `llama-context-fit` **抽到**的 3 条
（`$step=floor(n/3)`，取 k=0,2,4）用**短 system**（62 token），其余 3 条用冻结轨迹的
**长 system**（1856 token）⇒ 预检算出的 `need_max = 1120 ≤ n_ctx 2048` **通过**；
真实请求 `prompt ≈ 1878~1890`，解码预算只剩 ~158~170 token ⇒ **静默截断**。

```powershell
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode impl -Tag neg2-repro `
  -BaselineBin  <repo>\bin\gateway-cap.exe `
  -OptimizedBin <repo>\bin\gateway-cap-fix-6B2AB440.exe `
  -OptimizedCfg <repo>\config\config.real.yaml `
  -BaseUrl http://127.0.0.1:8090 -LlamaPort 9199 -LlamaMaxConcurrency 8 `
  -ModelPath '<MODELS>\qwen2.5-0.5b-q4km.gguf' `
  -L3Mode off -Rounds 1 -Minutes 0 -Concurrency 8 `
  -TracePath <WORKSPACE>\tools\l3\_b14\scratch\trace-neg2.jsonl `
  -TraceSha256 1A99AC10EC814866266599BB67D4D21A3EA967D1E67000E8A32E25D54DFAA4EC `
  -ExpectedTraceLines 28 -ExpectedWarmup 4 -ExpectedMeasured 24
```
（9199 = 我自己的 scratch `llama-server`，`-c 2048 -np 1`；**没有**动 9101/9102/9103）

原始输出（`gate-evidence\run-NEG2-runner-run.log`，关键行）：

```
[gate/OK] llama-context-fit :: preflight          ← 既有预检**通过**（need 1120 ≤ 2048）
[gate/OK] llama-slots-fit :: preflight
[gate/OK] zero-failure :: r1-BL                   ← 零失败（旧判据全过）
[gate/OK] measured-count :: r1-BL
[trunc] short    n=6  mean_ratio=0.840278  min_ratio=0.604167  sat=3  clip=0  viol=0
[trunc] medium   n=6  mean_ratio=0.703125  min_ratio=0.255208  sat=1  clip=2  viol=0
[trunc] long     n=6  mean_ratio=0.483507  min_ratio=0.179688  sat=1  clip=3  viol=0
[trunc] xlong    n=6  mean_ratio=0.188639  min_ratio=0.026367  sat=0  clip=1  viol=0
[trunc] 合计：计量 24 条，坏样本 11 条（截断率 0.458333），池化平均 ratio=0.553887
[gate/!!] truncation-free :: r1-BL
❗ 截断门禁判定该面**作废**：坏样本 11/24 （饱和 5、上下文clip 6、契约违背 0） —— 停手（该面作废；本运行不得被读成通过）
!! 截断门禁命中 ⇒ 终止本轮运行（该面已作废；不作任何降幅比较）
截断门禁：executed=True ok=False any_face_tripped=True
有效面 0/1
!! **本次运行不通过** —— 不得被读成通过
   · 截断门禁命中（面：r1-BL）⇒ 这些面的工作负载已被损坏，绝不能进入降幅比较
   · 有效面 0/1 ⇒ 不是所有面都有效
[runner exit=4]
```

**逐行证据**（`gate-evidence\run-NEG2b-truncation-r1-BL.json` 的 `bad_rows`）与任务书缺陷的对照：

| 行 | tier | max_tokens | completion | prompt | 判据 | ratio |
|---|---|---|---|---|---|---|
| i=23 | xlong | 1024 | 157 | 1891 | 上下文clip（1891+157≥2048） | **0.153** |
| i=7 | long | 384 | 147 | 1901 | 上下文clip | **0.383** |
| i=13 | medium | 192 | 149 | 1899 | 上下文clip | **0.776** |
| i=19 | short | 96 | 96 | 1892 | 饱和 | 1.000 |

> **实测复现了任务书里的缺陷比率**：long `0.383`（任务书 `0.382`）、xlong `0.153`（任务书 `0.135`）。
> 也就是说这次故障注入产生的是**同一类**静默截断，不是另一种人造错误。

**判定：✅ 门禁真实触发，run 退出 4，比较未产生。**
**并且**：旧判据（零失败/零取消/零未完成/计量数足）**全部为 OK**；既有 `llama-context-fit`
**也 OK** —— 说明新门禁**不是**既有守卫的重复。

#### NEG-1（任务书建议的路线：小 slot 上下文 + 冻结轨迹子集）

`scratch\trace-neg1.jsonl`（4 warmup + 24 计量，system **逐字**取自冻结轨迹，1856 token/条）：
`need_max = 2914 > n_ctx 2048` ⇒ 既有 `llama-context-fit` **正确拒绝**；
用既有的诊断放行开关 `-AllowContextOverflow` 通过它之后，新门禁同样命中
（`runs\b14-llama-impl-20260927-071958-gate-neg2c`：坏样本 11/24、截断率 0.458333、
`void_reason=truncation-gate-tripped`、exit 4）。原始输出：
`gate-evidence\run-NEG2-summary.json`、`gate-evidence\run-NEG2-truncation-r1-BL.json`。

> 这两条路线一起说明：**旧的"预检 + 零失败"闸门在两种情形下都能放行损坏的负载**
> —— 一种是预检被放行开关绕过（NEG-1），一种是预检的**抽样**看不到真实的长 prompt（NEG-2）。

### 5.1b ★ 新判据自己的负向测试：**逐档饱和率跨面不等 ⇒ 中止比较**

上级要求："构造两面饱和率不等（例如一面用 96 上限、另一面用 192 上限跑同档）⇒ 必须中止比较并 exit 4。
**没有它，新判据就是未开过火的枪。**"

**第一版（n=2/档）也开不了火，而且这是对的**：Δ=50pp 但 n=2 时两比例之差的 SE=43pp，
z=1.16 < 3σ ⇒ 统计上无法判定。这恰好说明"绝对条数地板 + 3σ"是必要的：**小样本不该开火**。
因此按统计功效重做：**16 条/档**，两面的档位上限做成"确定性饱和差"。

- 先用真实请求**实测**挑 prompt（`gate-evidence\negsat-prompt-probe.txt`）：
  **5/5** 个 prompt 满足「`cap=16` 必饱和（completion==16, `length`）且 `cap=1024` 自然收尾（`stop`）」。
- `scratch\trace-satC.jsonl`（sha `DF95774C…`）：全部档位 `max_tokens = 16`
- `scratch\trace-satD.jsonl`（sha `ADE439C8…`）：全部档位 `max_tokens = 1024`
- 两次运行各自 **exit 0 / 有效面 2/2**（同一轮内两面同轨迹 ⇒ 剖面相同，如实通过）

```powershell
# 两次运行（各 68 行 = 4 warmup + 64 计量；scratch 引擎 9199）
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode impl -Tag negsat2-satC `
  ... -BaseUrl http://127.0.0.1:8091 -LlamaPort 9199 -LlamaMaxConcurrency 4 -Concurrency 4 -Minutes 0 `
  -TracePath ...\scratch\trace-satC.jsonl -TraceSha256 DF95774C96AB94FFE570FCFC3889829B873794C3DAC1EF61FB31B75BEE87CD37 `
  -ExpectedTraceLines 68 -ExpectedWarmup 4 -ExpectedMeasured 64
#（satD 同理，换成 trace-satD.jsonl / ADE439C8…）

# 把两面的 CSV 配起来（跨运行配对，正是"两面档位上限不同"的场景）
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_stats.py `
  --a-csv <satC>\raw\r1-BL.csv --a-tag SAT-C-cap16 `
  --b-csv <satD>\raw\r1-BL.csv --b-tag SAT-D-cap1024 --run-dir <satC>
```

原始输出（`gate-evidence\negsat2-crossface.txt` / `.md` / `.json`，退出码 **4**）：

```
面 SAT-C-cap16    计量=64  失败=0 取消=0 未完成=0   真缺陷坏样本=0  clip率=0.0  契约违背=0  上限饱和率=1.0
面 SAT-D-cap1024  计量=64  失败=0 取消=0 未完成=0   真缺陷坏样本=0  clip率=0.0  契约违背=0  上限饱和率=0.0
   硬门槛: {..., "a_no_truncation": true, "b_no_truncation": true, "both_faces_valid": true}
   工作负载门禁: same_workload=False clip率相等=True(A=0.0,B=0.0)
                 逐档饱和剖面相等=False(z检验3.0σ + 3条地板; mismatch=4, inconclusive=0)
      !! 饱和剖面 mismatch：short  饱和率 1.0 vs 0.0（Δ=1.0000，|Δ条数|=16，z=5.66 > 3.0）
      !! 饱和剖面 mismatch：medium 饱和率 1.0 vs 0.0（Δ=1.0000，|Δ条数|=16，z=5.66 > 3.0）
      !! 饱和剖面 mismatch：long   饱和率 1.0 vs 0.0（Δ=1.0000，|Δ条数|=16，z=5.66 > 3.0）
      !! 饱和剖面 mismatch：xlong  饱和率 1.0 vs 0.0（Δ=1.0000，|Δ条数|=16，z=5.66 > 3.0）
!! **不通过** —— 不得被读成通过
!!   · 逐档**饱和率**跨面不等（z 检验 3.0σ 判 mismatch；绝对条数地板 3 条）⇒ **中止比较**：
!!     两面解码的 token 数不同 ⇒ 解码窗口不同 ⇒ TPOT 不可比。……越界档：long/medium/short/xlong …
[stats exit=4]
```

**判定：✅ 新判据真实开火。** 关键在于：两个面**各自都是有效的 clean 面**
（`both_faces_valid: true`、零失败、零 clip、零契约违背），被拒绝的**只是比较** ——
这正是裁决要求的语义："饱和不是面是否有效的问题，而是面之间是否可比的问题"。
运行器侧的同一判据也在每次运行里执行并落盘
（`summary.json.saturation_profile_gate`，同轮两面同轨迹 ⇒ `ok=true`，见 `gate-evidence\negsat2-satC-summary.json`）。

### 5.2 正向测试：正常配置必须通过（门禁不能乱开火）

#### POS-1 mock 面（正确上下文；仿真后端）

```powershell
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend mock -Mode impl -Tag gate-pos2 `
  -BaselineBin  <repo>\bin\gateway-cap.exe `
  -OptimizedBin <repo>\bin\gateway-cap-fix-6B2AB440.exe `
  -OptimizedCfg <repo>\config\config.dev.yaml -L3Mode off -Rounds 1 -Minutes 0.5 -Concurrency 48
```
原始输出（`gate-evidence\run-POS-mock-summary.json` / 当次控制台）：

```
[trunc] short  n=37 mean_ratio=1  min_ratio=1  sat=0 clip=0 viol=0
[trunc] medium n=24 mean_ratio=1  min_ratio=1  sat=0 clip=0 viol=0
[trunc] long   n=48 mean_ratio=1  min_ratio=1  sat=0 clip=0 viol=0
[trunc] xlong  n=12 mean_ratio=1  min_ratio=1  sat=0 clip=0 viol=0
[trunc] 合计：计量 121 条，坏样本 0 条（截断率 0），池化平均 ratio=1
[gate/OK] truncation-free :: r1-BL / r1-OPT
[gate/OK] env-identity-stable :: r1-BL / r1-OPT
截断门禁：executed=True ok=True any_face_tripped=False
环境身份：same_as_run_start=True restart_detected=False cross_restart_pooling_allowed=True
验收结论：**通过**（截断门禁 clean；环境身份全程一致；全部面有效）
[runner exit=0]
```
（`stats.log` 同步给出 `坏样本=0 截断率=0.0 判定=clean` 与
`工作负载门禁: same_workload=True 截断率相等=True(A=0.0,B=0.0)`。）

**判定：✅ 121/121 行 contract-conformant（`completion == min(1024, max_tokens)` 逐行成立），
门禁 clean，exit 0。** 这一条同时证明"mock 面不会被 S 判据误杀"。

#### POS-2 llama 面（scratch 引擎 `-c 4096 -np 1`，干净轨迹）

```powershell
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode impl -Tag gate-pos-llama-clean `
  ... -BaseUrl http://127.0.0.1:8090 -LlamaPort 9198 -LlamaMaxConcurrency 8 `
  -OptimizedCfg <repo>\config\config.real.yaml `
  -TracePath <WORKSPACE>\tools\l3\_b14\scratch\trace-clean.jsonl `
  -TraceSha256 564B4C8E1F96CFE3C24C0A49F670D674E8EF7C72FABB439DC0851DC3EC05C358 `
  -ExpectedTraceLines 28 -ExpectedWarmup 4 -ExpectedMeasured 24 -Concurrency 8 -Minutes 0
```
原始输出（`gate-evidence\run-POS-llama-clean-summary.json`）：

```
[trunc] 合计：计量 24 条，坏样本 0 条（截断率 0），池化平均 ratio=0.012804
[gate/OK] truncation-free :: r1-BL / r1-OPT
[gate/OK] env-identity-stable :: r1-BL / r1-OPT
验收结论：**通过**   [runner exit=0]
```

> ⚠️ 注意 `mean_ratio ≈ 0.0026~0.0278` —— **极低的 ratio 并没有让门禁开火**，
> 因为那些行是模型**自然收尾**（`finish_reason="stop"`，completion 2~3 token）。
> 这正面说明门禁测的是**机制**（撞上限 / 上下文被用满），**不是** ratio 阈值。
> 任务书里"ratio = 0.135 ⇒ 截断"的相关性成立，但**相关性不是判据**；
> 判据必须是可归因的机制。

### 5.3 身份检测测试（真值表）

#### （a）校验器自证真值表（8 用例，全部走**同一份** `verify()`）

```powershell
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_identity.py --selftest --fixtures-dir fixtures `
  --out env-identity-selftest.json --md gate-evidence\identity-selftest.txt
```
原始输出（`gate-evidence\identity-selftest.txt`）：

| 用例 | want | got | verdict | checks | 拒绝理由 |
|---|---|---|---|---|---|
| P1 bge-small 期望=自报结构 | True | True | PASS | `structural_present:true, fingerprint_match:true, dim_match:true, n_ctx_match:true` | — |
| P2 reranker 期望=自报结构 | True | True | PASS | 同上 | — |
| N1 bge-small 期望 n_embd=768（**故意写错**） | False | False | PASS | `fingerprint_match:false` | 结构指纹不符：`b06b207e…` ≠ `12f5d7e6…`；差异字段 `n_embd` |
| N2 reranker 期望 n_embd=512（**故意写错**） | False | False | PASS | `fingerprint_match:false` | 差异字段 `n_embd` |
| N3 **同名换文件**（保留名字，改 `n_params`） | False | False | PASS | `fingerprint_match:false` | 差异字段 `n_params` |
| N4 探针维度 384 ≠ 自报 `n_embd` 512 | False | False | PASS | `dim_match:false` | 维度探针不符：实测 384 ≠ 自报 512 |
| N5 结构一致但探针缺失 | True | True | PASS | `dim_match:null` | —（"没验证"必须看得见，不得伪装成已验证） |
| N6 `/v1/models` 缺 `meta` | False | False | PASS | `structural_present:false` | 结构量缺失：`n_embd,n_params,n_vocab,ftype` |

**自证结果：8/8 符合期望（校验器确有拒绝能力）。**

#### （b）实测真值表（打**真实在跑**的 9102 / 9103，只读 GET + 一次无状态 embedding 探针）

```powershell
python -X utf8 <WORKSPACE>\tools\l3\_b14\scratch\run_identity_tests.py `
  backend-identity-expected.json scratch\backend-identity-expected-WRONG.json gate-evidence\identity-live-tests.txt
```
原始输出（`gate-evidence\identity-live-tests.txt`）：

| 用例 | 说明 | 目标 | 期望文件 | exit | accepted | 期望 | 判定 |
|---|---|---|---|---|---|---|---|
| T1 | bge-small（配置正确） | 127.0.0.1:9102 | 正确期望 + 真实探针 | 0 | True | True | PASS |
| T2 | reranker（配置正确） | 127.0.0.1:9103 | 正确期望 | 0 | True | True | PASS |
| T3 | bge-small 期望维度**故意写错**为 768（真实 512） | 127.0.0.1:9102 | WRONG | 1 | False | False | PASS |
| T4 | 结构对但探针维度写错（384） | 127.0.0.1:9102 | 正确期望 + `--probe-dim 384` | 1 | False | False | PASS |
| T5 | reranker 期望维度**故意写错**为 512（真实 768） | 127.0.0.1:9103 | WRONG | 1 | False | False | PASS |

**实测真值表：5/5 符合期望。**

指纹与结构量（实测）：

| 服务 | `GET /v1/models` 的 `id`（**不参与判定**） | `n_embd` | `n_params` | `n_vocab` | `ftype` | `n_ctx_train` | 指纹 |
|---|---|---|---|---|---|---|---|
| 9102 | `…\models\bge-small-zh-v1.5-f16.gguf` | 512 | 23691264 | 21128 | F16 | 512 | `b06b207e4bbe7968…` |
| 9103 | `…\models\bge-reranker-base-q4_k_m.gguf` | 768 | 278042881 | 250002 | Q4_K - Medium | 512 | `94dda10e94f8bd98…` |
| 9199（scratch chat） | `<MODELS>\qwen2.5-0.5b-q4km.gguf` | 896 | 630167424 | 151936 | Q4_K - Medium | 32768 | `d9af6913e2154745…` |

维度检查：9102 的 embedding 探针实测 **512**，与其自报 `n_embd=512` **一致**（T1 通过）。
**名字相等的反证**：把期望写成配置里的 `BAAI/bge-small-zh-v1.5` 是**无法**与服务端
`id`（文件路径，无 `BAAI/` 前缀）对齐的 —— 这就是为什么指纹只取结构量。

#### （c）运行器集成负向（`-BackendIdentityExpect` 故意写错）

```powershell
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode impl -Tag id-neg `
  ... -LlamaPort 9199 -PreflightOnly `
  -BackendIdentityExpect <WORKSPACE>\tools\l3\_b14\scratch\backend-identity-expected-9199-WRONG.json
```
原始输出：

```
[identity] 结构指纹校验 exit=1 accepted=False fingerprint=d9af6913e215474569036b2b953aadeeb65147e438cd258fbac69c549be10b24
[ERROR]   [identity] 拒绝理由：结构指纹不符：指纹 d9af6913e2154745 ≠ 期望 b30d7c40e9de66c8；差异字段 n_embd
[INFO]   [identity] name_equality_used=False（模型名只作人读证据，不参与判定）
[WARN]   [gate/!!] backend-identity-fingerprint :: preflight
[ERROR] 未处理异常：BACKEND_IDENTITY_MISMATCH：后端 9199 的结构指纹与 -BackendIdentityExpect 声明的不符：…
[runner exit=1]
```
**判定：✅ 运行器停手。**

> **自测中修掉的两个真实缺陷（都记录在案）**：
> ① 运行器原本用 `ConvertTo-Json -Compress`（保持插入序）、python 用 `sort_keys=True`
> ⇒ 同一个后端算出**两个不同指纹**（`57388e03…` vs `d9af6913…`），"跨工具核对"直接失效。
> 现在两侧统一规范化，实测双侧同为 `d9af6913e2154745…`。
> ② 运行器原本只比对 `all(isinstance(v,dict))` 来判断"按端口分键的期望文件"，
> 而这类文件带 `schema`/`note` 字符串键 ⇒ 误判成扁平结构、把**所有结构量当 None** 去比，
> 产出"期望全空"的**假拒绝**。已改为 `any(isinstance(v,dict))` + 键存在性判定。

### 5.4 正例的边界：上下文足够时，短档"撞上限"是**常态**（不是缺陷）

同一台 scratch 引擎换 `-c 4096`（`need 2914 ≤ 4096`，`llama-context-fit` OK）跑
`scratch\trace-neg1.jsonl`（`system` 逐字取自冻结轨迹）：

```
[gate/OK] llama-context-fit :: preflight
[gate/OK] zero-failure :: r1-BL
[trunc] short  n=6 mean_ratio=0.84375  sat=4 clip=0
[trunc] medium n=6 mean_ratio=0.922743 sat=5 clip=0
[trunc] long   n=6 mean_ratio=0.513021 sat=1 clip=0
[trunc] xlong  n=6 mean_ratio=0.196126 sat=0 clip=0
（旧语义下：坏样本 10/24、截断率 0.416667、面作废、exit 4）
```

原始输出：`gate-evidence\run-LLAMA-adequate-ctx-cap-saturation-summary.json`、
`gate-evidence\run-LLAMA-adequate-ctx-cap-saturation-truncation.json`
（该面 `n_measured=24  clip=0  sat=10  rate=0.416667`）。

> **v2 之后这条不再是"阻断项"**：`clip=0` ⇒ **没有任何真缺陷** ⇒ 面是 **clean 有效面**；
> `sat=10` 只是"短档上限被撞满"，进入**跨面饱和剖面**比对。这就是裁决说的
> "冻结轨迹的短档本来就以饱和为常态"。**唯一还需要真机确认的是剖面对不对得上 M6**（§5.7）。

### 5.5 重启检测（**拒绝跨重启池化**）

编排：`scratch\restart_probe.ps1`（跑一次 llama 面，并在面进行中重启**我自己的** scratch 引擎
9198：`-np 1 -c 4096` → `-np 2 -c 2048`）。原始输出：`gate-evidence\run-RESTART-runner.log`、
`gate-evidence\run-RESTART-summary.json`。

```
[ERROR] ❗ 真机后端在本面期间被替换（pid 138944 -> 119620）⇒ 本面作废      ← 既有守卫
[llama] 实测交付：predicted=-284.415 tok/s（-5008 token / 17.608s）        ← 计数器被重置（真实事故签名）
[gate/!!] zero-failure :: r1-OPT
[gate/!!] env-identity-stable :: r1-OPT
[ERROR] ❗ 环境身份在面 r1-OPT 期间发生了变化：pid 138944 -> 119620（后端被重启）；启动时间变了；
        启动命令行变了（槽位/模型/上下文参数被改）；total_slots 变了（1 -> 2）；n_ctx 变了（4096 -> 1024）
        ⇒ 该面与本轮其它面**不可池化**
环境身份：same_as_run_start=False restart_detected=True cross_restart_pooling_allowed=False
```

`summary.json` 的面状态（实测）：

| 面 | void | void_reason | measured | failures | 截断门禁 |
|---|---|---|---|---|---|
| `r1-BL`（重启前） | **False** | — | 80 | 0 | clean |
| `r1-OPT`（重启中） | **True** | `llama-backend-identity-changed+env-identity-drift` | 80 | 40 | clean |

运行级验收（实测）：
```json
{"passed": false,
 "reasons": ["环境身份在运行期间变化：pid 138944 -> 119620（后端被重启）；启动时间变了；启动命令行变了；total_slots 变了（1 -> 2）；n_ctx 变了（4096 -> 1024）",
             "检测到后端重启 ⇒ **拒绝跨重启池化**（重启前后的测量不得放进同一个统计池）",
             "有效面 1/2 ⇒ 不是所有面都有效"],
 "valid_faces": 1, "total_faces": 2, "truncation_gate_ok": true,
 "env_identity_same": false, "restart_detected": true}
```

统计层的独立复述（`gate-evidence\stats-cross-restart.txt`，退出码 **4**）：
```
!! 硬门槛未全过：b_zero_failures, both_faces_valid
!! 环境身份门禁：检测到后端**重启**（跨重启池化被拒绝）⇒ 重启前后的测量不得放进同一个统计池；
   差异：pid 138944 -> 119620；启动时间变了；启动命令行变了；total_slots 变了（1 -> 2）；n_ctx 变了（4096 -> 1024）
```
> 同一对 CSV 在**不管**身份门禁时会报 `TTFT P99 降幅 = 31.3%`、`TPOT P99 降幅 = 29.5%`
> —— 这正是 HARNESS-REPORT §4.2 描述过的**错误归因**。现在它被明确拒绝。
> （`restart_probe.ps1` 的编排进程在 `WaitForExit` 上挂住，我按 job 取消；runner 本体已完成，
> 结论取自它自己的 `run.log` 与 `summary.json`。）

### 5.6 ★ 容差标定：固定 2pp 会在**健康对**上误报 ⇒ 改 3σ z 检验

**新判据的第一版用固定 2pp 容差，结果在真实数据上立刻误报** —— 这次误报的对象不是负例，
而是 **9101 上的一对完全健康的面**（同轨迹、同档位上限、同模型、同二进制对照）：

| 档 | A 饱和率 | B 饱和率 | Δ | n |
|---|---|---|---|---|
| short | 0.9589 (70/73) | 0.9726 (71/73) | 0.0137 | 73 |
| medium | 0.7708 (37/48) | 0.7292 (35/48) | **0.0417** | 48 |
| long | 0.1042 (10/96) | 0.0938 (9/96) | 0.0104 | 96 |
| xlong | 0.0000 (0/24) | 0.0417 (1/24) | **0.0417** | 24 |

**最大 Δ = 4.17pp**，而 2pp 阈值连 **1σ 都不到**：n=48、p≈0.75 时两比例之差的
SE = √(p(1−p)(1/n_a+1/n_b)) ≈ **8.8pp** [推导]。⇒ 一个"2pp 就中止"的门禁会在
**约 1/4 的正常配对上开火**，比不开火更糟（会逼人加放行开关，最终把门禁废掉）。

**改为统计判据**（与 `check_composition.py` 已确立的「绝对条数地板 + 统计口径」约定同源）：

```
|Δ饱和条数| <= 3                                   ⇒ ok（绝对条数地板）
z = |Δp| / sqrt(p_pool(1-p_pool)(1/na+1/nb))
  z > 3.0（3σ）                                    ⇒ mismatch ⇒ 中止比较
  否则且 |Δp| > 10pp                               ⇒ inconclusive（不中止，写明样本量不足）
```

标定自检（全部 **[实测]**，除注明外）：

| 场景 | Δ | z | 新判据 | 期望 | 结果 |
|---|---|---|---|---|---|
| 9101 健康对 medium | 4.17pp | 0.47 | ok（不中止） | 不误报 | ✅ |
| 9101 健康对 xlong | 4.17pp | 1.01 | ok（abs_count_floor：\|Δ条数\|=1≤3） | 不误报 | ✅ |
| 9101 健康对 long / short | 1.04pp / 1.37pp | 0.24 / 0.44 | ok | 不误报 | ✅ |
| NEG-SAT（n=16/档） | **100pp** | **5.66** | **mismatch ⇒ 中止** | 开火 | ✅ |
| NEG-SAT 第一版（n=2/档） | 50pp | 1.16 | ok（**不该开火**：统计上无法判定） | 不开火 | ✅ |

> 这张表同时说明了为什么**不能**把容差调小到"敏感"：n=2/档时 50pp 的差都测不出来。
> 判据的正确形态是"**统计显著 + 绝对地板**"，而不是"拍一个 pp 数"。

### 5.7 ★ 9101 真机只读观测：逐档饱和剖面（上级授权）

**命令**（冻结轨迹 1 分钟窗口派生；**不改 9101 配置、不重启、不改轨迹文件**，
`-AllowTruncation` 只用于在当时的旧判据下跑完留证据）：

```powershell
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_run.ps1 -Backend llama -Mode impl -Tag obs9101 `
  -BaselineBin  <repo>\bin\gateway-cap.exe `
  -OptimizedBin <repo>\bin\gateway-cap-fix-6B2AB440.exe `
  -OptimizedCfg <repo>\config\config.real.yaml `
  -BaseUrl http://127.0.0.1:8090 -LlamaPort 9101 -LlamaMaxConcurrency 4 `
  -ModelPath '<MODELS>\qwen2.5-1.5b-q4km.gguf' `
  -L3Mode off -Rounds 1 -Minutes 1 -Concurrency 4 -AllowTruncation
```

**环境（只读）**：9101 pid 139984，`-c 32768 -np 4` ⇒ n_ctx/slot **8192**、slots 4、
`qwen2.5-1.5b-q4km.gguf`（Q4_K - Medium，n_params 1777088000，模型文件 SHA `6A1A2EB6…`）、
build **`b11201-2145525a4`**；`llama-context-fit :: OK`（need 2914 ≤ 8192）、
`zero-failure :: OK`、`measured-count :: OK`、`llama-backend-identity :: OK`。

**样本**：1 分钟窗口 = **241 条计量/面**（40 warmup + 241），两面共 482 条 [实测]。
⚠️ **这是窗口子集，不是完整轨迹**（完整轨迹 2640 条计量；按实测 281 请求/180 s 外推
≈ **29 分钟/面**，两面约 1 小时；9101 是与他人共享的引擎，本轮**未跑完整轨迹**）。

**逐档剖面（新语义，`gate-evidence\obs9101-profile-vs-M6.txt`）**：

| 面 | 档 | n | 平均 completion | SE | **饱和率** | clip 率 | 平均 ratio |
|---|---|---|---|---|---|---|---|
| r1-BL | short | 73 | 95.47 | 0.33 | **0.9589** (70/73) | 0 | 0.9944 |
| r1-BL | medium | 48 | 180.77 | 3.84 | **0.7708** (37/48) | 0 | 0.9415 |
| r1-BL | long | 96 | 267.35 | 8.72 | **0.1042** (10/96) | 0 | 0.6962 |
| r1-BL | xlong | 24 | 232.83 | 20.13 | **0.0000** (0/24) | 0 | 0.2274 |
| r1-OPT | short | 73 | 95.67 | 0.23 | 0.9726 (71/73) | 0 | 0.9966 |
| r1-OPT | medium | 48 | 180.02 | 3.86 | 0.7292 (35/48) | 0 | 0.9376 |
| r1-OPT | long | 96 | 265.19 | 8.71 | 0.0938 (9/96) | 0 | 0.6906 |
| r1-OPT | xlong | 24 | 251.17 | 37.00 | 0.0417 (1/24) | 0 | 0.2453 |

**★ `clip = 0`（每一个档位、两个面）** ⇒ 在这份轨迹 + 这个引擎配置下，
**9101 完全没有"上下文装不下"的真缺陷**。这正是裁决要求的分野：真机面**不是**"坏了"，
只是短档命中上限（设计特性）。

#### 与 M6 实测值的对照（**这是发现，不是调和**）

M6 在 1.5B 上的实测：`short 96.00/96（100% 饱和，47/48 被砍）`、`medium 176.21/192（91.8%）`、
`long 303.60/384（79.1%）`、`xlong 374.38/1024（仅 36.6%）`。

| 档 | M6 平均 completion | 本轮（1 分钟窗口，BL） | M6 是否落在 ±2SE | 判定 |
|---|---|---|---|---|
| short | 96.00 | 95.47 ± 0.66 | 是 | ✅ 一致（饱和率：M6 97.9% vs 本轮 95.9%，同向同量级） |
| medium | 176.21 | 180.77 ± 7.68 | 是 | ✅ 一致 |
| long | 303.60 | 267.35 ± 17.44 | **否** | ⚠️ **差异**（本轮低 ~12%） |
| xlong | 374.38 | 232.83 ± 40.26 | **否** | ⚠️ **差异**（本轮低 ~38%） |

**上报（不自行调和）**：short/medium 与 M6 吻合，**long / xlong 明显低于 M6 的数值**，
且超出 ±2SE。可能的原因（**都未验证**，并列在此以免误导）：
① **窗口子集** —— 本轮只用轨迹前 ~70 s 的 24 条 xlong（M6 想必是完整轨迹的 264 行），
两组的 prompt 内容不同；② 引擎/环境与 M6 测量时不一致（9101 的模型文件 SHA `6A1A2EB6…`、
`-c 32768 -np 4` 是**现在**的配置，M6 测量时的配置**未测量**）；
③ 采样随机性（xlong 的 SE 高达 ±40 token）。
**要把 ① 与 ② 分开，需要一次完整轨迹观测**（约 1 小时，与共享引擎的使用冲突）——
本轮**没有做**，因此**不给出结论**。若上级要求，可用 §7 的同一命令把 `-Minutes 1` 换成 `-Minutes 0`。

### 5.8 复算与回归（新语义下的既有结论）

全部为 **[实测]**（`b14_stats.py` 直接对既有 CSV 复算，无需重跑）：

| 用例 | 命令要点 | 结果 | 期望 | 判定 |
|---|---|---|---|---|
| R1 上下文 clip（旧 NEG-2 的 CSV） | `--a-csv <neg2>\r1-BL.csv --b-csv <clean>\r1-BL.csv` | 坏样本 6/24 **全为 clip**；clip 率不等 ⇒ 中止；**exit 4** | 作废 + 中止 | ✅ |
| R2 mock 正例 | `--run-dir <gate-pos2>` | 饱和剖面相等（mock 的饱和=契约符合）；**exit 0** | 通过 | ✅ |
| R3 llama 干净正例 | `--run-dir <gate-pos-llama-clean>` | 剖面相等（全 0）；**exit 0** | 通过 | ✅ |
| R4 跨重启 | `--a-csv <restart>\r1-BL.csv --b-csv <restart>\r1-OPT.csv` | 拒绝跨重启池化；**exit 4** | 拒绝 | ✅ |
| R5 9101 真机健康对 | `--a-csv <obs9101>\r1-BL.csv --b-csv <obs9101>\r1-OPT.csv` | `same_workload=True`；**exit 0** | 通过（不误报） | ✅ |

### 5.9 统计层：clip 不等 ⇒ 中止比较（"能凭空造出通过"的原始数字）

> ⚠️ 本节数字取自 **v2 之前**的那次调用（当时"饱和"也算坏样本，所以率是 0.458333）。
> v2 之后同样一对 CSV 的复算见 §5.8 的 R1：坏样本 6/24 **全为 clip**，结论同样是**中止 + exit 4**
> —— 因为这一对的 A 面本身**有 clip**（真缺陷）。本节保留原始输出，是为了把"伪改善"的量化证据钉住。

```powershell
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_stats.py `
  --a-csv runs\b14-llama-impl-20260927-071958-gate-neg2c\raw\r1-BL.csv  --a-tag NEG-TRUNC `
  --b-csv runs\b14-llama-impl-20260927-072517-gate-pos-llama-clean\raw\r1-BL.csv --b-tag CLEAN `
  --run-dir runs\b14-llama-impl-20260927-071958-gate-neg2c `
  --out runs\...\env\stats-crossface.json --md runs\...\stats-crossface.md
```
原始输出（`gate-evidence\stats-crossface-mismatch.txt`，退出码 **4**）：

```
!! 面 NEG-TRUNC 截断门禁命中：坏样本 11/24（饱和 5、上下文clip 6、契约违背 0），截断率 0.458333
   ⇒ 该面工作负载已被损坏，**不得进入降幅比较**
!! 截断率不等（A=0.458333 vs B=0.0）⇒ **中止比较**：两面不再测量同一份工作负载
!! 逐档平均 completion/max_tokens 漂移 0.809028 超过容差 0.05（最差档 short）⇒ 两面解码窗口不同
!! 硬门槛未全过：a_no_truncation, both_faces_valid
```
`stats.md` 顶部横幅（`gate-evidence\stats-crossface.md`）：
```
> # ⛔ 本次运行 **不通过** —— 不得被读成通过
```
并且**逐档截断率表**与**运行器/统计交叉核对**都在 md 里（`runner_bad` vs `stats_bad`），
可事后审计。

> 同一次配对在**不管**门禁时的输出是 `TTFT P99 降幅=99.8%`、`TPOT P99 降幅=35.2%`
> —— 一个把损坏负载读成"巨大改善"的完整例子。**这就是"被截断污染的运行本可以达标"**：
> 本轮 TPOT 的达标线只要 **−20%**，而 35.2% 远超它 ⇒ 这条作弊路径不只是"结果不可信"，
> 而是**能凭空造出一个通过**。同一份逻辑在身份门禁缺席时给出 `TTFT −31.3% / TPOT −29.5%`（§5.5），
> **也达标** ⇒ **两条独立的路径都能造假通过**，这正是这两道门禁存在的全部理由。

### 5.10 交叉核对真的会开火（自测中意外抓到）

我第一次跑统计层配对时给两面用了**同一个 tag**，统计脚本把两面合并成一个 face，
于是它与运行器自己算的那份对不上，**当场报出**：
```
!! 面 r1-BL 的截断判定在运行器与统计脚本之间**不一致**（runner_bad=11, stats_bad=0）
   ⇒ 门禁实现有分歧，结论不可信
```
这是一次**真实的**实现分歧被门禁抓住（虽然诱因是我的调用错误），说明交叉核对不是装饰。

---

## 6. 未覆盖 / 限制（如实登记）

| # | 事项 | 状态 |
|---|---|---|
| 1 | **9101 完整轨迹**的逐档饱和剖面 | **未测量**。本轮是 **1 分钟窗口（241 条计量/面）**，不是完整轨迹（2640 条）。按实测 281 请求/180 s 外推，完整轨迹 ≈ **29 分钟/面**、两面约 1 小时；9101 是**与他人共享**的引擎，未占用。**long/xlong 与 M6 的差异因此无法归因**（窗口子集 vs 环境变化），见 §5.7 |
| 2 | 9101 在 M6 测量时的**配置**（`-c/-np/模型文件`） | **未测量** ⇒ "环境与 M6 测量时是否一致"**无法回答** |
| 3 | 逐请求 `finish_reason` 落进 CSV | **做不到**（loadgen 不落该字段，仓库只读）。用等价结构判据 + 能力探测替代；**失效条件**已显式写出（§3.2） |
| 4 | mock 面的 `finish_reason` 覆盖 | **为 0**（mock 恒 `"stop"`）。mock 面改由自报契约判定；`env/backend-contract.json.gate_coverage` 与 `finish_reason_coverage` 里**显式声明"mock 面 finish_reason 覆盖率为 0"** |
| 5 | probe B 证明"字段可变"（scratch 0.5B） | **做不到**（模型撞上限）。已在代码与产物里降级为 `signal_varies` 并说明；**9101 上已由 A/B 两条探测证明可变**（§1.1b） |
| 6 | 恶意/说谎后端（`/props` 报大、实际小） | **未覆盖**。C 判据用**实测的** `prompt_tokens` + **自报的** `n_ctx`；若 `n_ctx` 说谎，C 会漏，但跨面比对会因 clip 率/饱和剖面不等而中止。**未测量** |
| 7 | 跨轮次（`-Rounds ≥ 2`）在**轮间**重启 | 逻辑同一套（run-start vs run-end），但**只演示了面内重启**；轮间场景未跑 |
| 8 | 运行器侧的 `saturation_profile_gate` | 每次运行都会执行并落盘，但**同一次运行内两面共用一条轨迹（=同上限）** ⇒ 实际比对的重担在 `b14_stats.py`（跨运行/跨轨迹配对，如 §5.1b）。运行器侧是防御性的第二道 |
| 9 | `check_composition.py` 的 exit 3（样本量不足/无定论） | 保留其"不是失败"的既有语义，验收里记为 `notes` 而非 `reasons`（否则每个冒烟面都会被误判不通过）。**语义取舍已在此登记** |
| 10 | 9102/9103 是否**每面**复核指纹 | 目前只在 `-L3Mode local` 段落登记 + 开跑前记录；**没有**逐面复核 L3 依赖服务。若 L3 服务的模型在面间被换，现有门禁不会拦（`-L3Mode off` 的正式面不受影响） |
| 11 | `-Minutes > 0` 派生短轨迹 | 截断门禁照常工作；但派生轨迹的档位构成与完整轨迹不同，**不得与历史面比构成**（既有说明未变） |
| 12 | NEG-SAT 的稳健性 | 第一版用 n=2/档，饱和度差被模型采样随机性稀释（部分档位"预期饱和却没饱和"，见 `gate-evidence\negsat-crossface.txt`）。**已按统计功效重做为 16 条/档**（§5.1b）；小 n 版本如实保留为"不该开火"的正例 |

### 环境/纪律声明

- **未启停** 9001/9002（只 `POST /admin/reset`，既有约定）与 9101/9102/9103（只读端点）。
  对 mock 的 `finish_reason` 探测额外发了 2×2 条极小请求（`max_tokens=4`），
  不进任何面（每面开跑前照既有约定 `/admin/reset`），副作用已写进 `env/backend-contract.json`。
- 对 **9101** 的只读动作（**上级授权范围内**）：① 读取 `/props`、`/v1/models`、进程命令行；
  ② `finish_reason` 能力探测 **3 条极小请求**（每条 ≤64 token，`gate-evidence\finish-reason-probe-9101.txt`）；
  ③ 冻结轨迹 **1 分钟窗口**观测（241 条计量/面，`-Concurrency 4`）。
  **未做**：改配置、重启、改轨迹文件（`55F3D810…` 保持原样，运行器每次复核 SHA）、
  写进任何验收口径、跑完整轨迹（原因见 §6 #1）。观测期间 9101 的 pid / 启动时间 / 命令行
  / 结构指纹**全程未变**（`env-identity-stable :: OK`）。
- 对 9102 发了 1 次**无状态** embedding 探针（取真实维度）；对 9103 未发生成/重排请求。
- 我**自己启停**了 scratch 引擎：9199（`-c 2048 -np 1` → 后改 `-c 4096 -np 1`）、
  9198（`-np 1 -c 4096`，重启检测测试里被我改成 `-np 2 -c 2048`）。测试结束已全部停止（§8）。
- 仓库**只读**：全轮未写任何文件进 `ict-industry-education-innovation-develop`；
  所有新产物都在 `<WORKSPACE>\tools\l3\_b14\` 下。运行器派生配置写在
  `runs\<run>\cfg\*.derived.yaml`，网关 stdout/stderr 写在 `runs\<run>\gwlogs\`。

---

## 7. 复现命令速查

```powershell
$B14 = '<WORKSPACE>\tools\l3\_b14'
$repo = '<WORKSPACE>\ict-industry-education-innovation-develop'

# --- 0) 结构指纹真值表（自证，8 用例）---
python -X utf8 $B14\b14_identity.py --selftest --fixtures-dir $B14\fixtures `
  --out $B14\env-identity-selftest.json --md $B14\gate-evidence\identity-selftest.txt

# --- 0b) 抓取/刷新 fixture（只读）---
python -X utf8 $B14\b14_identity.py --capture 127.0.0.1:9102 --name bge-small --out-dir $B14\fixtures
python -X utf8 $B14\b14_identity.py --capture 127.0.0.1:9103 --name reranker  --out-dir $B14\fixtures

# --- 0c) 实测真值表（打 9102/9103；含"故意写错期望维度"的负例）---
python -X utf8 $B14\scratch\run_identity_tests.py `
  $B14\backend-identity-expected.json $B14\scratch\backend-identity-expected-WRONG.json `
  $B14\gate-evidence\identity-live-tests.txt

# --- 1) 正向：mock 面（应 exit 0）---
pwsh -File $B14\b14_run.ps1 -Backend mock -Mode impl -Tag gate-pos2 `
  -BaselineBin "$repo\bin\gateway-cap.exe" -OptimizedBin "$repo\bin\gateway-cap-fix-6B2AB440.exe" `
  -OptimizedCfg "$repo\config\config.dev.yaml" -L3Mode off -Rounds 1 -Minutes 0.5 -Concurrency 48

# --- 2) 负向 A：上下文 clip（真缺陷）⇒ 面作废 + exit 4 ---
#     先起一个 scratch 引擎（**不要**动 9101）：
#     llama-server.exe -m <gguf> -c 2048 -np 1 --host 127.0.0.1 --port 9199 --metrics --no-webui
python -X utf8 $B14\scratch\make_neg_traces.py `
  '<WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl' $B14\scratch http://127.0.0.1:9199
pwsh -File $B14\b14_run.ps1 -Backend llama -Mode impl -Tag neg2-repro `
  -BaselineBin "$repo\bin\gateway-cap.exe" -OptimizedBin "$repo\bin\gateway-cap-fix-6B2AB440.exe" `
  -OptimizedCfg "$repo\config\config.real.yaml" `
  -BaseUrl http://127.0.0.1:8090 -LlamaPort 9199 -LlamaMaxConcurrency 8 `
  -ModelPath '<MODELS>\qwen2.5-0.5b-q4km.gguf' `
  -L3Mode off -Rounds 1 -Minutes 0 -Concurrency 8 `
  -TracePath $B14\scratch\trace-neg2.jsonl `
  -TraceSha256 1A99AC10EC814866266599BB67D4D21A3EA967D1E67000E8A32E25D54DFAA4EC `
  -ExpectedTraceLines 28 -ExpectedWarmup 4 -ExpectedMeasured 24
#     变体：-AllowContextOverflow + trace-neg1.jsonl（sha C1F76C2A…）⇒ 既有预检被绕过，新门禁照样命中

# --- 2b) 负向 B：逐档饱和剖面跨面不等（新判据的负向测试）⇒ **中止比较** + exit 4 ---
python -X utf8 $B14\scratch\make_sat_traces2.py $B14\scratch http://127.0.0.1:9199 16
#     satC = 全部档位 cap=16（必饱和）；satD = 全部档位 cap=1024（自然收尾）
#     跑两次（每次 exit 0、2/2 有效面），再把两面 CSV 配起来：
python -X utf8 $B14\b14_stats.py `
  --a-csv <satC>\raw\r1-BL.csv --a-tag SAT-C-cap16 `
  --b-csv <satD>\raw\r1-BL.csv --b-tag SAT-D-cap1024 --run-dir <satC>
#     期望：mismatch=4、z=5.66 > 3σ、same_workload=False、exit 4（两面各自仍 both_faces_valid=true）

# --- 2c) 9101 只读观测（1 分钟窗口；-Minutes 0 即完整轨迹，约 29 分钟/面）---
pwsh -File $B14\b14_run.ps1 -Backend llama -Mode impl -Tag obs9101 `
  -BaselineBin "$repo\bin\gateway-cap.exe" -OptimizedBin "$repo\bin\gateway-cap-fix-6B2AB440.exe" `
  -OptimizedCfg "$repo\config\config.real.yaml" `
  -BaseUrl http://127.0.0.1:8090 -LlamaPort 9101 -LlamaMaxConcurrency 4 `
  -ModelPath '<MODELS>\qwen2.5-1.5b-q4km.gguf' `
  -L3Mode off -Rounds 1 -Minutes 1 -Concurrency 4
python -X utf8 $B14\scratch\analyze_9101_profile.py <run>\raw\r1-BL.csv <run>\raw\r1-OPT.csv

# --- 3) 重启检测（编排：面进行中重启我自己的 scratch 引擎）---
pwsh -File $B14\scratch\restart_probe.ps1 -DelaySec 45

# --- 4) 统计层：截断率不等 ⇒ 中止比较 ---
python -X utf8 $B14\b14_stats.py --a-csv <截断面.csv> --a-tag NEG-TRUNC `
  --b-csv <干净面.csv> --b-tag CLEAN --run-dir <含 summary.json 的目录>

# --- 5) 既有行为回归 ---
pwsh -File $B14\b14_run.ps1 -Backend mock -Mode impl -Tag ev-dry-mock ... -DryRun          # exit 0
pwsh -File $B14\b14_run.ps1 -Backend mock -Mode impl -Tag ev-preflight ... -PreflightOnly  # exit 0
#     端口独占：先占住 8080，再跑 → exit 3
```

---

## 8. 收尾

- scratch 引擎 9199 / 9198（我起的）在验证结束后**已停止**；端口 9198/9199/8090/8091 已释放；
  无残留网关进程。9001/9002/9101/9102/9103 全程未启停。
- 交付产物索引：
  - 报告：`GATE-HARDENING.md`（本文）
  - 改动：`b14_run.ps1`、`b14_stats.py`、新增 `b14_identity.py`
  - 配置/期望：`backend-identity-expected.json`、`fixtures\`
  - 证据：`gate-evidence\`（43 个文件，每条测试的原始输出）+ 各 `runs\<run>\run.log` /
    `summary.json` / `env\truncation-*.json` / `env\environment-identity.json`
  - 测试脚手架（可复现用，非交付主体）：`scratch\`

### 8.1 版本对照（本报告两版的口径差异，避免误读）

| 项 | v1（旧语义） | v2（上级裁决后） |
|---|---|---|
| `completion >= max_tokens` | 坏样本 ⇒ **作废面** | **不作废面**；进入逐档饱和剖面比对 |
| `prompt+completion >= n_ctx` | 坏样本 ⇒ 作废面 | **不变**：坏样本 ⇒ 作废面 |
| mock 契约违背 | 坏样本 ⇒ 作废面 | **不变** |
| 跨面判据 | 截断率逐字相等 | clip 率逐字相等 + **逐档饱和率 3σ z 检验 + 3 条地板** |
| 饱和容差 | —（无） | 3σ + 3 条绝对地板（**替代**第一版的固定 2pp——它会在健康对上误报） |
| 真机面可用性 | 短档饱和 ⇒ 整体作废（阻断项） | 短档饱和**正常**；只有 clip 或剖面不等才拦 |
| 9101 真机结论 | "未测量" | 1 分钟窗口实测：`clip=0`、剖面见 §5.7 |

