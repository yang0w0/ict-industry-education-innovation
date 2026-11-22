"""Hash-only sealing of the independently authored reserve after parameters freeze."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))

def main():
    epoch=h.OUT/'epoch-v5';parent=epoch/'PARAMETERS-LOCK.json'
    frozen=read(parent);files={Path(name).resolve() for name in frozen['input_sha256']}
    for name,digest in frozen['input_sha256'].items():assert h.sha(Path(name))==digest,name
    required=['fresh-v5/heldout-queries.jsonl','fresh-v5/adversarial-same-numbers.jsonl',
        'fresh-v5/fence-queries.jsonl','fresh-v5/semantic-proof.json','fresh-v5/reserve-manifest.json',
        'fresh-v5/audit-manifest.json','corpus-10k-expanded/anchors.jsonl','fresh-v4/anchors.jsonl',
        'integrity_reader_v5.py','measure_final_v5.py','seal_evaluation_v5.py','lock_parameters_v5.py',
        'epoch-v5/existing-query-hashes.json']
    files.update((h.OUT/name).resolve() for name in required)
    import aiperf_compare as runner
    executable=runner.AIPERF.resolve()
    for pool in (8,16,32):
        manifest=read(h.OUT/f'v5-operating-pool{pool}/manifest.json')
        assert h.sha(executable)==manifest['aiperf_executable_sha256']
    files.add(executable)
    audit=read(h.OUT/'fresh-v5/audit-manifest.json');assert audit.get('checks')
    for check in audit['checks']:
        path=Path(check['file']);path=(path if path.is_absolute() else h.OUT/path).resolve()
        assert path.is_relative_to(h.OUT.resolve()) and h.sha(path)==check['sha256']
        receipt=read(path)
        for dotted,expected in check['expected'].items():
            actual=receipt
            for key in dotted.split('.'):actual=actual[key]
            assert type(actual) is type(expected) and actual==expected,(path,dotted)
        files.add(path)
    for name in ['fresh-v5','fresh-v5-audit']:
        folder=h.OUT/name;assert folder.is_dir()
        files.update(path.resolve() for path in folder.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    files.add(parent.resolve())
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        parent_parameter_lock=dict(file=str(parent.resolve()),sha256=h.sha(parent)),
        future_query_contents_parsed_by_optimizer=0,
        input_sha256={str(path):h.sha(path) for path in sorted(files)},
        scope='Hash-only reserve seal; explicit independent audit flags checked; no tuning after new outcomes.')
    with (epoch/'EVALUATION-INPUT-LOCK.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(locked_files=len(files),future_query_contents_parsed_by_optimizer=0)))

if __name__=='__main__':main()
