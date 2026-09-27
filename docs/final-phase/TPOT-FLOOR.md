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
# TPOT-FLOOR.md — pure decode TPOT floor as a function of backend concurrency

> Measured on this machine, 2026-09-27 (local clock). All figures are **measured** unless
> explicitly labelled *derived* or *assumed*. Scratch llama.cpp instance on port **9201**.
> 9001/9002/9101/9102/9103 were never started, stopped or reconfigured — see §11.
> Raw data, harness and per-config logs: `<WORKSPACE>\tools\l3\_real\tpotfloor\`.
>
> **Note on this path.** A previous report already existed at this filename — an analysis of an
> *in-flight snapshot* of this same sweep, taken at 11:57 before `-np 1` repeats r2/r3 and
> `-np 8` had been measured. I preserved it verbatim as
> `TPOT-FLOOR.prev-snapshot-1157.md` (SHA256 `61B45747…1C12`, byte-identical) rather than
> overwrite it. §14 states exactly what the completed data changes about its conclusion.

---

## 0. Headline answers

| # | Question | Answer |
|---|---|---|
| 1 | Minimum pure decode TPOT P99 observable | **9.469 ms at `-np 1`** (frozen-trace replay, n=140, cache warm). Best *sustained* whole-run p50 at that setting: **7.73 ms**. Under the cache-busted closed-loop protocol the minimum was **14.693 ms at `-np 2`**. |
| 2 | Is ≤11.59 ms reachable? | **Yes — but only at `-np 1`, and not reproducibly.** 1 of 3 np1 runs reached it (9.469 ms, **0/140** requests over target). The same `-np 1` config gave **13.759** and **14.549** ms on the other two. At `-np 4` (baseline) and `-np 8` it was **never** reached. |
| 3 | TTFT P99 cost of dropping `-np` | **Severe, monotone the other way.** np1 TTFT P99 = **223,916 – 337,941 ms** vs baseline **69,679 ms** → **3.2×–4.9× worse**. The np1 TPOT gain is bought almost entirely with TTFT. |
| 4 | If unreachable, the floor and its cause | Premise does not hold: it *is* reachable at np1, ~1 run in 3. The **reliably** achievable P99 is **≈14.9–15.5 ms at `-np 4`** (4/4 runs, 91–98 % of requests over target). §9 states the capacity boundary and names its cause. |

**The single most important caveat:** with n=140 the P99 is numerically the ~2nd-largest
observation. It is not a stable statistic. Back-to-back *identical* runs at `-np 2` produced
**11.560 ms** and **14.851 ms** (28 % apart) — a spread *larger than the 20 % effect the target
asks for*. Any decision hinging on one P99 run at this sample size is not reproducible.

---

## 1. The quantity measured (exact definition)

```
pure decode TPOT (one request) = decode_ms / max(completion_tokens - 1, 1)
decode_ms                      = 1000 * (t_last - t_first)
    t_first = client timestamp of the first SSE chunk carrying content
    t_last  = client timestamp of the last  SSE chunk carrying content
