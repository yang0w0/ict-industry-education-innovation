"""Bind an already-staged final source to the exact new owner-built binaries."""
import argparse
import json
from pathlib import Path
import re
import shutil
from prepare import ROOT, read, save, sha, copy_verified, extract_verified


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--delivery', type=Path, required=True)
    parser.add_argument('--version', default='versions/combined-final-memo-03')
    args = parser.parse_args()
    target = (ROOT / args.version).resolve()
    assert target.is_relative_to(ROOT) and not (target / 'BINDING.json').exists()
    delivery = args.delivery.resolve()
    qualified = read(delivery / 'QUALIFIED.json')
    assert sha(delivery / 'QUALIFIED.json') == 'd9958a46f7ddd782f5c4584a75b02512b32396686db257f6d2db46f3f723b9f8'
    assert qualified['binaries']['gateway.exe'] == '2af71c8e520cd682669afcd3a1b7fa4811276ec64920f2e52856a894b6a15c07'
    for name, expected in qualified['bundle_map'].items():
        assert sha(delivery / name) == expected, name
    staged = read(target / 'SOURCE-STAGED.json')
    assert sha(target / 'inputs/integrated-source.zip') == staged['source_zip_sha256'] == qualified['source_zip_sha256']
    files = read(target / 'FILES-SHA256.json')
    assert files == read(delivery / 'FILES-SHA256.json') and len(files) == qualified['source_files'] == 883
    assert qualified['source_map_sha256'] == sha(delivery / 'FILES-SHA256.json')
    assert all(sha(target / 'source' / name) == h for name, h in files.items())
    go = read(target / 'GO-SHA256.json')
    build = read(delivery / 'BUILD.json')
    race = read(delivery / 'RACE.json')
    assert build['source_unchanged_during_checks'] and qualified['source_unchanged']
    assert all(x['exit_code'] == 0 for x in build['commands'])
    assert {'structure', 'gateway', 'mock'} <= {x['name'] for x in build['commands']}
    assert not {'test-all', 'vet'} & {x['name'] for x in build['commands']}, 'Full-Go/vet belong to the unique run-all'
    assert {n.replace('\\', '/'): h for n, h in build['source_sha256'].items()} == go
    assert len(go) == qualified['go_module_files'] == 499 and build['binaries'] == qualified['binaries']
    assert race['exit_code'] == 0 and race['samefile_verified'] and race['alias_removed']
    assert {n.replace('\\', '/'): h for n, h in race['source_sha256'].items()} == {n: h for n, h in go.items() if n.endswith('.go')}
    assert '-race' in race['command']
    log = (delivery / 'race.log').read_text('utf-8-sig')
    assert 'no tests' not in log.lower()
    assert all(re.search(r'^ok\s+maas-smart-gateway/' + pkg + r'\s+\d', log, re.MULTILINE) for pkg in ('internal/cache', 'internal/api'))
    origins = dict(staged['origins'])
    mapping = {'BUILD.json': 'integration-build.json', 'RACE.json': 'integration-race.json'}
    for name in ('QUALIFIED.json', 'BUILD.json', 'RACE.json', 'FILES-SHA256.json', 'INTEGRATION.json', 'race.log', 'structure.log'):
        relative = mapping.get(name, 'qualified/' + name)
        expected = sha(delivery / name)
        copy_verified(delivery / name, target / 'evidence' / relative, expected)
        origins[relative] = {'original': str(delivery / name), 'sha256': expected}
    for name, expected in qualified['binaries'].items():
        copy_verified(delivery / name, target / 'bin' / name, expected)
    copy_verified(delivery / 'source.zip', target / 'inputs/tested-source.zip', qualified['source_zip_sha256'])
    previous = ROOT / 'versions/combined-answer-01'
    previous_files = read(previous / 'FILES-SHA256.json')
    compat = ('tests/run-all.ps1', 'tests/p1-routing.ps1', 'tests/p2-cache.ps1', 'tests/p2_singleflight.py',
              'tests/p4-reliability.ps1', 'tests/contract_openai_sdk.py', 'config/config.dev.yaml', 'go.mod', 'go.sum')
    assert all(files[n] == previous_files[n] for n in compat)
    for name in ('config.fixture.json', 'sdk/FROZEN.json', 'sdk/FILES-SHA256.json', 'sdk/VERSIONS.json', 'm16/EXPORT.json', 'm16/PARSE.json'):
        original = previous / 'evidence' / name
        copy_verified(original, target / 'evidence' / name, sha(original))
        origins[name] = {'original': str(original), 'sha256': sha(original)}
    frozen = read(target / 'evidence/sdk/FROZEN.json')
    copy_verified(previous / 'inputs/sdk-packages.zip', target / 'inputs/sdk-packages.zip', frozen['zip_sha256'])
    extract_verified(target / 'inputs/sdk-packages.zip', target / 'runtime/sdk', read(target / 'evidence/sdk/FILES-SHA256.json'))
    for name in ('temp', 'gotmp', 'gocache', 'gopath'):
        (target / 'runtime' / name).mkdir(exist_ok=True)
    for name in ('prepare.py', 'gate.py', 'sdk_probe.py', 'probe_fixture.ps1', 'inspect_checks.ps1', 'gate_table.py'):
        shutil.copyfile(previous / name, target / name)
    code = (target / 'gate.py').read_text('utf-8')
    code = code.replace('COMBINED_ANSWER_SEALED_ADAPTIVE_P1', 'QUALIFIED_FINAL_COMBINATION')
    code = code.replace("'combined-answer-909d + cache-sealed adaptive P1'", "read(ROOT / 'BINDING.json')['version']")
    code = code.replace('runs/combined-answer-adaptive-01', 'runs/public-run-all-01')
    (target / 'gate.py').write_text(code, encoding='utf-8')
    save(target / 'BINDING.json', {
        'stage': 'QUALIFIED_FINAL_COMBINATION', 'version': 'combined-final-memo-03',
        'source_manifest_sha256': sha(target / 'FILES-SHA256.json'), 'go_manifest_sha256': sha(target / 'GO-SHA256.json'),
        'binaries': qualified['binaries'], 'origins': origins,
        'qualified_sha256': sha(delivery / 'QUALIFIED.json'),
        'inherited_checks': 'Exact owner BUILD/structure and selected real Windows race, not full-Go/vet',
        'full_Go_vet': 'NOT_RUN; unique original run-all pending', 'integer_HTTP': 'PENDING_CACHE_OWNER_SAME_BINARY',
        'source_equals_qualified_all_files': True, 'no_post_build_M16_delta': True,
        'scope': 'Public functional compatibility, L3 disabled; no performance/formal admission claim'})
    save(target / 'SOURCE-FROZEN.json', {
        'source_files': len(files), 'go_files': len(go), 'sdk_files': frozen['files'],
        'source_manifest_sha256': sha(target / 'FILES-SHA256.json'), 'binaries': qualified['binaries'],
        'source_zip_sha256': qualified['source_zip_sha256']})
    save(target / 'RUN-ELIGIBILITY.json', {'state': 'BOUND_WAIT_INTEGER_HTTP_AND_E2E_TICKET',
         'source_zip_sha256': qualified['source_zip_sha256'], 'gateway_sha256': qualified['binaries']['gateway.exe'],
         'reason': 'No original run-all until cache owner ticket and continuation; do not repeat native build'})
    save(target / 'FUNCTIONAL-COMPATIBILITY.json', {n: {'sha256': files[n], 'unchanged_from_prepared_public_fixture': True} for n in compat})
    print(json.dumps({'source_files': len(files), 'Go_module_files': len(go),
                      'gateway_sha256': qualified['binaries']['gateway.exe'], 'full_Go_vet': 'NOT_RUN',
                      'native_E2E': 'NOT_RUN', 'inherited_race_packages': 2}))


if __name__ == '__main__':
    main()
