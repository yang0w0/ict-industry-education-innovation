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
# L3 latency budget — Stage 3: narrow-margin truncation, HNSW dead config, re-measurement

Continuation of `L3-BUDGET.md` (stage 1) and `L3-BUDGET-2.md` (stage 2).
Labels: **[M]** measured · **[D]** derived by arithmetic from [M] · **[A]** assumed / not measured.

**Stage-3 answers in one line each:**

1. **The 600-character cap is SAFE, and lowering it would be worse.** Across 10 adjacent pairs
   (4 of them in the 0.35–2.0 near-miss band), truncation to N=600 caused **0 flips**, retaining
   **100.4%** of the untruncated margin. Flips occur only at **N ≤ 450** — 3 of the 4 narrowest pairs
   flipped at some N ≤ 450, worst at N=150. The risk is in *aggressive* truncation, not at the cap. **[M]**
2. **HNSW is confirmed dead config at production scale.** At n = 10 000 the collection splits into
   **8 segments of ~1 250 points**, and `indexing_threshold: 10000` is evaluated **per segment**, so
   `indexed_vectors_count = 0` and every query is an exact brute-force scan. Changing *only*
   `indexing_threshold` (→1000) or *only* `default_segment_number` (→1) makes HNSW build, which
   isolates both gates. **[M]**
3. **Stage 2's long-candidate claim was wrong.** After cache-busting, 1 candidate × 600 chars is
   **p50 10.52 / p95 11.65 ms**, comfortably inside the 25 ms stage timeout — not the p50 29.83 /
   p95 34.49 ms stage 2 reported. Stage 2's curve was inflated **~3×** by external load. **[M]**
4. **No name-based model check is usable.** All four name normalisations (`strict`, `basename`,
   `substring`, `token-subset`) **fail on the two real config names** because of the `BAAI/` org
   prefix, which never appears in the server's file path. Only a **structural fingerprint**
   (`meta.n_embd` + capability probe) passes every case. **[M]**

---

## 0. Discipline, and the external-interference addendum

| Constraint | Status |
|---|---|
| Do not modify `ict-industry-education-innovation-develop` | Honoured — read-only reads only. |
| Do not start/stop 9001/9002/9101/9102/9103 | Honoured. Qdrant was started and stopped again (the sanctioned exception). |
| Qdrant stopped when done; test collections removed | Done — only `routecache-l3-dev` (266 points) remains (§9). |
| Every number labelled; unmeasured written as such | Done. |

### 0.1 The three requested pieces of evidence

**(1) Exact restart time of 9101.** **[M]**

| evidence | value |
|---|---|
| `srv9101-chat-cuda.pid` content | `138964` |
| `srv9101-chat-cuda.pid` **LastWriteTime** | **2026-09-27 06:48:40** (CreationTime 04:10:53) |
| process 138964 `StartTime` | **2026-09-27 06:48:40** |
| `srv9101-chat-cuda.err.log` **CreationTime** | **2026-09-27 04:10:53** — *see correction below* |
| err log LastWriteTime / size | 06:54:52 / 1 157 522 bytes (was 849 111 B when first inspected) |
| err log first line | `0.00.002.229 I srv llama_server: initializing ...` |
| launcher scripts I never invoked | `start-servers.ps1` mtime 04:10:50, `restart-9101.ps1` mtime 04:36:31 |

**Correction to stage 2: the err log was NOT "truncated and rewritten".** Its CreationTime is
04:10:53, i.e. the same file has been open since the original start; only the PID file was rewritten
at 06:48:40. Stage 2's phrasing was wrong and is withdrawn. The restart itself is not in doubt — the
new process's own `StartTime` is 06:48:40 and its model differs.

**(2) The 9101-attributable numbers I measured, and the artifact timeline.** **[M]**

Timeline reconstructed from my own output files' mtimes (so each row is when that script finished):

| time | artifact | touched 9101? |
|---|---|---|
| 06:40:16 | `l3b2_qdrant_probe.json` | no |
| 06:40:52 | `l3b2_model_identity.json` | no (9102/9103 only) |
| 06:41:16 | `l3b2_qdrant_scale.json` | no |
| 06:41:33 | `l3b2_rerank_noise.json` | no |
| **06:48:42** | **`l3b2_candlen.json`** | **yes — its generation section finished ~2 s AFTER the restart** |
| 06:49:09 | `l3b2_mixedload.json` | **yes — its chat-load window straddles the restart** |
| 06:49:37 | `l3b2_score_under_load.json` | no (9103) |
| 06:50:28 | `l3b2_score_vs_concurrency.json` | no (9103) |
| 06:51:11 | `l3b2_score_load_fixed.json` | no (9103) |

**The complete list of stage-2 numbers that depend on 9101:**

* `l3b2_candlen.py` §2.1 — the four generated answers (937 / 794 / 1000 / 902 chars) and their
  generation times (125.92 / 129.19 / 118.91 / 25.90 s). These ran on the **old 1.5b process under
  heavy third-party load** (≈4.4 tok/s vs ≈26 tok/s for the fourth). **Affected:** the generation-time
  figures, which I never used for any conclusion. **Not affected:** the §2 conclusions themselves,
  because the 512-token boundary is imposed by **9103's tokenizer** (250 002-token XLM-R vocabulary)
  and is independent of which LLM wrote the text, and the texts are genuine LLM answers either way.
