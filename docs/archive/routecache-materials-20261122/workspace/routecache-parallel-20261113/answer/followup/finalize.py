"""Offline completion audit of the one authorized development run."""
import collections
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

root=Path(__file__).resolve().parent
run=root/'runs/20261113-174915'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
receipt=json.loads((run/'RESULT.json').read_text())
assert receipt['exit_code']==0 and receipt['rows']==304
assert sha(run/'observations.json')==receipt['observations_sha256']
assert sha(run/'go-test.log')==receipt['log_sha256']
for n,h in receipt['source_sha256'].items():assert sha(root/'source'/n)==h,n
with zipfile.ZipFile(receipt['baseline']['source_zip']) as z:
    assert len(z.namelist())==829
    for n in z.namelist():assert hashlib.sha256(z.read(n)).hexdigest()==receipt['source_sha256'][n],n
rows=json.loads((run/'observations.json').read_text(encoding='utf-8'))
counts=collections.Counter(r['kind'] for r in rows)
assert counts=={'effective_options':8,'seed':32,'query':128,'direct_injection_control':128,'publication_control':1,'publication_after_worker':1,'reuse_review_control':3,'reuse_review_negative':3},counts
def key(r):
    return (r['kind'],r.get('fixture'),r.get('embedding'),r.get('guard'),r.get('reset',r.get('fresh_instance_per_seed')),r.get('query_type'),r.get('variant'))
assert len({key(r) for r in rows})==304
seed=[r for r in rows if r['kind']=='seed']
allowed=[r for r in seed if r['admission']['Allowed']]
assert len(allowed)==24
for s in seed:
    if s['admission']['Allowed']:
        assert s['actual_puts']==s['semantic_store_counter_delta']==1 and s['readback_complete_response'] and s['exact_cache_hit']
        assert s['index_after']['ready'] and s['index_after']['entries']>s['index_before']['entries']
    else:assert s['actual_puts']==0 and not s['exact_cache_hit']
query=[r for r in rows if r['kind']=='query']
injected=[r for r in rows if r['kind']=='direct_injection_control']
assert all(q['hit']==d['hit'] for q,d in zip(query,injected))
negative=[r for r in rows if r['kind'] in ('query','direct_injection_control') and r['query_type'] in ('negative','tenant')]+[r for r in rows if r['kind']=='reuse_review_negative']
assert len(negative)==131 and not any(r['hit'] for r in negative)
answers={r['fixture']:r['answer'] for r in seed}
for q in query:
    if q['hit']:
        assert q['layer']=='L3'
        value=json.loads(q['visible_cache_response'])
        assert value['choices'][0]['message']['content']==answers[q['fixture']]
pub=next(r for r in rows if r['kind']=='publication_control')
after=next(r for r in rows if r['kind']=='publication_after_worker')
assert pub['admission']['Allowed'] and pub['queued']==1 and pub['actual_puts']==0 and not pub['hit']
assert after['actual_puts']==1 and after['hit'] and after['layer']=='L3' and after['index']['ready']
review={r['variant']:r for r in rows if r['kind']=='reuse_review_control'}
assert review['complete_equivalent']['reason']=='reuse_verified' and review['complete_equivalent']['hit']
assert review['complete_unknown']['reason']=='reuse_unknown' and not review['complete_unknown']['hit']
unsupported=review['unsupported_answer']
assert unsupported['reason']=='reuse_unproved' and unsupported['reviews_sent']==0 and unsupported['review_stats']['unsupported_answer']==1
for path in [root/'performance-window.json',root.parent/'performance-window.json']:
    assert json.loads(path.read_text())['state']=='RELEASED'
