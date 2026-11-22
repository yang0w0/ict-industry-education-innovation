"""Publish actual hygiene delivery, preserving every earlier failure."""
import hashlib
import json
from pathlib import Path
import time
B=Path(__file__).resolve().parents[1]
R=B.parent/'ict-industry-education-innovation-develop'
L=B.parent/'hygiene31/landing-20261101T003352-34f92d08'
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert read(B/'protocol.json')['current_service_window']['status']=='closed'
review=read(L/'C/final-runtime-review-v1.json')
assert review['no_remaining_identified_hygiene_blocker'] and review['hygiene_closed_no_further_optimization']
assert read(L/'A/runs/attempt-1/result.json')['passed']
assert read(L/'B/validation-attempt-1/result.json')['passed']
gate=read(L/'B/repository-gate-attempt-1/result.json')
assert gate['actual_repository_gate_passed'] and gate['run_count']==1
assert read(B/'main/window104-close.json')['passed']
before=read(L/'A/before-sources.json')
files=[x['path'] for x in before]+['.github/workflows/repository-hygiene.yml','docs/interfaces/tests.md']
paths=[L/'C/final-implementation-static-review-v1.json',L/'C/final-runtime-review-v1.json',L/'A/runs/attempt-1/result.json',L/'B/validation-attempt-1/result.json',L/'B/repository-gate-attempt-1/result.json',B/'main/window100-close.json',B/'main/window104-close.json']
result=dict(schema='hygiene31_landing_completed_v1',closed_unix_ns=time.time_ns(),changed_files=[dict(path=p,sha256=sha(R/p)) for p in files],passed=dict(portability_checks=5,bounded80_executed=19,bounded80_skipped=2,transport_executed=14,transport_skipped=5,explicit_guard_samples=44,exact_context_cases=8,enumeration_failure_exit=3,receipt_write_failure_exit=5,structure=True,diff_check=True,real_repository_gate_runs=1,real_repository_gate_exit=0),remaining_matches=[dict(file='internal/config/config_test.go',line=504,reason='exact Windows scalar test literal, full test-block SHA and line/offset bound'),dict(file='internal/config/config_test.go',line=520,reason='same complete block, separate exact match'),dict(file='tools/live-demo/test_server.py',line=61,reason='exact test of Windows delivery path, full test-block SHA and line/offset bound')],remaining_gaps=['UNC and non-ASCII home directory scanner boundaries unchanged','7 external/controlled checks skipped; not counted as passed','GitHub CI not run','historical deleted failed receipts remain an acknowledged unknown'],negative_receipts_preserved=['pd31/main/window100-close.json: relative driver launch failed before test execution','handoff-v3 evidence-exception.md: prior deletion deviation retained, not reconstructed'],receipts=[dict(path=str(p),sha256=sha(p)) for p in paths],no_commit_push=True,no_further_hygiene_optimization=True,performance_continues_at='pdu10 valid200s; fresh candidate formal0/3; v6 six-face freeze')
with (L/'completion.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
text='''CHANGED
- 八个矩阵脚本移植；实际 workflow 精确测试字面量处理；测试接口文档同步。

VALIDATION
- 38项实际通过、7项明确跳过；44条明确门禁预期、8项上下文夹具通过。
- 枚举失败exit3、回执写入失败exit5；结构及差异检查通过。
- 真实仓库扫描一次通过，仅3条完整上下文绑定的合法测试字面量；CI未运行。
- UNC、非ASCII家目录及外部/受控跳过项保留；旧删除偏差不重建，window100启动失败保留。
- 精确文件身份、来源及全部回执见completion.json与C/final-runtime-review-v1.json。

DONE
- 卫生任务关闭；保持原性能主线，新候选正式0/3，不拼接旧成绩。
'''
with (L/'completion.md').open('x',encoding='utf-8') as f:f.write(text)
own=read(L/'ownership.json');own.update(state='completed_sources_frozen_performance_resumes',completion=str(L/'completion.json'))
(L/'ownership.json').write_text(json.dumps(own,ensure_ascii=False,indent=2),encoding='utf-8')
with (B/'ownership.md').open('a',encoding='utf-8') as f:f.write('\nHygiene landing completed after closed windows101-104; eight A scripts, B workflow and main tests contract are frozen. C independent final runtime review passed. New failure evidence retained, CI not run. No further hygiene optimization; performance resumes at pdu10 with all-new v6 six-face0/3.\n')
print(json.dumps(dict(completion=str(L/'completion.json'),sha256=sha(L/'completion.json'))))
