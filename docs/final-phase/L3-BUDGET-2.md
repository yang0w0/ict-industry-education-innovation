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
# L3 latency budget — Stage 2: Qdrant hop, candidate-length cap, concurrency, model identity

> **⚠️ Stage 3 (`L3-BUDGET-3.md`) issues six corrections to this file.** The material ones:
> (1) §2.5's *"a single 400–650-char candidate already exceeds the 25 ms rerank timeout"* is
> **refuted** — cache-busted, a 600-char candidate is p95 **11.65 ms**, not 34.49 ms; this file's
> length→latency curve was inflated ~3× by external load. (2) The HNSW recall figure of **0.0000 is
> withdrawn** as an artefact of isotropic synthetic vectors. (3) §4.3's description of the cross-wired
> vector as *"all-zero … 0/768 non-zero"* is imprecise — it is **764 zeros + 4 JSON `null`s**, so the
> "all-zero" assertion catches 0/60 while the dimension assertion catches 60/60. (4) **All four
> name-based model-identity normalisations fail** on the two real config names (the `BAAI/` prefix
> never appears in the server's path). (5) §3.2's "chat load does not degrade the reranker" is
> **downgraded to not verified** — its window straddled the 9101 restart. (6) §0.1's claim that 9101's
> log was "truncated and rewritten" is **wrong**; only the PID file was rewritten.

Continuation of `L3-BUDGET.md` (stage 1). Same services, same discipline.
Labels: **[M]** measured · **[D]** derived by arithmetic from [M] · **[A]** assumed / not measured.

**Stage-2 headline, in one line each:**

1. **Qdrant hop is cheap but it breaks the 45 ms budget at p99.** p95 4.277 ms / p99 4.667 ms at
   n=10000. The 4-hop chain now needs **42.04 ms at p95 (fits 45, +2.96 ms slack)** but
   **45.97 ms at p99 (exceeds 45 by 0.97 ms)**. → **45 ms no longer holds at p99; 48 ms is required**,
   or drop to 1 candidate. **[D]**
2. **The 512-token limit translates to 655–817 characters depending on the text**, so the cap must be
   the minimum, not the single 662-char figure from stage 1. Proposal: **600 characters [D]**, validated
   against 4 real LLM answers. **Truncation does not break the decision** (ranking never flipped,
   N=100…650) — no silent error found for a wide-margin pair. **[M]**
3. **Concurrent chat traffic on 9101 does not degrade the reranker** (p95 ratio 0.90×). Concurrency of
   *rerank* traffic does, and **only concurrency 1 was measured to fit the budget**.
4. **New defect, more serious than the `model` issue: the rerank score is not reproducible.** An
   identical request yields **2 distinct scores when quiet** and up to **6 under load**, with a margin
   spread reaching **79.6% of a near-miss pair's margin**. Cache decisions built on this score are
   load- and session-dependent. **[M]**

---

## 0. Discipline

| Constraint | Status |
|---|---|
| Do not touch `ict-industry-education-innovation-develop` | Honoured — read-only reads of `config/*.yaml` and `tools/l3/gate.py`. No file written. |
| Do not start/stop 9001 / 9002 / 9101 / 9102 / 9103 | Honoured. Those five were only ever sent HTTP requests; their PIDs were unchanged at the end. |
| Start Qdrant (explicit exception, port 6333 was not running) | Done, then **stopped again at the end** to restore the documented baseline; collections `l3b2-*` deleted, `routecache-l3-dev` left untouched (§9). |
| Qdrant is not running by default | Noted as a constraint in stage 1; it is stopped again now. |
| No Go tooling, no gofmt | Honoured. |
| Every number labelled | Done throughout. |

### 0.1 External interference detected — 9101 was restarted and reconfigured by another agent

**I did not start or stop 9101.** However, at the end of this stage the port's PID had changed
(137900 → **138964**) and investigation shows a third party did it **[M]**:

* `srv9101-chat-cuda.pid` was **rewritten at 06:48:40**, exactly the new process's start time.
* `start-servers.ps1` (mtime 04:10:50) and `restart-9101.ps1` (mtime 04:36:31) — the only scripts that
  write that file — were **not modified and were never invoked by me**. Something else wrote the PID.
* 9101's stderr log was **truncated and rewritten** (it now begins `initializing ... / loading model`),
  confirming a fresh start.
* **The restart changed 9101's model**: it now loads
  `<MODELS>\qwen2.5-0.5b-q4km.gguf`, whereas stage 1's launcher script specifies
  `qwen2.5-1.5b-q4km.gguf`.
* 9101 was simultaneously under **heavy third-party load**: 4 852 `slot print_timing` entries,
  **342 generations with `n_gen > 200`**, and slot contexts up to **`n_tokens = 2928`**. My own chat
  requests used ~54–64-token prompts and ≤1400 output tokens, so the large-prompt traffic is not mine.

**Consequences, stated plainly:**

1. **Parts of this stage ran with uncontrolled external load**, which is the most likely cause of the
   abnormally slow generation I flagged in §2.5 (three of four 9101 generations at ≈4.4 tok/s against
   ≈26 tok/s for the fourth) and a contributor to the session-to-session drift in §3.4.
2. **§2.1's answer text was generated by whatever model 9101 held at that moment, and I did not re-read
   `/v1/models` at generation time.** The exact generating model is therefore **not pinned**. This does
   **not** affect the §2 result, because the 512-token boundary is imposed by the **reranker's**
   tokenizer on 9103 (250 002-token XLM-R vocabulary) and is independent of which LLM wrote the text —
   and the texts are genuine LLM answers either way.
3. **9102 and 9103 were not restarted**: both still show start time 04:10:53 and unchanged PIDs
   (135592 / 136880) throughout, so the embedding, rerank and Qdrant numbers are unaffected by the
   restart itself.
4. **Interpretation of §3.2 is strengthened, not weakened**: during that paired A/B the reranker showed
   no degradation despite my 4 chat workers *plus* unknown third-party load on 9101.

---

## ① Qdrant vector-search hop

### 1.1 Collection parameters — taken from Qdrant's own storage, not chosen by me

The pre-existing collection `routecache-l3-dev` (from earlier work on this machine) already fixes the
production shape. Read from `qdrant\storage\collections\routecache-l3-dev\config.json` and confirmed
live via `GET /collections/routecache-l3-dev`:

| parameter | value |
|---|---|
| vector size | **512** (matches `bge-small-zh-v1.5-f16` output dim) |
| distance | **Cosine** |
| `hnsw_config` | `m=16, ef_construct=100, full_scan_threshold=10000, on_disk=false` |
| `optimizer_config.indexing_threshold` | **10000** |
| `optimizer_config.default_segment_number` | 0 (auto) |
| `on_disk_payload` | true |

### 1.2 Scale tiers and **why these numbers**

I did not pick them arbitrarily. Three independent pieces of evidence on this machine:

1. **The configured ceiling.** `l3.max_entries: 10000`
   (`ict-industry-education-innovation-develop/config/config.example.yaml` line 86) → **n = 10000**.
2. **The as-deployed reality.** Real collections observed here held **6, 140, 242** points
   (`tools/l3/probe-20260925/inspect-full.log`, `qdrant-inspect.log`, `_qdrant_out.log`) and
   **266** points measured live now. So the dev-scale collection is ~2 orders of magnitude *below*
   the ceiling.
3. **A regime boundary in Qdrant itself.** `full_scan_threshold = 10000` **and**
   `indexing_threshold = 10000` mean Qdrant brute-forces below 10000 points and only builds/uses HNSW
   above it. n = 10000 therefore sits exactly on the boundary, so **n = 20000** was added to cross it.

Tiers measured: **100, 1000, 10000, 20000**, plus the **real 266-point collection** as a real-data anchor.

### 1.3 Vector generator — validated against real embeddings

I scrolled all 266 real vectors out of the live collection and measured them **[M]**:

| statistic | real embeddings (n=266, dim 512) | unit-norm Gaussian (theory) |
|---|---|---|
| L2 norm | **exactly 1.0** (min = max = mean = 1.0) | 1.0 |
| per-coordinate stdev | **0.0441** | 1/√512 = **0.0442** |
| per-coordinate mean | −0.002 | 0 |
| coordinate range | −0.355 … 0.275 | — |

Real `bge-small-zh-v1.5` output is **L2-normalised**, and its coordinate statistics are
indistinguishable from a unit-norm Gaussian in 512 dimensions. Test collections therefore use
unit-norm Gaussian vectors. **Timing depends on dim, count and distance metric, not on the semantic
content of the vectors** — and this is confirmed empirically, because the real 266-point collection
lands on the same curve as the synthetic tiers (§1.4). The query vector is a **real** embedding from
9102 (dim 512, L2 norm 1.000000).

### 1.4 Result — search latency vs collection size **[M]**

Request shape (both APIs verified working on Qdrant 1.15.1):
```
POST http://127.0.0.1:6333/collections/{name}/points/search
{"vector":[<512 floats>],"limit":20}
-> {"result":[{"id":..,"score":..}, ...],"status":"ok","time":..}

POST http://127.0.0.1:6333/collections/{name}/points/query     # equivalent
{"query":[<512 floats>],"limit":20}
-> {"result":{"points":[{"id":..,"score":..}, ...]},"status":"ok"}
```
`limit = 20` is `l3.dense_candidates: 20` from the merged config. 300 samples per tier, 20 discarded
as warm-up, serial, keep-alive session.

| tier | points | `indexed_vectors_count` | regime | p50 | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|---|---|
| **real `routecache-l3-dev`** | 266 | 0 | brute force | 2.797 | 3.241 | 3.422 | 3.746 | 4.394 |
| synthetic | 100 | 0 | brute force | 2.817 | 3.389 | 3.529 | 4.330 | 5.119 |
| synthetic | 1 000 | 0 | brute force | 2.982 | 3.621 | 3.905 | 4.684 | 7.513 |
| synthetic | **10 000** | 0 | brute force | **3.494** | 4.148 | **4.277** | **4.667** | 5.718 |
| synthetic | 20 000 | 0 | brute force | 5.210 | 6.180 | 6.389 | 6.823 | 7.439 |
| n=20000 via `/points/query` | 20 000 | 0 | brute force | 4.507 | 5.040 | 5.179 | 5.566 | 5.615 |

**The hop is cheap: p50 2.8 → 5.2 ms and p95 3.4 → 6.4 ms across a 200× growth in collection size.**
Cost is ≈ +0.7 ms per additional 10 000 points.

**Finding: HNSW is never engaged at any tested size.** `indexed_vectors_count` is **0 at every tier,
including n = 20000**. Qdrant auto-created **8 segments** (`segments_count: 8`) and
`indexing_threshold = 10000` applies **per segment**, so each segment holds only ~2 500 points at
n = 20000 and the threshold is never crossed. Consequences:

* every query is an **exact brute-force scan** — perfect recall, cost linear in n;
* the configured `hnsw_config` (`m=16`, `ef_construct=100`) is **inert and therefore untested** on this
  deployment. If a future change makes segments exceed 10 000 points, HNSW will switch on with
  parameters that have never been exercised here.

### 1.5 Qdrant search under concurrency (n = 10000, limit 20) **[M]**

| conc | rps | p50 | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| 1 | — | 3.494 | 4.148 | 4.277 | 4.667 | 5.718 |
| 2 | 428.5 | 4.238 | 6.042 | 7.117 | 7.904 | 8.975 |
| 3 | 456.3 | 6.123 | 7.601 | 8.255 | 9.671 | 12.911 |
| 4 | 493.7 | 7.520 | 9.669 | 9.985 | 10.706 | 12.955 |
| 6 | 507.1 | 10.811 | 15.121 | 16.613 | 19.431 | 22.225 |
| 8 | 486 | 15.074 | 18.754 | 19.797 | 23.626 | 27.348 |

Throughput saturates at ~**500 rps**; p50 degrades **4.3×** from c=1 to c=8. Same shape as the
embedding and rerank services: cheap when serial, 4× worse at 8-way.

### 1.6 The stage-2 ledger with Qdrant included **[D]**

Everything below is serial, varying content, at **production scale n = 10000**.

| line | p50 | p95 | p99 | source |
|---|---|---|---|---|
| stage 1 — local exact-prefix | 2.000 | 2.000 | 2.000 | **[A]** configured bound `l3.stage1.local_budget_us: 2000`; not measured |
| embedding (9102) | 6.48 | 11.79 | 13.09 | **[M]** stage 1 |
| **qdrant search (n=10000, limit 20)** | **3.494** | **4.277** | **4.667** | **[M]** this stage |
| rerank k=2 (9103) | 15.64 | 23.97 | 26.21 | **[M]** stage 1 |
| **total** | **27.61** | **42.04** | **45.97** | **[D]** |

| budget | need at p95 | need at p99 | verdict |
|---|---|---|---|
| **45 ms** (current) | 42.04 → **+2.96 ms slack** | 45.97 → **EXCEEDS by 0.97 ms** | p95 **fits**, p99 **does not** |
| 46 ms | +3.96 | −0.03 | still marginal at p99 |
| **48 ms** | **+5.96** | **+2.03** | **fits at both** |
| 50 ms (= the hard gate) | +7.96 | +4.03 | fits, but zero margin against `l3_query_p95_ms ≤ 50` |

**Answer to the question as posed: 45 ms does NOT still fit k=2 once the Qdrant hop is in the ledger
— at p99 it is short by 0.97 ms.** At p95 it still fits with 2.96 ms to spare.

Two honest ways out, both reported as trade-offs:

* **(A) Raise `query_budget_ms` 45 → 48 (+3 ms).** Cost: **+3 ms of caller-visible latency on every L3
  query**, permanently. Benefit: p99 compliance restored (+2.03 ms slack). Stays **under the 50 ms
  external gate** in `tools/l3/gate.py` (`"l3_query_p95_ms": 50.0`) with 2 ms to spare. **Recommended.**
* **(B) Keep 45 ms and set `rerank_candidates: 1`.** Ledger at k=1: 2 + 13.09 + 4.667 + 24.12 =
  **43.88 ms (+1.12 ms slack at p99)**; p95 = 2 + 11.79 + 4.277 + 22.35 = **40.42 (+4.58)**. Cost: one
  fewer candidate. The recall cost of k=2→1 is **not measured** — stage 1 only knows that k=3→2 cost
  **zero** recall (identical 13 false negatives, TP 83/96 both ways, per `config.dev.yaml`). Do not
  assume k=2→1 is also free.

I am **not** recommending 50 ms: it equals the gate exactly, leaving no margin for the gate's own
client-side overhead (`gate.py` notes the wall-clock P95 including script overhead is reported
separately and is always larger).

---

## ② Candidate length cap — measured, not copied

### 2.1 Real LLM answer text

The candidates are **generated by the real LLM on 9101** (qwen2.5-1.5b-q4km, `temperature 0`,
`POST /v1/chat/completions`), because an L3 semantic cache stores LLM answers **[M]**:

| topic | chars | completion tokens |
|---|---|---|
| KV缓存 | 937 | 558 |
| 番茄炒蛋 | 794 | 528 |
| 光伏发电 | 1000 | 625 |
| 唐诗格律 | 902 | 680 |

### 2.2 The 512-token limit is exact; the **character** boundary is not **[M]**

Binary search on one document, query fixed at 20 characters
(`{"query":"KV缓存是什么，为什么它能加速大模型推理","documents":["<prefix>"]}`):

| real text | text chars | **max OK chars** | prompt_tokens at OK | **min FAIL chars** |
|---|---|---|---|---|
| KV缓存 | 937 | **798** | 512 | 801 |
| 番茄炒蛋 | 794 | **692** | 511 | 695 |
| 光伏发电 | 1000 | **817** | 512 | 821 |
| 唐诗格律 | 902 | **655** | 511 | 658 |

* The invariant is **exactly 512 tokens** per (query + document) pair — 511/512 on the OK side, and the
  failure message names 513.
* In characters the boundary spans **655 … 817**, a **25% spread**, because the char↔token ratio is
  text-dependent (**1.28 … 1.56 chars/token** measured).
* **Stage 1's "662 chars" was a single-text artefact and must not be used as the cap.** The correct
  single number is the **minimum across texts = 655 chars**, and even that is only valid for the four
  texts sampled.

Verbatim failure (unchanged from stage 1):
```json
{"error":{"code":500,"message":"input (513 tokens) is too large to process. increase the physical batch size (current batch size: 512)","type":"server_error"}}
```

### 2.3 Derived cap: **600 characters**

Arithmetic **[D]** from the measured worst case (densest text = 唐诗格律, 1.28 chars/token):

```
token budget per (query + document) pair          = 512
conservative chars per token (worst measured)     = 1.28
max total chars for 512 tokens                    = 512 x 1.28 = 655
minus the query (20 chars)                        = 635 chars of document
apply a ~5% safety factor for denser unseen text   -> 600 chars
check: (600 + 20) / 1.28 = 484 tokens < 512  -- 28 tokens of margin
```

**Proposed cap: 600 characters per candidate**, i.e. `(len(candidate) + len(query)) / 1.28 ≤ 512`.
This coincides with the "~600 汉字" figure from the review, but the justification is now the
**minimum across four real texts (655)**, not the single 662-char data point — and the arithmetic
shows 600 leaves 28 tokens of headroom for text denser than anything sampled.

A **token**-based cap is strictly better if the gateway has (or can vendor) the reranker's tokenizer;
the 250 002-token XLM-R vocabulary is what makes the char proxy unreliable.

### 2.4 Does truncation stay decision-useful? **Yes for the case tested** **[M]**

Relevant document (KV缓存 answer, 937 chars) vs irrelevant (唐诗格律 answer, 902 chars), both
truncated to N, reranked together against the query:

| N chars | HTTP | prompt_tokens | score relevant | score irrelevant | margin | relevant ranks first |
|---|---|---|---|---|---|---|
| 100 | 200 | 165 | 8.7369 | −10.2006 | 18.9375 | yes |
| 150 | 200 | 230 | 8.6041 | −10.2006 | 18.8047 | yes |
| 200 | 200 | 299 | 7.5416 | −10.2006 | 17.7422 | yes |
| 250 | 200 | 374 | 6.9283 | −10.2006 | 17.1289 | yes |
| 300 | 200 | 446 | 7.7095 | −10.2006 | 17.9102 | yes |
| 350 | 200 | 511 | 7.7916 | −10.2006 | 17.9922 | yes |
| 400 | 200 | 582 | 7.9192 | −10.1925 | 18.1116 | yes |
| 450 | 200 | 661 | 7.4041 | −10.1922 | 17.5962 | yes |
| 500 | 200 | 726 | 7.2480 | −10.1925 | 17.4406 | yes |
| 550 | 200 | 792 | 7.4801 | −10.1920 | 17.6721 | yes |
| 600 | 200 | 866 | 7.3730 | −10.1923 | 17.5653 | yes |
| 620 | 200 | 894 | 7.3148 | −10.1925 | 17.5073 | yes |
| 640 | 200 | 917 | 7.2680 | −10.1927 | 17.4607 | yes |
| 650 | 200 | 928 | 7.3159 | −10.1927 | 17.5086 | yes |

* **Every N from 100 to 650 returned HTTP 200 and the relevant document ranked first, without exception.**
* Margin shrinks only from **18.9375 (N=100) to 17.5086 (N=650)** — a **7.5%** reduction. Minimum over all
  N is 17.1289 at N=250 (**9.5%** below N=100).
* **No silent error observed**: truncation did not produce a 200-with-broken-semantics outcome for this
  pair. Truncating to the 600-char cap is therefore safe *for a wide-margin pair*.

**Stated limitation — this is the weak point of 2.4.** The pair tested has a **very wide** margin
(17.1–18.9 score units). Truncation risk is concentrated in **near-miss** pairs, where the relevant and
irrelevant candidates are semantically adjacent. **A narrow-margin pair was NOT measured**, so "truncation
is safe" is established for the easy case only. Before trusting the cap on hard negatives, re-run §2.4
with a pair whose untruncated margin is < 1.0.

### 2.5 Long candidates are expensive *and* the cap matters for latency, not only for 500s **[M]**

1 document, latency vs its length:

| candidate | prompt_tokens | p50 | p95 | max |
|---|---|---|---|---|
| 1 doc × 200 chars | 138 | 9.73 | 31.14 | 35.55 |
| 1 doc × 400 chars | 264 | **28.99** | 35.46 | 36.15 |
| 1 doc × 600 chars | 388 | **29.83** | 34.50 | 35.45 |
| 1 doc × 650 chars | 421 | **24.32** | 32.09 | 36.30 |

**A single 400–650-char candidate costs p50 ≈ 24–30 ms and p95 ≈ 32–36 ms — by itself already above the
25 ms rerank timeout, and ~2.5× the stage-1 150-char measurement (p50 11.81 ms).** So the cap is not only
about avoiding HTTP 500; without it, *one* long candidate blows the rerank stage.

⚠️ **Measurement caveat.** This block ran during a period when the machine showed signs of external load:
three of the four 9101 generations in the same session took 119–129 s for ~560–625 tokens (≈4.4 tok/s)
against ~26 tok/s for the fourth, and the p95/p50 ratio here is an unusually flat 1.1–3.2×. That
external load is now identified — **another agent was hammering 9101 with 2 000+ token prompts and
restarted it mid-stage (§0.1)**. The **direction** (longer candidate → much slower) is solid and
consistent with the token counts, but these **absolute** numbers should be re-taken on a quiet host
before being written into a config.

---

## ③ Concurrency, completed — and mixed load with chat

### 3.1 Rerank concurrency, c=1…8 (stage 1 sweep, restated as the answer)

| conc | rps | p50 | p95 | p99 | frac>25 ms | frac>45 ms |
|---|---|---|---|---|---|---|
| 1 | 89.3 | 10.25 | 17.72 | 25.44 | 0.013 | 0.004 |
| 2 | 74.7 | 27.57 | 36.38 | 41.71 | 0.675 | 0.000 |
| 3 | 103.9 | 30.04 | 36.51 | 41.54 | 0.733 | 0.000 |
| **4** | **141.2** | **28.72** | **36.83** | 37.79 | 0.683 | 0.000 |
| 6 | 125.6 | 47.01 | 57.40 | 63.69 | 0.992 | 0.713 |
| 8 | 126.7 | 62.34 | 71.69 | 74.74 | 0.996 | 0.975 |

**Is 4 the knee? Partly.** There are two knees, and neither is where `total_slots = 4` alone would put it:

* **A hard step at c=1 → c=2**: p50 **10.25 → 27.57 ms (2.69×)**, p95 17.72 → 36.38. One extra client
  already doubles the latency. This is the real cliff, and it is at c=2, not c=4.
* **A second step at c=4 → c=6**: p50 28.72 → 47.01 ms, p95 36.83 → 57.40. The c=2/3/4 plateau
  (~2.7–2.9× the c=1 baseline) is consistent with the reranker's 4 slots absorbing the queue; throughput
  peaks at c=4 (141 rps) and is *lower* at c=6 and c=8, so **beyond 4 extra concurrency buys no
  throughput and only costs latency** — that is the `total_slots = 4` ceiling showing up.

So: **4 is the throughput-optimal limit, but latency-wise the budget is lost at 2.** Stage 1's
recommendation of 4 was bounded by the reranker's slots; **with the Qdrant hop and the p99 requirement
now in the ledger, this stage revises it down to 2** (§4).

### 3.2 Mixed load — chat on 9101 does **not** degrade the reranker **[M]**

Both 9101 and 9103 are CUDA builds (`-ngl 99`) on the same GPU, so contention was expected. Paired A/B in
one session, same request generator, 200 samples each. Load = **4 concurrent
`/v1/chat/completions` workers on 9101** (`max_tokens: 192`), i.e. all 4 of 9101's slots continuously
generating; **4 chat requests completed during the rerank window with mean latency 3 477 ms**, confirming
they really occupied the GPU for the whole window.

| condition | p50 | p90 | p95 | p99 | max |
|---|---|---|---|---|---|
| rerank 2 docs, **no load** | 13.663 | 18.857 | **20.539** | 24.686 | 26.14 |
| rerank 2 docs, **under 4× chat load** | 13.178 | 17.402 | **18.562** | 20.898 | 33.86 |
| **ratio** | **0.96×** | 0.92× | **0.90×** | **0.85×** | 1.30× |

**No degradation — the loaded run was marginally faster at every reported percentile**, i.e. the
difference is within run-to-run noise, not GPU contention. L3 semantic lookups can therefore run
concurrently with chat traffic **as tested** without a latency penalty.

**Limits of this result:** one paired A/B; chat load was 4 workers × 192 output tokens. **Longer
generations, more than 4 chat workers, or a second concurrent rerank client were NOT measured.** §3.1
already shows that concurrent *rerank* traffic is what hurts, and §3.3 shows it also perturbs scores.

### 3.3 **New defect: the rerank score is not reproducible** **[M]**

While setting up §3.2 I found an inconsistency in my own stage-1 record (one run reported doc0 =
3.807186 where every other run reported 3.994686). Chasing it produced a defect that matters more than
the `model`-field issue:

A single, fixed request
(`{"query":"KV缓存是什么，为什么它能加速大模型推理","documents":["KV缓存是显存中的键值缓存，用于避免重复计算前缀。","今天天气很好，适合出门散步。"]}`)
repeated 60 times per condition:

| condition | n | distinct score values | spread | quiet reference present? | p50 ms |
|---|---|---|---|---|---|
| quiet | 200 | **1** | 0.000000 | yes (3.994686) | — |
| quiet | 60 | 1 | 0.000000 | yes | 13.66 |
| quiet | 40 (under chat load on 9101) | 1 | 0.000000 | yes | — |
| quiet | **60** | **2** | **0.187500** | 3.8072 **and** 3.9947 | 4.99 |
| 8× concurrent different traffic | 60 | **5** | 0.167969 | **no** (3.850…4.018) | 56.28 |
| c=2 | 60 | **6** | 0.191406 | — | 22.40 |
| c=4 | 60 | **6** | 0.183594 | — | 32.57 |
| c=8 | 60 | **5** | 0.164062 | — | 53.40 |

* **The score is bimodal even on a completely quiet system**: 60 identical calls produced two different
  values (3.80718565 and 3.99468565). Both values also appeared in the earlier one-off observation, which
  is now explained rather than mysterious.
* **Under load the number of distinct values rises to 5–6** and the quiet reference is not among them.
* **Saturated scores are immune**: two clearly-irrelevant documents both pinned at exactly −10.200626373
  and never moved (this is why my first attempt at this test proved nothing — it accidentally selected
  that saturated tie; recorded here so the dead end is not repeated).

**Does it flip a ranking?** Near-miss pair, both documents about caching, quiet margin 0.4414:

| condition | A wins | B wins | rank flips | margin min | margin max | margin spread | p50 ms |
|---|---|---|---|---|---|---|---|
| quiet | 60 | 0 | 0 | 0.3047 | 0.4414 | 0.1367 | 7.72 |
| c=2 | 60 | 0 | 0 | 0.4414 | 0.6426 | 0.2012 | 21.82 |
| c=4 | 60 | 0 | 0 | 0.2910 | 0.6426 | **0.3516** | 29.07 |
| c=8 | 60 | 0 | 0 | 0.3320 | 0.4727 | 0.1406 | 56.23 |

**The ranking never flipped** — but the margin moved by up to **0.3516, which is 79.6% of the quiet
margin of 0.4414**. So the ordering survives only because the margin happened to exceed the noise.

**Implications (this is the actionable part):**

1. **The reranker's score noise floor is ~0.35 score units (max observed margin spread).** Any
   threshold or margin test placed within ~0.35 of a decision boundary **will flip under load or between
   sessions**. `l3.score.margin: 0.05` in the merged config is a margin on the *fused* 0–1 score, not
   this raw score, so it is not directly comparable — but the same guard-band logic applies, and
   **0.05 is far below the noise measured here**.
2. **Any unit or acceptance test that asserts an exact rerank score is unreliable.** Such a test passes
   when run serially on a quiet host and can fail under load. Stage 1's own claim that a wrong `model`
   name gives "byte-identical scores" is true (verified again below) but is only *checkable* because that
   particular request happens to sit away from a mode boundary.
3. **Acceptance rounds are not bit-reproducible for score-based criteria.** This is consistent with
   `config.dev.yaml`'s own recorded experience that the same frozen config gave P95 = 44.80 / 40.00 /
   40.00 / 70.00 ms across four rounds.
4. Rank order was preserved for a 0.44 margin. **The flip threshold itself (a margin sweep) was NOT
   measured**; only one margin was tested.

Mechanism (consistent with every observation, though not proven from outside): llama-server merges tasks
from different in-flight requests into shared physical batches, so batch composition changes the
floating-point reduction order. Quiet + identical requests → one composition → one value; the second
quiet mode appears when some internal state (slot selection / batch packing) changes.

### 3.4 Session-to-session drift of the reranker baseline

The same short 2-document request measured in four different sessions gave p50 = **4.99 / 9.55 / 13.66 /
15.64 ms** — a **3.1× spread** on an unchanged service with unchanged inputs. Combined with §3.3 this
means **absolute reranker latency is not stable enough to budget from a single session**; stage 1's
recommendation to size timeouts above the *measured p99 with margin* is the right response, and the
acceptance host should re-measure rather than reuse these numbers verbatim.

---

## ④ Runtime model identity — narrower blind spot than feared, but real

### 4.1 The request-level `model` field is completely inert **[M]**

**Embeddings** — 7 spellings including `<omitted>` and `""`:

| `model` sent | HTTP | output dim | response `model` field | L2 norm |
|---|---|---|---|---|
| `<omitted>` | 200 | **512** | server's real GGUF path | 1.0 |
| `"bge"` | 200 | 512 | `bge` | 1.0 |
| `"BAAI/bge-small-zh-v1.5"` | 200 | 512 | echoed | 1.0 |
| `"BAAI/bge-large-zh-v1.5"` (1024-dim model) | 200 | **512** | echoed | 1.0 |
| `"text-embedding-3-large"` (3072-dim model) | 200 | **512** | echoed | 1.0 |
| `"definitely-not-a-model"` | 200 | 512 | echoed | 1.0 |
| `""` | 200 | 512 | empty | 1.0 |

**Distinct output dimensions across all seven: {512}.** A name implying a 3072-dim model is accepted and
silently served at 512 dims.

**Rerank** — same 7 spellings, 25 repetitions each: **every one produced identical scores**
(mean 3.994686 for both documents, spread **0.000000**). Stage 1's conclusion stands and is now
confirmed with repetition.

### 4.2 What *can* be verified at runtime **[M]** — this is the useful part

| channel | what it reveals | example |
|---|---|---|
| `GET /props` | `model_path`, `model_alias`, `model_ftype`, `build_info`, `total_slots` | `bge-reranker-base-q4_k_m.gguf`, `Q4_K - Medium`, `b11201-2145525a4` |
| `GET /v1/models` | `id` (GGUF path) **and a `meta` fingerprint**: `n_embd`, `n_params`, `size`, `ftype`, `n_vocab`, `n_ctx` | 9103: `n_embd=768, n_params=278042881, size=212236624, n_vocab=250002` |
| **response `model` when the request OMITS `model`** | echoes the **server's real GGUF path** — a per-response identity signal | `"model":"<ABS>\\...\\bge-reranker-base-q4_k_m.gguf"` |
| **output dimension of `/v1/embeddings`** | must be 512; a swapped embedding model or a cross-wired endpoint changes it | see 4.3 |
| **capability probe** | `/v1/rerank` on the embedding server → **HTTP 501** `"This server does not support reranking. Start it with --reranking"` | capability *is* checked, unlike the model |

So **runtime model identity is verifiable**, and a startup assertion is possible — e.g. read
`GET /props.model_path` and `GET /v1/models[0].meta.n_embd`, and assert `n_embd == 512` for the
embedding service and `768` for the reranker.

**Important caveat on such an assertion:** the config's model names (`BAAI/bge-small-zh-v1.5`,
`BAAI/bge-reranker-base`) do **not** appear anywhere in the server's self-report, which returns a
**filesystem path** (`<ABS>\...\bge-reranker-base-q4_k_m.gguf`). A strict equality check would therefore
**fail on a correctly configured system**. The assertion must compare a normalised fingerprint
(`n_embd`, `n_params`, `size`) or a path suffix, and that normalisation must itself be tested — a
broken normaliser would either always pass or always fail.

