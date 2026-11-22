"""Stage the exact v9 integrated source only; no native binary is inferred."""
import argparse
import json
from pathlib import Path
from prepare import ROOT, read, save, sha, copy_verified, extract_verified


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--delivery', type=Path, required=True)
    parser.add_argument('--cache-v9', type=Path, required=True)
    parser.add_argument('--cache-m16', type=Path, required=True)
    parser.add_argument('--out', default='versions/combined-integer-guard-02')
    args = parser.parse_args()
    seal = read(args.delivery / 'SEALED.json')
    v9 = read(args.cache_v9 / 'EXPORT.json')
    m16 = read(args.cache_m16 / 'EXPORT.json')
    assert seal['status'] == 'OFFLINE_MERGED_NOT_BUILT_OR_RUN'
    assert seal['source_zip_sha256'] == 'b26502c45fd5047eff4b4766c9ed922af31d4fe963581f0bd301163a0d3d8f83'
    assert seal['file_map_sha256'] == sha(args.delivery / 'FILES-SHA256.json') == '6356d64e90d863a274af8c046d594beb607d570fcc4a14abf9ba0c1df797192a'
    files = read(args.delivery / 'FILES-SHA256.json')
    prior = ROOT / 'versions/combined-answer-01'
    base = read(prior / 'evidence/combined/FILES-SHA256.json')
    prepared = read(prior / 'FILES-SHA256.json')
    assert len(files) == seal['source_files'] == 882 and set(base) <= set(files)
    changed = {n for n in files if files[n] != base.get(n)}
    expected = set(v9['changed']) | set(m16['files'])
    assert changed == expected == set(seal['changed_from_909d_source'])
    assert {n for n in files if files[n] != prepared.get(n)} == set(v9['changed'])
    for name, expected_hash in v9['original_changed_sha256'].items():
        assert base.get(name) == expected_hash, name
    for name, expected_hash in v9['changed_sha256'].items():
        assert files[name] == expected_hash, name
    for name, pair in m16['files'].items():
        assert base[name] == pair['before'] and files[name] == pair['after'], name
    guarded = {n for n in base if n.startswith(('internal/routing/', 'internal/config/', 'config/')) or n in ('go.mod', 'go.sum')}
    assert all(files[n] == base[n] for n in guarded)
    target = (ROOT / args.out).resolve()
    assert target.is_relative_to(ROOT) and target != ROOT and not target.exists()
    target.mkdir(parents=True)
    archive = target / 'inputs/integrated-source.zip'
    copy_verified(args.delivery / 'source.zip', archive, seal['source_zip_sha256'])
    extract_verified(archive, target / 'source', files)
    origins = {}
    for source, name in [
        (args.delivery / 'SEALED.json', 'integrated/SEALED-source-only.json'),
        (args.delivery / 'FILES-SHA256.json', 'integrated/FILES-SHA256.json'),
        (args.cache_v9 / 'EXPORT.json', 'cache-v9/EXPORT.json'),
        (args.cache_m16 / 'EXPORT.json', 'm16/EXPORT.json'),
        (args.cache_m16 / 'PARSE.json', 'm16/PARSE.json'),
    ]:
        expected_hash = sha(source)
        copy_verified(source, target / 'evidence' / name, expected_hash)
        origins[name] = {'original': str(source), 'sha256': expected_hash}
    go = {n: h for n, h in files.items() if n.endswith('.go') or n in ('go.mod', 'go.sum')}
    save(target / 'FILES-SHA256.json', files)
    save(target / 'GO-SHA256.json', go)
    save(target / 'RUN-ELIGIBILITY.json', {'state': 'SOURCE_ONLY_WAIT_NEW_BUILD_AND_TICKET',
         'reason': 'No new integrated native binary/BUILD/RACE receipt has been delivered', 'old_909d_not_compatible': True})
    save(target / 'SOURCE-STAGED.json', {
        'status': 'SOURCE_ONLY_NOT_BUILT_BY_E2E', 'source_files': len(files), 'Go_and_module_files': len(go),
        'source_zip_sha256': sha(archive), 'input_map_sha256': sha(args.delivery / 'FILES-SHA256.json'),
        'private_map_sha256': sha(target / 'FILES-SHA256.json'), 'origins': origins,
        'changed_from_909d': sorted(changed), 'changed_from_prepared_881': sorted(v9['changed']),
        'M7_M0_configs_modules_unchanged': True, 'M16_already_exact_sealed_after_bytes': True,
        'binary_binding': 'MISSING; neither 909d nor the cache-only v9 binary is accepted',
        'required_next': 'Receive exact integrated new binary and immutable BUILD/structure/narrow-RACE Go maps; validate every native source byte; keep original full-Go/vet/public suites for the single run-all window',
        'native_E2E': 'NOT_RUN'})
    (target / 'HANDOFF.md').write_text(
        '# v9组合源码离线摄入\n\n882文件ZIP已完整逐字节核验，SHA `'+sha(archive)+'`。'
        '相对909d构建源恰为v9三文件与M16两文件，相对旧已准备881源仅v9三文件。M16已经是原封存after字节，不再次套补丁。'
        'M7/M0/配置/模块依赖字节保持；Go/模块文件共'+str(len(go))+'项。\n\n'
        '**尚无此组合新binary/BUILD/结构/窄race，原生E2E NOT_RUN。** 不使用909d或缓存单线v9二进制替代。'
        '新构建须与本源码完整Go图逐项相同；若构建后源码有变更，另行新版本摄入，不覆盖本冻结。'
        '本线不在窗口外编译，收到精确新封存与有效票/续工后才执行原始run-all。'
        'P1/P2/P4/SDK/配置/关闭表模板与旧准备保留在../combined-answer-01；不将其未实跑表当作新组合通过。\n', encoding='utf-8')
    print(json.dumps({'target': str(target), 'source_files': len(files), 'Go_and_module_files': len(go),
                      'delta_from_909d': len(changed), 'native_binary': 'MISSING', 'E2E': 'NOT_RUN'}, ensure_ascii=True))


if __name__ == '__main__':
    main()
