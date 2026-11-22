"""Publish passed native bindings without promoting pending E2E/search."""
import json
from pathlib import Path

root=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
binding=read(root/'qualified/v7-functional-gate/QUALIFIED.json')
native=read(root/'qualified/v7-waterline/QUALIFIED.json')
assert all(binding['source_sha256'][n]==h for n,h in native['source_sha256'].items() if n.endswith('.go') or n in ('go.mod','go.sum'))
export=read(root/'handoff/v7-functional-gate-repro-02/EXPORT.json')
assert export['patch_applies_and_reproduces_archive_with_newline_restoration']
checks=read(root/'waterline-validation-03/results.json')
assert len(checks)==7 and all(r['exit_code']==0 for r in checks)
out=root/'v7-stage'
out.mkdir(exist_ok=False)
receipt=dict(native_binary_sha256=binding['binary_sha256'],export=export,
    full_checks='checks-12',race='race-lifecycle-07.json',directed='waterline-validation-03',
    test_fix_checks='functional-test-fix-validation-01 structure and PowerShell parse passed; first export failed on CRLF context, preserved; repro-02 portable export passed',
    native_Go_and_modules_unchanged_by_P1_fix=True,
    P1_non_Go_changed={n:binding['source_sha256'][n] for n in ['tests/p1-routing.ps1','docs/interfaces/tests.md']},
    feature_scope=['local H-to-L cleanup persists across maintenance quanta; per-cycle D/hit/new/TTL/pin checks retained',
        'guard-only explicit integer output directive including legitimate integer and contradictory-format regressions',
        'P1 probes explicitly bypass cache and require all60 BYPASS; production routing unchanged'],
    service_v7='NOT_RUN',full_repository_e2e='repository-e2e-03 running; do not claim passed',
    search='Old policy screens cannot rank new waterline semantics; fresh screens next',adopted=False)
(out/'SEALED.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
p=root/'handoff-cache.md'
text=p.read_text(encoding='utf-8')
section=f'''## v7 已封存：H→L状态、整数输出格式与P1探针修正

可复现 native 版本为 `qualified/v7-waterline/`；包含最终测试脚本的 `qualified/v7-functional-gate/` 使用完全相同的Go/go.mod/go.sum和二进制。二进制SHA256 `{binding['binary_sha256']}`。精简完整源码 `handoff/v7-functional-gate-repro-02/source.zip`，829文件，SHA256 `{export['candidate_source_zip_sha256']}`；同目录补丁SHA256 `{export['patch_sha256']}`。补丁严格绑定旧803源码：先运行 prepare-baseline-newlines.py，再git apply，最后restore-newlines.py；全部829文件SHA已复现。结构支持仍使用 `handoff/v6-structure-support-01/` 的46项真实封存文件，不覆盖native源码。

`waterline-validation-03` / `checks-12` / `race-lifecycle-07.json` 通过：跨周期从H到L、到L后不立即重启、保护期和Reset；整数格式拒绝非答案/回显/说明，合法整数仍可准入、仅记schema_only，不冒充任意算术事实证明；原始反例与HTTP/SSE合法回源→命中链保持。P1修正只改客户端请求头和60次BYPASS断言及M16契约，另过结构和PowerShell解析，native Go与v7逐文件相同。最初新增Reset测试替身未配置Store而panic，以及整数格式与旧格式解析冲突的失败均保留 waterline-validation-01/02；修正后03通过，没有降低测试条件。

当前 `repository-e2e-03` 正在跑完整功能回归，v7尚未做真实C32/真实低水位/新留出，不能将封存等同于功能全套通过或性能采用。v7新整数约束会改变不合格来源的学习，须在同一版本上重新隔离guard-only/淘汰/memo效果。旧水位算法的元数据排名不沿用，新的540粗筛及联合细化另目录执行。新增功能仍默认关闭，单实例/显式独占集合限制保持；分库双实例和共享集合能力仍未验证。

'''
if '## v7 已封存：' not in text:text=text.replace('## ① 错误复用：实测仍未关闭',section+'## ① 错误复用：实测仍未关闭',1)
text=text.replace('当前v7活动树仅完成格式化，尚未测试/构建/服务压测：','历史待测状态（已由上方v7封存/回归结果更新；服务验证仍待执行）：')
p.write_text(text,encoding='utf-8')
state=read(root/'search-state.json')
state.update(phase='V7_SEALED_FUNCTIONAL_E2E_RUNNING_FRESH_SCREENS_NEXT',source_state='v7 Go source passed checks12/race07; only P1 script/M16 contract added after native checks, byte-equivalent Go/modules; portable829 export verified',
    next_action='Observe live repository-e2e-03 handle; then fresh coarse04/refine03/fine04 metadata screens under owned window. No v7 service optimization adopted.')
(root/'search-state.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(dict(binary=receipt['native_binary_sha256'],source_zip=export['candidate_source_zip_sha256'],E2E='RUNNING',adopted=False)))
