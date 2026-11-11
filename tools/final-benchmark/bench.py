#!/usr/bin/env python3
# --- 模块边界声明 ---
# 模块: M14 压测与材料工具 (tools/)
# 职责: 原生 AIPerf 真实推理基准编排，不 import 网关内部包。
# 接口文档: docs/interfaces/tooling.md
# ---
"""Portable benchmark entry. Offline preview by default; --execute sends traffic."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import tempfile
import gzip

import analyze
import core
import dataset
import native
import observe
import context_probe


def load(file):
    return json.loads(core.path(file).read_text(encoding='utf-8'))


def event(out, kind, **fields):
    with (out/'events.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(dict(at_unix_ns=time.time_ns(),event=kind,**fields),ensure_ascii=False)+'\n')
    print(json.dumps(dict(event=kind,**fields),ensure_ascii=False),flush=True)


def environment(out, cfg):
    versions = {dist.metadata['Name']:dist.version for dist in importlib.metadata.distributions()}
    core.write_json(out/'environment.json', {'python':platform.python_version(),'platform':platform.platform(),
                    'logical_cpus':os.cpu_count(),'packages':versions,
                    'input_config_sha256':dataset.payload_hash(cfg),
                    'sources':{p.name:core.sha(p) for p in core.HERE.glob('*.py')}})


def hooks(cfg, action, role, arm):
    argv = cfg['lifecycle'][action+'_argv']
    if not argv:
        if action=='finish':
            return None
        raise ValueError('Required lifecycle hook missing')
    argv = [sys.executable if a=='{python}' else str(core.path(a)) if a.startswith('./') else a for a in argv]
    if not (arm/'hook-settings.json').exists():
        core.write_json(arm/'hook-settings.json',cfg)
    env = os.environ.copy()
    env.update(ROUTECACHE_BENCH_ROLE=role, ROUTECACHE_BENCH_ARM_DIR=str(arm),
               ROUTECACHE_BENCH_STACK_RECEIPT=str(arm/(action+'-stack.json')),
               ROUTECACHE_BENCH_SETTINGS=str(arm/'hook-settings.json'))
    # No shell evaluation or unbounded output capture. Track owned hook descendants.
    import psutil
    p=psutil.Popen(argv,env=env,cwd=core.ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    seen={(p.pid,p.create_time()):p}
    end=time.monotonic()+cfg['campaign']['hook_timeout_seconds']
    try:
        while p.poll() is None:
            try:
                for child in p.children(recursive=True):
                    seen[(child.pid,child.create_time())]=child
            except psutil.NoSuchProcess:
                pass
            if time.monotonic()>end:
                raise TimeoutError('Lifecycle hook timeout')
            time.sleep(.1)
    finally:
        if any(child.is_running() for child in seen.values()):
            if native.terminate_owned(p,seen):
                raise RuntimeError('Lifecycle hook descendant cleanup could not be confirmed')
    if p.returncode:
        core.write_json(arm/(action+'-failure.json'),{'exit_code':p.returncode,'action':action})
        raise RuntimeError('Lifecycle '+action+' failed (details stay with adapter)')
    if action=='finish':
        return None
    receipt = load(arm/(action+'-stack.json'))
    expected = cfg['topology'][role]
    if receipt.get('schema')!='routecache-stack-receipt-v1' or receipt.get('role')!=role or receipt.get('observed_topology')!=expected:
        raise ValueError('Actual stack receipt does not match frozen topology')
    if not receipt.get('owned') or not receipt.get('evidence') or receipt.get('active_requests')!=0:
        raise ValueError('Need ownership, actual evidence and drained stack')
    if action=='prepare' and not receipt.get('fresh_state'):
        raise ValueError('Arm must start with isolated fresh response/prefix state')
    return receipt


def guard_factory(cfg,out,deadline):
    last = [0.]
    def guard():
        if time.monotonic()>deadline:
            raise TimeoutError('Campaign wall clock budget exceeded')
        if shutil.disk_usage(out).free<cfg['observation']['minimum_free_gib']*1024**3:
            raise RuntimeError('Disk free-space guard')
        if time.monotonic()-last[0]>10:
            size = sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
            if size>cfg['observation']['maximum_output_gib']*1024**3:
                raise RuntimeError('Output artifact budget exceeded')
            last[0]=time.monotonic()
    return guard


def run_arm(cfg, role, concurrency, seconds, folder, inputs, deadline, warm=True,workload='main'):
    folder.mkdir(parents=True,exist_ok=False)
    guard = guard_factory(cfg,folder.parent,deadline)
    prepared = False
    try:
        guard()
        prepared = True
        receipt = hooks(cfg,'prepare',role,folder)
        log_offsets=observe.log_offsets(cfg['observation']['gateway_logs'],role)
        # Stack receipt may identify new PIDs after a restart. No stale PID reuse.
        obs = dict(cfg['observation'], processes=receipt.get('processes',cfg['observation']['processes']))
        obs['metrics'] = [s for s in obs['metrics'] if role in s.get('roles',['B','G'])]
        if warm:
            count = sum(1 for _ in (inputs/'seed.jsonl').open(encoding='utf-8'))
            result = native.run(cfg,role,inputs/'seed.jsonl',folder/'warmup',cfg['campaign']['warmup_concurrency'],
                                cfg['campaign']['warmup_seconds'],count,guard)
            if result['returncode']!=0 or result['error']:
                raise RuntimeError('Native warmup failed')
            analyze.analyze_arm(folder/'warmup',inputs/'seed.labels.jsonl',cfg['campaign']['warmup_seconds'],count,role,finite=True)
            warm_summary = load(folder/'warmup'/'summary.json')
            if not warm_summary['valid'] or warm_summary['counts']['success']!=count:
                raise RuntimeError('Warmup seeds incomplete or invalid')
            time.sleep(cfg['campaign']['settle_seconds'])
        sampler = observe.Sampler(obs,folder/'observations.jsonl',folder)
        sampler.start()
        try:
            cap = sum(1 for _ in (inputs/(workload+'.jsonl')).open(encoding='utf-8'))
            def measured_guard():
                guard()
                sampler.guard()
            process = native.run(cfg,role,inputs/(workload+'.jsonl'),folder/'native',concurrency,seconds,cap,measured_guard)
        finally:
            sampler.close()
        summary = analyze.analyze_arm(folder/'native',inputs/(workload+'.labels.jsonl'),seconds,cap,role)
        rows = list(analyze.jsonlines([folder/'native'/'requests.jsonl']))
        starts=[r['start_ns'] for r in rows if r['start_ns'] is not None]
        ends=[r['end_ns'] for r in rows if r['end_ns'] is not None]
        if starts and ends:
            resources = observe.summarize_samples(folder/'observations.jsonl',min(starts),max(ends),obs)
        else:
            resources = {'validity_failures':['no_request_window']}
        core.write_json(folder/'resources.json',resources)
        if log_offsets:
            logs=observe.collect_logs(log_offsets,folder/'accesslog.jsonl',{r['request_id'] for r in rows if r['request_id']})
            core.write_json(folder/'accesslog-summary.json',logs)
            if logs['rotation_or_truncation'] or not logs['joined_request_ids']:
                summary['validity_failures'].append('access_log_coverage_missing')
        summary['validity_failures'] += resources['validity_failures']
        if process['returncode']!=0 or process['error'] or process['cleanup_alive']:
            summary['validity_failures'].append('native_process_failure')
        summary['stable'] = (summary['success_rate'] or 0)>=cfg['campaign']['min_success_rate']
        if not summary['stable']:
            summary['validity_failures'].append('success_rate_below_gate')
        verified = hooks(cfg,'verify',role,folder)
        if receipt['observed_topology']!=verified['observed_topology']:
            summary['validity_failures'].append('stack_changed')
        summary.update(concurrency=concurrency,seconds=seconds,valid=not summary['validity_failures'])
        core.write_json(folder/'summary.json',summary)
        return summary
    finally:
        if prepared:
            hooks(cfg,'finish',role,folder)


def discover(cfg,out,inputs,deadline):
    exploration = cfg['exploration']
    stop = min(deadline,time.monotonic()+exploration['budget_seconds'])
    levels=list(exploration['initial_levels'])
    results=[]
    idx=unstable=0
    while time.monotonic()<stop:
        if idx==len(levels):
            levels.append(max(levels[-1]+1,math.ceil(levels[-1]*exploration['growth_factor'])))
        c=levels[idx]
        if c>exploration['max_concurrency']:
            break
        overhead=cfg['campaign']['hook_timeout_seconds']*2+cfg['native']['startup_allowance_seconds']+cfg['campaign']['warmup_seconds']+cfg['campaign']['settle_seconds']
        if not core.can_start(stop-time.monotonic(),exploration['seconds'],cfg['native']['grace_seconds'],overhead,arms=2):
            event(out,'exploration_budget_boundary',next_concurrency=c)
            break
        arms={}
        for role in ('B','G'):
            event(out,'explore_start',concurrency=c,role=role)
            arms[role]=run_arm(cfg,role,c,exploration['seconds'],out/f'explore-c{c}-{role}',inputs,stop)
        stable=all(a['valid'] and a['stable'] for a in arms.values())
        results.append({'concurrency':c,'stable':stable,'arms':arms})
        core.write_json(out/f'explore-c{c}.json',results[-1])
        event(out,'explore_complete',concurrency=c,stable=stable)
        unstable=0 if stable else unstable+1
        idx+=1
        if unstable>=exploration['stop_after_unstable']:
            break
    stable=[r for r in results if r['stable']]
    selected=[]
    if len(stable)>=3:
        # Low, throughput knee, highest jointly stable. No claim these are the global limit.
        knee=stable[len(stable)//2]
        for a,b in zip(stable,stable[1:]):
            old=a['arms']['B']['success_rps_issue_window']
            if old and b['arms']['B']['success_rps_issue_window']/old-1<=exploration['plateau_ratio']:
                knee=a
                break
        selected=sorted(set([stable[0]['concurrency'],knee['concurrency'],stable[-1]['concurrency']]))
        if len(selected)!=3:
            selected=[stable[0]['concurrency'],stable[len(stable)//2]['concurrency'],stable[-1]['concurrency']]
    decision={'selected_levels':selected,'tested_levels':[r['concurrency'] for r in results],
              'stable_levels':[r['concurrency'] for r in stable],
              'limit_found':bool(results and not results[-1]['stable']),
              'note':'Only observed configurations; time cap may stop before a capacity ceiling.'}
    core.write_json(out/'levels.json',decision)
    if len(selected)!=3:
        raise RuntimeError('Fewer than three verified stable levels; inspect evidence instead of inventing levels')
    return selected


def campaign(cfg,out,inputs,explore=True):
    core.validate(cfg,bound=True)
    out.mkdir(parents=True,exist_ok=False)
    os.chmod(out,0o700)
    environment(out,cfg)
    core.write_json(out/'doctor.json',doctor(cfg))
    core.write_json(out/'settings.json',cfg)
    deadline=time.monotonic()+cfg['campaign']['budget_seconds']
    result={'status':'RUNNING','pairs':[],'skipped':[],'formal_acceptance':'NOT_EVALUATED'}
    try:
        levels=cfg['campaign']['levels']
        if not levels:
            if not explore:
                raise ValueError('Choose three levels or allow exploration')
            levels=discover(cfg,out,inputs,deadline)
        core.formal_schedule(levels,2)
        # Reserve all mandatory pairs before optional extras.
        for c in levels:
            for rnd in (1,2):
                overhead=(cfg['campaign']['warmup_seconds']+cfg['native']['grace_seconds']+
                          cfg['native']['startup_allowance_seconds']+cfg['campaign']['settle_seconds']+
                          cfg['campaign']['hook_timeout_seconds']*2)
                if not core.can_start(deadline-time.monotonic(),600,cfg['native']['grace_seconds'],overhead,2):
                    result['skipped'].append({'concurrency':c,'round':rnd,'reason':'budget_insufficient_for_pair'})
                    continue
                arms={}
                for role in (('B','G') if rnd==1 else ('G','B')):
                    event(out,'formal_start',concurrency=c,round=rnd,role=role)
                    arms[role]=run_arm(cfg,role,c,600,out/f'formal-c{c}-r{rnd}-{role}',inputs,deadline)
                p=analyze.pair(arms['B'],arms['G'])
                p.update(concurrency=c,round=rnd)
                result['pairs'].append(p)
                event(out,'pair_complete',**p)
        extras=[]
        for c in levels:
            pairs=[p for p in result['pairs'] if p['concurrency']==c]
            if core.needs_extra(pairs,cfg['campaign']['gain_spread']):
                extras.append(c)
        for c in extras:
            overhead=(cfg['campaign']['warmup_seconds']+cfg['native']['grace_seconds']+cfg['native']['startup_allowance_seconds']+
                      cfg['campaign']['settle_seconds']+cfg['campaign']['hook_timeout_seconds']*2)
            if cfg['campaign']['extra_round_max']<1 or not core.can_start(deadline-time.monotonic(),600,cfg['native']['grace_seconds'],overhead,2):
                result['skipped'].append({'concurrency':c,'round':3,'reason':'conditional_extra_budget_unavailable'})
                continue
            arms={role:run_arm(cfg,role,c,600,out/f'formal-c{c}-r3-{role}',inputs,deadline) for role in ('B','G')}
            p=analyze.pair(arms['B'],arms['G'])
            result['pairs'].append(dict(p,concurrency=c,round=3))
        result['status']='COMPLETED' if core.complete_matrix(result['pairs'],levels) else 'INCOMPLETE_OR_INVALID'
    except BaseException as exc:
        result['status']='ABORTED'
        result['error']=type(exc).__name__
        raise
    finally:
        core.write_json(out/'campaign.json',result)
        report(out,result)


def report(out,result):
    lines=['# AIPerf 对照结果','',f'执行状态：{result["status"]}；完整决赛资格：NOT_EVALUATED。',
           '', '所有历史轮次保留；不取最好一轮。失败请求不进入延迟分位，仍计入成功率。', '',
           '| 并发 | 轮 | 有效 | TTFT P99降低 | NEW交付窗口TPOT P99降低 | 成功吞吐提升 | B成功率 | G成功率 |',
           '| --- | --- | --- | --- | --- | --- | --- | --- |']
    def pct(v):
        return f'{v*100:.2f}%' if v is not None else '缺测'
    for p in result['pairs']:
        lines.append(f'| {p["concurrency"]} | {p["round"]} | {not p["invalid"]} | {pct(p["ttft_gain"])} | {pct(p["tpot_gain"])} | {pct(p["throughput_gain"])} | {pct(p["baseline_success_rate"])} | {pct(p["gateway_success_rate"])} |')
    lines+=['','跳过项：',json.dumps(result['skipped'],ensure_ascii=False),'',
            '详细分位数、样本分母及剔除数见每臂 summary.json；资源缺失见 resources.json；逐请求见 requests.csv/jsonl。',
            '闭环两组请求数可能不同，必须结合请求构成、输入/输出长度分布解释；不能将缓存交付速度称为真实模型生成速度。']
    (out/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def doctor(cfg):
    core.validate(cfg,bound=True)
    if importlib.metadata.version('aiperf')!='0.13.0':
        raise ValueError('AIPerf version mismatch')
    result={'python':platform.python_version(),'aiperf':'0.13.0','endpoints':{},'identity_files':{}}
    for role,spec in cfg['topology'].items():
        for url in spec['urls']:
            try:
                state=observe.http_json(url+'/healthz',spec['key_env'])
            except Exception:
                state={'state':'OFFLINE_OR_UNREADY_DEFER_TO_ROLE_PREPARE'}
            result['endpoints'][role+':'+url]=state
    for f in cfg['observation']['identity_files']:
        result['identity_files'][f]=core.sha(core.path(f))
    for env in cfg['observation'].get('identity_envs',[]):
        f=os.environ.get(env)
        if not f or not Path(f).is_absolute():
            raise ValueError('Identity file environment path must be absolute: '+env)
        result['identity_files'][env]=core.sha(f)
    result['gpu']=observe.gpu()
    if cfg['observation']['require_gpu'] and not result['gpu']['ok']:
        raise ValueError('GPU observation unavailable')
    result['metrics']=[observe.scrape(s,cfg['observation']['http_timeout_seconds']) for s in cfg['observation']['metrics']]
    if any((not r['ok'] or not r['samples']) and set(s.get('roles',['B','G']))=={'B','G'}
           for s,r in zip(cfg['observation']['metrics'],result['metrics'])):
        raise ValueError('Required service metrics unavailable')
    result['scope']='Shared engine/file/GPU checks; stopped inactive frontends are checked after role prepare.'
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings',default='tools/final-benchmark/settings.example.json')
    sub=parser.add_subparsers(dest='action',required=True)
    for name in ('plan','doctor','explore','run','exact','context','unpack'):
        p=sub.add_parser(name)
        if name in ('explore','run','exact','context'):
            p.add_argument('--out',required=True)
            if name!='context':
                p.add_argument('--inputs',required=True)
            p.add_argument('--execute',action='store_true')
            if name=='exact':
                p.add_argument('--concurrency',type=int,required=True)
            if name=='context':
                p.add_argument('--tokenizer-env',default='ROUTECACHE_BENCH_TOKENIZER')
        elif name=='unpack':
            p.add_argument('--out',required=True)
        elif name=='plan':
            p.add_argument('--native-parse',action='store_true')
    args=parser.parse_args()
    cfg=load(args.settings)
    core.validate(cfg,bound=False)
    if args.action=='unpack':
        dataset.unpack(core.HERE/'requests',core.path(args.out))
    elif args.action=='doctor':
        print(json.dumps(doctor(cfg),ensure_ascii=False,indent=2))
    elif args.action=='context' and args.execute:
        core.validate(cfg,bound=True)
        out=core.path(args.out)
        out.mkdir(parents=True,exist_ok=False)
        context_probe.prepare(cfg['dataset'],os.environ[args.tokenizer_env],out/'inputs')
        for role in ('B','G'):
            arm=out/role
            arm.mkdir()
            try:
                hooks(cfg,'prepare',role,arm)
                result=native.run(cfg,role,out/'inputs/context.jsonl',arm/'native',1,180,3)
                summary=analyze.analyze_arm(arm/'native',out/'inputs/context.labels.jsonl',180,3,role,finite=True)
                if not summary['valid'] or summary['counts']['sent']!=3 or summary['counts']['success']!=3 or result['returncode']!=0 or result['error'] or result['cleanup_alive']:
                    raise RuntimeError('Context capability check failed')
                labels={r['payload_sha256']:r for r in analyze.jsonlines([out/'inputs/context.labels.jsonl'])}
                for row in analyze.jsonlines([arm/'native/requests.jsonl']):
                    expected=labels[row['payload_sha256']]['tokenized_input_tokens']
                    if row['input_tokens'] is None or abs(row['input_tokens']-expected)>8:
                        raise RuntimeError('Server tokenizer count/truncation differs from context probe')
                hooks(cfg,'verify',role,arm)
            finally:
                hooks(cfg,'finish',role,arm)
    elif args.action=='plan' or not args.execute:
        levels=cfg['campaign']['levels'] or [8,16,32]
        cap=load(core.HERE/'requests/manifest.json')['main']['rows']
        preview={'example_levels_only':not bool(cfg['campaign']['levels']), 'schedule':core.formal_schedule(levels,2),
                 'formal_measurement_seconds':7200,'wall_budget_seconds':cfg['campaign']['budget_seconds'],
                 'conditional_extra_max_pairs':3,'exact_special':'UNDECIDED_DISABLED',
                 'native_command':native.command(cfg,'B',Path('main.jsonl'),Path('preview'),levels[0],600,cap)}
        if getattr(args,'native_parse',False):
            with tempfile.TemporaryDirectory(prefix='routecache-native-parse-') as temp:
                first=Path(temp)/'first-frozen-request.jsonl'
                with gzip.open(core.HERE/'requests'/'main.jsonl.gz','rb') as stream:
                    first.write_bytes(stream.readline())
                argv=native.command(cfg,'B',first,Path(temp)/'preview',levels[0],600,cap)
                preview['resolved']=native.resolve(argv)
                preview['parse_scope']='native CLI configuration with one frozen row, no traffic'
        print(json.dumps(preview,ensure_ascii=False,indent=2))
    else:
        inputs=core.path(args.inputs)
        manifest=load(core.HERE/'requests'/'manifest.json')
        for name in ('main','seed','exact'):
            for suffix,key in (('.jsonl','sha256'),('.labels.jsonl','labels_sha256')):
                if core.sha(inputs/(name+suffix))!=manifest[name][key]:
                    raise ValueError('Unpacked input/label identity mismatch')
        if cfg['dataset']!=manifest['config']:
            raise ValueError('Settings differ from frozen dataset config; bind the served alias to the frozen model')
        doctor(cfg)
        out=core.path(args.out)
        if args.action=='run':
            campaign(cfg,out,inputs)
        elif args.action=='exact':
            core.validate(cfg,bound=True)
            out.mkdir(parents=True,exist_ok=False)
            environment(out,cfg)
            end=time.monotonic()+min(cfg['campaign']['budget_seconds'],1800)
            arms={role:run_arm(cfg,role,args.concurrency,600,out/role,inputs,end,workload='exact') for role in ('B','G')}
            core.write_json(out/'exact-pair.json',analyze.pair(arms['B'],arms['G']))
        else:
            core.validate(cfg,bound=True)
            out.mkdir(parents=True,exist_ok=False)
            environment(out,cfg)
            discover(cfg,out,inputs,time.monotonic()+cfg['exploration']['budget_seconds'])


if __name__=='__main__':
    main()
