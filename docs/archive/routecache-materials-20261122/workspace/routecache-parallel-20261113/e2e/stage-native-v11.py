"""Freeze the already-tested native v11 identity separately from later source overlays."""
import argparse
import json
from pathlib import Path
from prepare import ROOT, read, save, sha, copy_verified, extract_verified


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--qualified', type=Path, required=True)
    parser.add_argument('--handoff', type=Path, required=True)
    parser.add_argument('--out', default='versions/native-integer-reuse-v11-04')
    args = parser.parse_args()
    q = read(args.qualified / 'QUALIFIED.json')
    export = read(args.handoff / 'EXPORT.json')
    assert q['source_zip_sha256'] == export['native_source_zip_sha256'] == 'bc8abc6b804b8e70ca501dc399858c08a86b71f01b45b5bf1ba98b2f984f9519'
    assert q['binary_sha256'] == export['binary_sha256'] == '0f3556c2c24f1bcafff311b8a7f4971e8dd419fa230cde2e4acde09fa49ebeaa'
    assert export['source_zip_sha256'] == '5d528fdb91539f32f8215ec0e6a677275ad86ea929220e01862a3fe2016689c6'
    native_files = q['source_sha256']
    handed = read(args.handoff / 'FILES-SHA256.json')
    assert sha(args.handoff / 'FILES-SHA256.json') == export['source_map_sha256']
    assert set(native_files) == set(handed) and len(native_files) == 835
    delta = {n for n in handed if handed[n] != native_files[n]}
    assert delta == set(export['only_post_native_overlay']) == {'tests/p1-routing.ps1', 'docs/interfaces/tests.md'}
    assert all(handed[n] == h for n, h in native_files.items() if n.endswith('.go') or n in ('go.mod', 'go.sum'))
    full = read(Path(q['full_checks']))
    race = read(Path(q['race_check']))
    narrow = read(Path(q['narrow_check']))
    gate = read(Path(q['gate']))
    assert all(x['exit_code'] == 0 for x in full) and {'test-all', 'build-all', 'structure'} <= {x['name'] for x in full}
    assert all(x['exit_code'] == 0 for x in gate) and race['exit_code'] == narrow['exit_code'] == 0
    assert '-race' in race['command'] and narrow['tested_source_sha256'] == native_files
    gate_source = Path(q['gate']).parent / 'source'
    assert all(sha(gate_source / n) == h for n, h in native_files.items())
    target = (ROOT / args.out).resolve()
    assert target.is_relative_to(ROOT) and not target.exists()
    target.mkdir(parents=True)
    copy_verified(args.qualified / 'tested-source.zip', target / 'inputs/tested-source.zip', q['source_zip_sha256'])
    extract_verified(target / 'inputs/tested-source.zip', target / 'source', native_files)
    copy_verified(args.qualified / 'gateway.exe', target / 'bin/gateway.exe', q['binary_sha256'])
    copy_verified(args.handoff / 'source.zip', target / 'inputs/post-native-M16-source.zip', export['source_zip_sha256'])
    import zipfile, hashlib
    with zipfile.ZipFile(target / 'inputs/post-native-M16-source.zip') as archive:
        assert set(archive.namelist()) == set(handed)
        assert all(hashlib.sha256(archive.read(n)).hexdigest() == h for n, h in handed.items())
    origins = {}
    for p, name in [(args.qualified / 'QUALIFIED.json', 'native/QUALIFIED.json'),
                    (args.handoff / 'EXPORT.json', 'post-native/EXPORT.json'),
                    (args.handoff / 'FILES-SHA256.json', 'post-native/FILES-SHA256.json'),
                    *( (Path(q[k]), 'native/' + k + '.json') for k in ('full_checks', 'race_check', 'narrow_check', 'gate') )]:
        expected = sha(p)
        copy_verified(p, target / 'evidence' / name, expected)
        origins[name] = {'original': str(p), 'sha256': expected}
    go = {n: h for n, h in native_files.items() if n.endswith('.go') or n in ('go.mod', 'go.sum')}
    save(target / 'FILES-SHA256.json', native_files)
    save(target / 'GO-SHA256.json', go)
    save(target / 'SOURCE-FROZEN.json', {'source_files': len(native_files), 'go_files': len(go),
         'source_manifest_sha256': sha(target / 'FILES-SHA256.json'), 'source_zip_sha256': q['source_zip_sha256'],
         'binaries': {'gateway.exe': q['binary_sha256']}})
    save(target / 'BINDING.json', {'stage': 'NATIVE_INTEGER_V11_ALREADY_RUN_ONLY', 'origins': origins,
         'native_source_zip_sha256': q['source_zip_sha256'], 'gateway_sha256': q['binary_sha256'],
         'full_build_structure_race': 'verified original passed receipts and unchanged gate source bytes',
         'post_native_overlay_only': sorted(delta), 'post_native_Go_identical': True,
         'public_final_source': 'Separate composed source/binary qualification still pending'})
    save(target / 'RUN-ELIGIBILITY.json', {'state': 'NATIVE_SNAPSHOT_ONLY_DO_NOT_RERUN_REQUESTS',
         'reason': 'This identity was already run by cache owner; E2E only performs offline paired audit'})
    print(json.dumps({'native_files': len(native_files), 'Go_and_module_files': len(go),
                      'native_binary': q['binary_sha256'], 'post_native_delta': sorted(delta),
                      'native_requests_rerun': False}))


if __name__ == '__main__':
    main()