* `l3b2_mixedload.py` §3.2 — the 4 chat workers on 9101. **Affected: this is the one real casualty.**
  The window straddles the 06:48:40 restart, so "chat load does not degrade the reranker" (§3.2 of
  stage 2) rests on a chat load that may have been interrupted mid-test. **I did not re-run it** — see
  §6, where it is downgraded to *not verified*.
* Everything else in stage 2 (embedding, rerank, Qdrant, scores, candidate length) used 9102/9103,
  which were **never restarted** — both still show `StartTime` 04:10:53 and PIDs 135592 / 136880.

**(3) Declaration, as requested.** **[M]**

> **All 9101-related numbers measured before and after 06:48:40 are NOT comparable.** The restart
> changed 9101's model from `qwen2.5-1.5b-q4km.gguf` to `qwen2.5-0.5b-q4km.gguf`
> (`n_params` 1 777 088 000 → 630 167 424, `n_embd` 1536 → 896) and its `total_slots` from 4 to
> **16**, and 9101 was simultaneously serving 4 852 third-party `print_timing` entries with slot
> contexts up to `n_tokens = 2928`. Any 9101 latency or throughput figure from this session is
> reported with its side of the restart and must not be pooled with the other side.

Also recorded: the stage-3 length→latency run **reports its own load state** rather than assuming
quiet, and it judged itself **not fully quiet** (§3.1).

---

## ① Narrow-margin truncation safety — the gating measurement for the 600-char cap

### 1.1 How the pairs were selected (no cherry-picking)

**Corpus.** 6 families × 3 documents, each document about a **different but topically adjacent
mechanism** (KV cache / prefix cache / paged attention; semantic cache / vector search / eviction;
three Chinese dishes; regulated verse / ci / ancient verse; token bucket / leaky bucket / sliding
window; speculative decoding / continuous batching / quantisation). Adjacent ranks are therefore
genuine near-misses — a *wrong-but-similar* cached answer competing with the right one — not
paraphrases of a single text. Document lengths **607–838 chars** **[M]**, so a sweep to N=600 is real
for every document.

**Selection rule.** Every adjacent pair in each family's ranking is a candidate (10 formed). A pair is
called **in-band** when its measured untruncated margin lies in **[0.35, 2.0]**:

* **lower bound 0.35** — stage 2's measured score-noise band. Below it a flip could come from noise
  rather than from truncation, so such a pair is **undecidable** and is reported as excluded, never
  silently dropped;
* **upper bound 2.0** — above it the pair is not a near-miss.

**Result: 10 candidate pairs, 4 in band, 0 below the noise floor, margins spanning 0.6601 … 8.5353.**
**[M]** The review asked for ≥10 *in-band* pairs; **that target was not met** — only 4 in-band pairs
exist in this corpus, because this reranker separates distinct mechanisms by 3–9 score units. Rather
than manufacture pairs, **all 10 pairs were tested** and the flip result is reported as a function of
each pair's own margin, which covers the whole risk axis and is strictly more informative.

### 1.2 Each pair's own noise band first, so flips are attributable **[M]**

At the 640-char baseline, 8 repetitions per pair:

| pair | margin | noise min | noise max | band | distinct values |
|---|---|---|---|---|---|
| 0 | 6.5817 | 6.5817 | 6.5817 | **0.0000** | 1 |
| 1 *(in band)* | 1.1902 | 1.1902 | 1.1902 | **0.0000** | 1 |
| 2 | 8.1591 | 8.1591 | 8.1591 | **0.0000** | 1 |
| 3 *(in band)* | 0.6601 | 0.6601 | 0.6601 | **0.0000** | 1 |
| 4 | 8.5353 | 8.5353 | 8.5353 | **0.0000** | 1 |
| 5 | 4.2170 | 4.2170 | 4.2170 | **0.0000** | 1 |
| 6 | 3.3015 | 3.3015 | 3.3015 | **0.0000** | 1 |
| 7 *(in band)* | 1.8773 | 1.8773 | 1.8773 | **0.0000** | 1 |
| 8 | 6.8290 | 6.8290 | 6.8290 | **0.0000** | 1 |
| 9 *(in band)* | 0.7593 | 0.7593 | 0.7593 | **0.0000** | 1 |

**Every noise band is exactly 0.0000** — the host was quiet during this run, so **every flip reported
below is attributable to truncation, not to noise.** (Stage 2 measured a 0.35 noise band under load;
this run did not reproduce it, which is itself consistent with §3.3 of stage 2 identifying *concurrent
rerank traffic* as the noise source.)

### 1.3 Truncation sweep — the answer **[M]**

Both documents truncated to N; 10 valid rows at every N.

| N | valid rows | skipped (doc < N) | HTTP 5xx | **flips** | flips among in-band | min margin | median margin | mean / quiet margin |
|---|---|---|---|---|---|---|---|---|
| 100 | 10 | 0 | 0 | **1** | 1 | −7.9473 | 4.2979 | 0.9654 |
| 150 | 10 | 0 | 0 | **2** | 2 | −10.5234 | 4.6838 | 0.9076 |
| 200 | 10 | 0 | 0 | **2** | 2 | −0.9785 | 3.7686 | 0.9189 |
| 250 | 10 | 0 | 0 | 0 | 0 | 0.1494 | 3.7456 | 1.0237 |
| 300 | 10 | 0 | 0 | 0 | 0 | 0.4102 | 4.4930 | 1.0942 |
| 350 | 10 | 0 | 0 | **1** | 1 | −0.0980 | 4.4312 | 1.0642 |
| 400 | 10 | 0 | 0 | **1** | 1 | −1.0833 | 4.8665 | 1.0628 |
| 450 | 10 | 0 | 0 | **1** | 1 | −0.3323 | 3.7197 | 0.9511 |
| 500 | 10 | 0 | 0 | 0 | 0 | 0.9251 | 3.8124 | 0.9648 |
| 550 | 10 | 0 | 0 | 0 | 0 | 0.6883 | 3.4183 | 0.9815 |
| **600** | **10** | **0** | **0** | **0** | **0** | **0.5074** | 4.0452 | **1.0040** |

