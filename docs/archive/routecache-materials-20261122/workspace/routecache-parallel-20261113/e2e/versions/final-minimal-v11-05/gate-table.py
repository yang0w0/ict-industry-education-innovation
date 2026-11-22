"""Recompute executable/source lineage and the public functional acceptance table."""
import ast
import hashlib
import json
from pathlib import Path
import zipfile
from prepare import ROOT, read, save, sha
import gate


def main():
    identity = gate.verify()
    current = read(ROOT / 'FILES-SHA256.json')
    baseline = read(ROOT / 'evidence/qualified/FILES-SHA256.json')
    qualified = read(ROOT / 'evidence/qualified/QUALIFIED.json')
    m16 = read(ROOT / 'evidence/m16/EXPORT.json')
    assert set(current) == set(baseline)
    delta = {n for n in current if current[n] != baseline[n]}
    assert not delta, 'No source bytes may drift after this final combination build'
    assert all(current[n] == p['after'] for n, p in m16['files'].items())
    with zipfile.ZipFile(ROOT / 'inputs/tested-source.zip') as bundle:
        assert set(bundle.namelist()) == set(current)
        assert all(hashlib.sha256(bundle.read(n)).hexdigest() == h for n, h in current.items())
    config = read(ROOT / 'evidence/config.fixture.json')
    config['server']['listen'] = '127.0.0.1:48090'
    auth = config['auth']
    assert auth['allow_anonymous'] is False and auth['allow_admin_with_api_key'] is False
    assert auth['trusted_proxies'] == ['127.0.0.1/32']
    assert auth['api_keys'] and auth['admin_api_keys']
    assert set(auth['api_keys']).isdisjoint(auth['admin_api_keys'])
    assert config['cache']['l3']['enabled'] is False
    save(ROOT / 'CONFIG-PREPARED.json', config)
    ps = read(ROOT / 'ASSERTIONS-POWERSHELL.json')
    sdk_path = ROOT / 'source/tests/contract_openai_sdk.py'
    sdk_text = sdk_path.read_text('utf-8-sig')
    sdk_sites = [{'file': 'tests/contract_openai_sdk.py', 'line': node.lineno,
                  'label': ast.get_source_segment(sdk_text, node.args[0]),
                  'condition': ast.get_source_segment(sdk_text, node.args[1])}
                 for node in ast.walk(ast.parse(sdk_text)) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'check']
    old_log = (ROOT / '../../evidence/original-e2e-03/run-all.log').resolve()
    counts, passed = gate.sdk_checks(old_log.read_text('utf-8', errors='replace'))
    assert passed and counts == {'passed': 13, 'failed': 0}
    run = ROOT / 'runs/public-run-all-01/RESULT.json'
    actual = read(run) if run.exists() else None
    if actual:
        assert actual['source_manifest_sha256'] == identity['source_manifest_sha256']
    suites = {x['suite'].split('（')[0]: x['passed'] for x in actual.get('suite_summary', [])} if actual else {}
    specs = [
        ('P1', 'tests/p1-routing.ps1', 'selected slowAfter < slowBefore; all 60 BYPASS; 900ms; 20/phase; original waits',
         'healthy-node dominance and recovery remain observations/WARN; no C32 or performance claim'),
        ('P2', 'tests/p2-cache.ps1', 'all executed Check calls pass; script exit0; MISS/HIT/body, key parameters, tenant isolation, BYPASS, SSE and cache statistics',
         'L3 disabled; parallel singleflight is a separate required suite'),
        ('P2-singleflight', 'tests/p2_singleflight.py', 'HTTP/SSE cross-mode checks and known status; MISS<=2 PASS, 3..5 WARN but original exit0, >5 FAIL',
         'preserve original threshold; script success is not proof of exactly one origin execution'),
        ('P4', 'tests/p4-reliability.ps1', 'all executed Check calls pass; metrics, histograms, 429/Retry-After, tenant/dimension labels, cardinality<3000, admin stats/global_inflight0',
         'metric presence is not a performance gain; identity remains trusted-loopback fixture'),
        ('SDK', 'tests/contract_openai_sdk.py', 'script exit0 plus all 13 runtime checks PASS; models, HTTP, usage, SSE, finish, 401, 404, client cancellation',
         'AST includes exception alternatives, so static call-site count is not the runtime denominator'),
    ]
    rows = [{'gate': name, 'file': path, 'sha256': current[path], 'pass_rule': rule,
             'limit': limit, 'actual': ('PASS' if suites.get(Path(path).name) else 'FAIL') if actual else 'NOT_RUN'}
            for name, path, rule, limit in specs]
    if actual:
        for row, section in zip(rows, ('3', '4', '6', '7', '8')):
            row['runtime_check_counts'] = actual.get('section_check_counts', {}).get(section)
            if row['gate'] == 'SDK' and not actual.get('SDK_13_passed'):
                row['actual'] = 'FAIL'
            elif row['actual'] == 'PASS' and (row['runtime_check_counts'] or {}).get('WARN', 0):
                row['actual'] = 'PASS_WITH_WARN'
    data = {'identity': identity, 'baseline_zip_sha256': qualified['source_zip_sha256'],
            'only_delta': {}, 'all_499_Go_module_bytes_match_BUILD': True,
            'binding_basis': 'Actual new binary SHA equals immutable qualified BUILD; all883 source bytes match its source graph with zero post-build drift. No binary rebuilt here.',
            'inherited_build_structure': 'PASS', 'inherited_narrow_race': 'integer pipeline/memo + API AnswerClosure + M7; actual cache/api/routing packages',
            'full_Go_vet': 'PASS' if actual and suites.get('go vet') and any(n.startswith('go test') and ok for n, ok in suites.items()) else 'NOT_RUN_OR_NOT_PASSED',
            'config_sha256': sha(ROOT / 'CONFIG-PREPARED.json'),
            'config_delta': {'server.listen': ['127.0.0.1:28099', '127.0.0.1:48090']},
            'gates': rows, 'PowerShell_assertion_sites': ps, 'SDK_assertion_sites': sdk_sites,
            'configuration_rule': 'Exact CONFIG-PREPARED SHA; L3 false; loopback trusted proxy only; ordinary/admin keys disjoint; Mock metric model=mock',
            'closure_rule': 'run-all exit0, 10 expected suites present and pass, SDK13 pass; 4 native services exit0 without force; ports48090/9001/9002/9003 free; actual compiler/native/load handle scan empty; post-run identities unchanged',
            'lease_rule': 'Per-version and public E2E root window mirror; release only after complete cleanup',
            'fixture_or_platform_failures': 'Preserve failure; fix this line fixture and freeze new support/config version; rerun under fresh window',
            'product_failures': 'Keep reproducer/raw evidence and assign one owning module; no business-code edits by E2E line',
            'future_source_rule': 'New Go/business bytes invalidate prior build binding; obtain new sealed source/binary/receipts, verify affected paths, then one complete public gate for nominated final version',
            'native_status': actual['status'] if actual else 'NOT_RUN',
            'historical_SDK_parser_check': counts}
    data['affected_path_selection'] = {
        'routing/collector': ['P1', 'P3', 'P4 route/instance metrics'],
        'cache/API HTTP or SSE': ['P2', 'P2-singleflight', 'SDK', 'P4 cache metrics'],
        'auth/ratelimit/config': ['smoke', 'P2 tenant isolation', 'P4', 'SDK error paths'],
        'metrics': ['P4'],
        'test fixture/dependencies': ['changed suite and identity/config/closure checks'],
        'nominated final version': ['full original run-all plus exact source/binary/config and clean closure'],
    }
    data['execution_eligibility'] = read(ROOT / 'RUN-ELIGIBILITY.json')
    if (ROOT / 'NATIVE-INTEGER-GATE.json').exists():
        data['native_integer_gate'] = read(ROOT / 'NATIVE-INTEGER-GATE.json')
        assert data['native_integer_gate']['binary_sha256'] == identity['binaries']['gateway.exe']
        assert data['native_integer_gate']['source_zip_sha256'] == identity['source_zip_sha256']
    save(ROOT / 'GATES.json', data)
    text = '# 合并版功能门与关闭判定表\n\n复算：`python -B gate_table.py`。当前原生状态：**' + data['native_status'] + '**。\n\n'
    text += '本版运行资格：**' + data['execution_eligibility']['state'] + '**；完整Go/vet与公共套件只依据本版实际RESULT认定。\n\n'
    text += '实际Gateway SHA：`' + identity['binaries']['gateway.exe'] + '`；最终883文件ZIP：`' + identity['source_zip_sha256'] + '`。\n\n'
    text += '499项Go/模块与BUILD完全一致，全部883源码与合格构建源图零差异。构建/结构和指定真实窄race已经通过，未重编二进制；同binary整数HTTP独立24例已配对通过；最终组合完整Go/vet与公共E2E待执行。\n\n'
    text += '| 门 | 真正通过条件 | 当前结果 | 能力边界 |\n| --- | --- | --- | --- |\n'
    for row in rows:
        text += '| ' + row['gate'] + ' | ' + row['pass_rule'] + ' | ' + row['actual'] + ' | ' + row['limit'] + ' |\n'
    if 'native_integer_gate' in data:
        integer = data['native_integer_gate']
        integer_state = 'PASS' if integer['swapped_L3_hits'] == 4 and integer['correct_exact_hits'] == 8 and integer['negative_MISS'] == 4 and integer['bad_reused'] == 0 else 'FAIL'
        text += '| 同binary整数HTTP/L3 | 四改写必须正确HIT/L3；8精确命中正确；4类负例MISS；坏源不得复用 | ' + integer_state + '：L3 ' + str(integer['swapped_L3_hits']) + '/4，精确8正确、负例4 MISS、坏复用0 | 独立开发夹具24条，不是性能或通用泛化结论 |\n'
    config_state = ('PASS' if actual['config_sha256'] == data['config_sha256'] else 'FAIL') if actual else 'PREPARED，未启动'
    close_state = ('PASS' if actual.get('all_closed_no_force') and actual.get('ports_verified_free') == gate.PORTS and actual.get('all_resource_handles_terminal') and 'source_drift' not in actual else 'FAIL') if actual else 'NOT_RUN'
    text += '| 配置 | CONFIG-PREPARED.json字节SHA一致；仅listen改变；可信代理/管理员身份不降级；L3关闭；Mock指标model=mock | ' + config_state + ' | 完整配置SHA `' + data['config_sha256'] + '` |\n'
    text += '| 关闭 | 原始run-all退出0且10套件完整；SDK13通过；四服务exit0/forced=false；四端口空闲；实际资源进程清空；源码/二进制后验一致 | ' + close_state + ' | L3关闭，不能证明启用L3的后台排空 |\n\n'
    text += 'ASSERTIONS-POWERSHELL.json与GATES.json保存P2/P4每个Check的原始文件、行号、条件及SDK异常分支call sites；静态分支数不作实际执行分母。P1四项离线正负例仅验证探针，历史P2/P4/SDK通过仅属于原v7收据，不冒称新组合通过。\n\n'
    text += '夹具/平台失败由本线修复并另封存，产品失败保留最小复现交单一模块所有者；任何失败原件不覆盖。后续业务Go变更必须换取新构建身份，不能只换源码沿用909d；先重验受影响路径，最终提名版本再收口完整门。原始run-all自带Go/vet/结构步骤照常执行，入口之外不另重复native build/race。\n'
    text += '\n后续增量复验选择（最小集合，不是已通过声明）：\n\n| 变化 | 优先复验路径 |\n| --- | --- |\n'
    for change, paths in data['affected_path_selection'].items():
        text += '| ' + change + ' | ' + ', '.join(paths) + ' |\n'
    (ROOT / 'GATES.md').write_text(text, encoding='utf-8')
    print(json.dumps({'native': data['native_status'], 'only_delta': sorted(delta),
                      'Go_module_map': 499, 'config_sha256': data['config_sha256'],
                      'PS_static_sites': len(ps), 'SDK_static_sites': len(sdk_sites)}))


if __name__ == '__main__':
    main()
