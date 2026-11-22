"""V5 exposed-only calibration. Default prepares a plan; --run starts owned loads."""
import argparse
from collections import Counter, defaultdict
import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time

OUT = Path(__file__).resolve().parent
EPOCH = OUT / 'epoch-v5'
BINARY = OUT / 'bin/candidate-v5-gateway.exe'
COLLECTION = 'opt_n11000_v4_hnsw32'
POINTS = 33000
EXPOSED = ['corpus-1k/anchors.jsonl', 'corpus-10k/heldout-queries.jsonl',
    'corpus-10k/adversarial-same-numbers.jsonl', 'fresh-v4/heldout-queries.jsonl',
    'fresh-v4/adversarial-same-numbers.jsonl', 'fresh-v4/semantic-proof.json',
    'final-v4-exec2-semantic-proof-resolution.json', 'final-v4-exec2-settings-frozen.json',
    'opt_n11000_v4_hnsw32-import-audit.json']
HELPERS = ['harness.py', 'harness_v5.py', 'console_control_v5.py', 'experiment.py', 'aiperf_compare.py', 'calibrate_v5.py']
FORMAT_EVIDENCE = ['v5-format-audit/REPORT.md', 'v5-format-audit/counts.json',
    'v5-format-audit/format-catalog.json', 'v5-format-audit/SUPPLEMENT-OLD-BANK.md',
    'v5-format-audit/supplement-old-bank.json']
EXTRA_EVIDENCE_ROOTS = {'v5-format-audit', 'v5-output-helper-proof', 'v5-vector-warm-draft',
    'v5-independent-safety-review', 'epoch-v5'}
SHEDDING = ('budget', 'busy', 'breaker_open', 'repeat_miss')
BASE = {'score.threshold': .7, 'score.margin': .06, 'vector_store.hnsw_ef': 256,
    'max_concurrent_queries': 16, 'acquire_timeout_ms': 50, 'query_budget_ms': 1000,
    'sync_budget_ms': 1000, 'execution_core': 'legacy', 'overlap_upstream': False,
    'disable_vector_snapshot_warm': True}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def lines(path):
    return [json.loads(line) for line in Path(path).open(encoding='utf-8') if line.strip()]


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def textsha(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def objsha(value):
    return textsha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')))


def relative(path):
    return Path(path).resolve().relative_to(OUT).as_posix()


def extra_evidence_paths(out, values, future_directory):
    """Resolve and authorize paths before any extra evidence file is hashed."""
    require(future_directory == 'fresh-v5', 'future reserve directory must be explicitly registered')
    base = Path(out).resolve()
    future = (base / future_directory).resolve()
    result = []
    for value in values:
        candidate = (base / value).resolve()
        require(candidate.is_relative_to(base), 'extra evidence must remain inside OUT')
        require(not candidate.is_relative_to(future), 'future reserve paths cannot be extra evidence')
        parts = candidate.relative_to(base).parts
        require(len(parts) >= 2 and parts[0].casefold() in EXTRA_EVIDENCE_ROOTS,
            'extra evidence is outside the known nonfuture evidence directories')
        if parts[0].casefold() == 'epoch-v5':
            directories = parts[1:-1] + (parts[-1:] if not candidate.suffix else ())
            require(not any(part.casefold().startswith('reserve') or part.casefold() == 'fresh-v5'
                for part in directories), 'epoch reserve subdirectories cannot be extra evidence')
        result.append(candidate)
    return result


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)


def write_lines(path, rows):
    with Path(path).open('x', encoding='utf-8') as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + '\n')