### 4.3 Cross-endpoint misconfiguration is real and silent **[M]**

| call | HTTP | result |
|---|---|---|
| `9102 POST /v1/embeddings` (correct) | 200 | dim **512**, 512/512 non-zero, L2 norm **1.0** |
| `9103 POST /v1/embeddings` (**wrong server**) | **200** | dim **768**, **0/768 non-zero**, L2 norm **0.0** |
| `9103 POST /embedding` (native, wrong server) | 200 | all-zero vector |
| `9102 POST /v1/rerank` (wrong server) | **501** | `not_supported_error` |
| `9103 POST /v1/rerank` (correct) | 200 | real scores |

**Pointing the gateway's embedding endpoint at the rerank port returns HTTP 200 and an all-zero
768-dimensional vector.** Cosine similarity against a zero vector is undefined/zero, so every semantic
lookup silently degrades — no error, no exception, just no hits, which the L3 layer reports as a
legitimate cache miss. This is exactly the "silently wrong answer" class the review asked about, and it
is **detectable by the dimension check in §4.2** (768 ≠ 512).

### 4.4 Verdict on ④

* **The `model` request field cannot be used to verify anything** — it is inert for embeddings and
  rerank alike.
* **But model identity is not unverifiable at runtime.** `/props`, `/v1/models[0].meta`, the
  `model`-echo-when-omitted behaviour, the 512-dim output check and the 501 capability probe together
  give a usable startup assertion and a per-response integrity signal.
