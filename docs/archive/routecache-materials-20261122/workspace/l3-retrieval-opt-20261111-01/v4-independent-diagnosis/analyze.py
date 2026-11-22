"""One-pass post-reveal extraction; no runtime/network/vector/model calls."""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib,json,time

OUT=Path(__file__).resolve().parent; ROOT=OUT.parent
RUN=ROOT/'final-v4-exec2-c64'; DATA=ROOT/'fresh-v4'
started=time.monotonic(); hashes={}
raw=(RUN/'result.json').read_bytes(); hashes['result.json']=hashlib.sha256(raw).hexdigest(); result=json.loads(raw)
positives={r['request_id']:r for r in result['requests'] if r['expected_hit']}
reasons=Counter(); families=defaultdict(Counter); joined={}; duplicates=Counter(); bad=[]
digest=hashlib.sha256(); request_logs=0
with (RUN/'gateway.log').open('rb') as f:
 for line_no,line in enumerate(f,1):
  digest.update(line)
  try: row=json.loads(line)
  except (json.JSONDecodeError,UnicodeDecodeError):
   bad.append({'line':line_no,'sha256':hashlib.sha256(line).hexdigest()});continue
  if row.get('msg')!='request':continue
  request_logs+=1; rid=row.get('request_id'); r=positives.get(rid)
  if r is None:continue
  duplicates[rid]+=1
  reason='HIT' if r['correct_hit'] else row.get('semantic_reason','<missing>')
  reasons[reason]+=1;families[r['family']][reason]+=1
  diagnostic=row.get('l3_diagnostic') or {}; stages=diagnostic.get('stages') or []
  joined[rid]={'record_id':r['record_id'],'request_id':rid,'family':r['family'],'reason':reason,
    'l3_ms':r['l3_ms'],'e2e_ms':r['e2e_ms'],'stage1_verdict':row.get('request_execution_stage1_verdict'),
    'diagnostic_stages':[{k:s.get(k) for k in ('stage','reason','status','verdict','candidate_count','elapsed_ms','error')} for s in stages]}
hashes['gateway.log']=digest.hexdigest()
samples=[]
for family,counts in sorted(families.items()):
 for reason,count in counts.most_common():
  candidates=[r for r in joined.values() if r['family']==family and r['reason']==reason]
  chosen=min(candidates,key=lambda r:r['record_id'])
  samples.append(dict(chosen,group_count=count))
needed={s['record_id'] for s in samples}; by_record={r['record_id']:r for r in joined.values()}
features=defaultdict(Counter); sample_intents=set(); metadata_count=0
digest=hashlib.sha256()
with (DATA/'heldout-queries.jsonl').open('rb') as f:
 for line in f:
  digest.update(line); row=json.loads(line); rid=row.get('record_id')
  if rid not in by_record:continue
  metadata_count+=1; outcome=by_record[rid]; text=row.get('prompt',''); fam=row.get('family',outcome['family'])
  features[fam]['positives']+=1
  for name,seen in {'format_footer': '答复沿用以下格式' in text,'has_newline':'\n' in text,
                    'format_token':'格式' in text,'output_only':any(x in text for x in ('只返回','仅返回','只输出'))}.items():
   if seen: features[fam][name]+=1
  if rid in needed:
   sample=next(s for s in samples if s['record_id']==rid)
   sample['query']={k:row.get(k) for k in ('record_id','intent_id','family','kind','prompt','rule_inputs','split')}
   sample_intents.add(row.get('intent_id'))
hashes['heldout-queries.jsonl']=digest.hexdigest()
profiles=defaultdict(list); digest=hashlib.sha256(); anchor_keys=None
with (DATA/'anchors.jsonl').open('rb') as f:
 for line in f:
  digest.update(line); row=json.loads(line)
  if anchor_keys is None:anchor_keys=list(row)
  if row.get('intent_id') in sample_intents:
   profiles[row['intent_id']].append({k:row.get(k) for k in ('record_id','intent_id','prompt','family','training_variant','augmentation_variant','variant','rule_inputs')})
hashes['anchors.jsonl']=digest.hexdigest()
for s in samples:
 if 'query' in s:s['native_training_questions']=profiles[s['query']['intent_id']]
summary={'purpose':'post-freeze exposed-v4 diagnosis only; no changes or new independent acceptance',
 'hashes':hashes,'request_count':len(result['requests']),'positive_count':len(positives),'joined_positive_count':len(joined),
 'metadata_positive_count':metadata_count,'request_logs':request_logs,'non_json_lines':bad,
 'missing_ids':sorted(set(positives)-set(joined)),'duplicate_ids':{k:v for k,v in duplicates.items() if v!=1},
 'positive_reasons':dict(reasons.most_common()),'positive_reasons_by_family':{k:dict(v.most_common()) for k,v in sorted(families.items())},
 'positive_stage1_by_family':{fam:dict(Counter(r['stage1_verdict'] or '<missing>' for r in joined.values() if r['family']==fam)) for fam in sorted(families)},
 'surface_features_not_parser_diagnostics':{k:dict(v) for k,v in sorted(features.items())},
 'groups':result['groups'],'options':result['options'],'cache_after_semantic':result['cache_after']['semantic_l3'],
 'anchor_schema_keys':anchor_keys,'examples':samples,'extraction_seconds':time.monotonic()-started}
(OUT/'joined-positives.json').write_text(json.dumps(list(joined.values()),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(OUT/'statistics.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert len(joined)==len(positives)==metadata_count and not summary['missing_ids'] and not summary['duplicate_ids']
assert sum(reasons.values())==len(positives)
print(json.dumps({k:summary[k] for k in ('positive_count','joined_positive_count','positive_reasons','positive_reasons_by_family','positive_stage1_by_family','surface_features_not_parser_diagnostics','anchor_schema_keys','extraction_seconds')},ensure_ascii=False,indent=2))
