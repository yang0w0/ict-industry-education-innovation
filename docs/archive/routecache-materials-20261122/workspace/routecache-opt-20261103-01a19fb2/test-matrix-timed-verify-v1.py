"""Owner tests using tiny synthetic closed artifacts; no native/HTTP/service."""
from pathlib import Path
import copy,gzip,hashlib,json,os,shutil,tempfile,unittest
import matrix_timed_verify_v1 as m
from archive_replace import reject_reparse
BASE=Path(__file__).resolve().parent

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def notice(cap=4,duration=60,issued=3,completed=3,cancelled=0,errors=0):
 return f'Phase profiling (profiling) started | target: {cap} requests, {duration}s duration\nPhase profiling (profiling) sending complete | sent={issued}, completed={completed}, in_flight=0\nPhase profiling (profiling) complete | completed={completed}, cancelled={cancelled}, errors={errors} | elapsed=60.1s\n'

class NoticeRules(unittest.TestCase):
 def test_odd_whole_issue_counts_and_ANSI_multiline(self):
  r=m.notices('\x1b[32m'+notice().replace('sending complete','sending\n complete')+'\x1b[0m',4)
  self.assertEqual((r['issued'],r['completed_including_errors'],r['duration_seconds']),(3,3,60))
 def test_missing_duplicate_wrongduration_and_cancel_grace_reject(self):
  for text in [notice().split('\n',1)[1],notice()+notice(),notice(duration=600),notice()+'grace_period_timeout=True']:
   with self.subTest(text=text):
    with self.assertRaises(ValueError):m.notices(text,4)
 def test_actual_official_formatter_index_sessions_and_duration_timeout(self):
  from aiperf.common.models import CreditPhaseStats
  from aiperf.timing.phase.runner import PhaseRunner
  stats=CreditPhaseStats(phase='profiling',phase_index=0,profiling_index=0,phase_name='profiling',phase_kind='profiling',
   start_ns=1000000000,sent_end_ns=61000000000,requests_end_ns=61100000000,
   total_expected_requests=4,expected_duration_sec=60,requests_sent=3,requests_completed=3,requests_cancelled=0,request_errors=0,
   final_requests_sent=3,final_requests_completed=3,final_requests_cancelled=0,final_request_errors=0,
   sent_sessions=3,completed_sessions=3,final_sent_sessions=3,final_completed_sessions=3,final_cancelled_sessions=0,timeout_triggered=True)
  runner=PhaseRunner.__new__(PhaseRunner)
  text='\n'.join((runner._format_phase_started(stats),runner._format_phase_sending_complete(stats),runner._format_phase_complete(stats)))
  self.assertIn('phase_index=0 | profiling_index=0',text);self.assertIn('sessions:',text);self.assertIn('timeout_triggered=True',text)
  result=m.notices(text,4);self.assertEqual((result['issued'],result['completed_including_errors'],result['cancelled']),(3,3,0))
 def test_snapshot_completed_inflight_sum_inconsistent_rejected(self):
  text=notice().replace('sent=3, completed=3, in_flight=0','sent=3, completed=1, in_flight=0')
  with self.assertRaises(ValueError):m.notices(text,4)
 def test_native_count_type_and_nonfinite_refused(self):
  for value in [True,False,3.1,-1,float('inf'),float('nan'),None]:
   with self.subTest(value=value):
    with self.assertRaises(ValueError):m.native_count({'request_count':{'avg':value}},'request_count')

