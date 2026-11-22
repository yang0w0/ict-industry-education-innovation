"""Read-only native06 audit; all derived output stays beside this file."""
import ast
import collections
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / 'runs/routing-v12-cap16-screen-02'
OUT = Path(__file__).resolve().parent
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
summary = read(BATCH / 'recomputed/summary.json')
tree = ast.parse((ROOT / 'tools/wire_error_audit.py').read_text(encoding='utf-8'))
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'inspect')
scope = {'json': json, 'collections': collections}
exec(compile(ast.Module(body=[fn], type_ignores=[]), '<pure-wire-inspect>', 'exec'), scope)
sys.path.insert(0, str(ROOT / 'tools'))
from decision_report import pool

arm_rows, node_rows, wire, bucket, all_ids = [], [], {}, {}, set()
plain_startup = {
    'RouteCache Gateway 启动', '监听地址: 127.0.0.1:38090', '已注册模型:',
    '- test-retrieval-opt -> backend=test-retrieval-opt 实例数=4',
    '- test-retrieval-other -> backend=test-retrieval-opt 实例数=4',
    '鉴权: 已启用，密钥数=2', '缓存: 已启用',
}
for arm in sorted(BATCH.glob('[0-9][0-9]-*')):
    if not (arm / 'RESULT.json').exists():
        continue
    local = read(arm / 'gateway/analysis.json')
    native = read(arm / 'gateway/aiperf/profile_export_aiperf.json')
    audited = read(arm / 'gateway/requests-audited.json')
    gateway_ids = {x['gateway_request_id'] for x in audited}
    sem = local['cache_after'].get('semantic_l3') or {}
    counts, finish, limits = collections.Counter(), collections.Counter(), collections.Counter()
    raw_sha, n, bad_role = hashlib.sha256(), 0, 0
    ids = set()
    with (arm / 'gateway/aiperf/profile_export_raw.jsonl').open('rb') as stream:
        for line in stream:
            raw_sha.update(line)
            raw = json.loads(line)
            rid = raw['metadata']['x_request_id']
            assert rid not in ids and rid not in all_ids
            ids.add(rid)
            all_ids.add(rid)
            c, reasons = scope['inspect'](raw)
            counts.update(c)
            finish.update(reasons)
            n += 1
            payload = raw.get('payload') or {}
            limits[(str(payload.get('max_tokens')), str(payload.get('max_completion_tokens')))] += 1
            for event in raw.get('responses', []):
                for packet in event.get('packets', []):
                    value = packet.get('value')
                    if value == '[DONE]':
                        continue
                    for choice in json.loads(value).get('choices', []):
                        delta = choice.get('delta') or {}
                        bad_role += int('role' in delta and delta['role'] != 'assistant')
    assert n == local['groups']['ALL']['dispatched']
    assert not counts and bad_role == 0
    assert ids == {x['client_request_id'] for x in audited}
    wire[arm.name] = dict(n=n, counts=dict(counts), finish_reasons=dict(finish),
                         invalid_role_packets=bad_role, raw_sha256=raw_sha.hexdigest())
    classes, expected = collections.Counter(), collections.Counter()
    with (arm / 'gateway/instance/gateway.log').open(encoding='utf-8-sig') as stream:
        for line in stream:
            if not line.strip():
                continue
            if line.startswith('[startup]'):
                continue
            if line.strip() in plain_startup:
                continue
            log = json.loads(line)
            if log.get('msg') == 'request' and log.get('request_id') in gateway_ids:
                classes[str(log.get('output_class'))] += 1
                expected[str(log.get('expected_output_tokens'))] += 1
    assert sum(classes.values()) == n
    bucket[arm.name] = dict(actual_request_fields=[dict(max_tokens=k[0], max_completion_tokens=k[1], n=v) for k, v in limits.items()],
                           request_log_output_class=dict(classes), request_log_expected_output_tokens=dict(expected))
    for node, data in summary[arm.name]['nodes'].items():
        node_rows.append(dict(arm=arm.name, node=node, **data))
    p = pool([arm])
    arm_rows.append(dict(arm=arm.name, n=n, native_p99_ms=native['time_to_first_token']['p99'],
        RPS=native['request_throughput']['avg'], native_equal_TPOT_ms=native['inter_token_latency']['avg'],
        native_origin_TPOT_ms=p['origin_only_native_tpot_ms']['mean'],
        correct_L3=p['correct_L3'], REPEAT_fraction=p['repeat_fraction'],
        native_TPOT_valid_n=p['native_itl_valid_n'], native_TPOT_missing_n=p['native_itl_missing_n'],
        replay_zero_TPOT_n=p['replay_zero_itl'], wrong_reuse=local['groups']['ALL']['wrong_reuse'],
        NEW_reuse=sum(x['cohort'] == 'NEW' and x['cache_status'] in ('HIT', 'MERGED') for x in audited),
        HTTP_JSON_SSE_terminal_errors=sum(counts.values()), strict_role_error_packets=bad_role,
        semantic_query_timeouts=sem.get('timeouts'), semantic_failures=sem.get('failures'),
        semantic_stores_pre_stop=sem.get('stores'),
        Put_pre_stop=((sem.get('rpc') or {}).get('background') or {}).get('vector_put'),
        post_stop_pending=read(arm / 'semantic-shutdown-ack.json')['pending_semantic_tasks']))

assert len(node_rows) == 24 and len(all_ids) == 9949
for name, data in [('ARMS.json', arm_rows), ('NODES.json', node_rows), ('OUTPUT-BUCKET-OBSERVED.json', bucket),
                   ('WIRE-AUDIT.json', dict(status='PASS', n=9949, arms=wire,
                     scope='HTTP/JSON/error/terminal/doubleDONE/afterDONE and strictrole; no Mock MISS truth claim'))]:
    (OUT / name).write_text(json.dumps(data, indent=2), encoding='utf-8')
print(json.dumps(dict(arms=6, nodes=24, n=9949, wire_errors=0,
                     output_classes={k: v['request_log_output_class'] for k, v in bucket.items()})))
