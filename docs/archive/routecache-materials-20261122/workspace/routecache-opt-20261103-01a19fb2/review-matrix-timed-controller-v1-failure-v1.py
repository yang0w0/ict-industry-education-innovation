"""Independent frozen C1 exploratory-entry review; never preflights or dispatches."""
import hashlib
import io
import json
from pathlib import Path
import time
import unittest

import matrix_timed_controller_v1 as c
import matrix_timed_verify_v1 as v
import test_matrix_c1_controller_integration_independent_v1 as fixtures

BASE = Path(__file__).resolve().parent
PLAN_SHA = 'e635750d0e2ebf100621f5c1c862c6c017bdc0a1138f3acee175a770e4385adc'
PROTOCOL_SHA = '64050c4a84efef13ce98fd32b6a895f5762e354081c27b8cbbb6ad632dd8592e'
EXPECTED = {
 'matrix_timed_controller_v1.py':'690f9ef6a1096c8d6946bfaefc52747f45f1c155adaa00b8fcf6ed1806ba2e74',
 'test_matrix_timed_controller_v1.py':'6dfbf694da22936347b2c98fbce8297fc60f990a17426dff391ed28ebacee1d6',
 'matrix_timed_verify_v1.py':'876d188c74be1ca8baba3f14cfb33e780344d17adfd120e84449388fe64c226e',
 'test_matrix_timed_verify_v1.py':'1bad3961001d31a556f6ec4afb640e5426b7625c87105c089aa863749663db6f',
}


