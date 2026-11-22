"""Bind the stopped candidate to its actual window and learned-response chain."""
import json
from pathlib import Path

import benchlib as b

root=b.ROOT/'service/screen-retention-01'
folder=root/'02-retention/gateway'
rows=b.a.read(folder/'requests-audited.json')
analysis=b.a.read(folder/'analysis.json')
life=analysis['cache_after']['semantic_l3']['lifecycle']
wrong=[row for row in rows if row['wrong_reuse']]
assert len(wrong)==1
bad=wrong[0]
sources=[row for row in rows if row['sequence']<bad['sequence'] and row['answer']==bad['answer']]
assert len(sources)==1
ids={bad['gateway_request_id'],sources[0]['gateway_request_id']}
logs={}
for line in (folder/'instance/gateway.log').open(encoding='utf-8'):
    try:record=json.loads(line)
    except ValueError:continue
    if record.get('request_id') in ids:
        logs[record['request_id']]={key:record.get(key) for key in ('semantic_reason','semantic_query_ms','cache_status','cache_stored','request_execution_selected_outcome')}
wall_begin=min(row['http_start_ns'] for row in rows)/1e6
wall_end=max(row['http_end_ns'] for row in rows)/1e6
shutdown=[]
for line in (folder/'instance/gateway.log').open(encoding='utf-8'):
    try:record=json.loads(line)
    except ValueError:continue
    if record.get('msg')=='semantic_shutdown_drained':shutdown.append(record)
b.save(root/'FAILURE-ANALYSIS.json',dict(
    conclusion='Candidate rejected before parameter ranking. One wrong reuse and unhealthy heat persistence; no eviction measured.',
    binary_sha256=b.a.read(root/'protocol.json')['gateway_sha256'],
    failed_checks={key:value for key,value in analysis['checks'].items() if not value},
    actual_window=dict(start_unix_ms=wall_begin,end_unix_ms=wall_end,
        basis='Native HTTP trace wall anchors, diagnostic phase alignment; native monotonic times remain the latency/concurrency basis.'),
    lifecycle=life,recovery_grace_expired_in_window=wall_begin<life['recovery_protected_until_ms']<wall_end,
    first_actual_delete=None,HTTP_errors=analysis['groups']['ALL']['errors'],wrong_reuse=1,NEW_reuse=0,
    wrong_sample=bad,prior_identical_origin_answer=sources[0],request_log_fields=logs,
    causal_scope='The exact wrong replay body equals an earlier learned Mock MISS response. That earlier lookup returned lifecycle_mutation. No deletion occurred, so this is not evidence of eviction changing margin. Cache equivalence does not establish correctness of generated Mock text.',
    maintenance_finding='Heat batch RPC is held inside the candidate-publication gate and failures return before eviction planning; observed errors=37, flushes=1, eligible=0, deleted=0, maintenance_busy=471.',
    repair='Move heat persistence outside the query gate and after deletion attempt within the same total work budget. Calibrate smaller configured batches on a new private clone, then use a newly qualified binary for all paired arms.',
    unresolved='The learned-response correctness failure remains open until the original chain and full paired workload pass; do not claim that moving a lock fixes semantic correctness.',
    shutdown=shutdown,health='HTTP completion and worker shutdown passed; correctness and maintenance health failed. All failures retained.'))
state=b.a.read(b.ROOT/'search-state.json')
state.update(phase='REPAIR_BEFORE_REAL_RANKING',best_profile=None,
    completed=state['completed']+['Expanded 540 weighted coarse screen and controls across eight scenarios',
        '1446 joint refinement and 3044 finer/boundary weighted policies screened',
        'Two full-pool G0 arms and one tuning G0 arm complete; no wrong reuse; paged warm ready once/zero errors',
        'Instrumented M8 RPC/timeline v2 full regression/build/structure and targeted race passed',
        'First real retention candidate stopped: one wrong learned-response reuse, heat errors37, actual deletes0; evidence preserved'],
    pending=['Validate heat-gate/starvation repair and calibrate maintenance batches',
        'Resolve/retest learned-response correctness chain',
        'Real G0/retention/middle/small paired comparisons with actual maintenance',
        'Gref, memo-only and combination isolation',
        'Real local refinement, legal-boundary and two plateau rounds',
        'Auxiliary-parameter sensitivity, independent repeats, heldout and full-pool ABBA',
        'Required cross-module end-to-end checks, final decision/profile/report'],
    next_action='Respect route task exclusive performance window; use light source/log analysis and prepare regressions. After release: directed/full/race checks, private batch probe, requalify, repeat stopped candidate with matched G0.',
    current_adopted='G0; all experimental new features remain default off',
    source_state='After v2 archive, additional repair edits exist and are not yet tested or used in any service run')
(b.ROOT/'search-state.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(dict(phase=state['phase'],wrong=1,heat_errors=37,deletes=0,recovery_in_window=wall_begin<life['recovery_protected_until_ms']<wall_end)))
