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
# L3 two-stage semantic cache — latency budget derived from measurement

> **Stage 2 continues in `L3-BUDGET-2.md`** (Qdrant hop, candidate-length cap, concurrency, runtime
> model identity). It **supersedes §9 of this file**: once the measured Qdrant hop is in the ledger the
> 45 ms budget no longer holds at p99 (needs 45.97 ms → **48 ms**), the candidate cap is **600** chars
> derived from four real LLM answers, and a new more serious defect was found — the rerank score is
> **not reproducible** (bimodal even when quiet).

**Scope**: measure the live llama.cpp services on this machine, then derive (not guess) a correct
latency budget for the gateway's L3 semantic cache (stage 1 exact-prefix lookup, stage 2
embedding → reranker).

**Question under test** (the suspected defect): *"the reranker on 9103 was measured at p50 34.2 ms
for 2 candidate documents, which is larger than the 25 ms stage timeout; therefore stage 2 times out
on essentially every request and the semantic half of L3 is a no-op in production."*

**Verdict — REFUTED as stated, but a real defect exists next to it.**
The 2-candidate rerank is **not** 34.2 ms; it is **p50 15.64 ms / p95 23.97 ms** (measured, varying
content). The 25 ms timeout fires on **2.3%** of 2-candidate requests, not ≥95%.
**However**: the *merged* config sets `rerank_candidates: 5`, and at **5 candidates the measured
exceedance rate over 25 ms is 81.7%**. So "stage 2 fails open on most requests" is **directionally
correct with the wrong cause**, and the cause matters — see §7.

Labels used throughout: **[M]** measured · **[D]** derived by arithmetic from [M] · **[A]** assumed / not measured.

---

## 1. Constraints honoured

| Constraint | Status |
|---|---|
| Do not start or stop any process | Honoured — no process was started or killed. Only HTTP requests to already-listening ports. |
| Mock backends on 9001/9002 keep running | Honoured — never contacted (port check only). |
| Real services 9101/9102/9103 already up | Honoured — 9102 and 9103 used; 9101 never contacted. |
| Do not modify `ict-industry-education-innovation-develop` | Honoured — read-only reads of `config/*.yaml` and `tools/l3/gate.py`. Nothing written. |
| Never run `gofmt -w` / `go fmt` / `go build` / `go test` | Honoured — no Go tooling invoked. |
| Do not start Qdrant | Honoured. **Qdrant is intentionally not running**; `Test-NetConnection 127.0.0.1:6333` = `False`. Consequence: the vector-store hop of stage 2 could **not** be measured at all (§9). |
| No GPU inference from Python | Honoured — only HTTP calls to the running services. |

**Additional not-listening services discovered** (relevant to provenance, §7):
`127.0.0.1:18081` (embedding) and `127.0.0.1:18082` (rerank) are **not listening** — both return
`listening=False`. These are the endpoints that `config/config.dev.yaml` actually points at.

---

## 2. Live services and the exact shapes used

`GET /v1/models` and `GET /props` on all three ports returned HTTP 200. Authoritative facts:

| Port | Model | `total_slots` | `n_ctx` | build | flags (from `_real\start-servers.ps1`) |
|---|---|---|---|---|---|
| 9101 | `qwen2.5-1.5b-q4km.gguf` | — | — | b11201 | chat, `-np 4 -c 32768 -ngl 99` (not used) |
| 9102 | `bge-small-zh-v1.5-f16.gguf`, dim 512 | **4** | **512** | b11201 | `--embeddings --pooling cls -ngl 99` |
| 9103 | `bge-reranker-base-q4_k_m.gguf` | **4** | **512** | b11201 | `--reranking --pooling rank -ngl 99` |

Reranker startup log (verbatim, `_real\srv9103-rerank.err.log`):
`initializing, n_slots = 4, n_ctx_slot = 512, kv_unified = 'true'`

### 2.1 Embedding request/response — verbatim

```
POST http://127.0.0.1:9102/v1/embeddings
{"input":"KV缓存是显存中的键值缓存，用于避免重复计算前缀。","model":"bge"}
```
```json
{"model":"bge","object":"list","usage":{"prompt_tokens":27,"total_tokens":27},
 "data":[{"embedding":[0.005044590216130018,-0.03131677582859993, ... 512 floats ... ],
          "index":0,"object":"embedding"}]}
```
* `data[].embedding` length = **512** [M]. `data[].index` present and ordered 0..n-1.
* **Batch is supported** [M]: `{"input":["q1","q2","q3","q4"],"model":"bge"}` → HTTP 200,
  `len(data) == 4`, `indices == [0,1,2,3]`, `usage.prompt_tokens = 35`.

### 2.2 Rerank request/response — verbatim

```
POST http://127.0.0.1:9103/v1/rerank
{"query":"什么是KV缓存","documents":["KV缓存是显存中的键值缓存","今天天气很好","前缀缓存可以避免重复prefill"]}
```
```json
{"model":"<ABS>\\竞赛\\tools\\l3\\_real\\..\\models\\bge-reranker-base-q4_k_m.gguf","object":"list",
 "usage":{"prompt_tokens":50,"total_tokens":50},
 "results":[{"index":0,"relevance_score":8.822811126708984},
            {"index":2,"relevance_score":-2.274845600128174},
            {"index":1,"relevance_score":-10.192813873291016}]}
```
* `relevance_score` is **not normalised and can be negative** [M]. `results` is returned in
  descending score order, and `index` maps back to the request's `documents` array.

