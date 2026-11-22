"""Finite offline conditional bound; no HTTP/service/native profile/Go mutation."""
from collections import Counter,deque
import hashlib,heapq,importlib.util,json,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
PRIOR=BASE/'mock-three-replica-projection-v1.py'
spec=importlib.util.spec_from_file_location('frozen_three_replica_projection',PRIOR);prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
MS=1000000

def simulate(pop,C,J,cap,instant_repeat):
    rows=[None]*len(pop);pending=deque();events=[];next_i=0;serial=0;I=0;peak=0;queuepeak=0;last=0;occupancy=Counter();count_events=0
    def emit(t,i,k):
        nonlocal serial
        serial+=1;heapq.heappush(events,(t,serial,i,k))
    def issue(t):
        nonlocal next_i,queuepeak
        while next_i<len(pop):
            i=next_i;next_i+=1
            rows[i]={'start':t,'entry':None,'first':None,'last':None,'done':None,'entry_I':None,'q_ms':None,'max_decode_I':None,'HIT':instant_repeat and pop[i]['cohort']=='REPEAT'}
            row=rows[i]
            if row['HIT']:
                row.update(first=t,last=t,done=t)
                continue
            pending.append(i);queuepeak=max(queuepeak,len(pending));break
    def admit(t):
        nonlocal I,peak
        while pending and I<cap:
            i=pending.popleft();row=rows[i];I+=1;peak=max(peak,I)
            q=0 if I<=16 else min(800,30*(I-16)+J)
            row.update(entry=t,entry_I=I,q_ms=q,max_decode_I=0);emit(t+(q+120)*MS,i,0)
    for _ in range(min(C,len(pop))):issue(0)
    admit(0)
    while events:
        t,_,i,k=heapq.heappop(events);count_events+=1;occupancy[I]+=t-last;last=t;row=rows[i];N=pop[i]['N']
        if k>0 and (k%8==0 or k==N):
            if row['first'] is None:row['first']=t
            row['last']=t
        if k==N:
            row['done']=t;I-=1;issue(t);admit(t)
        else:
            row['max_decode_I']=max(row['max_decode_I'],I)
            emit(t+int(8e6*min(4.0,1+.08*max(0,I-6))),i,k+1)
    prior.check(next_i==len(pop) and not pending and I==0 and all(r is not None and r['done'] is not None for r in rows),'Finite whole lifecycle incomplete')
    groups={}
    for cohort in ('ALL','NEW','REPEAT'):
        indices=[i for i,p in enumerate(pop) if cohort=='ALL' or p['cohort']==cohort];generated=[i for i in indices if not rows[i]['HIT']]
        groups[cohort]={'requests':len(indices),'TTFT_ms':prior.stats([(rows[i]['first']-rows[i]['start'])/MS for i in indices]),'TPOT_request_mean_ms_per_Mock_unit':prior.stats([(rows[i]['last']-rows[i]['first'])/MS/(pop[i]['N']-1) for i in indices]),'GW_wait_ms':prior.stats([0 if rows[i]['HIT'] else (rows[i]['entry']-rows[i]['start'])/MS for i in indices]),'backend_requests':len(generated),'backend_generation_units':sum(pop[i]['N'] for i in generated),'delivered_units':sum(pop[i]['N'] for i in indices),'backend_queue_ms_generated_only':prior.stats([rows[i]['q_ms'] for i in generated]) if generated else None,'entry_I_ge44':sum(rows[i]['entry_I'] is not None and rows[i]['entry_I']>=44 for i in indices)}
    return {'C':C,'J_ms':J,'whole_cap':cap,'instant_REPEAT':instant_repeat,'groups':groups,'whole_I_peak':peak,'GW_queue_depth_peak_including_before_initial_admit':queuepeak,'whole_I_mean_finite_horizon':sum(i*ns for i,ns in occupancy.items())/last,'horizon_seconds':last/1e9,'events':count_events,'generation_completions_per_finite_second':groups['ALL']['backend_requests']/(last/1e9)}

