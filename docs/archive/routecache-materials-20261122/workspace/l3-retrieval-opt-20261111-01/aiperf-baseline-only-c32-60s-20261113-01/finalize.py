"""Correct routing log-field validation using the existing completed measurement."""
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil

RUN = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    archive = RUN / 'before-validation-correction'
    archive.mkdir()
    for name in ('summary.json', 'execution.json', 'REPORT.md'):
        shutil.copyfile(RUN / name, archive / name)
    raw_paths = sorted((RUN / 'baseline').rglob('*'))
    preserved = {str(path.relative_to(RUN)): sha(path) for path in raw_paths if path.is_file()}
    with (RUN / 'baseline/instance/gateway.log').open(encoding='utf-8-sig') as stream:
        rows = [json.loads(line) for line in stream if line.startswith('{')]
    requests = [row for row in rows if row.get('msg') == 'request']
    started = [row for row in rows if row.get('msg') == 'gateway_started']
    summary = read(RUN / 'summary.json')
    checks = summary['checks']
    checks['effective_routing_round_robin'] = (
        len(started) == 1 and started[0].get('strategy') == 'round_robin'
        and len(requests) == summary['requests']
        and all(row.get('route_reason') == 'weighted_round_robin' for row in requests)
    )
    checks['every_request_cache_disabled'] = all(row.get('cache_status') == 'DISABLED' for row in requests)
    protocol = read(RUN / 'PROTOCOL.json')
    checks['frozen_inputs_unchanged'] = all(sha(Path(path)) == digest for path, digest in protocol['input_identities'].items())
    checks['original_runner_preserved'] = sha(RUN / 'run.py') == protocol['runner_sha256']
    summary['effective_route_counts'] = dict(Counter(row.get('route_reason') for row in requests))
    checks['measurement_artifacts_unchanged_during_validation_correction'] = all(sha(RUN / path) == digest for path, digest in preserved.items())
    summary['all_checks_pass'] = all(checks.values())
    summary['validation_correction'] = dict(
        reason='The baseline logs route_reason=weighted_round_robin per request and strategy=round_robin at startup; route_strategy is absent on this path.',
        remeasured=False, original_check_preserved=str(archive),
        corrected_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
    )
    save(RUN / 'summary.json', summary)
    receipt = dict(
        all_checks_pass=summary['all_checks_pass'], checks=checks,
        original_measurement_hashes=preserved, finalize_sha256=sha(Path(__file__)),
        remeasured=False,
    )
    save(RUN / 'validation-correction.json', receipt)
    report = (RUN / 'REPORT.md').read_text(encoding='utf-8')
    report = report.replace('Checks FAIL.', 'Checks PASS.' if summary['all_checks_pass'] else 'Checks FAIL.')
    report += '\nValidation corrected the routing log field from absent route_strategy to startup strategy and per-request route_reason. Original checks are preserved in before-validation-correction. No requests were repeated and raw measurements are unchanged.\n'
    (RUN / 'REPORT.md').write_text(report, encoding='utf-8')
    execution = read(RUN / 'execution.json')
    execution.update(state='PASS' if summary['all_checks_pass'] else 'FAIL', all_checks_pass=summary['all_checks_pass'])
    execution.pop('traceback', None)
    execution['validation_correction'] = 'validation-correction.json'
    save(RUN / 'execution.json', execution)
    print(json.dumps(dict(all_checks_pass=summary['all_checks_pass'], checks=checks, native=summary['native']), ensure_ascii=False))
    if not summary['all_checks_pass']:
        raise RuntimeError('Post-measurement verification failed')


if __name__ == '__main__':
    main()