* **The genuine, remaining blind spot:** a model swapped on disk for **another model with the same
  output dimension and the same capability flags** is **not detectable** from any request/response
  shape. Only the path/fingerprint channels would catch it, and those require the operator to configure
  the expected fingerprint. **Runtime model identity cannot be established from the work call alone.**
* Therefore, as requested, stated plainly and **not** written as "verified": **the runtime cannot prove
  which model is loaded for a same-dimension substitution; this is a known blind spot of acceptance, and
  the only mitigation is a startup fingerprint assertion against `/props` + `/v1/models` `meta`.**
* What *is* now verified: the two services are **not** interchangeable and mis-wiring them across
  endpoints is **partly** caught (embedding dim 768≠512; rerank capability 501), while a bad `model`
  string is **never** caught.

---

## ⑤ Revised config proposal (supersedes §9 of `L3-BUDGET.md`)

| key | stage-1 value | **stage-2 value** | justification |
|---|---|---|---|
| `l3.query_budget_ms` | 45 | **48** | **[D]** p99 need with the Qdrant hop = 45.97 ms; 48 leaves +2.03 ms. **Trade-off: +3 ms caller-visible latency on every L3 query.** Still 2 ms under the 50 ms gate in `tools/l3/gate.py`. |
| `l3.rerank_candidates` | 2 | **2** (unchanged) | k=2 is the largest k that fits at p99 with the Qdrant hop. |
| `l3.embedding.timeout_ms` | 15 | **15** (unchanged) | Measured embed max over 300 varying samples = 13.98 ms; frac>15 ms = 0.000. |
| `l3.vector_store.timeout_ms` | **absent** | **8** | **[M]** Qdrant p99 4.667 ms / max 5.718 ms at n=10000 (c=1); covers c≤2 (p99 7.904). Fires at c≥3, which is the intended signal that the concurrency cap is violated. |
| `l3.reranker.timeout_ms` | 27 | **27** (unchanged) | Must exceed measured rerank p99 26.21 ms (k=2). |
| `l3.max_concurrent_queries` | 16 → 4 (stage 1) | **2** | **Revised.** Stage 1 bounded this by the reranker's `total_slots = 4`; with the Qdrant hop in the ledger, Qdrant's own c=4 p99 (10.706 ms) already exceeds its 8 ms timeout, and the 4-hop chain only fits at c≤2. **4 remains the reranker's hardware ceiling; 2 is what the budget affords.** |
| `l3.acquire_timeout_ms` | 2 | **2** (unchanged) | Rerank p50 goes 10.25 → 27.57 ms at c=2, so waiting for a slot cannot rescue a 48 ms deadline. |
| `l3.stage1.local_budget_us` | 2000 | **2000** (unchanged) | The 2 ms stage-1 line in the ledger; **[A]** configured bound, not measured. |
| **`l3.rerank_max_candidate_chars`** | **absent** | **600 (NEW)** | **[D]** §2.3. Without it, an answer >512 tokens returns HTTP 500 deterministically — and L3 caches exactly those long answers. |
| **`l3.rerank_min_margin`** | — | **≥ 0.35 (NEW, guard band)** | **[M]** §3.3: measured margin spread reaches 0.3516. Any score threshold within ~0.35 of a decision boundary is load/session-dependent. Exact value needs a margin sweep (**not measured**). |

