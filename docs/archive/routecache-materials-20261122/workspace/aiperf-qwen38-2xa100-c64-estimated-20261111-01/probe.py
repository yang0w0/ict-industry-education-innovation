"""Functional checks against the isolated estimated shared-resource binary."""
import json
import run
import subprocess
import urllib.request

profile = run.ROOT / 'services/mock-backend/profiles/qwen38-27b-2xa100-int4.json'
base = [str(run.OUT / 'bin/shared-gpu.exe'), '-profile', str(profile)]
checks = {}
for allowed in [False, True]:
    args = base + ['-mode', 'check'] + (['-allow-estimated'] if allowed else [])
    checked = subprocess.run(args, capture_output=True, text=True, encoding='utf-8')
    assert checked.returncode == 0, checked.stderr
    plan = json.loads(checked.stdout)
    assert plan['serve_ready'] is allowed, plan
    checks['explicit_estimate_enabled' if allowed else 'default_estimate_gate'] = plan
proc = run.start(base + ['-mode', 'serve', '-allow-estimated'], run.OUT / 'functional-probe.log')
try:
    checks['initial_nodes'] = [run.ready(p, '/admin/status', proc) for p in run.PORTS]
    model = json.loads(profile.read_text(encoding='utf-8'))['model']['id']
    results = []
    for index, (input_units, output_units) in enumerate([(3, 7), (100, 31), (1024, 64)]):
        text = 'x' * max(1, 2 * input_units - 6)
        payload = {'model': model, 'messages': [{'role': 'user', 'content': text}],
                   'max_tokens': output_units, 'stream': True}
        req = urllib.request.Request(f'http://127.0.0.1:{run.PORTS[index]}/v1/chat/completions',
                                     data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=20) as response:
            body = response.read().decode('utf-8')
            headers = dict(response.headers)
        usage = None
        contents = 0
        for line in body.splitlines():
            if not line.startswith('data: ') or line == 'data: [DONE]':
                continue
            packet = json.loads(line[6:])
            usage = packet.get('usage') or usage
            contents += sum(bool((c.get('delta') or {}).get('content')) for c in packet.get('choices', []))
        assert 'data: [DONE]' in body and usage['prompt_tokens'] == input_units and usage['completion_tokens'] == output_units
        assert contents == output_units, (contents, output_units)
        results.append({'input_units': input_units, 'output_units': output_units,
                        'content_events': contents, 'usage': usage, 'response_headers': headers})
    checks['functional_requests'] = results
    checks['final_nodes'] = [run.http(p, '/admin/status') for p in run.PORTS]
    run.save(run.OUT / 'functional-probe.json', checks)
    print('PASS: estimate gate, 2 GPU/4 replica status, 3 exact-length streaming requests; not benchmark samples', flush=True)
finally:
    run.stop(proc)
    for handle in run.HANDLES:
        handle.close()
