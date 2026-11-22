"""Four observer-only windows, excluded from all 72 primary comparisons."""
import copy,csv,hashlib,json,os,re,sys,time,traceback
from pathlib import Path
D=Path(__file__).resolve().parent;P=D.parent
sys.path.insert(0,str(P))
import prepare,run as base,analyze
for n in ['runs','configs','checks','temp','mmap']:(D/n).mkdir(exist_ok=True)
base.R=analyze.R=D
def save(n,v):
    p=D/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
base.save=analyze.save=save
class DiagnosticArm(base.Arm):
    def start(self,name,args):
        if name.startswith('mock-') and self.arm['mode']!='direct':args=[x for x in args if str(x)!='-stage-timing-header']
        return super().start(name,args)
    def warm(self,port):
        super().warm(port)
        if self.arm['mode']=='direct':
            seeds=json.loads((self.folder/'primes.json').read_text(encoding='utf-8'))
            headers=[{k.lower():v for k,v in x['headers'].items()} for x in seeds]
            self.write('stage-header-preflight.json',headers)
            assert all('x-mock-stage-timing' in h for h in headers),'direct proxy did not forward stage timing; no formal diagnostic requests started'

def main():
    begin=time.monotonic();main=prepare.read(P/'manifest.json')
    assert prepare.read(P/'finished.json')['status']=='COMPLETE'
    assert not (D/'manifest.json').exists(),'diagnostic plan already frozen'
    assert base.free_ports()==base.PORTS
    for p,h in main['artifacts'].items():assert prepare.sha(p)==h
    arms=[]
    for c in [32,128]:
        for mode in ['baseline_rr','full']:
            source=f'C{c}_B0' if mode=='baseline_rr' else f'C{c}_OVERALL_ABBA_W2_B'
            arm=copy.deepcopy(next(a for a in main['arms'] if a['name']==source));arm.update(name=f'DIAG_C{c}_{mode.upper()}',
                phase='diagnostic-only',diagnostic_phases=True,primary_arm=source,reference=None,title=f'C{c} {mode} observer-only diagnostic')
            cfg=prepare.read(P/'configs'/(source+'.json'))
            cfg['metrics']['latency_phases']=dict(enabled=True,capacity=8192,slow_fraction=.01)
            cfg['logging']=dict(level='info',access_log=True)
            cfg['routing']['log_decisions']=True
            save('configs/'+arm['name']+'.json',cfg);arms.append(arm)
    save('reranker-runtime.json',prepare.read(P/'reranker-runtime.json'))
    manifest=dict(scope='diagnostics only; no primary score replacement or statistical inference',arms=arms,dispatch_seconds=60,
        source_manifest_sha256=prepare.sha(P/'manifest.json'),runner_sha256=prepare.sha(Path(__file__)),
        inputs_sha256=main['inputs_sha256'],config_sha256={a['name']:prepare.sha(D/'configs'/(a['name']+'.json')) for a in arms},
        instrumentation='gateway-all-off RR observer and full observer; NO Mock timing header; original direct backend clocks unavailable')
    manifest['recovery']={'prior':'../diagnostics','reason':'direct proxy strips stage headers; first attempt stopped before AIPerf','prior_failure_sha256':prepare.sha(P/'diagnostics/failure.json'),'primary_72_unchanged':True}
    save('manifest.json',manifest)
    labels={x['session_id']:x for x in analyze.lines(prepare.LABELS)};inputs=list(analyze.lines(prepare.INPUT))
    lease=prepare.W/'routecache-performance-runtime.lock.json';owner=dict(pid=os.getpid(),root=str(D),created_unix=time.time(),scope='4 additional diagnostics; primary 72 closed')
    summaries=[]
    with lease.open('x',encoding='utf-8') as f:json.dump(owner,f)
    save('runtime.lock.json',owner)
    try:
        for i,arm in enumerate(arms,1):
            save('progress.json',dict(current=arm['name'],index=i,completed=i-1,planned=4));print('DIAGNOSTIC',i,arm['name'],flush=True)
            for p,h in main['artifacts'].items():assert prepare.sha(p)==h
            assert prepare.sha(Path(__file__))==manifest['runner_sha256']
            if not DiagnosticArm(arm).execute():raise RuntimeError('diagnostic runtime failure; preserved')
            summary,rr=analyze.analyze_arm(arm,labels,inputs);assert summary['status']=='PASS'
            if arm['mode']=='direct':
                native=list(analyze.lines(D/'runs'/arm['name']/'aiperf/profile_export.jsonl')) if (D/'runs'/arm['name']/'aiperf/profile_export.jsonl').exists() else []
                header_rows=[]
                for file in (D/'runs'/arm['name']/'aiperf').rglob('*.jsonl'):
                    if 'raw' not in file.name:continue
                    for record in analyze.lines(file):
                        for response in record.get('responses',[]):
                            headers=response.get('headers') or {}
                            if isinstance(headers,list):headers=dict(headers)
                            stage=next((v for k,v in headers.items() if k.lower()=='x-mock-stage-timing'),None)
                            if stage:
                                values=dict(re.findall(r'(queue_ms|prefill_ms)=([0-9.]+)',stage))
                                if len(values)==2:header_rows.append({k:float(v) for k,v in values.items()})
                                break
                summary['direct_stage_headers']=dict(n=len(header_rows),queue_ms=analyze.stats(x['queue_ms'] for x in header_rows),prefill_ms=analyze.stats(x['prefill_ms'] for x in header_rows))
            else:
                logs={}
                for line in (D/'runs'/arm['name']/'gateway.log').read_text(encoding='utf-8').splitlines():
                    if not line.startswith('{'):continue
                    x=json.loads(line)
                    if x.get('msg')=='request' and 'request_id' in x:logs[x['request_id']]=x
                joined=[];semantic=[]
                for req in rr:
                    x=logs.get(req['request_id']);assert x is not None and isinstance(x.get('phase_segments'),dict),'missing phase sample'
                    joined.append(dict(request_id=req['request_id'],session_id=req['session_id'],cohort=req['cohort'],cached=req['cached'],segments=x['phase_segments']))
                    if isinstance(x.get('semantic_observation'),dict):semantic.append(dict(request_id=req['request_id'],cohort=req['cohort'],reason=x.get('semantic_reason'),observation=x['semantic_observation']))
                names=sorted({k for x in joined for k in x['segments']})
                summary['gateway_phases']={k:analyze.stats(x['segments'][k] for x in joined if k in x['segments']) for k in names}
                save('runs/'+arm['name']+'/phases-audited.json',joined);save('runs/'+arm['name']+'/semantic-components-audited.json',semantic)
            summaries.append(summary);save('summary.json',dict(scope=manifest['scope'],arms=summaries,completed=len(summaries),planned=4))
            save('progress.json',dict(completed=i,planned=4,last_complete=arm['name']));print('DIAGNOSTIC_COMPLETE',arm['name'],len(rr),flush=True)
        save('closed.json',dict(all_ports_free=base.free_ports()==base.PORTS,elapsed_seconds=time.monotonic()-begin,completed=4,
            business_requests=sum(a['requests'] for a in summaries),errors=sum(a['errors'] for a in summaries),primary_performance_table_unchanged=True))
    except BaseException:
        save('failure.json',dict(error=traceback.format_exc(),ports_free=base.free_ports(),elapsed_seconds=time.monotonic()-begin));raise
    finally:
        for p in [lease,D/'runtime.lock.json']:
            if p.exists() and prepare.read(p).get('pid')==os.getpid():p.unlink()
    lines=['# 独立分段诊断（不计入 72 窗口成绩）','', '直连代理阶段头预检失败且未发压，见 ../diagnostics/failure.json。本补充改用网关全关RR观察基线与全开观察窗口；启用阶段观察、访问与调度日志，不启用Mock阶段头，避免额外路由校准。性能数字不能替换72个主窗口，不能补写原直连未观测的内部时钟。','', '| 窗口 | N | 分段 | 样本数 | 均值 ms | P95 ms | P99 ms |','|---|---:|---|---:|---:|---:|---:|']
    for a in summaries:
        phases=a.get('gateway_phases',{}) or {k:v for k,v in a.get('direct_stage_headers',{}).items() if k!='n'}
        for k,v in phases.items():lines.append(f'| {a["name"]} | {a["requests"]} | {k} | {v["n"]} | {v["mean"]} | {v["p95"]} | {v["p99"]} |')
    lines+=['','未观测的数据不填零。单项阶段分位数不能相加为 TTFT P99。完整原始阶段、语义查询内部计时与调度选择日志保存在各窗口目录。']
    (D/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8');print('DIAGNOSTICS_ALL_COMPLETE',flush=True)

if __name__=='__main__':main()
