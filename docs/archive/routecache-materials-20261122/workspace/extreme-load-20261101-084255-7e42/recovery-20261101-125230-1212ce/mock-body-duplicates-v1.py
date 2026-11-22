import csv,json,hashlib,pathlib,collections
D=pathlib.Path(__file__).resolve().parent
OWNER=D/'ownership-mock-body-duplicates-v1.json'
RUN=D.parent/'batches/f1-l3-low-r1-o/run'
PLAN=RUN.parent/'plan.json'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
owner=json.loads(OWNER.read_text(encoding='utf8'))
for path,digest in owner['inputs_sha256'].items():
 if sha(pathlib.Path(path))!=digest: raise ValueError('bound input changed')
plan=json.loads(PLAN.read_text(encoding='utf8')); argv=plan['mock_argv']; node=argv[argv.index('-node-id')+1]
if node!='mock-a': raise ValueError('unexpected node')
audit=json.loads((RUN/'source-audit.json').read_text(encoding='utf8'))
if not audit['evidence_valid']: raise ValueError('source audit invalid')
vocab=('这是','用于','压测','的','模拟','输出','内容。')
contents=collections.Counter(); phase_reports={}; joined_all=set(); backend_counts=collections.Counter()
for phase in ('source','warmup','formal'):
 traces=[json.loads(s) for s in (RUN/phase/'trace.jsonl').read_text(encoding='utf8').splitlines()]
 trace_groups=collections.defaultdict(list)
 for t in traces:trace_groups[int(t['i'])].append(t)
 with (RUN/phase/'requests.csv').open(encoding='utf8',newline='') as f: rows=list(csv.DictReader(f))
 row_groups=collections.defaultdict(list)
 for row in rows:row_groups[int(row['trace_index'])].append(row)
 duplicate_trace=sum(len(v)-1 for v in trace_groups.values() if len(v)>1)
 duplicate_rows=sum(len(v)-1 for v in row_groups.values() if len(v)>1)
 missing_csv=sum(1 for key in trace_groups if key not in row_groups); extra_csv=sum(1 for key in row_groups if key not in trace_groups)
 reasons=collections.Counter(); selected=0
 for idx,group in row_groups.items():
  if len(group)!=1 or len(trace_groups.get(idx,[]))!=1:
   reasons['ambiguous_or_missing_trace']+=len(group);continue
  row=group[0]; trace=trace_groups[idx][0]
  if row['kind']!=trace['kind'] or row['request_id'] in joined_all:
   reasons['identity_or_kind_mismatch']+=1;continue
  joined_all.add(row['request_id'])
  if row['cache_status']!='MISS': reasons['not_miss']+=1;continue
  if row['terminal_class']!='success' or row['status_code']!='200' or row['response_complete']!='true':reasons['not_complete_success']+=1;continue
  if row['output_units_valid']!='true':reasons['units_not_valid']+=1;continue
  try: units=int(row['completion_tokens'])
  except (ValueError,TypeError):reasons['units_invalid']+=1;continue
  if not 20<=units<=80:reasons['units_outside_frozen_range']+=1;continue
  if row['backend_id']!=node:reasons['unexpected_backend']+=1;continue
  prompt=trace['prompt']; text=f'[mock:{node}] 针对「{prompt[:40]}」的回答：'+''.join(vocab[(i-1)%len(vocab)] for i in range(1,units))
  contents[text]+=1;selected+=1; backend_counts[node]+=1
 phase_reports[phase]={'planned_trace_rows':len(traces),'csv_rows':len(rows),'duplicate_trace_indices':duplicate_trace,'duplicate_csv_indices':duplicate_rows,'trace_indices_missing_csv':missing_csv,'csv_indices_missing_trace':extra_csv,'selected':selected,'excluded':dict(reasons)}
counts=collections.Counter(contents.values())
result={'schema':'offline_mock_content_duplicate_v1','input_hashes':owner['inputs_sha256'],'owner_sha256':sha(OWNER),'script_sha256':sha(pathlib.Path(__file__)),'phase_denominators':phase_reports,'selected_total':sum(contents.values()),'unique_exact_content':len(contents),'duplicate_groups':sum(c for size,c in counts.items() if size>1),'rows_in_duplicate_groups':sum(size*c for size,c in counts.items() if size>1),'duplicate_group_size_histogram':{str(k):v for k,v in sorted(counts.items()) if k>1},'audit_evidence_valid':audit['evidence_valid'],'assumptions':['Current reviewed Mock source is equivalent to actual binary; audited actual requests are singleton user with trace prompt as final string content','MISS/complete/units CSV rows correctly reflect audited origin and no hidden cross-request identity ambiguity','Exact assistant content only; not whole response JSON or encoded SSE'],'limitations':['Not evidence a duplicate was written, acknowledged, retained, recalled, compared or incorrectly rejected','Cannot establish candidate pairs, source identity, noncaptured writers or real production model behavior','No raw capture, ledger or logs opened; no services or requests']}
print(json.dumps(result,ensure_ascii=False,sort_keys=True))