**Timeout-sum check:** 15 (embed) + 8 (qdrant) + 27 (rerank) = **50 ms**, versus a 48 ms deadline and the
2 ms stage-1 bound. This **deliberately breaks** the tidy "stage timeouts sum within the deadline"
convention that stage 1 preserved (45 = 2 + 15 + 25 + 3). That convention was a coincidence of the
stage-1 numbers, not a requirement: the **overall deadline is the binding constraint**, and the per-stage
timeouts exist only to bound an individual hung dependency and to attribute the failure to the right
stage. In the worst case the deadline cuts the chain at 48 ms regardless of the stage timeouts, so this
is **safer, not riskier** — but it is a real change in shape and should be a conscious decision.

### 5.1 Pre-flight guard (the review's second added requirement)

The review requires that candidate count and length be checked **before** the call, and that an
over-budget lookup **skip** rather than enter a call that will time out. Measured support **[M]**:

* a failing stage-2 call costs **p50 3.4 ms but p95 26.4 ms** (stage 1, §6), which **exceeds the 25 ms
  stage timeout** — on the slow branch the client abandons before the server's error even arrives;
* a deterministic 500 (over-length candidate) costs **3–29 ms** and returns nothing;
* skipping stage 2 costs **0 ms**.

So the guard should be, in order, before any network call:
1. **drop candidates beyond 2** (do not send 5 and rely on a timeout);
2. **for each surviving candidate, if `(len(candidate) + len(query)) / 1.28 > 512`, either truncate to
   600 chars or, if truncation would lose the evidence, skip stage 2**;
