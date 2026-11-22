"""Three functional requests verify the existing Mock input/output mapping."""
import json
import run
import urllib.request

proc = run.launch([run.ROOT / 'bin/mock-backend.exe', '-addr', '127.0.0.1:19201',
                   '-tokens-min', '1000', '-tokens-max', '1000', '-prefix-cache-capacity', '0'],
                  run.OUT / 'mapping-probe.log')
results = []
try:
    run.ready(19201, '/health', proc)
    for input_units, output_units in [(3, 7), (100, 31), (1024, 64)]:
        text = 'x' * max(1, 2 * input_units - 6)
        payload = {'model': run.MODEL, 'messages': [{'role': 'user', 'content': text}],
                   'max_tokens': output_units, 'stream': False}
        req = urllib.request.Request('http://127.0.0.1:19201/v1/chat/completions',
                                     data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as response:
            actual = json.load(response)
        usage = actual['usage']
        assert usage['prompt_tokens'] == input_units and usage['completion_tokens'] == output_units, usage
        results.append({'input_units': input_units, 'output_units': output_units, 'actual_usage': usage})
    run.save(run.OUT / 'mapping-probe.json', results)
    print('3 functional input/output mapping requests PASS; not benchmark samples', flush=True)
finally:
    run.stop(proc)
    for handle in run.HANDLES:
        handle.close()
