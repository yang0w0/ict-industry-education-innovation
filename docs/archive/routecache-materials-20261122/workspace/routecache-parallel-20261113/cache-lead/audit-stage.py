"""Read frozen evidence only; write the group leader's own review receipt."""
from pathlib import Path
import hashlib
import json
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
FINAL = ROOT / 'routecache-origin-routing-goal-20261113-01/handoff/qualified-final-v12-01'
LIFE = ROOT / 'l3-lifecycle-goal-20261113-01'
PAR = ROOT / 'routecache-parallel-20261113'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def archive_map(path):
    with zipfile.ZipFile(path) as archive:
        return {n: hashlib.sha256(archive.read(n)).hexdigest()
                for n in archive.namelist() if not n.endswith('/')}


def main():
    q = read(FINAL / 'QUALIFIED.json')
    final_map = read(FINAL / 'FILES-SHA256.json')
    actual_map = archive_map(FINAL / 'source.zip')
    assert len(actual_map) == len(final_map) == q['source_files'] == 888
    assert actual_map == final_map
    file_checks = {}
    for name, expected in q['files_sha256'].items():
        actual = sha(FINAL / name)
        assert actual == expected, name
        file_checks[name] = actual
    assert sha(FINAL / 'FILES-SHA256.json') == q['source_map_sha256']
    controls_dir = LIFE / 'control-profiles-v12'
    controls = read(controls_dir / 'FROZEN.json')
    assert controls['source_zip_sha256'] == q['source_zip_sha256']
    assert controls['binary_sha256'] == q['gateway_sha256']
    assert controls['mock_binary_sha256'] == q['mock_sha256']
    control_checks = {}
    for label, binding in controls['profiles'].items():
        actual = sha(controls_dir / binding['path'])
        assert actual == binding['sha256'], label
        control_checks[label] = actual
    assert len(control_checks) == 6
    tracks = [
        ('answer-v8', PAR / 'answer/delivery/EXPORT.json', 'files_sha256', 'changed'),
        ('integer-admission-v9', LIFE / 'handoff/v9-integer-guard/EXPORT.json', 'changed_sha256', 'changed'),
        ('memo-v10', LIFE / 'handoff/v10-memo-overlay/EXPORT.json', None, 'changed_files'),
        ('integer-v11', LIFE / 'handoff/v11-integer-reuse/EXPORT.json', None, 'changed_m8'),
        ('drain-v12', LIFE / 'handoff/v12-drain/EXPORT.json', None, 'changes'),
    ]
    mapping = {}
    for label, path, map_key, changes_key in tracks:
        export = read(path)
        changes = export[changes_key]
        entries = {}
        for name in changes:
            original = export[map_key][name] if map_key else changes[name]['after']
            entries[name] = {'component_after_sha256': original,
                             'final888_sha256': final_map.get(name),
                             'identical': original == final_map.get(name)}
        mapping[label] = {'export': str(path), 'export_sha256': sha(path),
                          'files': entries,
                          'identical_count': sum(v['identical'] for v in entries.values()),
                          'total_changed_files': len(entries)}
    # Trace the overlapping production file through its frozen merge preimages.
    answer = read(tracks[0][1])
    admission = read(tracks[1][1])
    memo = read(tracks[2][1])
    integer = read(tracks[3][1])
    drain = read(tracks[4][1])
    chain = []
    for name in admission['changed']:
        a, b = answer['files_sha256'].get(name), admission['original_changed_sha256'][name]
        assert a == b, ('answer-v8', 'integer-admission-v9', name)
        chain.append({'from': 'answer-v8', 'to': 'integer-admission-v9', 'file': name, 'sha256': a})
    for name in sorted(set(admission['changed']) & set(memo['changed_files'])):
        a, b = admission['changed_sha256'][name], memo['changed_files'][name]['before']
        assert a == b, ('integer-admission-v9', 'memo-v10', name)
        chain.append({'from': 'integer-admission-v9', 'to': 'memo-v10', 'file': name, 'sha256': a})
    for earlier, later, ek, lk, en, ln in [
        (memo, integer, 'changed_files', 'changed_m8', 'memo-v10', 'integer-v11'),
        (integer, drain, 'changed_m8', 'changes', 'integer-v11', 'drain-v12'),
    ]:
        for name in sorted(set(earlier[ek]) & set(later[lk])):
            a, b = earlier[ek][name]['after'], later[lk][name]['before']
            assert a == b, (en, ln, name)
            chain.append({'from': en, 'to': ln, 'file': name, 'sha256': a})
    sources = [PAR / '组长交接.md', PAR / 'answer/followup/RESULT.json',
               PAR / 'answer/followup/COMPLETION-AUDIT.json',
               PAR / 'replicas/RECEIPT.json', PAR / 'replicas/COMPLETION-AUDIT.json',
               PAR / 'drain-audit/TASK-STATE.json',
               LIFE / 'parameter-study-v12/PREPARATION.json',
               LIFE / 'control-profiles-v12/FROZEN.json']
    result = {'status': 'PASS_READ_ONLY_ANCHORS_AND_COMPONENT_MAP',
              'reviewed_unix': time.time(), 'source_files_checked': 888,
              'qualification_sha256': sha(FINAL / 'QUALIFIED.json'),
              'source_zip_sha256': q['source_zip_sha256'],
              'source_map_sha256': q['source_map_sha256'],
              'gateway_sha256': q['gateway_sha256'], 'mock_sha256': q['mock_sha256'],
              'qualified_file_checks': file_checks, 'components': mapping,
              'control_config_checks': control_checks,
              'verified_merge_preimages': chain,
              'read_evidence_sha256': {str(p): sha(p) for p in sources},
              'limits': ['No Go/native/services/load or grant mutation.',
                         'Byte identity maps evidence; it does not create new runtime results.',
                         'Final public functional gate belongs to verification group.',
                         'Eviction and memo remain off; shared collection unsupported.']}
    target = OUT / 'ANCHOR-AUDIT-01.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'source_files': 888,
                      'qualified_files': len(file_checks),
                      'component_exact': {k: [v['identical_count'], v['total_changed_files']]
                                          for k, v in mapping.items()},
                      'receipt': str(target), 'receipt_sha256': sha(target)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
