"""Audit every native measured C64 Pick; earlier qualification does not transfer."""
import sys

sys.dont_write_bytecode = True
from round_runtime import HERE, LEDGER, hc
from audit_ewma import audit


def main():
    root = LEDGER.parent.parent / 'rc4030-perf/c64-r014'
    manifest = hc.read(root / 'manifest.json')
    folder = HERE / 'performance-ewma'
    folder.mkdir(exist_ok=False)
    windows = []
    for arm in manifest['arms']:
        run = root / 'runs' / arm['name']
        ids = {r['request_id'] for r in hc.read(run / 'requests-audited.json')}
        summary = audit(run / 'gateway.log', ids, .2 if arm['arm'] == 'A' else .4,
                        folder / (arm['name'] + '.jsonl'), arm['name'])
        c = summary['counts']
        assert summary['complete_unique_access_logs']
        assert c['actual_picks'] == c['dispatch_matches']
        assert c['candidates'] == c['arithmetic_match'] == c['participated'] == c['selection_flag_match']
        windows.append(summary)
    hc.write_new(HERE / 'performance-ewma-audit.json', dict(schema='c64-r014-performance-ewma-audit-v1',
        status='PASS_ALL_ACTUAL_CANDIDATE_ARITHMETIC_AND_DISPATCH', windows=windows,
        scope='Actual measured request-bound scoring inputs, not Explain, not earlier functional samples.',
        limits=['Native-fresh, missing and stale/fallback branches remain separate.',
                'Effective stale value is a decayed scoring input, not a fresh raw native sample.',
                'Observed first-visible TTFT is not pure prefill or exact future decode work.',
                'No cache selected-source certification or hardware utilization claim.'], task_complete=False))
    print('PASS_ALL8_ACTUAL_EWMA_SCORING_AND_DISPATCH_WINDOWS')


if __name__ == '__main__':
    main()
