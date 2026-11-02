# Desktop acceptance API v1

Version 0.2.0; candidate, pending independent validation. All routes require `Authorization: Bearer <management token>`, including health and SSE. JSON uses snake_case. Errors: `{ "code": "invalid_input", "message": "中文可读错误", "field": "inputs[3]", "line": 4 }`; never echo secrets or full input. HTTPS required outside loopback; deployments may terminate TLS at an authenticated private ingress. Responses use `Cache-Control: no-store`.

## Routes

| Method / path under `/api/v1` | Request / response |
|---|---|
| GET `/health` | `{version,status,server_mode,real_start_enabled,model_connection_enabled,standard_start_enabled,mock_available,replay_available,max_concurrency,max_requests,message}` |
| GET `/models` | `{items:[{id,mode,status}],message}`; no credentials |
| POST `/model-connections/discover` | `{base_url,api_key}` → `{items:[{id}],discovery_available,message}`; upstream discovery failure permits manual ID, never implies a working model |
| POST `/model-connections` | `{base_url,api_key,model_id,default_route:true}` → `{id,status,message}`; success requires registration and an authenticated streaming probe **through the gateway** |
| POST `/tasks` | `Idempotency-Key` required. `{mode,kind,model,concurrency,duration_seconds,inputs,replay_id?}` → task. Same key/body returns same task, different body →409. Modes `real`, `mock`, `replay`; kinds `custom`, `standard`. Shared real and unsigned standard execution are disabled |
| GET `/tasks?limit=50&before=<id>` | `{items:[task],next_cursor}`; maximum 50 |
| GET `/tasks/{id}` | task |
| POST `/tasks/{id}/stop` | `{}` → task; repeat safe, never launch new load |
| GET `/tasks/{id}/snapshot` | snapshot |
| GET `/tasks/{id}/points?limit=3600` | `{items:[point]}`; maximum 3600 |
| GET `/tasks/{id}/events` | SSE `id: sequence`, `event: snapshot`, `data: <snapshot JSON>` about 1Hz. Last-Event-ID supported; reconnect sends current aggregate, never re-dispatches. No token events |
| GET `/tasks/{id}/report` | sanitized JSON; closed accounted results or an explicitly invalid diagnostic report after known child exit. `accounting_sealed:false`/audit_errors never constitute acceptance; unknown/interrupted execution is not inferred complete. No credentials or prompt bodies |

Client and server limits: custom concurrency integer 1–300, constrained by the current authenticated `health.max_concurrency`; missing/nonpositive capability falls back to the legacy maximum 200. The desktop refreshes health before create; 300 is valid only when advertised, and 301 is rejected. This does not increase gateway instance/queue capacity or Mock `max_inflight` (still at most 200). Duration integer 1–3600 seconds; 1–10000 inputs; UTF-8 ≤64KiB per input and ≤4MiB aggregate. TXT: one nonempty prompt per physical line, empty lines rejected with location. JSONL: each physical line a JSON string or `{ "prompt": "..." }`; other shapes/blank lines rejected with line/column. Multiline text editor is one prompt, preserving internal newlines. Reject unsupported encoding, invalid Unicode and over-limit records; never truncate, skip or sample accepted input silently. Preview at most 100 records while retaining/displaying total count. Server also checks request body cap. Model IDs must be explicit and registered.