```

This **excludes** queueing, connection setup, prefill and TTFT, and is **not**
`total_request_time / tokens`. It is the same estimator the 14.48 ms baseline used
(`qa_replay.py::analyze()` lines 179–180, `qa_harness.py::pure_tpot_ms`), so the numbers are
directly comparable.

**Verified not to be a client-side artifact:** for every run the client-observed TPOT and the
engine's own `timings.predicted_ms/(predicted_n-1)` agree to within **0.03 ms**. The
differences reported below are real engine latency, not Python/SSE/loopback jitter.

**Aggregate throughput accounting (verified here, because the engine counter is easy to
misread).** `Δtokens_predicted / Δtokens_predicted_seconds_total` is **not** aggregate
throughput: llama.cpp accumulates the *per-slot* step wall time, so that ratio is `1/T`, where
`T` is the per-token step latency, and aggregate = `n_busy_slots_per_decode / T`. I checked
this on my own data — `Δtokens_predicted_seconds / wall_s` tracks `n_busy_slots_per_decode`
(e.g. np4 r1: **3.860 vs 3.933**; np8: **7.617 vs 7.718**). Every throughput number in this
report is therefore the wall-clock aggregate (`agg_tok_s_wall`), which reconciles with
`n_busy/T` and with the baseline's 293.5 tok/s.

---

## 2. The baseline and the target (pinned — two different numbers circulate)

The reference is `qa-40-q3b-np4-c32768.json`, restricted to its **140 non-warmup records**.
That restriction is what yields the report's 14.48 ms: the file's own `stats` block covers all
180 records (including the 40 warmup records fired simultaneously at t=0) and yields
**19.065 ms**. I verified the restriction reproduces `14.482921255869917` exactly.

| Baseline reference (`-np 4`, `-c 32768`, per-slot 8192, n=140) | value |
|---|---|
| pure TPOT p50 / p95 / **p99** / max | 12.887 / 14.059 / **14.483** / 14.935 ms |
| TTFT p50 / p95 / p99 | 42,171 / 67,448 / 69,679 ms |
| aggregate decode tokens/s | 293.5 |
| `n_busy_slots_per_decode` | 3.942 |
| requests above 11.5863 ms | **140/140 = 100.0 %** |
| requests above 14.483 ms | 2/140 (the P99 *is* the 2nd-largest value) |
| `finish_reason` | stop 68, length 72; `ct > max_tokens` = 0 |

**Target = 14.482921 × 0.80 = 11.5863 ms.**

Two consequences that frame everything else:

1. **Every baseline request exceeds the target.** The threshold sits *below the baseline's
   entire per-request distribution* (baseline p50 = 12.887 > 11.586). Meeting it requires
   >1.4 %-of-requests headroom below a value no baseline request ever reached — a strictly
   harder requirement than "20 % off the P99".
2. For a P99 ≤ target over 140 samples, **at most 1 request may exceed 11.5863 ms**. I
   therefore report *exceedance counts* alongside P99; they are far more robust.

---

## 3. Setup: my own scratch instance, and why `-c` scales with `-np`

I did **not** touch the live services. I ran my own instance from the same CUDA build and the
**same model file**, on unused port 9201:

```
<WORKSPACE>\tools\l3\_real\llamacpp-cuda\llama-server.exe
  -m <MODELS>\qwen2.5-1.5b-q4km.gguf
  -c <8192*np> -np <np> -ngl 99 -b 2048 -ub 512 -fa auto -t 14 -tb 28
  --host 127.0.0.1 --port 9201 --metrics --slots --props --no-webui