### 2.3 Auth — **not required**

Every endpoint returned HTTP 200 **without** any `Authorization` header (the server logs
`security: no API key is set and CORS allows all origins`). The header
`Authorization: Bearer sk-dev-local-only` also returns 200. **All measurements below sent the auth
header**, so they are valid either way.

### 2.4 Endpoint behaviours discovered that were not in the brief

| Behaviour | Measured result |
|---|---|
| Embedding with `"model":"no-such-model"` | **HTTP 200**, valid 512-dim vector |
| Rerank with `"model":"definitely-not-a-model"` | **HTTP 200**, byte-identical scores to the correct call |
| Rerank with `"model"` omitted entirely | HTTP 200 (the normal case) |
| Rerank with `documents` missing / not an array / empty | HTTP 400 `{"error":{"code":400,"message":"\"documents\" must be a non-empty string array","type":"invalid_request_error"}}` |

**[M] The `model` field is ignored and never validated.** A "wrong model name" is therefore *not* a
failure mode at all — it silently succeeds. See §6.4.

---

## 3. Method and reproducibility

Every number in this report comes from a script in `<WORKSPACE>\tools\l3\_real\`:

```powershell
python <WORKSPACE>\tools\l3\_real\l3budget_probe.py        # endpoint shapes
python <WORKSPACE>\tools\l3\_real\l3budget_measure.py      # series A-E, repeated body
python <WORKSPACE>\tools\l3\_real\l3budget_measure_vary.py # cache-busted, varying content
python <WORKSPACE>\tools\l3\_real\l3budget_isolate.py      # error-path isolation + input limits
python <WORKSPACE>\tools\l3\_real\l3budget_threshold.py    # binary-search document length limit
python <WORKSPACE>\tools\l3\_real\l3budget_k35.py          # k=3 and k=5 (the configured values)
python <WORKSPACE>\tools\l3\_real\l3budget_derive.py       # exceedance, concurrency sweep, arithmetic
python <WORKSPACE>\tools\l3\_real\l3budget_analyze.py      # histogram / autocorrelation
```

Timing: `time.perf_counter_ns()` around `session.post(...)` **plus a forced `r.content` read**, so
the full body transfer is inside the timed window. Connection reuse via `requests.Session`
(keep-alive), which is what a Go gateway with a pooled `http.Client` does.

Percentiles use **nearest-rank on the sorted samples with no interpolation**, so every reported
percentile is an actually-observed sample. Consequence: at n=300 the p99 is the 3rd-worst sample;
p99 is therefore noisier than p50/p95 and is treated as such below.

Total ≈ **11,100 measured requests**. Raw per-sample arrays are in
`l3budget_raw.json`, `l3budget_raw_vary.json`, `l3budget_k35.json`, `l3budget_isolate.json`,
`l3budget_sweep.json`, `l3budget_threshold.json`.

### 3.1 The prompt cache matters — two series were necessary

llama-server has a prompt cache with LCP-similarity slot selection. The reranker log contains
**3,266 `selected slot by LCP similarity`** decisions, **2,210** of them with `f_sim_best = 1.000`
(full prefix reuse). Repeating one body n times is therefore *partly served from cache* — but a
gateway sees a new query every time.

So **every key series was measured twice**:

* **"repeated"** — identical body every call. Comparable to a single-tenant benchmark; **optimistic**.
* **"varying"** — new query text *and* new document text on **every single call**, with the varying
  sentence placed **first** so the longest common prefix is minimal. **This is the realistic series**
  and is the one used for all conclusions.

Proof the varying series does real work [M]: `usage.prompt_tokens` = 118–125 (k=1), 244–249 (k=2),
~496 (k=4), ~633 (k=5), ~1007 (k=8) — versus 50 for the cache-warm probe. And server logs show
**`truncated = 0` for all 15,978 rerank task releases and all 3,626 embedding releases**, so no
input was silently cut. Max per-slot task = 138 tokens (rerank) / 42 (embed).

---

## 4. Measured distributions — embedding

**Table 1 — EMBEDDING, `POST http://127.0.0.1:9102/v1/embeddings` [M]**
Query ≈ 20 Chinese characters ("KV缓存是什么，为什么它能加速大模型推理"). 20 warm-up calls discarded.

| series | n | mean | p50 | p90 | p95 | p99 | max | stdev |
|---|---|---|---|---|---|---|---|---|
| single, **repeated** body, serial | 300 | 5.07 | 4.97 | 5.90 | 6.20 | 8.17 | 15.61 | 1.02 |
| single, **varying** query, serial | 300 | 7.22 | **6.48** | 10.81 | **11.79** | 13.09 | 13.98 | 2.23 |
| batch of 4, **repeated**, serial | 300 | 9.24 | 7.95 | 9.44 | 11.72 | 33.46 | 158.56 | 9.51 |
| batch of 4, **varying**, serial | 300 | 10.15 | **9.28** | 14.46 | **15.28** | 17.09 | 29.93 | 3.04 |
| single, repeated, 8 concurrent | 200 | 19.48 | 19.02 | 26.14 | 28.09 | 30.67 | 31.55 | 5.15 |
| single, varying, 8 concurrent | 200 | 21.84 | **21.50** | 29.68 | **31.52** | 34.41 | 35.65 | 5.85 |

