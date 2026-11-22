"""Finite conditional source-bound projection; no HTTP, native profile or process launch."""
from pathlib import Path
from collections import Counter
import ctypes,gzip,hashlib,heapq,json,math,time
BASE=Path(__file__).resolve().parent
BATCH=BASE/'matrix-001/batches/c008-direct'
DATA=BASE/'matrix-001/data/c008'
SOURCE=BASE.parent/'routecache-main-integration-20261102-5c07abf/services/mock-backend/main.go'
NREQUESTS=784
NS_MS=1000000

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def check(v,msg):
 if not v:raise AssertionError(msg)
def percentile(values,q):
 s=sorted(values);pos=(len(s)-1)*q;a=math.floor(pos);b=math.ceil(pos);return s[a]+(s[b]-s[a])*(pos-a)
def stats(values):
 return {'n':len(values),'mean':sum(values)/len(values),'p50_linear':percentile(values,.5),'p90_linear':percentile(values,.9),'p95_linear':percentile(values,.95),'p99_linear':percentile(values,.99),'p99_nearest_rank':sorted(values)[math.ceil(.99*len(values))-1],'max':max(values)}
def load_population():
 check(sha(SOURCE)=='249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa','Mock source identity changed')
 frozen=json.loads((BATCH/'matrix-integrity-verification.json').read_text());check(frozen['passed'] is True and frozen['issued_count']==NREQUESTS,'Original direct whole-window gate must pass')
 labels=[];requests=[]
 for path,out in [(DATA/'labels.jsonl',labels),(DATA/'requests.jsonl',requests)]:
  with path.open(encoding='utf-8') as f:
   for i,line in enumerate(f):
    if i>=NREQUESTS:break
    out.append(json.loads(line))
 observed={}
 with gzip.open(BATCH/'artifacts/profile_export_raw.jsonl.gz','rt',encoding='utf-8') as f:
  for line in f:
   raw=json.loads(line);meta=raw['metadata'];i=meta['session_num'];check(type(i) is int and 0<=i<NREQUESTS and i not in observed,'Actual ordinal invalid')
   check(meta['conversation_id']==labels[i]['session_id']==requests[i]['session_id'] and raw['payload']==requests[i]['payload'],'Frozen per-request payload/label mismatch')
   check(raw['status']==200 and not raw.get('error') and meta['was_cancelled'] is False,'Actual full request not successful')
   usage=[];diagnostic=[];done=0
   for response in raw['responses']:
    for packet in response['packets']:
     if packet['name']!='data':continue
     if packet['value']=='[DONE]':done+=1;continue
     value=json.loads(packet['value'])
     if value.get('usage') is not None:usage.append(value['usage'])
     if value.get('mock_diagnostic') is not None:diagnostic.append(value['mock_diagnostic'])
   check(done==1 and len(usage)==len(diagnostic)==1,'Actual complete usage/diagnostic missing')
   units=usage[0]['completion_tokens'];check(type(units) is int and 20<=units<=80 and diagnostic[0]['generation_complete'] is True and diagnostic[0]['output_work_units']==units,'Actual Mock output units invalid')
   messages=raw['payload']['messages'];check(len(messages)==1 and messages[0]['role']=='user' and raw['payload']['max_tokens']==512 and raw['payload']['stream'] is True,'Projection only singleuser stream, cap512')
   estimated=(len(messages[0]['content'])+4)//2+1
   check(usage[0]['prompt_tokens']==estimated and estimated<100,'Prefill120 premise unsupported')
   observed[i]={'ordinal':i,'id':labels[i]['session_id'],'cohort':labels[i]['cohort'],'N':units,'prompt_units':estimated}
 check(set(observed)==set(range(NREQUESTS)),'Actual784 set incomplete')
 return [observed[i] for i in range(NREQUESTS)]