Per-pair margins (* = the ranking flipped at that N):

| pair | quiet | N100 | N150 | N200 | N250 | N300 | N350 | N400 | N450 | N500 | N550 | N600 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 6.5817 | 4.1631 | 4.5410 | 3.2461 | 4.2549 | 5.9355 | 6.5857 | 5.0524 | 5.2389 | 4.9952 | 5.6145 | 5.1724 |
| 1 *in band* | 1.1902 | 0.9473 | 0.8926 | 2.5996 | 2.0801 | 1.9941 | 1.2924 | 2.3041 | 2.6602 | 2.0690 | 2.4826 | 2.8670 |
| 2 | 8.1591 | 11.4453 | 12.2480 | 12.3301 | 12.4941 | 11.8418 | 7.2790 | 7.8839 | 8.0663 | 7.9069 | 8.4269 | 8.5671 |
| 3 *in band* | 0.6601 | 2.1289 | **−0.1348\*** | 0.6426 | 0.2617 | 1.3398 | 4.9515 | 4.7534 | 0.9578 | 0.9251 | 0.6883 | 0.5074 |
| 4 | 8.5353 | 7.2075 | 7.3706 | 7.4192 | 8.4316 | 7.8462 | 8.9266 | 8.8121 | 8.1781 | 8.3083 | 8.5919 | 8.5827 |
| 5 | 4.2170 | 4.4888 | 4.6528 | 4.6567 | 4.2405 | 4.4626 | 3.9109 | 3.9636 | 4.2552 | 4.3699 | 4.3540 | 4.2333 |
| 6 | 3.3015 | 11.5176 | 12.1758 | 4.2910 | 3.0469 | 4.5234 | 3.8491 | 4.9795 | 3.1843 | 3.2548 | 1.0313 | 3.8572 |
| 7 *in band* | 1.8773 | **−8.0605\*** | **−10.2578\*** | **−1.0918\*** | 1.3301 | 0.6016 | **−0.0980\*** | **−1.0833\*** | 0.9476 | 1.7252 | 2.0195 | 1.7203 |
| 8 | 6.8290 | 6.1104 | 6.8499 | 6.1787 | 6.4170 | 7.4492 | 7.3527 | 7.5168 | 6.8951 | 5.6318 | 6.2003 | 5.4515 |
| 9 *in band* | 0.7593 | 0.4971 | 0.1831 | **−1.1618\*** | 0.1660 | 0.5293 | 0.7639 | 0.5706 | **−0.3323\*** | 1.4437 | 1.9236 | 1.3182 |

### 1.4 Answer to the question as posed

**Does 600-character truncation flip narrow-margin pairs? No.**

* **0 flips in 10/10 pairs at N=600**, and **0/4 among the in-band pairs**.
* Mean margin retained at N=600 = **1.0040** — i.e. **no measurable margin loss at all**.
* Flips are confined to **N ≤ 450**: 3 of the 4 in-band pairs flipped at some N in that range
  (pair 3 at N=150; pair 7 at N=100/150/200/350/400; pair 9 at N=200/450), worst at **N=150 where 2 of
  10 pairs flipped**. Every flipping pair had a margin ≤ 1.88.
* The flip pattern is **non-monotonic in N** (e.g. pair 7 flips at 350–400 but not at 250–300),
  which is expected: truncation removes *specific* evidence, so which side loses more depends on
  where the cut lands.

**Consequence for the dispute in the brief — "skip stage 2" vs "lower the cap":**

> **Neither. Keep 600, and do not lower it.** The measured risk lives at *aggressive* truncation
> (N ≤ 450), so lowering the cap would move the system **toward** the flipping region, not away from
> it. The pre-flight rule should therefore be a **floor, not a lower cap**:
>
> **never send a rerank candidate truncated below 600 characters; if a candidate cannot be fitted
> within the token limit without cutting below ~500 characters, skip stage 2 entirely rather than
> send a heavily truncated candidate.**
>
> This is the opposite of the "lower the cap to be safe" instinct, and it is what the data says.
> It is also cheap: 600 chars is already the top of the feasible range, because the token limit caps
> us at ~655 chars.

### 1.5 The character cap re-derived, now across 7 real texts **[M]**

Two independent binary searches on the stage-3 authored texts extend the stage-2 boundary table:

| text | text chars | **max OK chars** | prompt_tokens at OK | min FAIL chars |
|---|---|---|---|---|
| stage-2 LLM answer (KV缓存) | 937 | 798 | 512 | 801 |
| stage-2 LLM answer (番茄炒蛋) | 794 | 692 | 511 | 695 |
| stage-2 LLM answer (光伏发电) | 1000 | 817 | 512 | 821 |
| stage-2 LLM answer (唐诗格律) | 902 | **655** | 511 | 658 |
| stage-3 authored doc A | 838 | **673** | 512 | 676 |
| stage-3 authored doc B | 677 | **674** | 512 | 677 |
| stage-3 authored doc C (番茄炒蛋) | 641 | no cliff within text | — | — |

**Invariant: exactly 512 tokens per (query + document) pair. In characters the boundary spans
655 … 817 — a 25% spread — and the minimum across all 7 texts is 655 chars.**

