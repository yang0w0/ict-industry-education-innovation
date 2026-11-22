"""Summarize AIPerf connection reuse and actual exceptions in finished arms."""
import argparse
import json
from pathlib import Path
from analyze_remote import collect

REMOTE = r"""
import json,pathlib,sys
p=pathlib.Path(sys.argv[1])
out={}
for arm in sorted(p.glob('C*-r*-*')):
    if not (arm/'analysis.json').is_file():
        continue
    analysis=json.loads((arm/'analysis.json').read_bytes())['counts']
    records=reused=errors=0
    failures=[]
    for f in sorted((arm/'native/artifacts').rglob('profile_export.jsonl')):
        for line in f.open():
            v=json.loads(line)
            if v.get('metadata',{}).get('benchmark_phase')=='warmup':
                continue
            records+=1
            trace=v.get('trace_data') or {}
            at=trace.get('connection_reused_ns')
            reused+=bool(at)
            err=v.get('error')
            if err:
                errors+=1
                msg=json.dumps(err)
                classes=[k for k in ('ServerDisconnectedError','ClientOSError','ConnectionResetError') if k in msg]
                stop=trace.get('error_timestamp_ns')
                failures.append({'classes':classes,'reused':bool(at),'reuse_to_error_ms':
                    (stop-at)/1e6 if type(stop)==int and type(at)==int and 0<at<=stop else None})
    assert records==analysis['requests'] and errors==analysis['failed']
    out[arm.name]={'requests':records,'reused_connections':reused,'failed_requests':errors,'failures':failures}
print(json.dumps({'windows':out,'scope':'AIPerf connection_reused and error trace timestamps. Socket idle age is not recorded.'}))
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    data=collect(args.remote_job,REMOTE.encode())
    args.output.write_text(json.dumps(data,indent=2),encoding="utf-8")
    print({k:(v["failed_requests"],v["reused_connections"],v["requests"]) for k,v in data["windows"].items()})
