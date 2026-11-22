"""Offline, immutable follow-up receipts for the four short screening faces."""
import collections
import gzip
import json
from pathlib import Path
import re
import time
from importlib.util import module_from_spec, spec_from_file_location

OUT = Path(__file__).resolve().parent
spec = spec_from_file_location('joint480', OUT / 'joint480-analysis.py')
m = module_from_spec(spec)
spec.loader.exec_module(m)


def native(face):
    cap = face['observer']
    if not cap:
        return {'captured_operations': 0, 'observer_present': False}
    p = Path(cap['events_path'])
    ops = collections.defaultdict(dict)
    kinds = collections.Counter()
    with gzip.open(p, 'rt', encoding='utf-8') as f:
        for line in f:
            e = json.loads(line)
            kinds[e['kind']] += 1
            assert e['kind'] not in ops[e['operation_id']]
            ops[e['operation_id']][e['kind']] = e
    metrics = collections.defaultdict(lambda: collections.defaultdict(list))
    endpoints = collections.Counter()
    for op in ops.values():
        assert set(op) == {'native_request', 'native_response', 'native_transport_closed'}
        req, resp, close = (op[k] for k in ['native_request', 'native_response', 'native_transport_closed'])
        assert resp['status'] == 200
        t = close['timing']
        target = req['target_path'].split('?', 1)[0]
        family = 'query' if target.endswith('/points/query') else 'point_write' if target.endswith('/points') and req['method'] == 'PUT' else 'index' if target.endswith('/index') else 'other'
        endpoints[req['method']+' '+family] += 1
        for group in ['all', family]:
            metrics[group]['upstream_roundtrip_ms'].append((t['upstream_complete_monotonic_ns']-t['upstream_start_monotonic_ns'])/1e6)
            metrics[group]['body_ready_to_upstream_start_ms'].append((t['upstream_start_monotonic_ns']-t['request_body_complete_monotonic_ns'])/1e6)
            metrics[group]['upstream_complete_to_downstream_complete_ms'].append((t['downstream_complete_monotonic_ns']-t['upstream_complete_monotonic_ns'])/1e6)
    return {'observer_present': True, 'captured_operations': len(ops), 'event_kinds': dict(kinds),
            'endpoints': dict(endpoints), 'operation_timing': {k: {a: m.stat(b) for a, b in v.items()} for k, v in metrics.items()},
            'events_source': m.ident(p), 'limits': 'All stack phases incl. preparation; upstream includes Qdrant service+hop; downstream interval includes observer serialization/write, not isolated added cost against no-proxy.'}


def main():
    joint_path = OUT / 'joint480-review.json'
    joint = json.loads(joint_path.read_text(encoding='utf-8'))
    log = OUT.parent / 'validation/graceful-cache-tests-1/command.log'
    text = log.read_text(encoding='utf-8')
    skipped = re.findall(r'^--- SKIP: (\S+)', text, flags=re.M)
    assert len(skipped) == 14
    skip = {'schema': 'window14_cache_skip_followup_v1', 'created_unix_ns': time.time_ns(),
            'append_only_followup_to': m.ident(OUT / 'semantic-refresh-final-interface-review.json'),
            'source': m.ident(log), 'top_registered': 368, 'top_passed': 354, 'top_skipped': 14,
            'sub_passed': 249, 'failed': 0, 'skipped_names': skipped,
            'note': 'Original package exit0 remains true. 368 registered top-level tests is not 368 PASS. No tests were rerun.'}
    skip_path = OUT / 'window14-cache-skip-followup.json'
    assert not skip_path.exists()
    skip_path.write_text(json.dumps(skip, indent=2)+'\n', encoding='utf-8')
    supplement = {'schema': 'joint480_final_supplement_v1', 'created_unix_ns': time.time_ns(),
                  'full_analysis': m.ident(joint_path), 'skip_followup': m.ident(skip_path),
                  'observer_operation_review': {f['name']: native(f) for f in joint['faces']},
                  'retired_or_refresh_event_count': None,
                  'retired_reason': 'Not instrumented in these frozen emitted records; no zero value inferred.',
                  'conclusion': 'Both O faces off/on have identical 178 formal L3 HIT, 302 MISS, all480success. Queue unloading is measured; causal graceful effect is unproved. PDO1 remains failed. Only short screening, not formal qualification.'}
    dest = OUT / 'joint480-final-supplement.json'
    assert not dest.exists()
    dest.write_text(json.dumps(supplement, indent=2)+'\n', encoding='utf-8')
    lines = ['四组 480 条短轮联合复核（不是正式三轮成绩）', '', '| 面 | TTFT P99 ms | NEW240 窗口 TPOT P99 ms/unit | L3 HIT | 回源 queue P99 ms |', '|---|---:|---:|---:|---:|']
    for f in joint['faces']:
        lines.append(f"| {f['name']} | {f['subsets']['all']['statistics']['ttft_ms']['p99']:.4f} | {f['subsets']['NEW']['statistics']['window_tpot_ms']['p99']:.8f} | {f['cache_statuses'].get('HIT', 0)} | {f['subsets']['origin']['statistics']['queue_ms']['p99']:.3f} |")
    lines.extend(['', '全1920条 formal 的 CSV/raw SHA、SSE DONE、usage 与成功终态均核对；G/O逐request_id关联访问日志，D使用原Mock stage header。分位数为nearest-rank。', '',
                  'D/G各480回源，队列均值约701ms、P99约801ms。Ooff/on各302回源，只有一个回源观察到约56ms队列，P99为0；prefill仍约120ms。回源首帧到首正文P99由约261ms降为约117ms，decode wall/N P99由32.46/32.61降为14.06/13.99ms；支持缓存卸载减队列/解码放大，未改Mock曲线。', '',
                  'off/on各244次正式embedding/Qdrant阶段、242次rerank，理由分布完全相同（accepted178、low_margin62、slot_conflict232、其余各2）。Qdrant P99约3.13/3.19ms，rerank P99约58.94/51.01ms。不得把不同总体P99相减称为某阶段成本。', '',
                  'Ooff/on观察器均1137事件、379完整操作、drop0/retry0；逐操作上下游成本见supplement。进程CPU是整runner而非独立代理；retired/refresh无实测计数，保留null。', '',
                  '两组O都完整成功，不能把成功归因于graceful；短轮TTFT约77.6%/77.8%、NEW窗口约58.6%的相对下降仅属此次prefixscreen，不证明600s三轮目标。实际N仍逐请求保留，seed相同不等于跨面逐请求N配对。', '',
                  'window14实际354顶层PASS、14SKIP、249子例PASS、0FAIL；14项清单保存在不可变followup。生产源码未修改，本分析无HTTP/Go/tests。'])
    md = OUT / 'joint480-review.md'
    assert not md.exists()
    md.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps({'supplement': m.ident(dest), 'markdown': m.ident(md), 'skip': m.ident(skip_path),
                      'operations': {k: v.get('captured_operations') for k, v in supplement['observer_operation_review'].items()}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