The 600-char cap therefore keeps a **55-character margin** against the densest text measured
**[D]**: `(600 + 20) / 1.354 = 458 tokens < 512`, versus the stage-2 arithmetic which used the same
1.28 worst-case ratio and reached 600 as well. **Two independent text samples now agree on the same
cap.** Corroborating evidence: in the stage-3 baseline attempt, a 640-char document **still** returned
HTTP 500 (`input (514 tokens)`) for one family — so 640 chars is *not* universally safe, and 600 sits
below the observed minimum for good reason.

---

## ② HNSW is dead config at production scale — confirmed

### 2.1 The gate, isolated by two single-variable experiments **[M]**

All four collections built at **n = 10 000** (= `l3.max_entries`) with the production vector config
(512 / Cosine / m=16 / ef_construct=100 / on_disk_payload=true); only the named knob differs.

| case | changed | points | segments | **avg points/segment** | indexing_threshold | **indexed_vectors_count** | regime |
|---|---|---|---|---|---|---|---|
| **A production verbatim** | — | 10 000 | **8** | **1 250** | 10 000 | **0** | **BRUTE FORCE** |
| B | `default_segment_number: 0 → 1` | 10 000 | 2 | 5 000 | 10 000 | **10 000** | **HNSW** |
| C | `indexing_threshold: 10000 → 1000` | 10 000 | 8 | 1 250 | 1 000 | **10 000** | **HNSW** |
| D | `indexing_threshold: 10000 → 100` | 10 000 | 8 | 1 250 | 100 | **10 000** | **HNSW** |

**Answer to "at production scale, how many points per segment, and does it reach the threshold?":**
with the shipped config, **8 segments × ~1 250 points each, against a per-segment threshold of
10 000 — it is short by a factor of 8.** HNSW is never built, at n = 10 000 or at any size tested
(stage 2 measured n = 100 / 1 000 / 10 000 / 20 000, all `indexed_vectors_count = 0`).

Because B and C each change **exactly one** knob and each flips the regime, both the segmentation and
the threshold are proven to be gates; **with the shipped values neither is ever satisfied.** **[M]**

### 2.2 Is brute-force latency at production scale acceptable? **[M]**

| case | regime | p50 | p95 | p99 | max |
|---|---|---|---|---|---|
| A production (n=10 000) | BRUTE FORCE | **3.992** | **5.097** | **6.833** | — |
| B (n=10 000) | HNSW | 3.954 | 4.687 | 5.138 | — |
| C (n=10 000) | HNSW | 3.700 | 4.663 | 4.982 | — |
| D (n=10 000) | HNSW | 4.078 | 4.827 | 5.431 | — |
| n=4 000, realistic geometry | BRUTE FORCE | 3.250 | 4.259 | 5.381 | 6.345 |
| n=4 000, realistic geometry | HNSW | 3.318 | 4.243 | 4.787 | 6.020 |

