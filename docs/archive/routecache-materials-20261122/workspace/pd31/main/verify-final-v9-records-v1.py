"""Final bounded identity/record checks; no build, service or workload."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import time
import traceback

BASE = Path(__file__).resolve().parents[1]
REPO = BASE.parent / 'ict-industry-education-innovation-develop'
OUT = BASE / 'main/final-records-check-v1.json'
assert not OUT.exists(), 'exclusive final receipt already exists'
result = {'schema': 'pd31_final_records_check_v1', 'started_unix_ns': time.time_ns(),
          'passed': False, 'builds': 0, 'tests': 0, 'business_requests': 0,
          'HTTP_requests': 0, 'services_started': 0, 'checks': {}, 'commands': []}


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def ref(path):
    p = Path(path)
    return {'path': str(p), 'bytes': p.stat().st_size, 'sha256': sha(p)}


def exact(entry):
    p = Path(entry['path'])
    assert p.is_file() and sha(p) == entry['sha256'], str(p)
    if 'bytes' in entry:
        assert p.stat().st_size == entry['bytes'], str(p)


def command(label, argv):
    log = BASE / 'main' / f'final-records-v1-{label}.log'
    with log.open('xb') as f:
        p = subprocess.run(argv, cwd=REPO, stdout=f, stderr=subprocess.STDOUT,
                           timeout=65, check=False)
    result['commands'].append({'label': label, 'argv': list(map(str, argv)),
                               'exit_code': p.returncode, 'log': ref(log)})
    assert p.returncode == 0, f'{label}: exit{p.returncode}'


try:
    rp = BASE / 'main/final-series-v9-result-format-v1.json'
    cp = BASE / 'c/v9-final-independent-review-v1.json'
    assert sha(rp) == '21623a4c34f9f67559366da093a55b96a377eda06d607c2c3c84ffff098df011'
    assert sha(cp) == '74d62d365a4c246d8bc4d228b6a688c442ef99dfba1ef37b949a7c554d7bf403'
    main, review = read(rp), read(cp)
    for d in (main, review):
        assert d['valid_protocol_rounds'] == d['target_qualified_rounds'] == 3
        assert d['all_six_independently_closed'] is True
        assert d['objective_achieved'] is True
    assert review['status'] == 'passed'
    assert len(main['faces']) == len(review['faces']) == 6
    for item in review['evidence']:
        assert item['bytes'] <= 2 * 1024 * 1024, 'unexpected large evidence read'
        exact(item)
    result['checks']['final_and_C_evidence_identities'] = len(review['evidence'])
    for face, m in main['faces'].items():
        c = review['faces'][face]
        assert m['run_id'] == c['run_id']
        assert m['evidence_valid'] and m['formal_requests'] == 14400 and m['NEW_generation_n'] == 7200
        assert c['runtime_valid'] and c['original_C_independent_passed'] and c['final_binding_passed']
        assert c['formal_seconds'] == 600 and c['formal_NEW'] == 7200
        assert m['independent_binding']['source_before_equals_after'] is True
        exact({'path': m['runtime_receipt'], 'sha256': m['runtime_sha256']})
        exact({'path': m['independent_summary'], 'sha256': m['independent_sha256']})
        r = read(m['runtime_receipt'])
        assert r['actual_business_requests'] == r['planned'] == 14468
        assert r['runtime_valid'] and r['unforced'] and r['all_original_instances_exited']
        assert r['source_hashes_stable'] and r['asset_hashes_stable'] and r['first_failure'] is None
        if face.startswith('O'):
            p = m['extra_policy']
            assert p['passed'] and p['queue_path_covered'] and p['positive_wait_covered']
            exact(p['guarded']); exact(p['queue'])
    den = review['full_denominator']
    assert den['all_planned_and_actual'] == 86808
    assert den['business_failures'] == den['undispatched'] == 0
    assert sum(f['actual_Mock_completed'] for f in main['faces'].values()) == 73184
    ratios = []
    for n, pair in enumerate(main['rounds'], 1):
        d, o = main['faces'][f'D{n}'], main['faces'][f'O{n}']
        ttft = 1 - o['first_content_P99_ms'] / d['first_content_P99_ms']
        new = 1 - o['NEW_generation_window_P99_ms_per_workunit'] / d['NEW_generation_window_P99_ms_per_workunit']
        assert math.isclose(ttft, pair['TTFT_P99_reduction'], abs_tol=1e-14)
        assert math.isclose(new, pair['NEW_window_P99_reduction'], abs_tol=1e-14)
        assert ttft >= .5 and new >= .3 and pair['target_qualified']
        ratios.append({'round': n, 'TTFT_reduction': ttft, 'NEW_reduction': new})
    result['checks']['three_qualified_ratios'] = ratios

    manifest = read(BASE / 'c/formal-direct-plans-series-v9/manifest.json')
    assert len(manifest['source_hashes']) == 408
    for path, digest in manifest['source_hashes'].items():
        assert sha(path) == digest, path
    identity = read(BASE / 'main/gateway-admission-identity.json')
    assert len(identity['go_sources_sha256']) == 353
    for rel, digest in identity['go_sources_sha256'].items():
        assert manifest['source_hashes'][str(REPO / rel)] == digest, rel
    exact(identity)
    assert identity['sha256'] == '9745cbcd9322f8d76f15f0fbdb6602a5adad172ca7168a488f6349fadc30d95f'
    result['checks']['current_frozen_sources'] = 408
    result['checks']['tested_Go_sources_and_original_binary'] = 353
    for item in [review['base_series'], review['validation_correction'],
                 review['plan_serialization_supplement'], manifest['base_formal_protocol'],
                 manifest['data_manifest'], manifest['candidate_overlay']]:
        exact(item)

    ledger = read(BASE / 'main/day-ledger.json')
    batch = [b for b in ledger['batches'] if b.get('series_id') == 'v9']
    assert len(batch) == 6 and sum(b['actual'] for b in batch) == 86808
    assert sum(b['undispatched'] for b in batch) == 0
    assert sum(b['observed_Mock_backend_requests'] for b in batch) == 73184
    assert ledger['backend_count_missing_batches'] == []
    assert not ledger['ordinary_entry_enabled']
    master = read(BASE / 'protocol.json')
    assert not master['ordinary_performance_entry_enabled']
    assert master['current_service_window']['number'] == 206
    assert master['current_service_window']['status'] == 'authorized'
    result['checks']['live_ledger_full_denominator_and_ordinary_entry_disabled'] = True

    report = REPO / 'docs/experiments/mock-performance-20261031-pd31.md'
    text = report.read_text(encoding='utf-8')
    for literal in ['v9三轮正式完成', '66.757672%', '66.928921%', '66.134115%',
                    '55.454874%', '55.207445%', '55.126795%', '86808', '73184',
                    'D1未重放', '1001/1004/997', '未运行GitHub CI', '删除偏差']:
        assert literal in text, literal
    result['report'] = ref(report)
    hygiene = BASE.parent / 'hygiene31/landing-20261101T003352-34f92d08'
    h = read(hygiene / 'completion.json')
    assert h['no_commit_push'] and h['no_further_hygiene_optimization']
    assert len(h['changed_files']) == 10 and len(h['remaining_matches']) == 3
    result['hygiene_completion'] = ref(hygiene / 'completion.json')
    result['hygiene_completion_note'] = 'Historical receipt retained; no new hygiene scan or optimization.'

    ps = "$p = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(go|gateway.*|mock.*|loadgen.*|qdrant|llama-server|.*test)(\\.exe)?$' -or ($_.Name -match '^python(w)?(\\.exe)?$' -and $_.CommandLine -match 'perf_day_native|perf_day\\.py|run-frozen-series|run-v9-format-resume') } | Select-Object ProcessId,ParentProcessId,Name,CommandLine); ConvertTo-Json -InputObject $p -Compress"
    observed = subprocess.check_output(['powershell', '-NoProfile', '-Command', ps],
                                       text=True, encoding='utf-8', timeout=20)
    processes = json.loads(observed)
    result['checks']['remaining_native_or_dispatch_processes'] = processes
    assert processes == [], 'native/workload process still present'
    command('structure', [str(BASE / 'bin/structurecheck-preserved.exe'), '-root', str(REPO)])
    command('diff', ['git', 'diff', '--check'])
    result['structure_binary'] = ref(BASE / 'bin/structurecheck-preserved.exe')
    result['final_main_result'] = ref(rp)
    result['final_independent_review'] = ref(cp)
    result['passed'] = True
except BaseException as exc:
    result['error'] = repr(exc)
    result['traceback'] = traceback.format_exc()
finally:
    result['closed_unix_ns'] = time.time_ns()
    with OUT.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
print(json.dumps({'passed': result['passed'], 'receipt': str(OUT)}, ensure_ascii=False))
raise SystemExit(0 if result['passed'] else 1)
