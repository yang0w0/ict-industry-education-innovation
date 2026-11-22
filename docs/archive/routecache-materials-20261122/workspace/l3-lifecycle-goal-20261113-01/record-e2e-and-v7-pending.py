"""Keep the failing original suite and unvalidated repairs explicitly separate."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
source=root.parent/'routecache-final-engineering-20261106'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
qualified=read(root/'qualified/v6-publication-wait/QUALIFIED.json')
delta={n:sha(source/n) for n,h in qualified['source_sha256'].items() if sha(source/n)!=h}
new='internal/cache/semantic_eviction_waterline_test.go'
delta[new]=sha(source/new)
support=read(root/'handoff/v6-structure-support-01/SUPPORT.json')
assert all(not n.endswith('.go') and n not in ('go.mod','go.sum') for n in support['files_sha256'])
receipt=dict(v6_original_repository_e2e=read(root/'repository-e2e-02/RESULT.json'),
    failed_suites=['structure-gate.ps1','p1-routing.ps1','p2-cache.ps1','p4-reliability.ps1','contract_openai_sdk.py'],
    findings=['Original 803/native828 export excludes existing supporting agent/docs files; 25 errors refer to18 unique targets.',
        '46 real frozen-v1 support files recovered including transitive links; original v6 native bytes untouched, support recheck pending.',
        'P2/P4 scripts supply tenant header from loopback but default dev auth does not trust this address; identity contract ignores that header.',
        'Dev collector filter requires model_name=mock but first owned Mock setup used per-model metric labels; metrics/routing checks require corrected test setup.',
        'SDK test Python3.12 lacks openai; isolated wheel target prepared as a script only, not installed yet.'],
    support_zip_sha256=support['support_zip_sha256'],support_files=46,support_recheck='NOT_RUN',
    current_source=dict(base='v6-publication-wait',state='UNTESTED_V7_EDITS',changed_sha256=delta),
    new_service_measurements_after_v6=False,production_identity_rules_unchanged=True,
    next_commands=[
        'python prepare_e2e_dependencies.py (only after explicit window release)',
        'python run_repository_e2e.py repository-e2e-03 v6-publication-wait',
        'python validate_publication_wait.py waterline-validation-01 v7-waterline checks-12 race-lifecycle-07'],
    limits=['Do not call the failed original suite passed before rerun.',
        'V7 code has only been formatted, not built/tested/measured.',
        'Changed H-to-L state invalidates prior search rankings for the new policy; preserve old files and re-screen after qualification.'])
p=root/'E2E-AND-V7-PENDING.json'
with p.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,indent=2,ensure_ascii=False)
p=root/'search-state.json'
state=read(p)
state.update(phase='V6_E2E_FAILURE_PRESERVED_V7_PENDING_WINDOW',source_state='Unsealed v7 edits in seven M8 source/test/contract files; v6 export unchanged; E2E suite failed pending corrected owned setup',
    next_action='Peer owns next15-20min C32 window. Only light preparation until explicit release. Next run isolated SDK dependency setup, v6 supported-source e2e, then v7 targeted/full/race/build/export; freshly re-screen changed policy semantics.')
for item in ['Unmodified v6 archive-bound repository run-all executed: vet/Go tests/smoke/prefix/singleflight passed, five suites failed; raw failure retained',
    'Recovered46 genuine frozen-v1 structure support files, no Go/go.mod/go.sum additions; native828 SHA remain unchanged; support gate not yet rerun']:
    if item not in state['completed']:state['completed'].append(item)
p.write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
p=root/'handoff-cache.md'
text=p.read_text(encoding='utf-8')
text+='''
## 原归档功能回归与 v7 活动树状态

`repository-e2e-02/RESULT.json`：v6归档源码/二进制的原始 `tests/run-all.ps1` 退出1；vet、Go测试、冒烟、亲和、防击穿通过，结构/P1/P2/P4/SDK失败。不能将v6定向/full/race/单臂服务健康通过写为全套端到端验收通过。3 Mock和Gateway均正常停止。

结构门的25项问题来自原803/精简828归档不含既有文档/agent支持文件；从封存v1完整1219文件中恢复真实46项支持文件，含传递链接，保存在 `handoff/v6-structure-support-01/`，其中无Go/go.mod/go.sum且与原828文件不重叠。原v6 ZIP不改写；支持归档尚未跑结构重检。P2/P4身份头需按已有可信代理契约配置隔离测试，原dev collector还要求model_name=mock；首轮Mock指标标签未满足该条件。SDK依赖另需隔离准备。上述准备不等于重测通过，不改生产身份规则。

当前v7活动树仅完成格式化，尚未测试/构建/服务压测：H触发后跨周期清理至L，并保持命中/新项/TTL/pin/Reset/预算；守卫识别句尾明确整数输出格式，但schema_only不等于数值事实证明。后续通过检查和新封存后才供集成。旧元数据搜索仅作历史证据，不能沿用排名到新状态算法。详细SHA/下一步命令在 `E2E-AND-V7-PENDING.json`。
'''
p.write_text(text,encoding='utf-8')
print(json.dumps(dict(untested_v7_files=len(delta),support_files=46,E2E_pass=False)))
