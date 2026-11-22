"""Prepare one isolated, finite C64/60s Mock comparison; no service is started."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import yaml

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
AUDIT = OUT.parent / 'routecache-audit-opt-20261111-01'
PRIOR = OUT.parent / 'aiperf-strict5050-c1024-20261103-120039'
MODEL = 'Qwen3.8-27B'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

build = json.loads((AUDIT / 'build/build-receipt.json').read_text())
assert build['status'] == 'PASS'
for name, expected in build['source_sha256'].items():
    assert sha(ROOT / name) == expected, name
(OUT / 'bin').mkdir()
for name in ('gateway.exe', 'mock-backend.exe'):
    assert sha(AUDIT / 'build' / name) == build['binaries_sha256'][name]
    shutil.copy2(AUDIT / 'build' / name, OUT / 'bin' / name)
shutil.copy2(AUDIT / 'build/build-receipt.json', OUT / 'bin/build-receipt.json')
env = os.environ.copy()
env.update(GOTOOLCHAIN='local', GOENV='off', CGO_ENABLED='0', GOMAXPROCS='4',
           GOCACHE=str(AUDIT/'gocache'), GOTMPDIR=str(AUDIT/'tmp'))
command = [str(AUDIT/'toolchain/go/bin/go.exe'), 'build', '-trimpath', '-buildvcs=false',
           '-mod=readonly', '-o', str(OUT/'bin/baseline.exe'), './tools/baseline']
with (OUT/'baseline-build.log').open('xb') as log:
    result = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
assert result.returncode == 0

shutil.copy2(PRIOR/'workload.py', OUT/'workload_source.py')
spec = importlib.util.spec_from_file_location('workload_source', OUT/'workload_source.py')
work = importlib.util.module_from_spec(spec)
spec.loader.exec_module(work)
primes = [json.loads(line) for line in work.SOURCE.read_text(encoding='utf-8').splitlines() if line.strip()]
assert sha(work.SOURCE) == work.SOURCE_SHA256 and len(primes) == 4
save(OUT/'primes.json', primes)
seen = set(work.normalize(row['prompt']) for row in primes)
with (OUT/'inputs.jsonl').open('x', encoding='utf-8', newline='\n') as inputs, (OUT/'labels.jsonl').open('x', encoding='utf-8', newline='\n') as labels:
    for index in range(work.PAIRS):
        prompt, facts = work.novel_prompt(index)
        intent, repeat = work.repeat_prompt(index)
        for cohort, text, intent_id, extra in [('NEW', prompt, f'NEW-{index:05d}', facts),
                                              ('REPEAT', repeat, intent, {'prime_intent_id':intent})]:
            normalized = work.normalize(text)
            assert normalized not in seen
            seen.add(normalized)
            sid = f'{cohort}-{index:05d}'
            payload = dict(model=MODEL, messages=[dict(role='user', content=text)], temperature=0, max_tokens=128, stream=True)
            inputs.write(json.dumps(dict(session_id=sid, payload=payload), ensure_ascii=False)+'\n')
            label = dict(session_id=sid, sequence=2*index+(cohort=='REPEAT'), sequence_index=2*index+(cohort=='REPEAT'),
                         pair_index=index, cohort=cohort, intent_id=intent_id, prompt=text,
                         prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
                         semantic_expectation='distinct numeric facts' if cohort=='NEW' else 'same fact as prime, distinct phrasing', **extra)
            labels.write(json.dumps(label, ensure_ascii=False)+'\n')

cfg = yaml.safe_load((ROOT/'config/config.bench-4mock.yaml').read_text(encoding='utf-8'))
cfg['server']['listen'] = '127.0.0.1:19090'
cfg['auth'] = dict(api_keys=['sk-bench-local'], admin_api_keys=['sk-bench-admin-local'], allow_anonymous=False,
                   allow_admin_with_api_key=False, key_tenants={'sk-bench-local':'short5050'})
cfg['models'] = [dict(name=MODEL, backend_model=MODEL, cache_revision='short5050-security-audit-20261111', max_context=32768,
    endpoints=[dict(id=f'mock-{i+1}', url=f'http://127.0.0.1:{19101+i}', weight=1) for i in range(4)])]
cfg['logging'].update(access_log=True, level='info')
cfg['collector']['metrics_label_filters'] = ['model_name='+MODEL]
cfg['cache']['enabled'] = True
l3 = json.loads((ROOT/'config/config.final.acceptance.yaml').read_text(encoding='utf-8'))['cache']['l3']
l3['score'].update(threshold=.92, margin=.08)
l3['knowledge_revision'] = 'short5050-20261111'
l3['vector_store']['collection'] = 'short5050_20261111'
l3['max_response_bytes'] = 64 << 20
cfg['cache']['l3'] = l3
save(OUT/'config.json', cfg)
manifest = dict(schema='independent-4mock-c64-semantic5050-60s-v1', created_unix=time.time(), source_root=str(ROOT),
    concurrency=64, duration_s=60, grace_s=120, request_timeout_s=120, workers=4, record_processors=2,
    model_label=MODEL, real_gpu=False, real_model=False, simulator='legacy Mock, not A100 hardware calibration',
    nodes=[dict(id=f'mock-{i+1}', port=19101+i, base_ms=120 if i<2 else 260, tpot_ms=8 if i<2 else 14) for i in range(4)],
    output_work_units=128, queue_threshold=16, queue_slope_ms=40, max_queue_delay_ms=1500, max_inflight=200,
    wave_policy='fixed node classes; natural queue, batch and scheduling variation; no in-run tuning',
    planned_requests=65536, planned_new=32768, planned_semantic_repeat=32768, order='alternating NEW, REPEAT; finite single pass',
    ratio_note='60s stopping may leave one unpaired request; actual dispatched/completed class counts must be reported',
    warmup_requests_per_arm=4, exact_duplicates=0, prime_exact_duplicates=0,
    cache='gateway L1+in-memory L2+real Qdrant/CPU embedding/reranker L3; baseline none',
    quality_threshold=.92, quality_margin=.08, query_budget_ms=l3['query_budget_ms'],
    quality_note='production example score gates fixed before run; no target-engine quality acceptance claimed',
    baseline_build_command=command, binaries={p.name:sha(p) for p in (OUT/'bin').glob('*.exe')},
    inputs_sha256=sha(OUT/'inputs.jsonl'), labels_sha256=sha(OUT/'labels.jsonl'), config_sha256=sha(OUT/'config.json'),
    workload_source_sha256=sha(OUT/'workload_source.py'), primary_workload_source=str(PRIOR/'workload.py'))
save(OUT/'manifest.json', manifest)
print(json.dumps({k:manifest[k] for k in ('concurrency','duration_s','planned_requests','quality_threshold','binaries')}))
