"""Audit preserved actual C64 Pick signals against completed request work."""
import collections
import datetime
import json
import math
from pathlib import Path
import statistics
import sys

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
ROUND = IMPL / 'handoff-c64/rounds/C64-R005'
ROOT = IMPL.parent / 'rc4030-perf/c64-r004'
OWNER = '01a1e029-ac59-7670-a4a6-93d53e8da412'
sys.path.insert(0, str(IMPL / 'handoff-c64'))
from ledger_helper import sha


def read(p):
    return json.loads(Path(p).read_text('utf-8'))


def timestamp(s):
    return datetime.datetime.fromisoformat(s).timestamp()


def summary(values):
    if not values:
        return None
    a = sorted(values)
    return dict(n=len(a), min=a[0], p05=a[math.ceil(len(a)*.05)-1],
                median=statistics.median(a), mean=statistics.mean(a),
                p95=a[math.ceil(len(a)*.95)-1], max=a[-1])


def main():
    state = read(IMPL / 'handoff-c64/STATE.json')
    assert state['owner_chat']['thread_id'] == OWNER and state['phase'] == 'ACTIVE'
    manifest = read(ROOT / 'manifest.json')
    all_fields, all_samples, windows, artifacts = [], [], [], {}
    for arm in manifest['arms']:
        folder = ROOT / 'runs' / arm['name']
        audited = {r['request_id']:r for r in read(folder / 'requests-audited.json')}
        logs, fields = [], []
        for line in (folder / 'gateway.log').open(encoding='utf-8'):
            if not line.startswith('{'):
                continue
            v = json.loads(line)
            if v.get('msg') != 'request':
                continue
            if v.get('backend_id') and v.get('completion_tokens',0) > 1:
                logs.append(dict(request_id=v['request_id'], backend=v['backend_id'],
                    at=timestamp(v['ts']), ts=v['ts'], tokens=v['completion_tokens'],
                    chunks=v.get('chunks'), tpot_ms=v.get('tpot_ms'),
                    measured=v['request_id'] in audited))
            if v.get('request_id') not in audited:
                continue
            for e in v.get('route_decision_evidence', []):
                for f in e['fields']:
                    if f['field'] in ('instant_tpot_token_ms', 'effective_tpot_ms'):
                        fields.append(dict(f, request_id=v['request_id'],
                            decision_timestamp=e['decision_timestamp'], window=arm['name']))
        by_node = {n: sorted([v for v in logs if v['backend']==n],key=lambda v:v['at'])
                   for n in ('mock-1','mock-2','mock-3','mock-4')}
        unique = {}
        for f in fields:
            if f['field'] == 'instant_tpot_token_ms' and f['valid']:
                unique[(f['candidate_backend_id'], f['source_sample_timestamp'])] = f
        samples = []
        for (node, at), f in unique.items():
            t = timestamp(at)
            # Access logging follows the M4 update; identify the nearest completed
            # request on that node, recording the gap rather than assuming exact ID.
            nearest = min(by_node[node], key=lambda v:abs(v['at']-t))
            gap = (nearest['at']-t)*1000
            actual = audited.get(nearest['request_id'])
            rec = dict(window=arm['name'], node=node, sample_at=at,
                signal_ms=f['value'], nearest_request=nearest, completion_log_gap_ms=gap,
                same_sample_id_proven=False)
            if nearest['tpot_ms'] and nearest['tpot_ms'] > 0:
                rec['signal_to_nearest_visible_tpot_ratio'] = f['value']/nearest['tpot_ms']
            if actual and actual.get('mock_decode_ms'):
                rec['nearest_backend_work_tpot_ms'] = actual['mock_decode_ms']/actual['output_units']
                rec['signal_to_nearest_backend_work_ratio'] = f['value']/rec['nearest_backend_work_tpot_ms']
            samples.append(rec)
        nodes = {}
        for node in by_node:
            ss = [s for s in samples if s['node']==node]
            ff = [f for f in fields if f['candidate_backend_id']==node and f['field']=='instant_tpot_token_ms' and f['valid']]
            nodes[node] = dict(signal_ms=summary([f['value'] for f in ff]),
                age_ms=summary([f['age_at_decision_ms'] for f in ff if f['age_at_decision_ms'] is not None]),
                completed_chunk_counts=dict(collections.Counter(v['chunks'] for v in by_node[node])),
                completed_usage_counts=dict(collections.Counter(v['tokens'] for v in by_node[node])),
                nearest_log_gap_ms=summary([s['completion_log_gap_ms'] for s in ss]),
                signal_to_nearest_visible_ratio=summary([s['signal_to_nearest_visible_tpot_ratio'] for s in ss if 'signal_to_nearest_visible_tpot_ratio' in s]),
                signal_to_nearest_backend_work_ratio=summary([s['signal_to_nearest_backend_work_ratio'] for s in ss if 'signal_to_nearest_backend_work_ratio' in s]))
        windows.append(dict(window=arm['name'], arm=arm['arm'], measured_requests=len(audited),
            field_counts=dict(collections.Counter((f['field']+'/' + str(f['valid'])) for f in fields)),
            unique_instant_samples=len(samples), nodes=nodes))
        all_fields.extend(fields)
        all_samples.extend(samples)
        for p in (folder/'gateway.log', folder/'requests-audited.json'):
            artifacts[str(p)] = sha(p)
    report = dict(schema='c64-r005-preserved-signal-audit-v1', owner=OWNER,
        source_campaign='c64-r004', windows=windows,
        field_counts=dict(collections.Counter(f['field']+'/'+str(f['valid']) for f in all_fields)),
        valid_instant_age_ms=summary([f['age_at_decision_ms'] for f in all_fields if f['field']=='instant_tpot_token_ms' and f['valid'] and f['age_at_decision_ms'] is not None]),
        unique_samples=len(all_samples), evidence_artifacts=artifacts,
        sample_mapping='Nearest same-node completion timestamp is diagnostic, not proven request-to-M4 sample binding.',
        source_unit_contract='M4 InstantTPOTTokenMS is node-level chunk EWMA multiplied by latest completed request generatedChunks/(completionTokens-1). Different chunk counts can change scale; not backend timing or tokenizer performance.',
        task_complete=False)
    out = ROUND / 'signal-audit-01.json'
    with out.open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    with (ROUND/'signal-samples-01.jsonl').open('x',encoding='utf-8') as f:
        for sample in all_samples:
            f.write(json.dumps(sample,ensure_ascii=False,separators=(',',':'))+'\n')
    print(json.dumps({k:report[k] for k in ('field_counts','valid_instant_age_ms','unique_samples')},ensure_ascii=False))
    for w in windows:
        print(json.dumps(w,ensure_ascii=False))


if __name__ == '__main__':
    main()
