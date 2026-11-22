"""Cross-check sealed exports, request classification and delivered identities."""
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics

OUT=Path(__file__).resolve().parent
def read(name): return json.loads((OUT/name).read_text(encoding='utf-8'))
def sha(name): return hashlib.sha256((OUT/name).read_bytes()).hexdigest()
summary=read('summary.json');manifest=read('manifest.json');execution=read('execution.json')
root=OUT.parent/'routecache-final-engineering-20261106'
for name,expected in read('bin/build-receipt.json')['source_sha256'].items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==expected, name
assert summary['comparison_valid'] and execution['status']=='PASS'
assert all(not row['forced'] for row in execution['cleanup'])
assert sha('inputs.jsonl')==manifest['inputs_sha256'] and sha('labels.jsonl')==manifest['labels_sha256']
assert sha('config.json')==manifest['config_sha256']
assert all(sha('bin/'+name)==digest for name,digest in manifest['binaries'].items())
points=read('gateway/prime-qdrant-points.json')
assert len(points)==4
scope_names=['tenant_scope','model_scope','revision_scope','knowledge_scope','prompt_scope','constraint_scope','extra_scope']
for point in points:
    assert len(point['vector'])==512 and all(math.isfinite(v) for v in point['vector'])
    assert point['payload']['entry_kind']=='routecache_semantic'
    assert all(point['payload'][name] for name in scope_names)
with (OUT/'requests.csv').open(encoding='utf-8-sig',newline='') as source:
    rows=list(csv.DictReader(source))
result={}
for face in ('baseline','gateway'):
    receipt=read(face+'/receipt.json');records=[row for row in rows if row['face']==face]
    assert receipt['aiperf_exit_code']==0 and receipt['export_complete']
    assert '--no-server-metrics' in receipt['command']
    for flag,expected in [('--benchmark-duration','60'),('--concurrency','64'),('--workers-max','4'),('--record-processors','2')]:
        assert receipt['command'][receipt['command'].index(flag)+1]==expected
    assert all(row['success'].lower()=='true' and row['label_prompt_sha_matches'].lower()=='true' for row in records)
    assert all(int(row['output_units'])==128 for row in records)
    cohorts=Counter(row['cohort'] for row in records)
    assert abs(cohorts['NEW']-cohorts['REPEAT'])<=1
    assert all(row['path'] in ('DIRECT_MOCK','MISS','BYPASS','DISABLED') for row in records if row['cohort']=='NEW')
    assert summary['faces'][face]['all_checks_pass']
    result[face]=dict(completed=len(records),cohorts=dict(cohorts),
        e2e_mean_ms=statistics.mean(float(row['e2e_ms']) for row in records),
        delivered_output_units=sum(int(row['output_units']) for row in records))
verification=dict(status='PASS',cross_checks=result,source_files_unchanged=True,
    optional_server_metrics_disabled_both_arms=True,real_gpu=False,first_attempt_excluded=True)
(OUT/'VERIFICATION.json').write_text(json.dumps(verification,indent=2),encoding='utf-8')
print(json.dumps(verification))