### 4.1 Cold start — small and short [M]

| call | ms |
|---|---|
| 1st (cold) | **13.570** |
| 2nd | 7.476 |
| 3rd | 4.188 |
| 4th | 4.597 |
| 5th | 3.944 |

There **is** a cold-start penalty, but it is only **13.57 ms vs 4.97 ms steady state (2.7×)** and it
decays to steady state within ~3 calls — consistent with CUDA context / kernel autotuning, not model
loading. **It is not a budget hazard**: 13.57 ms is still below the configured 15 ms embedding
timeout. (This is a warm *process* cold start. A genuinely cold process start is different and was
**not measured** — I could not restart the service.)

### 4.2 Batching is sub-linear [M]

Varying series: batch-4 p50 **9.28 ms** vs single p50 **6.48 ms** → 4 queries cost **1.43×** one
query, i.e. **~2.8× cheaper per query**. Sub-linearity confirmed.
Caveat: the *repeated* batch-4 series has a much fatter tail (p99 33.46, max **158.56 ms**) than the
single series (max 15.61). Batching trades tail latency for throughput — worth knowing before
batching 4 queries on a 15 ms budget. The varying batch-4 tail is milder (max 29.93 ms).

**This machine's `embedding p50 3.6 / p95 3.8 ms` figure in `config.dev.yaml` was NOT reproduced** —
but that comment refers to port **18081**, which is not listening, so it is not a contradiction.

---

## 5. Measured distributions — reranker (the key measurement)

**Table 2 — RERANK as a function of candidate count, VARYING content, serial. [M] — REALISTIC SERIES**
Query ≈ 20 chars; each document ≈ 150–190 chars (≈ 120 tokens). 20 warm-up calls discarded.

| k | n | mean | p50 | p90 | p95 | p99 | max | **frac > 25 ms** | frac > 31.21 ms | pt_med |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 300 | 13.53 | **11.81** | 20.88 | **22.35** | 24.12 | 24.54 | **0.000** | 0.000 | 118 |
| 2 | 300 | 16.29 | **15.64** | 22.79 | **23.97** | 26.21 | 34.18 | **0.023** | 0.003 | 244 |
| 3 | 300 | 20.01 | **19.34** | 26.63 | **28.49** | 31.57 | 38.19 | **0.173** | 0.017 | 380 |
| 4 | 300 | 23.16 | **21.26** | 34.31 | **36.53** | 40.42 | 271.05 | **0.323** | 0.143 | 496 |
| **5** | 300 | 31.35 | **32.43** | 37.65 | **39.60** | 43.19 | 50.12 | **0.817** | 0.560 | 633 |
| 8 | 300 | 41.85 | **40.86** | 52.61 | **56.10** | 61.35 | 68.86 | **0.993** | 0.883 | 1007 |

**Table 3 — RERANK, REPEATED body (prompt-cache-friendly), serial. [M] — OPTIMISTIC CONTRAST**

| k | n | mean | p50 | p90 | p95 | p99 | max | frac > 25 ms |
|---|---|---|---|---|---|---|---|---|
| 1 | 300 | 8.53 | 7.56 | 11.25 | 11.63 | 14.31 | 23.23 | 0.000 |
| 2 | 300 | 10.50 | 9.55 | 13.94 | 14.63 | 16.57 | 30.76 | 0.003 |
| 2 | **800** | 10.15 | 9.07 | 14.01 | 14.45 | 15.38 | 21.35 | — |
| 4 | 300 | 15.62 | 13.86 | 21.92 | 22.61 | 23.90 | 26.52 | 0.010 |
| 8 | 300 | 33.35 | **34.88** | 39.68 | 41.05 | 43.29 | 48.79 | 0.897 |

Varying content costs **~1.6× at k=2** (p50 15.64 vs 9.55). Latency is **close to linear in k** above
k=2: p50 ≈ 15.64 → 19.34 → 21.26 → 32.43 → 40.86 for k = 2,3,4,5,8. The server splits each document
into a separate slot task, which is why 8 documents (1007 prompt tokens total) still succeed despite
`n_ctx_slot = 512`.

### 5.1 Latency under concurrency — the gateway will call these concurrently

**Table 4 — RERANK 2 docs, VARYING content, concurrency sweep. [M]** (one content set used across all
levels, so only *relative* scaling between levels is meaningful; `conc=1` is the internal baseline)

| conc | n | wall s | **rps** | p50 | p90 | p95 | p99 | max | frac>25 ms | frac>45 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 240 | 2.69 | 89.3 | **10.25** | 14.96 | **17.72** | 25.44 | 45.38 | 0.013 | 0.004 |
| 2 | 240 | 3.21 | 74.7 | **27.57** | 33.41 | **36.38** | 41.71 | 44.75 | 0.675 | 0.000 |
| 3 | 240 | 2.31 | 103.9 | **30.04** | 34.44 | **36.51** | 41.54 | 42.72 | 0.733 | 0.000 |
| 4 | 240 | 1.70 | 141.2 | **28.72** | 36.10 | **36.83** | 37.79 | 37.88 | 0.683 | 0.000 |
| 6 | 240 | 1.91 | 125.6 | **47.01** | 55.65 | **57.40** | 63.69 | 67.27 | 0.992 | 0.713 |
| 8 | 240 | 1.89 | 126.7 | **62.34** | 70.60 | **71.69** | 74.74 | 75.55 | 0.996 | 0.975 |

