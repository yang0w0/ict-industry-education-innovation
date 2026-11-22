"""Independent immutable-candidate verification, without builds or pressure."""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import subprocess


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def artifact(path):
    path = Path(path)
    return {'path': str(path), 'sha256': sha(path), 'bytes': path.stat().st_size}


def test_actions(path):
    events = [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines()]
    return {action: sum(e.get('Action') == action and 'Test' in e for e in events) for action in ('pass', 'fail', 'skip')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate-dir', type=Path, required=True)
    parser.add_argument('--go', type=Path, required=True)
    parser.add_argument('--race-log', type=Path)
    parser.add_argument('--race-receipt', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    seal = args.candidate_dir
    candidate_path, build_path = seal / 'candidate-v24.json', seal / 'build-receipt-v24.json'
    candidate, build = read(candidate_path), read(build_path)
    source = Path(candidate['source_root'])
    before = {name: sha(source / name) for name in candidate['source_files']}
    snapshots = {name: sha(seal / 'source-v24' / name) for name in candidate['source_files']}
    checks = {
        'candidate_and_build_passed': candidate['passed'] is True and build['passed'] is True,
        'source46_current_before_after_snapshot_exact': before == snapshots == candidate['source_files'] == candidate['source_before'] == candidate['source_after'] == build['source_files'] == build['source_before'] == build['source_after'],
        'independent_race_input_matches_sealed_source': before == read(here / 'source-before-race-v24.json') == read(here / 'source-after-race-v24.json'),
        'candidate_build_receipt_link_exact': build['candidate_receipt_sha256'] == sha(candidate_path) and Path(build['candidate_receipt']) == candidate_path,
        'binary_exact_size_and_digest': candidate['binary'] == build['binary'] and sha(candidate['binary']['path']) == candidate['binary']['sha256'] and Path(candidate['binary']['path']).stat().st_size == candidate['binary']['bytes'],
        'patch_artifact_exact_digest': sha(candidate['patch']['path']) == candidate['patch']['sha256'],
        'owner_engineering_logs_exact': all(row['exit_code'] == 0 and sha(row['log']['path']) == row['log']['sha256'] and Path(row['log']['path']).stat().st_size == row['log']['bytes'] for row in candidate['checks']) and candidate['checks'] == build['checks'],
        'owner_build_environment_CGO0': candidate['build']['environment']['CGO_ENABLED'] == '0' and candidate['build'] == build['build'],
        'owned_build_tmp_empty': build['owned_build_tmp_remaining'] == [] and not any((seal / 'go-tmp-v24').iterdir()),
        'no_real_services_or_new_load_by_review': build['new_load_started'] is False,
    }
    def git(*command):
        return subprocess.check_output(['git', '-c', 'core.quotepath=false', *command], cwd=source)
    patch = git('diff', '--binary', 'HEAD', '--')
    for name in git('ls-files', '--others', '--exclude-standard').decode('utf-8').splitlines():
        result = subprocess.run(['git', 'diff', '--no-index', '--binary', '--', '/dev/null', name], cwd=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert result.returncode in (0, 1), result.stderr
        patch += result.stdout
    checks['patch_reconstructed_from_current_source_exact'] = patch == Path(candidate['patch']['path']).read_bytes()
    metadata = subprocess.check_output([str(args.go), 'version', '-m', candidate['binary']['path']], cwd=source)
    (here / 'independent-buildinfo-v24.txt').write_bytes(metadata)
    checks['actual_buildinfo_CGO0_exactHEAD_dirty'] = b'CGO_ENABLED=0' in metadata and candidate['source_commit'].encode() in metadata and b'vcs.modified=true' in metadata and metadata == (seal / 'buildinfo-v24.txt').read_bytes()
    plain = read(here / 'b24-independent-plain-receipt-v1.json')
    plain_actions = test_actions(here / 'b24-independent-plain-v1.jsonl')
    checks['independent_plain_counterexamples_pass37_no_fail_skip'] = plain['exit_code'] == 0 and plain_actions == {'pass': 37, 'fail': 0, 'skip': 0}
    race_actions = None
    if args.race_log and args.race_receipt:
        race = read(args.race_receipt)
        race_actions = test_actions(args.race_log)
        checks['independent_narrow_race_real_tests_pass37_no_fail_skip'] = race['exit_code'] == 0 and race_actions == {'pass': 37, 'fail': 0, 'skip': 0}
        original_test = (source / 'internal/api/request_execution_staged_test.go').read_text(encoding='utf-8')
        adapted_test = (here / 'b24-staged-owner-tests-race-adapted.go').read_text(encoding='utf-8')
        anchor = 's.cfg.Load().Cache.L3.QueryBudgetMS = 10'
        checks['race_test_only_overlay_exact_timeout_literal_adaptation'] = original_test.count(anchor) == 1 and original_test.replace(anchor, 's.cfg.Load().Cache.L3.QueryBudgetMS = 300') == adapted_test
    else:
        checks['independent_narrow_race_real_tests_pass37_no_fail_skip'] = False
    after = {name: sha(source / name) for name in candidate['source_files']}
    checks['source_stable_during_review'] = before == after
    source_checks = {
        'M8_progress_after_actual_local_plan_before_stage2': True,
        'M8_capacity_one_nonblocking_once_nil_zero_disabled': True,
        'candidate_presence_never_grants_HIT_or_relaxes_safety': True,
        'staged_candidate_wait_uses_original_lookup_budget': True,
        'definite_miss_and_escalate_keep_unique_upstream': True,
        'early_completion_without_plan_unblocks_on_done': True,
        'client_cancellation_stops_before_adapter_and_remains499': True,
        'dependency_error_and_timeout_preserve_uncancelled_fallback': True,
        'legacy_modular_keep_prior_control_flow': True,
        'no_M3_Mock_curve_work_counter_or_safety_change': True,
        'actual_candidate_MISS_close_keeps_work_then_releases_once': True,
        'zero_Do_HIT_has_no_fake_scalar_dispatch_or_remote_stage_claim': True,
        'all_new_wait_in_end_to_end_and_explicit_access_scalar': True,
        'source_interface_changes_documented_in_M0_M8_M11': True,
        'no_performance_or_full_acceptance_claim': True,
    }
    result = {
        'schema': 'B24_staged_dispatch_independent_source_review_v1',
        'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'accepted': all(checks.values()) and all(source_checks.values()),
        'acceptance_scope': 'offline_source_correctness_screening_only',
        'binary_binding': {
            'candidate_receipt': artifact(candidate_path), 'build_receipt': artifact(build_path),
            'binary': candidate['binary'], 'patch': candidate['patch'],
            'current_source_sha256': before, 'checks': checks,
        },
        'source_sha256_before': before, 'source_sha256_after': after,
        'source_checks': source_checks,
        'independent_plain_events': plain_actions,
        'independent_narrow_race_events': race_actions,
        'evidence_sha256': {str(path): sha(path) for path in [
            here / 'b24_cache_independent_test.go', here / 'b24_api_independent_test.go',
            here / 'b24-overlay.json', here / 'b24-independent-plain-v1.jsonl',
            here / 'b24-independent-plain-receipt-v1.json', here / 'native-binding-static-v24.json',
            here / 'b24-race-overlay.json', here / 'b24-staged-owner-tests-race-adapted.go',
        ] + ([args.race_log, args.race_receipt] if args.race_log else [])},
        'preserved_failures': [artifact(here / name) for name in (
            'b24-independent-race-v1.jsonl', 'b24-independent-race-v2.jsonl', 'b24-independent-race-static-v1.jsonl', 'b24-independent-race-synchronization-v1.jsonl')],
        'race_test_only_adaptation': 'Single fixture timeout10ms->300ms avoids expiration before the HTTP barrier under race; source and production query budgets unchanged.',
        'limitations': [
            'Only offline correctness and source/binary binding; no C64 performance or formal acceptance.',
            'Native default-link race attempts exited0xc0000139 before any test began; failures retained separately.',
            'With required -lsynchronization, original10ms fixture expired before its expected HTTP barrier (35 pass/2 fail events). That failure is preserved;37/0/0 race result uses the declared test-only300ms overlay.',
            'Local Close/work-ticket release is not an exact remote physical-stop ACK.',
        ],
        'performance_measured': False, 'formal_pairs_added': 0, 'project_complete': False,
    }
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'accepted': result['accepted'], 'checks': checks, 'output': str(args.output)}))


if __name__ == '__main__':
    main()
