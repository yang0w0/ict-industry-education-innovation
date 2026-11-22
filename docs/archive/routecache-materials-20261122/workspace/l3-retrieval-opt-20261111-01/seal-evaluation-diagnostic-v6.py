"""Seal independently audited fresh-v6 inputs without parsing question contents."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def main():
    epoch=h.OUT/'epoch-v6-diagnostic';parent=epoch/'PARAMETERS-LOCK.json';frozen=read(parent)
    files={Path(name).resolve() for name in frozen['input_sha256']}
    for name,digest in frozen['input_sha256'].items():assert h.sha(Path(name))==digest,name
    required=['fresh-v6/heldout-queries.jsonl','fresh-v6/adversarial-same-numbers.jsonl','fresh-v6/fence-queries.jsonl',
        'fresh-v6/semantic-proof.json','fresh-v6/reserve-manifest.json','fresh-v6/audit-manifest.json',
        'corpus-10k-expanded/anchors.jsonl','fresh-v4/anchors.jsonl','validate_diagnostic_v6.py','harness_v6.py',
        'integrity_reader_v5.py','console_control_v5.py','measure_diagnostic_v6.py','seal_evaluation_diagnostic_v6.py','aiperf_v6.py','aiperf_compare.py','harness.py','experiment.py',
        'epoch-v6-diagnostic/audit-scope-configs.json']
    files.update((h.OUT/name).resolve() for name in required)
    manifest=read(h.OUT/'fresh-v6/audit-manifest.json');assert manifest.get('checks')
    for check in manifest['checks']:
        path=Path(check['file']);path=(path if path.is_absolute() else h.OUT/path).resolve()
        assert path.is_relative_to(h.OUT.resolve()) and h.sha(path)==check['sha256']
        receipt=read(path)
        for dotted,expected in check['expected'].items():
            actual=receipt
            for key in dotted.split('.'):actual=actual[key]
            assert type(actual) is type(expected) and actual==expected,(path,dotted)
        files.add(path)
    for name in ['fresh-v6','fresh-v6-audit']:
        folder=h.OUT/name;assert folder.is_dir()
        files.update(path.resolve() for path in folder.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    files.add(parent.resolve())
    value=dict(diagnostic_only=True,qualification_pass=False,availability_qualified=False,safety_qualified=False,target_reached=False,at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        parent_parameter_lock=dict(file=str(parent.resolve()),sha256=h.sha(parent)),
        future_query_contents_parsed_by_optimizer=0,input_sha256={str(path):h.sha(path) for path in sorted(files)},
        scope='DIAGNOSTIC_ONLY hash-only independent reserve seal; historical qualification FAILED; no tuning after fresh-v6 outcomes.')
    with (epoch/'EVALUATION-INPUT-LOCK.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(locked_files=len(files),future_query_contents_parsed_by_optimizer=0)))

if __name__=='__main__':main()
