import datetime as dt
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'routecache-final-engineering-20261106'
RUN = HERE.parent / 'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


qualified = read(HERE / 'QUALIFIED.json')
comparison = read(RUN / 'comparison.json')
audit = read(RUN / 'independent-review.json')
assert qualified['all_checks_pass'] and comparison['all_checks_pass'] and audit['all_checks_pass']
assert audit['measurement_integrity_pass'] and comparison['state'] == audit['state'] == 'PASS'
assert all(read(HERE / name)['status'] == 'PASS' for name in ('cache-independent-review.json', 'api-independent-review.json'))
assert sha(Path(qualified['binary'])) == qualified['binary_sha256']
drift = []
for name, digest in qualified['source_sha256'].items():
    path = SOURCE / name
    actual = sha(path) if path.is_file() else None
    if actual != digest:
        drift.append({'path': name, 'tested_sha256': digest, 'current_sha256': actual,
                      'modified_utc': dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat() if path.exists() else None})
recoverable = {'config/config.example.yaml', 'docs/interfaces/config.md', 'internal/config/config.go'}
assert all(row['path'] in recoverable for row in drift), 'Additional concurrent source changes require a separate provenance review; never overwrite them.'
finished = dt.datetime.fromisoformat(read(RUN / 'execution.json')['finished_utc'])
assert all(dt.datetime.fromisoformat(row['modified_utc']) > finished for row in drift)
write(HERE / 'workspace-posttest-drift.json', {'observed_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
    'tested_run_finished_utc': finished.isoformat(), 'changes': drift,
    'workspace_modified_by_finalizer': False, 'current_workspace_revalidated': False,
    'scope': 'These configuration changes appeared after measurement. Results remain bound to the archived tested source and 49bb5caf binary.'})
