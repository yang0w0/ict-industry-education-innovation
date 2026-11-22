"""Process-level fake-model integration check; never builds or changes source.

Run only after the owner supplies a gateway binary and blackbox-fixture.json.
All dependencies are an owned loopback HTTP server. This tests assembly and
shadow-only behavior, not real semantic accuracy or performance.
"""
import argparse
import copy
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import traceback

import httpx

ROOT = Path(__file__).resolve().parent
EXPERIMENT = ROOT.parent / 'l3-retrieval-opt-20261111-01'
sys.path.insert(0, str(EXPERIMENT))
from console_control_v5 import interrupt_owned_console

MODEL = 'test-shadow-blackbox'
KEY = 'sk-test-shadow-blackbox'
TENANT = 'test-shadow-blackbox'
ORIGIN = 'ORIGIN_BLACKBOX_ONLY'


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def request_body(prompt):
    return dict(model=MODEL, messages=[dict(role='user', content=prompt)],
                temperature=0, max_tokens=128, stream=False)


def completion(content, model=MODEL):
    return dict(id='test-shadow-blackbox-completion', object='chat.completion', created=1,
                model=model, choices=[dict(index=0, message=dict(role='assistant', content=content),
                                          finish_reason='stop')],
                usage=dict(prompt_tokens=8, completion_tokens=4, total_tokens=12))


class FakeServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, decision):
        super().__init__(('127.0.0.1', 0), Handler)
        self.lock = threading.Lock()
        self.requests = []
        self.decision = decision

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.requests)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def respond(self, status, body, content_type='application/json'):
        data = json.dumps(body, ensure_ascii=False).encode() if content_type == 'application/json' else body.encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path == '/metrics':
            self.respond(200, f'vllm:num_requests_running{{model_name="{MODEL}"}} 0\n', 'text/plain')
        elif self.path == '/v1/models':
            self.respond(200, dict(object='list', data=[dict(id=MODEL, object='model')]))
        else:
            self.respond(200, dict(status='ok'))

    def do_POST(self):
        length = int(self.headers.get('Content-Length', '0'))
        if length < 0 or length > 1 << 20:
            self.respond(413, dict(error='test body limit'))
            return
        try:
            payload = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError):
            self.respond(400, dict(error='test invalid JSON'))
            return
        with self.server.lock:
            self.server.requests.append(dict(path=self.path, payload=payload))
        if self.path == '/v1/embeddings':
            inputs = payload.get('input', [])
            if isinstance(inputs, str):
                inputs = [inputs]
            vector = [1.0] + [0.0] * 511
            self.respond(200, dict(object='list', model='test-embedding',
                                  data=[dict(object='embedding', index=i, embedding=vector) for i in range(len(inputs))]))
        elif self.path == '/rerank':
            docs = payload.get('documents', payload.get('texts', []))
            self.respond(200, dict(results=[dict(index=i, relevance_score=10.0) for i in range(len(docs))]))
        elif self.path == '/judge':
            self.respond(200, completion(json.dumps(dict(decision=self.server.decision)), payload.get('model', 'test-verifier')))
        elif self.path == '/v1/chat/completions':
            self.respond(200, completion(ORIGIN))
        else:
            self.respond(404, dict(error='unknown test path'))


def free_gateway_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def config_for(fake, port, enabled):
    source = EXPERIMENT / 'aiperf-resume-20261112-01/planned-configs.json'
    cfg = json.loads(source.read_text(encoding='utf-8'))['gateway']
    cfg['server']['listen'] = f'127.0.0.1:{port}'
    cfg['auth'] = dict(api_keys=[KEY], admin_api_keys=['sk-test-shadow-blackbox-admin'],
                       allow_anonymous=False, allow_admin_with_api_key=False, key_tenants={KEY: TENANT})
    cfg['models'] = [dict(name=MODEL, backend_model=MODEL, cache_revision='blackbox-r1', max_context=32768,
                          endpoints=[dict(id='test-blackbox-origin', url=fake, weight=1)])]
    cfg['collector']['metrics_label_filters'] = ['model_name=' + MODEL]
    cfg['logging']['access_log'] = False
    cfg['cache']['read_only'] = False
    l3 = cfg['cache']['l3']
    l3.update(enabled=True, mode='shadow', execution_core='legacy', overlap_upstream=False,
              knowledge_revision='test-blackbox-r1', query_budget_ms=3000, sync_budget_ms=3000,
              max_entries=100, profile_queue_capacity=64, disable_vector_snapshot_warm=True,
              max_concurrent_queries=2, acquire_timeout_ms=25, min_stage2_budget_ms=0)
    l3['embedding'].update(endpoint=fake + '/v1/embeddings', model='test-embedding', api_key='', timeout_ms=1000)
    l3['reranker'].update(endpoint=fake + '/rerank', model='test-reranker', api_key='', timeout_ms=1000)
    l3['vector_store'] = dict(driver='memory')
    l3['stage1'] = dict(enabled=True, index_refresh_ms=1000, index_max_entries=100, local_budget_us=10000)
    l3['reuse_shadow'] = dict(enabled=enabled, endpoint=fake + '/judge', model='test-verifier', api_key='',
                              timeout_ms=2000, max_response_bytes=65536, max_candidates=2,
                              max_concurrent=2, max_calls=10)
    return cfg, sha(source)


