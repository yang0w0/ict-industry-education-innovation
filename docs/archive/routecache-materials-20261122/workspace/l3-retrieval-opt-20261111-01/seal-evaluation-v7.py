"""Seal independently audited fresh-v7 inputs without parsing question contents."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def main():
    epoch=h.OUT/'epoch-v7';parent=epoch/'PARAMETERS-LOCK.json';frozen=read(parent)
    files={Path(name).resolve() for name in frozen['input_sha256']}
    for name,digest in frozen['input_sha256'].items():assert h.sha(Path(name))==digest,name
    required=['fresh-v7/heldout-queries.jsonl','fresh-v7/adversarial-same-numbers.jsonl','fresh-v7/fence-queries.jsonl',
        'fresh-v7/semantic-proof.json','fresh-v7/reserve-manifest.json','fresh-v7/audit-manifest.json',
        'corpus-10k-expanded/anchors.jsonl','fresh-v4/anchors.jsonl','validate_v5_exec2.py','harness_v7.py',
        'integrity_reader_v5.py','console_control_v5.py','measure_final_v7.py','seal_evaluation_v7.py']
    files.update((h.OUT/name).resolve() for name in required)
    manifest=read(h.OUT/'fresh-v7/audit-manifest.json');assert manifest.get('checks')
    for check in manifest['checks']:
        path=Path(check['file']);path=(path if path.is_absolute() else h.OUT/path).resolve()
        assert path.is_relative_to(h.OUT.resolve()) and h.sha(path)==check['sha256']
        receipt=read(path)
        for dotted,expected in check['expected'].items():
            actual=receipt
            for key in dotted.split('.'):actual=actual[key]
            assert type(actual) is type(expected) and actual==expected,(path,dotted)
        files.add(path)
    for name in ['fresh-v7','fresh-v7-audit']:
        folder=h.OUT/name;assert folder.is_dir()
        files.update(path.resolve() for path in folder.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    files.add(parent.resolve())
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        parent_parameter_lock=dict(file=str(parent.resolve()),sha256=h.sha(parent)),
        future_query_contents_parsed_by_optimizer=0,input_sha256={str(path):h.sha(path) for path in sorted(files)},
        scope='Hash-only independent reserve seal; no tuning after fresh-v7 outcomes.')
    with (epoch/'EVALUATION-INPUT-LOCK.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(locked_files=len(files),future_query_contents_parsed_by_optimizer=0)))

if __name__=='__main__':main()