**Yes, acceptable.** Brute force at the configured ceiling costs **p99 6.833 ms**, which fits the
stage-2 ledger (the budget line uses 4.277 ms at p95 / 4.667 ms at p99 from stage 2's cleaner run).
Enabling HNSW buys **≈0–1.9 ms at p99** — noise-level, and at n=4 000 it is a wash or slightly worse
at p50. **A 200× growth in collection size costs ≈+0.7 ms per 10 000 points** because the scan is
exact and cheap at this scale.

### 2.3 Recall — and a retraction **[M]**

Stage 2's HNSW recall figure was **0.0000**, and stage 2 already flagged it as suspect. Stage 3
resolves it: that number was an **artefact of isotropic synthetic vectors**, which in 512 dimensions
have no neighborhood structure, so the exact top-20 is itself nearly arbitrary. **The 0.0000 figure is
withdrawn.**

Re-measured on **real-embedding geometry** (the 266 real vectors from the live collection, tiled with
small noise and renormalised to n = 4 000, so cluster structure is present):

| regime | `indexed_vectors_count` | **recall vs exact top-20** | p50 | p99 |
|---|---|---|---|---|
| BRUTE FORCE | 0 | **20/20 = 1.0000** | 3.250 | 5.381 |
| HNSW | 4 000 | **20/20 = 1.0000** | 3.318 | 4.787 |

**HNSW does not lose recall here.** But note the score gap between rank 20 and rank 21 in the exact
ranking: **0.000770** — i.e. the top-20 boundary is essentially a tie, so "recall" at k=20 is a weak
notion in this corpus. That is a property of the data (near-duplicate tiled vectors), so both 20/20
figures should be read as "the two regimes agree on a set whose boundary is nearly arbitrary."

### 2.4 Same defect class, and the recommendation

The review calls this the third silent-regression class: a key that is **accepted, validated, and
never takes effect**. This is a textbook instance — `hnsw_config: {m: 16, ef_construct: 100}` is
parsed, echoed back by `GET /collections/{name}` as authoritative config, and **never used**, because
the point count per segment never reaches `indexing_threshold`. Nothing in the system reports a
problem: the collection is `green`, `optimizer_status: ok`, queries return correct results.

**Recommendation — pick one explicitly, do not leave it implicit:**

* **(a) Preferred: make the shipped config say what it means.** Either set `indexing_threshold` to a
  value below the expected per-segment count (measured: `1000` builds the index at 8 segments × 1 250
  points), or set `default_segment_number: 1`, or delete/comment `hnsw_config` and record in the
  config that brute-force scanning is the intended regime at `max_entries: 10000`. All three make the
  deployment honest; the current state makes the config *look* tunable when it is inert.
* **(b) If HNSW is genuinely wanted**, note that it must be *verified after deployment* by reading
  `indexed_vectors_count` from `GET /collections/{name}` and asserting it is non-zero — because the
  knob that turns it on (`indexing_threshold` vs per-segment count) depends on the host's CPU count
  through `default_segment_number: 0`. On this host that heuristic produced 8 segments; on a machine
  with a different core count it would differ, so a config that works here may silently stop working
  elsewhere. **This is a cross-host portability hazard worth recording.**

---

## ③ Re-measured curves, and the corrections they force

### 3.1 Host load labelled, not assumed **[M]**

A fixed reference request (2 docs × 150 chars, 30 reps) was run before and after the sweep:

| | p50 | p95 | spread |
|---|---|---|---|
| before sweep | 5.108 | 5.337 | 0.398 |
| after sweep | 6.037 | 7.396 | **1.917** |

**The host started quiet and did not stay quiet.** The longer-length rows were measured last, so they
are the most exposed; the honest reading is that these numbers may be **mildly inflated** and are an
upper bound. This is reported rather than smoothed over.

### 3.2 The cache trap, caught in my own stage-3 work

My first stage-3 attempt at this curve sent **the same document 60 times per length**. That produced
1-doc 600-char p50 = 9.33 ms against stage 2's 29.83 ms — a gap too large to be load alone. The cause
is llama-server's prompt cache: **the same methodological trap stage 1 had already documented.** The
run was redone with varying content and a repeated-content control, so the cache effect is measured
rather than assumed:

| 1 doc | varying p50 | repeated p50 | **cache win** |
|---|---|---|---|
| 150 ch | 6.71 | 4.66 | 0.69× |
| 200 ch | 6.88 | 5.03 | 0.73× |
| 300 ch | 7.69 | 6.33 | 0.82× |
| 400 ch | 9.48 | 7.57 | 0.80× |
| 500 ch | 9.61 | 8.77 | 0.91× |
| 600 ch | 10.52 | 9.43 | 0.90× |

Repeating a body is **1.1–1.45× faster** — real but much smaller than the 3× discrepancy, which
confirms that **host load, not caching, was the dominant contaminant** in stage 2.

### 3.3 The corrected length → latency curve (varying content) **[M]**

**One candidate:**

| chars | prompt_tokens | p50 | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| 150 | 127 | 6.71 | — | 10.91 | 11.54 | 11.54 |
| 200 | 164 | 6.88 | — | 11.58 | 13.63 | 13.63 |
| 300 | 238 | 7.69 | — | 10.86 | 28.21 | 28.21 |
| 400 | 313 | 9.48 | — | 12.85 | 14.45 | 14.45 |
| 500 | 385 | 9.61 | — | 11.16 | 13.31 | 13.31 |
| 600 | 458 | 10.52 | — | 11.65 | 34.73 | 34.73 |

**Two candidates (k=2, the configured value):**

| chars each | prompt_tokens | p50 | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| 150 | 256 | 7.97 | 9.64 | 11.26 | 12.10 | 12.10 |
| 190 | 315 | 9.01 | 10.79 | 11.65 | 11.92 | 11.92 |
| 300 | 477 | 10.57 | 11.24 | 12.12 | 13.02 | 13.02 |
| 450 | 701 | 17.15 | 17.94 | 18.05 | 20.59 | 20.59 |
| **600** | **927** | **19.92** | **21.70** | **23.03** | **26.17** | 26.17 |

**Correction to stage 2, stated plainly.** Stage 2 §2.5 claimed *"a single 400–650-char candidate
costs p50 24–30 ms and p95 32–36 ms — by itself already above the 25 ms rerank timeout."*
**That is refuted.** The cache-busted, quieter measurement is:

| 1 doc | stage 2 p50 | stage 3 p50 | stage 2 p95 | stage 3 p95 | inflation |
|---|---|---|---|---|---|
| 200 ch | 9.73 | **6.88** | 31.14 | **11.58** | 2.7× at p95 |
| 400 ch | 28.99 | **9.48** | 35.46 | **12.85** | 2.8× at p95 |
| 600 ch | 29.83 | **10.52** | 34.49 | **11.65** | 3.0× at p95 |

**One long candidate fits the 25 ms stage timeout comfortably.** The stage-2 sentence and the
"the cap matters for latency too" argument built on it are **withdrawn**. The cap is still required —
for the deterministic HTTP 500 above 512 tokens (§1.5) — but not because long candidates are slow.

**What survives, and gets stronger:** the *k=2* case with **full-length** candidates is genuinely
expensive — 2 × 600 chars (927 prompt tokens) gives **p95 23.03 / p99 26.17 ms**, against
p95 11.26 ms at 2 × 150 chars. So **candidate length matters a lot at k=2 even though it barely
matters at k=1**, and the worst realistic case (two full-length cached answers) sits right at the
25 ms stage timeout.

### 3.4 Effect on the budget **[D]**

Using the **worst realistic candidate length** (two 600-char cached answers), which is the right line
for a cache that stores LLM answers:

| line | p95 | p99 | source |
|---|---|---|---|
| stage 1 local exact-prefix | 2.000 | 2.000 | **[A]** configured bound `local_budget_us: 2000` |
| embedding (9102) | 11.79 | 13.09 | **[M]** stage 1, varying |
| Qdrant search (n=10 000, limit 20) | 4.277 | 4.667 | **[M]** stage 2 |
| **rerank k=2, 600-char candidates** | **23.03** | **26.17** | **[M]** stage 3 |
| **total** | **41.10** | **45.93** | **[D]** |

* **p95 = 41.10 ms → fits 45 ms with +3.90 ms slack.**
* **p99 = 45.93 ms → still exceeds 45 ms, by 0.93 ms.**

**The stage-2 recommendation is unchanged: raise `query_budget_ms` to 48 ms.** What changed is the
basis — it now rests on a cache-busted measurement of the worst realistic candidate length instead of
a load-inflated measurement of short candidates. It is worth noting that stage 1's contaminated
2 × 150-char p95 of 23.97 ms happens to land within 1 ms of the clean worst-case 23.03 ms, so the
*budget conclusion* was accidentally right even though the *measurement* was wrong.

---

## ④ The fingerprint normalisation is itself tested — and every name-based rule fails

### 4.1 The servers' self-report **[M]**

| | 9102 embedding | 9103 rerank |
|---|---|---|
| `model_path` / `v1/models[0].id` | `<ABS>\...\bge-small-zh-v1.5-f16.gguf` | `<ABS>\...\bge-reranker-base-q4_k_m.gguf` |
| basename | `bge-small-zh-v1.5-f16.gguf` | `bge-reranker-base-q4_k_m.gguf` |
| `meta.n_embd` | **512** | **768** |
| `meta.n_params` / `size` | 23 691 264 / 47 439 872 | 278 042 881 / 212 236 624 |
| `meta.ftype` / `n_vocab` | F16 / 21 128 | `Q4_K - Medium` / 250 002 |
| `model_ftype` / `build_info` | F16 / b11201-2145525a4 | `Q4_K - Medium` / b11201-2145525a4 |
| capability probe | `POST /v1/rerank` → **501** ✓ | `POST /v1/embeddings` → **200** ✓ |

### 4.2 Truth table — 10 cases, 4 rules **[M]**

| config name | server | required | R1 strict | R2 basename | R3 substring | R4 token-subset |
|---|---|---|---|---|---|---|
| `BAAI/bge-small-zh-v1.5` | embed | ACCEPT | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| `BAAI/bge-reranker-base` | rerank | ACCEPT | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| `bge-small-zh-v1.5-f16` | embed | ACCEPT | FAIL | FAIL | ok | ok |
| `bge-reranker-base-q4_k_m` | rerank | ACCEPT | FAIL | FAIL | ok | ok |
| `bge` | embed | ACCEPT | FAIL | FAIL | ok | ok |
| `BAAI/bge-large-zh-v1.5` | embed | REJECT | ok | ok | ok | ok |
| `text-embedding-3-large` | embed | REJECT | ok | ok | ok | ok |
| `cross-encoder/ms-marco-MiniLM-L-12-v2` | rerank | REJECT | ok | ok | ok | ok |
| `BAAI/bge-reranker-base` | embed | REJECT | ok | ok | ok | ok |
| `BAAI/bge-small-zh-v1.5` | rerank | REJECT | ok | ok | ok | ok |

| rule | score | verdict |
|---|---|---|
| R1 strict equality | 5/10 | **UNUSABLE** |
| R2 basename equality | 5/10 | **UNUSABLE** |
| R3 config-name substring of basename | 8/10 | **UNUSABLE** |
| R4 token-subset | 8/10 | **UNUSABLE** |

**Every name-based rule fails on the two names the repository actually ships**, and for the same
reason: the HuggingFace **org prefix `BAAI/`** never appears in the server's filesystem path, so
`BAAI/bge-small-zh-v1.5` is neither equal to, a superstring of, nor a token-subset of
`bge-small-zh-v1.5-f16.gguf`. A strict-equality startup check would therefore **fail on a correctly
configured system** — a verifier that reports a false failure, the same defect family as a criterion
taken from a coarse dichotomy of the implementation under test.

### 4.3 The rule that does work, and the mapping rule to write down

**R5 structural fingerprint: assert `meta.n_embd` equals the dimension the config expects, AND the
capability probe returns the expected kind.** **[M]**
It accepts both real servers (512 / 768) and rejects a wrong expected dimension (asked for 768 on the
512 server → False). It does not consult names at all, so the `BAAI/` problem cannot arise.

**Mapping rule for "config name vs server name" (to be written into the interface doc):**

1. The config's model identifiers are **labels for humans and for the upstream API**, not identities.
   llama-server ignores the request `model` field entirely (stage 2), so these names are never
   validated by the server and must never be used as an identity check.
2. Identity is established **only** from the server's self-report: `GET /props` (`model_path`,
   `model_ftype`, `build_info`) and `GET /v1/models` (`id` + `meta.n_embd`, `n_params`, `size`, `ftype`,
   `n_vocab`).
