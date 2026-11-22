"""Seal final V5 evidence, preserving all earlier V4 receipts."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def main():
    epoch=h.OUT/'epoch-v5';report=epoch/'REPORT.txt';assert report.is_file()
    result=json.loads((epoch/'RESULT.json').read_text(encoding='utf-8'))
    assert result['source_unchanged_after_measurement'] and result['native_bank_unchanged'] and result['owned_cleanup_complete']
    files=set()
    for name in ['epoch-v5','fresh-v5','fresh-v5-audit','aiperf-final-v5-exec2-01']:
        files.update(path.resolve() for path in (h.OUT/name).rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    for pattern in ['final-v5-*','v5-cal-*','v5-operating-*']:
        for path in h.OUT.glob(pattern):
            if path.is_dir():files.update(item.resolve() for item in path.rglob('*') if item.is_file() and '__pycache__' not in item.parts)
            elif path.is_file():files.add(path.resolve())
    for name in ['PARAMETERS-LOCK.json','EVALUATION-INPUT-LOCK.json','EVALUATION-INPUT-LOCK-EXEC2.json']:
        value=json.loads((epoch/name).read_text(encoding='utf-8'))
        for filename,digest in value['input_sha256'].items():
            path=Path(filename).resolve();assert h.sha(path)==digest,filename;files.add(path)
    files.update((h.OUT/name).resolve() for name in ['report_final_v5.py','seal_delivery_v5.py','measure_final_v5.py','measure_final_v5_exec2.py','seal_evaluation_exec2_v5.py','awake_run.py','awake-run.json'])
    manifest=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        scope='V5 evidence only; V4 REPORT.md/delivery-sha256.json and sealed failures preserved unchanged.',
        files={str(path):dict(sha256=h.sha(path),bytes=path.stat().st_size) for path in sorted(files)})
    with (h.OUT/'delivery-sha256-v5.json').open('x',encoding='utf-8') as stream:json.dump(manifest,stream,indent=2)
    print(json.dumps(dict(sealed_files=len(files),manifest='delivery-sha256-v5.json')))

if __name__=='__main__':main()
