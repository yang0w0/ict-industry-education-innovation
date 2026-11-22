"""Seal the completed gate, raw observations and copy-ready receiving prompt."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
import zipfile
from prepare import ROOT, read, save, sha, copy_verified


def main():
    v = ROOT / 'versions/final-minimal-v11-05'
    out = v / 'runs/public-run-all-01'
    result = read(out / 'RESULT.json')
    monitor = read(out / 'resource-overlap-observations.json')
    frozen = read(v / 'SOURCE-FROZEN.json')
    returned = read(v / 'WINDOW-RETURN.json')
    assert result['functional_gate_passed'] and result['exit_code'] == 0
    assert result['all_expected_suites_passed'] and result['SDK_checks'] == {'passed': 13, 'failed': 0}
    assert result['all_closed_no_force'] and result['all_resource_handles_terminal']
    assert all(x == {'PASS': n, 'FAIL': 0, 'WARN': 0} for x, n in zip(result['section_check_counts'].values(), (0, 13, 4, 15, 10, 6, 18, 13)))
    assert returned['RESULT_sha256'] == sha(out / 'RESULT.json')
    assert monitor['complete'] and not monitor['errors'] and not monitor['foreign_native_observed']
    assert not monitor['samples'][-1]['resources']
    source = read(v / 'FILES-SHA256.json')
    assert {p.relative_to(v / 'source').as_posix(): sha(p) for p in (v / 'source').rglob('*') if p.is_file()} == source
    assert all(sha(v / 'bin' / n) == h for n, h in frozen['binaries'].items())
    raw = {p.relative_to(out).as_posix(): sha(p) for p in out.rglob('*') if p.is_file()}
    assert 'RAW-SHA256.json' not in raw
    save(out / 'RAW-SHA256.json', raw)
    delivery = v / 'handoff/public-gate-v11-01'
    assert not delivery.exists()
    delivery.mkdir(parents=True)
    archive = delivery / 'raw-evidence.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in sorted(raw):
            assert sha(out / name) == raw[name]
            bundle.write(out / name, name)
        bundle.write(out / 'RAW-SHA256.json', 'RAW-SHA256.json')
    with zipfile.ZipFile(archive) as bundle:
        assert bundle.testzip() is None
        for name, expected in raw.items():
            assert hashlib.sha256(bundle.read(name)).hexdigest() == expected
    log = (out / 'run-all.log').read_text('utf-8', errors='replace')
    go_packages = re.findall(r'^ok\s+(\S+)\s+(\d+(?:\.\d+)?s)', log, re.MULTILINE)
    canonical_suites = ['structure', 'go vet', 'go test', 'smoke', 'P1', 'P2', 'P3', 'singleflight', 'P4', 'SDK']
    receipt = {'status': 'FUNCTIONAL_PASS', 'version': v.name, **frozen,
        'RESULT_sha256': sha(out / 'RESULT.json'), 'raw_log_sha256': raw['run-all.log'],
        'raw_manifest_sha256': sha(out / 'RAW-SHA256.json'), 'raw_archive_sha256': sha(archive),
        'raw_files': len(raw), 'original_run_all_invocations': 1, 'exit_code': result['exit_code'],
        'seconds': result['seconds'], 'suites': dict.fromkeys(canonical_suites, 'PASS'),
        'Go_package_results': [{'package': n, 'elapsed': elapsed} for n, elapsed in go_packages],
        'runtime_checks': {'PASS': 79, 'FAIL': 0, 'WARN': 0}, 'SDK_checks': result['SDK_checks'],
        'config_sha256': result['config_sha256'], 'closures': result['closures'],
        'ports_free': result['ports_verified_free'], 'all_native_resource_handles_terminal': True,
        'all_source_files_exact_after_run': True, 'all_binaries_exact_after_run': True,
        'native24': read(v / 'NATIVE-INTEGER-GATE.json'),
        'monitor': {'samples': len(monitor['samples']), 'started_unix': monitor['started_unix'],
            'foreign_native_observed': False, 'errors': 0, 'scope': 'Periodic CIM observations plus actual pre/post checks; not continuous telemetry'},
        'history_preserved': ['v10 native same-fixture L3 0/4 failure', 'pre-ticket output-directory support failure with zero original run-all invocations'],
        'limits': ['Public compatibility fixture uses three Mock backends and L3 disabled',
            'Native24 covers four closed development integer tasks on identical production bytes/rebuilt binary',
            'No performance, real model, broad heldout generalization or formal performance admission claim'],
        'window_return_sha256': sha(v / 'WINDOW-RETURN.json'), 'sealed_unix': time.time()}
    save(v / 'FINAL-RECEIPT.json', receipt)
    save(v / 'RUN-ELIGIBILITY.json', {'state': 'COMPLETE_DO_NOT_RERUN', 'original_run_all_invocations': 1,
        'RESULT_sha256': receipt['RESULT_sha256'], 'reason': 'Original final public gate completed; ticket consumed once'})
    prompt = ('请只读接收并核验本E2E最终交付：\n'
        + str(delivery) + '\n\n'
        '先校验BUNDLE-SHA256.json及EXPORT.json引用的原始source ZIP/两binary/RESULT/窗口归还SHA，再打开raw-evidence.zip逐项对照RAW-SHA256.json。核对最终883/499源图、BUILD与限定三包真race，唯一原始run-all退出0、10套件PASS、SDK13/13、79条检查0失败0警告；四服务exit0/unforced、Go/native终态、四端口空闲及883源/两binary后验一致。核验旧新24条25项配对PASS与同生产字节/重建同binary复用依据；旧v10 L3 0/4与消费前支持失败均保留。\n\n'
        '在已有任务授权范围内，把工程功能状态更新为本精确source/binary通过；保留三Mock/L3关闭公共夹具、四闭合开发题、周期监测等边界。性能、真实模型、广泛heldout和正式性能准入仍未由此证明。本线窗口已归还；不要重复本run-all、build、race或24条。下一性能/泛化工作若属于你已有任务，应另按缓存调度取得有效窗口与独立协议，不沿用此单次票。此提示词本身不授予发布、主线修改或额外负载权限。\n')
    (v / 'NEXT-STEP-PROMPT.txt').write_text(prompt, encoding='utf-8')
    text = ('# 最小v11端到端功能门完成\n\n'
        '唯一提名版本：`versions/final-minimal-v11-05`。最终883文件ZIP `' + frozen['source_zip_sha256'] + '`；私有manifest `' + frozen['source_manifest_sha256'] + '`（内容等于路由原4774映射，JSON序列化SHA不同）。Gateway `' + frozen['binaries']['gateway.exe'] + '`；Mock `' + frozen['binaries']['mock-backend.exe'] + '`。\n\n'
        '原始`tests/run-all.ps1`只调用一次：退出0，245.11秒，结构/vet/fullGo/smoke/P1/P2/P3/singleflight/P4/SDK共10套件PASS；79条运行检查PASS，0 FAIL、0 WARN，SDK13/13。Go回归为CGO关闭的完整17个有测试包，继承精确497 Go图上的cache/API/routing限定真实Windows race，不冒称全包race。\n\n'
        '本版883源与499 Go/模块全部匹配合格构建源图；测试后883源全图及两binary完全一致。公共完整JSON SHA `' + result['config_sha256'] + '`，仅listen改48090，可信代理/管理员边界不降级，公共夹具L3关闭。四个本线服务exit0/unforced；控制器、Go/native子进程终态，48090/9001/9002/9003可绑定，实际窗口已RELEASED。开始/结束真实CIM及中途31次周期观测未观察到外部native，周期监测不是连续遥测。\n\n'
        '独立整数HTTP24条以完全相同生产Go/module与重建同binary复用既有运行，未重发：25项旧新配对PASS，L3改写4/4、精确8正确、负例4 MISS、坏复用0及严格关闭。旧v10同夹具L3 0/4失败保留。启动前私有支持脚本缺runs父目录曾exit1，当时票未消费、原始入口调用0；修正parents=True后才消耗单次票并执行此次完整门，前版脚本与失败收据均保留。\n\n'
        '权威`FINAL-RECEIPT.json`、`WINDOW-RETURN.json`、`GATES.md/json`与`runs/public-run-all-01/RESULT.json`均在本版。原始RESULT SHA `' + receipt['RESULT_sha256'] + '`；run-all原始字节SHA `' + raw['run-all.log'] + '`。原始24项输出/服务日志/闭环/观察打入`handoff/public-gate-v11-01/raw-evidence.zip`，逐项RAW-SHA256并解包核验。完整可复制接收步骤见`NEXT-STEP-PROMPT.txt`。\n\n'
        '**工程功能PASS；性能、真实模型、广泛heldout泛化和正式性能准入仍未由此证明。** 当前窗口与票已经归还/消费，不再重跑本完整门。\n')
    for p in (v / 'HANDOFF.md', ROOT / 'HANDOFF.md', ROOT / 'WINDOW-READY-01.md'):
        p.write_text(text, encoding='utf-8')
    shutil.copyfile(v / 'NEXT-STEP-PROMPT.txt', ROOT / 'NEXT-STEP-PROMPT.txt')
    state = {'stage': 'FINAL_MINIMAL_V11_FUNCTIONAL_PASS', 'current_version': 'versions/final-minimal-v11-05',
        **frozen, 'public_original_run_all': 'PASS_ONCE', 'full_Go_vet_final_composition': 'PASS',
        'SDK_checks': result['SDK_checks'], 'native_integer_gate': 'PASS_SAME_BINARY_24_AND_25_PAIRED_CHECKS',
        'RESULT_sha256': receipt['RESULT_sha256'], 'window': 'RELEASED', 'run_eligibility': 'COMPLETE_DO_NOT_RERUN',
        'history_preserved': True, 'performance': 'NOT_PROVEN', 'updated_unix': time.time(),
        'next_step_prompt': 'NEXT-STEP-PROMPT.txt'}
    for p in (ROOT / 'TASK-STATE.json', ROOT / 'CANDIDATE-SELECTION.json'):
        save(p, state)
    for name in ('FINAL-RECEIPT.json', 'WINDOW-RETURN.json', 'HANDOFF.md', 'NEXT-STEP-PROMPT.txt', 'SOURCE-FROZEN.json', 'BINDING.json', 'NATIVE-INTEGER-GATE.json'):
        copy_verified(v / name, delivery / name, sha(v / name))
    save(delivery / 'EXPORT.json', {'status': 'FINAL_PUBLIC_FUNCTIONAL_PASS', 'version_root': str(v),
        'source': {'path': str(v / 'inputs/tested-source.zip'), 'sha256': frozen['source_zip_sha256']},
        'binaries': {n: {'path': str(v / 'bin' / n), 'sha256': h} for n, h in frozen['binaries'].items()},
        'source_manifest': {'path': str(v / 'FILES-SHA256.json'), 'sha256': frozen['source_manifest_sha256']},
        'qualified_source_map_sha256': '4774a9a5ed66b8d356ed8057351b383d7da66bb95f7e3858c2c0fbeb5ce592ad',
        'raw_archive_sha256': sha(archive), 'FINAL_RECEIPT_sha256': sha(v / 'FINAL-RECEIPT.json'),
        'RESULT_sha256': receipt['RESULT_sha256'], 'window_return_sha256': sha(v / 'WINDOW-RETURN.json'),
        'scope': receipt['limits'], 'public_original_run_all_invocations': 1})
    print(json.dumps({'raw_files': len(raw), 'raw_zip_sha256': sha(archive), 'receipt_sha256': sha(v / 'FINAL-RECEIPT.json'), 'export_sha256': sha(delivery / 'EXPORT.json')}))


if __name__ == '__main__':
    main()