def simulate(population,C,J,policy):
 counts=[0,0,0];maxima=[0,0,0];hist=[Counter(),Counter(),Counter()];assigned=[0,0,0];nodeunits=[0,0,0];heap=[];results=[];serial=0;next_request=0;cursor=0;last=0;last_dispatch=0;events=0;max_spread=0
 def enqueue(t,i,k):
  nonlocal serial
  serial+=1;heapq.heappush(heap,(t,serial,i,k))
 def decode_delay(I):return int(8000000.0*min(4.0,1.0+.08*max(0,I-6)))
 def dispatch(t):
  nonlocal next_request,cursor,last_dispatch,max_spread
  i=next_request;next_request+=1
  if policy=='RR':node=cursor%3;cursor=(cursor+1)%3
  else:
   minimum=min(counts);node=next((cursor+offset)%3 for offset in range(3) if counts[(cursor+offset)%3]==minimum);cursor=(node+1)%3
  counts[node]+=1;entry=counts[node];maxima[node]=max(maxima[node],entry);assigned[node]+=1;nodeunits[node]+=population[i]['N']
  queue=0 if entry<=16 else min(800,30*(entry-16)+J)
  results.append({'node':node,'start':t,'entry_I':entry,'queue_ms':queue,'max_decode_I':0,'first':None,'last':None,'done':None})
  enqueue(t+(queue+120)*NS_MS,i,0);last_dispatch=t
  if next_request<len(population):max_spread=max(max_spread,max(counts)-min(counts))
 for _ in range(min(C,len(population))):dispatch(0)
 while heap:
  t,_,i,k=heapq.heappop(heap);events+=1
  for node in range(3):hist[node][counts[node]]+=t-last
  last=t;row=results[i];node=row['node'];N=population[i]['N']
  if k>0 and (k%8==0 or k==N):
   if row['first'] is None:row['first']=t
   row['last']=t
  if k==N:
   # Zero-duration finish/usage/DONE/flush follow lastbody; realwholeI is held until this DONE, never released at firstbody.
   row['done']=t;counts[node]-=1
   if next_request<len(population):dispatch(t)
  else:
   row['max_decode_I']=max(row['max_decode_I'],counts[node]);enqueue(t+decode_delay(counts[node]),i,k+1)
 check(len(results)==len(population) and counts==[0,0,0] and not heap,'Finite population lifecycle not closed')
 groups={}
 for cohort in ('ALL','NEW','REPEAT'):
  indices=[i for i,p in enumerate(population) if cohort=='ALL' or p['cohort']==cohort]
  ttft=[(results[i]['first']-results[i]['start'])/NS_MS for i in indices]
  tpot=[(results[i]['last']-results[i]['first'])/NS_MS/(population[i]['N']-1) for i in indices]
  groups[cohort]={'requests':len(indices),'TTFT_ms':stats(ttft),'TPOT_per_request_arithmetic_ms_per_Mock_unit':stats(tpot),'sum_output_Mock_units':sum(population[i]['N'] for i in indices),'entry_I_ge17':sum(results[i]['entry_I']>=17 for i in indices),'entry_I_ge44':sum(results[i]['entry_I']>=44 for i in indices),'decode_sees_I_ge44':sum(results[i]['max_decode_I']>=44 for i in indices)}
 nodes=[]
 for node in range(3):
  nodes.append({'node':node,'assigned_requests':assigned[node],'assigned_output_Mock_units':nodeunits[node],'max_whole_inflight':maxima[node],'mean_whole_inflight_over_full_finite_horizon':sum(I*duration for I,duration in hist[node].items())/last,'fraction_time_I_ge17':sum(v for I,v in hist[node].items() if I>=17)/last,'fraction_time_I_ge44':sum(v for I,v in hist[node].items() if I>=44)/last})
 worst=sorted(range(len(results)),key=lambda i:results[i]['first']-results[i]['start'],reverse=True)[:5]
 return {'C':C,'J_ms_when_queue_active':J,'policy':policy,'replicas':3,'requests':len(population),'events':events,'finite_makespan_seconds':last/1e9,'last_dispatch_seconds':last_dispatch/1e9,'projected_generation_completion_requests_per_second':len(population)/(last/1e9),'projected_output_Mock_units_per_second':sum(p['N'] for p in population)/(last/1e9),'max_node_count_spread_while_backlog':max_spread,'nodes':nodes,'groups':groups,'worst_TTFT_requests':[{'id':population[i]['id'],'cohort':population[i]['cohort'],'N':population[i]['N'],'node':results[i]['node'],'entry_I':results[i]['entry_I'],'max_decode_I':results[i]['max_decode_I'],'queue_ms':results[i]['queue_ms'],'TTFT_ms':(results[i]['first']-results[i]['start'])/NS_MS} for i in worst]}

