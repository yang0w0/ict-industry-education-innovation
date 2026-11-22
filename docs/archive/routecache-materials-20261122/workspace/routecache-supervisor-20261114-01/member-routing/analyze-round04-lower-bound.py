import json,math,collections,hashlib
from pathlib import Path
O=Path(__file__).resolve().parent;P=O.parent/'member-validation/int4-b-dg-round04';read=lambda p:json.loads(p.read_text('utf-8-sig'));sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def q99(a):
 a=sorted(a);z=(len(a)-1)*.99;i=int(z);return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(z-i)
def stats(a):
 return {'n':len(a),'min':min(a),'mean':sum(a)/len(a),'max':max(a)}if a else{'n':0}
refine=read(P/'largest-gap-refinement.json');dirs=refine['directions'];outarms={};resource={}
for name in ['G1','G2']:
 a=P/name/'G';rr=read(a/'requests-audited.json');line=next(d['line_ms']for d in dirs if d['pair']['G']==name);logs={};ln={}
 for i,l in enumerate((a/'logs/gateway.log').open(encoding='utf-8-sig'),1):
  try:x=json.loads(l)
  except:continue
  if x.get('msg')=='request':logs[x['request_id']]=x;ln[x['request_id']]=i
 over=[r for r in rr if r['TTFT_ms']>line];origin=[r for r in rr if not r['reused']];eo=[];subset=[];evidence=[];alleligible=[]
 for r in rr:
  x=logs[r['actual_request_id']];ss=r['actual_stages'];assert len(ss)==1;s=ss[0];fc=s['first_content_elapsed_ms'];lookup=x.get('request_execution_lookup_finished_elapsed_ns');lookupms=lookup/1e6 if isinstance(lookup,(int,float))else None;vis=x.get('first_visible_ttft_ms');sgate=x.get('request_execution_staged_overlap');reason=x.get('semantic_reason')
  engineover=(not r['reused']and fc>line)
  if engineover:eo.append(r)
  cand=(r in over and not r['reused'] and r['cohort']=='REPEAT' and reason=='reuse_unproved'and fc>=0 and fc<=line and lookupms is not None and lookupms>line)
  if cand:subset.append(r)
  if not r['reused']and sgate and fc>=0:alleligible.append(r)
  if r in over:evidence.append({'sequence':r['sequence'],'request_id':r['actual_request_id'],'cohort':r['cohort'],'source':'HIT'if r['reused']else'origin','native_TTFT_ms':r['TTFT_ms'],'gpu':s['gpu_id'],'replica':s['backend_id'],'engine_firstcontent_ms':fc,'queue_ms':s['queue_wall_ms'],'prefill_ms':s['prefill_wall_ms'],'engine_unpartitioned_firstbody_ms':fc-s['queue_wall_ms']-s['prefill_wall_ms']if not r['reused']and min(fc,s['queue_wall_ms'],s['prefill_wall_ms'])>=0 else None,'lookup_finish_elapsed_ms':lookupms,'first_visible_ms':vis,'first_visible_minus_lookup_ms':vis-lookupms if isinstance(vis,(int,float))and lookupms is not None else None,'semantic_query_ms':x.get('semantic_query_ms'),'semantic_reason':reason,'staged_overlap':sgate,'selected_outcome':x.get('request_execution_selected_outcome'),'engine_itself_over_line_visible_origin':engineover,'strict_reuse_unproved_gate_candidate':cand,'log_line':ln[r['actual_request_id']],'stage_log_line':s.get('log_line')})
 def floor(sub):
  ids={r['actual_request_id']for r in sub};v=[r['actual_stages'][0]['first_content_elapsed_ms']if r['actual_request_id']in ids else r['TTFT_ms']for r in rr];return{'modified_origin_n':len(ids),'P99_ms':q99(v),'remaining_over_line_n':sum(t>line for t in v),'reduction_from_observed_fraction':1-q99(v)/q99([r['TTFT_ms']for r in rr]),'target_ms':line,'target_met_in_even_this_optimistic_fixed_trace':q99(v)<=line}
 outarms[name]={'N':len(rr),'line_this_pair_Dx_point6_ms':line,'observed_P99_ms':q99([r['TTFT_ms']for r in rr]),'over_line_n':len(over),'necessary_cross_count_population_minus7':len(over)-7,'strict_REPEAТ_reuse_unproved_gate_candidates':len(subset),'strict_gate_first32':sum(r['sequence']<32 for r in subset),'strict_gate_after32':sum(r['sequence']>=32 for r in subset),'engine_firstcontent_itself_over':{'visible_origin_n':len(eo),'first32':sum(r['sequence']<32 for r in eo),'after32':sum(r['sequence']>=32 for r in eo),'sequences':[r['sequence']for r in eo]},'HIT_over_line':sum(r['reused']for r in over),'over_line_origin':sum(not r['reused']for r in over),'fixed_trace_superoptimistic_floors':{'only_strict49or57_gate_candidates':floor(subset),'all_staged_visible_origins':floor(alleligible),'all_visible_origins':floor(origin)},'floor_definition':'FornamedvisibleoriginrequestsreplaceentirenativeTTFTwithsame-requestenginefirst_content_elapsed_ms;HITuntouched. ThisalsoforgivesALLpre-submit/after-engine/networkdeliveryoverhead,soisstrictlymoreoptimisticthanremovinglookupgatealone. Notnewnativeoutcome,nocausalredispatchforecast. Sameenginedurationsheldfixed,eventclockhasnoabsolutecrossprocesssubtraction.','over_line_request_evidence':evidence,'evidence_SHA':{str(a/'raw/requests.jsonl'):sha(a/'raw/requests.jsonl'),str(a/'requests-audited.json'):sha(a/'requests-audited.json'),str(a/'logs/gateway.log'):sha(a/'logs/gateway.log')}}
 assert len(subset)==next(d['subpath_n']for d in dirs if d['pair']['G']==name)
 # cumulative CPU deltas quantify work, not ready-time or request-level interference.
 samples=[json.loads(l)for l in (a/'resources.jsonl').open(encoding='utf-8-sig')];rates=[];per=collections.defaultdict(list)
 for x,y in zip(samples,samples[1:]):
  dt=y['unix']-x['unix'];prev={(z['pid'],z.get('creation_filetime')):z for z in x['processes']};total=0;used=0
  if dt<=0:continue
  for z in y['processes']:
   old=prev.get((z['pid'],z.get('creation_filetime')))
   if old is None:continue
   delta=z.get('cpu_user_seconds',0)+z.get('cpu_kernel_seconds',0)-old.get('cpu_user_seconds',0)-old.get('cpu_kernel_seconds',0)
   if delta<0:continue
   rate=delta/dt;per[z['name']].append(rate);total+=rate;used+=1
  if used:rates.append(total)
 closures=read(a/'closures.json');shared=read(a/'shared-process.json')
 def affinity_objects(z,path=''):
  found=[]
  if isinstance(z,dict):
   if 'affinity'in z:found.append({'path':path,**z})
   for k,v in z.items():found+=affinity_objects(v,path+'/'+k)
  elif isinstance(z,list):
   for i,v in enumerate(z):found+=affinity_objects(v,path+'/'+str(i))
  return found
 resource[name]={'shared_process_runtime_limits':shared.get('limits'),'retained_closure_limits':affinity_objects(closures),'cumulative_cpu_delta_equivalent_cores_observed':stats(rates),'by_process_delta_cores':{k:stats(v)for k,v in per.items()},'sample_interval_seconds':stats([b['unix']-a['unix']for a,b in zip(samples,samples[1:])]),'clock_and_scope':'CPUintervalsoverfullrun/startup/shutdown,multiprocessmatchedPIDcreation; noETWthreadreadytime,GoRunqueue,timerwakeovershootorperGPUiterationtimestamps. Cannotassignaparticularoriginqueue/residualtoCPUcontention.'}
