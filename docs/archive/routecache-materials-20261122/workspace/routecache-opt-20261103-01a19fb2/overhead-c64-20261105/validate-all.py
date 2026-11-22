"""Reapply the final postprocessing rules to all closed arms; no load or edits."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent


def one(index):
    # Each arm uses a fresh interpreter so the explicitly inapplicable min
    # rules never leak into full Gateway or direct validation.
    sys.argv=[str(__file__),str(index)]
    path=HERE/('min-gate-v4.py' if index in (6,7) else 'enum-extension.py')
    spec=importlib.util.spec_from_file_location('_closed_final_gate',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    run=module.run
    root=run.BASE/f'{"ov05m3" if index in (6,7) else "ov05"}/a{index:02d}'
    role='direct' if index in (1,4) else 'gateway'
    batch=root/f'batches/c064-{role}'
    from matrix_timed_verify_v5 import verify
    result=verify(batch,root.parent/'data/labels.jsonl',cap=6000,concurrency=64,
                  arm='baseline' if role=='direct' else 'l3',protocol=root/'protocol.json')
    lite={'arm':index,'passed':result['passed'],'issued':result.get('issued_count'),
          'issues':result.get('issues'),'native_counters':result.get('native_counters'),
          'raw_sha256':run.sha(batch/'artifacts/profile_export_raw.jsonl.gz'),
          'native_json_sha256':run.sha(batch/'artifacts/profile_export_aiperf.json'),
          'final_gate_source_sha256':run.sha(path),'new_pressure_windows':0}
    print(json.dumps(lite))
    if not result['passed']:raise SystemExit(1)


def main():
    result=[]
    for index in range(1,13):
        child=subprocess.run([sys.executable,str(__file__),'one',str(index)],stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE,env={**os.environ,'PYTHONUTF8':'1'},
                             creationflags=subprocess.CREATE_NO_WINDOW,timeout=90)
        (HERE/f'final-gate-{index:02d}.log').write_bytes(child.stdout+child.stderr)
        if child.returncode:raise RuntimeError(f'Closed final gate failed: {index}; see retained log')
        result.append(json.loads(child.stdout))
    (HERE/'all-final-gates.json').write_text(json.dumps({'passed':True,'arms':result,
         'reviewer':'root; not independent replication','new_loads':0},indent=2)+'\n','utf-8')
    print(json.dumps({'passed':True,'closed_arms':len(result),'new_loads':0}))


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='one':one(int(sys.argv[2]))
    else:main()