3. The assertion must be on **structure** — `meta.n_embd == <expected embedding dimension>` plus the
   capability probe — **not on the name string**. If a name check is wanted for diagnostics, compare
   the **basename suffix after stripping any `org/` prefix and the quantisation suffix**, and treat a
   mismatch as a **warning, never as a fatal error**.
4. Whatever normalisation is chosen **must itself be tested against a positive/negative truth table**
   like §4.2, because a normaliser that always passes is worse than no check at all.

### 4.4 Startup assertion test case for the cross-wiring **[M]**

`POST 9103 /v1/embeddings` (the rerank server asked for embeddings), 60 calls, **all HTTP 200**:

| property | value |
|---|---|
| dimensions | **768** (every call) |
| exact zeros | **764** |
| **JSON `null` elements** | **4** (every call) |
| finite non-zero values | **0** |
| L2 norm of the finite part | **0.0** |

**Correction to stage 2.** Stage 2 reported this as *"all-zero 768-dim vector (0/768 non-zero, L2 norm
0.0)"*. The precise description is **764 zeros plus 4 JSON `null`s, with no finite non-zero value** —
the array is not all zeros, and the null count varied between observations (3 seen once, 4 here).
Whether "non-zero" is true depends entirely on how the checker treats `None`, which is why stage 2's
proposed assertion B is unreliable.

