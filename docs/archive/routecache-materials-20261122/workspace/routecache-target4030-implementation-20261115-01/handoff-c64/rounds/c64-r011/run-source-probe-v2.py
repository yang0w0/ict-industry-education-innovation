"""Run only the frozen14-request native source probe under the shared lock."""
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
from round_runtime import HERE, LEDGER, OWNER, hc, runtime


def digest(value):
    return hashlib.sha256(value).hexdigest()


def http(port, path, body=None, headers=None, method=None, timeout=30):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    request = urllib.request.Request('http://127.0.0.1:' + str(port) + path,
                                     data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.read(), dict(response.headers.items())


def main():
    design = hc.read(HERE / 'design-predeclared-02.json')
    root = Path(design['root'])
    assert len(design['cases']) + 1 == design['maximum_new_functional_requests'] == 14
    assert hc.sha(design['binary']['path']) == design['binary']['sha256']
    frozen_scripts = hc.read(HERE / 'protocol-freeze-02.json')
    for path, expected in frozen_scripts['files'].items():
        assert hc.sha(path) == expected, path
    for path, expected in design['files'].items():
        assert hc.sha(path) == expected, path
    processes, logs, commands, closures, responses = [], [], [], [], []
    counter = 0
    gateway = None
    started = time.time()

    def save(name, value):
        hc.write_new(root / name, value)

    def ready(port, path, proc, budget=60):
        limit = time.monotonic() + budget
        while time.monotonic() < limit:
            assert proc.poll() is None, 'Owned process exited before ready: ' + path
            try:
                if http(port, path, timeout=2)[0] == 200:
                    return
            except (OSError, urllib.error.URLError):
                time.sleep(.2)
        raise TimeoutError('Owned service readiness: ' + path)

    def launch(name, args, port, health, diagnostic=False):
        log = (root / (name + '.log')).open('xb')
        logs.append(log)
        env = dict(os.environ, GOMAXPROCS='16', MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='1' if diagnostic else '0')
        proc = subprocess.Popen([str(x) for x in args], cwd=root, stdout=log, stderr=subprocess.STDOUT,
                                env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        processes.append((name, proc))
        commands.append(dict(name=name, pid=proc.pid, args=[str(x) for x in args],
                             diagnostic_enabled=diagnostic, started_unix=time.time()))
        print('STARTED', name, proc.pid, flush=True)
        ready(port, health, proc)
        return proc

    def close(name, proc):
        if any(item['pid'] == proc.pid for item in closures):
            return
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
        closures.append(dict(name=name, pid=proc.pid, exit_code=proc.returncode, closed_unix=time.time()))

    def call(name, body, alias='a', phase='seed'):
        nonlocal counter
        assert counter < design['maximum_new_functional_requests']
        counter += 1
        save('request-' + name + '.json', dict(ordinal=counter, body=body, key_alias=alias,
                                              phase=phase, dispatched_unix=time.time()))
        key = {'a': 'r011-owned-source-a', 'b': 'r011-owned-source-b', 'plain': 'r011-owned-source-plain'}[alias]
        status, raw, headers = http(19490, '/v1/chat/completions', body,
                                    {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}, timeout=45)
        request_id = next((v for k, v in headers.items() if k.lower() == 'x-request-id'), None)
        with (root / ('response-' + name + '.sse')).open('xb') as stream:
            stream.write(raw)
        result = dict(name=name, ordinal=counter, phase=phase, request_id=request_id, status=status,
                      response_sha256=digest(raw), response_bytes=len(raw), headers=headers,
                      completed_unix=time.time())
        save('response-' + name + '.json', result)
        responses.append(result)
        assert status == 200 and request_id and b'[DONE]' in raw
        print('RESPONSE', name, headers.get('X-Cache-Status'), headers.get('X-Cache-Layer'), flush=True)
        return result

    def points():
        status, raw, _ = http(19433, '/collections/' + design['collection'] + '/points/scroll',
                               dict(limit=128, with_payload=True, with_vector=False))
        assert status == 200
        return json.loads(raw)

    def gateway_start(phase, diagnostic=True):
        config = root / ('revision.json' if phase == 'revision' else 'probe.json' if phase != 'seed' else 'seed.json')
        return launch('gateway-' + phase, [design['binary']['path'], '-config', config, '-routing', 'dynamic'],
                      19490, '/healthz', diagnostic=diagnostic)

    with runtime('native-source-probe-02'):
        try:
            for port in [19401, 19402, 19403, 19404, 19490, 19433, 19434, 19481, 19482]:
                with socket.socket() as connection:
                    connection.bind(('127.0.0.1', port))
            for item in hc.read(root / 'service-commands.json'):
                name, args = item['name'], item['args']
                if name == 'qdrant':
                    launch(name, args, 19433, '/readyz')
                    http(19433, '/collections/' + design['collection'],
                         dict(vectors=dict(size=512, distance='Cosine')), method='PUT')
                elif name == 'embedding':
                    launch(name, args, 19481, '/health')
                elif name == 'reranker':
                    launch(name, args, 19482, '/health')
                else:
                    port = int(args[args.index('-addr') + 1].rsplit(':', 1)[1])
                    launch(name, args, port, '/health')
            save('empty-store-snapshot.json', points())
            assert not points()['result']['points']
            gateway = gateway_start('seed')
            call('seed', design['seed'])
            limit = time.monotonic() + 45
            while True:
                snapshot = points()
                if snapshot['result']['points']:
                    break
                assert time.monotonic() < limit, 'Bounded seed persistence excluded'
                time.sleep(.25)
            assert len(snapshot['result']['points']) == 1 and snapshot['result']['next_page_offset'] is None
            save('seed-store-snapshot.json', snapshot)
            point = snapshot['result']['points'][0]
            payload = point['payload']
            answer = base64.b64decode(payload['value'], validate=True)
            content = json.loads(answer)['choices'][0]['message']['content']
            frozen = dict(schema='c64-r011-independent-native-source-expectation-v1', frozen_unix=time.time(),
                          design_sha256=hc.sha(HERE/'design-predeclared-02.json'), point_id=point['id'],
                          actual_point_id_sha256=digest(str(point['id']).encode('utf-8')),
                          value_sha256=digest(answer), value_bytes=len(answer),
                          content_sha256=digest(content.encode('utf-8')), content_bytes=len(content.encode('utf-8')),
                          profile_identity_version=payload['profile_identity_version'],
                          scopes={k: v for k, v in payload.items() if k.endswith('_scope')},
                          stored_at=payload['stored_at'], expires_at=payload['expires_at'],
                          snapshot_sha256=hc.sha(root/'seed-store-snapshot.json'),
                          complete_owned_snapshot=True, expected_positive_names=[x['name'] for x in design['cases'] if x['kind']=='positive'],
                          expected_negative_names=[x['name'] for x in design['cases'] if x['kind']=='negative'],
                          qualification='Final actual source event required; response equality alone is insufficient.', task_complete=False)
            save('independent-source-expectations.json', frozen)
            close('gateway-seed', gateway)
            gateway = None
            for phase in ['probe', 'revision', 'off']:
                gateway = gateway_start(phase, diagnostic=phase != 'off')
                for case in design['cases']:
                    if case['phase'] == phase:
                        call(case['name'], case['body'], case['key_alias'], phase)
                time.sleep(.3)
                close('gateway-' + phase, gateway)
                gateway = None
            save('final-store-snapshot.json', points())
            assert counter == 14
            save('run-complete.json', dict(status='CAPTURE_COMPLETE_PENDING_SOURCE_AUDIT', requests=counter,
                                          responses=len(responses), started_unix=started, ended_unix=time.time(),
                                          performance_windows=0, task_complete=False))
        except BaseException as error:
            save('run-failure.json', dict(error=repr(error), traceback=traceback.format_exc(),
                                         requests_dispatched=counter, started_unix=started, ended_unix=time.time(), task_complete=False))
            raise
        finally:
            for name, proc in reversed(processes):
                close(name, proc)
            for stream in logs:
                stream.close()
            save('processes.json', commands)
            save('closures.json', closures)
            save('response-index.json', responses)
    print('COMPLETE', counter, 'functional requests; no performance windows', flush=True)


if __name__ == '__main__':
    main()
