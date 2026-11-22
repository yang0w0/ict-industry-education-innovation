"""Meaningful offline rejection checks using a real retained HIT source."""
from pathlib import Path
import copy
import csv
import importlib.util
import json

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('hit_provenance', HERE/'verify-hit-provenance.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
batch = v.BASE/'h30/a02/batches/c030-gateway'
requests = list(csv.DictReader((v.BASE/'heterogeneous-c30-20261105/arm-02/requests.csv').open(encoding='utf-8-sig')))
inputs = {r['session_id']:r['payload'] for r in v.lines(v.BASE/'h30/data/requests.jsonl')}
logs = {r['request_id']:r for r in v.lines(batch/'native/gateway.stdout.log') if r.get('msg') == 'request'}
hit = next(r for r in requests if r['cache_status'] == 'HIT')
raw = next(r for r in v.lines(batch/'artifacts/profile_export_raw.jsonl') if r['metadata']['x_request_id'] == hit['client_uuid'])
decoded = v.native.decode_sse(raw)
payloads = v.wording.recover_payloads(v.BASE/'h30/a02/c030/nt/dependencies/qdrant-storage')
for rec in payloads:
    rec['body'] = json.loads(v.base64.b64decode(rec['payload']['value'], validate=True))
    rec['content_sha256'] = v.text_sha(v.wording.content_value(rec['payload']))
sources = v.prove_prime_availability(batch, payloads, logs, {})
cost = next(r for r in v.read(batch/'backend-cost-verification.json')['requests'] if r['request_id'] == hit['response_request_id'])
query = inputs[hit['label_id']]
event = logs[hit['response_request_id']]
grammar = v.wording.grammar_read()


def check(q=query, e=event, d=decoded, p=payloads, s=sources, c=cost):
    return v.check_hit(hit, q, e, d, p, s, c, 1, grammar)['verdict']


assert check() == 'SAFE_REPLAY'
bad = copy.deepcopy(cost); bad['Do_calls'] = 1
assert check(c=bad) == 'INCORRECT_OR_PROTOCOL_FAILURE'
assert check(c={}) == 'UNKNOWN'
assert check(s=[]) == 'UNKNOWN'
bad = copy.deepcopy(query); bad['model'] = 'different-model'
assert check(q=bad) == 'INCORRECT_OR_PROTOCOL_FAILURE'
bad = copy.deepcopy(query); bad['messages'][0]['content'] = v.wording.PRIME_TEXT['S3']
assert check(q=bad) == 'INCORRECT_OR_PROTOCOL_FAILURE'
bad = copy.deepcopy(decoded); bad['errors'] = ['incomplete_SSE']
assert check(d=bad) == 'INCORRECT_OR_PROTOCOL_FAILURE'
bad = copy.deepcopy(payloads)
for rec in bad:
    rec['payload']['expires_at'] = 1
assert check(p=bad) == 'INCORRECT_OR_PROTOCOL_FAILURE'
bad = copy.deepcopy(sources)
for source in bad:
    source['available_before_unix_ns'] = event['cache_first_write_unix_ns'] + 1
assert check(s=bad) == 'UNKNOWN'
bad = copy.deepcopy(sources)
same = next(s for s in bad if s['content_sha256'] == decoded['content_sha256'])
collision = copy.deepcopy(same); collision['source_log']['tenant'] = 'other-tenant'
assert check(s=bad+[collision]) == 'UNKNOWN'
result = {'passed':True, 'real_retained_positive':1, 'negative_and_missing_evidence_cases':9,
          'new_business_requests':0, 'scope':'actual HIT replay provenance only; counterfactual MISS opportunity gate is separate'}
(HERE/'HIT-verifier-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps(result))
