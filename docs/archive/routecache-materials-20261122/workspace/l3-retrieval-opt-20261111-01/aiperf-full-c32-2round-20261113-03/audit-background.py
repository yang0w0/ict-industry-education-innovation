"""Supplement the primary independent audit with persisted writeback and shutdown evidence."""
from pathlib import Path
import datetime
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def main():
    final = RUN / 'independent-review.json'
    primary = RUN / 'independent-review-primary.json'
    assert not primary.exists(), 'Preserve the first independent review exactly once'
    shutil.copyfile(final, primary)
    review = read(primary)
    evidence, checks, hashes = {}, {}, {}
    for name, relative, clone in (('gateway_r1', 'r1/gateway', 'G1'), ('gateway_r2', 'r2/gateway', 'G2')):
        folder = RUN / relative
        before = read(folder / 'cache-before.json')['semantic_l3']
        after = read(folder / 'cache-after.json')['semantic_l3']
        bank_before, bank_after = (read(RUN / (clone + '-bank-' + when + '.json')) for when in ('before', 'after'))
        events = []
        for line in (folder / 'instance/gateway.log').open(encoding='utf-8-sig'):
            at = line.find('{')
            if at >= 0:
                row = json.loads(line[at:])
                if row.get('msg') in ('semantic_shutdown_drained', 'semantic_shutdown_failed'):
                    events.append(row)
        stores = after['stores'] - before['stores']
        delta_points = bank_after['points'] - bank_before['points']
        c = {
            'initial_profile_counters_cold': before['stores'] == before['dropped_profiles'] == before['failures'] == before['timeouts'] == 0,
            'real_store_counter_matches_new_persistent_points': stores > 0 and stores == delta_points,
            'aggregate_store_count_matches_visible_nonreuse_count': stores == review['arms'][name]['requests'] - review['arms'][name]['correct_cache_reuses'],
            'profile_drop_and_foreground_failure_timeout_zero': after['dropped_profiles'] == after['failures'] == after['timeouts'] == 0,
            'index_complete_and_entries_match_final_bank': after['stage1_index']['ready'] is True and after['stage1_index']['entries'] == bank_after['points'],
            'exactly_one_successful_semantic_drain_event': len(events) == 1 and events[0]['msg'] == 'semantic_shutdown_drained',
            'owned_worker_joined_without_forced_cancel': len(events) == 1 and events[0].get('worker_joined') is True and events[0].get('forced_cancel') is False and events[0].get('http_drained') is True and events[0].get('fanout_cleanup_after_http') is True,
            'queue_and_active_work_zero_at_request_and_join': len(events) == 1 and all(events[0].get(key) == 0 for key in ('queued_tasks_at_request', 'active_work_at_request', 'pending_semantic_tasks', 'active_work_after_join')),
            'original_8s_drain_budget_retained': len(events) == 1 and events[0].get('drain_budget_ms') == 8000 and 0 <= events[0].get('elapsed_ms', -1) <= 8000,
        }
        checks[name] = c
        evidence[name] = dict(stores_delta=stores, persistent_points_before=bank_before['points'], persistent_points_after=bank_after['points'], dropped_profiles=after['dropped_profiles'], foreground_failures=after['failures'], foreground_timeouts=after['timeouts'], shutdown_events=events, optional_vectorwarm={key: value for key, value in after.items() if key.startswith('vectorwarm_')})
        for path in (folder / 'cache-before.json', folder / 'cache-after.json', folder / 'instance/gateway.log', RUN / (clone + '-bank-before.json'), RUN / (clone + '-bank-after.json')):
            hashes[path.relative_to(RUN).as_posix()] = sha(path)
    review['checks']['background_profile_writeback_and_drain'] = {name + '/' + key: value for name, group in checks.items() for key, value in group.items()}
    review['background_profile_writeback_and_drain'] = evidence
    review['background_supplement_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    review['background_evidence_sha256'] = hashes
    review['primary_independent_review_sha256'] = sha(primary)
    review['supplement_script_sha256'] = sha(Path(__file__))
    review['all_checks_pass'] = review['all_checks_pass'] and all(all(group.values()) for group in checks.values())
    review['status'] = review['state'] = 'PASS' if review['all_checks_pass'] else 'FAIL'
    review['limitations'].append('Writeback is reconciled as aggregate successful Put counters versus persistent point-count growth and visible nonreuse counts; no per-profile request-to-point ledger is available because diagnostics were disabled. Optional vector snapshot warm attempts timed out and remained not-ready in both gateway arms; these failures are retained and are not foreground failures.')
    final.write_text(json.dumps(review, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps(dict(all_checks_pass=review['all_checks_pass'], background={name: dict(stores=row['stores_delta'], bank_points=row['persistent_points_after'], shutdown=row['shutdown_events'][0]['msg'], worker_joined=row['shutdown_events'][0]['worker_joined'], vectorwarm_result=row['optional_vectorwarm']['vectorwarm_result']) for name, row in evidence.items()})))

if __name__ == '__main__':
    main()
