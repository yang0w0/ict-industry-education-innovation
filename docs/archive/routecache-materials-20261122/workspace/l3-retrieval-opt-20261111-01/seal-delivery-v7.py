"""Seal completed V7 evidence without changing any prior epoch."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def main():
    epoch=h.OUT/'epoch-v7';result=json.loads((epoch/'RESULT.json').read_text(encoding='utf-8'))
    assert result['source_unchanged'] and result['native_bank_unchanged'] and result['owned_cleanup_complete']
    review=json.loads((epoch/'final-independent-review.json').read_text(encoding='utf-8'))
    assert review['all_checks_pass'] is True and review['unresolved_blockers']==0
    from validate_v5_exec2 import verify_sources
    verify_sources(json.loads((epoch/'source-after.json').read_text(encoding='utf-8')),h.ROOT)
    files=set()
    for name in ('epoch-v7','fresh-v7','fresh-v7-audit','aiperf-final-v7-01'):
        folder=h.OUT/name;assert folder.is_dir()
        files.update(p.resolve() for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    for p in h.OUT.glob('final-v7-*'):
        if p.is_dir():files.update(q.resolve() for q in p.rglob('*') if q.is_file() and '__pycache__' not in q.parts)
        elif p.is_file():files.add(p.resolve())
    for name in ('PARAMETERS-LOCK.json','EVALUATION-INPUT-LOCK.json'):
        lock=json.loads((epoch/name).read_text(encoding='utf-8'))
        for filename,digest in lock['input_sha256'].items():
            p=Path(filename).resolve();assert h.sha(p)==digest,filename;files.add(p)
    for name in ('report_final_v7.py','report_addendum_v7.py','record_manifest_compat_v7.py','seal_delivery_v7.py','seal_review_v7.py','archive_v7_source.py','freeze_source_v7.py','stop_dependencies_v7.py','run_independent_math_v7.py','prepare_tools_v7.py','prepare_inputs_v7.py','build_v7.py','delivery-sha256-v6-diagnostic.json'):
        files.add((h.OUT/name).resolve())
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        scope='V7 measured candidate only; prior epochs, failed qualification and raw measurements retained unchanged. No formal B24/real GPU acceptance.',
        safety_qualified=result['safety_qualified'],target_reached=result['target_reached'],
        files={str(p):dict(sha256=h.sha(p),bytes=p.stat().st_size) for p in sorted(files)})
    destination=h.OUT/'delivery-sha256-v7.json'
    with destination.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
    print(json.dumps(dict(sealed_files=len(files),manifest=str(destination),target_reached=result['target_reached'])))

if __name__=='__main__':main()
