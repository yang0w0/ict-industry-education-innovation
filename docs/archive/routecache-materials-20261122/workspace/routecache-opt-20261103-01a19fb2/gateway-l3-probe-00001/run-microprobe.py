"""Authorized candidate16 functional-only4prime+Stats probe, no NEW/REPEAT/AIPerf."""
import hashlib,json,time
from pathlib import Path
import psutil
import bench
import acquire_timeout_diagnostic_v2 as frozen
from acquire_functional_stack_v3 import FunctionalStackV3
from acquire_timeout_diag_verify_v2 import validate_slot_stats
from storage_inventory import inventory,frozen_roots
from admission import LIMITS,check
from helpers import utc
BASE=Path(__file__).resolve().parent.parent
ROOT=Path(__file__).resolve().parent
PURE_LOAD=200

def bind(path):return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size}
def put(path,value):
 with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def main():
 identity=frozen.verify_identity(ROOT,frozen.ROUND)
 with bench.dispatch_guard('functional-candidate16-fourprime-realStats-no-native'):
  charged=bench.charged();assert charged==31112,charged
  stock=inventory(frozen_roots(BASE/'constraints-audit.json'));projection=(128+176)*1024**2
  verdict=check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],projected_bytes=projection,
   available_memory_bytes=psutil.virtual_memory().available,free_disk_bytes=psutil.disk_usage(BASE.anchor).free,
   charged_seconds=charged,reserved_seconds=14640+PURE_LOAD,candidate_slots_consumed=3,candidate_slot=3)
  if stock['errors'] or not verdict['admitted']:raise RuntimeError('Microprobe fresh resource admission denied:'+repr(verdict))
  put(ROOT/'admission.json',{**verdict,'inventory':stock,'projected_bytes':projection,'new_DB_data_budget_bytes':128*1024**2,
   'pure_load_precharge_seconds':PURE_LOAD,'business_requests':4,'business_request_timeout_seconds':45,'padding_seconds':20,
   'aux_wall_forecast_seconds':2000,'formal_hold_seconds':14640,'source_identity':identity,'at_utc':utc()})
  bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase='functional_fourprime_realStats_microprobe',path=str(ROOT),
   charged_seconds=PURE_LOAD,charged_total_seconds=charged+PURE_LOAD,
   rule='Root explicit4frozen prime requests×45s+20padding; no NEW/REPEAT/AIPerf; failures not refunded; aux startup/GET/close separate')
  stack=None;result={'scope':'candidate16-functional-only-fourprime-real-L3-Stats','started_at_utc':utc(),'passed':False,
   'pure_load_precharge_seconds':PURE_LOAD,'charged_before':charged,'charged_after':bench.charged(),
   'model_Gateway_Mock_Qdrant_source_unchanged':True,'NEW_REPEAT_requests':0,'AIPerf_Popen':False,
   'stack_module':bind(BASE/'acquire_functional_stack_v3.py'),'no_performance_or_formal_claim':True}
  started=time.monotonic()
  try:
   stack=FunctionalStackV3(ROOT,capacity=1024,base_name='nc');stack.set_role('control-2ms')
   stack.start_dependencies()
   loaded=check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],projected_bytes=projection,
    available_memory_bytes=psutil.virtual_memory().available,free_disk_bytes=psutil.disk_usage(BASE.anchor).free,
    charged_seconds=bench.charged(),reserved_seconds=14640,candidate_slots_consumed=3,candidate_slot=3)
   if not loaded['admitted']:raise RuntimeError('Loaded resource floor denied')
   batch=ROOT/'batches/acquire-control-2ms';batch.mkdir(parents=True)
   stack.start_arm('l3',batch,'acquire-control-2ms')
   stack.capture_cache(batch,'before')
   result['before']=bind(batch/'native/cache-stats-before.json')
   prime=stack.prime('l3');result['prime']=prime
   stack.capture_cache(batch,'after')
   result['after']=bind(batch/'native/cache-stats-after.json')
   after=json.loads((batch/'native/cache-stats-after.json').read_text(encoding='utf-8'))
   observation,issues=validate_slot_stats(after)
   result.update(slot_observation=observation,slot_schema_issues=issues,actual_profile_and_slot_facts_not_stub=True)
   result['passed']=prime.get('source_requests')==4 and prime.get('success') is True and not issues and observation is not None
  except Exception as fail:result['failure']=repr(fail)
  finally:
   if stack is not None:
    try:stack.close();result['all_owned_closed']=stack._closed and not stack.live_pids()
    except Exception as fail:result['close_failure']=repr(fail);result['all_owned_closed']=False
    result['processes']=[{k:r.get(k) for k in ('name','pid','create_time','stopped','directory')} for r in stack.processes]
   result['passed']=result['passed'] and result.get('all_owned_closed') is True
   result['finished_at_utc']=utc();result['actual_wall_seconds']=time.monotonic()-started
   result['charged_total_seconds_final']=bench.charged()
   own=inventory([ROOT]);globalstock=inventory(frozen_roots(BASE/'constraints-audit.json'))
   result['final_resource']={'own':own,'global':globalstock,'available_memory_bytes':psutil.virtual_memory().available,'disk_free_bytes':psutil.disk_usage(BASE.anchor).free}
   if own['errors'] or globalstock['errors'] or globalstock['gate_bytes']+176*1024**2>=LIMITS['aggregate_early_bytes']:
    result['passed']=False;result['resource_failure']='inventory/global full reserve'
   put(ROOT/'result.json',result)
  print(json.dumps({'passed':result['passed'],'failure':result.get('failure'),'before':result.get('before'),'after':result.get('after'),
   'prime':result.get('prime'),'all_owned_closed':result.get('all_owned_closed'),'charged':bench.charged(),'receipt':bind(ROOT/'result.json')},ensure_ascii=True))
  if not result['passed']:raise SystemExit(1)
if __name__=='__main__':main()
