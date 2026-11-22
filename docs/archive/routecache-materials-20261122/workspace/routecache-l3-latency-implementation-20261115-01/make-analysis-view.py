import hashlib
import json
import os
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BENCH = ROOT / 'bench'
VIEW = ROOT / 'bench-combined'

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    assert not (BENCH / 'runtime.lock.json').exists()
    assert not (ROOT / 'recovery-runtime.lock.json').exists()
    manifest = read(BENCH / 'manifest.json')
    protocol = read(ROOT / 'recovery-protocol.json')
    for filename, digest in protocol['original_completed_files_sha256'].items():
        assert sha(Path(filename)) == digest, ('completed evidence changed', filename)
    for filename, digest in protocol['failed_startup']['original_failed_files_sha256'].items():
        assert sha(Path(filename)) == digest, ('failed evidence changed', filename)
    mapping = {}
    for arm in manifest['arms']:
        name = arm['name']
        folder = BENCH / 'runs' / name
        if read(folder / 'receipt.json')['state'] != 'complete':
            assert name == 'C128_CAND_FEEDBACK_ONLY'
            folder = ROOT / 'runs-recovery-01' / name
        receipt = read(folder / 'receipt.json')
        assert receipt['state'] == 'complete' and receipt['aiperf_exit_code'] == 0
        assert receipt['export_complete']
        mapping[name] = str(folder)
    VIEW.mkdir(exist_ok=False)
    for filename in ['manifest.json', *manifest['harness_sha256']]:
        shutil.copyfile(BENCH / filename, VIEW / filename)
    (VIEW / 'configs').mkdir()
    for name in manifest['config_sha256']:
        shutil.copyfile(BENCH / 'configs' / (name + '.json'), VIEW / 'configs' / (name + '.json'))
    count = 0
    for name, original in mapping.items():
        source = Path(original)
        target = VIEW / 'runs' / name
        target.mkdir(parents=True)
        for item in source.rglob('*'):
            assert not item.is_symlink(), ('unexpected evidence symlink', str(item))
            destination = target / item.relative_to(source)
            if item.is_dir():
                destination.mkdir(exist_ok=True)
            elif item.is_file():
                destination.parent.mkdir(parents=True, exist_ok=True)
                os.link(item, destination)
                count += 1
    note = dict(kind='offline analysis view, never a new benchmark', created_unix=time.time(),
                group_sources=mapping, hardlinked_files=count,
                original_manifest_sha256=sha(BENCH / 'manifest.json'),
                recovery_protocol_sha256=sha(ROOT / 'recovery-protocol.json'),
                failed_attempt=protocol['failed_startup'],
                environment_override=protocol['bootstrap_environment_override'],
                source_and_harness_unchanged=True,
                rules='Do not modify linked raw evidence. Analysis writes only new files in this view.')
    (VIEW / 'analysis-view.json').write_text(json.dumps(note, ensure_ascii=False, indent=2), encoding='utf-8')
    print('ANALYSIS_VIEW_READY', len(mapping), 'groups', count, 'hardlinked files')

if __name__ == '__main__':
    main()
