"""Seal complete diagnostic evidence while retaining failed qualification."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def main():
    epoch=h.OUT/'epoch-v6-diagnostic'
    result=json.loads((epoch/'RESULT.json').read_text(encoding='utf-8'))
    assert result['diagnostic_only'] and not result['qualification_pass']
    assert result['source_unchanged'] and result['native_bank_unchanged'] and result['owned_cleanup_complete']
    files=set()
    for name in ['epoch-v6','epoch-v6-diagnostic','fresh-v6','fresh-v6-audit','aiperf-final-v6-diagnostic-01','aiperf-final-v6-diagnostic-ports2']:
        files.update(path.resolve() for path in (h.OUT/name).rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    for path in h.OUT.glob('final-v6-diagnostic-*'):
        if path.is_dir():files.update(item.resolve() for item in path.rglob('*') if item.is_file() and '__pycache__' not in item.parts)
        elif path.is_file():files.add(path.resolve())
    for name in ['PARAMETERS-LOCK.json','EVALUATION-INPUT-LOCK.json']:
        value=json.loads((epoch/name).read_text(encoding='utf-8'))
        for filename,digest in value['input_sha256'].items():
            path=Path(filename).resolve();assert h.sha(path)==digest,filename;files.add(path)
    names=['validate_diagnostic_v6.py','measure_diagnostic_v6.py','seal_evaluation_diagnostic_v6.py',
        'report_diagnostic_v6.py','seal_diagnostic_delivery_v6.py','lock_diagnostic_parameters_v6.py',
        'awake_run_v6.py','dependencies_v6_diagnostic.py','stop_dependencies_v6_diagnostic.py','finish_diagnostic_ports2_v6.py','delivery-sha256-v5.json']
    files.update((h.OUT/name).resolve() for name in names)
    manifest=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),diagnostic_only=True,qualification_pass=False,
        scope='Final diagnostic evidence; original V4/V5 sealed artifacts and both failed V6 qualification runs retained. No formal acceptance.',
        files={str(path):dict(sha256=h.sha(path),bytes=path.stat().st_size) for path in sorted(files)})
    target=h.OUT/'delivery-sha256-v6-diagnostic.json'
    with target.open('x',encoding='utf-8') as stream:json.dump(manifest,stream,indent=2)
    print(json.dumps(dict(sealed_files=len(files),manifest=str(target),qualification_pass=False)))

if __name__=='__main__':main()
