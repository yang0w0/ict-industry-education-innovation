"""C30/w4/RP2 closed-population reporting only; never launches load.

The retained native table builders keep formulas/populations unchanged. This
adapter owns every C30 path, validates the actual layout, and adds guard and
owned-memory evidence without using the old lottery for final guard choices.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import types

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OLD_NATIVE = BASE/'scheduler-followup-20261105/native-dg22'
ORDER = ('B24','DG22','DG22','B24')
CASE = 'c030-gateway'


def read(path):
    path=Path(path)
    if not path.exists(): path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:
        return json.load(f)


def lines(path):
    path=Path(path)
    if not path.exists(): path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:
        for text in f:
            try: value=json.loads(text)
            except json.JSONDecodeError: continue
            if isinstance(value,dict): yield value


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()


def save(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n','utf-8')


def budget_display(charged,phase_charged,aborted=False):
    remaining=max(0,1000-phase_charged)
    pending=0 if aborted else remaining
    unspent=86400-charged-14640
    return {'charged_seconds':charged,'C30_actual_charge_seconds':phase_charged,
            'protected_seconds':14640,'nonprotected_unspent_seconds':unspent,
            'C64_separately_pending_seconds':1000,'C30_pending_seconds':pending,
            'C30_unactivated_reservation_released_seconds':remaining if aborted else 0,
            'unreserved_seconds':unspent-1000-pending,
            'scope':'display only; charges deducted once, pending reservations separately; no ledger mutation'}


def option(argv,name):
    matches=[argv[i+1] for i,v in enumerate(argv[:-1]) if v==name]
    if len(matches)!=1: raise ValueError(f'exactly one {name} required')
    return matches[0]


def validate_layout(plan,window,launch,marker,processors=None):
    expected={'concurrency':30,'workers':4,'record_processors':2,'issue_seconds':60}
    for field,value in expected.items():
        if plan.get(field)!=value: raise ValueError(f'C30 plan layout mismatch: {field}')
    if window.get('case')!=CASE or window.get('concurrency')!=30:
        raise ValueError('C30 batch/window mismatch')
    for flag,value in (('--concurrency',30),('--workers-max',4),('--record-processors',2),('--benchmark-duration',60)):
        if float(option(launch['argv'],flag))!=value: raise ValueError(f'C30 CLI layout mismatch: {flag}')
    gate=marker.get('marker_gate',marker)
    if marker.get('passed') is not True or gate.get('passed') is not True:
        raise ValueError('closed native marker proof missing')
    if gate.get('observed_read_marker_concurrency',{}).get('peak')!=30:
        raise ValueError('actual read-marker concurrency must reach 30; first-arm stop, no client retuning')
    if processors is not None:
        identities={(r.get('pid'),r.get('create_time')) for r in processors.get('writers',[])}
        if processors.get('passed') is not True or len(identities)!=2:
            raise ValueError('actual record-processor ownership/layout is not RP2')
    return {'passed':True,**expected,'case':CASE,'actual_read_marker_peak':30,
            'actual_record_processors':2 if processors is not None else None,
            'worker_limit_scope':'CLI maximum; actual worker process identities require separate verifier witness'}


def validate_identity_proof(proof,registry,resources,raw_worker_ids):
    issues=[]
    if proof.get('schema')!='c30_native_layout_verification_v1' or proof.get('passed') is not True or proof.get('issues'):
        issues.append('source_service_identity_proof_UNKNOWN_or_failed')
    workers=proof.get('actual_worker_pids_with_creation') or [];processors=proof.get('actual_record_processor_pids_with_creation') or []
    ids=lambda rows:{(v.get('pid'),v.get('create_time')) for v in rows}
    if proof.get('worker_count')!=4 or len(workers)!=4 or len(ids(workers))!=4:
        issues.append('actual_worker_PID_creation_count_not4')
    if proof.get('record_processor_count')!=2 or len(processors)!=2 or len(ids(processors))!=2:
        issues.append('actual_record_processor_PID_creation_count_not2')
    if {v.get('service_id') for v in workers}!=set(raw_worker_ids) or len(set(raw_worker_ids))!=4:
        issues.append('worker_service_ids_do_not_match_actual_raw_requests')
    if registry.get('valid') is not True or ids(processors)!=ids(registry.get('writers',[])):
        issues.append('record_processor_PID_creation_does_not_match_native_registry')
    resource_ids={(p.get('pid'),p.get('create_time')) for row in resources for p in row.get('processes',[])}
    for row in workers+processors:
        if type(row.get('pid')) is not int or type(row.get('create_time')) not in (int,float) or (row.get('pid'),row.get('create_time')) not in resource_ids:
            issues.append('service_PID_creation_missing_from_owned_resource_trace')
    return {'passed':not issues,'issues':issues,'concurrency':30,'workers':4,'record_processors':2,
            'actual_worker_pids_with_creation':workers,'actual_record_processor_pids_with_creation':processors,
            'raw_service_identity_proof':proof,'scope':'direct service constructor PID+creation, raw worker service IDs, RP registry, and owned resource trace joined; not inferred from CLI'}


def completion_receipt(root):
    recovered=sorted(root.glob('revalidated-v*.json'),key=lambda p:int(p.stem.split('-v')[-1]))
    if recovered:
        r=read(recovered[-1])
        return recovered[-1] if r.get('passed') is True and r.get('state')=='complete' and r.get('new_business_requests')==0 else None
    p=root/'result.json'
    return p if p.exists() and read(p).get('state')=='complete' else None


def native_tables(output,campaign):
    path=BASE/'overhead-c64-20261105/report.py'
    source=path.read_text('utf-8')
    old='BASE / f\'{"ov05m3" if kind=="min" else "ov05"}/a{index:02d}\''
    assert source.count(old)==1
    source=source.replace(old,"CAMPAIGN / f'a{index:02d}'")
    old_check="    if not statefile.exists() or read(statefile)['state'] != 'complete':\n        return None"
    assert source.count(old_check)==1
    source=source.replace(old_check,"    if completion_receipt(root) is None:\n        return None")
    source=source.replace("batches/c064-direct","batches/c030-direct").replace("batches/c064-gateway","batches/c030-gateway")
    source=source.replace("if kind=='min':","if r.get('cache_status')=='DISABLED':")
    anchor="    summary, detail = original.arm(batch, verification, batch/'record-end-observation-verification.json')"
    assert source.count(anchor)==1
    recovery="    receipt=completion_receipt(root)\n    if receipt.name.startswith('revalidated-v'):\n        revision=receipt.stem.split('-v')[-1]\n        restored=root/('revalidation-v'+revision)/('matrix-integrity-verification-v'+revision+'.json.gz')\n        if restored.exists(): verification=restored\n    if not verification.exists(): verification=Path(str(verification)+'.gz')\n"
    source=source.replace(anchor,recovery+anchor)
    module=types.ModuleType('_c30_same_native_tables');module.__file__=str(path)
    exec(compile(source,str(path)+'::c30-layout-adapter','exec'),module.__dict__)
    module.HERE=output;module.CAMPAIGN=campaign;module.read=read;module.original.read=read;module.completion_receipt=completion_receipt
    return module


def report_module(output,plan):
    source=(BASE/'scheduler-c64-20261105-infra2/report.py').read_text('utf-8')
    source=source.replace('BASE=HERE.parent','BASE=REPORT_BASE')
    source=source.replace("ORDER=('B24','S1','S1','B24')","ORDER=('B24','DG22','DG22','B24')")
    begin=source.index('CAMPAIGN=Path(');end=source.index('\ndef read(',begin)
    source=source[:begin]+"CAMPAIGN=REPORT_CAMPAIGN\nSOURCE_EVIDENCE=REPORT_SOURCE\n"+source[end:]
    source=source.replace("read(HERE/'plan.json')","read(INPUT_HERE/'plan.json')")
    source=source.replace('for base in (SOURCE_EVIDENCE,HERE)','for base in (INPUT_HERE,)')
    begin=source.index("    prior=Path(plan['prior_failed_activation'])")
    end=source.index("    save(HERE/'SUMMARY.json',summary)",begin)
    source=source[:begin]+"    summary['task_charge_seconds']=summary['round_charge_seconds']\n"+source[end:]
    source=source.replace('B24 vs S1','B24 vs DG22').replace('B24/S1','B24/DG22').replace('B24 / S1','B24 / DG22').replace(' C64',' C30')
    module=types.ModuleType('_c30_native_full_report');module.__file__=str(output/'report.py')
    module.REPORT_BASE=BASE;module.REPORT_CAMPAIGN=Path(plan['campaign_root']);module.REPORT_SOURCE=OLD_NATIVE;module.INPUT_HERE=HERE
    exec(compile(source,str(HERE/'report.py')+'::complete-native-populations','exec'),module.__dict__)
    module.load_tables=lambda:native_tables(output,Path(plan['campaign_root']))
    return module


def timestamp(value):
    if not isinstance(value,str): return None
    return dt.datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()


def resource_phases(root,batch,window):
    stable=read(root/'stable-headroom.json');start=read(batch/'native-start-headroom.json')
    samples=list(lines(batch/'resources.jsonl'));native_at=timestamp(window.get('benchmark_started_at_utc'))
    grouped={'services_before_native':[],'native_running_drain_and_export':[]}
    for r in samples:
        at=timestamp(r.get('at_utc'))
        grouped['services_before_native' if native_at is not None and at is not None and at<native_at else 'native_running_drain_and_export'].append(r)
    phase={};identity_rows=[]
    for name,rows in grouped.items():
        available=[r['available_memory_bytes'] for r in rows if type(r.get('available_memory_bytes')) is int]
        by_id={};role_peak=Counter();role_values=defaultdict(list);all_sums=[];issues=[]
        for r in rows:
            roles=Counter();seen=set()
            for proc in r.get('processes',[]):
                identity=(proc.get('pid'),proc.get('create_time'));rss=proc.get('rss');role=proc.get('role')
                if type(identity[0]) is not int or type(identity[1]) not in (int,float) or type(rss) is not int or not role:
                    issues.append('missing_owned_PID_creation_role_or_RSS');continue
                if identity in seen: issues.append('duplicate_PID_creation_in_sample');continue
                seen.add(identity);roles[role]+=rss
                item=by_id.setdefault(identity,{'pid':identity[0],'create_time':identity[1],'role':role,'rss_sample_peak_bytes':rss,'peak_at_utc':r.get('at_utc')})
                if item['role']!=role: issues.append('PID_creation_role_changed')
                if rss>item['rss_sample_peak_bytes']: item.update(rss_sample_peak_bytes=rss,peak_at_utc=r.get('at_utc'))
            all_sums.append(sum(roles.values()))
            for role,value in roles.items():role_peak[role]=max(role_peak[role],value);role_values[role].append(value)
        phase[name]={'samples':len(rows),'available_memory_min_bytes':min(available) if available else None,
                     'available_memory_first_bytes':available[0] if available else None,
                     'available_memory_last_bytes':available[-1] if available else None,
                     'owned_process_rss_sum_sample_peak_bytes':max(all_sums) if all_sums else None,
                     'role_rss_sum_sample_peak_bytes':dict(role_peak),'owned_processes':list(by_id.values()),'issues':issues}
        identity_rows.extend({'phase':name,**v} for v in by_id.values())
    avail=[r.get('available',r.get('available_memory_bytes')) for r in stable.get('samples',[])];avail=[x for x in avail if type(x) is int]
    def point_owned(point):
        processes=point.get('owned_processes',point.get('processes')) if isinstance(point,dict) else None
        if not isinstance(processes,list):return {'owned_processes':None,'owned_rss_bytes':None,'role_rss_bytes':None,'scope':'not sampled; UNKNOWN, not zero'}
        roles=Counter()
        for p in processes:
            if type(p.get('rss')) is not int or type(p.get('pid')) is not int or type(p.get('create_time')) not in (int,float) or not p.get('role'):
                return {'owned_processes':processes,'owned_rss_bytes':None,'role_rss_bytes':None,'scope':'invalid PID+creation/role/RSS evidence'}
            roles[p['role']]+=p['rss']
        return {'owned_processes':processes,'owned_rss_bytes':sum(roles.values()),'role_rss_bytes':dict(roles),'scope':'one direct owned-process snapshot; not a continuous peak'}
    last_stable=stable.get('samples',[{}])[-1] if stable.get('samples') else {}
    phase['prearm_stable']={'samples':len(avail),'seconds':stable.get('seconds'),'passed':stable.get('passed'),
                            'available_memory_min_bytes':min(avail) if avail else None,'available_memory_last_bytes':avail[-1] if avail else None,
                            **point_owned(last_stable)}
    phase['native_start']={'available_memory_bytes':start.get('available'),'required_bytes':start.get('required'),'at_utc':start.get('at_utc'),**point_owned(start)}
    phase['scope']='Host available includes unrelated processes. Owned RSS uses PID+creation identities and simultaneous role sums; separate from gateway-only sampled RSS retention gate.'
    return phase,identity_rows


def guard_and_timeline(batch,detail,out,distribution,variant):
    by_id={r['response_request_id']:r for r in detail};contexts=[];clocks=[];timelines=[];initial=[];seen=set()
    phase=Counter();phase_supported=Counter();phase_triggered=Counter();directions=Counter();missing_guard=0;occupancy=defaultdict(list)
    for r in lines(batch/'native/gateway.stdout.log'):
        if r.get('msg')!='request':continue
        rid=r.get('request_id');ctx=r.get('decode_guard_decision')
        if rid not in by_id:
            if isinstance(ctx,dict) and ctx.get('warmup') is True:initial.append({'request_id':rid,'guard':ctx,'backend_id':r.get('backend_id')})
            continue
        if rid in seen:raise ValueError('duplicate final request log')
        seen.add(rid);entered=r.get('handler_enter_unix_ns');begin=r.get('gateway_decision_started_elapsed_ms');end=r.get('gateway_decision_completed_elapsed_ms')
        if type(entered) is not int or type(begin) not in (int,float) or type(end) not in (int,float):raise ValueError('missing actual decision clock')
        clocks.append({'request_id':rid,'chosen':r.get('backend_id'),'decision_ns':entered+int(Decimal(str(end))*1000000),
                       'decision_start_ns':entered+int(Decimal(str(begin))*1000000),'decision_uncertainty_ns':1000})
        value={'request_id':rid,'backend_id':r.get('backend_id'),'guard':ctx,'original_route_evidence':r.get('route_decision_evidence'),
               'lottery_limit':'Original weighted lottery explains only original preference; final guard choice uses independent guard predicates.'}
        contexts.append(value)
        if variant=='DG22':
            if not isinstance(ctx,dict):missing_guard+=1
            else:
                raw=ctx.get('phase');name={'initialization':'init','fit':'fit','calibration':'cal','evaluation':'enforce'}.get(raw,'UNKNOWN');phase[name]+=1
                nodes=ctx.get('nodes') or [];supported=len(nodes)==2 and all(n.get('supported') is True for n in nodes)
                for n in nodes:
                    value=n.get('projected_inflight')
                    if type(value) is int:occupancy[n.get('instance_id')].append(value-1)
                phase_supported[name]+=int(supported)
                original=ctx.get('Original');chosen=ctx.get('Chosen')
                if chosen!=r.get('backend_id'):raise ValueError('guard final choice/backend correlation mismatch')
                changed=ctx.get('redirected') is True and chosen!=original
                if changed:phase_triggered[name]+=1;directions[(original,chosen)]+=1
        first=r.get('first_visible_ttft_ms');dispatch=r.get('gateway_dispatch_started_elapsed_ms')
        timelines.append({'request_id':rid,'backend_id':r.get('backend_id'),'gateway_selection_ms':end-begin,
                          'gateway_before_first_dispatch_ms':dispatch if type(dispatch) in (int,float) else None,
                          'selection_to_first_visible_body_ms':first-end if type(first) in (int,float) and first>=end else None,
                          'backend_queue_ms':by_id[rid].get('backend_queue_ms'),'backend_prefill_ms':by_id[rid].get('backend_prefill_ms'),
                          'backend_decode_ms':by_id[rid].get('backend_decode_ms')})
    if seen!=set(by_id):raise ValueError('missing final request log/guard association')
    spec=importlib.util.spec_from_file_location('_c30_actual_dispatch',BASE/'scheduler-followup-20261105/guard-screen.py');clock=importlib.util.module_from_spec(spec);spec.loader.exec_module(clock)
    concentration=clock.concentration(clocks,'chosen',min(c['decision_ns'] for c in clocks))
    concentration['scope']='Actual final selected nodes in this C30 closed loop; tie/overlap ambiguity retained; no fake feedback trajectory.'
    native_phase_count=sum(phase.values())
    guard_summary={'native_requests':len(detail),'initialization_requests':len(initial),'phase_counts':dict(phase),
                   'phase_supported_both_nodes':dict(phase_supported),'phase_actual_redirects':dict(phase_triggered),
                   'actual_redirects':sum(phase_triggered.values()),'directions':[{'from':a,'to':b,'requests':n} for (a,b),n in sorted(directions.items())],
                   'missing_guard_context':missing_guard,'phase_population_closed':native_phase_count==len(detail) if variant=='DG22' else None,
                   'guard_snapshot_effective_inflight_by_node':{n:distribution(values) for n,values in occupancy.items()},
                   'attribution_limit':'B24 to DG22 measures S1 plus guard. Sparse/no triggers do not establish an isolated decode-guard benefit.'}
    save(out/'decode-guard-summary.json',guard_summary);save(out/'actual-dispatch-concentration.json',concentration)
    with gzip.open(out/'decode-guard-context.jsonl.gz','wt',encoding='utf-8') as f:
        for r in contexts:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    with gzip.open(out/'request-stage-index.jsonl.gz','wt',encoding='utf-8') as f:
        for r in timelines:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    save(out/'initialization-guard-context.json',initial)
    return guard_summary,concentration


def augment(output,plan):
    summary=read(output/'SUMMARY.json');campaign=Path(plan['campaign_root']);tables=native_tables(output,campaign)
    for arm in summary['arms']:
        import csv
        batch=Path(arm['batch']);index=arm['index'];out=output/f'arm-{index:02d}';root=campaign/f'a{index:02d}'
        with (out/'requests.csv').open(encoding='utf-8-sig',newline='') as f:detail=list(csv.DictReader(f))
        for r in detail:
            r['ttft_ms']=float(r['ttft_ms']);r['tpot_ms_per_Mock_unit']=float(r['tpot_ms_per_Mock_unit']);r['output_Mock_units']=int(r['output_Mock_units'])
            for k in ('backend_queue_ms','backend_prefill_ms'):r[k]=float(r[k]) if r.get(k) else None
        cost=read(batch/'backend-cost-verification.json')
        stages={r['request_id']:r.get('raw_stage_records',[]) for r in cost.get('requests',[]) if not r.get('is_prime')}
        capped=0
        for r in detail:
            source=stages.get(r['response_request_id'],[])
            r['backend_decode_ms']=source[0].get('decode_wall_ms') if len(source)==1 else None
            capped+=int(any(type(s.get('queue_rule_ms')) in (int,float) and type(s.get('max_queue_delay_ms')) in (int,float) and s['max_queue_delay_ms']>0 and s['queue_rule_ms']>=s['max_queue_delay_ms'] for s in source))
        arm['queue_rule_capped_requests']={'count':capped,'denominator':len(detail),'source':'actual backend stage diagnostic rule, not a candidate input'}
        marker=read(batch/'record-end-observation-verification.json');processor=read(batch/'native-processor-ownership-verification.json')
        arm['layout']=validate_layout(plan,read(batch/'window.json'),read(batch/'launch.json'),marker,processor)
        witness=batch/'layout-verification.json'
        if witness.exists():
            raw_worker_ids={v.get('metadata',{}).get('worker_id') for v in lines(batch/'artifacts/profile_export_raw.jsonl')}
            arm['effective_client_layout_witness']=validate_identity_proof(read(witness),read(batch/'artifacts/native-record-end-v1/registry.json'),list(lines(batch/'resources.jsonl')),raw_worker_ids)
        else:arm['effective_client_layout_witness']=None
        initialization=batch/'native/prime/strict-initialization.json'
        arm['strict_initialization_passed']=read(initialization).get('passed') is True if initialization.exists() else None
        quiescence=batch/'dual-backend-quiescence.json'
        arm['dual_backend_quiescence_passed']=read(quiescence).get('passed') is True if quiescence.exists() else None
        arm['memory_phases'],owned=resource_phases(root,batch,read(batch/'window.json'));tables.write_csv(out/'owned-pid-creation-rss.csv',owned)
        arm['decode_guard'],arm['actual_dispatch_concentration']=guard_and_timeline(batch,detail,out,tables.distribution,arm['variant'])
        slowest=sorted(detail,key=lambda r:r['ttft_ms'],reverse=True)[:max(1,math.ceil(len(detail)*.01))]
        arm['slowest_one_percent']={'requests':len(slowest),'denominator':len(detail),'nodes':dict(Counter(r['backend_id'] for r in slowest)),
                                    'request_ids':[r['response_request_id'] for r in slowest]}
        for node,n in arm['per_node'].items():
            rows=[r for r in detail if r['backend_id']==node]
            n['client_all_request_mean_TPOT_ms_per_Mock_unit']=tables.distribution([r['tpot_ms_per_Mock_unit'] for r in rows])
        arm['metric_denominators']={'native_RPS':'unchanged AIPerf observation_duration','Mock_work_per_second':'sum all successful Mock work units / native benchmark_duration',
                                    'mean_TPOT':'arithmetic mean across every native request; not work weighted','NEW_window_P99':'NEW-only nearest rank, first-to-last visible body / (Mock work units-1)'}
        save(out/'summary.json',arm)
    stop_path=HERE/'plan-stop.json';stop=read(stop_path) if stop_path.exists() else {}
    aborted=stop.get('state') in ('aborted','stopped') and stop.get('scope')=='native_C30_w4_RP2_DG22_ABBA_v1' and stop.get('no_further_native_arms') is True
    budget=budget_display(summary['charged_seconds'],summary['round_charge_seconds'],aborted)
    summary.update(scope='Only C30/w4/RP2/60s B24/DG22 ABBA on frozen Mock; no C64 claim',layout={'concurrency':30,'workers':4,'record_processors':2,'issue_seconds':60},
                   original_weighted_score_evidence_scope='Base policy signals only, never a final-guard lottery probability',
                   report_sha256=sha(__file__),metric_denominators={'RPS':'native observation_duration','work':'native benchmark_duration'},
                   budget=budget,unspent_after_protected_seconds=budget['nonprotected_unspent_seconds'],unreserved_seconds=budget['unreserved_seconds'])
    save(output/'SUMMARY.json',summary)
    appendix=['<h2>C30实际闭环、阶段内存及归属RSS</h2><p>主机可用内存包含其他进程影响；归属进程RSS按PID+creation，role为同步和；均与gateway-only RSS验收门分开。</p>']
    import html
    for arm in summary['arms']:
        appendix += [f'<details><summary>臂{arm["index"]} {arm["variant"]}：阶段内存 / DG22 / 实际派发</summary><pre>',html.escape(json.dumps({k:arm[k] for k in ('layout','effective_client_layout_witness','memory_phases','decode_guard','actual_dispatch_concentration','slowest_one_percent')},ensure_ascii=False,indent=2)),'</pre></details>']
    with (output/'complete-metrics.html').open('a',encoding='utf-8') as f:f.write('\n'.join(appendix))
    return summary


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=HERE);args=parser.parse_args();output=args.output_dir.resolve()
    if not output.is_relative_to(HERE):raise ValueError('report output must stay under this unique C30 directory')
    if (output/'SUMMARY.json').exists() or any(output.glob('arm-??')):raise FileExistsError('Preserve earlier postprocessing; use a new --output-dir under this C30 directory')
    output.mkdir(parents=True,exist_ok=True);plan=read(HERE/'plan.json')
    # Reject wrong geometry before producing any derived arm files.
    for i in range(1,5):
        root=Path(plan['campaign_root'])/f'a{i:02d}'
        if completion_receipt(root) is not None:
            batch=root/'batches'/CASE
            validate_layout(plan,read(batch/'window.json'),read(batch/'launch.json'),read(batch/'record-end-observation-verification.json'),read(batch/'native-processor-ownership-verification.json'))
    module=report_module(output,plan);module.main();summary=augment(output,plan)
    print(json.dumps({'C':30,'arms':len(summary['arms']),'output':str(output),'no_new_business_requests':True}))


if __name__=='__main__':main()
