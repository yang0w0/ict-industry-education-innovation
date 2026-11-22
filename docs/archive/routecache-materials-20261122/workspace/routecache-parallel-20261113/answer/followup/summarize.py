import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--run',type=Path,required=True)
args=parser.parse_args()
run=args.run.resolve()
receipt=json.loads((run/'RESULT.json').read_text())
assert hashlib.sha256((run/'observations.json').read_bytes()).hexdigest()==receipt['observations_sha256']
rows=json.loads((run/'observations.json').read_text(encoding='utf-8'))
seeds=[r for r in rows if r['kind']=='seed']
queries=[r for r in rows if r['kind']=='query']
injected=[r for r in rows if r['kind']=='direct_injection_control']
def count(values,key):return dict(sorted(Counter(str(v.get(key)) for v in values).items()))
groups=[]
for embedding in sorted({r['embedding'] for r in seeds}):
 for guard in [False,True]:
  s=[r for r in seeds if r['embedding']==embedding and r['guard']==guard]
  q=[r for r in queries if r['embedding']==embedding and r['guard']==guard]
  groups.append({'embedding':embedding,'guard':guard,'seed_observations':len(s),'admission_allowed':sum(r['admission']['Allowed'] for r in s),'actual_puts':sum(r['actual_puts'] for r in s),'exact_layer_hits':sum(r['exact_cache_hit'] for r in s),'index_ready_after':sum(r['index_after']['ready'] for r in s),'query_observations':len(q),'query_reasons':count(q,'reason'),'hard_negative_hits':sum(r['hit'] for r in q if r['query_type'] in ('negative','tenant'))})
by_fixture=[]
for fixture in sorted({r['fixture'] for r in queries}):
 for embedding in sorted({r['embedding'] for r in queries}):
  for guard in [False,True]:
   for kind in ['same_text_l3','paraphrase','negative','tenant']:
    q=[r for r in queries if r['fixture']==fixture and r['embedding']==embedding and r['guard']==guard and r['query_type']==kind]
    by_fixture.append({'fixture':fixture,'embedding':embedding,'guard':guard,'query_type':kind,'n':len(q),'hits':sum(r['hit'] for r in q),'reasons':count(q,'reason'),'task_relation_unknown':sum(r['task_relation_unknown'] for r in q),'cache_layer_unknown':sum(r['cache_layer_unknown'] for r in q),'direct_slot_mismatch_codes':count(q,'direct_slot_mismatch_code'),'question_fact_mismatch_codes':count(q,'question_fact_mismatch_code')})
comparisons=[]
for q,d in zip(queries,injected):
 assert all(q[k]==d[k] for k in ['fixture','query_type','embedding','guard','reset'])
 if (q['hit'],q['reason'])!=(d['hit'],d['reason']):comparisons.append({'fixture':q['fixture'],'query_type':q['query_type'],'embedding':q['embedding'],'guard':q['guard'],'reset':q['reset'],'worker_hit':q['hit'],'worker_reason':q['reason'],'injected_hit':d['hit'],'injected_reason':d['reason']})
result={'scope':'own public development, not independent holdout or deployed model acceptance','run':str(run),'go_exit':receipt['exit_code'],'groups':groups,'by_fixture':by_fixture,'worker_vs_single_injection_differences':comparisons,'publication_controls':[r for r in rows if r['kind'].startswith('publication_')],'all_829_production_files_match_v7':receipt['production_files_match_v7'],'unknowns':['Private holdout per-question task_relation values','Production Qdrant persistence and BGE recall','Actual HTTP origin fallback correctness/performance']}
result['reuse_review_controls']=[r for r in rows if r['kind'].startswith('reuse_review_')]
(run/'SUMMARY.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'go_exit':result['go_exit'],'groups':groups,'worker_vs_single_injection_differences':len(comparisons)},indent=2))
