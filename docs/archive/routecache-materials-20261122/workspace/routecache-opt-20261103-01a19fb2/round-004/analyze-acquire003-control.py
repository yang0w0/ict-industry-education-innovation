"""Closed control-only analysis. No paired acceptance or pressure actions."""
from collections import Counter
import hashlib
import inspect
import json
import math
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
ROOT=BASE/'diagnostic-acquire-003'
BATCH=ROOT/'batches/acquire-control-2ms'
sys.path.insert(0,str(BASE))
import acquire_timeout_diag_verify_v3 as verifier
from evidence_io import open_text

def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def stat(values,total=None):
    values=sorted(v for v in values if type(v) in (int,float) and math.isfinite(v))
    n=len(values)
    return {'n':n,'missing':None if total is None else total-n,'mean':math.fsum(values)/n if n else None,
            'p50':values[math.ceil(n*.50)-1] if n else None,'p99':values[math.ceil(n*.99)-1] if n else None,
            'min':values[0] if n else None,'max':values[-1] if n else None}
def sample(row,key):return metrics[row['client_uuid']].get(key)
def numerical(rows,path):
    values=[]
    for row in rows:
        obj=row
        for part in path:obj=obj.get(part) if isinstance(obj,dict) else None
        values.append(obj)
    return stat(values,len(rows))
def phase(rows):
    result={}
    for name in ('admission','embedding','vector','rerank'):
        objects=[row['semantic_observation'][name] for row in rows]
        entered=[obj for obj in objects if (obj.get('site') if name=='admission' else obj.get('mode') or obj.get('status') or obj.get('caller_ns') is not None)]
        keys=('wait_ns','remaining_ns') if name=='admission' else ('caller_ns','gate_wait_ns','shared_wait_ns','work_ns','remaining_ns')
        result[name]={'entered':len(entered),'eligible_unknown':len(rows)-len(entered),
            'ms':{key:stat([obj[key]/1e6 if type(obj.get(key)) is int else None for obj in entered],len(entered)) for key in keys}}
    return result
def occupancy(rows):
    result={}
    for name in ('workflow','workflow_pool','rerank_pool'):
        objects=[r['semantic_observation'].get(name) for r in rows]
        entered=[o for o in objects if o is not None]
        keys=('selected_limit','active_keys','memo_hit') if name=='workflow' else ('used','limit','continuations')
        result[name]={'observed':len(entered),'unknown':len(rows)-len(entered),
            'fields':{key:{'distribution':dict(Counter(str(o.get(key)) for o in entered)),
                           'numeric':stat([o.get(key) for o in entered],len(entered))} for key in keys}}
    return result
def group(rows,include_occupancy=False):
    tpot=[sample(r,'inter_token_latency') for r in rows]
    result={'requests':len(rows),'cohorts':dict(Counter(r['cohort'] for r in rows)),
            'ttft_ms':stat([sample(r,'time_to_first_token') for r in rows],len(rows)),
            'native_arithmetic_mean_tpot_ms':stat(tpot,len(rows)),
            'ideal_tpot_sum_over8192_ms':math.fsum(v for v in tpot if type(v) in (int,float))/8192,
            'phase':phase(rows)}
    if include_occupancy:result['occupancy']=occupancy(rows)
    return result

# Only the arm iteration is narrowed. Every original closed/count/schema/ID/raw
# check is retained. This does not execute or publish a paired verification.
original=inspect.getsource(verifier.verify_pair)
needle='batches = {role: root / "batches" / ("acquire-" + role) for role in ROLES}'
assert original.count(needle)==1
adapted=original.replace('def verify_pair(', 'def verify_control_only(',1).replace(needle,
    'batches = {role: root / "batches" / ("acquire-" + role) for role in ROLES if role == "control-2ms"}')
adapted_path=HERE/'acquire003-control-reader-adaptation.py'
with adapted_path.open('x',encoding='utf-8') as stream:stream.write(adapted)
scope=dict(vars(verifier));exec(compile(adapted,str(adapted_path),'exec'),scope)
control=scope['verify_control_only'](ROOT,8192)
assert control['passed'],control['issues']
rows=control['arms']['control-2ms']['rows'];assert len(rows)==8192
metrics={}
trace=BATCH/'artifacts/profile_export.jsonl.gz'
with open_text(trace) as stream:
    for line in stream:
        obj=json.loads(line);identity=obj['metadata']['x_request_id'];assert identity not in metrics
        metrics[identity]={key:item.get('value') for key,item in obj['metrics'].items()}
assert len(metrics)==8192 and set(metrics)=={row['client_uuid'] for row in rows}
native=read(BATCH/'artifacts/profile_export_aiperf.json')
assert native['is_complete'] is True and native['error_summary']==[] and native['was_cancelled'] is False
groups={'all':group(rows),'NEW':group([r for r in rows if r['cohort']=='NEW']),
        'REPEAT':group([r for r in rows if r['cohort']=='REPEAT'])}
for site,gate in (('workflow','capacity'),('rerank','acquire_timeout'),('embedding','pool_full'),('workflow','acquired')):
    chosen=[r for r in rows if (r['semantic_observation']['admission']['site'],r['semantic_observation']['admission']['subgate'])==(site,gate)]
    groups[site+'/'+gate]=group(chosen,True)
for label in ('HIT','MISS'):
    groups[label]=group([r for r in rows if r['cache_status']==label])
workflow={}
for selected in (4,1024):
    chosen=[r for r in rows if r['semantic_observation']['workflow'] is not None and r['semantic_observation']['workflow']['selected_limit']==selected]
    workflow[str(selected)]=group(chosen,True)
