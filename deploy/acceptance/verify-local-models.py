#!/usr/bin/env python3
"""Exercise the owned manager with real pinned CPU GGUF weights on hosted CI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    path.chmod(0o600)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--engine', required=True, type=Path)
    parser.add_argument('--model', required=True, type=Path)
    parser.add_argument('--bin', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--isolated-build-host', action='store_true')
    args = parser.parse_args()
    if not args.isolated_build_host or os.environ.get('GITHUB_ACTIONS') != 'true':
        parser.error('Requires an explicitly isolated GitHub hosted build job.')
    for path in (args.engine, args.model, args.bin, args.output):
        if not path.is_absolute():
            parser.error('Absolute paths required.')
    args.output.mkdir(exist_ok=False)
    private = args.output/'private'
    evidence = args.output/'evidence'
    logs = args.output/'logs'
    for path in (private, evidence, logs):
        path.mkdir(mode=0o700)
    source = Path(__file__).resolve().parents[2]
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(source/'deploy/acceptance/l3'))
    import install_resources
    packages = json.loads((args.engine.parent/'l3-packages.json').read_text())
    install_resources.verify(args.engine, packages[0]['resource_manifest_sha256'])
    resource_identity = json.loads((args.engine/'RESOURCE-MANIFEST.json').read_text())
    assert resource_identity['source_commit'] == os.environ['GITHUB_SHA'], 'Resource bundle differs from candidate'
    lock = json.loads((source/'deploy/acceptance/l3/resources.lock.json').read_text())
    fixture = next(a for a in lock['assets'] if a['id'] == 'generation-fixture')
    assert digest(args.model) == fixture['sha256'], 'Real fixture weights differ from immutable lock'
    for port in (49510, 49511, *range(49520, 49530)):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', port))
    token, gateway_key, admin_key = (secrets.token_hex(32) for _ in range(3))
    secret_values = (token, gateway_key, admin_key)
    for name, value in zip(('management-token', 'gateway-key', 'gateway-admin-key'), secret_values):
        path = private/name
        path.write_text(value, encoding='utf-8')
        path.chmod(0o600)
    data = private/'data'
    data.mkdir(mode=0o700)
    gateway_config = private/'gateway.yaml'
    gateway_config.write_text((source/'deploy/acceptance/gateway-real.yaml').read_text().replace('127.0.0.1:18780', '127.0.0.1:49510'))
    resource = private/'resource.json'
    save(resource, {'schema':'dedicated-installed-v1', 'resource_id':'ci-real-local-'+secrets.token_hex(16),
                    'gateway_url':'http://127.0.0.1:49510', 'mode':'real', 'lease_path':str(data/'resource.lock')})
    config = private/'manager.json'
    save(config, {'listen':'127.0.0.1:49511', 'data_dir':str(data),
                  'management_token_file':str(private/'management-token'),
                  'gateway_url':'http://127.0.0.1:49510', 'gateway_key_file':str(private/'gateway-key'),
                  'gateway_admin_key_file':str(private/'gateway-admin-key'),
                  'loadgen_path':str(args.bin/'loadgen'), 'server_mode':'dedicated',
                  'resource_manifest':str(resource), 'connector_url':'http://127.0.0.1:49511',
                  'max_requests':8, 'max_concurrency':300, 'request_timeout_seconds':90, 'drain_seconds':15,
                  'local_model_roots':[str(args.model.parent)],
                  'local_engine_manifest':str(args.engine/'engine-manifest.json'),
                  'local_port_start':49520, 'local_port_end':49529})
    owned = []
    handles = []
    checks = []
    receipt = {'schema':'routecache_real_local_model_receipt_v1',
               'source_commit':subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip(),
               'backend':'real SmolLM2-135M-Instruct GGUF via native llama.cpp CPU and gateway',
               'model_sha256':fixture['sha256'], 'model_license':fixture['license'],
               'checks_passed':checks, 'formal_acceptance':False, 'success':False}
    assert receipt['source_commit'] == os.environ['GITHUB_SHA']
    model_id = None
    task_id = None

    def start(name, binary, configuration, extra_env=None):
        handle = (private/(name+'.log')).open('wb')
        handles.append((name, handle))
        process = subprocess.Popen([str(binary), '-config', str(configuration)], stdout=handle, stderr=subprocess.STDOUT,
                                   env={**os.environ, **(extra_env or {})}, start_new_session=True)
        owned.append(process)
        return process

    def request(method, route, body=None, expected=(200,), key=None):
        headers = {'Authorization':'Bearer '+token, 'Content-Type':'application/json'}
        if key:
            headers['Idempotency-Key'] = key
        req = urllib.request.Request('http://127.0.0.1:49511/api/v1'+route,
                                     data=None if body is None else json.dumps(body).encode(), method=method, headers=headers)
        try:
            response = urllib.request.urlopen(req, timeout=40)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read(2*1024*1024+1)
            assert len(raw) <= 2*1024*1024, 'Unbounded response'
            assert response.code in expected, (method, route, response.code, raw[:512].decode(errors='replace'))
        return json.loads(raw) if raw else None

    def wait_for(fetch, accept, seconds=180):
        deadline = time.monotonic()+seconds
        while True:
            value = fetch()
            if accept(value):
                return value
            if time.monotonic() >= deadline:
                raise TimeoutError('Owned fixture did not reach the required state')
            time.sleep(0.4)

    try:
        start('gateway', args.bin/'gateway', gateway_config,
              {'ROUTECACHE_ACCEPTANCE_GATEWAY_KEY':gateway_key, 'ROUTECACHE_ACCEPTANCE_GATEWAY_ADMIN_KEY':admin_key})
        manager = start('manager', args.bin/'acceptance-manager', config)
        deadline = time.monotonic()+45
        while True:
            try:
                health = request('GET', '/health')
                break
            except (urllib.error.URLError, ConnectionError):
                if manager.poll() is not None or time.monotonic() >= deadline:
                    raise
                time.sleep(0.3)
        assert health['max_concurrency'] == 300
        save(evidence/'hardware.json', request('GET', '/local-models/hardware'))
        scan = request('POST', '/local-models/scan', {'root':str(args.model.parent), 'limit':64, 'max_depth':1})
        candidate = next(item for item in scan['items'] if item['path'] == str(args.model))
        assert candidate['supported'] and candidate['format'] == 'gguf'
        receipt['discovered'] = {k:candidate.get(k) for k in ('format', 'architecture', 'quantization', 'bytes')}
        checks.append('bounded_discovery_of_actual_GGUF_weights')
        registration = {'candidate_id':candidate['id'], 'path':str(args.model), 'display_name':'CI real SmolLM2',
                        'purpose':'generation', 'device':'cpu', 'context_length':2048, 'engine_id':'llama-cpu'}
        record = request('POST', '/local-models/register', registration, expected=(200, 201))
        model_id = record['id']
        assert request('POST', '/local-models/register', registration, expected=(200, 201))['id'] == model_id
        request('POST', f'/local-models/{model_id}/start', expected=(200, 202))
        loaded = wait_for(lambda:request('GET', f'/local-models/{model_id}'), lambda r:r['state'] in ('ready', 'error'))
        assert loaded['state'] == 'ready', loaded
        assert all(loaded[k] for k in ('registered', 'process_started', 'healthy', 'gateway_verified'))
        receipt['loaded'] = {k:loaded.get(k) for k in ('state', 'pid', 'model_id', 'model_sha256', 'engine_id', 'engine_version', 'gateway_verified')}
        probe = {'model':loaded['model_id'], 'stream':True, 'max_tokens':32, 'temperature':0,
                 'messages':[{'role':'user', 'content':'Say hello in one short sentence. '+secrets.token_hex(8)}]}
        req = urllib.request.Request('http://127.0.0.1:49510/v1/chat/completions',
                                     data=json.dumps(probe).encode(), method='POST',
                                     headers={'Authorization':'Bearer '+gateway_key, 'Content-Type':'application/json'})
        with urllib.request.urlopen(req, timeout=40) as response:
            raw = response.read(256*1024+1)
            assert len(raw) <= 256*1024
            content = []
            done = False
            done_count = 0
            for line in raw.decode('utf-8').splitlines():
                if not line.startswith('data:'):
                    continue
                value = line[5:].strip()
                if value == '[DONE]':
                    done_count += 1
                    done = True
                    continue
                assert not done, 'Unexpected SSE data after DONE'
                event = json.loads(value)
                for choice in event.get('choices', []):
                    text = choice.get('delta', {}).get('content')
                    if isinstance(text, str) and text:
                        content.append(text)
            assert done_count == 1 and content, 'Actual gateway stream lacked content or unique DONE'
            assert raw.endswith((b'\n\n', b'\r\n\r\n')), 'Actual gateway stream ended inside an SSE event'
            (evidence/'gateway-stream.sse').write_bytes(raw)
            receipt['stream'] = {'request_id':response.headers.get('X-Request-ID'),
                                 'backend_id':response.headers.get('X-Backend-ID'),
                                 'cache_status':response.headers.get('X-Cache-Status'),
                                 'content_bytes':len(''.join(content).encode()),
                                 'sse_sha256':hashlib.sha256(raw).hexdigest(), 'done':done}
            assert receipt['stream']['cache_status'] == 'MISS', 'Fresh unique probe unexpectedly used cached output'
        repeated = request('POST', f'/local-models/{model_id}/start', expected=(200, 202))
        assert repeated['pid'] == loaded['pid'], 'Duplicate start created another model process'
        checks.append('owned_native_process_health_gateway_readback_and_actual_streaming_probe')
        checks.append('duplicate_registration_and_loading_are_idempotent')
        body = {'mode':'real', 'kind':'custom', 'model':loaded['model_id'], 'concurrency':1, 'duration_seconds':15,
                'inputs':[f'Write one short sentence about number {n}.' for n in range(8)]}
        task = request('POST', '/tasks', body, expected=(200, 201, 202), key='ci-real-local-v1')
        task_id = task['id']
        request('POST', f'/local-models/{model_id}/stop', expected=(409,))
        request('DELETE', f'/local-models/{model_id}', expected=(409,))
        checks.append('active_task_prevents_model_stop_and_removal')
        wait_for(lambda:request('GET', f'/tasks/{task_id}/snapshot'), lambda s:s['cumulative']['succeeded'] > 0, 45)
        request('POST', f'/tasks/{task_id}/stop', {})
        ended = wait_for(lambda:request('GET', f'/tasks/{task_id}'), lambda t:t['state'] in ('finalized', 'failed', 'interrupted'), 65)
        report = request('GET', f'/tasks/{task_id}/report')
        snapshot = request('GET', f'/tasks/{task_id}/snapshot')
        save(evidence/'task-report.json', report)
        save(evidence/'task-snapshot.json', snapshot)
        save(evidence/'task-request-proofs.json', request('GET', f'/tasks/{task_id}/requests?limit=100'))
        assert ended['state'] == 'finalized' and report['accounting_sealed'] and not report['formal_acceptance']
        assert snapshot['cumulative']['unfinished'] == 0 and snapshot['cumulative']['http_inflight'] == 0
        assert snapshot['cumulative']['succeeded'] > 0
        receipt['token_observation'] = {k:snapshot['cumulative'].get(k) for k in ('tpot', 'tpot_unavailable_reasons')}
        checks.append('real_gateway_task_stop_drain_and_original_report_flags')
        receipt['task_ids'] = [task_id]
        long_body = {**body, 'duration_seconds':120,
                     'inputs':[f'Write a continuous story of at least 2000 words about an explorer visiting planet {n}. '
                               'Use detailed scenes and dialogue. Continue without a summary or closing sentence. '
                               'Begin with Chapter One. Story identity: '+secrets.token_hex(8) for n in range(8)]}
        long_task = request('POST', '/tasks', long_body, expected=(200, 201, 202), key='ci-real-local-long-v1')
        task_id = long_task['id']
        receipt['task_ids'].append(task_id)
        # Long output can avoid EOS at the 512-token request limit. It does not
        # waive any usage/visible-token/byte/timing proof or manufacture TPOT.
        wait_for(lambda:request('GET', f'/tasks/{task_id}/snapshot'), lambda s:s['cumulative']['succeeded'] > 0, 110)
        request('POST', f'/tasks/{task_id}/stop', {})
        long_ended = wait_for(lambda:request('GET', f'/tasks/{task_id}'), lambda t:t['state'] in ('finalized', 'failed', 'interrupted'), 110)
        long_report = request('GET', f'/tasks/{task_id}/report')
        long_snapshot = request('GET', f'/tasks/{task_id}/snapshot')
        save(evidence/'long-task-report.json', long_report)
        save(evidence/'long-task-snapshot.json', long_snapshot)
        save(evidence/'long-task-request-proofs.json', request('GET', f'/tasks/{task_id}/requests?limit=100'))
        assert long_ended['state'] == 'finalized' and long_report['accounting_sealed'] and not long_report['formal_acceptance']
        receipt['long_generation_token_observation'] = {k:long_snapshot['cumulative'].get(k) for k in ('tpot', 'tpot_unavailable_reasons')}
        checks.append('long_generation_preserves_conditional_token_metrics_and_actual_request_proofs')
        stopped = request('POST', f'/local-models/{model_id}/stop')
        assert stopped['state'] == 'stopped' and not stopped['process_started'] and not stopped['gateway_verified']
        assert digest(args.model) == fixture['sha256']
        checks.append('stop_owned_engine_and_release_process_without_deleting_weights')
        manager.terminate()
        manager.wait(timeout=25)
        manager = start('manager-restarted', args.bin/'acceptance-manager', config)
        def history():
            try:
                return request('GET', f'/tasks/{task_id}')
            except urllib.error.URLError:
                return {}
        historical = wait_for(history, lambda t:t.get('id') == task_id, 30)
        assert historical['state'] == 'finalized' and historical['report_available']
        request('DELETE', f'/local-models/{model_id}', expected=(204,))
        assert digest(args.model) == fixture['sha256']
        checks.append('manager_restart_preserves_actual_history_and_remove_preserves_weights')
        receipt['task_id'] = task_id
        receipt['success'] = True
    except Exception as error:
        receipt['failure_type'] = type(error).__name__
        receipt['failure'] = str(error)[:2000]
        raise
    finally:
        if task_id:
            try:
                request('POST', f'/tasks/{task_id}/stop', {})
            except Exception:
                pass
        for process in reversed(owned):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
                    receipt['forced_owned_cleanup'] = True
                    receipt['success'] = False
        for name, handle in handles:
            handle.close()
            text = (private/(name+'.log')).read_text(errors='replace')[-128*1024:]
            for secret in secret_values:
                text = text.replace(secret, '<redacted>')
            (logs/(name+'.log')).write_text(text, encoding='utf-8')
        save(evidence/'receipt.json', receipt)
    assert receipt['success'], 'Owned fixture cleanup failed'


if __name__ == '__main__':
    main()
