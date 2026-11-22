# R07 controller sidecar helpers

These files do nothing on import. No capture is authorized yet. The sole
validator may call them only under the coordinator's next native ticket.
They do not launch processes, schedule captures, change rates/configuration,
or alter the product or the existing business helper.

- `capture.capture_pprof(config_path, port, output_path, *, kind="cpu", admin_index=0, parent_now_ns=time.perf_counter_ns) -> dict`
- `analyze.analyze_rerank_events(rows, *, run_phase, gateway_process_identity) -> dict`
- `analyze.convert_ns_fields(value) -> new_value`

Load each file by its absolute path with the controller's existing module
loader. Pass an already authorized isolated G JSON config, an explicit existing
loopback port, and a new private output filename whose directory exists.
`auth.admin_api_keys[admin_index]` is used in memory only. There is no business-key
fallback. Never serialize that credential, headers, config contents or raw
exceptions. Persist only the returned sanitized receipt in the auxiliary ledger.

`kind="cpu"` issues exactly one GET `/debug/pprof/profile?seconds=10`, timeout20s,
cap32MiB. `kind="goroutine"` issues one GET `/debug/pprof/goroutine?debug=2`,
cap4MiB. The controller owns the ticket's total budget: one CPU request and at
most two optional stack calls near business elapsed4.4s/8s. These are approximate
diagnostic periods, not exact request clocks. No automatic scheduling, retry,
profile polling, block/mutex enablement or Go/pprof invocation exists here.
The CPU request blocks; the existing controller must dispatch business without
waiting for its response. Its worker/job ownership and cleanup remain controller
responsibilities. Do not run it on the business dispatch thread.

Raw output is binary-safe and exclusive-create. HTTP error bodies are not read
or saved. Failures may retain empty/partial files; trust completeness only when
`state="OK"` and `complete=true`. Byte count/SHA describe the saved file; capture
success does not prove the profile decodes. The timeout is a20s socket timeout
with elapsed-deadline checks, not a hard scheduler guarantee. Parent/controller
send, headers and completion timestamps use the supplied ns clock and include
client/IO work, not a server profile-start acknowledgment. Treat raw profiles
and stack files as private artifacts.

The analyzer accepts original gateway access dictionaries or wrappers with an
`event` dictionary. Only `semantic_observation.rerank_execution` is converted;
original `rerank.caller_ns` is reported separately. Do not feed old derived
`*_ms` data as raw ns. Supply phase plus an immutable process identity string
binding gateway PID, creation time and binary hash. Distinct actual RPC owners
use phase/process/worker_id; that uint64 is never cast to float. Shared copies
are compared by duration/status, not handler-origin points. Conflicts fail
closed. All endpoint pairs retain null, observed0 and negative shared elapsed;
negative interval lengths are flagged without clipping. No nested duration sum,
service-eval estimate or CPU/root-cause inference is returned. CPU raw bytes are
left for the sole validator's later pinned `go tool pprof -top/-cum` analysis.

`selftest.py` uses synthetic fields only: units/null/zero/negative points,
immutable input, shared origins/deduplication, overlap separation, incomplete
slots and conflicting copies. It neither imports the capture module nor reads
credentials or connects. Passing it is **pure-Python synthetic checking**, not
native, HTTP, profiling or product validation.