Server-local weight discovery and native engine lifecycle use authenticated `/local-models` routes; schemas, state transitions and engine manifests are defined in [M17](../interfaces/acceptance-manager.md#本地模型安装与操作). Paths refer to the server. Installation and supported-format limits are described in [the local model guide](guides/local-models.md).

## Task

`{id,state,mode,kind,model,concurrency,duration_seconds,created_at,updated_at,message,report_available}`

States: `queued`, `running`, `stop_requested`, `draining`, `finalized`, `failed`, `interrupted`. Failure is explicit. A manager restart marks previously active tasks interrupted, preserves ownership for manual reconciliation, and never infers completion. report_available means a report can be downloaded; closed failure diagnostics explicitly set accounting_sealed false and retain audit errors. Running metrics are provisional. `finalized` describes accounting closure, not a formal performance PASS. Accepted loadgen exit 1/2/3 may close accounting with failures/active stop/drain timeout; these outcomes never become a formal performance PASS.

## Snapshot and bounded chart point

Snapshot: `{task_id,sequence,at,mode,state,provisional,elapsed_seconds,configured_concurrency,planned_repeat_ratio,actual_cache_hit_ratio,cumulative,rolling_60s,point,message}`. Nullable numerical observations serialize as null, never a synthetic zero. Cumulative and rolling_60s each use metric_set. Ratios are 0–1. Repeat composition and actual HTTP cache-hit ratio are independent.

metric_set: `{planned,granted,started,completed,succeeded,failed,unfinished,not_dispatched,http_inflight,started_rps,completed_rps,success_rps,error_rate,ttft,generation,tpot}`. `failed` includes all dispatched terminal failures; `unfinished` retains granted without terminal. HTTP in-flight derives from diagnostic start/terminal boundaries, never configured workers. RPS denominators use an explicitly recorded observed interval; error_rate denominator is completed terminal requests, failures and unfinished also shown separately.

Quantiles `ttft`, `generation`, `tpot`: `{p50_ms,p95_ms,p99_ms,samples,algorithm,unit,label}`. Algorithm `nearest_rank` = sorted request-level values[ceil(p*N)-1]. Null quantiles for N=0; no averaging P99s. TTFT uses original loadgen request preparation start to first nonempty content. `generation` is last-content minus first-content in ms. `tpot` uses reliable tokenizer usage and `(last_content-first_content)/(completion_tokens-1)` only for >1 tokenizer tokens, labeled chunk timing estimate if event batching is unresolved; Mock work units must not be labeled tokens. Missing reliable token count → tpot null, display generation. N alone never establishes formal acceptance.

point: `{elapsed_seconds,ttft_p50_ms,ttft_p95_ms,ttft_p99_ms,generation_p99_ms,tpot_p99_ms,started_rps,completed_rps,success_rps,http_inflight,errors}`; interval distributions computed from requests terminating in that interval. At most 3600 points retained per task, bounded SSE queues and subscriber count. Consumers show unavailable metrics as `—`; no random data in real mode. Replay uses separately labeled sanitized captured fixture and never launches loadgen.

## Resource ownership and secrecy

Default install: real execution and model probes disabled. Dedicated-resource mode must be explicitly provisioned for its own gateway/backend; an OS-held exclusive manager lock plus per-task gateway resource lease prevents concurrent manager owners. Existing unrelated shared services are never claimed. Shared mode remains disabled until a separately approved coordinator is integrated. Mock mode also requires an explicitly dedicated installed Mock gateway, not an arbitrary URL. All tested requests target the configured gateway. Model credentials remain in private server storage and never appear in APIs, logs, task arguments, reports or desktop persisted configuration. Managed model probes acquire the same resource gate as tests. Standard D/O requires approved paired workload/protocol/admission/source audits; until integrated its create returns `standard_not_admitted` and the UI explains why.

## Isolated Mock and request presentation extension

## Budget and reconnect corrections (0.2.0 candidate revision 2)

The installed service's `max_requests` is a hard bound. A new create with more accepted input records than that bound returns HTTP 400 `request_budget_exceeded`, field `inputs`, with the first excess record's 1-based position. It creates no task, trace, child process or lease and neither raises the budget nor truncates input. A replay whose source plan exceeds the current budget is also rejected without changing its source. The desktop checks the refreshed health budget before persisting/sending a new create. Existing identical idempotency requests may retrieve their already-created task; they never dispatch another task.

Each chart point optionally carries `sequence` (the snapshot that generated it) and `gap_before`. GET `/tasks/{id}/points?limit=3600&after_sequence=<last observed point sequence>` retains `items` and adds `task_id,snapshot_sequence,oldest_retained_sequence,newest_retained_sequence,sequence_available,history_available,history_truncated,gap_before_first`. Loading and retention remain bounded. Snapshot sequence alone is not a recovered-point cursor. Legacy files lacking sequences are explicitly marked unavailable; reconnects never invent sequences. The desktop fetches bounded retained history after a subscription loss, merges/deduplicates points and leaves a visible discontinuity for unavailable/expired intervals. Lines do not join across those gaps.

Editing management ServerUrl or Token invalidates the verified API immediately. A failed connection to a different target cannot leave the previous API usable. The actual verified target is displayed separately from editable settings. Active tasks and uncertain creates lock connection settings and all input/run parameters, including import/clear actions and Mock presets. Pending creation remains bound to its original target and idempotency body.

## Mock and presentation details

Model discovery returns optional `discovery_id` and `session_expires_at` even when listing is unavailable. This is an opaque reference to credentials held only in bounded server memory (10-minute TTL, at most 16 sessions), never the key itself. Registration may send this reference when api_key is empty; it must match the exact normalized Base URL. Explicit new credentials take precedence. Expired/mismatched references are rejected with `credential_session_expired` / `credential_session_mismatch`. A reference is consumed on validation and is never persisted by the desktop; server/address changes clear it. This allows discovery → model selection or manual ID → gateway validation without redisplaying or persisting the upstream secret. `/models` also returns `default_model_id` for the client's initial choice; every task still sends an explicit model ID.

Custom create/configuration also supports optional `system_prompt` (default empty, UTF-8 ≤64KiB). It is an explicit shared system prefix, never silently injected. Total UTF-8 bytes of system_prompt plus all inputs remain ≤4MiB. It is included in the actual trace, configuration identity, history reuse and replay equality check; ordinary report exposes only its byte count/hash. Mock prefix-cache capacity/hit-factor affect results only when this explicit prefix is nonempty and an actual prefix reuse occurs. Empty prefix must be described as no applicable prefix-cache scenario. Parameter configuration is distinct from observed prefix/cache hit rate.

Configuration offers `mock` and `real`. Replay is a separate history action: POST a new task with `mode:replay,replay_id:<closed source task id>`; this replays only actual captured observations under a new ID and never launches a process or inference request. Source failure/invalidity is retained. Lack of captured events is an empty state, not generated curves.

Mock create/task includes `mock_config`; supplying it to real or standard tasks is rejected. Every run stores parameters, binary hashes/version, seed, input SHA256 and a fresh run identity. New tasks from history may reuse configuration and inputs but never the old task/run ID. `health` also exposes `max_requests,max_trace_bytes,max_task_bytes`. A custom run has a finite request budget and a maximum send duration; the first reached ends dispatch and both limits must be visible before start. Unsent identities remain not_dispatched. Parameter changes are locked during the run.

| mock_config field | Default | Inclusive accepted range | Meaning |
|---|---:|---|---|
| preset | 轻量正常服务 | four named presets below | label; full effective parameters also stored |
| seed | 20261102 | signed int64 | random source; concurrency can change random draw order, not a timing guarantee |
| prefill_ms | 120 | 0–10000 | Mock fixed prefill delay, ms |
| decode_ms | 8 | 1–1000 | configured ms per Mock work unit |
| tokens_min / tokens_max | 20 / 80 | 1–4096, max≥min | Mock work-unit output range, not tokenizer tokens |
| batch_threshold | 0 | 0–200 | full Mock in-flight threshold; 0 disables degradation |
| batch_slope | 0 | 0–1 | relative decode multiplier increment per excess in-flight |
| batch_max | 1 | 1–16 | multiplier ceiling |
| queue_threshold | 16 | 0–200 | Mock internal queue-delay threshold |
| queue_slope_ms | 40 | 0–1000 | internal queue-delay increment, ms/excess request |
| queue_cap_ms | 1500 | 0–10000 | Mock internal queue-delay cap, ms |
| prefix_cache_capacity | 64 | 0–4096 | per-instance prefix entries; 0 disables |
| prefix_hit_factor | 0.25 | 0–1 | prefill retained fraction on actual prefix hit |
| max_inflight | 200 | 1–200 | Mock hard admission limit; excess returns 503 |
| error_rate / overload_rate | 0 / 0 | 0–1 each, sum≤1 | existing error/429 injection probabilities |

Presets map to real flags: 轻量正常服务 = defaults above; 较高首字延迟 = prefill_ms 800; 慢速生成 = decode_ms 40; 负载退化 = batch_threshold 6,batch_slope 0.08,batch_max 4. Other fields retain defaults. Editing a preset stores the actual customized fields and never claims it is the frozen standard configuration. An installed dedicated resource manifest names the owned Mock executable/URL/model. Manager acquires the same lease before starting its new Mock child, checks the effective config/status/seed, routes all test HTTP through its owned gateway, and only terminates its own child after drain/accounting. An occupied port is a conflict, never permission to kill another service. No model/GPU/embedding download occurs.

metric_set adds `http_429,http_503,other_failures,mock_decode`. mock_decode quantiles derive from real Mock diagnostic decode_wall_ms/output_work_units, unit `ms/work_unit`, independently of the first-to-last content `generation` window in ms. Configured decode interval is not an observed metric. Gateway queue is nullable and not inferred from Mock internal queue or configured client concurrency. Semantic/L3 capability stays unavailable without separately validated embedding/rerank/vector services.

| Extra authenticated route | Response |
|---|---|
| GET `/tasks/{id}/configuration` | accepted custom request/configuration for explicitly creating a fresh task; may contain the user's inputs, no model credentials |
| GET `/tasks/{id}/requests?limit=100&before=<index>` | `{items:[live request sample],next_cursor}`; status may be null before HTTP, cursor is a decimal string |
| GET `/tasks/{id}/requests/{index}` | `{sample,lifecycle,presentation,mock_stages,gateway_queue_ms,message}`; missing observations are empty/null |
| GET `/tasks/{id}/requests/{index}/download` | closed Mock run's complete captured **response SSE entity**, `text/plain`, no request headers/input body; incomplete capture returns conflict |
| GET `/tasks/{id}/artifacts/{name}` | closed task's whitelisted raw results; credentials/config-secret files never allowed. Raw input evidence may contain accepted user content; ordinary sanitized reports do not |

Live sample fields include terminal_class, cache_status, request_id, status, ttft_ms, generation_ms and decode_tpot_ms. A real HTTP start may produce an in-flight placeholder before the terminal sample. `lifecycle` contains actual start/terminal events. `presentation` contains actual SSE data events, including separate role/usage/DONE events; `content` is the actual nonempty returned text. Only first eight trace identities have live presentation capture, explicitly labeled; all identities remain in statistical and raw response accounting. Preview byte/record limits are explicit, and closed-run full response download does not use the truncated UI preview. At most about one aggregate/request-detail refresh per second; no per-token UI animation or pre-rendered content. `mock_stages` are matching actual Mock stderr observations by request_id: queue_wall_ms,prefill_wall_ms,decode_wall_ms,output_work_units. This optional asynchronous source may be missing; missing stages never become fabricated zeros or an audit PASS.