new=[r for r in rows if r['cohort']=='NEW']
new_phases={}
for name in ('handler_to_dispatch_ns','dispatch_to_first_write_callback_ns','first_to_last_write_callback_ns'):
    vals=[]
    for r in new:
        for attempt in r['segments_ns']['attempts'] or []:
            vals.append(attempt[name]/1e6 if type(attempt.get(name)) is int else None)
    new_phases[name]=stat(vals,len(new))
for name in ('handler_to_finalize_ns','upstream_to_downstream_visible_ns','downstream_visible_to_terminal_ns','terminal_to_finalize_ns'):
    new_phases[name]=stat([r['segments_ns'][name]/1e6 if type(r['segments_ns'].get(name)) is int else None for r in new],len(new))
# Actual same-process monotonic dispatch -> first visible body, per request.
dispatch_first=[]
for r in new:
    obs=r['gateway_observation'];attempts=obs.get('attempts') or [];visible=obs.get('upstream_first_visible')
    begin=attempts[0].get('adapter_dispatch') if attempts else None
    dispatch_first.append((visible['elapsed_ns']-begin['elapsed_ns'])/1e6 if visible is not None and begin is not None else None)
new_phases['dispatch_to_upstream_first_visible_ms']=stat(dispatch_first,len(new))
before=read(BATCH/'native/cache-stats-before.json')['semantic_l3']['slot_observation']
after=read(BATCH/'native/cache-stats-after.json')['semantic_l3']['slot_observation']
assert before['epoch']==after['epoch'] and before['coverage']==after['coverage']=='observer_workers_only'
slots=[]
for old,current in zip(before['classes'],after['classes']):
    assert old['class']==current['class']
    delta={key:current[key]-old[key] for key in ('acquire_calls','hold_started','hold_finished','active','hold_ns')}
    first,last=current['first_acquire_call_elapsed_ns'],current['last_acquire_call_elapsed_ns']
    slots.append({'class':current['class'],'pool':current['pool'],'before':old,'after':current,'delta':delta,
       'finished_lifetime_mean_ms':delta['hold_ns']/delta['hold_finished']/1e6 if delta['hold_finished']>0 else None,
       'observed_call_time_span_seconds':(last-first)/1e9 if first is not None and last is not None else None,
       'first_new_call_elapsed_ns':first if old['acquire_calls']==0 else None,
       'last_new_call_elapsed_ns':last if delta['acquire_calls'] else None,
       'true_capture_window_arrival_rate':None,'unique_RPC_count':None})
hits=sum(r['cache_status']=='HIT' and r['cache_layer']=='L3' for r in rows)
checkpoint=read(ROOT/'checkpoint.json');assert checkpoint['state']=='incomplete' and checkpoint['completed_windows']==1
summary={'scope':'control2ms_complete_only_diagnostic_pair_invalid','pair_accepted':False,'control_scalar_and_ID_raw_validation_passed':True,
    'original_checkpoint_state':checkpoint['state'],'completed_windows':1,'expected_windows':2,
    'control_rows':8192,'groups':groups,'workflow_selected_limit':workflow,'new_same_process_phases_ms':new_phases,
    'semantic_reasons':dict(Counter(r['semantic_reason'] for r in rows)),
    'cache':{'HIT_L3':hits,'MISS':sum(r['cache_status']=='MISS' for r in rows),'REPEAT_real_L3_hit_rate':hits/4096,'NEW_reuse':sum(r['cohort']=='NEW' and r['cache_status'] in ('HIT','MERGED') for r in rows)},
    'slot_same_epoch':after['epoch'],'slot_classes':slots,'control_coverage':control['arms']['control-2ms']['coverage'],
    'inputs':control['inputs'],'native_metrics':{key:value for key,value in native.items() if isinstance(value,dict) and 'unit' in value},'original_verifier_sha256':sha(Path(verifier.__file__)),
    'single_arm_adaptation':{'path':str(adapted_path),'sha256':sha(adapted_path),'change':'Only batches comprehension filters control; paired protocol schema remains frozen; no treatment input is read or accepted'},
    'limits':['Only completecontrol8192 is diagnostic; treatmentresourceStopped remainsinvalid regardless of possible complete output recovery',
      'No paired/baseline performance comparison or old2ms splicing; no P99 subtraction',
      'Null excludes unobserved paths; true0 preserved. Helper/phase segments overlap and are not exclusive parts of TTFT',
      'Hold delta is finished owners complete lifetime, may cross observation boundaries; profile active1 after is right-censored',
      'AcquireCalls are observed helper admission attempts, not requests, completed work or RPCs; first/last are class helper stamps, not client window bounds',
      'Ideal sumTPOT/8192 assumes this subgroup TPOT becomes0 with allother samples unchanged; not a HIT prediction or achievable gain']}
path=ROOT/'control-diagnostic-summary.json'
with path.open('x',encoding='utf-8') as stream:json.dump(summary,stream,ensure_ascii=False,separators=(',',':'));stream.write('\n')
important={key:{'n':groups[key]['requests'],'cohorts':groups[key]['cohorts'],'mean_TTFT':groups[key]['ttft_ms']['mean'],
             'mean_TPOT':groups[key]['native_arithmetic_mean_tpot_ms']['mean'],'ideal_sum_over8192':groups[key]['ideal_tpot_sum_over8192_ms'],
             'occupancy':groups[key].get('occupancy')} for key in ('all','workflow/capacity','rerank/acquire_timeout','embedding/pool_full')}
print(json.dumps({'path':str(path),'sha256':sha(path),'important':important,'slots':[{'class':s['class'],'delta':s['delta'],
       'mean_hold_ms':s['finished_lifetime_mean_ms'],'active_after':s['after']['active'],'call_span_seconds':s['observed_call_time_span_seconds']} for s in slots],
       'cache':summary['cache']},ensure_ascii=False))
