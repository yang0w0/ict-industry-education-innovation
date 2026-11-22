"""Read-only attribution of exposed engineering metadata, never answer/GT rules."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--routing-root',type=Path,required=True)
args=parser.parse_args()
route=args.routing_root.resolve()
public=route/'analysis/slow-new-gap'
public_summary=json.loads((public/'summary.json').read_text(encoding='utf-8-sig'))
target=public_summary['target_ms']
with (public/'requests.csv').open(encoding='utf-8-sig',newline='') as f:slow_new_records=list(csv.DictReader(f))
slow_new={(r['arm'],r['gateway_id']) for r in slow_new_records}
slow_nodes={arm:{r['node'] for r in slow_new_records if r['arm']==arm} for arm in ['06-R1','07-R1']}
sources=[public/'summary.json',public/'requests.csv']
all_rows=[]; selected=[]; duplicate_native=[]; duplicate_gateway=[]; missing=[];config_bindings={}
seen_global=set()
metadata=['semantic_reason','semantic_query_ms','semantic_query_observed','request_execution_stage1_verdict','request_execution_lookup_abandoned','request_execution_lookup_joined','request_execution_discarded_lookup_hit','request_execution_discarded_lookup_panic','request_execution_selected_outcome','request_execution_lookup_finished_elapsed_ns','semantic_overlap_do_return_elapsed_ns','gateway_dispatch_started_elapsed_ms','cache_stored','request_execution_semantic_writeback_skipped','semantic_stage1_candidate_count','semantic_candidate_count','semantic_rerank_candidates','semantic_score','semantic_margin','l3_trace']
for arm in ['06-R1','07-R1']:
 base=route/'runs/combination-target-01'/arm/'gateway'
 req=base/'requests-audited.json';log=base/'instance/gateway.log';sources.extend([req,log])
 config=base/'instance/config.json';sources.append(config)
 cfg=json.loads(config.read_text(encoding='utf-8-sig'))['cache']['l3']
 config_bindings[arm]={'reuse_shadow_enabled':cfg.get('reuse_shadow',{}).get('enabled'),'reuse_shadow_mode':cfg.get('reuse_shadow',{}).get('mode'),'answer_guard':cfg.get('answer_guard'),'stage1':cfg.get('stage1')}
 # Engineering request files are already exposed. Only the whitelisted
 # identity/cohort/protocol/timing fields below enter this diagnostic.
 records=json.loads(req.read_text(encoding='utf-8-sig'))
 gateways={}
 with log.open(encoding='utf-8-sig') as f:
  for line in f:
   try:g=json.loads(line)
   except ValueError:continue
   if not g.get('request_id') or g.get('path')!='/v1/chat/completions' or 'cache_status' not in g or 'status' not in g:continue
   rid=g['request_id']
   if rid in gateways:duplicate_gateway.append({'arm':arm,'request_id':rid})
   gateways[rid]={k:g[k] for k in ['request_id','backend_id','cache_status','cache_layer','status',*metadata] if k in g}
 seen=set()
 for r in records:
  rid=r.get('gateway_request_id')
  if rid in seen:duplicate_native.append({'arm':arm,'request_id':rid});continue
  seen.add(rid)
  if rid in seen_global:duplicate_native.append({'arm':arm,'request_id':rid,'cross_arm':True})
  seen_global.add(rid)
  if not r.get('success') or r.get('native_ttft_ms') is None:continue
  g=gateways.get(rid)
  if g is None:missing.append({'arm':arm,'request_id':rid})
  row={k:r.get(k) for k in ['gateway_request_id','client_request_id','cohort','cache_status','cache_layer','native_ttft_ms','http_status','success','cancelled','done','finish','invalid_sse_packets']}
  row.update(arm=arm,over_target=r['native_ttft_ms']>target,in_slow_new_subset=(arm,rid) in slow_new,gateway=g)
  all_rows.append(row)
  if row['over_target'] and not row['in_slow_new_subset'] and r.get('cohort')=='REPEAT' and r.get('cache_status')=='MISS' and g and g.get('backend_id') in slow_nodes[arm]:selected.append(row)
assert len(all_rows)==public_summary['n']
assert sum(r['over_target'] for r in all_rows)==public_summary['over_target']
assert sum(r['in_slow_new_subset'] for r in all_rows)==public_summary['slow_new_dispatch_over']
assert len(selected)==161,('changed exposed engineering denominator',len(selected))
assert not duplicate_native and not duplicate_gateway and not missing
reason_counts=Counter((r['gateway'] or {}).get('semantic_reason','UNKNOWN') for r in selected)
coverage={k:sum(k in (r['gateway'] or {}) for r in selected) for k in metadata}
out=root/'engineering-repeat-miss';out.mkdir(exist_ok=True)
result={'status':'READ_ONLY_SAME_ID_METADATA_RECOMPUTED','successful_requests':len(all_rows),'over_target':sum(r['over_target'] for r in all_rows),'target_ms':target,'slow_new_subset':len(slow_new),'remaining_over_target':sum(r['over_target'] and not r['in_slow_new_subset'] for r in all_rows),'slow_repeat_miss_denominator':len(selected),'dedup_key':'global gateway_request_id (arm also retained)','duplicate_native':duplicate_native,'duplicate_gateway':duplicate_gateway,'unmatched':missing,'final_reasons':dict(reason_counts),'by_arm':dict(Counter(r['arm'] for r in selected)),'observability_field_counts':coverage,'stage1_verdicts':dict(Counter(str(r['gateway'].get('request_execution_stage1_verdict','UNKNOWN')) for r in selected)),'lookup_abandoned':dict(Counter(str(r['gateway'].get('request_execution_lookup_abandoned','UNKNOWN')) for r in selected)),'actual_l3_put_observations':None,'candidate_presence_and_qualification':'UNKNOWN unless an explicit per-request candidate/trace field is present; final reason is not a candidate inventory','recoverable_hit_count':None,'answer_and_GT_used':False,'sources_sha256':{p.relative_to(route).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},'scope':'exposed historical engineering batch, not blind evaluation, online selection, or a counterfactual speedup claim'}
result['config_bindings']=config_bindings
result['cache_stored_flags']=dict(Counter(str(r['gateway'].get('cache_stored','UNKNOWN')) for r in selected))
result['cache_stored_scope']='M11 confirms exact complete response Store/Complete only; not proof of semantic worker Put'
result['lookup_joined']=dict(Counter(str(r['gateway'].get('request_execution_lookup_joined','UNKNOWN')) for r in selected))
result['discarded_lookup_hit']=dict(Counter(str(r['gateway'].get('request_execution_discarded_lookup_hit','UNKNOWN')) for r in selected))
(out/'requests-metadata.json').write_text(json.dumps(selected,indent=2),encoding='utf-8')
(out/'SUMMARY.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({k:result[k] for k in ['successful_requests','over_target','slow_new_subset','remaining_over_target','slow_repeat_miss_denominator','final_reasons','by_arm','stage1_verdicts','lookup_abandoned','observability_field_counts']},indent=2))
