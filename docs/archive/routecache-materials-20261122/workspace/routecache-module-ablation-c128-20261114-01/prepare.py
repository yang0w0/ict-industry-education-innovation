"""Freeze and build a sequential, owned C128 AIPerf module experiment."""
import copy, hashlib, json, os, platform, shutil, subprocess, time
from pathlib import Path
import psutil

R = Path(__file__).resolve().parent
W = R.parent
SOURCE = W / 'routecache-stage-delivery-20261106/ch15-main'
PRIOR = W / 'aiperf-4mock-5050-c64-20261111-02'
CLIENT = W / 'aiperf-mock-c200-60s-20261103-002925-0bb14c'

def save(name, value):
    p = R / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def sha(p):
    return hashlib.file_digest(Path(p).open('rb'), 'sha256').hexdigest()

def disable(value):
    if isinstance(value, dict):
        for k, v in value.items():
            if k == 'enabled':
                value[k] = False
            else:
                disable(v)

def main():
    started = time.perf_counter()
    for name in ['bin', 'temp', 'mmap', 'configs', 'runs', 'dependencies']:
        (R / name).mkdir(exist_ok=True)
    commit = subprocess.check_output(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'], text=True).strip()
    status = subprocess.check_output(['git', '-C', str(SOURCE), 'status', '--porcelain'], text=True)
    assert not status.strip(), 'Published source has changed; do not build a dirty candidate.'
    inputs_started = time.perf_counter()
    for name in ['inputs.jsonl', 'labels.jsonl', 'primes.json']:
        shutil.copy2(PRIOR / name, R / name)
    labels = [json.loads(x) for x in (R/'labels.jsonl').read_text('utf-8').splitlines()]
    inputs = [json.loads(x) for x in (R/'inputs.jsonl').read_text('utf-8').splitlines()]
    assert len(inputs) == len(labels) == 65536
    assert all(x['cohort'] == ('NEW' if i % 2 == 0 else 'REPEAT') for i, x in enumerate(labels))
    assert len({json.dumps(x['payload'], sort_keys=True, ensure_ascii=False) for x in inputs}) == 65536
    inputs_seconds = time.perf_counter()-inputs_started
    cfg = json.loads((PRIOR / 'config.json').read_text('utf-8-sig'))
    disable(cfg)
    cfg['server']['listen'] = '127.0.0.1:19490'
    cfg['models'][0]['cache_revision'] = 'module-ablation-c128-v1'
    for i, ep in enumerate(cfg['models'][0]['endpoints']):
        ep.update(url=f'http://127.0.0.1:{19401+i}', id=f'mock-{i+1}', weight=1)
    cfg['logging'] = dict(level='warn', access_log=False)
    cfg['routing'].update(log_decisions=False, max_concurrency_per_instance=0, strategy='weighted_cost')
    cfg['routing']['weights']['prefix_affinity'] = 0
    cfg['prefix']['enabled'] = False
    cfg['retry'] = dict(enabled=False, budget_ratio=.05, budget_burst=5)
    cfg['cache']['policy']['deny_stream'] = False
    l3 = cfg['cache']['l3']
    l3['embedding']['endpoint'] = 'http://127.0.0.1:19481/v1/embeddings'
    l3['reranker']['endpoint'] = 'http://127.0.0.1:19482/rerank'
    l3['vector_store'].update(address='http://127.0.0.1:19433', collection='module_ablation_c128_v1')
    l3['knowledge_revision'] = 'module-ablation-c128-v1'
    l3['stage1']['enabled'] = False
    # Freeze production score gates from the previous configured example, before any results.
    assert l3['score']['threshold'] == .92 and l3['score']['margin'] == .08
    cfg['cache']['l1']['admission']['enabled'] = False
    arms = []
    def arm(name, title, mode='round_robin', enabled=(), reference='B0', **updates):
        c = copy.deepcopy(cfg)
        for key, value in updates.items():
            c[key] = value
        save(f'configs/{name}.json', c)
        arms.append(dict(name=name, title=title, mode=mode, enabled=list(enabled), reference=reference))
    arm('D0', '直连轮询基线', mode='direct', reference=None)
    arm('B0', '网关全关闭基线', reference=None)
    logcfg = copy.deepcopy(cfg['logging']); logcfg.update(level='info', access_log=True)
    arm('M1', 'M1 结构化日志及访问日志', enabled=['logging'], logging=logcfg)
    mc = copy.deepcopy(cfg['metrics']); mc['enabled'] = True
    arm('M2', 'M2 指标采集', enabled=['metrics'], metrics=mc)
    arm('M7', 'M7 动态调度', mode='dynamic', enabled=['routing', 'collector_required'])
    cache = copy.deepcopy(cfg['cache']); cache['enabled'] = True
    arm('M8_exact', 'M8 精确缓存 L1/L2/合并整体', enabled=['cache'], cache=cache)
    cache3 = copy.deepcopy(cache); cache3['l3']['enabled'] = True
    arm('M8_semantic', 'M8 语义缓存整体（精确零重复负对照）', enabled=['cache', 'cache.l3'], cache=cache3)
    prefix = copy.deepcopy(cfg['prefix']); prefix['enabled'] = True
    route = copy.deepcopy(cfg['routing']); route['weights']['prefix_affinity'] = .2
    arm('M9_dependency', 'M9 前缀亲和依赖对照', mode='dynamic', reference='M7',
        enabled=['routing_required', 'collector_required', 'prefix'], prefix=prefix, routing=route)
    rate = copy.deepcopy(cfg['rate_limit']); rate.update(enabled=True, default_qps=1000000,
        default_burst=1000000, global_qps=1000000, global_burst=1000000)
    arm('M10', 'M10 限流检查（不触发拒绝）', enabled=['rate_limit'], rate_limit=rate)
    retry = copy.deepcopy(cfg['retry']); retry['enabled'] = True
    arm('M11_retry', 'M11 重试开关（零故障负对照）', enabled=['retry'], retry=retry)
    arm('B1', '结束基线漂移检查')
    source_files = subprocess.check_output(['git','-C',str(SOURCE),'ls-files','cmd','internal','services/mock-backend','tools/baseline','go.mod','go.sum'],text=True).splitlines()
    source_pins = {name:sha(SOURCE/name) for name in source_files if (SOURCE/name).is_file()}
    env = os.environ.copy()
    env.update(GOTOOLCHAIN='local', GOENV='off', CGO_ENABLED='0', GOMAXPROCS='4',
        TEMP=str(R/'temp'), TMP=str(R/'temp'), GOTMPDIR=str(R/'temp'),
        GOCACHE=str(W/'routecache-audit-opt-20261111-01/gocache'))
    command = [str(W/'routecache-audit-opt-20261111-01/toolchain/go/bin/go.exe'), 'build', '-p=2', '-mod=readonly', '-trimpath', '-buildvcs=false',
        '-o', str(R/'bin')+os.sep, './cmd/gateway', './services/mock-backend', './tools/baseline']
    build_started = time.perf_counter()
    with (R/'build.log').open('wb') as log:
        result = subprocess.run(command,cwd=SOURCE,env=env,stdout=log,stderr=subprocess.STDOUT)
    assert result.returncode == 0, 'See build.log'
    build_seconds = time.perf_counter()-build_started
    version = subprocess.check_output([str(CLIENT/'venv/Scripts/aiperf.exe'),'--version'],text=True).strip()
    save('manifest.json', dict(schema='module-ablation-c128-v1', source=str(SOURCE), source_commit=commit,
        source_clean=True, source_sha256=source_pins, inputs_sha256=sha(R/'inputs.jsonl'),
        labels_sha256=sha(R/'labels.jsonl'), prime_sha256=sha(R/'primes.json'),
        binaries={p.name:sha(p) for p in (R/'bin').glob('*.exe')},
        aiperf_version=version, aiperf_exe=str(CLIENT/'venv/Scripts/aiperf.exe'),
        platform=platform.platform(), cpu_logical=psutil.cpu_count(), cpu_physical=psutil.cpu_count(logical=False),
        memory_total_bytes=psutil.virtual_memory().total, memory_available_bytes=psutil.virtual_memory().available,
        disk_free_bytes=shutil.disk_usage(R).free, concurrency=128, dispatch_seconds=60, grace_seconds=120,
        seed=20261114, output_work_units=128, planned_new=32768, planned_semantic_repeat=32768,
        exact_duplicates=0, prime_per_arm=4, arms=arms, build_command=command,
        timings=dict(inputs_validation_seconds=inputs_seconds, build_seconds=build_seconds,
            preparation_seconds=time.perf_counter()-started),
        mock=dict(fast_nodes=2, slow_nodes=2, fast_base_ms=120,slow_base_ms=260,fast_tpot_ms=8,
            slow_tpot_ms=14,queue_threshold=16,queue_slope_ms=40,max_queue_delay_ms=1500,
            max_inflight=200,prefix_cache_capacity=0,deterministic_request_seed=True),
        limitations=['Mock work units are not real model tokens; GPU NOT_RUN.',
            'Mandatory HTTP/auth/backend/config plumbing is fixed, not switchable modules.',
            'M7 requires registry/collector. M9 cannot be enabled under round_robin; compared with M7 only.',
            'L1/L2/SingleFlight lack independent switches; M8_exact is the atomic configurable unit.',
            'All prompts are distinct and single-turn without shared prefixes; exact-cache/prefix negative controls.',
            'Sequential closed-loop 60s arms consume different prefix lengths of the same frozen sequence.',
            'Alternating 50/50 requests may leave one extra request at the time boundary; no post-hoc deletion.',
            'One minute and one primary observation per case are diagnostic, not significance or real-GPU acceptance.']))
    print('PREPARED',json.dumps(dict(commit=commit,aiperf=version,arms=len(arms),build_seconds=build_seconds)),flush=True)

if __name__ == '__main__':
    main()
