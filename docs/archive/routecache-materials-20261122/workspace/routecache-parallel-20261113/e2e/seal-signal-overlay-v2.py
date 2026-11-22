"""Static-only seal of exactly three test files; not a Go syntax/runtime check."""
import difflib
import json
from pathlib import Path
import re
import zipfile
import hashlib
from prepare import ROOT, read, save, sha


def lexical_check(path):
    s = path.read_text('utf-8-sig')
    stack, i, line = [], 0, 1
    while i < len(s):
        c = s[i]
        if c == '\n':
            line += 1
            i += 1
            continue
        if s.startswith('//', i):
            end = s.find('\n', i)
            i = len(s) if end < 0 else end
            continue
        if s.startswith('/*', i):
            end = s.find('*/', i + 2)
            assert end >= 0, (path, line, 'comment')
            line += s[i:end+2].count('\n')
            i = end + 2
            continue
        if c in '\"\'`':
            quote, start = c, line
            i += 1
            while i < len(s):
                if s[i] == '\n':
                    line += 1
                if s[i] == quote:
                    i += 1
                    break
                i += 2 if quote != '`' and s[i] == '\\' else 1
            else:
                raise AssertionError((path, start, 'string'))
            continue
        if c in '([{':
            stack.append((c, line))
        elif c in ')]}':
            assert stack and {'(': ')', '[': ']', '{': '}'}[stack[-1][0]] == c, (path, line, stack[-1:])
            stack.pop()
        i += 1
    assert not stack, (path, stack)
    imports = re.search(r'import \((.*?)\n\)', s, re.S).group(1)
    for imported in re.findall(r'"([^"]+)"', imports):
        assert re.search(r'\b' + re.escape(imported.split('/')[-1]) + r'\.', s), imported
    return {'lexical_delimiters': 'PASS', 'imports_have_uses': True, 'Go_parse_compile_gofmt': 'NOT_RUN', 'lines': len(s.splitlines())}


