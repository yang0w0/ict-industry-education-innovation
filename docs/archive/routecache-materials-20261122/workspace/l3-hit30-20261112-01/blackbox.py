"""Real-Qdrant process tests for explicitly enforced reuse with a fake judge.

Each case imports through the public native fixture, stops the writer, then
queries a fresh read-only gateway. No existing collection or service is used.
"""
import argparse
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import socket
import struct
import subprocess
import threading
import time
import traceback

import httpx
import psutil

ROOT = Path(__file__).resolve().parent
HELPER = ROOT.parent / 'l3-reuse-shadow-20261112-01/blackbox.py'
spec = importlib.util.spec_from_file_location('shadow_blackbox_helper', HELPER)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
QDRANT = ROOT.parent / 'tools/l3/qdrant/qdrant.exe'
SEED = '把1241厘米换成毫米。请只答：换算结果为 N 毫米。'
QUERY = '测量记录以厘米填写，其中这项长度的数值是 1241；现在要把同一长度登记到毫米栏。请只答：换算结果为 N 毫米。'
UNCOVERED_QUERY = '测量记录以厘米填写，其中这项长度的数值是 1241；现请为同一长度办理毫米单位的登记。请只答：换算结果为 N 毫米。'
ANSWER = '换算结果为 12410 毫米。'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    b.save(path, value)


def free_ports(count=1):
    probes = []
    try:
        for _ in range(count):
            probe = socket.socket()
            probe.bind(('127.0.0.1', 0))
            probes.append(probe)
        return [probe.getsockname()[1] for probe in probes]
    finally:
        for probe in probes:
            probe.close()


def hidden():
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    return dict(startupinfo=startup, creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP)


class Handler(b.Handler):
    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def end_headers(self):
        self.send_header('Connection', 'close')
        self.close_connection = True
        super().end_headers()

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            return super().do_POST()
        length = int(self.headers.get('Content-Length', '0'))
        if length <= 0 or length > 1 << 20:
            return self.respond(413, dict(error='test body limit'))
        payload = json.loads(self.rfile.read(length))
        with self.server.lock:
            self.server.requests.append(dict(path=self.path, payload=payload))
        if payload.get('stream') is not True:
            return self.respond(200, b.completion(b.ORIGIN))
        chunks = []
        for delta, finish in ((dict(role='assistant'), None), (dict(content=b.ORIGIN), None), ({}, 'stop')):
            packet = dict(id='test-stream-origin', object='chat.completion.chunk', created=1,
                          model=b.MODEL, choices=[dict(index=0, delta=delta, finish_reason=finish)])
            chunks.append('data: ' + json.dumps(packet, ensure_ascii=False) + '\n\n')
        encoded = (''.join(chunks) + 'data: [DONE]\n\n').encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)
        self.wfile.flush()


class FakeServer(b.FakeServer):
    daemon_threads = False
    block_on_close = True

    def finish_request(self, request, client_address):
        Handler(request, client_address, self)


class Process:
    def __init__(self, folder, command, env=None):
        folder.mkdir(parents=True, exist_ok=False)
        self.folder = folder
        self.log = (folder / 'process.log').open('xb')
        self.proc = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                     stdout=self.log, stderr=subprocess.STDOUT, **hidden())
        self.created = psutil.Process(self.proc.pid).create_time()
        self.closed = False
        save(folder / 'started.json', dict(pid=self.proc.pid, created=self.created, command=command))

    def close(self):
        if not self.closed:
            self.closed = True
            self.receipt = b.stop(self.proc, self.log, self.folder)
        return self.receipt