class ClosedPopulation(unittest.TestCase):
 def setUp(self):
  self.parent=BASE/'matrix-timed-verify-fixtures';self.parent.mkdir(exist_ok=True);reject_reparse(self.parent)
  self.root=Path(tempfile.mkdtemp(prefix='timed-v1-',dir=self.parent)).resolve();self.addCleanup(self.cleanup)
  self.batch=self.root/'batch';(self.batch/'artifacts').mkdir(parents=True);(self.batch/'native/prime').mkdir(parents=True)
  self.requests=[];self.labels=[];self.raw=[];self.traces=[];self.logs=[]
  for i in range(4):
   cohort='NEW' if i%2==0 else 'REPEAT';identity=f'{cohort}-{i}';text=f'different synthetic task {i}'
   payload={'model':'DeepSeek33BV3','messages':[{'role':'user','content':text}],'temperature':0,'max_tokens':512,'stream':True}
   self.requests.append({'session_id':identity,'payload':payload});self.labels.append({'session_id':identity,'cohort':cohort,'intent_id':f'intent-{i}','prompt_sha256':hashlib.sha256(text.encode()).hexdigest()})
   if i==3:continue
   start=(i+1)*100000000;times=[(start+10000000,f'new-{i}'),(start+20000000,'-done')]
   responses=[{'perf_ns':t,'packets':[{'name':'data','value':json.dumps({'choices':[{'delta':{'content':body},'finish_reason':None}]})}]} for t,body in times]
   responses.extend([{'perf_ns':times[-1][0],'packets':[{'name':'data','value':json.dumps({'choices':[{'delta':{},'finish_reason':'stop'}],'usage':{'prompt_tokens':2,'completion_tokens':3,'total_tokens':5}})}]}, {'perf_ns':times[-1][0],'packets':[{'name':'data','value':'[DONE]'}]}])
   meta={'conversation_id':identity,'x_request_id':f'uuid-{i}','was_cancelled':False,'benchmark_phase':'profiling','session_num':i}
   self.raw.append({'metadata':copy.deepcopy(meta),'start_perf_ns':start,'status':200,'responses':responses,'payload':copy.deepcopy(payload)})
   metrics={k:{'value':v} for k,v in {'time_to_first_token':10,'inter_token_latency':5,'usage_completion_tokens':3,'usage_prompt_tokens':2,'usage_total_tokens':5}.items()}
   self.traces.append({'metadata':copy.deepcopy(meta),'metrics':metrics,'trace_data':{'response_status_code':200,'response_headers':{'Content-Type':'text/event-stream'}}})
   self.logs.append({'msg':'request','request_id':f'req-{i}','status':200,'cache_status':'MISS','cache_layer':None,'cache_outcome':'MISS'})
  self.jsonl(self.root/'requests.jsonl',self.requests);self.jsonl(self.root/'labels.jsonl',self.labels);self.sync()
  self.save(self.root/'protocol.json',{'workload_sha256':digest(self.root/'requests.jsonl'),'labels_sha256':digest(self.root/'labels.jsonl')})
  self.window={'state':'complete','finished_at_utc':'synthetic-fixture','exit_code':0,'arm':'baseline','planned_requests':4,'concurrency':1,'owned_children_still_alive':[],'failure':None,'snapshot_failure':None}
  self.save(self.batch/'window.json',self.window);self.save(self.batch/'native/closed.json',{'process_exits':[{'surviving_owned_pids':[],'unknown_owned_pids':[]}]})
  argv=['aiperf','profile','--input-file',str(self.root/'requests.jsonl'),'--request-count','4','--benchmark-duration','60','--benchmark-grace-period','120','--request-timeout-seconds','120','--concurrency','1','--workers-max','1','--record-processors','4','--log-level','NOTICE','--custom-dataset-type','mooncake_trace','--dataset-sampling-strategy','sequential','--no-fixed-schedule','--export-http-trace']
  self.save(self.batch/'launch.json',{'argv':argv,'inputs_sha256':digest(self.root/'requests.jsonl')})
  self.native={'is_complete':True,'was_cancelled':False,'error_summary':[],'request_count':{'avg':3},'completed_request_count':{'avg':3},'error_request_count':{'avg':0},'request_error_rate':{'avg':0},'time_to_first_token':{'avg':10},'inter_token_latency':{'avg':5},'total_output_tokens':{'avg':9},'total_usage_completion_tokens':{'avg':9}}
  self.save(self.batch/'artifacts/profile_export_aiperf.json',self.native)
  (self.batch/'aiperf.stdout.log').write_text(notice(),encoding='utf-8');(self.batch/'aiperf.stderr.log').write_text('',encoding='utf-8')
 def cleanup(self):
  root=self.root.resolve(strict=True);parent=self.parent.resolve(strict=True)
  if root==parent or parent not in root.parents or not parent.is_relative_to(BASE.resolve(strict=True)):raise RuntimeError('Cleanup outside ownedBASEfixture')
  reject_reparse(root);shutil.rmtree(root)
 def save(self,p,v):p.write_text(json.dumps(v),encoding='utf-8')
 def jsonl(self,p,rows):p.write_text(''.join(json.dumps(v)+'\n' for v in rows),encoding='utf-8')
 def sync(self):
  self.jsonl(self.batch/'artifacts/profile_export_raw.jsonl',self.raw);self.jsonl(self.batch/'artifacts/profile_export.jsonl',self.traces)
  self.jsonl(self.batch/'native/gateway.stdout.log',self.logs)
 def verify(self,**kwargs):return m.verify(self.batch,self.root/'labels.jsonl',cap=4,concurrency=1,arm=kwargs.get('arm','baseline'),protocol=self.root/'protocol.json')
 def test_three_actual_four_master_odd_tail_unused1_valid(self):
  r=self.verify();self.assertTrue(r['passed'],r);self.assertEqual(r['issued_count'],3);self.assertEqual(r['unused_master_count'],1);self.assertEqual(r['actual_issued_cohorts'],{'NEW':2,'REPEAT':1});self.assertEqual(len(r['expected_UUID_start']),3);self.assertEqual(r['strict_result']['counts']['successful_complete'],3);self.assertEqual(r['strict_result']['repeat_real_l3_hit_rate']['denominator'],1)
 def test_raw_error_retained_in_whole_population(self):
  self.raw[1]['status']=503;self.raw[1]['error']={'type':'synthetic_server_failure'};self.sync();r=self.verify()
  self.assertFalse(r['passed']);self.assertEqual(r['all_raw_records_including_errors'],3);self.assertEqual(r['raw_HTTP_status_counts'],{'200':2,'503':1});self.assertEqual(r['issued_count'],3)
 def test_duplicate_missing_gap_and_bool_ordinal_fail(self):
  before=copy.deepcopy(self.raw)
  for values in [before+before[:1],before[:2],[{**before[0],'metadata':{**before[0]['metadata'],'session_num':True}},*before[1:]], [{**before[0],'metadata':{**before[0]['metadata'],'session_num':0.0}},*before[1:]]]:
   with self.subTest(count=len(values)):
    self.raw=values;self.sync();r=self.verify();self.assertFalse(r['passed']);self.assertEqual(r['all_raw_records_including_errors'],len(values))
  self.raw=before
 def test_http_status_bool_and_missing_native_count_refused(self):
  self.raw[0]['status']=True;self.sync();self.assertFalse(self.verify()['passed'])
  self.raw[0]['status']=200;self.sync();self.native['request_count']['avg']=True;self.save(self.batch/'artifacts/profile_export_aiperf.json',self.native);self.assertFalse(self.verify()['passed'])
 def test_cap_reached_early_and_600_old_duration_invalid(self):
  for text in [notice(issued=4,completed=4),notice(duration=600)]:
   with self.subTest(text=text):(self.batch/'aiperf.stdout.log').write_text(text,encoding='utf-8');self.assertFalse(self.verify()['passed'])
 def test_missing_and_duplicate_notice_invalid(self):
  for text in ['',notice()+notice()]:
   with self.subTest(text=text):(self.batch/'aiperf.stdout.log').write_text(text,encoding='utf-8');self.assertFalse(self.verify()['passed'])
 def test_missing_body_times_not_zero_filled(self):
  for response in self.raw[0]['responses'][:2]:del response['perf_ns']
  self.sync();r=self.verify();self.assertFalse(r['passed']);self.assertEqual(r['strict_result']['counts']['missing_tpot'],1);self.assertEqual(r['strict_result']['valid_tpot_requests'],2)
 def test_usage_or_DONE_corruption_rejected(self):
  before=copy.deepcopy(self.raw)
  self.raw[0]['responses'].pop();self.sync();r=self.verify();self.assertFalse(r['passed']);self.assertIn('sse_done_count_not_one',r['strict_result']['request_error_classification'])
  self.raw=before;item=json.loads(self.raw[0]['responses'][-2]['packets'][0]['value']);item['usage']['completion_tokens']=False;self.raw[0]['responses'][-2]['packets'][0]['value']=json.dumps(item);self.sync();self.assertFalse(self.verify()['passed'])
 def test_frozen_payload_and_baseline_cache_header_corruption_rejected(self):
  self.raw[0]['payload']['temperature']=.9;self.sync();r=self.verify();self.assertFalse(r['passed']);self.assertIn('raw_payload_frozen_parameters_mismatch',r['strict_result']['integrity_issues'])
  self.raw[0]['payload']['temperature']=0;self.traces[0]['trace_data']['response_headers'].update({'X-Cache-Status':'HIT','X-Cache-Layer':'L3','X-Cache-Outcome':'STORED_HIT'});self.sync();r=self.verify();self.assertFalse(r['passed']);self.assertIn('baseline_has_cache_headers',r['strict_result']['integrity_issues'])
 def test_gateway_zero_headers_cannot_pass(self):
  self.window['arm']='l3';self.save(self.batch/'window.json',self.window);r=self.verify(arm='l3');self.assertFalse(r['passed']);self.assertIn('duplicate_or_missing_gateway_response_id',r['strict_result']['integrity_issues'])
 def test_missing_optional_native_error_count_remains_null_with_complete_zero_error_proofs(self):
  del self.native['error_request_count'];self.save(self.batch/'artifacts/profile_export_aiperf.json',self.native)
  result=self.verify();self.assertTrue(result['passed'],result)
  self.assertIsNone(m.native_count(self.native,'error_request_count',optional=True));self.assertIsNone(result['native_error_request_count_export'])
  self.assertEqual(result['native_counters']['errors'],0);self.assertEqual(result['all_raw_records_including_errors'],3)
 def test_native_cancel_or_error_whole_counter_invalid(self):
  for text in [notice(cancelled=1),notice(errors=1)]:
   with self.subTest(text=text):(self.batch/'aiperf.stdout.log').write_text(text,encoding='utf-8');r=self.verify();self.assertFalse(r['passed']);self.assertEqual(r['issued_count'],3)

if __name__=='__main__':unittest.main(verbosity=2)