def main():
    began = time.monotonic()
    protocol_path = c.ROOT / 'protocol-c001.json'
    ledger = (BASE/'load-ledger.jsonl').read_bytes()
    assert c.sha(c.PLAN) == PLAN_SHA and c.sha(protocol_path) == PROTOCOL_SHA
    assert all(c.sha(BASE/name) == h for name,h in EXPECTED.items())
    assert not (c.ROOT/'dispatch-c001.json').exists()
    plan = c.verify_plan()
    protocol, graph = c.verify_frozen()
    assert plan['tier'] == protocol['tier'] == {'C':1,'workers':1,'record_processors':4,'cap':600,'duration':60,'grace':120}
    assert plan['backend_capacity'] == protocol['capacity'] == 1024
    assert plan['arm_charge_seconds'] == protocol['arm_charge_seconds'] == 250
    assert plan['pair_charge_seconds'] == 500 and plan['outer_seconds'] == 240
    assert plan['protected_hold_seconds'] == protocol['formal_hold_seconds'] == 14640
    assert plan['arm_prediction_bytes'] == 450*1024**2
    assert sum(plan['prediction_breakdown_mib'].values()) == 450
    assert plan['prediction_breakdown_mib']['audit_reserve'] == 112
    assert plan['prediction_breakdown_mib']['finish_reserve'] == 64
    assert protocol['score_eligible'] is False and protocol['formal_acceptance'] is False
    old = c.read(BASE/'native-end-pilot-001/protocol.json')
    assert protocol['targets'] == old['targets'] and protocol['limits'] == old['limits']
    assert protocol['configuration_overlay'] == old['configuration_overlay']
    assert protocol['prime_requests_each'] == 4 and protocol['expected_windows'] == 2
    identity = graph.acquire.verify_identity(c.ROOT)
    assert identity['diagnostic_binary']['sha256'] == 'c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e'
    assert hashlib.sha256(c.runner_source().encode()).hexdigest() == plan['adapted_runner_sha256']
    assert hashlib.sha256(v.strict_source().encode()).hexdigest() == plan['adapted_strict_sha256']
    assert all(c.sha(Path(name)) == h for name,h in plan['native_source_sha256'].items())
    parsed = c.validate_cli(protocol['native_cli'])
    binding = c.data_binding(c.ROOT/'data/c001')
    data_review = c.read(BASE/'matrix-workload-v1-independent-review.json')
    assert data_review['accepted'] is True and data_review['prefixes']['600']['count'] == 600
    assert binding['files']['requests.jsonl'] == data_review['prefixes']['600']['requests_sha256']
    assert binding['files']['labels.jsonl'] == data_review['prefixes']['600']['labels_sha256']
    assert binding['cohorts'] == {'NEW':300,'REPEAT':300}
    transcript = io.StringIO()
    tests = unittest.defaultTestLoader.loadTestsFromModule(fixtures)
    result = unittest.TextTestRunner(stream=transcript,verbosity=2).run(tests)
    (BASE/'matrix-c1-independent-final-fixtures.log').write_text(transcript.getvalue(),encoding='utf-8')
    assert result.wasSuccessful() and result.testsRun == 6
    assert (BASE/'load-ledger.jsonl').read_bytes() == ledger
    assert all(c.sha(BASE/name) == h for name,h in EXPECTED.items())
    assert c.sha(c.PLAN) == PLAN_SHA and c.sha(protocol_path) == PROTOCOL_SHA
    assert not (c.ROOT/'dispatch-c001.json').exists()
    review = {
      'schema':'matrix_C1_timed_entry_independent_review_v1','accepted':True,
      'scope':'Only initial C1 native exploratory D/O60s entry; no performance/official/formal acceptance or live admission',
      'protocol_sha256':PROTOCOL_SHA,'plan_sha256':PLAN_SHA,'source_test_sha256':EXPECTED,
      'review_script_sha256':c.sha(Path(__file__)),
      'independent_fixture_sha256':c.sha(BASE/'test_matrix_c1_controller_integration_independent_v1.py'),
      'independent_fixture_log_sha256':c.sha(BASE/'matrix-c1-independent-final-fixtures.log'),
      'independent_tests':{'passed':6,'failed':0,'scope':'Actual execute with isolated fake control plane; true installed native stats/NOTICE formatters. No Popen/services/financial ledger/preflight.'},
      'reused_owner_checks':plan['validation'],'native_source_hashes_verified':len(plan['native_source_sha256']),
      'task_source_hashes_verified':len(plan['script_sha256']),'native_cli_offline_resolution':parsed,
      'data_binding':binding,'dataset_review_sha256':c.sha(BASE/'matrix-workload-v1-independent-review.json'),
      'protected_old_targets_limits_overlay_unchanged':True,
      'candidate_runtime_binary_sha256':identity['diagnostic_binary']['sha256'],
      'control_gates_reviewed':[
        'Root C1 only; original dispatcher serial lock; one consumed marker; nativeC1/workers1/RP4/60/grace120/cap600; same fixed1024 backend/Gateway settings, Mock curve and L3 pools.',
        'D/O separate fresh stacks and four same primes; per-arm precharge250 before startup; failures keep charge and original/partial state; no resource or integrity failure proceeds to next arm.',
        'Full native sent credits independently establish denominator; all completed/error/cancel counts reconcile; cap reached invalid; exact ordinal/session/master/clientUUID/raw/trace/status/SSE/usage/header/access/provenance checks retain all actual records and unused master suffix.',
        'Timed mother pool exact50/50; actual D/O populations/odd tails retained without rebalancing. Successful-count reconstruction alone cannot certify denominator. Initial matrix performance failures do not stop valid subsequent arms.',
        'NOTICE native source-bound duration60 with only native stop conditions and complete-zero-error/cancel/cap checks; elapsed includes drain, not direct sent_end measurement. Observed read-marker concurrency0<peak<=C, not forced peak equality.',
        'Source/config/dependency-inclusive resources before and after validation; real registered native PID+ctime closure and observer resource membership, gate registry parsed SHA linkage, full UUID/start coverage plus raw processor/status service/session membership.',
        'Current observer caps adequate for C1cap600 even one PID; no average distribution assumption. Missing native error metric remains null while independent complete zero-error proofs are mandatory.',
        'Mock output work units and replay delivery stay distinct from model generation; TPOT arithmetic mean primary, native metrics retained; no claim of fullHTTPreturn, official10min evidence or formal repetition.'
      ],
      'limitations':['Real resource/timebox admission and all live native/data/process observations remain for root execution.',
                    'Only C1 entry is accepted here. Later matrix tiers require separately frozen commands/data/entry scope and fresh admission.',
                    'Raw HTTP-start arrival is distinct from registered native issued credits; full HTTP-context return/credit-reissue timing remains unmeasured.'],
      'ledger_sha256_unchanged':hashlib.sha256(ledger).hexdigest(),'preflight_service_pressure_or_charge_performed':False,
      'at_utc':c.utc(),'elapsed_seconds':time.monotonic()-began}
    c.write_new(c.ROOT/'controller-review-c001.json',review)
    print(json.dumps({'accepted':True,'review_sha256':c.sha(c.ROOT/'controller-review-c001.json'),
                      'plan_sha256':PLAN_SHA,'protocol_sha256':PROTOCOL_SHA,'independent_tests':6,
                      'elapsed_seconds':review['elapsed_seconds']}))


if __name__ == '__main__':
    main()
