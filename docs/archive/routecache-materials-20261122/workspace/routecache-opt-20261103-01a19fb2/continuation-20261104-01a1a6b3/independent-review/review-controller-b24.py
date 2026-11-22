"""Source readiness only: never calls preflight, services, or native load."""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import runpy
import sys


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert sys.flags.utf8_mode
    base = args.base
    seal = base / 'continuation-20261104-01a1a6b3/candidate-b24'
    wrapper = seal / 'native_do_binding_v24_attempt2.py'
    namespace = runpy.run_path(str(wrapper), run_name='_independent_readiness_only')
    module = namespace['module']
    ledger_before = sha(base / 'load-ledger.jsonl')
    protocol, graph = module.c.verify_frozen(64, module.ROOT)
    plan_path = seal / 'native-do-plan-v24-attempt2.json'
    protocol_path = module.ROOT / 'protocol-c064-route-b-staged-do-v24-attempt2.json'
    plan = read(plan_path)
    candidate, correctness = read(seal / 'candidate-v24.json'), read(seal / 'independent-review-v24.json')
    old = read(base / 't-01a1a60b/b3/protocol-c064-route-b-modular-do-v23-v1.json')
    def source_maps_valid(mapping):
        return all(sha(Path(name) if Path(name).is_absolute() else base / name) == digest for name, digest in mapping.items())
    expected_root = base / 't-01a1a6b3/b2'
    stable = plan['stable_prearm_headroom']
    binding = plan['candidate_binding']
    checks = {
        'actual_frozen_verify_called_without_live_preflight': protocol['scope'] == module.SCOPE,
        'utf8_guard_present_and_runtime_enabled': sys.flags.utf8_mode == 1 and 'if not sys.flags.utf8_mode:' in wrapper.read_text(encoding='utf-8'),
        'correct_real_b2_paths_no_encoding_alias': module.ROOT.resolve() == module.c.ROOT.resolve() == Path(plan['root']).resolve() == expected_root.resolve() and all(Path(protocol[name]).is_file() for name in ('input_file', 'labels_file')) and Path(protocol['native_cli'][0]).is_file(),
        'fresh_D_O_C64_w8_RP4_native60_only': plan['tier'] == protocol['tier'] == {'C': 64, 'workers': 8, 'record_processors': 4, 'cap': 6000, 'duration': 60, 'grace': 120} and plan['new_native_arms'] == protocol['new_native_arms'] == ['direct', 'gateway'] and plan['expected_windows'] == protocol['expected_windows'] == 2,
        'new_candidate24_and_exact_correctness_binding': protocol['candidate']['revision'] == 24 and correctness['accepted'] is True and binding['candidate_sha256'] == sha(seal / 'candidate-v24.json') and binding['build_receipt_sha256'] == sha(seal / 'build-receipt-v24.json') and binding['independent_review_sha256'] == sha(seal / 'independent-review-v24.json') and binding['binary_sha256'] == candidate['binary']['sha256'] == sha(candidate['binary']['path']),
        'direct_legacy_gateway_staged_no_overlap_or_grace': plan['execution_core_by_role'] == {'direct': None, 'gateway': 'staged'} and plan['overlap_upstream_by_role'] == {'direct': None, 'gateway': False},
        'original_resource_limits_targets_retained': protocol['limits'] == old['limits'] and protocol['targets'] == old['targets'],
        'original_workload_and_labels_hashes_identical': protocol['input_sha256'] == protocol['workload_sha256'] == old['input_sha256'] == sha(protocol['input_file']) and protocol['labels_sha256'] == old['labels_sha256'] == sha(protocol['labels_file']),
        'four_fair_primes_and_no_direct_window_splice': protocol['prime_requests_each'] == old['prime_requests_each'] == 4 and protocol['C1_direct_recovery_binding'] is None,
        'same_native_cli_except_intended_paths': [x for x in protocol['native_cli'] if not x.startswith('E:')] == [x for x in old['native_cli'] if not x.startswith('E:')],
        'all_plan_protocol_scripts_and_native_sources_bound': source_maps_valid(plan['script_sha256']) and source_maps_valid(protocol['script_sha256']) and source_maps_valid(protocol['native_export_source_sha256']),
        'cost_verifier_and_frozen_mock_contract_unchanged': all(protocol['script_sha256'][name] == old['script_sha256'][name] for name in old['script_sha256'] if 'cost' in name or name.endswith(('overlap_do_verifier_v1.py', 'overlap_oo_verifier_v2.py'))) and sha(plan['Mock_cost_contract']['path']) == plan['Mock_cost_contract']['sha256'],
        'original_charge_hold_and_current_floor': plan['arm_charge_seconds'] == protocol['arm_charge_seconds'] == 250 and plan['pair_charge_seconds'] == 500 and plan['protected_hold_seconds'] == protocol['formal_hold_seconds'] == 14640 and plan['inherited_charge_floor_seconds'] == 40762,
        'exact_sixteen_GiB_seven_samples_30sec_precharge_policy': stable['minimum_available_bytes'] == 16 * 1024**3 and stable['duration_seconds'] == 30 and stable['sample_interval_seconds'] == 5 and stable['samples_required'] == 7 and stable['before_each_arm_precharge_and_start'] is True and stable['final_16GiB_recheck_after_original_preflight'] is True,
        'native_twelve_GiB_prestart_gate_retained': stable['native_start_minimum_available_bytes_unchanged'] == plan['native_start_headroom_bytes'] == protocol['native_start_headroom_bytes'] == 12 * 1024**3,
        'actual_preflight_uses_unchanged_stable_guard': module.c.preflight.__globals__['STABLE'] == stable and module.c.preflight.__globals__['_preflight'] is not module.c.preflight,
        'same_fresh_full_pair_storage_prediction': plan['arm_prediction_bytes'] == protocol['arm_prediction_bytes'] == 450 * 1024**2 and plan['pair_prediction_bytes'] == protocol['new_native_prediction_bytes'] == 900 * 1024**2,
        'formal_performance_no_claim_or_slot_admission': plan['formal_pairs_added'] == protocol['formal_pairs_added'] == 0 and plan['performance_valid'] is False and protocol['formal_acceptance'] is False and protocol['score_eligible'] is False and candidate['slot_admitted'] is False,
        'ledger_unchanged_by_readiness_review': sha(base / 'load-ledger.jsonl') == ledger_before,
    }
    result = {
        'schema': 'B24_attempt2_native_wrapper_independent_readiness_v1',
        'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'accepted': all(checks.values()),
        'scope': 'Source/correctness/identity readiness only. Root must separately obtain fresh inventory, budget, deadlines, stable RAM and per-arm admission after all development/archive work is idle.',
        'root': str(expected_root), 'scope_name': module.SCOPE,
        'plan_sha256': sha(plan_path), 'protocol_sha256': sha(protocol_path),
        'controller_sha256': sha(wrapper), 'wrapper_sha256': sha(wrapper),
        'candidate_binding': binding, 'checks': checks,
        'stable_prearm_headroom': stable,
        'reuse_basis': 'Pinned original cost/protocol/source gates and exact original stable-memory functions; new UTF8 guard rejects before inherited setup when absent. Correctly encoded fresh b2 plan/protocol independently verified; rejected b1 remains unchanged.',
        'original_limits': protocol['limits'],
        'coverage_and_cost_interpretation': plan['cost_scope'],
        'Minecraft_always_protected': True,
        'ledger_sha256_at_review': ledger_before, 'ledger_changed': False,
        'real_RAM_sampling_live_preflight_services_or_native_started_by_reviewer': False,
        'real_resource_admission': False,
        'performance_valid': False, 'formal_pairs_added': 0, 'project_complete': False,
        'limitations': ['No live resource gate passed by this review.', 'No performance result, remote physical lifetime, official600s or PPU claim.', 'Original CP936 b1 path-generation failure is retained with no load charge.'],
    }
    if not result['accepted']:
        print(json.dumps({'failed': [k for k, v in checks.items() if not v]}))
        raise RuntimeError('Controller readiness failed')
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=True, indent=2)
        stream.write('\n')
    print(json.dumps({'accepted': True, 'checks': len(checks), 'output': str(args.output)}))


if __name__ == '__main__':
    main()