def main():
    out = ROOT / 'audits/drain-B-signal-overlay-02'
    assert not (out / 'EXPORT.json').exists()
    inputs = read(out / 'INPUTS.json')
    names = set(inputs['base_files'])
    assert len(names) == 3 and all(n.startswith('cmd/gateway/semantic_shutdown_drain_e2e_') and n.endswith('_test.go') for n in names)
    actual = {p.relative_to(out / 'source').as_posix() for p in (out / 'source').rglob('*') if p.is_file()}
    assert actual == names
    checks, changed, patch = {}, {}, ''
    for name in sorted(names):
        original = out / 'base' / name
        current = out / 'source' / name
        assert sha(original) == inputs['base_files'][name]['before_sha256']
        checks[name] = lexical_check(current)
        changed[name] = {'before': sha(original), 'after': sha(current)}
        assert changed[name]['before'] != changed[name]['after']
        before = original.read_text('utf-8-sig').splitlines(keepends=True)
        after = current.read_text('utf-8-sig').splitlines(keepends=True)
        patch += ''.join(difflib.unified_diff(before, after, fromfile='a/' + name, tofile='b/' + name))
    common = (out / 'source/cmd/gateway/semantic_shutdown_drain_e2e_test.go').read_text('utf-8')
    for text in ('"query_budget_ms":              1000', '"threshold": 0.7, "margin": 0.06', '"-semantic-shutdown-drain", "8s"',
                 '"success", "embedding503", "put503", "total_budget_timeout"', '"semantic_shutdown_drain_requested"',
                 '"profile_failures_at_request"', '"profile_failures_during_drain"', '900*time.Millisecond'):
        assert text in common, text
    assert 'case <-time.After(15 * time.Second)' not in common
    assert 'pending, _ :=' not in common and 'actAfter, _ :=' not in common
    assert 'gwCmd.ProcessState == nil' not in common
    interfaces = {'required_product': 'Root v12 B, not A; profile failure counter + accepted pending ledger + requested event',
        'requested_event': {'name': 'semantic_shutdown_drain_requested', 'when': 'Exactly once after valid first RequestSemanticDrain snapshot, before waiting worker.done',
            'fields': {'drain_budget_ms': 'integer8000', 'queued_tasks_at_request': 'nonnegative integer, fixture requires>0', 'active_work_at_request': 'nonnegative integer, fixture requires>0', 'profile_failures_at_request': 'nonnegative integer, fixture requires0'}},
        'final_ack': {'success': 'drained1/failed0, exit0; strict booleans; budget8000; finite0<=elapsed<=8000; pending0/active0; profile_failures_during_drain0',
            'dependency_failure': 'failed1/drained0, nonzero positive exit; worker_joinedtrue; pending0/active0; profile_failures_during_drain>0; actual fake HTTP503 observed',
            'timeout': 'failed1/drained0, nonzero positive exit; worker_joinedfalse; unobserved pending/active/profile_failures explicit null; original8000ms exhausted, external process stop<=10s'},
        'debug': 'Business-key GET/debug/cache: semantic_l3.stage1_index ready/entries; stores/failures/dropped_profiles; rpc.background.embedding and rpc.lookup.embedding',
        'backlog_proof': 'Empty ready index; 12 completed unique origin MISS; held mock embed and actual background RPC>0, lookup embedding0, stores/failures/dropped0; requested event confirms pending>0 and active>0',
        'frozen_fixture': {'requests': 12, 'query_budget_ms': 1000, 'score_threshold': 0.7, 'score_margin': 0.06, 'embedding_timeout_ms': 2000, 'semantic_shutdown_drain_ms': 8000, 'external_process_grace_ms': 2000},
        'optional_environment': {'MAAS_DRAIN_E2E_GATEWAY': 'Preferred absolute prebuilt binary; legacy MAAS_GATEWAY_TEST_BINARY fallback', 'MAAS_DRAIN_E2E_GATEWAY_SHA256': 'Optional expected binary SHA; omission records expected_SHA_verified=false', 'MAAS_DRAIN_E2E_ARTIFACTS': 'Preferred persistent artifact directory; legacy MAAS_GATEWAY_ARTIFACTS_ROOT fallback; unset preserves os.MkdirTemp directory', 'MAAS_DRAIN_E2E_SOURCE_MANIFEST': 'Optional absolute flat source FILES/GO SHA map, copied and production-Go/module compared; it does not itself prove binary-to-source build binding'},
        'build_fallback': 'Single bounded build shared by four sequential subtests, exact parent runtime GOROOT toolchain; trimpath/buildvcs=false/mod=readonly; record SHA/GoVersion/actual child -race setting',
        'source_audit': 'Current all-Go/module map before/after intake and after each case, retained exact JSON SHA; optional provided source map production differences retained, legacy prebuilt mismatch is not hidden or rejected',
        'platform': 'Windows hidden private console CTRL_BREAK bounded helper + actual Wait; explicit Unix GOOS SIGTERM helper; no cross-platform compile/runtime verified'}
    save(out / 'REQUIRES.json', interfaces)
    validation = {'status': 'STATIC_ONLY', 'files': checks, 'exact_test_only_files': 3, 'production_files_edited': 0,
        'fixture_invariants_checked': True, 'Go_native_race_run_all_24': 'NOT_RUN by explicit instruction',
        'limits': ['Lexical delimiter/import-use checks are not a Go parser, gofmt, build or runtime validation',
            'Mock proves twelve distinct valid point submissions, not full answer payload semantics or real Qdrant durability',
            'go test -race parent does not automatically instrument a non-race injected/fallback gateway; actual child build setting is recorded',
            'Rejected work/Reset/cancel tests remain Root M8 responsibility; not duplicated here'],
        'v11_receipt_sha256_unchanged': sha(ROOT / 'versions/final-minimal-v11-05/FINAL-RECEIPT.json')}
    assert validation['v11_receipt_sha256_unchanged'] == '6567c9c8742fb7206a590e10fc091f233f0637f12fee72d0fff3fb65e151cc06'
    save(out / 'VALIDATION.json', validation)
    (out / 'test-only.patch').write_text(patch, encoding='utf-8')
    archive = out / 'source-delta.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in sorted(names):
            bundle.write(out / 'source' / name, name)
    with zipfile.ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == names and bundle.testzip() is None
        assert all(hashlib.sha256(bundle.read(n)).hexdigest() == changed[n]['after'] for n in names)
    save(out / 'EXPORT.json', {'status': 'TEST_ONLY_OVERLAY_STATIC_READY_NOT_COMPILED_OR_RUN',
        'source_delta_zip_sha256': sha(archive), 'patch_sha256': sha(out / 'test-only.patch'), 'changed_files': changed,
        'basis': 'Root private v12 B three-test snapshot; before main52a7 differs from original B only documented config/elapsed/failure checks',
        'input_manifest_sha256': sha(out / 'INPUTS.json'), 'requires_sha256': sha(out / 'REQUIRES.json'), 'validation_sha256': sha(out / 'VALIDATION.json'),
        'production_modified': False, 'only_private_test_copies_written': True,
        'root_files_currently_equal_before': {n: sha(Path(inputs['base_files'][n]['original'])) == changed[n]['before'] for n in names},
        'runtime': 'NOT_RUN; new source/binary/window binding required; existing v11 public gate unchanged'})
    prompt = ('请由Root只读核验 ' + str(out / 'EXPORT.json') + '、FILES-SHA256.json和ZIP精确3个*_test.go，先逐文件核before SHA；不强覆盖已漂移文件。只在自己的私有B候选摄入此test-only overlay，不叠A，不改既有v11/19aa。\n'
        '接口要求见REQUIRES.json：首快照后恰一次semantic_shutdown_drain_requested（queued/active/profile_failures基线），最终profile_failures_during_drain，以及GET/debug/cache既有stage1_index/RPC。query1000、score0.7/0.06、Embedding2000与总8s均保持；错误和900ms延时只在首快照事件后注入。四场景为success、embedding503、put503、total_budget_timeout。\n'
        '当前没有Go/gofmt/编译/真实signal/race通过声明。Root核心复审完成并取得明确有效窄窗后，先gofmt这三份测试并冻结格式化后的实际新Go源图/after SHA，再按Root已验证的Windows真实race工具链/ASCII alias/必要ldflags运行cmd/gateway、-run=^TestGatewaySemanticShutdownDrainsBacklogOnSignal$、-count=1、-timeout=180s、-v。该单一入口顺序执行四种真实signal场景，不重复run-all或整数24。\n'
        '优先设置MAAS_DRAIN_E2E_GATEWAY及MAAS_DRAIN_E2E_GATEWAY_SHA256（兼容旧MAAS_GATEWAY_TEST_BINARY/SHA）；或同源一次有界构建。MAAS_DRAIN_E2E_ARTIFACTS为持久输出根，兼容旧MAAS_GATEWAY_ARTIFACTS_ROOT，均未设也保留系统临时原件。可给MAAS_DRAIN_E2E_SOURCE_MANIFEST平面SHA映射做源对照；运行测试的当前Go图前后均保存校验，预建旧binary与当前源不匹配时如实记diff，不能据提供的map单独冒称binary/源构建绑定。父race不冒充子gateway-race，查child_gateway_race。\n'
        '正例需drained1/failed0、exit0、严格typed8000与elapsed<=8000、全true标记、pending/active/profile失败0、12unique/12points；两503反例需实际503、failed1/drained0、nonzero、profile失败增量>0；总超时反例需原8s耗尽、未知终态null、nonzero而非强杀成功。全部要求实际Wait/helper reap，强杀/输出损坏/缺失重复ack均失败。保存新成功和所有失败source/binary/日志SHA、退出码/计数；拒新/Reset/cancel由Root原M8定向覆盖，本overlay不重复。此提示词本身不新增窗口或运行权限。\n')
    (out / 'NEXT-STEP-PROMPT.txt').write_text(prompt, encoding='utf-8')
    manifest = {p.relative_to(out).as_posix(): sha(p) for p in out.rglob('*') if p.is_file()}
    save(out / 'FILES-SHA256.json', manifest)
    assert all(sha(out / n) == h for n, h in manifest.items())
    print(json.dumps({'ZIP_sha256': sha(archive), 'EXPORT_sha256': sha(out / 'EXPORT.json'), 'manifest_sha256': sha(out / 'FILES-SHA256.json'), 'files_changed': 3, 'runtime': 'NOT_RUN'}))


if __name__ == '__main__':
    main()
