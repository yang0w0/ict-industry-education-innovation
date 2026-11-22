# Prepared streaming JMeter candidate (not executed)

Independent preparation only. No service, business HTTP request, JMeter load, or repository modification has been performed by its author. The actual source prompt arrays must be exported and frozen by the parent; this package provides their schema only.

## Inputs and dispatch

- Local Apache JMeter 5.6.3 includes Groovy 3.0.20; installed Java 17 is sufficient. No plugin/download needed.
- One invocation is ONE arm at ONE C. Parent controller owns serial 2,4,8,16,32,64,128,256,512,1024 x baseline/l3 (20 windows); this candidate does not start services or automate that series.
- `endpoint` is a complete local URL; baseline directly targets owned Mock, l3 targets the owned full gateway stack. Distinct run/output identities; same workload file per D/O pair. Do not alter the existing formal campaign.
- Ramp-up is 0. All workers first arrive at a barrier; after all scripts have entered, one shared monotonic 60-second dispatch window starts. There is no business warmup. Barrier failure invalidates the window. JMeter's built-in scheduler is deliberately disabled: it only checks between samplers and does not bound an in-progress body stream.
- Every worker increments seq from1. Pair=floor((seq-1)/2); g=pair*C+worker_index (worker is1-based). Odd seq is NEW, even seq REPEAT. NEW uses new_prompts[g-1] for g<=7200, then a fresh deterministic sum prompt using operands1000000+g and2000000+17*g. NEW identities never wrap. REPEAT uses repeat_prompts[(g-1)%7200] and explicitly records pool_cycle=floor((g-1)/7200). Source prompt bytes are not prefixed or rewritten. This is semantic REPEAT from the frozen source pool, not repeating the immediately preceding NEW. Both source arrays contain7200 {prompt,intent_id} records. Temperature=0,max_tokens=512,stream=true,usage=true. Same worker/seq in two arms yields byte-identical bodies; body SHA256, intent, source, g, pool index/cycle and case key are saved. NEW exact identity does not prove semantic MISS; repeated pool cycles may produce exact hits and must remain visible in tier statistics. Time-window truncation can leave one extra NEW per worker; report actual counts and common per-worker even prefixes, never assume exact global50/50.
- The manifest supplies max_requests_per_arm (integer1..2000000; parent froze2000000) and max_pairs_per_worker=100000. At either bound the controller stops dispatch and records LIMIT_REACHED/PAIR_LIMIT_REACHED. Such a run is shorter/censored and not a completed60-second window. Artifact/free-disk gates are owned by the outer controller and are not implemented by this sampler.
- Request timeout defaults to 30s; no request may continue after dispatch-stop + drain_timeout (default30s). Java HttpRequest timeout alone does not protect streaming body reads. A shared watchdog cancels the future and closes InputStream. An outside controller must supervise a stuck JVM; forced termination means incomplete evidence, not success.

## Proposed invocation (DO NOT launch without the parent's execution gate)

Use a fresh, existing empty output folder, a frozen copied workload.json, and an explicitly owned local endpoint. Keep the entire invocation and process identity in the controller receipt. Example for one C=2 baseline window:

```powershell
$env:HEAP = '-Xms1g -Xmx2g -XX:MaxMetaspaceSize=256m'
$env:JVM_ARGS = '-Dfile.encoding=UTF-8 -Djdk.httpclient.disableRetryConnect=true -Djdk.httpclient.enableAllMethodRetry=false'
& 'local-input/jmeter.bat' -n `
  -t "$prep\streaming-mock.jmx" -q "$prep\results.properties" `
  "-Jscript_dir=$prep" "-Jworkload_file=$frozenWorkload" "-Jout_dir=$out" `
  '-Jnum_threads=2' '-Jduration=60' '-Jdrain_timeout=30' '-Jrequest_timeout=30' `
  '-Jready_timeout=30' '-Jhttp_client_threads=32' `
  '-Jarm=baseline' '-Jrun_id=unique-c002-baseline' "-Jendpoint=$ownedEndpoint" `
  -l "$out\requests.jtl" -j "$out\jmeter.log"
```