out=root/'delivery';out.mkdir(exist_ok=True)
test='internal/cache/answer_followup_diagnostic_test.go'
shutil.copyfile(run/'answer_followup_diagnostic_test.go',out/'answer_followup_diagnostic_test.go')
assert sha(out/'answer_followup_diagnostic_test.go')==receipt['source_sha256'][test]
content=(out/'answer_followup_diagnostic_test.go').read_text(encoding='utf-8')
patch=f'diff --git a/{test} b/{test}\nnew file mode 100644\n'+''.join(difflib.unified_diff([],content.splitlines(keepends=True),fromfile='/dev/null',tofile='b/'+test))
(out/'diagnostic-tests.patch').write_text(patch,encoding='utf-8',newline='\n')
summary=json.loads((run/'SUMMARY.json').read_text(encoding='utf-8'))
events=[]
for i,r in enumerate(rows):
    events.append({'event_id':hashlib.sha256(json.dumps(key(r),ensure_ascii=False).encode()).hexdigest(),'raw_row':i,'kind':r['kind'],'question_sha256':hashlib.sha256(r.get('query',r.get('source','')).encode()).hexdigest() if ('query' in r or 'source' in r) else None})
(out/'EVENT-INDEX.json').write_text(json.dumps(events,indent=2),encoding='utf-8')
result={'status':'DEVELOPMENT_ATTRIBUTION_COMPLETE','run':str(run.relative_to(root)).replace('\\','/'),'baseline_source_zip_sha256':receipt['baseline']['sha256'],'production_files_unchanged':829,'tested_source_files':830,'added_test_sha256':receipt['source_sha256'][test],'diagnostic_patch_sha256':sha(out/'diagnostic-tests.patch'),'go_binary_sha256':receipt['go_binary_sha256'],'go_exit':0,'go_seconds':receipt['seconds'],'observations':dict(counts),'seed_admission_allowed':24,'seed_denominator':32,'matrix_actual_interface_put_readback_index_and_exact_hits':24,'matrix_worker_L3_hits':sum(q['hit']for q in query),'matrix_injected_L3_hits':sum(q['hit']for q in injected),'hard_negative_checks':131,'hard_negative_hits':0,'worker_single_seed_hit_outcome_differences':0,'worker_single_seed_reason_differences':len(summary['worker_vs_single_injection_differences']),'publication_before_after_proved':True,'review_controls_proved':True,'source_unchanged_after_execution':True,'window_returned':True,'scope':'Development functional probe only; in-memory store interface and controlled HTTP models, no real Qdrant/BGE/HTTP gateway/performance or private blind data','limits':['Old private 54 missing_slot cannot be assigned one concrete slot without disallowed per-item evidence','Historical 158 reuse_unproved candidate qualification/recoverable count remain UNKNOWN','Unsupported natural-language/output forms are product coverage boundaries; root M8 owner retains production changes','This baseline v7 probe does not validate current root v11/vNext product repair','Schema-only L2 TTL fixture response is not a measurement of actual configured cache TTL','No full native D/G TTFT/TPOT result']}
(root/'RESULT.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
evidence=[run/'FROZEN.json',run/'RESULT.json',run/'observations.json',run/'go-test.log',run/'SUMMARY.json',run/'LAUNCH-ENVIRONMENT.json',run/'GRANT.json',root/'WINDOW-CONSUMED-01.json',root/'WINDOW-RETURN-01.md',root/'engineering-repeat-miss/SUMMARY.json',root/'engineering-repeat-miss/DERIVED-SOURCE-UPDATE.json',root/'RESULT.json',out/'diagnostic-tests.patch',out/'answer_followup_diagnostic_test.go',out/'EVENT-INDEX.json']
(out/'FILES-SHA256.json').write_text(json.dumps({str(p.relative_to(root)).replace('\\','/'):sha(p)for p in evidence},indent=2),encoding='utf-8')
print(json.dumps({k:result[k]for k in ['status','go_exit','go_seconds','seed_admission_allowed','seed_denominator','matrix_actual_interface_put_readback_index_and_exact_hits','matrix_worker_L3_hits','hard_negative_checks','hard_negative_hits','worker_single_seed_reason_differences','added_test_sha256','diagnostic_patch_sha256']},indent=2))