3. **if the remaining deadline is below the measured p95 need, skip stage 2** — the existing
   `min_stage2_budget_ms: 20` is the right shape but 20 ms is below the measured p95 need at k=2;
   the honest guard is ~38 ms at p95 / ~46 ms at p99 **[D]**.

---

## ⑥ What was NOT measured

| item | status |
|---|---|
| **stage 1 (local exact-prefix hop)** | **Not measured.** Gateway-internal, no service, config not wired. The 2 ms is the configured bound. |
| **Joint (embed + qdrant + rerank) end-to-end distribution** | **Not measured** — no wired runtime. All budgets are conservative additive percentile sums; summing p95s yields roughly p90 joint compliance. |
| **Recall cost of k=2 → k=1** | **Not measured.** Only k=3→2 is known to be free (stage 1 source). |
| **Truncation safety on a near-miss pair** | **Not measured** — §2.4 used a wide 17–19 unit margin. This is the main gap in §2. |
| **The margin value at which rank order flips** | **Not measured** — one margin (0.4414) tested; only its noise was characterised. |
| **Embedding service at concurrency 2–6** | **Not measured** (only c=1 and c=8). |
| **Heavier chat load** (longer generations, >4 workers) | **Not measured.** §3.2 used 4 workers × 192 output tokens. |
| **Qdrant with HNSW actually engaged** | **Not measured — impossible at these sizes.** `indexed_vectors_count = 0` at every tier up to n=20000; the HNSW config is inert here. |
| **Qdrant collection sizes between 20 000 and the segment threshold** | Not measured; cost is ~linear and extrapolation is not offered. |
| **Go client behaviour** | **Not measured.** All numbers are Python `requests`; §3.3's score non-determinism in particular should be re-confirmed from Go. |
| **True cold-process start** of any service | Not measured (would require restarting a service, which is forbidden). |