No GUI listeners or HTML report generation during load. Optional JMETER_API_KEY is read only from process environment and never retained. Restore per-process environment values after the controller exits. JMeter JTL standard timestamp/elapsed include sampler housekeeping and the first barrier pause; use custom start_epoch_ms/start_elapsed_ms/terminal_elapsed_ms for actual dispatch/terminal reconstruction. Never use native Latency as TTFT.

## Metrics and closed denominator

- TTFT: immediately before sendAsync to the first parsed SSE event containing a nonempty delta.content. Role-only, comments, finish, usage, and DONE do not qualify.
- last_content_ms: same origin to the last nonempty content event. `[DONE]`/connection end is NOT last content.
- Each SSE line <=64KiB, event <=256KiB, response <=8MiB. Non-2xx remains HTTP error even if its body parses. HTTP200 error frames, missing DONE/finish, EOF, cancellation and timeout remain separate failed rows. No automatic application retry or error-triggered thread termination.
- content_events are transport events, not tokens. `mock_workunits` is server usage.completion_tokens. The current Go Mock aggregates up to8 work units per event. `observed_span_per_workunit_ms=(last-first)/(units-1)` is explicitly a coalesced client span proxy, not true decode TPOT. Missing usage stays blank/null. Optional backend mock_decode_v1 decode_wall_ms/workunits is recorded separately; its clock and meaning are distinct.
- All admitted requests get terminal JTL rows including failures/drain timeouts. Final summary requires started==terminal, no pending, peak<=C, no control_reason, full_dispatch_window=true; independently reconcile JTL count/statuses and actual [start,terminal) intervals. JMeter thread count alone is not evidence of C active HTTP requests. Missing final summary, JTL truncation, OOM, force-kill or body-read cancellation lag must invalidate the affected window.
- Retain JTL, sampler-start.json, sampler-final.json, error-samples.json (<=64 excerpts x2048 chars), JMeter log, exit code and provenance/hashes. Raw prompt/full body is not logged. Error excerpts are a bounded diagnostic reservoir; they do not filter failure counts.
- RPS dispatch=admitted/60; success RPS within dispatch-window uses successful terminal times before60s /60. Report all started-before-stop eventual successes/drain counts separately. JMeter's native throughput uses its own elapsed span, which can include drain; don't silently substitute it. Any P99 is explicitly success-subset and accompanies total failure rate. Comparisons must also report actual cache_status/cache_tier/outcome, actual REPEAT/NEW shares, and common per-worker paired prefixes.

## Client capacity and pending validation

1024 JMeter users require1024 native Java worker threads, plus32 HttpClient executor threads and4 watchdog threads; heap is not the whole process. Default1GiB heap is not a capacity guarantee. A proposed2GiB heap needs enough committed RAM/native stack space and must coexist with owned Mock/gateway resource budgets. Do not decrease stack sizes blindly. Observe client CPU, private/commit bytes, GC pauses, thread/handle/socket count and watchdog lag alongside server metrics. Local injector contention, GC, JTL serialization or insufficient ready workers can limit the result; 1024 configured threads do not establish target capacity. No extra business warmup/calibration window is implied by this preparation.

Static XML/Groovy compilation (without invoking any script or sampler) may be used before the20 authorized windows. Runtime SSE/error/drain/JTL behavior has NOT been validated by this preparation and must be accounted in the parent's first controlled execution; don't call this a verified runner yet.

Official references:
- https://jmeter.apache.org/usermanual/component_reference.html#JSR223_Sampler
- https://jmeter.apache.org/usermanual/listeners.html#sample_variables
- https://jmeter.apache.org/usermanual/get-started.html#load_test_running
- https://jmeter.apache.org/usermanual/best-practices.html
- https://docs.oracle.com/en/java/javase/17/docs/api/java.net.http/java/net/http/HttpResponse.BodyHandlers.html#ofInputStream()