| candidate assertion | catches the mis-wiring |
|---|---|
| **A — `len(embedding) == 512`** | **60/60 ✓** |
| B — count of exact zeros equals the dimension | **0/60 ✗** (the 4 nulls are not zeros) |
| C — L2 norm < 1e-6 | 60/60 ✓ |
| D — any `null` present | 60/60 ✓ |

**Recommended startup assertion, in order:**

1. **`len(embedding) == configured_embedding_dim`** — catches the cross-wiring (768 ≠ 512) and a
   genuinely swapped embedding model (a 1024-dim model would return 1024). **This is the assertion to
   ship.**
2. `meta.n_embd == configured_embedding_dim` from `/v1/models` (§4.3).
3. capability probe: `POST /v1/rerank` on the embedding endpoint must return **501**.
4. *Optional, diagnostics only:* L2 norm > 0, and absence of `null`. Both caught 100% here, but they
   describe a malformed payload rather than the mis-wiring, so they are secondary signals.

**Portability note for a Go client:** `encoding/json` leaves a `float32` untouched when it meets
`null`, so the 4 nulls decode silently to `0.0` — a Go gateway sees a zero vector and **no error**.
A strict decoder configured to reject nulls would surface a decode error instead, which is also
acceptable but is a different failure mode; either way assertion 1 is what actually detects the fault.

---

## ⑤ Corrections issued in stage 3

| # | stage-2 statement | stage-3 correction |
|---|---|---|
| 1 | "9101's stderr log was truncated and rewritten" | **Wrong.** Log CreationTime is 04:10:53 — the same file, never recreated. Only the PID file was rewritten at 06:48:40. |
| 2 | "a single 400–650-char candidate costs p50 24–30 / p95 32–36 ms — by itself above the 25 ms timeout" | **Refuted.** Cache-busted: p50 9.48–10.52 / p95 11.65–12.85 ms. Stage 2's curve was inflated ~3× by external load. |
| 3 | HNSW recall = 0.0000 | **Withdrawn** — an artefact of isotropic synthetic vectors. On real-embedding geometry both regimes score 20/20. |
| 4 | `9103 /v1/embeddings` returns "all-zero... 0/768 non-zero, L2 0.0" | **Imprecise.** It is 764 exact zeros + **4 JSON nulls**, no finite non-zero value. Assertion B (all-zero) catches 0/60 as a result; assertion A (dimension) catches 60/60. |
| 5 | §3.2 "chat load does not degrade the reranker" | **Downgraded to not verified** — its chat window straddles the 06:48:40 restart, and 9101 is now a different model at ~1.0 tok/s under load, so it could not be re-measured comparably (§6). |
| 6 | — (stage-3 self-corrections) | First stage-3 truncation attempt passed nested lists (HTTP 400 on every query) **and** used 282–403-char documents so the N≥350 rows were no-ops; a later attempt used 607–838-char documents that individually exceeded 512 tokens; a first length→latency run was cache-warm. All three are recorded in §1, §1.5 and §3.2 rather than quietly fixed. |

---

## ⑥ What was NOT measured

| item | status |
|---|---|
| **§3.2 chat-vs-rerank interference, re-verified** | **Not re-measured.** Its original window straddled the 9101 restart; 9101 is now `qwen2.5-0.5b-q4km` at ~1.0 tok/s under third-party load, so a re-run would not be comparable. **Treat "concurrent chat does not degrade the L3 reranker" as unverified.** |
| **≥10 in-band narrow-margin pairs** | **Not achieved — 4 obtained.** Stated in §1.1 with the reason; pairs were not manufactured to reach the count. |
| **The margin at which rank order flips** | **Not measured.** Only the *distribution* of flips over N is measured; a margin sweep (fix N, vary the pair's separation) was not done. |
| **Truncation safety for the 0.35 noise floor under load** | **Not measured.** This run's noise bands were all 0.0000, so it tests truncation *on a quiet host*. Under concurrent rerank traffic (stage 2's 0.35 band) the margin could shift by more than some of the observed flips. **This is the main residual uncertainty in §1.4.** |
| **Qdrant HNSW recall at n = 10 000** | **Not measured** — the realistic-geometry recall test was run at n = 4 000. |
| **Qdrant latency between 20 000 points and a segment crossing the threshold** | Not measured; no extrapolation offered. |
| **Stage-1 rerank figures re-measured cache-busted** | **Not measured.** Stage 1's varying-content series now looks load-inflated (~2× at k=2: p50 15.64 vs 7.97 here at 150 chars). The *budget* survives because the worst-case-length line agrees (§3.4), but **stage 1's absolute rerank numbers should be treated as upper bounds.** |
| Stage 1 (local exact-prefix hop); joint end-to-end distribution; k=2→1 recall cost; embedding at c=2–6; true cold-process start; Go-client behaviour | **Still not measured**, unchanged from stages 1–2. |

---

## ⑦ Config proposal — stage 3 amendment

