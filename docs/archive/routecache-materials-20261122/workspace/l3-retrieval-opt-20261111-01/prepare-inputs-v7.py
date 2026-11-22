"""Prepare only exposed hashes and byte-identical scope configurations."""
import datetime as dt
import hashlib
import json
import unicodedata
import harness as h

def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def sha_text(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()

def main():
    epoch=h.OUT/'epoch-v7';old=read(h.OUT/'epoch-v6/existing-query-hashes.json')
    raw=set(old['raw_utf8_sha256']);normalized=set(old['custom_nfkc_whitespace_sha256']);inputs=dict(old['input_sha256'])
    for name in ('fresh-v6/heldout-queries.jsonl','fresh-v6/adversarial-same-numbers.jsonl'):
        p=h.OUT/name;inputs[name]=h.sha(p)
        with p.open(encoding='utf-8') as stream:
            for line in stream:
                if not line.strip():continue
                prompt=json.loads(line)['prompt'];raw.add(sha_text(prompt))
                normalized.add(sha_text(' '.join(unicodedata.normalize('NFKC',prompt).split())))
    assert len(raw)==len(normalized)==63000
    write(epoch/'existing-query-hashes.json',dict(raw_utf8_sha256=sorted(raw),custom_nfkc_whitespace_sha256=sorted(normalized),
        custom_normalization=old['custom_normalization'],input_sha256=inputs))
    runtime=read(epoch/'PROTOCOL.json')['fixed_runtime_options'];plans={}
    for suffix,options,revision in (('c64',runtime,None),('c1',dict(runtime,execution_core='legacy',overlap_upstream=False),None),('fence',runtime,None),('revision',runtime,'opt-r2')):
        config=h.configuration('opt_n11000_v4_hnsw32',readonly=True,**options)
        if revision:
            for model in config['models']:model['cache_revision']=revision
        plans[suffix]=config
    old_scope=h.OUT/'epoch-v6-diagnostic/audit-scope-configs.json'
    assert plans==read(old_scope),'scope configs differ from exact independently reviewed V6 diagnostic configs'
    write(epoch/'audit-scope-configs.json',plans)
    port_static=h.OUT/'epoch-v6-diagnostic/aiperf-ports2-static-review.json'
    write(epoch/'scope-port-plan-review.json',dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),scope_configs_byte_object_equal=True,
        prior_scope_review=str(old_scope),prior_scope_review_sha256=h.sha(old_scope),
        previous_independent_port_static_review=str(port_static),previous_independent_port_static_review_sha256=h.sha(port_static),
        aiperf_control_env={'AIPERF_SERVICE_WINDOWS_TCP_BASE_PORT':'43000','AIPERF_SERVICE_WINDOWS_TCP_PORT_RANGE':'5000'},
        control_ports_distinct_from_owned_service_ports=True,OS_port_availability_check_required_at_launch=True,
        scope='Exact configuration comparison only; V7 isolation behavior still requires live single-dimension fences.'))
    print(json.dumps(dict(exposed_query_hashes=len(raw),future_query_contents_parsed=0,scope_configs_equal=True)))

if __name__=='__main__':main()
