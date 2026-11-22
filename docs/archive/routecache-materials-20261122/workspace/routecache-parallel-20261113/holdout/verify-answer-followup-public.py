"""Verify only the independent public development probe; never read blind data."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import shutil
import zipfile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'answer/followup'
RUN = SOURCE / 'runs/20261113-174915'
EVIDENCE = ROOT / 'evidence/answer-followup-public-20261113'

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    public = read(SOURCE / 'RESULT.json')
    receipt = read(RUN / 'RESULT.json')
    frozen = read(RUN / 'FROZEN.json')
    grant = read(RUN / 'GRANT.json')
    returned = read(SOURCE / 'performance-window.json')
    assert receipt['exit_code'] == 0 and receipt['rows'] == 304
    assert receipt['source_sha256'] == frozen['source_sha256']
    assert sha(RUN / 'observations.json') == receipt['observations_sha256']
    assert sha(RUN / 'go-test.log') == receipt['log_sha256']
    assert sha(RUN / 'GRANT.json') == receipt['grant_sha256']
    assert grant['state'] == 'GRANTED' and grant['single_use'] is True
    assert grant['recipient'] == '01a1d356-90d7-7372-b6f4-9f0db82ef61d'
    assert grant['not_before_unix'] <= returned['started_unix'] < grant['expires_unix']
    assert receipt['seconds'] <= grant['max_seconds']
    assert sha(SOURCE / 'WINDOW-REQUEST.md') == grant['request_sha256']
    assert sha(SOURCE / 'run_probe.py') == grant['runner_sha256']
    assert returned['state'] == 'RELEASED' and returned['all_owned_processes_stopped'] is True
    assert read(SOURCE.parent / 'performance-window.json')['state'] == 'RELEASED'
    archive = Path(receipt['baseline']['source_zip'])
    assert sha(archive) == grant['baseline_zip_sha256'] == '3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3'
    assert sha(Path(receipt['go_binary'])) == receipt['go_binary_sha256'] == '8328d44e29aafb5779e4424c639fa18cbd0a437cf71faa0b0f1ccc7b2c6fb98c'
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist()) == 829
        for n in z.namelist():
            assert hashlib.sha256(z.read(n)).hexdigest() == receipt['source_sha256'][n], n
    for n, expected in receipt['source_sha256'].items():
        assert sha(SOURCE / 'source' / n) == expected, n
    test = 'internal/cache/answer_followup_diagnostic_test.go'
    assert receipt['source_sha256'][test] == '6a377c1f468be68dab744126561648fe8a0ecce7c9e2645f03eb6b0da7674c9f'
    assert sha(RUN / 'answer_followup_diagnostic_test.go') == receipt['source_sha256'][test]
    frozen_inventory = EVIDENCE / 'delivery/FILES-SHA256.json'
    inventory = read(frozen_inventory if frozen_inventory.exists() else SOURCE / 'delivery/FILES-SHA256.json')
    for n, expected in inventory.items():
        assert sha(SOURCE / n) == expected, n
    rows = read(RUN / 'observations.json')
    counts = Counter(r['kind'] for r in rows)
    assert counts == {'effective_options': 8, 'seed': 32, 'query': 128, 'direct_injection_control': 128, 'publication_control': 1, 'publication_after_worker': 1, 'reuse_review_control': 3, 'reuse_review_negative': 3}
    identities = [(r['kind'], r.get('fixture'), r.get('embedding'), r.get('guard'), r.get('reset', r.get('fresh_instance_per_seed')), r.get('query_type'), r.get('variant')) for r in rows]
    assert len(set(identities)) == len(rows) == 304
    seeds = [r for r in rows if r['kind'] == 'seed']
    allowed = [r for r in seeds if r['admission']['Allowed']]
    assert len(allowed) == 24
    for s in seeds:
        if s['admission']['Allowed']:
            assert s['actual_puts'] == s['semantic_store_counter_delta'] == 1
            assert s['readback_complete_response'] and s['exact_cache_hit']
            assert s['index_after']['ready'] and s['index_after']['entries'] > s['index_before']['entries']
        else:
            assert s['actual_puts'] == 0 and not s['exact_cache_hit']
    queries = [r for r in rows if r['kind'] == 'query']
    injected = [r for r in rows if r['kind'] == 'direct_injection_control']
    keys = ['fixture', 'embedding', 'guard', 'reset', 'query_type']
    pairs = list(zip(queries, injected))
    assert len(pairs) == 128 and all(all(q[k] == d[k] for k in keys) for q, d in pairs)
    assert not any(q['hit'] != d['hit'] for q, d in pairs)
    assert sum(q['reason'] != d['reason'] for q, d in pairs) == 14
    assert all(not q['reset'] for q, d in pairs if q['reason'] != d['reason'])
    assert sum(q['hit'] for q in queries) == sum(d['hit'] for d in injected) == 20
    negatives = [r for r in queries + injected if r['query_type'] in ('negative', 'tenant')] + [r for r in rows if r['kind'] == 'reuse_review_negative']
    assert len(negatives) == 131 and not any(r['hit'] for r in negatives)
    for q in queries:
        if q['hit']:
            assert q['layer'] == 'L3'
    constant = [r for r in queries if r['embedding'] == 'constant']
    rectangle = [r for r in constant if r['fixture'] == 'rectangle' and r['query_type'] in ('same_text_l3', 'paraphrase')]
    assert len(rectangle) == 8 and all(r['hit'] for r in rectangle)
    unknown_relation = [r for r in constant if r['fixture'] in ('unconsumed_rectangle', 'length') and r['query_type'] in ('same_text_l3', 'paraphrase')]
    assert len(unknown_relation) == 16 and all(r['task_relation_unknown'] and not r['hit'] for r in unknown_relation)
    ttl = [r for r in constant if r['fixture'] == 'l2_ttl' and r['query_type'] == 'paraphrase']
    assert len(ttl) == 4 and all(r['question_fact_mismatch_code'] == 2 and not r['hit'] for r in ttl)
    assert all(r['slots']['question_fact'] == '?' and r['stage1'] == 'missing_slot' for r in ttl)
    assert sum(r['reason'] == 'low_score' for r in queries if r['embedding'] == 'hash32') == 4
    assert public['seed_admission_allowed'] == 24 and public['worker_single_seed_reason_differences'] == 14
    assert public['hard_negative_checks'] == 131 and public['hard_negative_hits'] == 0
    evidence_paths = list(dict.fromkeys(list(inventory) + ['delivery/FILES-SHA256.json', 'performance-window.json', 'HANDOFF.md', 'TASK-STATE.json', 'WINDOW-REQUEST.md', 'run_probe.py']))
    EVIDENCE.mkdir(exist_ok=True)
    source_hashes = {}
    for n in evidence_paths:
        p = SOURCE / n
        target = EVIDENCE / n
        target.parent.mkdir(parents=True, exist_ok=True)
        # Status documents may be updated after the run. Keep their first-read
        # historical snapshots; immutable run receipts are still checked live.
        if n in ('HANDOFF.md', 'TASK-STATE.json', 'delivery/FILES-SHA256.json') and target.exists():
            source_hashes[n] = sha(target)
            continue
        expected = sha(p)
        if target.exists():
            assert sha(target) == expected, n
        else:
            shutil.copyfile(p, target)
        assert sha(p) == sha(target) == expected, n
        source_hashes[n] = expected
    result = {'status': 'VERIFIED_PUBLIC_DEVELOPMENT_PROBE_ONLY', 'source_thread_id': '01a1d356-90d7-7372-b6f4-9f0db82ef61d', 'source_run': 'answer/followup/runs/20261113-174915', 'baseline_sha256': receipt['baseline']['sha256'], 'unchanged_production_files': 829, 'test_sha256': receipt['source_sha256'][test], 'go_exit': 0, 'observations': dict(counts), 'admitted_seed': 24, 'seed_denominator': 32, 'actual_interface_Put_complete_readback_index_and_separate_exact_hits': 24, 'worker_L3_requests': 128, 'injected_control_requests': 128, 'L3_hits_each': 20, 'hit_boolean_differences': 0, 'final_reason_differences': 14, 'hard_negative_checks': 131, 'hard_negative_hits': 0, 'constant_rectangle_same_text_and_paraphrase': {'n': 8, 'hits': 8}, 'constant_unknown_prefix_or_output_relation': {'n': 16, 'hits': 0, 'task_relation_unknown': 16}, 'constant_L2_English_paraphrase': {'n': 4, 'hits': 0, 'question_fact_mismatch_code': 2}, 'hash32_query_low_score': 4, 'source_status_docs': {'HANDOFF_sha256': source_hashes['HANDOFF.md'], 'TASK_STATE_sha256': source_hashes['TASK-STATE.json'], 'note': 'Observed source status docs retain earlier NOT_RUN/blocked wording. Verified RESULT and raw run evidence, not these stale status descriptions, support measured facts.'}, 'original_method_sha256': sha(ROOT / 'public/SOURCE-GATE-METHOD.md'), 'snapshot_files': source_hashes, 'limitations': ['Only public independent development fixtures; not private missing_slot attribution', 'Actual RunSemantic worker with in-memory semanticStore interface, not Qdrant durability', 'constant3/hash32/fixed-logit model fixtures, not real BGE recall', 'Aggregate false-hit checks are not blind generalization or all-language safety proof', 'No current v11/vNext product validation or D/G performance', 'Does not revise source-gate-02c unknown enqueue/Put/ready observations'], 'blind_private_comparison': 'NOT_PERFORMED', 'new_candidate_or_model_execution_by_verifier': 0}
    out = ROOT / 'public/SOURCE-GATE-METHOD-DEVELOPMENT-PROBE.json'
    payload = json.dumps(result, ensure_ascii=True, indent=2) + '\n'
    if out.exists():
        assert read(out) == result
    else:
        out.write_text(payload, encoding='utf-8')
    print(json.dumps({k: result[k] for k in ['status', 'admitted_seed', 'seed_denominator', 'actual_interface_Put_complete_readback_index_and_separate_exact_hits', 'worker_L3_requests', 'injected_control_requests', 'hit_boolean_differences', 'final_reason_differences', 'hard_negative_checks', 'hard_negative_hits', 'blind_private_comparison']}))

if __name__ == '__main__':
    main()