**Table 5 — 8-way concurrent, VARYING content, directly measured. [M]**

| series | n | p50 | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| embedding, single | 200 | **21.50** | 29.68 | **31.52** | 34.41 | 35.65 |
| rerank, 2 docs | 200 | **67.94** | 81.98 | **94.24** | 125.40 | 146.06 |
| rerank, 8 docs | 200 | **284.83** | 326.39 | **337.02** | 393.55 | 666.71 |

**Serial → 8-concurrent degradation [M/D]:**

| series | serial p50 | c8 p50 | ratio | serial p95 | c8 p95 | ratio |
|---|---|---|---|---|---|---|
| embedding single | 6.48 | 21.50 | **3.3×** | 11.79 | 31.52 | **2.7×** |
| rerank 2 docs | 15.64 | 67.94 | **4.3×** | 23.97 | 94.24 | **3.9×** |
| rerank 8 docs | 40.86 | 284.83 | **7.0×** | 56.10 | 337.02 | **6.0×** |

(The `E`/`H` repeated-body concurrency series independently show the same effect: 3.82× at p50 for
embedding, 5.50× for 2-doc rerank.)

**Yes — the services are much slower under concurrent load than serially, and this is the dominant
effect in the whole report.** Throughput saturates at ~90–140 rps for the reranker; latency is
already **2.7× worse at just 2 concurrent clients**. `total_slots = 4` is the hard reason: a 5th
concurrent document-pair task can only queue.

### 5.2 Reranker input-size limit — a hard HTTP 500 cliff [M]

**Table 6 — single-document length binary search**

| document chars | HTTP | prompt_tokens | result |
|---|---|---|---|
| 150 | 200 | 130 | ok |
| 400 | 200 | 315 | ok |
| 550 | 200 | 427 | ok |
| 625 | 200 | 486 | ok |
| **662** | **200** | **511** | **ok (largest that works)** |
| **666** | **500** | — | **fails (smallest that fails)** |
| 1000 | 500 | — | fails |
| 3000 | 500 | — | fails |

Verbatim failure body:
```json
{"error":{"code":500,"message":"input (513 tokens) is too large to process. increase the physical batch size (current batch size: 512)","type":"server_error"}}
```

So the reranker rejects any single **(query + document)** pair exceeding **512 tokens**
(≈ 660 Chinese characters with a 20-char query). **Multiple documents are safe** because each becomes
its own task: 8 × 150 chars (1040 pt) → HTTP 200; 8 × 652 chars (**4032 pt**) → HTTP 200.

Latency also explodes with long documents [M]: 1 × 652 chars p50 22.65 ms; 2 → 48.54; 4 → 72.62;
8 → 130.30 ms.

---

## 6. Measured distributions — failure latency

**Table 7 — FAILURE latency against listening services. [M]** n=300 each, 20 warm-up discarded.

| series | URL | HTTP | mean | p50 | p90 | p95 | p99 | max | frac>15 ms |
|---|---|---|---|---|---|---|---|---|---|
| rerank malformed (no `documents`) | 9103 `/v1/rerank` | 400 | 9.06 | **3.43** | 23.06 | **26.40** | 27.75 | 29.69 | 0.333 |
| rerank unknown route | 9103 `/v1/does-not-exist` | 404 | 9.08 | **3.40** | 24.66 | **26.84** | 28.01 | 28.79 | 0.323 |
| rerank **wrong model name** | 9103 `/v1/rerank` | **200** | 10.43 | 9.64 | 14.01 | 14.51 | 15.42 | 19.64 | 0.027 |
| embedding malformed (no `input`) | 9102 `/v1/embeddings` | 400 | 8.90 | 3.48 | 25.16 | 27.24 | 28.31 | 29.37 | 0.280 |
| embedding unknown route | 9102 `/v1/does-not-exist` | 404 | 8.26 | 3.62 | 23.42 | 27.01 | 28.30 | 29.33 | 0.257 |

### 6.1 The error path is bimodal — and it is not a client artefact [M]

Histogram of the 400 series: **57% in [2,4) ms**, then a second mode at **[15,30) ms** carrying
~33% of samples. p50 = 3.43 ms but **p90 = 23.06 ms**. A lag-1 autocorrelation of +0.042 and an
even/odd split of 3.47/3.42 ms rule out simple alternation; slow→fast (58) equals fast→slow (58), so
it is not a "every other request reconnects" pattern.

**Table 8 — isolation attempts to attribute the slow mode. [M]**

| variant | n | p50 | p90 | p95 | % slow (>15 ms) |
|---|---|---|---|---|---|
| 400, keep-alive, one Session | 300 | 2.72 | 21.98 | 25.96 | 25.3% |
| 400, explicit `Connection: close` | 300 | 3.78 | 22.75 | 26.90 | 24.7% |
| 400, **fresh TCP connection every request** | 200 | 4.01 | 22.07 | 24.96 | 19.5% |
| 404, keep-alive, one Session | 300 | 4.12 | 20.51 | 26.23 | 17.7% |
| 404, **fresh TCP connection every request** | 200 | 4.38 | **6.03** | 15.41 | **6.0%** |
| **200 control** (successful rerank) | 300 | 8.44 | 12.39 | 12.94 | **0.7%** |

