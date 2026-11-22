"""Bounded-tail checkpoint only; never adjudicates incomplete measurements."""
import json
import time
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def tail_json(p):
    if not p.exists():return {}
    with p.open('rb') as f:
        f.seek(0,2);f.seek(max(0,f.tell()-131072));lines=f.read().splitlines()
    for line in reversed(lines):
        try:return json.loads(line)
        except (ValueError,UnicodeDecodeError):pass
    return {}
master=json.loads((B/'protocol.json').read_bytes());w=master['current_service_window']
p=json.loads(Path(w['plan_path']).read_bytes())
out=Path(p.get('out',B/'validation'/p.get('group','missing')))
s=tail_json(out/'samples.jsonl')
phase=next((x for x in reversed(('source','warmup','formal')) if (out/x/'responses.jsonl.gz.index.jsonl').exists()),None)
ix=tail_json(out/phase/'responses.jsonl.gz.index.jsonl') if phase else {}
r=dict(at_unix_ns=time.time_ns(),window=w['number'],status=w['status'],run_id=p.get('run_id',p.get('group')),
    phase=phase,last_observed_terminal_trace_index=ix.get('trace_index'),
    logical_bytes=s.get('logical_bytes'),allocated_bytes=s.get('allocated_bytes'),
    partial_is_not_final_verdict=True)
with (B/'main/formal-series-v4-progress.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(r)+'\n')
print(json.dumps(r))
