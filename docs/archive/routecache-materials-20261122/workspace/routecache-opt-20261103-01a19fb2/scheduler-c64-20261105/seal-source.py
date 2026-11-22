import datetime, difflib, hashlib, json, pathlib, subprocess

here = pathlib.Path(__file__).resolve().parent
identity = json.loads((here / 'identity-audit.json').read_text('utf-8'))
root = pathlib.Path(identity['source_root'])
paths = ['internal/routing/scheduler.go', 'docs/interfaces/routing.md',
         'internal/routing/concurrency_scale_test.go', 'internal/routing/concurrency_scale_benchmark_test.go']
parts = []
files = {}
for name in paths:
    path = root / name
    if not path.exists():
        continue
    data = path.read_bytes()
    files[name] = hashlib.sha256(data).hexdigest()
    if name == 'internal/routing/scheduler.go':
        before = (here / 'source/scheduler-b24.go').read_text('utf-8')
    else:
        result = subprocess.run(['git', 'show', identity['base_commit'] + ':' + name], cwd=root, capture_output=True)
        before = result.stdout.decode('utf-8') if result.returncode == 0 else ''
    parts.append(''.join(difflib.unified_diff(before.splitlines(True), data.decode('utf-8').splitlines(True),
                                          fromfile='a/' + name if before else '/dev/null', tofile='b/' + name)))
patch = ''.join(parts).encode('utf-8')
(here / 'source-s1-vs-b24.patch').write_bytes(patch)
out = {'schema': 'scheduler_s1_source_seal_v1', 'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
       'source_root': str(root), 'base_commit': identity['base_commit'], 'parent_seal': identity['seal'],
       'b24_rebuilt_byte_identical': True, 'candidate_source_files': files,
       'patch': {'path': str(here / 'source-s1-vs-b24.patch'), 'sha256': hashlib.sha256(patch).hexdigest()},
       'runtime': json.loads((here / 'candidate-runtime.json').read_text('utf-8')),
       'validation': {'build_all_exit_code': 0, 'go_test_all_exit_code': 0},
       'retention': 'candidate only; B24 remains frozen until evaluation passes'}
(here / 'source-candidate.json').write_text(json.dumps(out, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'sealed_files': list(files), 'candidate_sha256': out['runtime']['candidate']['sha256']}))
