"""Adopt only a sealed two-file P1 repair, preserving the integrated Go build."""
import argparse
import difflib
import json
from pathlib import Path
import zipfile
from prepare import ROOT, read, save, sha, copy_verified


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--qualified', type=Path, required=True)
    parser.add_argument('--export', type=Path, required=True)
    parser.add_argument('--prior-qualified', type=Path, required=True)
    args = parser.parse_args()
    assert not (ROOT / 'evidence/probe').exists(), 'Preserve first candidate'
    new = read(args.qualified / 'QUALIFIED.json')
    prior = read(args.prior_qualified / 'QUALIFIED.json')
    export = read(args.export / 'EXPORT.json')
    assert export['candidate_binary_sha256'] == prior['binary_sha256'] == new['binary_sha256']
    delta = {n for n, h in new['source_sha256'].items() if prior['source_sha256'].get(n) != h}
    assert set(prior['source_sha256']) == set(new['source_sha256'])
    assert delta == {'tests/p1-routing.ps1', 'docs/interfaces/tests.md'}, delta
    assert sha(args.qualified / 'tested-source.zip') == new['source_zip_sha256']
    assert sha(args.export / 'source.zip') == export['candidate_source_zip_sha256']
    hashes = read(ROOT / 'FILES-SHA256.json')
    before = dict(hashes)
    with zipfile.ZipFile(args.export / 'source.zip') as bundle:
        assert set(bundle.namelist()) == set(new['source_sha256'])
        for n, h in new['source_sha256'].items():
            import hashlib
            assert hashlib.sha256(bundle.read(n)).hexdigest() == h, n
        for name in sorted(delta):
            path = ROOT / 'source' / name
            assert sha(path) == prior['source_sha256'][name] == hashes[name], name
            old = path.read_text(encoding='utf-8-sig').splitlines(keepends=True)
            content = bundle.read(name)
            patch = ''.join(difflib.unified_diff(old, content.decode('utf-8-sig').splitlines(keepends=True),
                                               fromfile='a/' + name, tofile='b/' + name))
            patch_path = ROOT / 'evidence/probe' / (Path(name).name + '.patch')
            patch_path.parent.mkdir(parents=True, exist_ok=True)
            patch_path.write_text(patch, encoding='utf-8')
            path.write_bytes(content)
            hashes[name] = sha(path)
    for name, h in read(ROOT / 'GO-SHA256.json').items():
        assert sha(ROOT / 'source' / name) == h
    for src, name in [(args.qualified / 'QUALIFIED.json', 'QUALIFIED.json'),
                      (args.export / 'EXPORT.json', 'EXPORT.json'),
                      (args.export / 'source.zip', 'source.zip')]:
        copy_verified(src, ROOT / 'evidence/probe' / name, sha(src))
    save(ROOT / 'evidence/probe/integration-prior-files.json', {n: before[n] for n in delta})
    save(ROOT / 'FILES-SHA256.json', hashes)
    binding = read(ROOT / 'BINDING.json')
    binding.update(stage='INTEGRATION_V7_SEALED_ADAPTIVE_P1',
                   source_manifest_sha256=sha(ROOT / 'FILES-SHA256.json'),
                   probe_export_sha256=sha(args.export / 'EXPORT.json'),
                   probe_delta=sorted(delta), integrated_go_build_unchanged=True)
    save(ROOT / 'BINDING.json', binding)
    print(json.dumps({'stage': binding['stage'], 'delta': sorted(delta), 'go_unchanged': True}))


if __name__ == '__main__':
    main()
