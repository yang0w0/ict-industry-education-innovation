# Independent M8 margin diagnostic preparation

This is an excluded diagnostic: exactly two B windows, C32 ISO_CACHE then C128
FULL_CACHE, 60-second dispatch / 120-second grace, four excluded primes per arm.
It reuses the frozen `screen_v2.prepare` and original Arm at runtime without
editing either file. Both experimental performance flags remain false. Model
services and query/vector/rerank concurrency remain 16/16 as in the parent;
threshold/margin remain 0.92/0.08 and sync budget stays 100 ms.

The public Diagnostic gate requires loopback, an authenticated `test-*` tenant,
and a configured/requested `test-*` model. Parent input model `Qwen3.8-27B` and
tenant `short5050` therefore cannot produce candidate traces byte-for-byte.
The root authorized a namespace projection for this diagnostic only.

The only intended control differences are:

- Gateway child environment: `MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS=1`.
- `models[0].name`: `Qwen3.8-27B` → `test-Qwen3.8-27B`.
- Existing business-key tenant mapping: `short5050` → `test-short5050`.
- `logging.access_log=true`, `logging.level=info`, where not already set.
- `metrics.latency_phases.enabled=true`; other metric controls stay unchanged.
- A derived JSONL changes only `payload.model` to the test alias. Each full
  parsed row is compared recursively, with exact JSON types and array order,
  after restoring that single model value. All messages, parameters and unknown
  fields are verified equal. Original inputs, labels, and primes are never
  written; their SHA-256 values and the derived SHA-256 are recorded.

The backend model and Mock `-model-name` remain `Qwen3.8-27B`. Because the legacy
runner uses a single `MODEL` global for Mock, warm-up, and AIPerf, this wrapper
sets the frontend alias then corrects **only** the four owned Mock argv model
values before calling their original start. Gateway Diagnostic environment is
added only during gateway creation and then removed from the parent's Arm env.
Warm-up and timed input use the same derived tenant/model/cache scope.

Preparation and runtime are separate operations. The following preparation is
file-only and guards subprocess/network APIs against accidental calls:

```powershell
python -B prepare_margin_diagnostic.py prepare --parent <workspace>/rc4030-perf/cache02 --name diag01
```

Review `<workspace>/rc4030-perf/diag01/config-diffs.json`,
`input-model-projection.json`, `protocol.json`, `manifest.json`, and
`preparation-no-runtime.json`. A new campaign name is required if preparation or
runtime fails; prior evidence is retained. The root may later explicitly run:

```powershell
python -B prepare_margin_diagnostic.py run --name diag01 --execute
```

The run entry refuses to start until cache02 has all 16 windows closed with
quality PASS. Original owned-process locks, cleanup, path-length guard, runtime
and artifact hashes, request/output auditor, and 8-second semantic drain remain
in force. Preparation does not start services, Go, probes, or requests.

Gateway access logs must contain request-ID joined `l3_diagnostic.stages` and
`semantic_observation`. Actual low_margin entries should include `margin_audit`:
top-two point/scope/task/answer identity digests and scores, plus the **actual
first different-answer rank**. The existing scoring event supplies every ranked
candidate's ID and score. If the actual competitor is below rank two, do not
claim its full independent answer truth from a rank alone. Missing events,
truncation, or unjoinable IDs remain UNKNOWN.

No fake same-answer conclusion is inferred from high model scores. The two
windows have no A controls, no paired performance estimate, and no stability
claim; instrumentation and namespace projection may affect timing/decisions.
Never add these requests to cache02 primary scores or the final eight-pair
OVERALL matrix. Never treat the derived namespace as a causal cross-scene
control. CPU shared/disjoint profiles are not activated here.

Offline tests: `python -B test_margin_diagnostic_prepare.py` covers full JSON
projection/type preservation, unexpected models, fixed safety/backend settings,
Mock-only argv correction, gateway-only environment, and explicit runtime opt-in.

Public contracts: `docs/interfaces/api.md` (L3 request traces and semantic
observer), `docs/interfaces/cache.md` (margin audit and computation memo), and
`docs/interfaces/config.md` (`metrics.latency_phases`). No new product controls.
