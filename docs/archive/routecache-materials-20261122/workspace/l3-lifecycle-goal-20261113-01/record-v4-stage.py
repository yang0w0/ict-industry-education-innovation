"""Record the healthy diagnostic without promoting a regressed policy."""
import json
from collections import Counter

import benchlib as b

root=b.ROOT/'service/screen-retention-03'
summary=b.a.read(root/'measurement-summary.json')
before=b.a.read(root/'01-G0/gateway/requests-audited.json')
after=b.a.read(root/'02-retention/gateway/requests-audited.json')
reference={row['session_id']:row for row in before}
life=summary['arms'][1]['lifecycle']
logs={}
shutdown=[]
for line in (root/'02-retention/gateway/instance/gateway.log').open(encoding='utf-8'):
    try:row=json.loads(line)
    except ValueError:continue
    if row.get('msg')=='request':logs[row['request_id']]=row
    if row.get('msg')=='semantic_shutdown_drained':shutdown.append(row)
phases={}
for row in after:
    if row['cohort']!='REPEAT':continue
    name='before_first_delete' if row['http_start_ns']/1e6<life['first_delete_at_ms'] else 'after_first_delete'
    phase=phases.setdefault(name,dict(n=0,G0_correct_l3=0,C_correct_l3=0,G0_hit_C_miss=0,loss_reasons=Counter()))
    phase['n']+=1
    phase['G0_correct_l3']+=reference[row['session_id']]['correct_l3_hit']
    phase['C_correct_l3']+=row['correct_l3_hit']
    if reference[row['session_id']]['correct_l3_hit'] and not row['correct_l3_hit']:
        phase['G0_hit_C_miss']+=1
        phase['loss_reasons'][logs[row['gateway_request_id']].get('semantic_reason','unknown')]+=1
report=dict(binary_sha256=b.a.read(root/'protocol.json')['gateway_sha256'],
    engineering_state='Functional maintenance repair passed this single diagnostic; candidate parameters NOT adopted.',
    study_design='G0 then C, one diagnostic only; no order reversal/repeat/heldout claim.',
    measured=summary['arms'],phases=phases,shutdown=shutdown,
    coverage=dict(start_unix_ms=min(row['http_start_ns'] for row in after)/1e6,
        end_unix_ms=max(row['http_end_ns'] for row in after)/1e6,
        recovery_protection_until_ms=life['recovery_protected_until_ms'],first_eligible_ms=life['first_eligible_at_ms'],
        first_delete_ms=life['first_delete_at_ms'],deleted=life['deleted_groups'],
        final_groups=life['groups'],capacity=35000,low_target_groups=27650,low_watermark_reached=False),
    unresolved=['General answer trust boundary remains open; original destination request conservatively fell back in this diagnostic.',
        'Some hit losses precede deletion; do not attribute all extra origins to removed vectors.',
        'D quotas were constrained by scheduling work window; actual low waterline not reached.',
        'Physical reclamation, deleted-entry reaccess and long steady-state behavior need separate verification.'])
b.save(root/'STAGE-RECEIPT.json',report)
state=b.a.read(b.ROOT/'search-state.json')
state.update(phase='ANSWER_TRUST_AND_GATE_REPAIR',goal_status='active',best_profile=None,current_adopted='G0; no experimental eviction/memo configuration adopted',
    completed=state['completed']+['v3 actually deleted1776 groups but failed maintenance/queue health; retained',
        'v4 scheduling-window, heat-gate, Reset-generation and RPC-query instrumentation passed full checks08 and race04',
        'v4 G0/C diagnostic passed correctness and health; actual3920 deletions, zero maintenance errors, queue0, normal join in0.5021ms',
        'v4 retention configuration observed lower correct reuse/RPS and higher P99/CPU/ITL; not adopted',
        'Archive-bound v1/v4 source and portable patch exports reproduced all818/820 source SHA after explicit newline restoration'],
    pending=['Close learned-answer trust boundary with original/synonym/negative/valid-origin regressions',
        'Reduce profile-publication query exclusion without weakening cache safety',
        'Long steady-state lifecycle, deleted-entry reaccess and persistence-fault recovery; low waterline must actually bind',
        'Real G0/retention/middle/small and Gref comparisons; memo-only and combination isolation',
        'Joint refinement, applicable boundary checks, two real plateau rounds and auxiliary sensitivity',
        'Audit canonical-problem/template split; freeze fresh independent generalization holdout and GT',
        'Safe dual-instance implementation/validation; shared-collection maintenance remains unsupported',
        'Independent repeated and heldout verification, original-pool ABBA, required full end-to-end checks',
        'Stage handoff updates and final selected profile/report; formal direct D/G40%/30% belongs to integration'],
    next_action='Peer currently owns performance window. Continue light source/answer-boundary analysis and prepare regressions; coordinate next tests before builds/services.',
    implementation_limits=state['implementation_limits']+['One healthy diagnostic does not close answer correctness or establish performance optimum.',
        'Formal minimum is simultaneous P99 -40% and full-request mean TPOT -30% vs contemporaneous direct D; historical proxy B is separate.'])
(b.ROOT/'search-state.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(dict(phases=phases,phase=state['phase'],adopted='G0')))