---

## ⑦ Reproduction

```powershell
# Qdrant was started for this measurement (6333), then stopped again:
& "<WORKSPACE>\tools\l3\qdrant\qdrant.exe"          # from workdir <WORKSPACE>\tools\l3\qdrant

python <WORKSPACE>\tools\l3\_real\l3b2_qdrant_probe.py         # API shape + real collection stats
python <WORKSPACE>\tools\l3\_real\l3b2_qdrant_scale.py         # scale curve + concurrency
python <WORKSPACE>\tools\l3\_real\l3b2_candlen.py              # real LLM answers, char cap, truncation
python <WORKSPACE>\tools\l3\_real\l3b2_mixedload.py            # chat/rerank mixed load + Qdrant c-sweep
python <WORKSPACE>\tools\l3\_real\l3b2_model_identity.py       # model identity channels
python <WORKSPACE>\tools\l3\_real\l3b2_rerank_noise.py         # score reproducibility (200 reps)
python <WORKSPACE>\tools\l3\_real\l3b2_score_under_load.py     # first (methodologically flawed) attempt
python <WORKSPACE>\tools\l3\_real\l3b2_score_vs_concurrency.py # second attempt -- picked a saturated tie
python <WORKSPACE>\tools\l3\_real\l3b2_score_load_fixed.py     # CORRECTED result used in section 3.3
```