```

Everything except `-np` and `-c` is byte-identical to the live 9101 command line
(`srv9101-FINAL.cmd.txt`). Launcher `start-scratch.ps1`; switcher `switch-config.ps1`.
Model load verified in each startup log: `n_slots = <np>, n_ctx_slot = 8192`.

**Why `-c = 8192 × np` (deviation from "same `-c`", stated explicitly).** llama-server divides
`--ctx-size` across slots (`n_ctx_slot = c / np`; confirmed in every startup log and in
`/props`). With a literal constant `-c 8192`, `-np 4` gives each slot only **2048** tokens.
Measured, the trace needs **1887–1914 prompt tokens** per request plus up to **1024**
`max_tokens` = **2934 worst-case slot occupancy**. A 2048-token slot would clip every request —
exactly the silent-truncation failure the brief warns about, and one `REAL-ENGINE.md` already
recorded for that geometry. So "same `-c`" and "no request is context-clipped" are mutually
exclusive across different `-np`; I held the **request-visible per-slot context constant at
8192** instead. `-np 4 → -c 32768` reproduces the live baseline's geometry exactly.

| `-np` | `-c` | per-slot ctx | `/props` `total_slots` | `/props` `n_ctx` | model load |
|---|---|---|---|---|---|
| 1 | 8192 | 8192 | 1 | 8192 | ok |
| 2 | 16384 | 8192 | 2 | 8192 | ok |
| 4 | 32768 | 8192 | 4 | 8192 | ok (baseline geometry) |
| 8 | 65536 | 8192 | 8 | 8192 | ok |

**Trace integrity.** `<WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl`, SHA256
`55F3D81098C598F635C4E8EBBB8F6F23FB9C9D2FAA102258B1EEBE35AE788B48` — re-hashed at the start of
the run (`prep_tokens.py`, `MATCH = True`). **Not modified.**

**Trace facts I measured** (not assumed): 2680 records, 4 distinct system prompts, 40 warmup.
Exact prompt length via the scratch server's own `/apply-template` + `/tokenize`: **min 1887,
p50 1898, max 1914 tokens**, essentially identical across all four length tiers — i.e. the tiers
differ only in `max_tokens` (96 / 192 / 384 / 1024), not in prompt length. Worst-case slot
occupancy = **2934** (prompt 1910 + 1024).

---

## 4. The two protocols (and the cache-busting evidence)

**Protocol B — the baseline's own method** (`sweep.py --protocol B`). Exact frozen-trace
replay: same file, same order, the 40-record warmup prefix + first 140 measured records, same
`at_ms` schedule rebased to 0, arrival rate **4.002 req/s**, unbounded 256-worker pool,
**default prompt cache**. This is the protocol under which 14.483 ms and the 11.5863 ms target
were defined. `n=140` measured requests, matching the baseline.

**Protocol A — closed loop at concurrency = `-np`, cache-busted** (`--protocol A`). Exactly
`-np` worker threads, each sending one request and waiting for completion, so up to `-np`
requests are in flight at all times and the decode batch is genuinely up to `-np` wide.
120 measured requests (+8 uncounted warmup). Cache-busted **two ways**: `cache_prompt: false`
on every request **and** a unique nonce appended to every user text, so no two bodies are
identical.

**Cache-busting verified, not asserted** (Protocol A, `-np 1`, n=120): `cache_n = 0` for
**120/120** measured requests; `prompt_n` = 1919–1938 (mean **1928.3** — the full prompt
prefilled every time); `Σprompt_n` = **246,838** vs 128 × 1928 = 246,784 expected if every
prefill were cold; engine `prompt_tokens_cached_total` delta = **3,753 / 250,591 = 1.5 %**, all
of it inside the 8 uncounted warmup requests. Effectively **zero** cache reuse in the measured
set.

**Cache regime matched for Protocol B:** `cache_n` mean **1865.6**, `prompt_n` mean **32** in my
runs, vs **1865.7 / 31.9** in the baseline — same cache-hit regime, so the comparison to
14.483 ms is like-for-like.

---

## 5. Main results

### 5a. Protocol B — baseline method, n=140, cache warm (the target's own conditions)

| `-np` | run | TPOT p50 | p95 | **p99** | max | TTFT p50 | TTFT p95 | TTFT p99 | agg tok/s | over target | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | **baseline ref** (external) | 12.887 | 14.059 | **14.483** | 14.935 | 42,171 | 67,448 | 69,679 | 293.5 | 140/140 = 100 % | FAIL |
| 4 | r1 | 12.411 | 14.314 | **15.067** | 15.330 | 39,179 | 61,268 | 62,982 | 307.1 | 127/140 = 90.7 % | FAIL |
| 4 | r2 | 12.401 | 14.753 | **15.508** | 15.825 | 34,819 | 59,238 | 60,789 | 303.0 | 129/140 = 92.1 % | FAIL |
| 4 | r3 | 12.669 | 14.066 | **14.907** | 15.591 | 40,927 | 65,283 | 67,814 | 302.1 | 137/140 = 97.9 % | FAIL |
| 4 | r4 ⚠ contended | 12.960 | 20.986 | **24.711** | 26.747 | 41,156 | 67,893 | 70,060 | 281.2 | 135/140 = 96.4 % | FAIL |
| 2 | r1 | 10.286 | 13.976 | **14.851** | 15.225 | 76,492 | 128,555 | 132,006 | 180.2 | 60/140 = 42.9 % | FAIL |
| 2 | r2 | 9.205 | 10.841 | **11.560** | 12.851 | 72,911 | 115,607 | 118,189 | 206.0 | 2/140 = 1.4 % | PASS (marginal) |
| 1 | r1 | 11.260 | 14.168 | **14.549** | 16.414 | 217,751 | — | 337,941 | 90.2 | 40/140 = 28.6 % | FAIL |
| 1 | r2 | 7.859 | 8.590 | **13.759** | 15.060 | 138,154 | 225,029 | 232,123 | 122.0 | 3/140 = 2.1 % | FAIL (marginal) |
| 1 | r3 | 7.729 | 8.816 | **9.469** | 10.616 | 127,680 | 216,486 | 223,916 | 127.6 | 0/140 = 0.0 % | **PASS** |
| 8 | — | 23.359 | 26.309 | **27.790** | 30.409 | 30,720 | 51,110 | 52,770 | 328.6 | 140/140 = 100 % | FAIL |

Each row is reproducible: `python sweep.py --protocol B --np <np> --port 9201 --limit 140
--out res-<label>.json` against the matching scratch instance (§3); `n_err = 0` everywhere.

**Reading.** `-np 4` is a *robust* failure: 90.7 / 92.1 / 97.9 % of requests exceed the target
in 4 independent runs, and the external np4 baseline was 100 %. `-np 8` is far worse again.
The only place the target is met is `-np 1`, in 1 of 3 runs.

### 5b. Protocol A — closed loop at concurrency `-np`, cache-busted, n=120

| `-np` | TPOT p50 | p95 | **p99** | max | TTFT p50 | TTFT p99 | agg tok/s | `n_busy_slots_per_decode` | over target |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 11.774 | 14.329 | **18.287** | 20.469 | 481.3 | 1,451.8 | 69.3 | 1.000 | 66/120 = 55.0 % |
| 2 | 9.847 | 13.110 | **14.693** | 15.690 | 320.3 | 472.5 | 168.8 | 1.966 | 20/120 = 16.7 % |
| 4 | 15.121 | 17.949 | **19.491** | 21.172 | 331.6 | 628.5 | 231.7 | 3.892 | 112/120 = 93.3 % |
| 8 | 27.547 | 32.018 | **34.819** | 37.718 | 355.0 | 624.2 | 261.0 | 7.667 | 120/120 = 100 % |

Protocol A's TTFT is small (320–630 ms) because the closed loop keeps the queue shallow — it is
**not** comparable to the baseline's TTFT and must not be read as a TTFT improvement.

**The two protocols disagree on which `-np` is best**, and this matters:

* Protocol A (full ~1928-token prefill per request, cold cache): **np2 < np1 < np4 < np8** —
  minimum, and non-monotonic, at `-np 2`.
* Protocol B (warm cache, ~32-token prefill): **np1 < np2 < np4 < np8** — minimum at `-np 1`.

So the hypothesis in the brief ("narrowing the decode batch below 4 lowers per-token latency")
is **directionally correct down to `-np 2` and unsupported below it**: per-token latency falls
from np4 to np2, but np2 → np1 helps only when prefill is cheap and *hurts* when every request
pays a full 1928-token prefill. I did not isolate the mechanism for that inversion and I will
not guess at it here — it is labelled **not measured** in §12.

### 5c. Batch-width evidence

`n_busy_slots_per_decode` from `/metrics` and `total_slots` from `/props`, read during each run:

| `-np` | `total_slots` | `n_ctx` per slot | `n_busy_slots_per_decode` (final) | sampled max | requests issued concurrently up to `-np`? |
|---|---|---|---|---|---|
| 1 | 1 | 8192 | 1.000 | 1.000 | **Yes** — Protocol A: 1 in flight, always |
| 2 | 2 | 8192 | 1.966 / 1.983 / 1.987 | 1.988 | **Yes** — Protocol A: up to 2 in flight |
| 4 | 4 | 8192 | 3.892 / 3.931 / 3.933 | 3.977 | **Yes** — Protocol A: up to 4 in flight |
| 8 | 8 | 8192 | 7.667 / 7.718 | 7.958 | **Yes** — Protocol A: up to 8 in flight |

For Protocol B the requests are **paced at the trace's own 4.002 req/s through a 256-worker
pool, i.e. issued open-loop, not "concurrently up to `-np`"** — but the offered load exceeds
capacity at every `-np` tested, so all slots are continuously busy and the observed batch width
still reaches the full `-np` (`n_busy` = 1.00 / 1.98 / 3.93 / 7.72). The baseline's own batch
width was **3.942**. So the sweep genuinely moved decode batch width.

**Fast-regime vs whole-run.** Every run shows a load-dependent regime — a fast phase and a slow
phase — at *fixed* `-np`. Taking the fastest completion-time decile as the sustained level
(`phase.py`):

| `-np` | fastest-decile p50 (Protocol B) | whole-run p50 range | whole-run p99 range | best p99 seen |
|---|---|---|---|---|
| 1 | **6.49 ms** | 7.73 – 11.26 | 9.47 – 14.55 | **9.469** |
| 2 | 8.55 ms | 9.21 – 10.29 | 11.56 – 14.85 | 11.560 |
| 4 | 11.90 ms | 12.40 – 12.96 | 14.91 – 24.71 | 14.907 |
| 8 | 21.13 ms | 23.36 | 27.79 | 27.790 |

The machine *can* decode this model at **~6.5–7.9 ms/token at `-np 1`**, but under the trace's
offered load the whole-run P99 is set by a slow phase costing **+3.5 ms/token at np1**, present
at every `-np`. That slow phase, not batch width, is what pins P99 near 14–15 ms.

---

## 6. TTFT trade (question 3), quantified

Protocol B, `n=140`, comparable to the baseline's TTFT:

| `-np` | TTFT p50 (ms) | vs baseline p50 | TTFT p99 (ms) | vs baseline p99 | TPOT p99 (best run) | vs baseline |
|---|---|---|---|---|---|---|
| 4 baseline | 42,171 | — | 69,679 | — | 14.483 | — |
| 4 (mine r1–r3) | 34,819 – 40,927 | 0.83–0.97× | 60,789 – 67,814 | 0.87–0.97× | 14.907 | 1.03× (worse) |
| 2 | 72,911 – 76,492 | 1.73–1.81× | 118,189 – 132,006 | 1.70–1.89× | 11.560 | 0.80× |
| 1 | 127,680 – 217,751 | **3.03–5.16×** | 223,916 – 337,941 | **3.21–4.85×** | 9.469 | 0.65× |
| 8 | 30,720 | 0.73× | 52,770 | 0.76× (better) | 27.790 | 1.92× (much worse) |

**Plainly: yes, the TPOT gain is bought with TTFT.** Going from the baseline `-np 4` to `-np 1`
multiplies TTFT P99 by **3.2×–4.9×** (69.7 s → 224–338 s) to buy a TPOT P99 reduction that
materialises in only one of three runs. There is a single monotone trade along the `-np` axis:
TTFT improves as `-np` rises; TPOT degrades as `-np` rises. `-np 8` is the mirror image of
`-np 1` — the only setting that improves TTFT P99 (52.8 s, −24 % vs baseline) and by far the
worst for TPOT (27.79 ms, +92 %).

**Therefore `-np` alone cannot satisfy both targets.** The two targets pull in opposite
directions along this one lever. The best compromise on this axis is `-np 2` (TTFT P99
~1.7–1.9× worse, TPOT P99 ~0.80–1.03×), and `-np 2` still failed the TPOT target in one of its
two runs.

Throughput cost, for completeness (aggregate, §1 accounting): 293.5 → 90.2–127.6 (np1) and
180.2–206.0 (np2) tok/s, i.e. **−57 % to −69 %** at np1, while np8 *gains* throughput (328.6)
at 1.9× worse TPOT P99.

---

## 7. Truncation audit (per configuration)

For **every** request I recorded `completion_tokens`, `max_tokens`, `finish_reason`,
`timings.prompt_n`, `timings.cache_n`.

| check | result |
|---|---|
| `completion_tokens > max_tokens` (true overrun) | **0 requests — all 14 configurations, all 1,860 measured requests** |
| `completion_tokens >= max_tokens` (`finish_reason == "length"`) | 47.1 %–52.5 % per config — analysed below |
| `prompt_n + cache_n + completion_tokens` vs per-slot ctx | max observed **2,959** vs `n_ctx_slot = 8192` → **no context clipping; clip = 0** |
| `prompt_n` clipped below the true prompt | never — Protocol A `prompt_n` = 1919–1938 = the full tokenized prompt |

**On `finish_reason == "length"` — reported, not hidden, and shown not to bias the result.**
About half of all requests in *every* configuration (including the external np4 baseline) end
with `finish_reason: "length"`, because the frozen trace itself caps answers at 96/192/384/1024
tokens. That is the OpenAI contract's visible stop, not the silent-truncation failure mode; and
it is the same condition the 14.483 ms baseline measured under:

| per-tier `completion_tokens / max_tokens` (measured) | short | medium | long | xlong |
|---|---|---|---|---|
| mine, `-np 4` r1 | 1.00 | 0.94 | 0.68 | 0.25 |
| baseline (external) | 1.00 | 0.94 | 0.73 | 0.24 |

The ratios match the baseline tier-for-tier, so no configuration truncated *more* than the
baseline did.

**Robustness check.** I split TPOT by `finish_reason`. If hitting the cap were shortening
decode windows and flattering TPOT, the `length` subset would look better than the `stop`
subset. It does not, in either direction:

| run | `stop` subset p50 / p99 | `length` subset p50 / p99 |
|---|---|---|
| np1 r3 | 7.67 / 9.34 | 7.78 / 9.74 |
| np1 r1 | 11.22 / 15.07 | 11.28 / 14.38 |
| np2 r1 | 10.64 / 14.44 | 9.94 / 15.05 |
| np4 r1 | 12.40 / 14.71 | 12.47 / 15.25 |
| np4 baseline | 12.883 / 14.208 | 12.934 / 14.631 |

So **none of the reported numbers are presented as clean-but-truncated**: truncation was
measured, is visible, matches the baseline, and does not explain the result. I additionally
verified per record that my Protocol B runs produced the **same `completion_tokens` per trace
record as the baseline run** (180/180 records identical in every run; `analyze.py` output), so
the decode windows themselves are unchanged.

---

## 8. VRAM and no OOM

Whole-card `memory.used` (8,188 MiB total) sampled at 1 Hz throughout every run:

| config | card usage right after model load | Δ vs idle (3,792 MiB) | lowest free seen during runs |
|---|---|---|---|
| `-np 1 -c 8192` | 5,080 MiB | +1,288 | 1,113 MiB |
| `-np 2 -c 16384` | 5,137 MiB | +1,345 | **68 MiB** (transient) |
| `-np 4 -c 32768` | 5,475 MiB | +1,683 | 2,391 MiB |
| `-np 8 -c 65536` | 6,525 MiB | +2,733 | 1,340 MiB |

**`-np 8` at `-c 65536` loaded and ran successfully — VRAM did allow it.** No OOM anywhere:
zero matches for `out of memory` / `failed to allocate` / `CUDA error` across all
`scratch-*.err.log` files, and `n_err = 0` for all 1,860 measured requests. The `-np 8`
attempt was the tightest allocation and it succeeded on the first try.

The 68 MiB transient is not my allocation: my `-np 2` server added only +1,345 MiB at load,
while whole-card usage wandered between ~4.9 GB and ~7.9 GB across runs. That ~2.5 GB swing is
**foreign VRAM traffic from other desktop processes**, not llama.cpp — see §10.

---

## 9. Is it a capacity boundary? What would it take?

It is **not** an absolute wall. The target **is physically attainable on this machine**: at
`-np 1` the third run produced a pure-decode TPOT P99 of **9.469 ms** with **0 of 140**
requests above 11.5863 ms — a 34.6 % reduction against the baseline, against a 20 %
requirement. I will not call it impossible.

What is true is narrower and more useful:

> **Measured capacity boundary.** Under the frozen trace's own offered load (4.002 req/s,
> ~1900-token prompts, ~200 output tokens), the **reliably** reproducible pure decode TPOT P99
> on this machine is **≈14.9–15.5 ms at `-np 4`**. Across `-np ∈ {1,2,4,8}` the whole-run P99
> spans **9.47–27.79 ms**, with **±28 % run-to-run spread at fixed `-np`**. The binding
> constraint is **not** decode batch width but a **load-dependent slow regime that adds
> ≈+3.5 ms/token at `-np 1`** (and ≈+0.5–3 ms at np2/np4), present at every concurrency.

Evidence, all measured:

* The slow/fast phases occur at **fixed `-np`** (np1 whole-run p50 7.73 vs 11.26; np2 9.21 vs
  10.29), so batch width does not explain them.
* They are **not thermal and not clock-related**: SM clock was flat at **2,565–2,580 MHz**
  (idle dips to 1,890 MHz only) and temperature 72–87 °C across every run including the slow
  ones (`res-*-series.json`). The *fastest* np1 runs were the *hottest* (83–85 °C).
* At `-np 1` the batch is provably 1 wide (`n_busy_slots_per_decode` = 1.000), so a slow phase
  there cannot be batched-weight-read cost.
* The slow phase coincides with the period of deepest server-side request queue, and with GPU
  utilization 87–98 % versus 43–79 % in the fast phases.
* When foreign GPU work appears the tail moves a lot: np4 r4 had **1,231 foreign predicted
  tokens** on the live 9101 service during the run, and its P99 was **24.711 ms** versus
  **14.907–15.508 ms** in the three np4 runs with **zero** foreign tokens.

**What it would take** — these are the levers the measurements point at, not tested fixes:

1. **Attack the slow regime, not the batch width.** Batch width is the wrong knob: np1↔np4
   moves the *fast-regime* floor from 6.5 to 11.9 ms, yet the slow regime re-inflates the
   whole-run P99 to 14–15 ms anyway. Reducing the per-request handling/prefill load of
   ~1900-token prompts at deep queue depth is where the data points.
2. **A quiet machine.** The largest measured source of P99 variance here is foreign load
   (np4: 14.91–15.51 ms quiet vs 24.71 ms with 1,231 foreign tokens; ~2.5 GB foreign VRAM
   swing; foreign request traffic on 9101 throughout). An exclusive run would give a *lower*
   P99 than anything above. I could not obtain one.
3. **Shorter prompts / shorter system prompt.** Prefill length changes the answer across
   protocols (§5b): at `-np 1`, a full ~1928-token prefill per request gave p50 11.774 ms,
   while the same `-np 1` with a ~32-token prefill gave p50 7.73–7.86 ms.
4. **A different model, quantization, KV type, or more VRAM** — **not measured** here. I make
   no claim about them; this report covers only `qwen2.5-1.5b-q4km` with f16 KV on this
   8,188 MiB laptop GPU.
5. **A bigger sample, or a stabler statistic.** At n=140 the P99 is the ~2nd-largest of 140
   values; a 20 % target sits inside the measurement noise. Exceedance rate (used throughout
   this report) is far more reproducible.

---

## 10. Contention and cleanliness of the numbers

The machine is **shared**, and there is direct evidence of it.

* **Foreign request traffic on the live 9101 chat service while my runs were in flight**
  (`llamacpp:tokens_predicted_total` delta on 9101 between run start and end, sampled at 1 Hz
  alongside `requests_processing`):
  671 (np1-A), 66 (np1-B r1), 356 (np1-B r2), **1,103** (np1-B r3), 12 (np2-A), 0 (np2-B r1),
  0 (np2-B r2), 0 (np4-A), 0 (np4-B r1/r2/r3), **1,231** (np4-B r4), 0 (np8-A), 0 (np8-B).
  I sent **zero** traffic to 9101/9102/9103, so all of that is other work on this machine.
* **Clearest single piece of evidence:** np4 r4 is otherwise identical to np4 r1–r3 but had
  1,231 foreign tokens, and its TPOT P99 was 24.711 ms against 14.907–15.508 ms — a **+60 %
  tail penalty from contention alone**.
* **Foreign VRAM**: whole-card usage moved ~2.5 GB independently of my process (§8).
* My runs reached 93–100 % `utilization.gpu`; **CPU-side contention was not instrumented** —
  see §12. GPU utilization was 66–91 % on average, so no run was on an idle machine.

**Direction of the error, stated explicitly.** Contention *raises* measured latency and
*lowers* measured throughput. So every latency number in this report is a **conservative
(pessimistic) estimate — an upper bound on the latency achievable on an idle machine — and
every throughput number is a lower bound.** The brief asked me to report contention-affected
figures as "a lower bound on latency / upper bound on throughput"; that phrasing inverts the
physical direction, so I am not stating it that way. The np4 r4 measurement is the direct
proof: contention made latency *worse* by 60 %.

**What this means for the verdict.** The np1 PASS (9.469 ms, 0/140 over target) was obtained in
the run with the *most* foreign 9101 traffic of the three np1 runs (1,103 tokens), so that PASS
is not an artifact of an unusually quiet machine. Conversely, no failing number is inflated by
contention to the point of changing a verdict, except np4 r4, which is labelled.

---

## 11. Cleanup — live services untouched

* **9001, 9002, 9101, 9102, 9103: never started, stopped or reconfigured.** Verified by PID and
  process start time before and after the whole sweep — all five are the *same* processes found
  during reconnaissance: 9001 = PID 100812 (start 2026-09-25 21:47:49), 9002 = PID 115784
  (same), 9101 = PID 139984 (2026-09-27 07:06:36), 9102 = PID 135592 (2026-09-27 04:10:53),
  9103 = PID 136880 (same).
* The scratch instance was stopped with `Stop-Process` **only** on PIDs recorded in
  `potfloor\scratch-*.pid`, and only after confirming the process really was `llama-server`
  (`switch-config.ps1`). Port 9201 is released and free.
* The frozen trace was read-only; its SHA256 was re-verified unchanged.
* Scratch artefacts live entirely under `<WORKSPACE>\tools\l3\_real\tpotfloor\`.

---

## 12. Explicitly **not measured** (no interpolation, no guessing)

* **The mechanism of the slow regime.** I established it is not batch width, not thermal, not
  SM-clock, and that it tracks queue depth and GPU utilization. I did **not** instrument server
  CPU time per phase nor client CPU load, so I cannot name the responsible component. The
  `--srv-pid` CPU instrumentation was added only for the last runs and yields a whole-run
  average only — too coarse to attribute the phase split.
* **Why `-np 1` is worse than `-np 2` in Protocol A but better in Protocol B.** Measured and
  reproducible within each protocol; cause **not measured**.
* **Maximum achievable performance on an idle machine.** No exclusive run was possible; all
  numbers are contention-affected upper bounds on latency (§10).
* **`-np 3`,** and `-np 2` with a different per-slot context. Not tested.
* **Any model, quantization, KV-cache type, `-b`/`-ub`, or prefix-cache setting** other than
  those in §3 — held fixed on purpose.
* **Thermal steady state beyond ~7 minutes** (longest run 405 s), and **end-to-end delivery of
  the full 2,680-record trace** — this report covers only pure decode TPOT, TTFT and
  concurrency, not full-trace completion time.

---

## 13. Reproducing this

```powershell
cd <WORKSPACE>\tools\l3\_real\tpotfloor
pwsh -File start-scratch.ps1 -Np 1 -Port 9201 -SlotCtx 8192      # or switch-config.ps1 -Np 4
python prep_tokens.py                                            # verifies trace SHA256 + prompt-token census
python sweep.py --label np1-A-closedloop --protocol A --np 1 --port 9201 --limit 120 --out res-np1-A.json
python sweep.py --label np1-B-tracepaced --protocol B --np 1 --port 9201 --limit 140 --out res-np1-B.json
python analyze.py      # consolidated tables -> summary.json
python phase.py        # per-decile phase decomposition + exceedance counts
```

| file | contents |
|---|---|
| `start-scratch.ps1`, `switch-config.ps1`, `run_config.ps1`, `run_remaining.ps1` | launchers / PID-scoped config switcher (live services out of scope) |
| `sweep.py` | instrumented driver, both protocols, 1 Hz environment sampling |
| `prep_tokens.py`, `prep-tokens.json` | trace SHA256 verification + exact prompt-token census |
| `analyze.py`, `analyze.log`, `summary.json` | consolidated tables |
| `phase.py` | decile / fast-vs-slow decomposition, exceedance counts |
| `res-np*-{A,B}*.json`, `res-*-series.json` | per-request records; per-second GPU/VRAM/9101 series |
| `res-np*-*.log`, `scratch-np*-c*.{err,out}.log`, `scratch-np*-c*.cmd.txt` | run logs and exact command lines |

---

## 14. Relationship to the prior report at this path

`TPOT-FLOOR.prev-snapshot-1157.md` (preserved verbatim) analysed this same sweep at 11:57,
when only these runs existed: np1-B r1, np2-B r1/r2, np4-B r1/r2/r3, plus the Protocol A runs.
It concluded **"不能" (cannot)**. With the sweep now complete, the parts that change and the
parts that stand:

**Changes:**

* np1-B r1's single run (P99 = 14.549, 0.5 % *worse* than baseline) is no longer the only
  np1 evidence. The two later np1 runs gave **13.759** and **9.469 ms** — the latter with
  **0/140 requests over target**. So "P99 没有可辨识的改善" holds for r1 but not for np1 as a
  configuration, and the verdict becomes *"attainable at np1 but not reproducibly"* rather than
  flatly negative. The mechanism the prior report relied on to explain why the tail would not
  move — that the tail is set by long-context per-step cost and external contention rather than
  batch amortisation — is **confirmed** by the completed data: np1's whole-run p99 ranges over
  9.47–14.55 ms at a provably 1-wide batch, so the tail is indeed not a batching phenomenon.
* `-np 8` was measured (P99 = 27.790 ms, 100 % over target) — it was not in the snapshot.
* VRAM/`-c 65536` feasibility is now a measurement, not an open question.

**Stands, and I agree:**

* The **caliber critique**: the P99 target must be compared against a same-caliber P99, never
  against a mean. np1's means (7.59–12.06 ms) are all far below its P99 for a reason.
* The **exceedance framing** (100 % of baseline requests exceed 11.5863 ms), which I adopt.
* The **accounting correction** that
  `Δtokens_predicted_seconds_total/Δtokens_predicted_total` is per-token step latency `T`, not
  aggregate throughput (`aggregate = n_busy/T`); I independently re-verified it in §1
  (3.860 vs `n_busy` 3.933 at np4 r1).
* The **monotone TTFT trade** and the conclusion that the two targets cannot both be met along
  the `-np` axis.

**One difference of emphasis worth flagging to the reader:** the prior report's bottom line
("不能") and mine ("yes at np1, but not reproducibly") differ mainly because of *when* they were
written. Both are consistent with the same underlying measurement: at n=140 the P99 is a
2-sample extreme-value statistic whose run-to-run spread (±28 %) exceeds the 20 % effect being
sought. Neither a PASS nor a FAIL from a single run should drive the decision.

