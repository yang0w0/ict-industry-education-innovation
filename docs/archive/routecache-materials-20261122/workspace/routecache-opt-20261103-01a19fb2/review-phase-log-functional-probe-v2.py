"""Final independent source/real-graph review; offline only, no resource admission or load."""
from pathlib import Path
import json
import unittest
import phase_log_functional_probe_v2 as p
import test_phase_log_functional_probe_v2_independent as tests


def main():
    ledger=p.BASE/'load-ledger.jsonl'; ledger_before=p.sha(ledger)
    common=p.verify_common(); protocol, graph=p.verify_frozen(p.ROOT)
    assert p.sha(p.COMMON)=='67b66c6b58fd79d8160835a28dfa8b0df4eb07895506c798b83a21a68b677d47'
    assert p.sha(p.ROOT/'protocol.json')=='f5e68f632edc0368d26a29c5e1ddde6ddd563ed2e02c9fcc1d88d70a7d8bfad2'
    assert (common['arm_charge_seconds'],common['protected_hold_seconds'],common['inherited_charged_floor_seconds'])==(250,14640,34512)
    runtime=p.verify_runtime_graph(protocol,graph)
    cli=p.validate_cli(protocol['native_cli'])
    assert (cli['phase']['requests'],cli['phase']['concurrency'],cli['workers'],cli['record_processors'])==(8,2,2,4)
    assert '--benchmark-duration' not in protocol['native_cli']
    contents,prefix=p.prefix_bytes()
    for name,data in zip(('requests.jsonl','labels.jsonl'),contents):assert (p.ROOT/name).read_bytes()==data
    assert (prefix['NEW'],prefix['REPEAT'])==(4,4)
    assert protocol['capacity']==1024 and protocol['acquire_timeout_ms']==2 and protocol['four_primes_excluded'] is True
    assert protocol['score_eligible'] is False and protocol['formal_acceptance'] is False
    assert p.read(p.BASE/'phase-log-functional-001/checkpoint.json')['state']=='incomplete'
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(tests.RealAssetGraph)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    assert ledger_before==p.sha(ledger)
    receipt={
        'accepted':True,'scope':'offline_prequalification_of_exact_native8_C2_gateway_functional_probe002_only',
        'at_utc':p.utc(),'protocol_sha256':p.sha(p.ROOT/'protocol.json'),
        'common_source_plan_sha256':p.sha(p.COMMON),'source_sha256':p.sha(Path(p.__file__)),
        'review_script_sha256':p.sha(Path(__file__)),'test_sha256':p.sha(Path(tests.__file__)),
        'test_log':'phase-log-functional-002/controller-independent-tests-v1.log',
        'checks_passed':result.testsRun,'source_scripts_verified':len(common['script_sha256']),
        'native_source_bindings_verified':len(common['native_source_sha256']),
        'old_failure_bindings_verified':len(common['prior_failed_probe_v1_sha256']),
        'candidate_runtime':runtime,'real_cli_resolved':cli,'frozen_prefix':prefix,
        'critical_evidence':[
            'Actual independent graphs reproduce historical094c versus verifiedc692 isolation.',
            'bench/acquire/connection and actual NativeStack spawn/start references share verified native ASSETS.',
            'Real no-service MatrixStack constructor emits actual c692 asset-verification receipt.',
            'execute uses verify_frozen returned graph even when outer dispatch-guard graph is distinct.',
            'Runtime graph mismatch fails before constructor, charge or services; paired candidate shadow path/SHA/size and split native namespace fail.',
            'Actual verified Stack audit and preactivation binding precede one250s charge, service startup and oneGateway arm.',
            'Whole8 PID-closure/phase/SSE/marker/processor/source chain is AST-equivalent to independently reviewed v1 verify_closed.',
        ],
        'resource_prediction_bytes':450*1024**2,'charge_seconds':250,'protected_formal_hold_seconds':14640,
        'ledger_sha256_before_after':ledger_before,'ledger_changed':False,
        'actual_preflight_or_native_load_executed':False,'fixture_services_started':False,'fixtures_closed':True,
        'probe001_status':'Original incomplete0/1 and250s charge retained; previous fake control-flow review missed distinct graph use; no promotion or overwrite.',
        'real_probe_qualified':False,'performance_or_formal_qualified':False,
        'remaining':'Root must independently pass fresh450MiB/250s admission then validate actual count8 capture. Read-marker remains post-SSE-loop scope, not full HTTP return.',
        'prior_independent_fixture_error':'assets dict was initially read as list; rejected test snapshot/log preserved in BASE, corrected fixture only.',
    }
    p.write_new(p.ROOT/'controller-review.json',receipt)
    print(json.dumps({'accepted':True,'sha256':p.sha(p.ROOT/'controller-review.json'),'tests':result.testsRun}))


if __name__=='__main__':main()