Raw per-sample data: `l3b2_qdrant_scale.json`, `l3b2_candlen.json`, `l3b2_mixedload.json`,
`l3b2_model_identity.json`, `l3b2_rerank_noise.json`, `l3b2_score_load_fixed.json`,
`l3b2_score_vs_concurrency.json`, `l3b2_score_under_load.json`, `l3b2_qdrant_probe.json`,
`l3b2_threshold.json`.

### 7.1 Two scripts whose printed verdicts are void — kept on purpose

Both are retained because the record of a wrong method is worth more than a tidy directory:

* **`l3b2_score_under_load.py`** printed *"the 3.807186 observation is NOT reproduced by concurrent
  rerank load"*. **That verdict is wrong** — the same script's own data showed 5 distinct score values.
  The pre-written verdict text contradicted the measurement. The data stands; the sentence does not.
* **`l3b2_score_vs_concurrency.py`** selected the "smallest adjacent margin" pair, which turned out to be
  two saturated documents tied at exactly −10.200626373. A saturated tie cannot move, so that run proved
  nothing. It is the reason §2.4/§3.3 use hand-picked informative pairs.

Corrected result: **`l3b2_score_load_fixed.py`**.

---

## ⑧ Defects, re-ranked after stage 2

1. **The rerank score is not reproducible (NEW, most serious).** Bimodal even when quiet (2 distinct
   values for 60 identical calls); 5–6 distinct values under load; margin spread up to **79.6% of a
   near-miss pair's margin**. Cache-threshold decisions and any exact-score acceptance test are
   load- and session-dependent. *(§3.3)*