archive = HERE / 'tested-source-49bb5caf.zip'
archive_manifest = HERE / 'tested-source-manifest.json'
recovered = {}
if not archive.exists():
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as package:
        for name, digest in qualified['source_sha256'].items():
            data = (SOURCE / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                assert name in recoverable
                commit = '2c8ebc4efc68681878970bd76d9b7024c286ef45'
                result = subprocess.run(['git', '-C', str(HERE.parent / 'routecache-stage-delivery-20261106/ch15-main'),
                                         'show', commit + ':' + name], capture_output=True, check=True)
                data = result.stdout
                assert hashlib.sha256(data).hexdigest() == digest, name
                recovered[name] = {'git_commit': commit, 'sha256': digest}
            assert hashlib.sha256(data).hexdigest() == digest, name
            package.writestr(name, data)
    write(archive_manifest, {'archive_sha256': sha(archive), 'source_sha256': qualified['source_sha256'],
        'exact_bytes_recovered_from_verified_git_objects': recovered, 'active_workspace_overwritten': False})
manifest = read(archive_manifest)
assert sha(archive) == manifest['archive_sha256']
with zipfile.ZipFile(archive) as package:
    assert set(package.namelist()) == set(qualified['source_sha256'])
    assert all(hashlib.sha256(package.read(name)).hexdigest() == digest for name, digest in qualified['source_sha256'].items())
baseline = read(HERE / 'baseline-source.json')
current = qualified['source_sha256']
changed = sorted(name for name in baseline if current.get(name) != baseline[name])
added = sorted(set(current) - set(baseline))
assert not (set(baseline) - set(current))
write(HERE / 'source-changes.json', {'changed_existing': changed, 'new': added, 'removed': [],
                                   'source_sha256': {name: current[name] for name in changed + added}})
background = {}
for number in (1, 2):
    folder = RUN / f'r{number}/gateway'
    analysis = read(folder / 'analysis.json')
    semantic = analysis['cache_after']['semantic_l3']
    events = []
    for line in (folder / 'instance/gateway.log').open(encoding='utf-8-sig'):
        if 'semantic_shutdown_drained' in line:
            events.append(json.loads(line[line.find('{'):]))
    assert len(events) == 1
    event = events[0]
    assert event['queued_tasks_at_request'] == event['active_work_at_request'] == 0
    assert event['worker_joined'] and not event['forced_cancel']
    assert read(folder / 'instance/closed.json')['exit_code'] == 0
    background[f'gateway_r{number}'] = {
        'stores': semantic['stores'], 'dropped_profiles': semantic['dropped_profiles'],
        'query_failures': semantic['failures'], 'query_timeouts': semantic['timeouts'],
        'queued_at_shutdown': 0, 'active_at_shutdown': 0, 'worker_joined': True, 'forced_cancel': False,
        'optional_vectorwarm_ready': semantic['vectorwarm_ready'],
        'optional_vectorwarm_timeouts': semantic['vectorwarm_errors'],
    }
arms = comparison['arms']
total_requests = sum(row['requests'] for row in arms.values())
assert all(row['errors'] == row['wrong_reuse'] == row['new_reuse'] == 0 for row in arms.values())
gateway = comparison['pooled']['gateway']
pooled = comparison['comparison']['pooled']
receipt = {
    'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'requested_fix_and_retest_completed': True,
    'required_checks_pass': True, 'all_optional_optimizations_ready': False,
    'binary': qualified['binary'], 'binary_sha256': qualified['binary_sha256'],
    'source_file_count': len(current), 'changed_existing': changed, 'new_source_files': added,
    'tested_source_archive': str(archive), 'tested_source_archive_sha256': manifest['archive_sha256'],
    'workspace_changes_after_test': drift, 'current_workspace_revalidated': False,
    'qualification': str(HERE / 'checks-02'), 'rejected_first_qualification_retained': str(HERE / 'checks-01'),
    'benchmark': str(RUN), 'benchmark_independent_review_sha256': sha(RUN / 'independent-review.json'),
    'configuration_unchanged_sha256': sha(RUN / 'full-profile.json'),
    'total_requests': total_requests, 'main_HTTP_errors': 0, 'wrong_reuse': 0, 'NEW_reuse': 0,
    'correct_L3_hits': gateway['correct_L3_hits'], 'gateway_requests': gateway['requests'],
    'gateway_REPEAT': gateway['repeat'], 'correct_L3_ALL_rate': gateway['correct_L3_hits'] / gateway['requests'],
    'correct_L3_REPEAT_rate': gateway['correct_L3_hits'] / gateway['repeat'],
    'background': background, 'comparison': comparison['comparison'],
    'limitations': ['TTFT P99 changed in opposite directions in the two rounds; pooled improvement is small and does not establish the 40% target.',
        'Optional vector snapshot warming still timed out and was not ready; it is enabled and its failures are retained.',
        'Mock measurements and cache replay ITL zero values are not real model generation speed, semantic-judge accuracy or long-run acceptance.',
        'Original source storage and the prior run sealed metadata/raw files were checked; old mutable DB files had no post-run byte manifest and are not claimed byte-verified.',
        'Three configuration files changed after the measured run; those edits were preserved. Qualification and measurements cover the exact archived source, not the subsequently modified active workspace.'],
}
write(HERE / 'FINAL-RECEIPT.json', receipt)
write(RUN / 'FIX-RECEIPT.json', receipt)
lines = ['L3 tail / background lifecycle fix — 2026-11-13', '',
    'Implemented: overlap-enabled staged requests start the one upstream call in parallel while preserving complete cache arbitration; shared bounded background defer; cancellable complete index publication and unchanged-source derivation reuse.',
    'Correctness follow-ups: metadata RPC captures Reset epoch before Load; live-fanout cancellation remains subscriber-owned; CPU build follows the owned work context while the original network timeout remains unchanged.',
    'No change to threshold0.7, margin0.06, seven fences, final TTL/version/Reset/cancel checks, the frozen full profile, dataset or 8s shutdown budget.', '',
    f'Validation: full Go tests/build/vet/structure plus cache/API race PASS; both module independent reviews PASS. Source files={len(current)}, existing changed={len(changed)}, new={len(added)}.',
    f'C32/60s x4, ABBA two rounds: {total_requests} requests; main HTTP/wrong reuse/NEW reuse=0/0/0. All 24 arm processes exit0 without force; five native dependencies closed with allowed normal codes.',
    f'G1/G2 stores={background["gateway_r1"]["stores"]}/{background["gateway_r2"]["stores"]}; queue/active at shutdown=0/0, worker joined, forced_cancel=false, dropped_profiles=0.',
    f'Correct L3 hits={gateway["correct_L3_hits"]}/{gateway["requests"]} all requests ({receipt["correct_L3_ALL_rate"]:.2%}); {gateway["correct_L3_hits"]}/{gateway["repeat"]} REPEAT ({receipt["correct_L3_REPEAT_rate"]:.2%}).', '',
    'Pooled native comparisons (positive improvement is better):']
for key, label in [('TTFT_p50_ms', 'TTFT P50 ms'), ('TTFT_p95_ms', 'TTFT P95 ms'), ('TTFT_p99_ms', 'TTFT P99 ms'),
                   ('AIPerf_ITL_mean_ms', 'AIPerf TPOT/ITL mean ms (replay=0)'), ('rps', 'RPS')]:
    row = pooled[key]
    lines.append(f'{label}: {row["baseline"]:.6f} -> {row["gateway"]:.6f}; improvement={row["improvement_pct"]:.4f}%')
lines += ['', 'Important limits: pooled P99 improvement is only 2.31%, round1=-3.02% and round2=+3.38%; the 40% competition target has not been achieved.',
    f'Optional vector warm-up: G1/G2 errors={background["gateway_r1"]["optional_vectorwarm_timeouts"]}/{background["gateway_r2"]["optional_vectorwarm_timeouts"]}, ready=false. These were not hidden or repaired by disabling the feature.',
    'See the benchmark REPORT.md for both per-round native values and separately labelled full-request / origin-only Mock work-unit TPOT.',
    'Original failed candidates, rejected checks01, earlier runs and immutable source bank remain retained. No real-model or sustained-performance claim.',
    'Post-test workspace drift: three configuration files changed after measurement. They were not overwritten or retested. Exact tested source (803 files) is archived with every SHA verified in tested-source-49bb5caf.zip; published Git blobs restored only the archive bytes for the three known files.']
(HERE / 'FIX-RESULTS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
(HERE / 'NEXT-STEP.txt').write_text(
    '本轮最小修复与原负载复测已完成；以下后续提示词未执行。\n\n'
    '读取本目录FIX-RESULTS.txt/FINAL-RECEIPT.json、workspace-posttest-drift.json和复测03的REPORT.md、comparison.json、independent-review.json。先核对当前源码与并行修改归属，不覆盖测试后配置变更；复现本次版本用已验SHA的tested-source-49bb5caf.zip。'
    '若继续优化比赛TTFT目标，先定位仍存在的可选vectorwarm超时与REPEAT HIT/MISS尾部成本。不得将2.31%的合并P99小收益说成稳定达到40%目标，第一轮实际退化3.02%。'
    '优先核对预热分页、网络和CPU预算归属以及前后台争用，保持查询/停止预算、score0.7/margin0.06、完整上下文和七围栏、完整缓存判定与全开读写，不靠降低命中、关闭功能、隐藏错误或改GT提速。'
    '按模块边界做最小改动和实质回归后，在新目录沿同一原始完整池、C32/每臂60s/B1-G1-G2-B2重新验证，分开报告HTTP/后台/可选预热错误、缓存正确性及正常排空，使用AIPerf原生分位/ITL与observation窗口RPS，保留所有退化和失败。\n', encoding='utf-8')
for folder in (HERE, RUN):
    exclusions = tuple(f'isolated/{arm}/{part}/' for arm in ('G1', 'G2') for part in ('storage_path', 'snapshots_path', 'temp_path')) if folder == RUN else ()
    files = {path.relative_to(folder).as_posix(): sha(path) for path in sorted(folder.rglob('*'))
             if path.is_file() and path.name != 'delivery-sha256.json' and '__pycache__' not in path.parts
             and not path.relative_to(folder).as_posix().startswith(exclusions)}
    write(folder / 'delivery-sha256.json', {'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'file_count': len(files), 'excluded': ['delivery-sha256.json', '**/__pycache__/**', *[prefix + '**' for prefix in exclusions]],
        'mutable_database_policy': 'Retained locally; qualified copy manifests and logical before/after bank fingerprints are sealed instead of post-run DB byte files.', 'files': files})
    assert all(sha(folder / name) == digest for name, digest in files.items())
    print(json.dumps({'sealed': str(folder), 'files': len(files), 'verified': True}, ensure_ascii=False))
print(json.dumps({'fix_completed': True, 'required_checks_pass': True, 'optional_warmup_ready': False,
                  'requests': total_requests, 'background_queue_at_shutdown': 0, 'P99_improvement_pct': pooled['TTFT_p99_ms']['improvement_pct']}))
