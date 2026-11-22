"""Small owned offline collector-overhead microbenchmark; not AIPerf/load evidence."""
from pathlib import Path
import json,logging,os,shutil,statistics,tempfile,time
from unittest.mock import patch
from test_phase_log_tap_v1 import BASE,module,native_messages

def main():
 parent=BASE/'phase-log-tap-v1/benchmark-fixtures';parent.mkdir(exist_ok=True)
 root=Path(tempfile.mkdtemp(prefix='offline-',dir=parent)).resolve();previous=logging.getLogRecordFactory();taps=[];messages=native_messages();logger=logging.getLogger('PhaseRunner');saved=(list(logger.handlers),logger.level,logger.propagate);logger.handlers=[logging.NullHandler()];logger.setLevel(25);logger.propagate=False
 results=[]
 try:
  for index in range(5):
   artifact=root/f'trial-{index}'/'artifacts';artifact.mkdir(parents=True);m=module()
   logging.setLogRecordFactory(previous);begin=time.perf_counter_ns()
   for text in messages:logger.log(25,text)
   baseline=time.perf_counter_ns()-begin
   begin=time.perf_counter_ns()
   with patch.dict(os.environ,{m.ENV:'1'}):tap=m.install(artifact)
   setup=time.perf_counter_ns()-begin;taps.append(tap)
   begin=time.perf_counter_ns()
   for text in messages:logger.log(25,text)
   captured=time.perf_counter_ns()-begin
   results.append({'trial':index,'baseline_three_NullHandler_calls_ns':baseline,'tap_three_full_calls_including_durable_row_and_status_ns':captured,'difference_ns':captured-baseline,'tap_install_excluding_module_import_ns':setup,'status_primary_overhead_ns':tap.overhead_sum})
  # Filter-only cost uses non-PhaseRunner native-style records, no tap file writes.
  noise=logging.getLogger('aiperf.metrics.fixture');noise_saved=(list(noise.handlers),noise.level,noise.propagate);noise.handlers=[logging.NullHandler()];noise.setLevel(30);noise.propagate=False
  filter_trials=[]
  try:
   wrapped=logging.getLogRecordFactory()
   for iteration in range(2):
    for mode,factory in ([('baseline',previous),('tap',wrapped)] if iteration==0 else [('tap',wrapped),('baseline',previous)]):
     logging.setLogRecordFactory(factory);begin=time.perf_counter_ns()
     for _ in range(20000):noise.warning('constant nonphase fixture message')
     elapsed=time.perf_counter_ns()-begin;filter_trials.append({'iteration':iteration,'mode':mode,'records':20000,'total_ns':elapsed,'ns_per_call':elapsed/20000})
  finally:noise.handlers,noise.level,noise.propagate=noise_saved
  result={'schema':'phase_log_tap_offline_overhead_v1','synthetic_fixture_only':True,'HTTP_or_native_profile_started':False,'trials':results,'filter_trials':filter_trials,'median_three_event_difference_ns':statistics.median(r['difference_ns'] for r in results),'maximum_three_event_difference_ns':max(r['difference_ns'] for r in results),'limitations':['NullHandler baseline isolates collector increment and is not a production logger benchmark.','Phase formatter messages use real native models but artificial fixedcounts/timestamps. No model token or HTTPthroughput result.','Primary self-reported runtime timing excludes final status write; whole-call values here include status fsync.','Module import/cold spawn cost and loaded-client timing impact are unmeasured; all samples reported, no best-run selection.']}
  output=BASE/'phase-log-tap-v1/overhead.json'
  with output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
  print(json.dumps(result))
 finally:
  logging.setLogRecordFactory(previous);logger.handlers,logger.level,logger.propagate=saved
  for tap in taps:
   for f in (tap.stream,tap.status_stream):
    if f is not None:f.close()
  if root==parent.resolve() or parent.resolve() not in root.parents or not parent.resolve().is_relative_to(BASE):raise RuntimeError('Unsafe owned benchmark cleanup')
  module().reject_reparse(root);shutil.rmtree(root)
if __name__=='__main__':main()