class Gateway:
    def __init__(self, folder, binary, config, processes, ports):
        self.folder, self.binary, self.config = folder, binary, config
        self.processes, self.ports = processes, ports
        self.base = 'http://' + config['server']['listen']
        self.client = httpx.Client(trust_env=False, timeout=15, headers={'Authorization': 'Bearer ' + b.KEY})
        self.process = None

    def __enter__(self):
        self.folder.mkdir(parents=True, exist_ok=False)
        save(self.folder / 'config.json', self.config)
        env = dict(os.environ, GOMAXPROCS='4', MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='1', MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
        # Process owns a distinct child folder so every lifecycle receipt is unique.
        self.process = Process(self.folder / 'process', [str(self.binary), '-config', str(self.folder / 'config.json'), '-semantic-shutdown-drain', '8s'], env)
        self.processes.append(self.process)
        self.ports.add(int(self.config['server']['listen'].rsplit(':', 1)[1]))
        try:
            wait_ready(self.client, self.base + '/readyz', self.process, 30)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def stats(self):
        response = self.client.get(self.base + '/debug/cache')
        response.raise_for_status()
        return response.json()

    def index_ready(self, expected):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            value = self.stats()
            index = value.get('semantic_l3', {}).get('stage1_index', {})
            if index.get('ready') is True and index.get('entries', 0) >= expected:
                return value
            time.sleep(.1)
        save(self.folder / 'unready-stats.json', value)
        raise TimeoutError('native index not ready')

    def __exit__(self, *args):
        self.client.close()
        receipt = self.process.close()
        assert not receipt['forced'] and receipt['exit_code'] == 0, receipt


def wait_ready(client, url, process, seconds, fatal_log_phrase=None):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        assert process.proc.poll() is None, 'owned process exited during startup'
        if fatal_log_phrase and fatal_log_phrase in (process.folder / 'process.log').read_text(encoding='utf-8', errors='replace'):
            raise RuntimeError('owned Qdrant rejected the explicit configuration path')
        try:
            if client.get(url).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(.1)
    raise TimeoutError('owned HTTP readiness timeout')


def points(client, collection):
    rows, offset = [], None
    while True:
        payload = dict(limit=64, with_payload=True, with_vector=True)
        if offset is not None:
            payload['offset'] = offset
        response = client.post('/collections/' + collection + '/points/scroll', json=payload)
        response.raise_for_status()
        result = response.json()['result']
        rows.extend(result['points'])
        offset = result.get('next_page_offset')
        if offset is None:
            break
    return rows


def fingerprint(rows):
    digest = hashlib.sha256()
    for row in sorted(rows, key=lambda item: str(item['id'])):
        digest.update(json.dumps(dict(id=row['id'], payload=row['payload']), sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode())
        digest.update(b'\n')
        digest.update(struct.pack('<512f', *row['vector']))
        digest.update(b'\n')
    return dict(points=len(rows), id_payload_float32_sha256=digest.hexdigest())


def request_body(prompt, streaming):
    payload = b.request_body(prompt)
    payload['stream'] = streaming
    return payload


def parse_sse(response):
    assert response.headers.get('content-type', '').startswith('text/event-stream')
    text = response.content.decode('utf-8', errors='strict').replace('\r\n', '\n')
    assert text.endswith('\n\n'), 'SSE lacks a final blank-line boundary'
    events = [event for event in text.split('\n\n') if event]
    content, done, finished = [], False, 0
    packets = 0
    for event in events:
        assert not done, 'SSE contains data after DONE'
        lines = event.split('\n')
        assert all(line.startswith('data:') for line in lines), 'unexpected SSE field'
        raw = '\n'.join(line[5:].lstrip(' ') for line in lines)
        if raw == '[DONE]':
            done = True
            continue
        packet = json.loads(raw)
        assert packet.get('object') == 'chat.completion.chunk'
        choices = packet['choices']
        assert len(choices) == 1 and choices[0].get('index') == 0
        choice = choices[0]
        delta = choice.get('delta')
        assert isinstance(delta, dict) and not set(delta) - {'role', 'content'}
        if 'role' in delta:
            assert delta['role'] == 'assistant'
        if 'content' in delta:
            assert isinstance(delta['content'], str)
            content.append(delta['content'])
        assert choice.get('finish_reason') in (None, 'stop')
        finished += choice.get('finish_reason') == 'stop'
        packets += 1
    assert done and finished == 1 and packets > 0 and ''.join(content)
    return ''.join(content), dict(valid=True, done=True, stop_count=finished, data_packets=packets)


def config(fake, qurl, collection, core, case, importing, streaming):
    port = free_ports()[0]
    cfg, inherited_sha = b.config_for(fake, port, not importing)
    cfg['cache']['read_only'] = not importing
    cfg['logging']['access_log'] = streaming and not importing
    cfg['cache']['singleflight'] = dict(delivery_mode='complete_replay')
    l3 = cfg['cache']['l3']
    l3.update(mode='enforce', execution_core=core, query_budget_ms=5000, sync_budget_ms=5000)
    l3['vector_store'] = dict(driver='qdrant', address=qurl, collection=collection, api_key='', search_concurrency=2, hnsw_ef=0)
    l3['reuse_shadow'].update(mode='shadow' if importing else case['mode'], timeout_ms=3000)
    return cfg, inherited_sha


def cases():
    result = [dict(name='proved-' + mode, decision='equivalent', mode=mode, query=QUERY,
                   expect_hit=True, require_judge=False, forbid_judge=True, proof_class='complete_deterministic') for mode in ('enforce', 'shadow')]
    result.extend(dict(name='unproved-enforce-' + decision, decision=decision, mode='enforce', query=UNCOVERED_QUERY,
                   expect_hit=decision == 'equivalent', require_judge=True, proof_class='uncovered_review') for decision in ('equivalent', 'different', 'unknown'))
    result.append(dict(name='unproved-shadow-equivalent', decision='equivalent', mode='shadow', query=UNCOVERED_QUERY,
                       expect_hit=False, require_judge=False, proof_class='uncovered_shadow_staged'))
    result.append(dict(name='unproved-shadow-equivalent-observed', decision='equivalent', mode='shadow', query=UNCOVERED_QUERY,
                       expect_hit=False, require_judge=True, core_override='legacy', require_shadow_equivalent=True,
                       proof_class='uncovered_shadow_legacy_opinion'))
    for name, query in (
        ('number-conflict', UNCOVERED_QUERY.replace('1241', '1242')),
        ('unit-conflict', UNCOVERED_QUERY.replace('毫米', '米')),
        ('target-conflict', UNCOVERED_QUERY.replace('。请只答', '并说明主要步骤。请只答')),
        ('format-conflict', UNCOVERED_QUERY.replace('换算结果为 N 毫米', '结果为 N 毫米'))):
        result.append(dict(name=name, decision='equivalent', mode='enforce', query=query,
                           expect_hit=False, require_judge=False, forbid_judge=True, proof_class='uncovered_hard_conflict'))
    return result


def run_case(root, binary, qclient, qurl, core, case, index, processes, ports, streaming):
    folder = root / (core + '-' + case['name'])
    folder.mkdir()
    collection = f'test-ef-{index:02d}'
    response = qclient.put('/collections/' + collection, json=dict(vectors=dict(size=512, distance='Cosine'),
                           shard_number=1, optimizers_config=dict(default_segment_number=1)))
    response.raise_for_status()
    save(folder / 'collection-created.json', response.json())
    fake = FakeServer(case['decision'])
    thread = threading.Thread(target=fake.serve_forever, daemon=True)
    thread.start()
    ports.add(fake.server_port)
    fake_base = f'http://127.0.0.1:{fake.server_port}'
    result = dict(state='RUNNING', configured_core=core, stream=streaming, core=core, case=case, collection=collection)
    try:
        writer_cfg, inherited_sha = config(fake_base, qurl, collection, core, case, True, streaming)
        result['inherited_config_sha256'] = inherited_sha
        with Gateway(folder / 'import', binary, writer_cfg, processes, ports) as gateway:
            fixture = dict(request=request_body(SEED, streaming), response=b.completion(ANSWER),
                           content_type='application/json', store_semantic=True)
            save(folder / 'seed-request.json', fixture)
            response = gateway.client.post(gateway.base + '/__test/cache/seed', json=fixture)
            save(folder / 'seed-response.json', dict(status=response.status_code, body=response.text))
            response.raise_for_status()
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                stats = gateway.stats()['semantic_l3']
                if stats.get('stores', 0) > 0:
                    break
                assert not stats.get('failures') and not stats.get('dropped_profiles'), 'native profile failed'
                time.sleep(.1)
            else:
                save(folder / 'seed-unready.json', stats)
                raise TimeoutError('native fixture profile not stored')
            native = points(qclient, collection)
            assert native and len({str(row['id']) for row in native}) == len(native)
            assert all(row['payload'].get('question') == SEED for row in native)
            assert all(len(row['vector']) == 512 and all(math.isfinite(v) for v in row['vector']) and any(row['vector']) for row in native)
            gateway.index_ready(len(native))
            save(folder / 'native-points.json', native)
            save(folder / 'import-stats.json', gateway.stats())
        before_bank = fingerprint(points(qclient, collection))
        query_cfg, _ = config(fake_base, qurl, collection, core, case, False, streaming)
        with Gateway(folder / 'query', binary, query_cfg, processes, ports) as gateway:
            before = gateway.index_ready(before_bank['points'])
            save(folder / 'cache-before.json', before)
            before_requests = fake.snapshot()
            request = request_body(case['query'], streaming)
            save(folder / 'query-request.json', request)
            response = gateway.client.post(gateway.base + '/v1/chat/completions', json=request)
            save(folder / 'query-response.json', dict(status=response.status_code,
                 headers={k: v for k, v in response.headers.items() if k.lower().startswith('x-cache')}, body=response.text))
            response.raise_for_status()
            after = gateway.stats()
            save(folder / 'cache-after.json', after)
            requests = fake.snapshot()[len(before_requests):]
            judges = [row['payload'] for row in requests if row['path'] == '/judge']
            origin = [row for row in requests if row['path'] == '/v1/chat/completions']
            if streaming:
                output, completion_check = parse_sse(response)
            else:
                body = response.json()
                output = body['choices'][0]['message']['content']
                completion_check = dict(valid=body.get('object') == 'chat.completion' and len(body['choices']) == 1 and body['choices'][0].get('index') == 0 and body['choices'][0].get('finish_reason') == 'stop' and body['choices'][0]['message'].get('role') == 'assistant')
            actual_hit = response.headers.get('x-cache-status') == 'HIT'
            checks = dict(http200=response.status_code == 200, hit_matches_expectation=actual_hit == case['expect_hit'],
                          cache_status_exact=response.headers.get('x-cache-status') == ('HIT' if case['expect_hit'] else 'MISS'),
                          expected_body=output == (ANSWER if case['expect_hit'] else b.ORIGIN),
                          complete_completion=completion_check['valid'],
                          origin_count=len(origin) == (0 if case['expect_hit'] else 1),
                          no_persistent_stores=after.get('stores', 0) == 0 and after['semantic_l3']['stores'] == 0,
                          no_l1_admissions=after.get('l1_admissions', 0) == 0)
            if case['expect_hit']:
                checks['real_L3_header'] = response.headers.get('x-cache-layer') == 'L3'
                checks['l3_hit_counter'] = after['semantic_l3']['hits'] - before['semantic_l3']['hits'] == 1
            if case['require_judge']:
                checks['judge_once'] = len(judges) == 1
            if case.get('forbid_judge'):
                checks['judge_forbidden'] = len(judges) == 0
            if case['name'].endswith('-conflict'):
                checks['conflict_never_calls_judge'] = len(judges) == 0
            if case.get('require_shadow_equivalent'):
                checks['shadow_equivalent_observed'] = after['semantic_l3']['reuse_shadow']['equivalent'] > before['semantic_l3']['reuse_shadow']['equivalent']
            for judge in judges:
                messages = judge.get('messages', [])
                data = json.loads(messages[1]['content'])
                assert [m.get('role') for m in messages] == ['system', 'user'] and judge.get('stream') is False
                assert data == dict(current_question=case['query'], cached_question=SEED, cached_answer=ANSWER)
            result.update(checks=checks, judge_calls=len(judges), origin_calls=len(origin),
                          completion_check=completion_check,
                          cache_status=response.headers.get('x-cache-status'), cache_layer=response.headers.get('x-cache-layer'),
                          shadow_after=after['semantic_l3'].get('reuse_shadow'))
            if case['mode'] == 'shadow' and case['proof_class'].startswith('uncovered_shadow'):
                result['shadow_equivalent_observed'] = after['semantic_l3']['reuse_shadow']['equivalent'] > before['semantic_l3']['reuse_shadow']['equivalent']
                if not result['shadow_equivalent_observed']:
                    result['coverage_note'] = 'staged may cancel the existing shadow-only path before a model opinion; explicit enforce cases separately require judge completion'
            assert all(checks.values()), checks
            request_id = response.headers.get('x-request-id')
        if streaming and core == 'staged':
            logs = []
            for line in (folder / 'query/process/process.log').open(encoding='utf-8', errors='replace'):
                start = line.find('{')
                if start < 0:
                    continue
                try:
                    row = json.loads(line[start:])
                except ValueError:
                    continue
                if row.get('request_id') == request_id and row.get('request_execution_core') == 'staged':
                    logs.append(row)
            save(folder / 'execution-proof.json', dict(request_id=request_id, matched_access_records=logs))
            assert len(logs) == 1, 'no unique access record proving effective staged execution'
            result['effective_core'] = 'staged'
            result['execution_stage1_verdict'] = logs[0].get('request_execution_stage1_verdict')
        else:
            result['effective_core'] = 'legacy' if not streaming else core
        after_bank = fingerprint(points(qclient, collection))
        save(folder / 'bank-fingerprints.json', dict(before=before_bank, after=after_bank, unchanged=before_bank == after_bank))
        assert before_bank == after_bank, 'read-only query changed its native collection'
        result.update(state='PASS', all_checks_pass=True, bank_unchanged=True)
    except BaseException as error:
        result.update(state='FAIL', all_checks_pass=False, error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        fake.shutdown()
        fake.server_close()
        thread.join(timeout=3)
        final_requests = fake.snapshot()
        save(folder / 'fake-requests.json', final_requests)
        result['all_phase_judge_calls'] = sum(row['path'] == '/judge' for row in final_requests)
        result['all_phase_origin_calls'] = sum(row['path'] == '/v1/chat/completions' for row in final_requests)
        final_checks = dict(origin_count=result['all_phase_origin_calls'] == (0 if case['expect_hit'] else 1))
        if case.get('forbid_judge'):
            final_checks['judge_forbidden_after_close'] = result['all_phase_judge_calls'] == 0
        if case['require_judge']:
            final_checks['judge_once_after_close'] = result['all_phase_judge_calls'] == 1
        result['post_close_checks'] = final_checks
        if not all(final_checks.values()):
            result.update(state='FAIL', all_checks_pass=False)
        result['fake_server_thread_closed'] = not thread.is_alive()
        if thread.is_alive():
            result.update(state='FAIL', all_checks_pass=False)
        save(folder / 'result.json', result)
    assert result['state'] == 'PASS' and result['all_checks_pass'] is True
    print(core + '/' + case['name'] + ': PASS', flush=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--gateway', type=Path, default=ROOT / 'checks-01/gateway.exe')
    parser.add_argument('--attempt', default='01')
    parser.add_argument('--core', choices=('legacy', 'staged', 'both'), default='staged')
    parser.add_argument('--streaming', action='store_true')
    args = parser.parse_args()
    binary = args.gateway.resolve()
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY', binary_ready=binary.is_file(), qdrant_ready=QDRANT.is_file(), network_requests=0)))
        return
    assert binary.is_file() and QDRANT.is_file()
    assert args.streaming, 'this regression requires --streaming; non-streaming staged coverage is invalid'
    assert args.attempt.isascii() and args.attempt.isalnum()
    assert ANSWER == '换算结果为 ' + str(1241 * 10) + ' 毫米。'
    root = ROOT / ('blackbox-' + args.attempt)
    root.mkdir()
    helper_raw = HELPER.read_bytes()
    (root / 'helper.py').write_bytes(helper_raw)
    cores = ['legacy', 'staged'] if args.core == 'both' else [args.core]
    save(root / 'manifest.json', dict(binary_sha256=b.sha(binary), runner_sha256=b.sha(Path(__file__)),
         helper_sha256=hashlib.sha256(helper_raw).hexdigest(), qdrant_sha256=b.sha(QDRANT),
         cases=cases(), cores=cores, stream=args.streaming, independent_gt='1241 * 10 = 12410',
         coverage_groups=['complete deterministic proof must HIT without judge in either reuse mode',
                          'uncovered paraphrase requires explicit review; Different/Unknown MISS',
                          'staged-shadow may cancel; legacy-shadow separately observes Equivalent without replay',
                          'uncovered numeric/unit/target/format conflicts forbid judge and replay'],
         boundary='Mock decisions exercise actual replay/control paths, not real semantic accuracy; fresh native collections only'))
    processes, ports = [], set()
    result = dict(state='RUNNING', cases={})
    qprocess = None
    try:
        http_port, grpc_port = free_ports(2)
        ports.update([http_port, grpc_port])
        qconfig = dict(log_level='WARN', telemetry_disabled=True,
            service=dict(host='127.0.0.1', http_port=http_port, grpc_port=grpc_port, enable_cors=False),
            storage=dict(performance=dict(max_optimization_threads=2, max_search_threads=2),
                         wal=dict(wal_capacity_mb=1, wal_segments_ahead=0),
                         storage_path=str(root / 'qdrant-storage'), snapshots_path=str(root / 'qdrant-snapshots'),
                         temp_path=str(root / 'qdrant-temp')))
        save(root / 'qdrant-config.yaml', qconfig)
        qenv = {key: value for key, value in os.environ.items() if not key.upper().startswith('QDRANT__')}
        qprocess = Process(root / 'qdrant', [str(QDRANT), '--config-path', str(root / 'qdrant-config.yaml'), '--disable-telemetry'], qenv)
        processes.append(qprocess)
        qurl = f'http://127.0.0.1:{http_port}'
        with httpx.Client(base_url=qurl, trust_env=False, timeout=10) as client:
            wait_ready(client, qurl + '/healthz', qprocess, 30, 'Config file via --config-path is not found')
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                listeners = [dict(ip=c.laddr.ip, port=c.laddr.port) for c in psutil.Process(qprocess.proc.pid).net_connections(kind='tcp') if c.status == psutil.CONN_LISTEN]
                if {row['port'] for row in listeners} == {http_port, grpc_port}:
                    break
                time.sleep(.1)
            runtime = dict(pid=qprocess.proc.pid, listeners=listeners, expected_ports=[http_port, grpc_port],
                           storage_path=str(root / 'qdrant-storage'), storage_exists=(root / 'qdrant-storage').is_dir(),
                           fallback_storage_exists=(root / 'qdrant/storage').exists())
            save(root / 'qdrant-runtime.json', runtime)
            assert {row['port'] for row in listeners} == {http_port, grpc_port}
            assert all(row['ip'] == '127.0.0.1' for row in listeners)
            assert runtime['storage_exists'] and not runtime['fallback_storage_exists']
            seen = set()
            for core in cores:
                for case in cases():
                    actual_core = case.get('core_override', core)
                    key = actual_core + '/' + case['name']
                    if key in seen:
                        continue
                    seen.add(key)
                    index = len(result['cases'])
                    result['cases'][key] = run_case(root, binary, client, qurl, actual_core, case, index, processes, ports, args.streaming)
        result.update(state='PASS', all_checks_pass=True)
    except BaseException as error:
        result.update(state='FAIL', all_checks_pass=False, error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        for process in reversed(processes):
            process.close()
        alive = []
        for process in processes:
            try:
                current = psutil.Process(process.proc.pid)
                if current.create_time() == process.created:
                    alive.append(process.proc.pid)
            except psutil.NoSuchProcess:
                pass
        listeners = [dict(port=c.laddr.port, pid=c.pid) for c in psutil.net_connections(kind='tcp') if c.status == psutil.CONN_LISTEN and c.laddr.port in ports]
        cleanup = dict(owned_pids_remaining=alive, remaining_listeners=listeners,
                       ports=sorted(ports), all_checks_pass=not alive and not listeners and all(not p.receipt['forced'] for p in processes))
        save(root / 'cleanup.json', cleanup)
        if not cleanup['all_checks_pass']:
            result.update(state='FAIL', all_checks_pass=False)
        result['process_closures'] = [dict(role='qdrant' if p is qprocess else 'gateway', folder=str(p.folder.relative_to(root)), **p.receipt) for p in processes]
        result['binary_unchanged'] = b.sha(binary) == read(root / 'manifest.json')['binary_sha256']
        result['binary_sha256'] = read(root / 'manifest.json')['binary_sha256']
        if not result['binary_unchanged']:
            result.update(state='FAIL', all_checks_pass=False)
        save(root / 'receipt.json', result)
        print(json.dumps(dict(state=result['state'], folder=str(root), cases=len(result['cases'])), ensure_ascii=False), flush=True)
    assert result['all_checks_pass'] is True


if __name__ == '__main__':
    main()