def stop(proc, log, folder):
    receipt = dict(pid=proc.pid, forced=False)
    if proc.poll() is None:
        receipt['interrupt_helper_exit'] = interrupt_owned_console(proc.pid)
        try:
            proc.wait(timeout=18)
        except subprocess.TimeoutExpired:
            receipt['forced'] = True
            proc.kill()
            proc.wait(timeout=5)
    receipt['exit_code'] = proc.returncode
    log.close()
    save(folder / 'closed.json', receipt)
    return receipt


def arm(root, binary, fixture, enabled, decision):
    folder = root / ('enabled' if enabled else 'disabled')
    folder.mkdir()
    fake = FakeServer(decision)
    thread = threading.Thread(target=fake.serve_forever, daemon=True)
    thread.start()
    port = free_gateway_port()
    base = f'http://127.0.0.1:{port}'
    fake_base = f'http://127.0.0.1:{fake.server_port}'
    config, inherited_sha = config_for(fake_base, port, enabled)
    save(folder / 'config.json', config)
    command = [str(binary), '-config', str(folder / 'config.json'), '-semantic-shutdown-drain', '8s']
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    env = dict(os.environ, GOMAXPROCS='4', MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='1', MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
    log = (folder / 'gateway.log').open('xb')
    proc = None
    result = dict(enabled=enabled, decision=decision, inherited_config_sha256=inherited_sha, state='STARTING')
    try:
        proc = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, startupinfo=startup,
                                creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP)
        save(folder / 'started.json', dict(pid=proc.pid, command=command, binary_sha256=sha(binary)))
        with httpx.Client(trust_env=False, timeout=10, headers={'Authorization': 'Bearer ' + KEY}) as client:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError('owned gateway exited during startup')
                try:
                    if client.get(base + '/readyz').status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.1)
            else:
                raise TimeoutError('owned gateway readiness timeout')
            seed = dict(request=request_body(fixture['seed_prompt']), response=completion(fixture['cached_answer']),
                        content_type='application/json', store_semantic=True)
            save(folder / 'seed-request.json', seed)
            response = client.post(base + '/__test/cache/seed', json=seed)
            save(folder / 'seed-response.json', dict(status=response.status_code, body=response.text))
            response.raise_for_status()
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                stats_response = client.get(base + '/debug/cache')
                stats_response.raise_for_status()
                stats = stats_response.json()
                l3 = stats.get('semantic_l3', {})
                index = l3.get('stage1_index', {})
                if l3.get('stores', 0) > 0 and index.get('ready') is True and index.get('entries', 0) > 0:
                    break
                if l3.get('failures', 0) or l3.get('dropped_profiles', 0):
                    raise RuntimeError('native fixture profile failed or dropped')
                time.sleep(.1)
            else:
                save(folder / 'seed-unready-stats.json', stats)
                raise TimeoutError('native fixture did not reach stored/index-ready state')
            save(folder / 'cache-before.json', stats)
            before_requests = fake.snapshot()
            query = request_body(fixture['query_prompt'])
            save(folder / 'query-request.json', query)
            response = client.post(base + '/v1/chat/completions', json=query)
            save(folder / 'query-response.json', dict(status=response.status_code,
                 headers={k: v for k, v in response.headers.items() if k.lower().startswith('x-cache')}, body=response.text))
            response.raise_for_status()
            stats_response = client.get(base + '/debug/cache')
            stats_response.raise_for_status()
            after = stats_response.json()
            save(folder / 'cache-after.json', after)
            observed = fake.snapshot()
            new_requests = observed[len(before_requests):]
            judges = [item['payload'] for item in new_requests if item['path'] == '/judge']
            origins = [item for item in new_requests if item['path'] == '/v1/chat/completions']
            output = response.json()['choices'][0]['message']['content']
            initial_l3 = stats.get('semantic_l3', {})
            final_l3 = after.get('semantic_l3', {})
            checks = dict(query_http200=response.status_code == 200,
                          original_miss=response.headers.get('x-cache-status') == 'MISS',
                          origin_body_unchanged=output == ORIGIN,
                          origin_called_once=len(origins) == 1,
                          original_missing_slot_preserved=final_l3.get('rejections', {}).get('missing_slot', 0) - initial_l3.get('rejections', {}).get('missing_slot', 0) == 1,
                          judge_call_expected=len(judges) == 1 if enabled else not judges)
            if enabled:
                data = [json.loads(message['content']) for item in judges for message in item.get('messages', []) if message.get('role') == 'user']
                strings = [value for item in data for value in item.values() if isinstance(value, str)]
                checks['full_three_texts_forwarded'] = all(value in strings for value in (fixture['seed_prompt'], fixture['query_prompt'], fixture['cached_answer']))
                checks['judge_stream_disabled'] = all(item.get('stream') is False for item in judges)
                checks['judge_data_fields_exact'] = all(set(item) == {'current_question', 'cached_question', 'cached_answer'} for item in data)
                checks['judge_system_data_separated'] = all([m.get('role') for m in item.get('messages', [])] == ['system', 'user'] and item.get('n') == 1 for item in judges)
                initial_shadow = initial_l3.get('reuse_shadow', {})
                final_shadow = final_l3.get('reuse_shadow', {})
                checks['selected_decision_counter_incremented'] = final_shadow.get(decision, 0) - initial_shadow.get(decision, 0) == 1
                checks['other_decision_counters_unchanged'] = all(final_shadow.get(name, 0) - initial_shadow.get(name, 0) == 0 for name in ('equivalent', 'different', 'unknown') if name != decision)
                checks['one_call_reserved'] = final_shadow.get('calls_reserved', 0) - initial_shadow.get('calls_reserved', 0) == 1
                checks['shadow_no_error'] = final_shadow.get('errors', 0) == 0
                checks['shadow_no_active_work'] = final_shadow.get('active', 0) == 0
            else:
                checks['all_arm_judge_calls_zero'] = not any(item['path'] == '/judge' for item in observed)
                checks['shadow_stats_absent'] = after.get('semantic_l3', {}).get('reuse_shadow') is None
            result.update(state='PASS' if all(checks.values()) else 'FAIL', checks=checks,
                          judge_calls=len(judges), origin_calls=len(origins),
                          reuse_shadow=after.get('semantic_l3', {}).get('reuse_shadow'))
            save(folder / 'fake-requests.json', observed)
    except BaseException as error:
        result.update(state='FAIL', error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        if proc is not None:
            result['closure'] = stop(proc, log, folder)
            if result['closure']['forced'] or result['closure']['exit_code'] != 0:
                result['state'] = 'FAIL'
        else:
            log.close()
        final_requests = fake.snapshot()
        save(folder / 'fake-requests-final.json', final_requests)
        result['all_arm_judge_calls'] = sum(item['path'] == '/judge' for item in final_requests)
        if result['all_arm_judge_calls'] != (1 if enabled else 0):
            result['state'] = 'FAIL'
        fake.shutdown()
        fake.server_close()
        thread.join(timeout=3)
        result['fake_server_thread_closed'] = not thread.is_alive()
        if thread.is_alive():
            result['state'] = 'FAIL'
        save(folder / 'result.json', result)
    assert result['state'] == 'PASS', result
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--fixture', type=Path, default=ROOT / 'blackbox-fixture.json')
    parser.add_argument('--gateway', type=Path, default=ROOT / 'checks-01/gateway.exe')
    parser.add_argument('--attempt', default='01')
    parser.add_argument('--decision', choices=('equivalent', 'different', 'unknown'), default='equivalent')
    args = parser.parse_args()
    binary = args.gateway.resolve()
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY', binary_ready=binary.is_file(), fixture_ready=args.fixture.is_file(), network_requests=0)))
        return
    assert binary.is_file(), 'owner-built gateway binary is not ready; do not build or replace it here'
    fixture = json.loads(args.fixture.read_text(encoding='utf-8'))
    assert set(fixture) >= {'seed_prompt', 'query_prompt', 'cached_answer'}
    assert all(isinstance(fixture[k], str) and fixture[k] for k in ('seed_prompt', 'query_prompt', 'cached_answer'))
    assert fixture['seed_prompt'] != fixture['query_prompt']
    assert args.attempt.isascii() and args.attempt.isalnum(), 'attempt must contain ASCII letters/digits only'
    root = ROOT / ('blackbox-' + args.attempt)
    root.mkdir()
    save(root / 'manifest.json', dict(binary_sha256=sha(binary), runner_sha256=sha(Path(__file__)),
          fixture_sha256=sha(args.fixture), mock_decision=args.decision,
          evidence='synthetic loopback protocol/assembly only; no real semantic or performance claim'))
    result = dict(state='RUNNING', decision=args.decision, arms={})
    try:
        for enabled in (False, True):
            result['arms'][str(enabled)] = arm(root, binary, fixture, enabled, args.decision)
        result['state'] = 'PASS'
    except BaseException as error:
        result.update(state='FAIL', error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        result['all_checks_pass'] = result['state'] == 'PASS' and len(result['arms']) == 2
        save(root / 'result.json', result)
        save(root / 'receipt.json', dict(**result, binary_sha256=sha(binary),
             finished_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
             scope='Fake-model process integration only; not real semantic accuracy or performance'))
        print(json.dumps(dict(state=result['state'], folder=str(root)), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
