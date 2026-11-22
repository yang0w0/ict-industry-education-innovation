"""Read existing traces and index the offline-only clock candidate."""
from pathlib import Path
from datetime import datetime,timezone
import difflib
import hashlib
import json

ROOT=Path(__file__).resolve().parent
FROZEN=ROOT.parent
RUN=FROZEN/'probe-run-a49b7c4725854e72826d7763258b1829'

def reference(path):
    raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

def main():
    worker=[json.loads(line) for line in (RUN/'worker.jsonl').read_text(encoding='utf8').splitlines()]
    helper=[json.loads(line) for line in (RUN/'helper.jsonl').read_text(encoding='utf8').splitlines()]
    first=next(row for row in worker if row['stage']=='ShellExecuteExW' and row['event']=='RETURN')
    last=helper[-1]
    patch=[]
    for name in ('boundary_journal.py','traced_native.py'):
        patch.extend(difflib.unified_diff((FROZEN/name).read_text(encoding='utf8').splitlines(True),
            (ROOT/name).read_text(encoding='utf8').splitlines(True),fromfile='frozen/'+name,tofile='offline-fix/'+name))
    (ROOT/'CLOCK-DIFF.patch').write_text(''.join(patch),encoding='utf8')
    urls=[
        'https://github.com/python/cpython/blob/v3.12.0/Python/pytime.c#L977-L1013',
        'https://github.com/python/cpython/blob/v3.12.0/Python/pytime.c#L1146-L1184',
        'https://github.com/python/cpython/blob/v3.14.0/Python/pytime.c#L1057-L1067',
        'https://github.com/python/cpython/blob/v3.14.0/Python/pytime.c#L1165-L1175',
        'https://docs.python.org/3.12/library/time.html#time.perf_counter',
        'https://docs.python.org/3.14/library/time.html#time.perf_counter']
    value=dict(schema='routecache-cross-interpreter-qpc-offline-fix-v1',at_utc=datetime.now(timezone.utc).isoformat(),
        status='TWO_TARGETED_FAKE_TESTS_PASS_NOT_DEPLOYED',frozen_journal=reference(FROZEN/'boundary_journal.py'),
        frozen_adapter=reference(FROZEN/'traced_native.py'),candidate_journal=reference(ROOT/'boundary_journal.py'),
        candidate_adapter=reference(ROOT/'traced_native.py'),
        adapter_byte_identical=(FROZEN/'traced_native.py').read_bytes()==(ROOT/'traced_native.py').read_bytes(),
        review_diff=reference(ROOT/'CLOCK-DIFF.patch'),tests=reference(ROOT/'test_clock_domain.py'),
        test_log=reference(ROOT/'clock-tests.log'),source_notes=reference(ROOT/'CLOCK-SOURCES.md'),primary_sources=urls,
        runtime_observation=dict(worker=reference(RUN/'worker.jsonl'),helper=reference(RUN/'helper.jsonl'),
            worker_reference_line=first['seq']+1,helper_reference_line=last['seq']+1,
            worker_wall_ns=first['wall_ns'],helper_wall_ns=last['wall_ns'],
            worker_logical_monotonic_ns=first['monotonic_ns'],helper_logical_monotonic_ns=last['monotonic_ns'],
            wall_delta_ns=last['wall_ns']-first['wall_ns'],
            logical_mono_delta_ns=last['monotonic_ns']-first['monotonic_ns']),
        limits=['Installed helper patch release/clock_info was not captured',
            'Versioned upstream source supports the explanation; no installed interpreter query was made',
            'No actual wall-gate deadline violation was established',
            'No runtime PASS or reinterpretation of existing failure was created'],
        real_RunAs=0,real_child_processes_started=0,explicit_native_API_queries=0,real_ledger_mutations=0)
    path=ROOT/'CLOCK-RECEIPT.json'
    with path.open('x',encoding='utf8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps(dict(receipt=reference(path),journal=reference(ROOT/'boundary_journal.py'),adapter=reference(ROOT/'traced_native.py'))))

if __name__=='__main__':main()
