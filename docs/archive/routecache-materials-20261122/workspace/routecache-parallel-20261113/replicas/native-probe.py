"""Supplementary native tests; does not rerun the cache owner's H-to-L experiment.

Private empty Qdrant, real sealed gateway/embedding/reranker, closed arithmetic
oracle. Tests launcher concurrency, restart, crash isolation, and actual storage
counterexamples to unsupported shared collection fencing/heat assumptions.
"""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import traceback
import uuid

import httpx
from partition_deploy import Registry, hidden_console, interrupt, sha, validate

ROOT = Path(__file__).resolve().parent
THREAD = '01a1d356-94ce-7d83-a6e0-75562d688688'
CACHE = ROOT.parents[1] / 'l3-lifecycle-goal-20261113-01'
QURL = 'http://127.0.0.1:28433'


def save(path, data):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def window(scope):
    grant = json.loads((ROOT / 'WINDOW-GRANT.json').read_text(encoding='utf-8'))
    now = time.time()
    if grant.get('state') != 'GRANTED' or grant.get('owner_thread') != THREAD or scope not in grant['scope'] or not grant['not_before_unix'] <= now < grant['expires_unix']:
        raise RuntimeError('explicit coordinated window missing, wrong scope, or expired')
    return grant


def wait(label, check, seconds=60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(.1)
    raise TimeoutError(label)


def free_ports(ports):
    for port in ports:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', port))


def fixture_manifest(profile, binary):
    nodes = []
    for tag, port in zip(('a', 'b'), (28490, 28491)):
        cfg = copy.deepcopy(profile['face_configs']['gateway'])
        cfg['server']['listen'] = f'127.0.0.1:{port}'
        cfg['models'][0]['endpoints'] = [dict(id='oracle', url='http://127.0.0.1:28521', weight=1)]
        l3 = cfg['cache']['l3']
        l3['vector_store'].update(address=QURL, collection='replicas_' + tag + '_g0')
        l3['embedding']['endpoint'] = 'http://127.0.0.1:28481/v1/embeddings'
        l3['reranker']['endpoint'] = 'http://127.0.0.1:28482/rerank'
        l3['max_entries'] = 64
        l3['reuse_shadow'].update(enabled=False, mode='shadow')
        l3['answer_guard'] = dict(enabled=True, max_answer_bytes=4096)
        l3['eviction'] = dict(enabled=True, publication_wait=True, owner='replicas_' + tag + '_g0', exclusive_collection=True,
            capacity=12, high_watermark=.8, low_watermark=.5, delete_ratio=.3, strategy='weighted',
            weight_age=.5, weight_frequency=.25, weight_never=.25, new_grace_ms=2000, hit_grace_ms=30000,
            age_scale_ms=2000, frequency_half_life_ms=10000, frequency_scale=2, interval_ms=1000, batch_size=2, work_budget_ms=100)
        nodes.append({'config': cfg})
    manifest = dict(mode='partitioned-single-host', binary=str(binary), binary_sha256=sha(binary), instances=nodes)
    validate(manifest)
    return manifest


def main(label):
    grant = window('native-replicas')
    delegated = json.loads((CACHE / 'delegated-window.json').read_text(encoding='utf-8'))
    assert delegated.get('state') == 'GRANTED' and delegated.get('owner') == 'replicas'
    assert Path(delegated['grant']).resolve() == (ROOT / 'WINDOW-GRANT.json').resolve()
    identity = {k: grant[k] for k in ('owner_thread', 'granted_by_thread', 'not_before_unix', 'scope')}
    claim_key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    (ROOT / 'claims').mkdir(exist_ok=True)
    save(ROOT / 'claims' / (claim_key + '.json'), dict(pid=os.getpid(), label=label, claimed_unix=time.time(),
         grant_sha256=sha(ROOT / 'WINDOW-GRANT.json'), scope='native-replicas', single_use=True, identity=identity))
    prepared = json.loads((ROOT / 'READY-TO-RUN.json').read_text(encoding='utf-8'))
    for relative, digest in prepared['inputs'].items():
        if sha(ROOT / relative) != digest:
            raise RuntimeError('prepared input SHA mismatch: ' + relative)
    out = ROOT / 'runs' / label
    out.mkdir(parents=True, exist_ok=False)
    inputs = ROOT / 'inputs'
    profile = json.loads((inputs / 'profile.json').read_text(encoding='utf-8'))
    binding = json.loads((ROOT / 'NATIVE-BASELINE.json').read_text(encoding='utf-8'))
    binary = Path(prepared['manifest']['binary'])
    assert sha(binary) == binding['gateway_sha256']
    meta = json.loads((inputs / 'fixture-meta.json').read_text(encoding='utf-8'))
    key = meta['api_key']
    headers = {'Authorization': 'Bearer ' + key}
    fixture = json.loads((ROOT / 'source/internal/cache/testdata/answer_guard_counterexample.json').read_text(encoding='utf-8'))
    source = fixture['SourceQuestion']
    target = fixture['TargetQuestion']
    observations, services, controllers, closures = [], [], [], []
    client = httpx.Client(trust_env=False, timeout=8)
    state = {'state': 'ACTIVE', 'pid': os.getpid(), 'scope': 'native-replicas', 'root': str(out), 'grant': grant}
    (ROOT / 'performance-window.json').write_text(json.dumps(state, indent=2), encoding='utf-8')

    def request(method, path, body=None):
        response = client.request(method, QURL + path, json=body)
        response.raise_for_status()
        return response.json()

    def start(role, command, health=None, ports=()):
        if time.time() >= grant['expires_unix']:
            raise RuntimeError('coordinated window expired; no further service admission')
        free_ports(ports)
        log = (out / (role + '.log')).open('xb')
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('QDRANT__', 'LLAMA_ARG_'))}
        env.update({k: str(v) for k, v in profile['required_environment'].items()}, GOMAXPROCS='4')
        proc = subprocess.Popen(command, cwd=out, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **hidden_console())
        services.append((role, proc, log))
        save(out / (role + '-started.json'), {'pid': proc.pid, 'command': command, 'binary_sha256': sha(command[0])})
        if health:
            def ready():
                if proc.poll() is not None:
                    raise RuntimeError(role + ' early exit')
                try:
                    return client.get(health).status_code == 200
                except httpx.HTTPError:
                    return False
            wait(role + ' readiness', ready, 120)
        return proc

    def stop_service(role, proc, log):
        forced = False
        interrupt(proc)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            forced = True
        log.close()
        row = dict(role=role, pid=proc.pid, forced=forced, exit_code=proc.returncode,
                   expected_exit=expected_exit(role, proc.returncode))
        closures.append(row)
        save(out / (role + '-closed.json'), row)

    def expected_exit(role, code):
        return code in ((1,) if role in ('duplicate-denied', 'crash0') else (0, 3221225786))

    def stats(port):
        response = client.get(f'http://127.0.0.1:{port}/debug/cache', headers=headers)
        response.raise_for_status()
        return response.json()['semantic_l3']

    def invoke(port, stream=False, expect=None, question=target):
        response = client.post(f'http://127.0.0.1:{port}/v1/chat/completions', headers=headers,
                               json=dict(model=meta['model'], messages=[dict(role='user', content=question)], temperature=0, max_tokens=128, stream=stream))
        response.raise_for_status()
        if stream:
            records = [line[6:] for line in response.text.splitlines() if line.startswith('data: ')]
            assert records.count('[DONE]') == 1
            packets = [json.loads(s) for s in records if s != '[DONE]']
            answer = ''.join(c.get('delta', {}).get('content', '') or '' for p in packets for c in p.get('choices', []))
            assert any(c.get('finish_reason') == 'stop' for p in packets for c in p.get('choices', []))
        else:
            answer = response.json()['choices'][0]['message']['content']
        assert answer == '面积为 2907 平方厘米。', answer
        row = dict(port=port, stream=stream, status=response.headers.get('X-Cache-Status'), layer=response.headers.get('X-Cache-Layer'), request_id=response.headers.get('X-Request-Id'))
        observations.append(row)
        if expect == 'L3':
            assert (row['status'], row['layer']) == ('HIT', 'L3'), row
        elif expect:
            assert row['status'] == expect, row
        return row

    def controller(name, manifest, instance_index=None):
        path = out / (name + '.json')
        save(path, manifest)
        stop = out / (name + '.stop')
        folder = out / name
        command = [sys.executable, '-B', str(ROOT / 'partition_deploy.py'), 'run', '--manifest', str(path), '--registry', str(out / 'registry.db'), '--output', str(folder), '--stop-file', str(stop)]
        if instance_index is not None:
            command.extend(['--instance-index', str(instance_index)])
        proc = start(name, command)
        controllers.append((proc, stop, folder))
        def ready():
            if proc.poll() is not None:
                raise RuntimeError(name + ' controller exit')
            return (folder / 'READY.json').exists()
        wait(name + ' live', ready)
        for node in (manifest['instances'] if instance_index is None else [manifest['instances'][instance_index]]):
            port = int(node['config']['server']['listen'].rsplit(':', 1)[1])
            wait('owned metadata', lambda: stats(port).get('lifecycle', {}).get('ready') and stats(port).get('stage1_index', {}).get('ready'))
        return proc, stop, folder

    def end_controller(item, clean):
        proc, stop, folder = item
        stop.touch()
        proc.wait(timeout=25)
        closed = json.loads((folder / 'CLOSED.json').read_text(encoding='utf-8'))
        assert closed['clean'] == clean, closed
        return closed

    result = {'passed': False, 'scope': 'native functional supplement, not performance or shared support'}
    try:
        free_ports([28433, 28434, 28481, 28482, 28490, 28491, 28590, 28591, 28521])
        bank = out / 'bank'
        bank.mkdir()
        qcfg = json.loads((inputs / 'qdrant.json').read_text(encoding='utf-8'))
        qcfg['service'].update(http_port=28433, grpc_port=28434)
        for field in ('storage_path', 'snapshots_path', 'temp_path'):
            qcfg['storage'][field] = str(bank / field)
            (bank / field).mkdir()
        save(bank / 'qdrant.yaml', qcfg)
        start('qdrant', [str(ROOT.parents[1] / 'tools/l3/qdrant/qdrant.exe'), '--config-path', str(bank / 'qdrant.yaml'), '--disable-telemetry'], QURL + '/readyz')
        for row in json.loads((inputs / 'processes.json').read_text(encoding='utf-8')):
            if row['role'] not in ('embedding', 'reranker'):
                continue
            command = list(row['command'])
            port = 28481 if row['role'] == 'embedding' else 28482
            command[command.index('--port') + 1] = str(port)
            if '-tb' not in command:
                command.extend(['-tb', '4'])
            start(row['role'], command, f'http://127.0.0.1:{port}/health')
        start('oracle', [sys.executable, '-B', '-u', str(ROOT / 'rectangle_oracle.py'), '--port', '28521', '--audit', str(out / 'oracle-audit.jsonl')], 'http://127.0.0.1:28521/health')
        manifest = fixture_manifest(profile, binary)
        assert manifest == prepared['manifest'], 'prepared full manifest changed'
        nodes = manifest['instances']
        # Gateway does not create absent collections automatically; create only ours.
        for node in nodes:
            collection = node['config']['cache']['l3']['vector_store']['collection']
            request('PUT', f'/collections/{collection}', dict(vectors=dict(size=512, distance='Cosine')))
        save(out / 'PROTOCOL.json', dict(manifest=manifest, driver_sha256=sha(__file__), baseline=binding,
             inherited_experiment=str(CACHE / 'run_partitioned_lifecycle.py'), no_base_experiment_rerun=True))
        first = controller('generation0', manifest)
        duplicate = start('duplicate-denied', [sys.executable, '-B', str(ROOT / 'partition_deploy.py'), 'run',
            '--manifest', str(out / 'generation0.json'), '--registry', str(out / 'registry.db'),
            '--output', str(out / 'duplicate'), '--stop-file', str(out / 'duplicate.stop')])
        assert duplicate.wait(timeout=15) != 0
        assert list((out / 'duplicate').iterdir()) == [], 'duplicate claim spawned a gateway'
        for port in (28490, 28491):
            invoke(port, question=source, expect='MISS')
            wait('learning', lambda: stats(port)['stores'] >= 1 and stats(port)['stage1_index']['entries'] >= 1)
            invoke(port, stream=True, expect='L3')
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(invoke, 28490 + i % 2, bool(i % 2), 'HIT') for i in range(16)]
            for future in futures:
                future.result()
        before = {str(port): stats(port) for port in (28490, 28491)}
        end_controller(first, True)
        restarted = controller('restart0', manifest)
        for port in (28490, 28491):
            invoke(port, stream=True, expect='L3')
        end_controller(restarted, True)
        # A crashes; its collection is quarantined. B stays live throughout
        # detection and A's independent cold takeover.
        crashed = controller('crash0', manifest)
        ready = json.loads((crashed[2] / 'READY.json').read_text(encoding='utf-8'))
        from partition_deploy import drained
        victim_pid = ready['started'][0]['pid']
        import psutil
        psutil.Process(victim_pid).kill()
        wait('A quarantined and B still supervised', lambda: (crashed[2] / 'FAILED-INSTANCES.json').exists())
        invoke(28491, stream=True, expect='L3')
        try:
            Registry(out / 'registry.db').reserve(validate(manifest))
        except RuntimeError:
            pass
        else:
            raise AssertionError('crashed collection was reusable')
        new = copy.deepcopy(manifest)
        for index, node in enumerate(new['instances'][:1]):
            cfg = node['config']
            cfg['server']['listen'] = f'127.0.0.1:{28590 + index}'
            l3 = cfg['cache']['l3']
            l3['vector_store']['collection'] += '_takeover'
            l3['eviction']['owner'] += '_takeover'
            request('PUT', '/collections/' + l3['vector_store']['collection'], dict(vectors=dict(size=512, distance='Cosine')))
        successor = controller('takeover', new, instance_index=0)
        for port in (28590,):
            invoke(port, question=source, expect='MISS')
            wait('fresh learning', lambda: stats(port)['stores'] >= 1 and stats(port)['stage1_index']['entries'] >= 1)
            invoke(port, stream=True, expect='L3')
        # Replaying a late former maintainer operation against its original
        # collection cannot affect replacement or B. Marker IDs deliberately equal.
        point_id = str(uuid.uuid4())
        valid_point = request('POST', '/collections/replicas_a_g0_takeover/points/scroll', dict(limit=1, with_payload=True, with_vector=True))['result']['points'][0]
        def point(owner, hit):
            p = copy.deepcopy(valid_point)
            p['id'] = point_id
            p['payload'].update(lifecycle_owner=owner, lifecycle_group='g', lifecycle_last_hit_ms=hit,
                                lifecycle_frequency=hit, revision_scope='out-of-scope-marker')
            return p
        oldc = 'replicas_a_g0'
        newc = oldc + '_takeover'
        bc = 'replicas_b_g0'
        for collection, owner in ((oldc, 'old'), (newc, 'new'), (bc, 'other')):
            request('PUT', f'/collections/{collection}/points?wait=true', dict(points=[point(owner, 10)]))
        def filt(owner):
            return dict(must=[{'key': 'entry_kind', 'match': {'value': 'routecache_semantic'}}, {'key': 'lifecycle_owner', 'match': {'value': owner}}, {'has_id': [point_id]}])
        def heat_filter(owner):
            f = filt(owner)
            f['must'].append({'key': 'lifecycle_group', 'match': {'value': 'g'}})
            return f
        request('POST', f'/collections/{oldc}/points/delete?wait=true', dict(filter=filt('old')))
        for collection in (newc, bc):
            assert len(request('POST', f'/collections/{collection}/points', dict(ids=[point_id], with_payload=True))['result']) == 1
        # Negative shared-mode evidence using actual adapter-equivalent operations.
        shared = 'replicas_unsupported_shared'
        request('PUT', f'/collections/{shared}', dict(vectors=dict(size=512, distance='Cosine')))
        request('PUT', f'/collections/{shared}/points?wait=true', dict(points=[point('shared', 20)]))
        request('POST', f'/collections/{shared}/points/batch?wait=true', dict(operations=[dict(set_payload=dict(payload=dict(lifecycle_last_hit_ms=30, lifecycle_frequency=30), filter=heat_filter('shared')))]))
        request('POST', f'/collections/{shared}/points/batch?wait=true', dict(operations=[dict(set_payload=dict(payload=dict(lifecycle_last_hit_ms=10, lifecycle_frequency=10), filter=heat_filter('shared')))]))
        overwritten = request('POST', f'/collections/{shared}/points', dict(ids=[point_id], with_payload=True))['result'][0]
        assert overwritten['payload']['lifecycle_last_hit_ms'] == 10
        # Even an externally renewed epoch payload is ignored by current DELETE.
        request('POST', f'/collections/{shared}/points/payload?wait=true', dict(payload=dict(lifecycle_epoch=2, lifecycle_last_hit_ms=40), points=[point_id]))
        request('POST', f'/collections/{shared}/points/delete?wait=true', dict(filter=filt('shared')))
        assert request('POST', f'/collections/{shared}/points', dict(ids=[point_id], with_payload=True))['result'] == []
        # Existing Reset's scope is entry_kind, irrespective of owner. This is
        # another reason the collection boundary must remain exclusive.
        foreign = point('foreign-owner', 1)
        foreign['id'] = str(uuid.uuid4())
        request('PUT', f'/collections/{shared}/points?wait=true', dict(points=[foreign]))
        request('POST', f'/collections/{shared}/points/delete?wait=true', dict(filter=dict(must=[{'key': 'entry_kind', 'match': {'value': 'routecache_semantic'}}])))
        assert request('POST', f'/collections/{shared}/points', dict(ids=[foreign['id']], with_payload=True))['result'] == []
        for port in (28590, 28491):
            invoke(port, stream=True, expect='HIT')
        end_controller(successor, True)
        closed = end_controller(crashed, False)
        assert not closed['clean'] and not drained(crashed[2] / '0/gateway.log')
        result.update(passed=True, concurrent_requests=16, duplicate_live_deployment_denied_before_spawn=True, before=before, crash=closed,
                      shared_supported=False, shared_counterexamples=dict(stale_heat_overwrites_newer=overwritten,
                          epoch2_deleted_by_epoch_unchecked_delete=True, reset_deletes_foreign_owner_in_shared_collection=True),
                      limitation='No shared leader election, live failover on the same collection, distributed heat merge, or remote host fencing. Crash takeover is cold, separate-collection recovery.')
    except BaseException as error:
        result.update(error=repr(error), traceback=traceback.format_exc())
        raise
    finally:
        for proc, stop, folder in reversed(controllers):
            if proc.poll() is None:
                stop.touch()
                try:
                    proc.wait(timeout=25)
                except subprocess.TimeoutExpired:
                    # Controller owns its gateways; never silently release window.
                    result['controller_cleanup_failed'] = str(folder)
        for role, proc, log in reversed(services):
            if proc.poll() is None:
                stop_service(role, proc, log)
            elif not log.closed:
                log.close()
                row = dict(role=role, pid=proc.pid, forced=False, exit_code=proc.returncode,
                           already_terminal=True, expected_exit=expected_exit(role, proc.returncode))
                closures.append(row)
                save(out / (role + '-closed.json'), row)
        client.close()
        gateway_closures = []
        for proc, _, folder in controllers:
            closed_path = folder / 'CLOSED.json'
            if not closed_path.exists():
                result['controller_cleanup_failed'] = str(folder)
            else:
                gateway_closures.append(dict(folder=str(folder), **json.loads(closed_path.read_text(encoding='utf-8'))))
        ports_free, port_errors = [], []
        for port in (28433, 28434, 28481, 28482, 28490, 28491, 28590, 28591, 28521):
            try:
                free_ports([port])
                ports_free.append(port)
            except OSError as error:
                port_errors.append(dict(port=port, error=repr(error)))
        result['passed'] = bool(result['passed'] and not result.get('controller_cleanup_failed') and not port_errors
                                and all(not row['forced'] and row['expected_exit'] for row in closures))
        save(out / 'observations.json', observations)
        save(out / 'RESULT.json', result)
        save(out / 'CLOSED.json', dict(closures=closures, gateway_controllers=gateway_closures,
             ports_verified_free=ports_free, port_errors=port_errors,
             all_services_exited=all(p.poll() is not None for _, p, _ in services) and not result.get('controller_cleanup_failed')))
        state.update(state='RELEASED' if not result.get('controller_cleanup_failed') else 'CLEANUP_REQUIRED', passed=result['passed'], released_unix=time.time())
        (ROOT / 'performance-window.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
    if not result['passed']:
        raise RuntimeError('native supplement failed; see retained result')


if __name__ == '__main__':
    main(sys.argv[1])
