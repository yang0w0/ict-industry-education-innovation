"""Withdraw the oversized Mock profile; retain immutable experiment evidence."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

R=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

archive=R/'withdrawn-capacity192'
archive.mkdir(exist_ok=False)
for name in ['selected-capacity-overlay.json','delivery.json','report.txt','final-verification.json','verify-delivery.py']:
    shutil.copyfile(R/name,archive/name)
save(archive/'receipt.json',dict(reason='User limits load tests to concurrency256; withdraw per-node192 recommendation',
    artifacts={p.name:sha(p) for p in archive.iterdir() if p.is_file()}))

overlay=read(R/'selected-capacity-overlay.json')
overlay['routing']['max_concurrency_per_instance']=16
overlay['routing']['queue'].update(short_capacity=256,long_capacity=64)
overlay['rate_limit'].update(enabled=True,default_burst=256,global_burst=256)
save(R/'selected-capacity-overlay.json',overlay)
policy=dict(max_load_concurrency=256,allowed_concurrency=[32,64,128,256],seconds_per_arm=60,
    paired_arms=['direct_baseline','gateway'],per_instance_execution_cap=16,ingress_concurrency_budget=256,
    execution_limit_scope='Restore previous per-instance setting; four configured instances allow at most64 in execution; shared-GPU real capacity still needs measurement',
    required_for_execution_cap_increase='Real backend capacity evidence; never infer GPU capacity from Mock concurrency',
    current_action='Configuration correction only; no additional load test or server deployment',
    superseded_experiments=['capacity17 C1024','capacity192-17 C1024/C4096'],
    historical_evidence='Retained unchanged; outside the current test scope and not selected operating guidance')
save(R/'benchmark-policy.json',policy)
base=read(R.parent/'rc4030-perf/c64warm17/configs/C64B.json')
def merge(target,source):
    for key,value in source.items():
        if isinstance(value,dict):merge(target.setdefault(key,{}),value)
        else:target[key]=copy.deepcopy(value)
merge(base,overlay)
cfg=R/'validation-config-c256.json'
save(cfg,base)
command=[str(R/'gateway.exe'),'-config',str(cfg),'-check-config']
result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
(R/'config-c256-check.log').write_bytes(result.stdout)
assert result.returncode==0,result.stdout.decode('utf-8',errors='replace')
check=dict(exit_code=result.returncode,command=command,config_sha256=sha(cfg),overlay_sha256=sha(R/'selected-capacity-overlay.json'),
    max_load_concurrency=256,per_instance_execution_cap=16,configured_instances=len(base['models'][0]['endpoints']),
    load_test_run=False,server_deployed=False)
save(R/'selected-config-check.json',check)
delivery=read(R/'delivery.json')
delivery['historical_campaign']=delivery.pop('campaign')
delivery['historical_comparison']=delivery.pop('comparison')
delivery.update(benchmark_policy=str(R/'benchmark-policy.json'),validation=str(R/'selected-config-check.json'),
    profile_scope='Supersedes per-node192 profile. Test concurrency at most256; restore16 execution slots per instance; no new performance claim or server deployment.',
    status='configuration_validated_load_test_not_run',withdrawn_profile=str(archive/'selected-capacity-overlay.json'))
save(R/'delivery.json',delivery)
(R/'report.txt').write_text('''RouteCache 压测范围纠正

此前扩到1024/4096的Mock压测超出了本轮需要，192执行槽配置已撤下。
后续压测并发上限256，按32/64/128/256分别做基线与网关对照，每组60秒。

当前选用配置：
- 每实例恢复16个执行槽；当前4实例合计最多64条执行请求。
- 入口总并发预算256；短/长等待队列256/64，由入口预算共同约束。
- 排队最长60秒；保留队列补槽、重试节拍及取消安全修复。

本次仅执行配置校验，通过；没有再次压测，没有修改或部署服务器。
上述执行上限不代表任意真实模型均已通过GPU容量验证。
旧Mock原始数据未改写；高并发历史结果只作归档，不再作为当前配置的推荐依据。
当前配置尚无新的性能对照结果，不沿用192执行槽的吞吐和P99作为其性能。
''',encoding='utf-8')
print(json.dumps(check,ensure_ascii=False))
