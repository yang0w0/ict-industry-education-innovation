import collections,hashlib,json,math,statistics
from pathlib import Path
root=Path(__file__).resolve().parent
frozen=json.loads((root/'frozen-workload.json').read_text(encoding='utf-8'))
def pct(values,p=.99):
    values=sorted(values)
    return values[math.ceil(len(values)*p)-1] if values else None
def latency(rows):
    values=[r['elapsed_ms'] for r in rows]
    return {'n':len(values),'mean_ms':statistics.mean(values) if values else None,'p50_ms':pct(values,.5),'p95_ms':pct(values,.95),'p99_ms':pct(values)}
results=[]
for capacity in [4,16]:
    folders=sorted(root.glob('*-pool-'+str(capacity)))
    assert len(folders)==1,folders
    folder=folders[0]
    receipt=json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
    summary=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    raw=(folder/'requests.jsonl').read_bytes()
    rows=[json.loads(line) for line in raw.splitlines()]
    assert receipt['frozen_workload']==frozen and receipt['shared_slots']==capacity
    assert [r['id'] for r in rows]==list(range(1,len(rows)+1))
    assert all(0<=r['start_ns']<60_000_000_000 and r['finish_ns']>=r['start_ns'] for r in rows)
    assert summary['started']==summary['completed_including_drain']==len(rows)
    failures=[r for r in rows if r.get('error')]
    good=[r for r in rows if not r.get('error')]
    assert summary['errors']==len(failures)
    assert summary['successful_in_window']==sum(r['finish_ns']<=60_000_000_000 for r in good)
    assert summary['p99_workflow_ms']==pct([r['elapsed_ms'] for r in good])
    assert receipt['exit_code']==(0 if summary['passed'] else 1)
    active=peak=0
    for _,delta in sorted((n,d) for r in rows for n,d in [(r['start_ns'],1),(r['finish_ns'],-1)]):
        active+=delta;peak=max(peak,active)
    assert active==0 and peak==64
    assert summary['peak_model_slots']<=capacity and summary['peak_simulated_rpc_work']<=2
    assert all(summary[k]==0 for k in ['remaining_slots','remaining_queue','remaining_continuations','remaining_embedding_slots','remaining_rerank_slots'])
    groups={name:{'all_terminal':latency([r for r in rows if r['id']%2==kind]),'success_only':latency([r for r in good if r['id']%2==kind]),'errors':sum(r['id']%2==kind for r in failures)} for name,kind in [('embedding_only',0),('embedding_rerank',1)]}
    phases={}
    for phase in ['embedding','rerank']:
        observed=[r[phase] for r in rows if r[phase].get('caller_ns') is not None]
        phases[phase]={'modes':dict(collections.Counter(p['mode'] for p in observed)),'statuses':dict(collections.Counter(p['status'] for p in observed))}
        for key in ['gate_wait_ns','work_ns','caller_ns']:
            values=[p[key]/1e6 for p in observed if p.get(key) is not None]
            phases[phase][key]={'n':len(values),'mean_ms':statistics.mean(values) if values else None,'p99_ms':pct(values)}
    results.append({'pool':capacity,'folder':folder.name,'summary':summary,'groups':groups,'phases':phases,'all_terminal_latency':latency(rows),
                    'error_messages':dict(collections.Counter(r['error'] for r in failures)),'requests_sha256':hashlib.sha256(raw).hexdigest(),
                    'observed_peak_concurrency':peak,'integrity_verified':True})
a,b=results
delta={'successful_window_qps_change_pct':100*(b['summary']['completed_qps_in_window']/a['summary']['completed_qps_in_window']-1),
       'success_only_p99_change_pct':100*(b['summary']['p99_workflow_ms']/a['summary']['p99_workflow_ms']-1),
       'new_errors':b['summary']['errors']-a['summary']['errors']}