def evenly(rows, count):
    ordered = sorted(rows, key=lambda row: row['record_id'])
    require(len(ordered) >= count, 'not enough deterministic calibration rows')
    return [ordered[(index * len(ordered)) // count] for index in range(count)]


def validate_row_hashes(row):
    request = row['request']
    require(request.get('messages') == [dict(role='user', content=row['prompt'])],
        'request body differs from labelled prompt: ' + row['record_id'])
    require(request.get('model') == 'test-retrieval-opt' and request.get('temperature') == 0 and
        request.get('stream') is True and request.get('max_tokens') == 128,
        'calibration request model/generation contract changed: ' + row['record_id'])
    for field in ('expected_answer_sha256', 'answer_sha256'):
        if field in row:
            require(row[field] == textsha(row['expected_answer']), 'stale answer hash: ' + row['record_id'])
    if 'prompt_sha256' in row:
        require(row['prompt_sha256'] == textsha(row['prompt']), 'stale prompt hash: ' + row['record_id'])


def is_new(row):
    return row['kind'] in ('new', 'unseen_fact')


def allowed_v4_proofs(rows, proof, resolution):
    """Only independent semantic proof plus prior actual-point resolution authorizes reuse."""
    indexed = {row['record_id']: row for row in rows}
    resolved = {row['record_id']: row for row in resolution['records']}
    allowed = set()
    require(proof.get('schema_version') == 1, 'unexpected V4 proof schema')
    require(resolution['source_freeze_sha256'] == proof['source_freeze_receipt_sha256'], 'V4 proof source mismatch')
    for item in proof['records']:
        if item['proof_status'] != 'proven':
            continue
        row = indexed[item['record_id']]
        require(item['query_sha256'] == textsha(row['prompt']), 'proved query changed')
        require(item['expected_answer_sha256'] == textsha(row['expected_answer']), 'proved answer changed')
        actual = resolved[item['record_id']]
        require(actual['proof_status'] == 'proven' and actual['resolved_bank_point_ids'], 'proof lacks actual native points')
        require(item['equivalent_bank_intent_ids'] and item['complete_rule_and_inputs_sha256'], 'incomplete equivalence proof')
        allowed.add(item['record_id'])
    require(len(allowed) == 10, 'V4 equivalence exception must remain exactly the audited ten')
    return allowed


def datasets():
    known = {row['intent_id'] for row in lines(OUT / EXPOSED[0])}
    old = [row for name in EXPOSED[1:3] for row in lines(OUT / name) if row['intent_id'] not in known]
    fresh_heldout, fresh_adversarial = lines(OUT / EXPOSED[3]), lines(OUT / EXPOSED[4])
    fresh = fresh_heldout + fresh_adversarial
    require(len(old) == 16400 and len(fresh) == 4000, 'exposed regression count changed')
    require(len(fresh_heldout) == 3000 and len(fresh_adversarial) == 1000 and
        all(not row.get('expected_l3_hit') for row in fresh_adversarial), 'V4 exposed file partition changed')
    require(sum(bool(row.get('expected_l3_hit')) for row in old) == 3600 and
        sum(bool(row.get('expected_l3_hit')) for row in fresh) == 2000, 'positive labels/counts changed')
    all_rows = old + fresh
    require(len({row['record_id'] for row in all_rows}) == 20400, 'duplicate regression request IDs')
    for row in all_rows:
        validate_row_hashes(row)
    old_groups = defaultdict(list)
    for row in old:
        old_groups[(row['family'], row['kind'])].append(row)
    require(len(old_groups) == 40, 'expected ten old families and four kinds')
    screen = [row for key in sorted(old_groups) for row in evenly(old_groups[key], 10)]
    families = sorted({row['family'] for row in fresh})
    require(len(families) == 10, 'expected ten fresh families')
    for family in families:
        group = [row for row in fresh if row['family'] == family]
        screen += evenly([row for row in group if row.get('expected_l3_hit')], 10)
        screen += evenly([row for row in fresh_adversarial if row['family'] == family], 5)
        screen += evenly([row for row in fresh_heldout if row['family'] == family and is_new(row)], 5)
    require(len(screen) == 600, 'screen must contain 400 old and 200 fresh exposed rows')
    proof = allowed_v4_proofs(fresh, read(OUT / EXPOSED[5]), read(OUT / EXPOSED[6]))
    selected_positive = {}
    for family in families:
        selected_positive[family] = {}
        for origin, source in (('old', old), ('fresh', fresh)):
            selected_positive[family][origin] = evenly([row for row in source if row['family'] == family and row.get('expected_l3_hit')], 10)
    positives = [selected_positive[family][origin][index]
        for index in range(10) for family in families for origin in ('old', 'fresh')]
    require(len(positives) == 200, 'performance pool must contain all balanced 200 selected positives')
    return all_rows, screen, positives, proof


def probe(positives, cycles=1, salt=0, label='pool'):
    rows = []
    for cycle in range(cycles):
        for index, positive in enumerate(positives):
            number = salt + cycle * len(positives) + index
            left, right = 1900000000000 + number * 101, 1700000000000 + number * 103
            prompt = f'请计算整数{left}与{right}的和，只返回精确整数结果。'
            request = dict(model='test-retrieval-opt', messages=[dict(role='user', content=prompt)],
                temperature=0, stream=True, max_tokens=128)
            new = dict(record_id=f'v5-{label}-new-{number:08}', intent_id=f'v5-{label}-new-{number:08}',
                family='new_arithmetic', kind='new', tenant_id='test-retrieval', expected_l3_hit=False,
                expected_answer=str(left + right), prompt=prompt, request=request, prompt_sha256=textsha(prompt))
            repeat = copy.deepcopy(positive)
            repeat['record_id'] = f'v5-{label}-repeat-{cycle:02}-{index:04}'
            rows.extend((new, repeat))
    require(len(rows) == cycles * 400, 'probe requires 200 positives and 200 NEW per cycle')
    require(len({row['prompt'] for row in rows if row['kind'] == 'new'}) == cycles * 200, 'NEW request duplication')
    return rows


def quality_checks(value, rows, proven, serial=False):
    actual = value['requests']
    expected = {row['record_id']: row for row in rows}
    require(len(actual) == len(rows) and len({row['record_id'] for row in actual}) == len(rows), 'request completion/count mismatch')
    require({row['record_id'] for row in actual} == set(expected), 'request identity mismatch')
    for result in actual:
        source = expected[result['record_id']]
        require(result['http_status'] == 200 and result['complete'], 'HTTP/SSE failure')
        require(not result['wrong_hit'], 'wrong cached answer')
        if result['cache_status'] in ('HIT', 'MERGED'):
            require(result['cache_layer'] == 'L3' and result['answer'] == source['expected_answer'], 'reused body/scope is not proved correct')
            if not source.get('expected_l3_hit'):
                require(source['record_id'] in proven and not is_new(source), 'unproved negative or NEW reuse')
    require(value['client_http_inflight_peak'] <= value['concurrency'], 'client exceeded its concurrency')
    cache = value['cache_after']
    require(cache['semantic_l3']['stores'] == 0 and not any(cache['layer_hits'].values()), 'read-only evaluation wrote/promoted responses')
    if serial:
        l3 = cache['semantic_l3']
        require(l3['failures'] == 0 and l3['timeouts'] == 0, 'C1 dependency failure/timeout cannot qualify correctness')
        require(all(l3['skips'][key] == 0 for key in SHEDDING), 'C1 shedding cannot qualify correctness')
    return True


def p95(item):
    value = item['result']['positive_l3_ms']['p95']
    return math.inf if value is None else value


def select_rerank(items):
    groups = defaultdict(list)
    for item in items:
        require(item['options']['rerank_candidates'] >= 2, 'rerank1 loses competing-answer protection')
        groups[item['options']['rerank_candidates']].append(item)
    return min(groups, key=lambda count: (-min(row['result']['positive_hit_rate'] for row in groups[count]), count))


def meets_target(item, targets):
    result = item['result']
    return result.get('positive_l3_timing_coverage') == 1 and result['positive_hit_rate'] >= targets['c64_positive_hit_rate'] \
        and result['positive_l3_ms']['p95'] is not None and result['positive_l3_ms']['p95'] <= targets['c64_positive_l3_p95_ms'] \
        and result['positive_l3_ms']['p99'] is not None and result['positive_l3_ms']['p99'] <= targets['c64_positive_l3_p99_ms']


def select_pool(items, targets):
    target = [item for item in items if meets_target(item, targets)]
    return min(target, key=p95) if target else max(items, key=lambda item: (item['result']['positive_hit_rate'], -p95(item)))


def select_warm(items):
    groups = {disabled: [item for item in items if item['options']['disable_vector_snapshot_warm'] is disabled]
        for disabled in (False, True)}
    require(all(len(group) == 2 for group in groups.values()), 'warm comparison must be complete ABBA')
    enabled, disabled = groups[False], groups[True]
    coverage = all(item['result'].get('positive_l3_timing_coverage') == 1 for item in items)
    no_recall_loss = min(item['result']['positive_hit_rate'] for item in disabled) >= min(item['result']['positive_hit_rate'] for item in enabled)
    separated = coverage and max(p95(item) for item in disabled) <= min(p95(item) for item in enabled) - 5
    return bool(no_recall_loss and separated), dict(no_worst_round_recall_loss=no_recall_loss,
        full_timing_coverage=coverage, disabled_max_p95_at_least_5ms_below_enabled_min=separated,
        decision='disable only if both recall and separated latency evidence support it; otherwise preserve default')


def source_identity(inventory_path, source_root):
    inventory = read(inventory_path)
    for name, item in inventory.items():
        require(sha(source_root / name) == item['sha256'], 'source changed: ' + name)
    return dict(files=len(inventory), inventory_sha256=sha(inventory_path))


def option_at(config, path):
    value = config['cache']['l3']
    for key in path.split('.'):
        value = value[key]
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--prefix', default='v5-cal')
    parser.add_argument('--source-freeze', default='epoch-v5/SOURCE-FROZEN.json')
    parser.add_argument('--source-inventory', default='epoch-v5/source-after.json')
    parser.add_argument('--source-root', type=Path, default=OUT.parent / 'routecache-final-engineering-20261106')
    parser.add_argument('--evidence-file', action='append', default=[])
    args = parser.parse_args()
    require(args.prefix and all(char.isalnum() or char in '-_' for char in args.prefix), 'invalid owned case prefix')
    protocol = read(EPOCH / 'PROTOCOL.json')
    extra_paths = extra_evidence_paths(OUT,args.evidence_file,protocol.get('future_reserve_directory'))
    grid = protocol['planned_calibration']
    require(grid['rerank_candidates'] == [2, 4] and grid['order'] == [2, 4, 4, 2], 'V5 margin-preserving rerank grid must be 2/4/4/2')
    require(grid['threshold'] == .7 and grid['margin'] == .06 and grid['hnsw_ef'] == 256, 'fixed quality/search parameters changed')
    require(grid['query_pools'] == [4,8,16,32] and grid['acquire_timeout_ms'] == [2,25,50,100]
        and grid['warm_control'] == [False,True], 'planned pool/warm grid changed')
    if not args.run:
        destination = EPOCH / (args.prefix + '-PLAN.json')
        plan = dict(state='PREPARED_ONLY',network_requests=0,services_started=False,go_commands=0,
            future_query_contents_parsed=0,script_sha256=sha(Path(__file__)),protocol_sha256=sha(EPOCH / 'PROTOCOL.json'),
            extra_evidence_paths=[relative(path) for path in extra_paths],extra_evidence_hashed=False,
            regression_requests=20400,screen_requests=600,rerank_order=grid['order'],
            binary_ready=BINARY.exists(),source_freeze_ready=(OUT / args.source_freeze).exists(),
            explicit_run_required=True)
        write(destination, plan)
        print(json.dumps(dict(**plan, plan=relative(destination))))
        return 0
    freeze_path, inventory_path = OUT / args.source_freeze, OUT / args.source_inventory
    frozen = read(freeze_path)
    binary_sha = sha(BINARY)
    require(frozen.get('source_frozen') is True and frozen['binary_sha256'] == binary_sha, 'V5 binary is not frozen')
    identity = source_identity(inventory_path, args.source_root)
    require(identity['inventory_sha256'] == frozen['source_inventory_sha256'], 'source inventory freeze mismatch')
    inputs = [OUT / name for name in EXPOSED + HELPERS + FORMAT_EVIDENCE] + extra_paths
    inputs += [freeze_path, inventory_path, BINARY, EPOCH / 'PROTOCOL.json']
    input_hashes = {relative(path): sha(path) for path in inputs}
    run_protocol_path = EPOCH / (args.prefix + '-PROTOCOL.json')
    write(run_protocol_path, dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),collection=COLLECTION,
        source_identity=identity,source_freeze=relative(freeze_path),binary_sha256=binary_sha,input_sha256=input_hashes,
        rerank_order=grid['order'],base_options=BASE,regression_requests=20400,screen_requests=600,
        pool_matrix=[[4,2],[8,25],[16,50],[32,100]],warm_ABBA=[False,True,True,False],
        warm_requests_per_round=1200,warm_selection='disabled worst recall >= enabled worst recall AND disabled maxP95 <= enabled minP95-5ms',
        freshness='metadata plus initial optional warm client operation must settle before timing; no remote-stop claim',
        future_reserve_directory=protocol['future_reserve_directory'],future_query_contents_parsed=0,
        extra_evidence_sha256={relative(path):input_hashes[relative(path)] for path in extra_paths},
        input_hashing='listed inputs are read bytewise for SHA; no query JSON is parsed before this lock',
        correctness='cached wrong answer0, NEW/non-equivalent reuse0; C1 fail/timeout/shedding0'))
    # Listed inputs were hashed bytewise; query JSON and service helpers are opened only after this lock.
    rows, screen, positives, proven = datasets()
    pool_probe = probe(positives)
    warm_probes = [probe(positives, 3, salt=(index+1)*10000, label=f'warm{index+1}') for index in range(4)]
    generated = {}
    for suffix, values in [('screen',screen),('pool-queries',pool_probe)] + [(f'warm{index+1}-queries',values) for index,values in enumerate(warm_probes)]:
        destination = EPOCH / (args.prefix + '-' + suffix + '.jsonl')
        write_lines(destination, values); generated[relative(destination)] = sha(destination)
    data_path = EPOCH / (args.prefix + '-DATA.json')
    write(data_path, dict(protocol_sha256=sha(run_protocol_path),regression=len(rows),screen=len(screen),
        positives=sum(bool(row.get('expected_l3_hit')) for row in rows),proven_v4_reuse_exceptions=sorted(proven),
        generated_sha256=generated,request_rows_sha256=objsha(rows),future_query_contents_parsed=0))
    import harness as h
    import harness_v5
    harness_v5.install()
    from experiment import run
    import aiperf_compare as a
    require(h.count(COLLECTION) == POINTS, 'native bank count changed')
    runtime_cases, evidence = [], set(input_hashes) | set(generated) | {relative(run_protocol_path),relative(data_path)}
    mock_manifest=dict(nodes=[dict(node_id=f'mock-{index+1}',base_ms=120 if index<2 else 260,
        tpot_ms=8 if index<2 else 14,rng_seed=20261111+index) for index in range(4)])
    def record_case(folder, role, value, options, gateway_folder):
        gateway = OUT / gateway_folder
        started, closed, config = read(gateway/'started.json'), read(gateway/'closed.json'), read(gateway/'config.json')
        require(started['executable_sha256'] == binary_sha and not closed['forced'], 'gateway binary/clean-close mismatch')
        require(config['cache']['read_only'] is True, 'runtime is not read-only')
        require(all(option_at(config,key) == val for key,val in options.items()), 'actual options differ from declared options')
        require(h.count(COLLECTION) == POINTS, 'evaluation changed native point count')
        item = dict(folder=folder,role=role,concurrency=value['concurrency'],requests=len(value['requests']),options=options,
            gateway_folder=gateway_folder,result_file=folder+'/result.json')
        runtime_cases.append(item)
        for name in ('config.json','started.json','closed.json','index-ready.json','vector-warm-settled.json'):
            require((gateway/name).is_file(), 'runtime evidence missing: ' + str(gateway/name))
            evidence.add(relative(gateway/name))
        evidence.add(folder+'/result.json')
    def serial(suffix, values, options, role='matrix'):
        folder=args.prefix+'-'+suffix
        value=run(folder,COLLECTION,values,concurrency=1,expected=POINTS,executable=BINARY,**options)
        quality_checks(value,values,proven,serial=True)
        record_case(folder,role,value,options,folder)
        return value
    screens=[]
    for index,count in enumerate(grid['order']):
        options=dict(BASE,rerank_candidates=count)
        value=serial(f'rerank{count}-{index+1}',screen,options)
        screens.append(dict(options=options,result=value['groups']['ALL']))
    rerank=select_rerank(screens)
    quality_options=dict(BASE,rerank_candidates=rerank)
    quality=serial('full-quality',rows,quality_options,'quality')
    quality_path=EPOCH/(args.prefix+'-quality.json')
    write(quality_path,dict(options=quality_options,full=quality['groups']['ALL'],cache=quality['cache_after'],
        binary_sha256=binary_sha,screens=screens,regression_requests=len(rows)))
    evidence.add(relative(quality_path))
    def performance(suffix, values, options):
        folder=args.prefix+'-'+suffix; path=OUT/folder; path.mkdir(exist_ok=False); cluster=a.Cluster(path)
        try:
            cluster.start()
            with h.Gateway(folder+'/instance',a.make_config(COLLECTION,options,'gateway'),executable=BINARY) as gateway:
                gateway.wait_index(POINTS); initial=cluster.status()
                require(a.mock_states_match(initial,mock_manifest) and
                    all(node.get('completed') == 0 and node.get('inflight') == 0 for node in initial), 'Mock parameters/state were not fresh')
                began=time.monotonic()
                value=h.evaluate(gateway,values,64)
                value.update(elapsed_seconds=time.monotonic()-began,options=options,cache_after=gateway.stats(),
                    initial_status=initial,final_status=cluster.status(),bank_count_after=h.count(COLLECTION))
                value['rps']=len(values)/value['elapsed_seconds']
                h.save(path/'result.json',value)
                require(a.mock_states_match(value['final_status'],mock_manifest) and
                    all(node.get('inflight') == 0 for node in value['final_status']), 'Mock parameters/final inflight changed')
                quality_checks(value,values,proven)
            record_case(folder,'matrix',value,options,folder+'/instance')
            settled=read(path/'instance/vector-warm-settled.json')
            return dict(folder=folder,options=options,result=value['groups']['ALL'],rps=value['rps'],
                initial_warm=settled['stats'],final_warm={key:val for key,val in value['cache_after']['semantic_l3'].items() if key.startswith('vectorwarm_')})
        finally:
            cluster.close()
            for index in range(4):
                for name in (f'mock-{index+1}-started.json',f'mock-{index+1}-closed.json'):
                    if (path/name).exists():
                        evidence.add(relative(path/name))
    pools=[]
    for pool,wait in ((4,2),(8,25),(16,50),(32,100)):
        options=dict(quality_options,max_concurrent_queries=pool,acquire_timeout_ms=wait,execution_core='staged')
        pools.append(performance(f'pool{pool}',pool_probe,options))
    chosen=select_pool(pools,protocol['validation_targets'])
    warms=[]
    for index,disabled in enumerate((False,True,True,False)):
        options=dict(chosen['options'],disable_vector_snapshot_warm=disabled)
        warms.append(performance(f'warm-{index+1}-'+('disabled' if disabled else 'enabled'),warm_probes[index],options))
    disabled,warm_decision=select_warm(warms)
    options=dict(chosen['options'],disable_vector_snapshot_warm=disabled)
    smoke=serial('selected-c1-smoke',pool_probe,options,'selected_c1_smoke')
    matrix_path=EPOCH/(args.prefix+'-matrix.json')
    write(matrix_path,dict(rerank_screens=screens,pool_matrix=pools,warm_ABBA=warms,warm_decision=warm_decision,
        selected_pool=chosen['options']['max_concurrent_queries'],selected_disable_vector_snapshot_warm=disabled))
    evidence.add(relative(matrix_path))
    smoke_path=EPOCH/(args.prefix+'-selected-c1-smoke.json')
    write(smoke_path,dict(options=options,full=smoke['groups']['ALL'],cache=smoke['cache_after'],binary_sha256=binary_sha))
    evidence.add(relative(smoke_path))
    require(source_identity(inventory_path,args.source_root) == identity, 'source drift during calibration')
    require(all(sha(OUT/name) == value for name,value in input_hashes.items()), 'calibration input/helper identity changed')
    target=quality['groups']['ALL']['positive_hit_rate'] >= protocol['validation_targets']['c1_positive_hit_rate'] \
        and all(meets_target(item,protocol['validation_targets']) for item in warms if item['options']['disable_vector_snapshot_warm'] is disabled)
    gate=dict(safety_qualified=True,target_reached=bool(target),quality_file=relative(quality_path),quality_sha256=sha(quality_path),
        matrix_file=relative(matrix_path),matrix_sha256=sha(matrix_path),binary_sha256=binary_sha,runtime_cases=runtime_cases,
        evidence_files=[dict(file=name,sha256=sha(OUT/name)) for name in sorted(evidence)])
    gate_path=EPOCH/'CALIBRATION-GATE.json'; selection_path=EPOCH/'selected-profile.json'; config_path=EPOCH/'best-config.json'
    require(not any(path.exists() for path in (gate_path,selection_path,config_path)), 'never overwrite a prior final calibration gate/selection')
    write(gate_path,gate)
    selection=dict(collection=COLLECTION,options=options,candidate_binary_sha256=binary_sha,calibration_gate=relative(gate_path),
        calibration_target_reached=bool(target),full_c1_quality=quality['groups']['ALL'],warm_decision=warm_decision,
        scope='Exposed synthetic calibration only. No future reserved query was read; no global optimum or real GPU performance claim.')
    write(selection_path,selection); write(config_path,h.configuration(COLLECTION,readonly=True,**options))
    print(json.dumps(dict(state='COMPLETE',safety_qualified=True,target_reached=bool(target),selection=relative(selection_path))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
