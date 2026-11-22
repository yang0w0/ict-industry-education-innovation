"""Seal a document-only M4 contract; no test or implementation execution."""
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
INDEX = ROOT.parent / 'routecache-parallel-20261113/routing-performance-lead/first-content-contract-v01/EVIDENCE-INDEX.json'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(INDEX) == 'c124f3ce0c57a97b609352e8be9c8f8b107881d70c2d78907734a088249dbafb'
index = json.loads(INDEX.read_text(encoding='utf-8-sig'))
inputs = []
for row in index['inputs']:
    path = Path(row['path'])
    assert sha(path) == row['sha256'], str(path)
    inputs.append(dict(path=str(path), sha256=sha(path)))

fields = [
    ('identity', 'request_execution_id/request_id/attempt_id/model_id/backend_id/backend_identity_generation/producer_id/event_seq', 'Do/lifecycle owner binds; M4 validates', 'Missing or generation mismatch: no apply; no GT/cohort/cache_status'),
    ('clock', 'process_instance_id/monotonic_session_id/monotonic_origin_id/clock_source/time_unit=ns', 'Every timestamp producer', 'Different domain/origin/restart: no subtraction'),
    ('D', 'origin_attempt_dispatch_at_ns', 'Unique actual adapter.Do owner', 'No actual Do: no attempt/O; not scheduler selection'),
    ('O', 'origin_first_content_observed_at_ns/read_return_kind', 'Unique reader owner', 'Null unless exact first complete content; buffering provenance retained'),
    ('P', 'observed_published_at_ns/received_at_ns', 'Observer publishes; M4 receives', 'No retroactive availability at O'),
    ('C', 'selection_committed_at_ns/outcome/winning_attempt_id', 'Original request arbiter / M11', 'Can precede D or have no attempt; not M4 choice'),
    ('W', 'selected_first_content_event_write_ready_at_ns/subscriber_id', 'Actual downstream writer owner / M11', 'Null if event mapping unavailable; may precede complete-event O'),
    ('F', 'downstream_first_content_flush_return_at_ns', 'Actual network writer owner', 'Producer no-op Flush is not F/R'),
    ('R', 'client_first_content_received_at/client_clock_domain/subscriber_id', 'Independent client probe', 'No probe/calibration: UNKNOWN'),
    ('first_quality', 'firstness/latency_quality/marker_integrity/censor_summary/reason_codes', 'Reader/framer owner', 'Censored/unknown/absent never converted to 0ms'),
    ('terminal', 'finalized_at_ns/attempt_terminal/normal_generation_complete/origin_selected/delivery_scope/cancellation/read_write_cleanup/close/join', 'Original lifecycle owner / M11', 'Provisional retained; canceled/failed/unresolved scope not success training'),
    ('M4_commit', 'ttft_observed_at_ns/ttft_published_at_ns/ttft_training_committed_at_ns/source/quality/sample_count', 'M4 pure feedback entry', 'Age from O; no decode refresh; no inflight/work/lease mutation'),
]
assertions = [
    'Noncontent events do not create O; once first-result and once finalized; M4 sample count only qualified final.',
    'O uses final boundary fragment read-return marker across byte/CRLF splits; P is distinct.',
    'First data line alone cannot create O when complete multiline event is invalid.',
    'Potentially missed earlier content leaves firstness UNKNOWN; later event cannot repair exact first O.',
    'Replay capture overflow is independent of O; no replay eligibility inferred from TTFT.',
    'Bounded observations and bytes; no node generation/pure latency claim from reader return.',
    'Do not wait for next upstream chunk or classification to make authorized bytes writable; W may precede O.',
    'O/P may precede C; observer changes no winner; M4 provisional observation does not train before final.',
    'Pre-first backpressure censors TTFT training; post-first backpressure independently censors TPOT.',
    'Preserve all existing arbiter modes; C without D/attempt is legal; no fabricated attempt.',
    'HIT/cancel after O keeps physical observation but final rejected; no early work release; Do/reader each <=1.',
    'Disconnect/Write failure final rejected; actual Close+join recorded separately; no remote-stop inference.',
    'Synthetic DONE/EOF warning/read error never turns into normal-source-success eligibility.',
    'Usage/timing/Mock provenance separate; no TPOT from O or estimated/chunk tokens; unknown remains null.',
    'New attempts/generation isolated; older final cannot refresh newer observedAt; no same-ID generation pollution.',
    'No alias mutation, unbounded dedup or fake W/O; metadata drop degrades observation without byte backpressure.',
    'No R from F; no wall-clock reconstruction or cross-origin/restart delta; negative/future times reject.',
    'UNRESOLVED M11 live oracle: one producer observation, follower scopes separate; no assumed latejoin or failure policy.',
    'O survives as provisional fact but write/cancel failure rejects final; no-content is absent/unknown not 0.',
    'Resource terminal while selection pending is not final training success; no selection-lock callback/Join; parser budget unknown.',
]
extra = [
    ('M4-A01', ['V15', 'V17', 'V19'], 'Inject decode/length/scrape updates after O but before/after final; independent TTFT observedAt and age never refresh.'),
    ('M4-A02', ['V15', 'V17'], 'Remove/re-register same backend ID; old generation final/duplicate cannot alter new generation value/count/age.'),
    ('M4-A03', ['V15', 'V19'], 'Lexicographic (O, uint64 attempt_seq) must strictly increase; old/lower/equal keys do not apply. Same O plus higher attempt_seq may apply; owner once rejects duplicates; overflow disables new feedback.'),
    ('M4-A04', ['V11', 'V16', 'V20'], 'Duplicate/concurrent First/Final and bounded metadata queue overflow: at most one training update, no business-byte loss or premature release.'),
    ('M4-A05', ['V08', 'V15', 'V17'], 'Decision before P, after P-before-final, and after qualified commit: only last can use new trained signal; age uses O. Never backfill 45 cold decisions.'),
    ('M4-A06', ['V08', 'V10', 'V11'], 'Retain 24 actual headers-before-correct-HIT controls under unchanged arbiter; headers not O. Judge GT/reuse stays offline, never callback inputs.'),
]
mapping = dict(status='ALL_NOT_RUN_DOCUMENT_ONLY', base_matrix_sha256='ee460bb0e56c767d420cac649e38411e5e6016dc190b45aa2883beab9182b63b',
    metadata_queue_proposal=dict(enabled_by_default=False,pool_records=128,record_reserved_bytes=4096,queue_slots=128,workers=1,identity_field_max_bytes=96,max_bookkeeping_bytes_per_slot=256,fixed_stats_max_bytes=4096,own_budget_bytes=561152,enable_gate='finite required parameters and measured layout/allocation ownership within cap; otherwise disabled; nonblocking drop, no dynamic fallback'),
    total_order_policy='lexicographic (observedAt_ns, uint64 attempt_seq) strictly increasing within same model/backend generation; uint64 overflow disables feedback until new valid generation',
    fields=[dict(group=a, names=b, owner=c, failure_rule=d) for a,b,c,d in fields],
    reused_matrix=[dict(id=f'V{i+1:02}', status='NOT_RUN', M4_assertion=a) for i,a in enumerate(assertions)],
    necessary_extra_assertions=[dict(id=i, reuse=ids, status='NOT_RUN', oracle=a) for i,ids,a in extra],
    live_891='UNRESOLVED: M11 independent owner must bind product oracle and source; 888 lines not proof of 891',
    production_changes=[], new_services=0, Go_native_C32_tests='NOT_RUN')