def main():
    started=time.perf_counter();pop=prior.load_population();cases=[];comparisons=[]
    for C in (32,64):
        for J in (0,15,30):
            direct=simulate(pop,C,J,C,False);cases.append(direct)
            for cap in (16,24,32):
                gateway=simulate(pop,C,J,cap,True);cases.append(gateway)
                d=direct['groups'];g=gateway['groups']
                def improve(a,b):return (a-b)/a*100
                comparisons.append({'C':C,'J_ms':J,'whole_cap':cap,'direct_TTFT_p99_ms':d['ALL']['TTFT_ms']['p99_linear'],'ideal_GW_TTFT_p99_ms':g['ALL']['TTFT_ms']['p99_linear'],'TTFT_p99_reduction_percent':improve(d['ALL']['TTFT_ms']['p99_linear'],g['ALL']['TTFT_ms']['p99_linear']),'direct_TPOT_mean_ms':d['ALL']['TPOT_request_mean_ms_per_Mock_unit']['mean'],'ideal_GW_TPOT_mean_ms':g['ALL']['TPOT_request_mean_ms_per_Mock_unit']['mean'],'TPOT_mean_reduction_percent':improve(d['ALL']['TPOT_request_mean_ms_per_Mock_unit']['mean'],g['ALL']['TPOT_request_mean_ms_per_Mock_unit']['mean']),'NEW_TPOT_p99_nearest_reduction_percent':improve(d['NEW']['TPOT_request_mean_ms_per_Mock_unit']['p99_nearest_rank'],g['NEW']['TPOT_request_mean_ms_per_Mock_unit']['p99_nearest_rank']),'NEW_TTFT_p99_ms':g['NEW']['TTFT_ms']['p99_linear'],'NEW_GW_wait_p99_ms':g['NEW']['GW_wait_ms']['p99_linear'],'direct_generation_units':d['ALL']['backend_generation_units'],'ideal_GW_generation_units':g['ALL']['backend_generation_units'],'delivered_units_both':g['ALL']['delivered_units'],'projected_three_numeric_gates_all':improve(d['ALL']['TTFT_ms']['p99_linear'],g['ALL']['TTFT_ms']['p99_linear'])>=50 and improve(d['ALL']['TPOT_request_mean_ms_per_Mock_unit']['mean'],g['ALL']['TPOT_request_mean_ms_per_Mock_unit']['mean'])>=20 and improve(d['NEW']['TPOT_request_mean_ms_per_Mock_unit']['p99_nearest_rank'],g['NEW']['TPOT_request_mean_ms_per_Mock_unit']['p99_nearest_rank'])>=30})
    elapsed=time.perf_counter()-started;memory=prior.peak_memory();prior.check(elapsed<30 and (memory is None or memory<100*1024**2),'Offline resource cap exceeded');prior.check(sum(c['events'] for c in cases)<1000000,'Event bound exceeded')
    result={'schema':'finite_single_Mock_whole_work_cap_conditional_projection_v1','not_AIPerf_not_score':True,'no_new_native_load':True,'population':{'requests':len(pop),'cohorts':dict(Counter(p['cohort'] for p in pop)),'all_observed_N_sum':sum(p['N'] for p in pop),'NEW_observed_N_sum':sum(p['N'] for p in pop if p['cohort']=='NEW'),'N_sequence':[[p['ordinal'],p['N']] for p in pop],'one_pass_no_loop':True},'assumptions':['Single unchanged Mock; backend wholeI held during queue/prefill/all decode through DONE. Admission cap is Gateway policy, not Mock capacity modification.','A FIFO Gateway queue holds complete client requests; TTFT starts at client issue and includes this wait. All results include startup/drain.','All REPEAT returns immediately as ideal side-information bound, never a production label router or measured semantic hit guarantee; cache delivery units follow observed original N and TPOT0.','Observed N frozen for all conditions, Jfixed0/15/30; legacy shared RNG and changed schedule mean not actual reproducible seed trajectory or prediction.','Source verified q sampled once on entry including self; prefill120 for observed short singleuser population; everyunit d=8*min(4,1+.08max(0,I-6)); firstbody8; every8/finalN; real per-request arithmetic TPOT interval/(N-1).','Zero HTTP/connect/retrieval/rerank/dispatch/flush/handler return lag. FIFO event insertion ties. Lowering cap does not discard output or move wait outside E2E.','Ideal zero HIT is one chosen best-service counterfactual, not a universal P99 bound across legal workload schedules; faster closed-loop refill can retain backend saturation.','Native linear ALL TTFTP99/meanTPOT and nearest-rank NEW TPOTP99 rules used for numerical conditional gates only; future baseline/source/population requires new projection.'],'cases':cases,'comparisons':comparisons,'resource_use':{'elapsed_seconds':elapsed,'events':sum(c['events'] for c in cases),'peak_working_set_bytes':memory},'source_sha256':{str(p):prior.sha(p) for p in [Path(__file__),PRIOR,prior.SOURCE,prior.BATCH/'artifacts/profile_export_raw.jsonl.gz',prior.BATCH/'matrix-integrity-verification.json',prior.DATA/'requests.jsonl',prior.DATA/'labels.jsonl']},'limits':['784 finite actual requests cannot establish60s sustained behavior at C32/C64.','All target comparisons are conditional synthetic arithmetic, not real matrix C32 values or official goals satisfied.','No actual Gateway implementation, correctness/cancellation/timeouts/resources or backend occupancy measured; original C64 matrix still required.']}
    out=BASE/'mock-single-whole-cap-projection-v1.json';out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    lines=['有限784条实际N的单Mock whole-work准入条件投影；不是AIPerf/不是成绩。全NEW392/REPEAT392，各条件同序列同N，未循环。REPEAT瞬时为理想侧信息诊断，不能作为生产按标签路由。','', '| C | Jms | GW cap | direct P99ms | ideal GW P99ms | TTFT改善 | TPOT均值改善 | NEW TPOTP99改善 | NEW等待P99ms | 三数值门 |','|---|---|---|---|---|---|---|---|---|---|']
    for r in comparisons:lines.append(f"|{r['C']}|{r['J_ms']}|{r['whole_cap']}|{r['direct_TTFT_p99_ms']:.2f}|{r['ideal_GW_TTFT_p99_ms']:.2f}|{r['TTFT_p99_reduction_percent']:.2f}%|{r['TPOT_mean_reduction_percent']:.2f}%|{r['NEW_TPOT_p99_nearest_reduction_percent']:.2f}%|{r['NEW_GW_wait_p99_ms']:.2f}|{r['projected_three_numeric_gates_all']}|")
    lines+=['','全部网关等待计入端到端TTFT；wholeI直到DONE才释放。Mock原曲线/输出单位未改。缓存交付总单位与实际后端新生成量分列于JSON。固定实际N/J并非共享RNG真实重放；单窗口有限784条/零网络与flush开销不能外推60秒或C1024。','',f"离线耗时{elapsed:.3f}s、{result['resource_use']['events']}事件、峰工作集{memory}B。"]
    (BASE/'mock-single-whole-cap-projection-v1.md').write_text('\n'.join(lines)+'\n','utf-8');print(json.dumps({'comparisons':comparisons,'resource_use':result['resource_use'],'json_sha256':prior.sha(out)},ensure_ascii=False))
if __name__=='__main__':main()