def peak_memory():
 class PMC(ctypes.Structure):
  _fields_=[('cb',ctypes.c_ulong),('PageFaultCount',ctypes.c_ulong),('PeakWorkingSetSize',ctypes.c_size_t),('WorkingSetSize',ctypes.c_size_t),('QuotaPeakPagedPoolUsage',ctypes.c_size_t),('QuotaPagedPoolUsage',ctypes.c_size_t),('QuotaPeakNonPagedPoolUsage',ctypes.c_size_t),('QuotaNonPagedPoolUsage',ctypes.c_size_t),('PagefileUsage',ctypes.c_size_t),('PeakPagefileUsage',ctypes.c_size_t)]
 v=PMC();v.cb=ctypes.sizeof(v);k=ctypes.WinDLL('kernel32');k.GetCurrentProcess.restype=ctypes.c_void_p
 p=ctypes.WinDLL('psapi');p.GetProcessMemoryInfo.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_ulong]
 return int(v.PeakWorkingSetSize) if p.GetProcessMemoryInfo(k.GetCurrentProcess(),ctypes.byref(v),v.cb) else None

def main():
 started=time.perf_counter();population=load_population();cases=[simulate(population,C,J,policy) for C in (32,64) for J in (0,15,30) for policy in ('RR','least_whole_I')];comparisons=[]
 for C in (32,64):
  for J in (0,15,30):
   rr=next(r for r in cases if (r['C'],r['J_ms_when_queue_active'],r['policy'])==(C,J,'RR'));least=next(r for r in cases if (r['C'],r['J_ms_when_queue_active'],r['policy'])==(C,J,'least_whole_I'))
   def improvement(a,b):return 100*(a-b)/a
   comparisons.append({'C':C,'J_ms':J,'RR_TTFT_p99_ms':rr['groups']['ALL']['TTFT_ms']['p99_linear'],'least_TTFT_p99_ms':least['groups']['ALL']['TTFT_ms']['p99_linear'],'TTFT_p99_reduction_percent':improvement(rr['groups']['ALL']['TTFT_ms']['p99_linear'],least['groups']['ALL']['TTFT_ms']['p99_linear']),'RR_TPOT_mean_ms':rr['groups']['ALL']['TPOT_per_request_arithmetic_ms_per_Mock_unit']['mean'],'least_TPOT_mean_ms':least['groups']['ALL']['TPOT_per_request_arithmetic_ms_per_Mock_unit']['mean'],'TPOT_mean_reduction_percent':improvement(rr['groups']['ALL']['TPOT_per_request_arithmetic_ms_per_Mock_unit']['mean'],least['groups']['ALL']['TPOT_per_request_arithmetic_ms_per_Mock_unit']['mean']),'NEW_TTFT_p99_reduction_percent':improvement(rr['groups']['NEW']['TTFT_ms']['p99_linear'],least['groups']['NEW']['TTFT_ms']['p99_linear']),'NEW_TPOT_p99_nearest_reduction_percent':improvement(rr['groups']['NEW']['TPOT_per_request_arithmetic_ms_per_Mock_unit']['p99_nearest_rank'],least['groups']['NEW']['TPOT_per_request_arithmetic_ms_per_Mock_unit']['p99_nearest_rank']),'RR_node_peak_I':[n['max_whole_inflight'] for n in rr['nodes']],'least_node_peak_I':[n['max_whole_inflight'] for n in least['nodes']]})
 elapsed=time.perf_counter()-started;memory=peak_memory();check(elapsed<30 and (memory is None or memory<100*1024**2),'Offline resource contract exceeded');check(sum(r['events'] for r in cases)<1000000,'Event budget exceeded')
 sourcepaths=[SOURCE,BATCH/'artifacts/profile_export_raw.jsonl.gz',BATCH/'artifacts/profile_export_aiperf.json',BATCH/'matrix-integrity-verification.json',DATA/'requests.jsonl',DATA/'labels.jsonl',BASE/'matrix-001/c008/nc/lifecycle.jsonl',Path(__file__)]
 result={'schema':'finite_three_replica_conditional_projection_v1','not_AIPerf_or_performance_acceptance':True,'new_load_or_processes_started':False,'population':{'actual_complete_requests':784,'cohorts':dict(Counter(p['cohort'] for p in population)),'observed_N':stats([p['N'] for p in population]),'sum_observed_N':sum(p['N'] for p in population),'exact_observed_ordinal_N_sequence':[[p['ordinal'],p['N']] for p in population],'no_unknown_N_invented':True,'unknown_remaining_native_cap_rows_not_simulated':4016,'single_pass_no_cycle':True},'assumptions':{'replicas':3,'resources_equal_between_policies':True,'policy_meanings':'RR fixedcentral cursor; leastI instantaneous exact pernode wholeI with rotatingtie cursor. Neither is an assertion about current Gateway implementation.','entry':'I++ includes self; queue sampled once iffI>16, q=min800(30*(I−16)+J)ms; J held0/15/30 per condition.','prefill':'120ms for observed singleuser/no-prefix/promptunits<100 population','decode':'before every unit read currentwholeI; ns duration=int(8e6*min4(1+.08*max0(I−6))); firstbody at8units, later every8, last atN','release':'Full request held through finalbody,finish,usage,DONE; zero extra write/flush/handlerreturn latency is the explicit idealization. No firstbodyrelease.','closed_loop':'Startmin(C,784) at0; nextsingleunusedrequest dispatches immediately at previousDONE. No cacheHIT/retrieval/embedding/rerank/HTTPconnection/clientoverhead.','ties':'Deterministic FIFO event insertion order at equal nanosecond time; not a Go/OSgoroutine trace. No tie sensitivity rerun.','RNG':'Actual flagslegacy sharedRNG; observedN frozen conditional to this population. Changing3replicas/scheduling changes realdraw order; fixedJ scenarios are not seedtrajectory reconstruction.','statistics':'TTFTP99 linear; primaryTPOT percomplete request(first,lastbody)/(N−1), thenfull arithmeticmean; NEWnearestP99 additionaldiagnostic only.'},'cases':cases,'comparisons':comparisons,'resource_use':{'elapsed_seconds':elapsed,'events':sum(r['events'] for r in cases),'peak_working_set_bytes':memory},'source_sha256':{str(p):sha(p) for p in sourcepaths},'limitations':['Finite784requests cannot establish60s steady state atC32/C64; startup anddrain are included. All784 are retained in eachcondition.','These are synthetic Mock work units and allrequests generate; realGatewaysemanticHIT changes load and schedule. No claim of modeltoken speedup or complete primarygoals.','No actual3replica backend occupancy/RPC/transport resources were observed. This is a falsifiable routehypothesis, not evidence of currentGatewayleastI.','Realresource allocation/replicas, jitter/N RNG,network/sleeptimerovershoot,flush andsource release lag must be frozen and measured in a later nativecomparison.','Conditional gains do not proveC32 gains, universal feasibility or currentC1024 target acceptance.']}
 out=BASE/'mock-three-replica-projection-v1.json'
 with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
 lines=['有限784条实际N的条件投影；不是AIPerf、不是成绩。全部NEW/REPEAT各392，三副本资源在两策略间相同；未循环数据。','', '| C | Jms | RR TTFTP99 | leastI TTFTP99 | TTFT降幅 | TPOT均值降幅 | RR各node峰I | leastI峰I |','|---|---|---|---|---|---|---|---|']
 for r in comparisons:lines.append(f"|{r['C']}|{r['J_ms']}|{r['RR_TTFT_p99_ms']:.3f}|{r['least_TTFT_p99_ms']:.3f}|{r['TTFT_p99_reduction_percent']:.2f}%|{r['TPOT_mean_reduction_percent']:.2f}%|{r['RR_node_peak_I']}|{r['least_node_peak_I']}|")
 lines+=['','队列只在入场采一次，wholeI含queue/prefill/decode，单位开始重新取动态d；所有请求直到最后正文后的DONE才释放。零传输/flush/handlerreturn额外时间是理想化，不是首正文提前释放。所有源边界/每node占用与NEW/REPEAT分组见JSON。','',f"总事件{sum(r['events'] for r in cases)}，耗时{elapsed:.3f}s，峰工作集{memory}B。固定J0/15/30不是实际seed重放；当前legacyRNG换3节点会改真实N轨迹。784不足60秒稳态；FIFO同刻事件顺序与零OS/HTTP开销未经实测。",'','后续是否做一次真实R3C64比较，须以热node出现与全部J一致收益为依据，再冻结相同3replica/资源/输入/计数和真实per-node入场/释放/队列/单位时间观测；不能把理想leastI写成当前Gateway实现，更不能用本投影证明C32或C1024达标。']
 with (BASE/'mock-three-replica-projection-v1.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
 print(json.dumps({'comparisons':comparisons,'resource_use':result['resource_use'],'json_sha256':sha(out),'md_sha256':sha(BASE/'mock-three-replica-projection-v1.md')},ensure_ascii=False))
if __name__=='__main__':main()
