import hashlib
import json
import platform
from pathlib import Path
import subprocess
import sys
import zipfile

root=Path(__file__).resolve().parent
repo=Path(sys.argv[1]).resolve()
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
build=read(root/'build-receipt.json')
assert all(sha(repo/name)==digest for name,digest in build['source_files'].items())
comparison=read(root/'comparison.json')
assert comparison['candidate']['plan']['gateway_sha256']==sha(root/'gateway.exe')
assert comparison['candidate']['passed'] and comparison['baseline']['passed']
functional=read(root/'functional'/'status.json')
routing=read(root/'routing-functional'/'status.json')
assert routing['exit_code']==0 and routing['owned_processes_exited']
standard=(root/'functional'/'run-all.log').read_bytes().decode('utf-8',errors='replace')
standard=standard[standard.rfind('################'):]
checks=[s.strip() for s in standard.splitlines() if '[PASS]' in s or '[FAIL]' in s]
failed=[s for s in checks if '[FAIL]' in s]
assert failed==['[FAIL] p1-routing.ps1'],failed
assert all(any('[PASS] '+name in line for line in checks) for name in ['structure-gate.ps1','go vet','go test','smoke-p0.ps1','p2-cache.ps1','p3-prefix.ps1','p2_singleflight.py','p4-reliability.ps1','contract_openai_sdk.py'])
validation=dict(source_unchanged=True,full_go_test_passed=True,go_vet_passed=True,structure_passed=True,
    all_package_build_passed=True,linux_and_windows_build_passed=True,targeted_tests=120,
    race_check='Standard harness found -race unavailable and ran plain Go tests; no race-detector pass claimed',
    standard_suite= dict(status=functional,checks=checks,exception='P1 reuses the same 20 prompts between phases. Its later 40 cache hits have no backend ID, so this fixture cannot measure routing.'),
    isolated_p1=routing,minute_simulation='Both final arms passed protocol, dependency-health and resource checks',
    performance_scope=comparison['scope'],real_server_tested=False,
    environment=dict(os=platform.platform(),python=platform.python_version()),
    base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip())
(root/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2),encoding='utf-8')
names=subprocess.check_output(['git','diff','--name-only','HEAD'],cwd=repo,text=True).splitlines()
names+=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=repo,text=True).splitlines()
names=sorted(set(names))
assert all(name.startswith(('internal/cache/','docs/interfaces/cache.md')) for name in names)
with zipfile.ZipFile(root/'changed-files.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
    for name in names:archive.write(repo/name,name)
with zipfile.ZipFile(root/'changed-files.zip') as archive:
    assert archive.testzip() is None
    assert all(hashlib.sha256(archive.read(name)).hexdigest()==sha(repo/name) for name in names)
(root/'tracked-changes.patch').write_bytes(subprocess.check_output(['git','diff','--binary','HEAD'],cwd=repo))
notes='''
验证补充：120 项定向测试、全量 Go 测试、go vet、结构检查、全包构建，以及 Linux/Windows 网关构建通过。
标准功能回归原始运行仅 P1 失败：后两阶段重复提示词命中缓存，无法观察节点调度。其余项目通过；使用独立关闭缓存的夹具重跑原 P1 脚本，3 项路由断言通过，服务全部退出。
本机 -race 探测失败，标准脚本已降级为普通单测，不声明竞态检测通过。
观察到 Mock TPOT P99 从 7.3541 升至 7.9446 ms/unit（约 +8.0%）；本次缩短的是 Embedding 和 TTFT，不声称所有指标同时改善。
极短的 memo 计时出现 0 ns，受计时分辨率影响，不代表零执行成本。
未改 Mock 的 4 路 Embedding 并发与 40 ms 处理时长；未修改生产配置、未部署真机。
当前生产源码、两个平台二进制及来源哈希见 build-receipt.json/core-source.tar.gz；全部 8 个改动文件（含测试和契约）封存在 changed-files.zip，原基线与此前备份保留。
'''
with (root/'result.txt').open('a',encoding='utf-8') as handle:handle.write(notes)
seal={'base_commit':validation['base_commit'],'changed_files':{name:sha(repo/name) for name in names},
      'artifacts':{name:sha(root/name) for name in ['gateway','gateway.exe','core-source.tar.gz','build-receipt.json','comparison.json','validation.json','result.txt','changed-files.zip','tracked-changes.patch']}}
(root/'receipt.json').write_text(json.dumps(seal,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'source_unchanged':True,'changed_files':len(names),'routing_passed':True,'final_both_arms_passed':True}))
