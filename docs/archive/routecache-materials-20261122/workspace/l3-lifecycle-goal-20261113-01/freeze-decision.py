"""Persist measured preflight variation before inspecting candidate outcomes."""
import json
import shutil
from pathlib import Path
import benchlib as b

source=b.ROOT/'service/warm-preflight-02/measurement-summary.json'
preflight=b.a.read(source)['arms']
values=[row['native_ttft_ms']['p99'] for row in preflight]
cpu=[(row['CPU']['service_ms_per_success_lower']+row['CPU']['service_ms_per_success_upper'])/2 for row in preflight]
out=b.ROOT/'decision-protocol.json'
b.save(out,dict(primary='native per-request TTFT P99; linear quantile',
    preflight_source=str(source),preflight_binary='qualified/v1/gateway.exe',
    p99_ms=values,observed_p99_relative_range=(max(values)-min(values))/min(values),
    initial_P99_practical_reference=max(.01,(max(values)-min(values))/min(values)),
    service_cpu_ms_per_success=cpu,observed_CPU_relative_range=(max(cpu)-min(cpu))/min(cpu),
    limits='Two descriptive G0 runs do not establish an equivalence margin or independent uncertainty interval. Instrumented binary uses fresh paired G0 controls; update observed noise by run, retain ambiguous candidates.',
    hard_constraints=['zero wrong reuse','zero NEW reuse','HTTP/SSE complete','bounded queues/metadata/admission',
                      'all owned processes exit normally','worker joined and empty within 8s',
                      'owned collection only; all fences, TTL, score .7/margin .06 remain'],
    adopt='Prefer P99 improvement, without confirmed loss of correct reuse, throughput or per-success service CPU. Do not offset correctness or health failures with weighted performance scores.',
    eviction_evidence='Align recovery completion/grace expiry/first eligible cycle/first successful delete with HTTP dispatch and DONE window; insufficient window coverage requires separate identical steady-state diagnostic.',
    validation='Independent reset paired batches >=3 (expand5 for noisy finalists), heldout intent stream opened only after candidates freeze, plus original full-pool B1-G1-G2-B2.',
    query_memo='Disabled throughout deletion/weight search; separate memo-only comparison then combination.',
    current_best_adopted='G0; no new strategy adopted yet'))
qualified=b.ROOT/'qualified/v2-rpc'
b.save(qualified/'race-validation.json',dict(binary_sha256=b.a.sha(qualified/'gateway.exe'),race_receipt='race-lifecycle-02.json',
    race_receipt_sha256=b.a.sha(b.ROOT/'race-lifecycle-02.json'),exit_code=b.a.read(b.ROOT/'race-lifecycle-02.json')['exit_code'],
    note='Supplement for v2 qualification; v1 race receipt remains historical, not evidence for the added RPC test.'))
batch=b.ROOT/'service/screen-retention-01'
for filename in ('run_service.py','benchlib.py'):shutil.copyfile(b.ROOT/filename,batch/('executed-'+filename))
b.save(batch/'runner-identity.json',dict(files={name:b.a.sha(b.ROOT/name) for name in ('run_service.py','benchlib.py')},
    note='Scripts copied during first G0 arm; neither changed between launch and this capture.',
    binary_qualification='qualified/v2-rpc/QUALIFIED.json',race_supplement='qualified/v2-rpc/race-validation.json'))
print('decision protocol and v2 race/script bindings saved')