The slow mode **persists** with `Connection: close` and with a fresh connection per request, so it is
**not** a keep-alive/undrained-body artefact on the client. It largely disappears only in the
404-with-fresh-connection case (6.0%). A successful request shows essentially no slow mode (0.7%).
**The mechanism inside llama-server is not established from outside** — I can only report the
distribution. Either way, the operational consequence in §8 stands: a failing call is not cheap.

### 6.2 Failure modes that could NOT be measured

* **Connection refused / DNS failure / endpoint down** — *not measured*. I was instructed to send
  requests only to already-listening ports, so I did not probe a closed port. For a `timeout_ms`
  on stage 2 the cost is arithmetic anyway: the client waits the **whole timeout** before giving up
  [D].
* **Embedding service unavailable with Qdrant down** — *not measured* (Qdrant is intentionally not
  running, §1).
* **Client-side deadline expiry (the real fail-open path)** — *not measured*; the gateway is not
  wired to these config values, so there is no runtime to observe. Its cost is derived in §8.3.

---

## 7. Answer 1 — is the 25 ms stage-2 timeout achievable?

**Yes for ≤2 candidates; no for the 5 candidates the merged config actually specifies.**

| k | measured p50 | measured p95 | meas. p99 | **fraction of calls > 25 ms** | verdict at 25 ms |
|---|---|---|---|---|---|
| 1 | 11.81 | 22.35 | 24.12 | **0.0%** | safe |
| 2 | 15.64 | 23.97 | 26.21 | **2.3%** | p95 yes, p99 marginally no |
| 3 | 19.34 | 28.49 | 31.57 | **17.3%** | p95 **fails** |
| 4 | 21.26 | 36.53 | 40.42 | **32.3%** | p95 fails |
| **5** | **32.43** | **39.60** | 43.19 | **81.7%** | **fails open on 81.7% of requests** |
| 8 | 40.86 | 56.10 | 61.35 | **99.3%** | fails open essentially always |

* **[M] The premise is refuted at 2 candidates.** p50 = **15.64 ms**, p95 = **23.97 ms** — both
  **below** 25 ms. The implied failure rate is **2.3%**, not ≥95%. If p95 of the 2-candidate rerank
  exceeded 25 ms the answer would be "fails open on ≥95%", and it does not: **p95 = 23.97 ms < 25 ms.**
* **[M] The suspect figure 34.2 ms does not reproduce at 2 candidates under any measurement.**
  Repeated-body 2-candidate p50 = **9.55 ms**; varying-content 2-candidate p50 = **15.64 ms**. The
  closest measured match to 34.2 is the **8-candidate** p50: **34.88 ms** (repeated) / 40.86 ms
  (varying). Provenance candidates, none established: (a) `config/config.dev.yaml` documents that
  34.2 ms figure against a **different endpoint** — `http://127.0.0.1:18082/rerank`, described as a
  local CPU rerank service, **which is not listening now**; (b) `_real/REAL-ENGINE.md` contains
  `predicted_per_token_ms: 34.27161111111111`, a chat **decode TPOT**, not a rerank latency. I did
  not have access to whatever produced the quoted number, so I flag this as **provenance not
  established** rather than asserting a cause.
* **[M] But the reported symptom is real, with a different cause.** The merged
  `config/config.example.yaml` sets **`rerank_candidates: 5`**, not 2. At k=5 the measured
  exceedance rate over 25 ms is **81.7%**. So "stage 2 fails open on most requests" is true —
  ≈82%, not ≥95% — and the cause is the **candidate count**, not an inherently slow reranker.

**Why the distinction matters:** the incorrect diagnosis ("2 candidates already costs 34.2 ms")
implies the whole design cannot fit and invites abandoning or disqualifying the semantic layer. The
correct diagnosis ("5 candidates costs 32.4 ms p50; 2 candidates costs 15.6 ms p50") is fixed by a
**one-line config change**.

---

## 8. Answer 2 — what candidate count can we afford inside 45 ms?

### 8.1 The arithmetic, shown

Budget lines: `query_budget_ms` = 45 ms, shared by stage 1 + embedding + rerank + overhead.

* **Stage 1 = 2 ms [A, not measured]** — this is not invented: it is the *configured* hard bound
  `l3.stage1.local_budget_us: 2000` in `config.example.yaml`. Stage 1 is gateway-internal and
  **not measured**; no service exists for it, and the config is not wired to the runtime.
* **Overhead** (clock, JSON, connection) is folded into the measured HTTP times already, so it is
  not added twice. [D]
* **Summing per-stage p95s is conservative** — the p95 of a sum is below the sum of p95s when the
  stages are independent, and P(stage A > p95_A **or** stage B > p95_B) ≤ 0.10. So a budget built as
  `p95 + p95` delivers roughly **p90** joint compliance, not p95. The true joint distribution is
  **[not measured]** (no wired runtime). I report the conservative additive figure, which is the
  right thing for a deadline, and flag the gap.

**Table 9 — rerank allowance and fit inside 45 ms [D from Table 1, 2]**

| | value |
|---|---|
| overall budget | 45.00 ms |
| − stage 1 (configured bound) | − 2.00 ms |
| − embedding p95 | − 11.79 ms |
| **= rerank allowance at p95** | **31.21 ms** |
| − embedding p99 | − 13.09 ms |
| **= rerank allowance at p99** | **29.91 ms** |