| key | stage 1/2 | **stage 3** | basis |
|---|---|---|---|
| `l3.query_budget_ms` | 45 → 48 | **48** (confirmed) | **[D]** worst-case-length ledger: p95 41.10 (+3.90), p99 45.93 (needs ≥46). Stage 3 re-derived it from a cache-busted curve. |
| `l3.rerank_candidates` | 2 | **2** | k=2 fits; k=4 does not (stage 1). |
| `l3.embedding.timeout_ms` | 15 | **15** | measured max 13.98, frac>15 ms = 0.000. |
| `l3.vector_store.timeout_ms` | — → 8 | **8** | qdrant p99 4.667 / max 5.718 (c=1); covers c≤2 (p99 7.904). |
| `l3.reranker.timeout_ms` | 25 → 27 | **27** | must exceed the *worst realistic case* p99 = **26.17 ms** (k=2 × 600-char candidates, stage 3). 27 covers it with 0.83 ms — thin, and see the note below. |
| `l3.max_concurrent_queries` | 16 → 4 → 2 | **2** | reranker p50 10.25 → 27.57 ms at c=2. |
| `l3.acquire_timeout_ms` | 2 | **2** | unchanged. |
| `l3.stage1.local_budget_us` | 2000 | **2000** | the 2 ms ledger line; **[A]** configured, not measured. |
| `l3.rerank_max_candidate_chars` | — → 600 | **600** (confirmed) | **[M]** 0/10 flips at N=600; minimum max_ok across 7 texts = 655 chars. |
| **NEW: `l3.rerank_min_candidate_chars`** | — | **600** | **[M]** flips occur at N ≤ 450; the pre-flight rule is a **floor** — never send a candidate truncated below 600; if it cannot fit the token budget without going below ~500, **skip stage 2**. |
| **NEW: admission response to the "unchanged margin"** | — | **no cap lowering** | **[M]** lowering the cap moves toward the flipping region. |
| `l3.score.margin` guard band | — | **≥ 0.35** | stage 2 noise band; still needs a margin sweep to fix the exact value. |

**Note on `reranker.timeout_ms: 27`.** The worst realistic case (two 600-char candidates) has
p99 = 26.17 ms, leaving only 0.83 ms of headroom, and the stage-3 run was **not fully quiet** at the
end (§3.1), so 26.17 is more likely an upper bound than an under-estimate. If the acceptance host is
busier than this one, 27 ms will fire. **Options, in order of preference:** (a) keep 27 ms and treat a
fire as a genuine signal to lower the *length* used for reranking (e.g. rerank only the first 400
chars of each candidate while still storing the full answer) — note §3.3 shows 2 × 450 chars costs
p95 18.05 ms, comfortably inside 27; or (b) raise the rerank timeout to 30 ms and the overall budget
to 50 ms, which **equals the gate exactly** and is therefore not recommended.

**Timeout-sum check:** 15 + 8 + 27 = **50 ms** against a 48 ms deadline plus the 2 ms stage-1 bound.
The deliberate abandonment of the "stage timeouts sum within the deadline" convention (approved in
stage 2) is retained: the deadline is the binding constraint, and the per-stage timeouts exist to
bound a single hung dependency and to attribute failure. **This is a conscious change of shape, not
an oversight.**

---

## ⑧ Reproduction

```powershell
# Qdrant was started for these measurements (6333) and stopped again afterwards.
& "<WORKSPACE>\tools\l3\qdrant\qdrant.exe"          # from workdir <WORKSPACE>\tools\l3\qdrant

cd <WORKSPACE>\tools\l3\_real
python l3b3_margin_final.py     # item 1: narrow-margin truncation sweep + char boundary
python l3b3_corpus_long.py      # corpus length self-check
python l3b3_hnsw.py             # item 2: HNSW dead at production scale, 4 single-variable cases
python l3b3_hnsw_recall.py      # item 2b: recall on real-embedding geometry (retracts the 0.0000)
python l3b3_length_latency2.py  # item 3: cache-busted length -> latency + repeated control
python l3b3_fingerprint.py      # item 4: normalisation truth table + startup assertion
python l3b3_zerovec.py          # zero/null-vector characterisation over 60 calls
```

Superseded attempts kept on purpose (see §5 item 6): `l3b3_narrow_margin.py` (HTTP 400 always),
`l3b3_margin_v2.py` (documents too long to rerank), `l3b3_length_latency.py` (cache-warm).

Raw data: `l3b3_margin_final.json`, `l3b3_hnsw.json`, `l3b3_hnsw_recall.json`,
`l3b3_length_latency2.json`, `l3b3_length_latency.json`, `l3b3_fingerprint.json`, `l3b3_zerovec.json`,
`l3b3_margin_v2.json`, `l3b3_narrow_margin.json`.

---

## ⑨ State left behind

* **Qdrant stopped again** — ports 6333/6334 not listening, restoring the documented baseline.
* **All stage-3 test collections deleted** (`l3b3-a_prod_default`, `l3b3-b_seg1`, `l3b3-c_thr1000`,
  `l3b3-d_thr100`, `l3b3r-brute`, `l3b3r-hnsw`). Only `routecache-l3-dev` remains, **266 points,
  status green, 512/Cosine** — read and searched but never modified.
* **9102 (PID 135592) and 9103 (PID 136880) were never started or stopped**; both still running from
  04:10:53. Only HTTP requests were sent to them.
* **9101 was not touched by me**, but it is now PID 138964 running `qwen2.5-0.5b-q4km.gguf` at
  ~1.0 tok/s under third-party load — see §0.1.
* Nothing under `<WORKSPACE>\ict-industry-education-innovation-develop` was modified.

