"""Offline final report consistency, not additional performance trials."""
from pathlib import Path
import csv
import gzip
import hashlib
import json
import math
import subprocess
import sys

HERE=Path(__file__).resolve().parent
def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
summary=read(HERE/'SUMMARY.json')
checks=[]
for arm in summary['arms']:
    index=arm['index'];folder=HERE/f'arm-{index:02d}'
    original=HERE.parent/'sc64i2'/f'a{index:02d}'/'batches/c064-gateway/artifacts/profile_export_aiperf.json'
    assert read(folder/'native-all-metrics.json')==read(original)
    with (folder/'requests.csv').open(encoding='utf-8-sig',newline='') as stream:
        requests=list(csv.DictReader(stream))
    assert len(requests)==arm['issued']==arm['groups']['ALL']['requests']==sum(r['origin_calls'] for r in arm['per_node'].values())
    work=sum(r['work_Mock_units'] for r in arm['per_node'].values())
    assert work==arm['backend_work_Mock_units']
    duration=read(original)['benchmark_duration']['avg']
    assert math.isclose(arm['work_units_throughput'],work/duration,rel_tol=1e-14)
    with gzip.open(folder/'switch-decisions.jsonl.gz','rt',encoding='utf-8') as stream:
        decisions={r['request_id']:r for r in map(json.loads,stream)}
    assert len(decisions)==arm['issued']
    with gzip.open(folder/'switch-boundaries.jsonl.gz','rt',encoding='utf-8') as stream:
        boundaries=list(map(json.loads,stream))
    for row in boundaries:
        assert row['snapshot_reference']=='switch-decisions.jsonl.gz'
        assert row['before_request_id'] in decisions and row['after_request_id'] in decisions
    checks.append({'arm':index,'native_full_json_exact':True,'issued_all_rows_nodes_closed':True,'Mock_work_formula_unchanged':True,'all_boundary_references_resolve':True,'issued':arm['issued'],'boundary_count':len(boundaries)})
result=subprocess.run([sys.executable,str(HERE/'test-analysis.py')],capture_output=True,text=True)
assert result.returncode==0,result.stdout+result.stderr
verdict=read(HERE/'verdict.json')
assert verdict['failed_gates']==['pair_1:TPOT_all_request_mean_ms_per_Mock_unit']
names=['SUMMARY.json','verdict.json','ANALYSIS.md','SWITCHING.md','boundary-reference-verification.json','derived-csv-archive-verification.json']
receipt={'passed':True,'scope':'All native exported fields exact; derived counts/work formulas/ref tables verified; no new load', 'arms':checks, 'analysis_fixture_exit_code':result.returncode,'analysis_fixture_output':result.stdout+result.stderr,'failed_gates':verdict['failed_gates'],'frozen_sha256':{name:sha(HERE/name) for name in names},'report_reserve_bytes':16*1024*1024,'directory_bytes_before_this_receipt':sum(p.stat().st_size for p in HERE.rglob('*') if p.is_file())}
(HERE/'report-pipeline-verification.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
size=sum(p.stat().st_size for p in HERE.rglob('*') if p.is_file())
assert size<=16*1024*1024-128*1024
print(json.dumps({'passed':True,'directory_bytes':size,'report_reserve_bytes':16*1024*1024,'remaining_bytes':16*1024*1024-size,'frozen_sha256':receipt['frozen_sha256']},ensure_ascii=False))