| k | measured rerank p95 | total p95 = 2 + embed p95 + rerank p95 | verdict | slack vs 45 | frac of rerank calls > allowance 31.21 ms |
|---|---|---|---|---|---|
| 1 | 22.35 | **36.14** | FITS | +8.86 | 0.000 |
| **2** | 23.97 | **37.76** | **FITS** | **+7.24** | 0.003 |
| 3 | 28.49 | **42.28** | FITS (thin) | +2.72 | 0.017 |
| 4 | 36.53 | **50.32** | **EXCEEDS by 5.32** | −5.32 | 0.143 |
| 5 | 39.60 | **53.39** | **EXCEEDS by 8.39** | −8.39 | 0.560 |
| 8 | 56.10 | **69.89** | **EXCEEDS by 24.89** | −24.89 | 0.883 |

At the tighter p99 target: k=2 → 2 + 13.09 + 26.21 = **41.29 ms** (fits, +3.71);
k=4 → 2 + 13.09 + 40.42 = **55.51 ms** (exceeds by 10.51).

**Answer: `max candidates = 2`.** It is the largest k that fits a 45 ms budget at **both** p95
(+7.24 ms slack) and p99 (+3.71 ms slack). **k=3 fits only at p95 and with just 2.72 ms of slack; k=4
and above do not fit at all.** Note the p99 slack at k=2 is thin and rests on the 2 ms stage-1 bound
being real — if stage 1 actually costs more, k=2 drops to p95-only compliance.

### 8.2 The concurrency asterisk — this is where the design actually breaks

All of §8.1 is **serial**. Under the configured `max_concurrent_queries: 16`, using the directly
measured 8-concurrent varying series [M]:

| | arithmetic | result |
|---|---|---|
| p50 end-to-end at 8 concurrent | 2 + 21.50 (embed) + 67.94 (rerank k=2) | **91.43 ms** vs 45 → **2.0× over** |
| p95 end-to-end at 8 concurrent | 2 + 31.52 (embed) + 94.24 (rerank k=2) | **127.76 ms** vs 45 → **2.8× over** |

**[D] In-flight L3 semantic lookups that fit 45 ms at p95: 1, possibly 2.** The concurrency sweep
shows the reranker's own p95 rising 17.72 → 36.38 ms by conc=2, i.e. the *rerank stage alone* already
consumes the entire 45 ms budget at concurrency 2. **`max_concurrent_queries: 16` is roughly 8–16×
more than the latency budget can absorb.** *(Embedding at concurrency 2–6 was **not measured** — only
conc=1 and conc=8 — so the conc=2–6 end-to-end figures are bounded, not measured.)*

---

## 9. Answer 3 — proposed config values

**Percentile targeted: p95 for the end-to-end deadline, and each stage timeout sized above its own
measured p99.**

*Why p95 for the deadline:* the external acceptance gate is a **p95** gate —
`tools/l3/gate.py` line 63, `"l3_query_p95_ms": 50.0` (`# <= 50ms`), measured from the gateway's own
`X-Semantic-Query-Ms` header. Targeting any other percentile would optimise a different quantity than
the gate measures.
*Why p99 for the stage timeouts:* a stage timeout must mean "this stage is genuinely malfunctioning",
not "this stage is having a normal slow moment". Sizing at ~p99 keeps spurious timeout-fail-opens in
the low single digits. A p95-sized stage timeout (e.g. 24 ms for rerank) would fire on ~5% of healthy
requests — exactly the self-inflicted no-op we are trying to eliminate.

| key | current | **proposed** | justification (measured percentile) |
|---|---|---|---|
| `l3.query_budget_ms` | 45 | **45** *(unchanged)* | p95 need 37.76 ms (+7.24 slack); p99 need 41.29 ms (+3.71 slack). **No widening required.** |
| `l3.rerank_candidates` | **5** | **2** | Rerank p95 23.97 (k=2) vs 39.60 (k=5); frac>25 ms **2.3%** vs **81.7%**. k=2 is the largest k fitting 45 ms at both p95 and p99. |
| `l3.reranker.timeout_ms` | 25 | **27** | Must exceed measured rerank p99 = **26.21 ms** (k=2, varying). 27 ms ⇒ ~p99.0 firing (1.0% of samples); 25 ms ⇒ p97.67 (2.3%). Covers p99 with minimum added budget. |
| `l3.embedding.timeout_ms` | 15 | **15** *(unchanged)* | Measured embed max over 300 varying samples = **13.98 ms**; frac>15 ms = **0.000**. 15 ms already sits above the entire observed distribution. Raising it buys nothing measurable. |
| `l3.max_concurrent_queries` | **16** | **4** | Reranker `total_slots = 4` [M]: a 5th concurrent doc-pair task can only queue. Sweep: cap-at-4 p95 **36.83** vs conc=8 p95 **71.69** → **−49%**. Above 4, admitted work converts only into latency. |
| `l3.acquire_timeout_ms` | 2 | **2** *(unchanged)* | Sweep: rerank p50 goes 10.25 → **27.57 ms** at conc=2 (2.69×). A slot that frees up cannot deliver a sub-45 ms stage 2, so waiting is strictly worse than failing to origin. 2 ms also matches the measured uncontended error-path p50 (3.4 ms) and connection cost. Keeping `min_stage2_budget_ms: 20` gives the same "don't bother" guard. |
| `l3.stage1.local_budget_us` | 2000 | **2000** *(unchanged)* | Used as the 2 ms stage-1 line in §8.1. **Not measured** — but it is the configured hard bound, so the arithmetic is self-consistent. |