# Source read-only excerpt locations; no owned_native import, no native calls.
def refs(f,terms):
 lines=f.read_text('utf-8-sig').splitlines();return[{'file':str(f),'line':i,'text':s}for i,s in enumerate(lines,1)if any(t in s for t in terms)]
cpu_refs=refs(P/'owned_native.py',['bits=[','info.basic.flags','checked(K.AssignProcessToJobObject','self.limits='])+refs(P/'base.py',["GOMAXPROCS='2'","'-t'","'-tb'",'Owned(argv'])+refs(P/'round04.py',["GOMAXPROCS='2'"])
answer={'status':'SEALED_INDEPENDENT_OFFLINE_LOWER_BOUND_ONLY','scope':'Completedround04G1/G2only;nooldrawrerun/noactivewindowuse','one_screen_summary':[],'arms':outarms,'CPU_affinity_audit':{'code':'EveryOwnedconstructorselectsfirst2bitsallowedtoparent;appliesJOBAffinitymaskwithsuspendedstartbeforeassign/resume. RuntimeSharedlimitscores2affinity3 confirmslogicalCPU0/1. EachprocessinseparateJobdoesnotpartitionthesecores.','dependencies':'BGEembedding/rerank argv -ngl0,-t4,-tb4 from processes.json; QdrantandgatewayspawnedOwnedbysamebasepath. Runtimeaffinitylimitsinclosureslistedwhereavailable;notassumedfromthreadcountalone.','common_cores':'YESsharedsimulator/BGE/Qdrantmanagedjobsconfiguredsamemask3;runtimeperprocessmasknotindependentlyqueriedinresourcelogs.','is_measured_contention_proved':'NO. CumulativeCPUsamplesmeasureexecutedCPUtime. Sharedcores+highutilizationdoesnotmeasureblockedtimers,deschedulelatencyorwhichrequestphasewasdelayed.','evidence':cpu_refs,'resource_observations':resource},'M13_field_sufficiency':{'already_exposed':['request_id/backend_id/gpu_id,status,queue_wall_ms,prefill_wall_ms,first_content_elapsed_ms,decode_wall_ms,output_work_units,timing_basis=scheduler_event_wall','/admin/status GPUlast1sbusy/cumulativecounts/KV/running/waiting','sourceusesrealclockWait+perGPUserialroundrobinbatchediterations'],'cannot_separate':['first32admission→firstprefillplanningwaitversusfirstdecodeplanningwait','sameGPUreplicaarbiterbacklog/roundrobinchosenorderperiteration','configuredtimingcellwaitversusOSscheduleractualwakelateness','GoGC/CPUreadyqueue/BGEcontention/HTTPeventdelivery'],'conclusion':'ExistingrequestterminalstagesandresourceCPUtotalscannotdistinguishphysicalsimulatedarbiterdelayfromhostCPUdescheduling;firstbodyunpartitionedremainderisnotpureGPUwait.'},'causal_limits':['49/57subpathisonly49/89and57/106overline;necessarycross82/99isnotmetbyfixingthatpathalone. Linearinterpolationmeansevenleave7overlineisnotautomaticPASS.','Lookupgatesupportedbysamegatewaylookupfinish→firstvisibleintervalandstagecontract;enginefirstcontentdifferentlyanchoreddurationisafeasibilityfloor,notexactcachedelay.','HITcorrectness/proofmustremain;donotgiveHITzeroTTFTorconvertunprovedREPEATintoreuse.','Evenfixedtraceoriginfloorcannotclaimrealpairedimprovementbecauseearlierdeliverychangesclosedloopofferedload/speculationcache/CPUandGPUstate.'],'one_necessary_minimal_evidence_point':{'point':'OneboundedperGPUiterationrecord planned_wait_ns,wait_start/end_monotonic,selectedreplicaID,prefill/decodeworkshape andsamePIDthreadCPUtimebracket,linkedfirstbodyrequestIDs.','purpose':'Observedactualwait-minusplannedwaitseparatessimulatorrequestedworktimefromhostwakeovershoot. ItstilldoesNOTattributeovershoottoBGEwithoutOSready-timeevidence;retainUNKNOWN. Timestampfirstprefill/firstdecodeplanningwithsameclockifalreadyavailableinrecord.','scope':'Proposalforlaterowneradjudicationonly;nosource/profile/configchangeornewruntimehere. NoCPUaffinitycandidateorparametersweep.'},'validation':{'ran':'Pythonactualgateway/stageIDjoin,linearp99/fixedtracefloors/cumulativeCPUdeltas/staticOwnedread','native_Go_HTTP_services_load':'NOT_RUN','changed_product_profile_config':0,'stage_gate_candidate_counts_match_independently':[outarms[k]['strict_REPEAТ_reuse_unproved_gate_candidates']for k in ['G1','G2']]}}
for name,a in outarms.items():
 floor=a['fixed_trace_superoptimistic_floors']['all_visible_origins'];answer['one_screen_summary'].append(f"{name}:超线{a['over_line_n']}，strictlookup候选{a['strict_REPEAТ_reuse_unproved_gate_candidates']}；engine自身超线origin={a['engine_firstcontent_itself_over']['visible_origin_n']} (首32={a['engine_firstcontent_itself_over']['first32']},后续={a['engine_firstcontent_itself_over']['after32']})；所有origin均降到engine首正文的超乐观固定轨迹P99={floor['P99_ms']:.3f}ms，仍超线{floor['remaining_over_line_n']}。")
answer['one_screen_summary']+=['同绑核已证配置/Shared runtime mask3；资源日志只有执行CPU累计量，不能据共核认定抢占导致尾部。','现M13不能拆仲裁/CPUwake延迟；只建议一个有界iteration planned-vs-actual wait观测点，不加参数候选。']
f=O/'round04-origin-lower-bound.json';f.write_text(json.dumps(answer,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');read(f);print(json.dumps({'summary':answer['one_screen_summary'],'strict_floors':{k:a['fixed_trace_superoptimistic_floors']['only_strict49or57_gate_candidates']for k,a in outarms.items()},'CPU':{k:r['cumulative_cpu_delta_equivalent_cores_observed']for k,r in resource.items()}},ensure_ascii=False))
