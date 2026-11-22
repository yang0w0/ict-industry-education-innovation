"""Seal this line's minimal archived-copy probe; do not consume any active tree."""
import difflib
import hashlib
import json
from pathlib import Path
import zipfile
from prepare import ROOT, read, save, sha, copy_verified


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline-zip', type=Path, required=True)
    args = parser.parse_args()
    old = read(ROOT / 'FILES-SHA256.json')
    binding = read(ROOT / 'BINDING.json')
    assert binding['stage'] == 'INTEGRATION_V7_P1_ADAPTIVE_NOT_YET_INGESTED'
    current = {n: sha(ROOT / 'source' / n) for n in old}
    delta = {n for n in old if old[n] != current[n]}
    assert delta == {'tests/p1-routing.ps1', 'docs/interfaces/tests.md'}, delta
    export = read(ROOT / 'evidence/cache-v7-export.json')
    baseline = ROOT / 'inputs/cache-v7-source.zip'
    copy_verified(args.baseline_zip, baseline, export['candidate_source_zip_sha256'])
    folder = ROOT / 'evidence/probe'
    folder.mkdir(exist_ok=False)
    patch = ''
    with zipfile.ZipFile(baseline) as bundle:
        for name in sorted(delta):
            data = bundle.read(name)
            assert hashlib.sha256(data).hexdigest() == old[name], name
            patch += ''.join(difflib.unified_diff(
                data.decode('utf-8-sig').splitlines(keepends=True),
                (ROOT / 'source' / name).read_text('utf-8-sig').splitlines(keepends=True),
                fromfile='a/' + name, tofile='b/' + name))
    (folder / 'changes.patch').write_text(patch, encoding='utf-8')
    assert all(current[n] == h for n, h in read(ROOT / 'GO-SHA256.json').items())
    save(folder / 'PROBE-SEALED.json', {
        'version': 'e2e-integration-v7-adaptive-p1-01',
        'owner': 'This independent E2E line; not an owning-cache qualification claim',
        'baseline_cache_zip_sha256': sha(baseline),
        'baseline_integration_source_manifest_sha256': sha(ROOT / 'FILES-SHA256.json'),
        'changes_patch_sha256': sha(folder / 'changes.patch'),
        'changed_files': {n: {'before': old[n], 'after': current[n]} for n in sorted(delta)},
        'all_Go_and_module_bytes_unchanged': True, 'binaries': binding['binaries'],
        'native_test': 'NOT_RUN; wait for explicit window',
        'preserved_assertions': ['900ms perturbation', '20requests per phase', '7/8/10/10 second waits',
                                 'strict traffic decrease', '60BYPASS', 'original dominance/recovery observations']})
    save(ROOT / 'FILES-SHA256.json', current)
    binding.update(stage='INTEGRATION_V7_SEALED_ADAPTIVE_P1',
                   source_manifest_sha256=sha(ROOT / 'FILES-SHA256.json'),
                   probe_delta=sorted(delta), probe_receipt='evidence/probe/PROBE-SEALED.json',
                   probe_receipt_sha256=sha(folder / 'PROBE-SEALED.json'),
                   integrated_go_build_unchanged=True)
    save(ROOT / 'BINDING.json', binding)
    print(json.dumps({'source_manifest_sha256': binding['source_manifest_sha256'], 'delta': sorted(delta)}))


if __name__ == '__main__':
    main()