**Consistency check [D]:** 15 (embed) + 27 (rerank) = 42 ms ≤ 45 ms overall, leaving 3 ms for stage 1
+ overhead (vs the configured 2 ms bound). Stage timeouts cannot collectively exceed the deadline,
which is the property the current 15+25=40/45 pair also had.

**One-line summary of the fix:** `rerank_candidates: 5 → 2`, `reranker.timeout_ms: 25 → 27`,
`max_concurrent_queries: 16 → 4`. Everything else stays.

---

## 10. Answer 4 — the uncomfortable option

**No widening is required for the serial case.** At k=2 the 45 ms budget fits at **p95 (37.76 ms,
+7.24 ms slack)** *and* at **p99 (41.29 ms, +3.71 ms slack)**. The budget does **not** need to move,
and I am not proposing to move it.

**Widening *is* required if the gateway really runs 8–16 concurrent L3 lookups.** Quantified:

* For **p95 compliance at 8 concurrent, k=2**: 2 + 31.52 + 94.24 = **127.76 ms** ⇒ **a ~128 ms
  budget is required**, i.e. **2.8× the current 45 ms**, and **2.6× the 50 ms external P95 gate**.
* Cross-check [D]: applying the sweep's own conc=8/conc=1 p95 ratio (71.69/17.72 = **4.05×**) to the
  k=2 varying anchor (23.97 ms) gives 23.97 × 4.05 = **97.1 ms** — consistent with the directly
  measured 94.24 ms. The scaling is real, not an artefact of one series.
* **A 128 ms budget would fail `l3_query_p95_ms ≤ 50` outright.** So widening is *not available* as a
  fix here even if we wanted it. The tradeoff is one-directional: **the only lever is concurrency,
  not the deadline.** Concretely: cap in-flight L3 semantic lookups at 1–2 (measured-fit), or make
  stage 2 non-blocking — let the exact layer answer immediately and resolve the semantic path
  asynchronously instead of holding the caller inside the 45 ms window.

If instead the constraint were relaxed to a **90 ms** overall budget (as the brief anticipated):
at 8 concurrent the p95 need is 127.76 ms, so **90 ms still does not achieve p95 compliance** —
it would cover roughly the p50 (91.43 ms) at best. A 90 ms budget buys p95 compliance only at
**concurrency ≤ 4**, and that figure is derived from a sweep whose conc=4 point was measured —
so it is **[D]**, not [M].

---

## 11. Answer 5 — fail-open cost

**Table 10 — cost of failing stage 2 vs skipping it. [M] except the last row.**

| path | p50 | p95 | max |
|---|---|---|---|
| **skip stage 2 entirely** (never call) | **0.00** | **0.00** | **0.00** |
| call rerank, it returns 400 (malformed) | 3.43 | **26.40** | 29.69 |
| call rerank, unknown route 404 | 3.40 | **26.84** | 28.79 |
| call embedding, it returns 400 | 3.48 | **27.24** | 29.37 |
| call rerank, **wrong model name** | 9.64 | 14.51 | 19.64 |
| *(reference)* **successful** rerank, 2 docs, serial | 15.64 | 23.97 | 34.18 |
| *(reference)* successful rerank, 2 docs, repeated | 9.55 | 14.63 | 30.76 |

### 11.1 The defect: failing is *not* reliably cheaper than succeeding

**p50 is cheap (3.4 ms) but the tail is not.** The error path's **p95 (26.40 ms) exceeds the
successful repeated-body path's p95 (14.63 ms)** and is essentially equal to the successful
varying-content path's p95 (23.97 ms). Once the ~30% slow mode is involved, **a failing stage 2 costs
about as much as — and at p90–p99 slightly more than — a successful one**, while returning zero
semantic hits.

Concretely, the fail-open decision tree is:

* **Failing fast at p50 (3.4 ms) is cheap** — fine.
* **Failing at the p95 tail (26.4 ms) costs more than a successful k=2 rerank at p95 (23.97 ms).**
  The 26.4 ms also **exceeds the current `reranker.timeout_ms = 25`**, so on the slow branch the
  client-side deadline fires *before* the server's error response arrives: the gateway burns 25 ms and
  learns nothing. That is the worst of both worlds.
* **Timing out (client-side deadline) costs the entire timeout [D]**: ≥ 25 ms for the rerank stage
  *plus* the embedding time already spent (6.5 ms p50 → ≈31.5 ms p50 before any semantic result).
  This is the dominant fail-open cost under the current k=5 config, where 81.7% of requests take this
  path: **the gateway spends ~30 ms of a 45 ms budget and returns "no semantic hit" ~82% of the
  time.** [D from [M] + the 81.7% rate]

### 11.2 Combined with §5.2 this is a concrete, fixable waste

Because a single document >512 tokens deterministically returns **HTTP 500**, and an L3 semantic
cache stores **LLM answers** — routinely 1000+ characters — the gateway will pay the full error
latency (3.4 ms p50, up to ~29 ms) **on every lookup whose candidate answer is long**, and then fail
open. The fix is a hard cap: **truncate each rerank candidate to ≤512 tokens total (query +
document), i.e. ≈600 Chinese characters with a 20-char query**, before calling the reranker. This is
not merely an optimisation — above that limit the call *cannot* succeed.