target = HERE / 'M4-责任与验证映射.json'
assert not target.exists()
target.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding='utf-8')
files = [HERE / 'M4-观测反馈合同-v02.txt', target, Path(__file__)]
receipt = dict(stage='M4-FIRST-CONTENT-CONTRACT-02', created_unix=time.time(),
    status='DRAFT_READY_FOR_M4_M11_REVIEW_NOT_IMPLEMENTED_ALL_TESTS_NOT_RUN',
    evidence_index=dict(path=str(INDEX), sha256=sha(INDEX)), verified_inputs=inputs,
    source_scope='888 selected evidence only; 891 adaptation unknown until independent M11 owner review',
    applied_production_changes=[], no_second_reader=True, new_service_or_Go_native_C32=False,
    feedback_policy='Provisional observation only; final-success train only; new fields inactive. Independent age from O; out-of-order policy draft requires review.',
    not_a_performance_candidate_PASS=True, preserve_R0=True,
    unresolved=['M11 fragment/frame and bounded live journal', 'Latejoin start/admission/event mapping',
        'Slow subscriber and producer final eligibility', '891 lifecycle owner binding',
        'Parser/marker/metadata actual bounds and lock ordering', 'Draft strict total-order (O, attempt_seq) admission bias review'],
    files=[dict(path=str(p.relative_to(ROOT)), sha256=sha(p), bytes=p.stat().st_size) for p in files])
out = HERE / 'CONTRACT-RECEIPT.json'
assert not out.exists()
out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(dict(path=str(out), sha256=sha(out), base_cases=20, extra_assertions=6, all_tests='NOT_RUN')))
