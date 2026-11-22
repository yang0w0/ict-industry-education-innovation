"""Record component acceptance without claiming live semantic or L3 performance."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

out=Path(__file__).resolve().parent;root=out.parent/'routecache-final-engineering-20261106'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
checks=json.loads((out/'checks.json').read_text(encoding='utf-8'))
race=json.loads((out/'race-result.json').read_text(encoding='utf-8'))
assert len(checks['results'])==4 and all(r['exit_code']==0 for r in checks['results'])
assert checks['source_unchanged'] and race['exit_code']==0 and race['source_unchanged']
source={name:sha(root/'internal/cache'/name) for name in checks['source_after']}
assert source==checks['source_after']
prior=json.loads((out.parent/'l3-retrieval-opt-20261111-01/epoch-v7/source-after.json').read_text(encoding='utf-8'))
assert all(sha(root/name)==item['sha256'] for name,item in prior.items())
directed=(out/'directed-after-fix.log').read_text(encoding='utf-8')
runs=re.findall(r'^=== RUN\s+(\S+)',directed,re.M)
assert '\nFAIL' not in directed and '\nPASS\n' in directed
original=json.loads((out/'source-before.json').read_text(encoding='utf-8'))
receipt=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),component_accepted=True,all_required_checks_pass=True,
    scope='Independent verifier component only; not connected to Lookup/Store/Stage1, no true semantic-model or L3 performance acceptance.',
    repair_scope_files=list(source),source_before=original['source_sha256'],source_after=source,v7_original_files_unchanged=len(prior),
    directed_top_tests=sum('/' not in n for n in runs),directed_subtests=sum('/' in n for n in runs),
    verified_repairs=['Original abnormal completion and exact JSON schema bypasses remain closed.',
        'Original endpoint/error-body disclosure probes pass.',
        'Mixed error/completion objects and error key aliases return Unknown.',
        'Cancellation after a complete response body cannot produce Equivalent.',
        'URL userinfo is rejected before network activity; credentials only come from explicit APIKey.',
        'Concurrent Review and idle-connection close are covered by the race test.'],
    normal_checks=checks['results'],race=dict(exit_code=0,seconds=race['seconds'],scope=race['scope']),
    initial_race_launcher_failure_preserved=True,real_model_verified=False,production_integrated=False,L3_hit_rate_improvement_measured=False)
with (out/'FINAL-RECEIPT.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
text=[
    '缓存答案复核器组件修复收口',
    '',
    '结论：本阶段组件实现与测试验收通过。没有接入生产缓存，没有真实语义模型/命中率/性能收益结论。',
    '改动仅限原三个semantic_reuse_verifier文件；V7既有787个文件SHA256全部不变。',
    '',
    'MiniMax已修的4类问题已复核并通过原独立反例：异常completion、大小写schema绕过、错误链URL泄漏、读取错误回显。',
    '本轮额外先复现再修复：',
    '1. HTTP200同时带error和合法equivalent：三层error对象或大小写变体均Unknown；显式null仍可作为无错误metadata。',
    '2. 正文完整读完后调用方取消：现在在读取及解析后校验预算/取消，返回安全Unknown。编码前建立调用超时上下文。',
    '3. URL内嵌凭据触发隐式Basic认证：构造时拒绝userinfo，保持未显式配置APIKey时不会隐式带认证的约定。',
    '',
    f"定向测试：{receipt['directed_top_tests']}个顶层、{receipt['directed_subtests']}个子用例PASS。",
    '原外部反例：PASS；缓存包全量回归：PASS；go vet：PASS；go build ./...：PASS。',
    '复核器定向race：PASS，包含并发Review及关闭空闲连接的回归。',
    'race使用已有ASCII Go/GCC测试工具链和仅针对测试映像的固定地址链接参数；没有更改生产构建安全标志。',
    '第一次race启动器误用了工具链路径，在启动Go前失败；原失败收据保留，之后只重跑race，未覆盖或冒充首次成功。',
    '',
    '完整源码前后hash、命令、退出码和各日志路径见FINAL-RECEIPT.json、checks.json、race-result.json。',
    '失败基线见regression-before-fix.log；原外部反例目录verifier-review-20261112-01未改。',
    '',
    '边界：',
    '- Equivalent仍只是模型复核意见，不是安全放行凭证。',
    '- 默认关闭/缺配置零请求、取消/超时/异常Unknown、禁重定向、响应限额、错误脱敏继续保留。',
    '- 真实模型准确率、提示注入防御、实际额外延时和L3命中提升未验证。',
    '- 该组件已修好，无需再把同一修复交回MiniMax；后续接模型与网关属于下一阶段。',
]
with (out/'REPORT.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(text)+'\n')
files={str(p):dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(out.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
with (out/'delivery-sha256.json').open('x',encoding='utf-8') as f:json.dump(dict(component_accepted=True,files=files),f,indent=2)
print(json.dumps(dict(component_accepted=True,tests=receipt['directed_top_tests'],subtests=receipt['directed_subtests'],race='PASS',original_files_unchanged=len(prior),report=str(out/'REPORT.txt'))))