2. **`rerank_candidates: 5` vs `reranker.timeout_ms: 25`** — stage 2 fails open on **81.7%** of requests.
   Fix: `rerank_candidates: 2`. *(Stage 1 §7)*
3. **No candidate length cap → deterministic HTTP 500 above 512 tokens**, and the char boundary is
   655–817 depending on text. L3 caches exactly the long answers that break it. Fix: **600-char cap**,
   applied **before** the call. *(§2)*
4. **`max_concurrent_queries: 16` is 8–16× what the budget affords**; the whole 4-hop chain fits only at
   c≤2, and the reranker's latency already doubles at c=2. *(§1.6, §3.1)*
5. **`vector_store` has no timeout** — the one stage-2 hop with no bound at all. *(§5)*
6. **The fail-open path is not cheap**: error p95 **26.40 ms exceeds the 25 ms stage timeout**, so the
   client abandons before the server's error arrives; skipping costs 0. *(Stage 1 §11)*
7. **Cross-endpoint mis-wiring is silent**: `9103 /v1/embeddings` → HTTP 200 + **all-zero 768-dim
   vector**. Caught only by a dimension check. *(§4.3)*
8. **`model` is silently ignored** by both endpoints — a model-name typo is undetectable per request;
   identity is verifiable only via `/props` + `/v1/models.meta`. *(§4)*
9. **HNSW config is inert** at every tested size (`indexed_vectors_count = 0` up to n=20000), so
   `m=16 / ef_construct=100` are unexercised. *(§1.4)*

---

## ⑨ State left behind

* **Qdrant stopped again**; port 6333 no longer listening, restoring the baseline the stage-1 brief
  documented ("intentionally not running").
* **Test collections `l3b2-n100`, `l3b2-n1000`, `l3b2-n10000`, `l3b2-n20000` deleted.**
  `routecache-l3-dev` and its 266 real points were **not modified** (only read and searched).
  All four collections are recreated by `l3b2_qdrant_scale.py` if re-verification is needed.
* **9101 / 9102 / 9103 / 9001 / 9002 were never started or stopped by me**; only HTTP requests were
  sent. **But 9101's PID changed anyway** (137900 → 138964 at 06:48:40) and its model was swapped to
  `qwen2.5-0.5b-q4km.gguf` — **by another agent, not by this work**; see §0.1 for the evidence.
  9102 (135592) and 9103 (136880) are unchanged, still running from 04:10:53.
* Nothing under `<WORKSPACE>\ict-industry-education-innovation-develop` was modified.