report={'frozen_workload':frozen,'runs':results,'delta_16_vs_4':delta,'formal_performance_acceptance':False,
        'review':{'capacity_enforced':'shared buffered channel remains hard 16; service limits0 do not create separate pools',
                  'fairness':'pool-sized continuation burst increases from4 to16; embedding progresses after16 queued continuations, so time fairness is not preserved',
                  'speculation':'optional rerank admission may use half the shared pool; expanding4to16 also changes its allowance2to8; this harness does not exercise speculation',
                  'cancellation':'cap16 parent cancel and quiesce tests preserve16 unrelated owners; remaining queue/counters zero',
                  'timeout':'both arms use1000ms HTTP timeout matching old real configuration; request overall watchdog12s and test100s unchanged',
                  'resource_interpretation':'same model services each parallel1; pool expansion only admits more HTTP work and cannot manufacture service throughput'},
        'limits':'single60-second windows in fixed4-then16 order; synthetic sleeps not CPU model execution; module latency is not gateway TTFT/TPOT; do not infer real-machine safety or improvement'}
(root/'comparison.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
lines=['共享模型槽4→16单变量专项验证','',
       '范围：M8模型HTTP worker与依赖调度；没有网关HTTP整链路、向量检索或真实模型。',
       '两组均64并发、60秒发压、50/50唯一embedding-only与embedding+rerank；GOMAXPROCS=4；每服务限制0。',
       '模拟服务能力固定：embedding40ms并发1、rerank80ms并发1。两组HTTP服务超时均1000ms，与原真机配置相同（早期v3模拟使用2000ms，本轮不沿用）。','']
for r in results:
    s=r['summary']
    lines.append(f"槽{r['pool']}：启动/完成{s['started']}；成功窗口吞吐{s['completed_qps_in_window']:.3f}/s；成功流程P99 {s['p99_workflow_ms']:.3f}ms；错误{s['errors']}；模型槽峰值{s['peak_model_slots']}；模拟实际工作峰值{s['peak_simulated_rpc_work']}；终态槽/队列/续接0/0/0。")
    for phase,p in r['phases'].items():
        lines.append(f"  {phase}：网关等槽均值{p['gate_wait_ns']['mean_ms']:.3f}ms、P99 {p['gate_wait_ns']['p99_ms']:.3f}ms；服务调用均值{p['work_ns']['mean_ms']:.3f}ms、P99 {p['work_ns']['p99_ms']:.3f}ms（含服务排队/通信）；状态{p['statuses']}。")
lines += ['',f"16相对4：成功吞吐变化{delta['successful_window_qps_change_pct']:.3f}%；成功流程P99变化{delta['success_only_p99_change_pct']:.3f}%；新增错误{delta['new_errors']}。有失败时不能把成功子集P99当作完整性能胜出。",'',
          '代码评审：cap16仍有总槽硬上限和取消保护。续接优先的公平突发长度绑定池容量，因此由4变16，最早embedding可能需等16次续接而非4次；不是按时间公平。',
          '投机重排允许占用半个共享池，空池时其可用名额也从2增至8；本专项没有投机或后台画像负载，实际网关须另验证这些竞争关系。',
          '定向验证：cap16连续16次续接后embedding获得进展；父取消/停机取消均不释放其他拥有者的16个槽。三项场景通过，详见capacity-tests.log。',
          '结论：扩槽不等于增加依赖处理能力。必须分别报告网关等槽与服务调用时间，不能把排队转移当作端到端提速。真实服务器CPU线程扩容属于另一个变量，仍需真机同负载对照。',
          '不证明真实模型吞吐、答案正确性或TTFT/TPOT；单窗顺序对照不提供统计显著性结论。']
(root/'result.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'runs':[{'pool':r['pool'],'qps':r['summary']['completed_qps_in_window'],'success_p99_ms':r['summary']['p99_workflow_ms'],'errors':r['summary']['errors'],'phases':r['phases']} for r in results],'delta':delta},ensure_ascii=True))
