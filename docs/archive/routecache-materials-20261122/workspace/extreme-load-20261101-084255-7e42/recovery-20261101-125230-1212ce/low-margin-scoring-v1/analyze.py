"""One bounded offline pass over closed gateway-business gzip; no native/source ledger."""
import gzip, hashlib, json, math, time
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OWNER=Path(__file__).resolve().parent.parent/'ownership-low-margin-scoring-v1.json'
OUT=Path(__file__).resolve().parent/'result.json'
PROJ=ROOT/'b/low-formal-o-projection.json'
RUN=ROOT/'batches/f1-l3-low-r1-o/run'
GZ=RUN/'runtime/logs/gateway-business.log.gz'
RECEIPT=RUN/'native-stack/gateway-log-gzip.json'
RUNTIME=RUN/'runtime-receipt.json'
REVIEW=ROOT/'batches/f1-l3-low-r1-o/independent-review.json'
LEDGER=ROOT/'main/execution-ledger.jsonl'
MAX_DECODED=10*1024*1024; MAX_LINE=2*1024*1024; MAX_LINES=1200; SECONDS=30

def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(65536),b''): h.update(chunk)
 return h.hexdigest()
def read_json(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def finite(x): return type(x) in (float,int) and math.isfinite(x)
def near(a,b): return abs(a-b)<=1e-9*max(1.0,abs(a),abs(b))
def analyze():
 start=time.monotonic(); owner=read_json(OWNER); bindings=owner['input_sha256']
 labels={'projection':PROJ,'gateway_gzip':GZ,'gzip_receipt':RECEIPT,'runtime_receipt':RUNTIME,'review':REVIEW,'execution_ledger':LEDGER}
 hashes={}
 for name,path in labels.items():
  hashes[name]=sha(path)
  if hashes[name]!=bindings[str(path)]: raise ValueError('input_hash_mismatch')
 projection=read_json(PROJ); receipt=read_json(RECEIPT); runtime=read_json(RUNTIME); review=read_json(REVIEW)
 if not (projection.get('experiment_valid') is True and projection.get('capacity_pass') is True and review.get('experiment_valid') is True and review.get('capacity_pass') is True): raise ValueError('review_not_valid')
 if projection['inputs'][str(GZ)]['sha256']!=hashes['gateway_gzip']: raise ValueError('projection_gzip_binding')
 if not (receipt.get('state')=='complete' and receipt.get('all_original_instances_exited') is True and runtime.get('all_original_instances_exited') is True and runtime.get('stack_close',{}).get('all_original_instances_exited') is True): raise ValueError('closure_unproven')
 proofs=[x for x in receipt.get('files',[]) if x.get('label')=='gateway-business']
 if len(proofs)!=1: raise ValueError('gzip_receipt_ambiguous')
 proof=proofs[0]
 if not (proof.get('gzip_sha256')==hashes['gateway_gzip'] and proof.get('decode_crc_eof') is True and proof.get('source_stable') is True and proof.get('parent_write_handles_closed') is True and proof.get('original_exit_code')==0): raise ValueError('gzip_receipt_invalid')
 matches=[x for x in runtime.get('process_exit_evidence',[]) if x.get('label')=='gateway-business']
 original=proof.get('original_instance',{})
 if len(matches)!=1 or matches[0].get('pid')!=original.get('pid') or matches[0].get('creation_filetime')!=original.get('creation_filetime') or matches[0].get('exit_code')!=0: raise ValueError('gateway_exit_identity')
 entries=[json.loads(l) for l in LEDGER.read_text(encoding='utf-8-sig').splitlines() if l.strip()]
 events=[e for e in entries if e.get('name')=='f1-l3-low-r1-o']
 if not all(sum(e.get('event')==name for e in events)==1 for name in ('CELL_PLANNED','CELL_ACTIVATED','CELL_CLOSED')) or next(e for e in events if e.get('event')=='CELL_CLOSED').get('first_failure') is not None: raise ValueError('execution_ledger_invalid')
 rows=projection.get('rows',[])
 if len(rows)!=960 or len({x.get('request_id') for x in rows})!=960 or any(not isinstance(x.get('request_id'),str) or not x['request_id'] for x in rows): raise ValueError('projection_denominator')
 if sum(x.get('kind')=='semantic_rewrite' for x in rows)!=480: raise ValueError('projection_repeat_count')
 def low(row): return any(s.get('stage')=='final' and s.get('reason')=='low_margin' for s in row.get('L3_stages',[]))
 low_rows=[x for x in rows if low(x)]
 if len(low_rows)!=190 or any(x.get('kind')!='semantic_rewrite' or x.get('cache_status')!='MISS' for x in low_rows): raise ValueError('projection_low_margin_count')
 targets={x['request_id']:x for x in rows}; counts=Counter(); hist=Counter(); decoded=hashlib.sha256(); size=lines=0; matched={}; crc_eof=False
 with gzip.open(GZ,'rb') as stream:
  while True:
   if time.monotonic()-start>SECONDS: raise TimeoutError('deadline')
   line=stream.readline(MAX_LINE+1)
   if not line: crc_eof=True; break
   lines+=1; size+=len(line)
   if len(line)>MAX_LINE or lines>MAX_LINES or size>MAX_DECODED: raise ValueError('decode_limit')
   decoded.update(line)
   try: record=json.loads(line)
   except (ValueError,UnicodeDecodeError): counts['non_json_lines']+=1; continue
   if not isinstance(record,dict) or record.get('msg')!='request': continue
   rid=record.get('request_id')
   if rid not in targets: continue
   if rid in matched: raise ValueError('duplicate_request_log')
   matched[rid]=True; row=targets[rid]
   if not low(row): continue
   diag=record.get('l3_diagnostic') or {}; stages=diag.get('stages') or []
   scoring=[s for s in stages if isinstance(s,dict) and s.get('stage')=='scoring']
   if len(scoring)!=1: counts['scoring_missing_or_duplicate']+=1; continue
   sc=scoring[0]; candidates=sc.get('candidates')
   if not isinstance(candidates,list): counts['candidate_batch_missing']+=1; continue
   hist[str(len(candidates))]+=1
   if not candidates: counts['candidate_batch_empty']+=1; continue
   valid=all(isinstance(c,dict) and isinstance(c.get('id'),str) and c['id'] and finite(c.get('fused')) and finite(c.get('semantic')) and finite(c.get('rerank')) for c in candidates)
   if not valid: counts['candidate_shape_invalid']+=1; continue
   if len({c['id'] for c in candidates})!=len(candidates): counts['duplicate_candidate_ids']+=1
   if any(candidates[i]['fused'] < candidates[i+1]['fused'] for i in range(len(candidates)-1)): counts['fused_order_mismatch']+=1
   if sc.get('top1_id')!=candidates[0]['id']: counts['top1_id_mismatch']+=1
   if len(candidates)>1 and sc.get('top2_id')!=candidates[1]['id']: counts['top2_id_mismatch']+=1
   margin=sc.get('margin')
   if not finite(margin): counts['margin_missing_or_invalid']+=1; continue
   if len(candidates)<2: counts['margin_no_second_candidate']+=1; continue
   matching=[i for i,c in enumerate(candidates[1:],1) if near(candidates[0]['fused']-c['fused'],margin)]
   if not matching: counts['margin_difference_no_match']+=1
   elif len(matching)>1: counts['margin_difference_multiple_matches']+=1
   elif matching[0]==1: counts['margin_difference_unique_second']+=1
   else: counts['margin_difference_unique_later']+=1
 if not crc_eof or size!=proof.get('decoded_bytes') or decoded.hexdigest()!=proof.get('decoded_sha256') or proof.get('raw_sha256')!=decoded.hexdigest(): raise ValueError('decoded_crc_or_hash')
 counts['projection_total']=len(rows);counts['projection_repeat']=480;counts['projection_low_margin']=190;counts['matched_formal_logs']=len(matched); counts['missing_formal_logs']=960-len(matched)
 counts['matched_low_margin_logs']=sum(x['request_id'] in matched for x in low_rows);counts['missing_low_margin_logs']=190-counts['matched_low_margin_logs']
 return {'schema':'low_margin_scoring_aggregate_v1','complete':True,'input_sha256':hashes,'decoded_sha256':decoded.hexdigest(),'decoded_bytes':size,'decoded_lines':lines,'crc_eof':crc_eof,'counts':dict(counts),'candidate_count_histogram':dict(hist),'elapsed_seconds':time.monotonic()-start,'scope':'descriptive scoring only; no answer equality, false rejection, source identity or causal inference'}

if __name__=='__main__':
 try: result=analyze()
 except Exception as exc: result={'schema':'low_margin_scoring_aggregate_v1','complete':False,'error_class':type(exc).__name__,'error_code':str(exc) if isinstance(exc,(ValueError,TimeoutError)) and str(exc) in {'input_hash_mismatch','review_not_valid','projection_gzip_binding','closure_unproven','gzip_receipt_ambiguous','gzip_receipt_invalid','gateway_exit_identity','execution_ledger_invalid','projection_denominator','projection_repeat_count','projection_low_margin_count','deadline','decode_limit','duplicate_request_log','decoded_crc_or_hash'} else 'analysis_failed'}
 with OUT.open('x',encoding='utf-8') as f: json.dump(result,f,ensure_ascii=False,indent=2)
