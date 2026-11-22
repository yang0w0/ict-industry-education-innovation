"""Seal the negative routing decision and offline contract, preserving prior evidence."""
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[1]
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
fixed = {
    'analysis/window-return-routing-cap16-06.json': '882bda3bcffa276845500b56309d00d354652ec1cef3e6dd3eb80545128c9e99',
    'analysis/routing06-results/COMBINED-RECEIPT-v02.json': '185e8534d89930db9be53a2b80c05a375721ff232b350de5defd6f0f77104a8f',
    'analysis/routing-signal-admission-next/P0-COMBINED-RECEIPT-v02.json': '6673041bff1385f814d2a74df787e640ace616d04075dc8b100bd8d0573a562c',
    'analysis/m4-first-content-contract-02/CONTRACT-RECEIPT.json': 'ea26e28d417255734002d0d6c620b7b44923556f0f54d1149a57720c16b0a73d',
}
for relative, expected in fixed.items():
    assert sha(ROOT / relative) == expected, relative
    nested = read(ROOT / relative)
    for row in nested.get('files', []):
        assert sha(ROOT / row['path']) == row['sha256'], row['path']
history = read(ROOT / 'analysis/historical/summary.json')
assert history['combined']['n'] == 3312
assert history['combined']['slow_NEW_dispatch_over'] == 603
assert sum(history[r]['gateway']['correct_l3'] for r in ('r1', 'r2')) == 1150
current = read(ROOT / 'analysis/delivery-recomputed-02/RECOMPUTED-DECISION.json')
old = current['old_same_build_contest_target']
assert old['over_target'] == 741 and old['n'] == 3376 and not old['achieved']
assert current['C500']['pairs'][0]['reduction_pct'] > 0 > current['C500']['pairs'][1]['reduction_pct']
assert current['C16']['pairs'][0]['reduction_pct'] < 0
arms = read(ROOT / 'analysis/routing06-results/ARMS.json')
assert len(arms) == 6 and sum(a['n'] for a in arms) == 9949
assert sum(a['semantic_query_timeouts'] for a in arms) == 33
for a in arms:
    assert a['wrong_reuse'] == a['NEW_reuse'] == a['HTTP_JSON_SSE_terminal_errors'] == a['strict_role_error_packets'] == 0
receipt_paths = list(fixed)
extra_paths = [
    'ROUTING-DECISION.zh-CN.txt', 'NEXT-EXECUTION-PROMPT.zh-CN.txt', 'HANDOFF.md',
    'SOURCE-PROVENANCE.json', 'tools/recompute.py', 'tools/recompute_delivery.py', 'tools/slow_new_gap.py',
    'tools/decision_report.py', 'tools/seal_delivery.py',
    'analysis/delivery-recomputed-02/RECOMPUTED-DECISION.json',
    'analysis/delivery-recomputed-02/COHORT-TAIL-RATES.csv', 'analysis/delivery-recomputed-02/COHORT-TAIL-RATES.json',
    'analysis/historical/summary.json', 'analysis/HISTORICAL-COHORTS.csv',
    'analysis/ARMS-v2.csv', 'analysis/NODES-v2.csv', 'analysis/COHORTS-v2.csv',
    'analysis/TABLES-NOTES.zh-CN.txt', 'analysis/local-arm-ledger-v2.json',
    'analysis/routing06-results/ARMS.json', 'analysis/routing06-results/NODES.json',
    'analysis/routing06-results/NODES.csv', 'analysis/routing06-results/COHORTS.json',
    'analysis/routing06-results/PAIRED-NATIVE.json', 'analysis/routing06-results/WIRE-AUDIT.json',
    'analysis/routing06-results/RESULTS-v02.zh-CN.txt', 'analysis/FINAL888-E2E-VERIFIED.json',
    'candidates/C500-overlay.json', 'candidates/WC08C16-prepared/CONFIG-DELTA.json',
    'runs/routing-v12-cap16-screen-02/05-G-R0/gateway/instance/config.json',
]
manifest = []
for relative in receipt_paths + extra_paths:
    path = ROOT / relative
    manifest.append(dict(path=relative, sha256=sha(path), bytes=path.stat().st_size))
packet = dict(stage='ROUTING-NEGATIVE-DECISION-DELIVERY-01', created_unix=time.time(),
    status='DELIVERED_KEEP_R0_NO_ADOPTED_ROUTING_CHANGE',
    conclusion_zh='参数候选没有可采用的重复收益，保留R0；旧同构建40%未达，最终888无新B为UNKNOWN。',
    original_archive_sha256='ce9ddd8a1c0dd6ea33e81d8b6d7ccb04ae1680686a6d1846c4f2ee7188617121',
    final_source_zip_sha256='cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51',
    gateway_sha256='d05564b1e59aecfb18ee092b2a735d7c5897767816e6ca5d6efeb563a885e996',
    mock_sha256='28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a',
    historical=dict(gateway_n=3312, slow_NEW_dispatch_to_visible_over=603, correct_L3=1150),
    final_source_native=dict(completed_arms=6, planned_arms=8, requests=9949,
        C500_pair_reduction_pct=[p['reduction_pct'] for p in current['C500']['pairs']],
        C16_pair_reduction_pct=current['C16']['pairs'][0]['reduction_pct'],
        C16_reverse='NOT_RUN', semantic_query_timeouts=33, HTTP_SSE_strict_role_wrong_NEW_reuse=0,
        native_independent_confirmation='NOT_RUN_NO_STABLE_CANDIDATE',
        forty_percent='UNKNOWN_NO_SAME_SOURCE_B'),
    old_same_build_target=dict(B_p99_ms=old['B']['ttft']['p99'], R1_p99_ms=old['R1']['ttft']['p99'],
        reduction_pct=old['reduction_pct'], target_ms=old['target_ms'], achieved=False, over_n=741, n=3376,
        not_transferable_to_final_source=True),
    offline_contract=dict(status='DRAFT_REVIEW_SUBMITTED_NOT_IMPLEMENTED', source_scope='888 selected evidence;891 binding unresolved',
        base_matrix_cases=20, necessary_extra_assertions=6, all_tests='NOT_RUN', new_reader_or_production_changes=False),
    source_integrity_note='Original/source ZIP identities verified in prior sealed provenance/build receipts; this document-only seal validates referenced small manifests, not a new heavy archive scan.',
    no_new_services_Go_native=True, adopted_routing_patch=None,
    rollback='Use full same-batch R0 config; current adoption remained R0, no deployment changed.',
    original_raw_locations=['runs/routing-v12-cap16-screen-02', 'runs/routing-v12-cap16-screen-01',
        'runs/combination-target-01', 'analysis/historical', 'analysis/ARMS-v2.csv'],
    files=manifest)
destination = ROOT / 'DELIVERY-RECEIPT-01.json'
assert not destination.exists()
destination.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(dict(path=str(destination), sha256=sha(destination), files=len(manifest), status=packet['status'])))
