"""Verify and stage one exact non-running source overlay; never infer a binary."""
import argparse
import json
from pathlib import Path
from prepare import ROOT, read, save, sha, copy_verified, extract_verified


def main():
    parser = argparse.ArgumentParser()
    for name in ('delivery', 'parent', 'overlay', 'integration'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--expected-zip', required=True)
    parser.add_argument('--expected-map', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    seal = read(args.delivery / 'SEALED.json')
    overlay = read(args.overlay / 'EXPORT.json')
    parent = read(args.parent / 'FILES-SHA256.json')
    parent_seal = read(args.parent / 'SOURCE-STAGED.json')
    assert seal['status'] == 'OFFLINE_EXACT_OVERLAY_NOT_BUILT_OR_RUN'
    assert seal['source_zip_sha256'] == args.expected_zip
    assert sha(args.delivery / 'FILES-SHA256.json') == seal['file_map_sha256'] == args.expected_map
    assert seal['parent_source_zip_sha256'] == parent_seal['source_zip_sha256']
    assert seal['overlay_sha256'] == overlay['source_delta_zip_sha256'] == sha(args.overlay / 'source-delta.zip')
    assert seal['changed'] == overlay['changed_files']
    files = read(args.delivery / 'FILES-SHA256.json')
    assert len(files) == seal['source_files'] and set(parent) <= set(files)
    delta = {n for n in files if files[n] != parent.get(n)}
    assert delta == set(overlay['changed_files']) and len(delta) == 6
    for name, pair in overlay['changed_files'].items():
        assert parent.get(name) == pair['before'] and files[name] == pair['after'], name
    integration = read(args.integration)
    assert integration['source_map'] == files
    assert all(files[n] == h for n, h in parent.items() if n not in delta)
    target = (ROOT / args.out).resolve()
    assert target.is_relative_to(ROOT) and target != ROOT and not target.exists()
    target.mkdir(parents=True)
    archive = target / 'inputs/integrated-source.zip'
    copy_verified(args.delivery / 'source.zip', archive, args.expected_zip)
    extract_verified(archive, target / 'source', files)
    origins = {}
    ordinary = read(Path(overlay['memo_evidence']['ordinary']))
    race = read(Path(overlay['memo_evidence']['real_race']))
    assert all(x['exit_code'] == 0 for x in ordinary['results'] if x['name'] != 'memo-race')
    assert all(x['exit_code'] == 0 for x in race['results'])
    for receipt in (ordinary, race):
        go = {n.replace('\\', '/'): h for n, h in receipt['source_files'].items()}
        assert all(go.get(n) == pair['after'] for n, pair in overlay['changed_files'].items() if n.endswith('.go'))
    for original, name, expected in [
        (args.delivery / 'SEALED.json', 'integrated/SEALED-source-only.json', sha(args.delivery / 'SEALED.json')),
        (args.delivery / 'FILES-SHA256.json', 'integrated/FILES-SHA256.json', args.expected_map),
        (args.integration, 'integrated/INTEGRATION.json', sha(args.integration)),
        (args.overlay / 'EXPORT.json', 'memo/EXPORT.json', sha(args.overlay / 'EXPORT.json')),
        (args.overlay / 'source-delta.zip', 'memo/source-delta.zip', overlay['source_delta_zip_sha256']),
        (Path(overlay['memo_evidence']['ordinary']), 'memo/ordinary.json', overlay['memo_evidence']['ordinary_sha256']),
        (Path(overlay['memo_evidence']['real_race']), 'memo/race.json', overlay['memo_evidence']['real_race_sha256']),
    ]:
        copy_verified(original, target / 'evidence' / name, expected)
        origins[name] = {'original': str(original), 'sha256': expected}
    first_race = next(x for x in ordinary['results'] if x['name'] == 'memo-race')
    log = Path(overlay['memo_evidence']['ordinary']).parent / 'memo-race.log'
    copy_verified(log, target / 'evidence/memo/initial-race-failure.log', first_race['log_sha256'])
    go = {n: h for n, h in files.items() if n.endswith('.go') or n in ('go.mod', 'go.sum')}
    save(target / 'FILES-SHA256.json', files)
    save(target / 'GO-SHA256.json', go)
    save(target / 'RUN-ELIGIBILITY.json', {'state': 'SOURCE_ONLY_WAIT_NEW_BUILD_AND_TICKET',
         'old_binaries_rejected': ['909d combination', 'cache-only v9', 'memo-only build']})
    save(target / 'SOURCE-STAGED.json', {
        'status': 'SOURCE_ONLY_NO_NATIVE_COMBINATION_BINDING', 'source_files': len(files),
        'Go_and_module_files': len(go), 'source_zip_sha256': sha(archive),
        'input_map_sha256': args.expected_map, 'private_map_sha256': sha(target / 'FILES-SHA256.json'),
        'parent_source_zip_sha256': parent_seal['source_zip_sha256'], 'exact_delta': sorted(delta),
        'all_non_overlay_bytes_preserved': True, 'v9_guard_and_test_M16_M7_M0_configs_preserved': True,
        'origins': origins, 'upstream_ordinary_non_race_passed': 10,
        'upstream_initial_race': {'exit_code': first_race['exit_code'], 'class': 'platform_cgo_assembler_output_path',
                                'raw_log': 'evidence/memo/initial-race-failure.log'},
        'upstream_corrected_real_race_passed': True, 'overlay_Go_bytes_match_both_upstream_receipts': True,
        'combined_build_structure_race': 'NOT_RUN_OR_DELIVERED', 'public_E2E': 'NOT_RUN',
        'performance': 'UNKNOWN CPU/P99; four-query vector_search4-to1 is functional evidence only',
        'binary_binding': 'MISSING; require new combination binary and immutable BUILD/RACE maps'})
    (target / 'HANDOFF.md').write_text(
        '# v9与memo最终待测组合：仅源码摄入\n\n'+str(len(files))+'文件ZIP SHA `'+sha(archive)+'`；'
        '相对882父包恰六文件，全部before/after匹配。v9 guard/新测试、M16、M7/M0与配置均保留原字节；cache.md使用缓存根已审核的合并后after字节。Go/模块图'+str(len(go))+'项。\n\n'
        '**还无本组合binary/BUILD/结构/窄race，公共E2E NOT_RUN。** 不混用909d、单线v9或memo旧binary。'
        'memo十项非race检查通过，初次race因cgo汇编临时输出路径构建失败原件保留；后续真实race通过，两份源图均匹配五个overlay Go文件，不能视为本最终组合已验证。'
        '四查询vector_search4→1仅工程功能证据，CPU/P99未知，query memo仍默认关闭。\n\n'
        '待缓存负责人给路由前置短窗取得精确新binary/BUILD/结构/整数+memo窄race；以同binary完成整数HTTP专项后，向本E2E线签有效票与续工消息。'
        '本线再做一次原始run-all，入口之外不重复fullGo。旧881/882及所有失败保持历史未运行证据。\n', encoding='utf-8')
    print(json.dumps({'files': len(files), 'Go_and_module_files': len(go), 'exact_overlay_files': len(delta),
                      'upstream_ordinary_non_race': 'PASS10', 'corrected_race': 'PASS',
                      'combined_binary': 'MISSING', 'public_E2E': 'NOT_RUN'}))


if __name__ == '__main__':
    main()
