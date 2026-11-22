"""Publish exact non-running intake and its single original-run-all request."""
import json
import shutil
import time
from datetime import datetime
from prepare import ROOT, read, save, sha


def main():
    v = ROOT / 'versions/final-minimal-v11-05'
    f = read(v / 'SOURCE-FROZEN.json')
    assert f['source_zip_sha256'] == '19aa363e39ae6f3fe3fc8e27f64799022147b7590a0979b9d2974776810680b4'
    previous = v / 'evidence/previous-root-status'
    previous.mkdir(exist_ok=False)
    for name in ('TASK-STATE.json', 'HANDOFF.md', 'WINDOW-REQUEST.md', 'WINDOW-GRANT-TEMPLATE.json', 'CANDIDATE-SELECTION.json', 'performance-window.json'):
        if (ROOT / name).exists():
            shutil.copyfile(ROOT / name, previous / name)
    request = ('# 最终最小v11：唯一原始run-all窗口请求\n\n'
        'owner_thread: 01a1d356-9a61-7e83-856d-6fbbf3f7fe90\n'
        'version: versions/final-minimal-v11-05\n'
        'source ZIP: ' + f['source_zip_sha256'] + '\n'
        'private source manifest: ' + f['source_manifest_sha256'] + '\n'
        'gateway: ' + f['binaries']['gateway.exe'] + '\n'
        'mock: ' + f['binaries']['mock-backend.exe'] + '\n\n'
        '883文件/499 Go与模块全部匹配最终合格BUILD源图；cache/api/routing限定真实race已过。原生整数24条复用同生产字节、重建同binary的既有运行，独立旧新配对25/25 PASS；旧v10失败原件保留，不重发24条。\n\n'
        '仅执行一次私有副本原始tests/run-all.ps1，包含结构/fullGo/vet/smoke/P1/P2/P3/singleflight/P4/SDK。入口外不重复native build/race；不跑benchmark/性能。完整既有JSON仅listen→48090，L3关闭；Mock端口9001/9002/9003。SDK17包1357文件私有冻结，解释器只读复用。\n\n'
        '需要缓存负责人有效单次E2E票+明确续工。票绑定上述身份与本请求SHA；所有同机窗口实际释放、编译/native/load进程清空、端口可绑定后才开始。结束四服务exit0/unforced、端口空闲、源/binary后验一致后归还。完整日志/退出码/警告/失败保留，公共工程通过不作为正式性能准入。\n')
    (v / 'WINDOW-REQUEST.md').write_text(request, encoding='utf-8')
    template = {'state': 'TEMPLATE_ONLY', 'owner_thread': '01a1d356-9a61-7e83-856d-6fbbf3f7fe90',
        'granted_by_thread': '01a1d1f8-f6c1-7b43-888b-d54d3aba4a66', 'single_use': True,
        'scope': 'e2e unique original tests/run-all.ps1 with fullGo/vet/SDK/all suites; no performance',
        'source_zip_sha256': f['source_zip_sha256'], 'source_manifest_sha256': f['source_manifest_sha256'],
        'gateway_sha256': f['binaries']['gateway.exe'], 'binaries': f['binaries'],
        'request_path': str(v / 'WINDOW-REQUEST.md'), 'request_sha256': sha(v / 'WINDOW-REQUEST.md'),
        'not_before_unix': 0, 'expires_unix': 0,
        'issue_rule': 'Cache owner sets GRANTED and actual valid times, then sends explicit continuation with ticket path/SHA; template alone is not authority'}
    save(v / 'CACHE-TICKET-TEMPLATE.json', template)
    for name in ('WINDOW-REQUEST.md',):
        shutil.copyfile(v / name, ROOT / name)
    save(ROOT / 'WINDOW-GRANT-TEMPLATE.json', template)
    state = {'stage': 'QUALIFIED_FINAL_MINIMAL_V11_WAIT_E2E_TICKET', 'current_version': 'versions/final-minimal-v11-05',
        **f, 'native_integer_gate': 'PASS_SAME_BINARY_24_AND_25_PAIRED_CHECKS',
        'public_original_run_all': 'NOT_RUN', 'full_Go_vet_final_composition': 'NOT_RUN',
        'SDK_imports': 'See per-version SDK-VERIFIED.json', 'owners_read_only': True,
        'run_eligibility': 'BOUND_WAIT_E2E_TICKET', 'request_sha256': template['request_sha256'],
        'updated_at': datetime.now().astimezone().isoformat(),
        'required_next': 'Cache owner valid bound E2E ticket and explicit continuation; then exact original run-all once'}
    save(ROOT / 'TASK-STATE.json', state)
    save(ROOT / 'CANDIDATE-SELECTION.json', state)
    save(ROOT / 'performance-window.json', {'state': 'RELEASED', 'thread_id': template['owner_thread'],
        'current_version': state['current_version'], 'phase': 'Offline intake only; waiting valid E2E ticket', 'updated_unix': time.time()})
    handoff = ('# 最小v11待执行最终公共门\n\n'
        '当前唯一提名版本：versions/final-minimal-v11-05。883文件ZIP `' + f['source_zip_sha256'] + '`；私有manifest `' + f['source_manifest_sha256'] + '`；gateway `' + f['binaries']['gateway.exe'] + '`。\n\n'
        'BUILD/结构与限定真实Windows race(source499、Go497)全图匹配，883源字节零漂移。原生整数24条与生产源码和重建binary完全一致；独立25项旧新配对PASS：4/4 L3正确、8精确正确、4负例MISS、坏复用0、严格关闭。旧v10同夹具L3 0/4失败保留原件。四闭合开发题不证明通用泛化或性能。\n\n'
        '最终组合原始run-all/fullGo/vet/SDK运行NOT_RUN。当前只读准备，缓存负责人签有效票+明确续工后方执行一次。路径/源/binary/SDK/配置/窗口/资源/端口后验全部保留；gate.py与GATES.md给出实际门及边界。任何失败不掩盖，业务产品缺陷只交单一所有者，本线仅改私有测试支持副本。\n')
    (ROOT / 'HANDOFF.md').write_text(handoff, encoding='utf-8')
    (v / 'HANDOFF.md').write_text(handoff, encoding='utf-8')
    print(json.dumps({'version': str(v), 'manifest': f['source_manifest_sha256'], 'request_sha256': template['request_sha256'], 'template_sha256': sha(v / 'CACHE-TICKET-TEMPLATE.json')}))


if __name__ == '__main__':
    main()