---

## 12. Defects found, ranked

1. **`rerank_candidates: 5` against `reranker.timeout_ms: 25` — the real no-op.** Measured
   exceedance 81.7%. Stage 2 fails open on ~82% of requests while unit tests stay green because they
   stub the reranker. **Fix: `rerank_candidates: 2`.** The symptom was reported correctly; the
   attributed cause (2 candidates @ 34.2 ms) was wrong, and the wrong cause points at the wrong fix.
2. **No cap on candidate document length → deterministic HTTP 500.** Any single (query + document)
   over 512 tokens fails with `"input (513 tokens) is too large to process"`. Latency does not save
   it; the call cannot succeed. **Fix: cap each candidate at ≈600 Chinese chars / 512 tokens.**
3. **`max_concurrent_queries: 16` vs `total_slots = 4`.** At 8 concurrent, 2-candidate rerank p95 is
   **94.24 ms** — more than twice the entire 45 ms budget, at the *median* (67.94 ms). **Fix: cap at
   4, and keep in-flight L3 semantic lookups at 1–2.**
4. **The fail-open path is not cheap.** Error-path p95 = 26.40 ms, which **exceeds the 25 ms stage
   timeout** — so on the slow branch the client abandons before the server's error arrives. Failing
   costs about as much as succeeding, and strictly more than skipping (0 ms).
5. **`model` is silently ignored** by both `/v1/embeddings` and `/v1/rerank`. A misconfigured
   `ROUTECACHE_L3_RERANKER_MODEL` / `..._EMBEDDING_MODEL` produces **HTTP 200 with plausible scores**,
   so a model-name typo is undetectable at runtime. Any startup self-check that relies on the service
   rejecting a bad model name **will pass while misconfigured**.
6. **Batching trades tail for throughput.** Batch-4 embedding p99 = 33.46 ms (repeated) vs single
   p99 = 8.17 ms; max 158.56 ms. Batching 4 queries behind a 15 ms timeout would fail open more often
   than calling singly, unless the timeout is raised.

---

## 13. What was NOT measured (and why)

| item | status |
|---|---|
| **Stage 1 (exact-prefix lookup)** | **Not measured.** Gateway-internal; no service exists and the config is not wired to the runtime. The 2 ms used in §8.1 is the *configured bound* `l3.stage1.local_budget_us: 2000`, labelled [A]. |
| **Joint (embed + rerank) end-to-end distribution** | **Not measured** — no wired runtime. §8.1 uses the conservative additive bound and flags that it is conservative. |
| **Qdrant / vector-store hop** | **Not measured — Qdrant is intentionally not running** (6333 not listening, as stated in the brief). The dense-retrieval portion of stage 2 is entirely absent from this budget; the real stage 2 is *longer* than what I measured. |
| **Connection refused / endpoint down / process restart** | **Not measured** — I only sent requests to already-listening ports, per instruction. True cold-process start also not measured (would require restarting a service). |
| **embedding at concurrency 2–6** | **Not measured** — only conc=1 and conc=8. The conc=2–6 end-to-end numbers in §10 are bounds, not measurements. |
| **Go-side HTTP client behaviour** | **Not measured.** All numbers are from Python `requests`. Go's client, timeouts and pooling may differ; the §6.1 error-path slow mode in particular should be re-confirmed from Go, since a Go client with its own pool might not reproduce the split. |
| **k values other than 1,2,3,4,5,8** | Not measured. No interpolation is used anywhere; every k quoted is a measured series. |
| **Sustained-load / thermal steady state** | Not measured. Each series is a short burst; a long soak could shift the distributions. |

---

## 14. Reproduction quick reference

```powershell
# shapes
python <WORKSPACE>\tools\l3\_real\l3budget_probe.py

# all main series (takes ~2.5 min)
python <WORKSPACE>\tools\l3\_real\l3budget_measure.py          # repeated body
python <WORKSPACE>\tools\l3\_real\l3budget_measure_vary.py     # varying content  <- use these
python <WORKSPACE>\tools\l3\_real\l3budget_k35.py              # k=3, k=5

# limits and failure paths
python <WORKSPACE>\tools\l3\_real\l3budget_isolate.py
python <WORKSPACE>\tools\l3\_real\l3budget_threshold.py

# derivation + concurrency sweep
python <WORKSPACE>\tools\l3\_real\l3budget_derive.py
```

Health/config checks used:

```powershell
Invoke-WebRequest http://127.0.0.1:9103/health -UseBasicParsing   # {"status":"ok"}
(Invoke-WebRequest http://127.0.0.1:9103/props -UseBasicParsing).Content | ConvertFrom-Json |
  Select-Object total_slots, @{n='n_ctx';e={$_.default_generation_settings.n_ctx}}
```

Truncation check (must stay 0 for the measurements to be valid):

```powershell
Select-String -Path <WORKSPACE>\tools\l3\_real\srv9103-rerank.err.log -Pattern 'truncated = 1' |
  Measure-Object     # Count = 0
Select-String -Path <WORKSPACE>\tools\l3\_real\srv9102-embed.err.log  -Pattern 'truncated = 1' |
  Measure-Object     # Count = 0
```

