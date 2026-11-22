"""Narrow independent decoder/hash tests using real retained prime evidence."""
from pathlib import Path
import base64
import copy
import gzip
import importlib.util
import json

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('functional_verifier',HERE/'verify-functional-evidence.py')
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
old=v.BASE/'h30/a02/batches/c030-gateway/native/prime'
meta=v.read(old/'source-01.json')
raw=gzip.open(old/'source-01-response.sse.gz','rt',encoding='utf-8').read()
value=v.decode_sse(raw)
assert value['choices'][0]['message']['content']
proof=v.read(v.BASE/'dg22-cache-c30-20261105/audit/prime-source-proof.json')[0]
with gzip.open(old.parent/'gateway.stdout.log.gz','rt',encoding='utf-8') as stream:
    tenant=next(json.loads(line)['tenant'] for line in stream if meta['response_request_id'] in line and json.loads(line).get('msg')=='request')
scopes=v.expected_scopes(meta['request'],tenant,'test-model-a-r1',{'max_ctx':'32768'},'l3-eval-20261030-v1')
assert scopes==proof['seven_scopes'],(scopes,proof['seven_scopes'])
bad=raw.replace('data: [DONE]','')
try:v.decode_sse(bad)
except ValueError:pass
else:raise AssertionError('missing DONE accepted')
try:v.decode_sse(raw+'\ndata: {}\n')
except ValueError:pass
else:raise AssertionError('data after DONE accepted')
try:v.decode_sse(raw.replace('"stop"','"length"'))
except ValueError:pass
else:raise AssertionError('non-success finish accepted')
assert v.expected_scopes(dict(meta['request'],temperature=.5),tenant,'test-model-a-r1',{'max_ctx':'32768'},'l3-eval-20261030-v1')['constraint_scope']!=scopes['constraint_scope']
result={'passed':True,'real_retained_SSE_decoder':True,'seven_scope_hashes_match_original_raw_evidence':True,
        'malformed_SSE_rejections':3,'changed_temperature_changes_scope':True,'services_started':0,'new_business_requests':0}
(HERE/'functional-verifier-validation.json').write_text(json.dumps(result,indent=2)+'\n','utf-8')
print(json.dumps(result))
