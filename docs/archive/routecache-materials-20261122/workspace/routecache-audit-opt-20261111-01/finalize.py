"""Verify delivered identities and close the audit only after final checks pass."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / 'routecache-final-engineering-20261106'

def read(name):
    return json.loads((HERE / name).read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def passed_run(receipt, name):
    item = next(item for item in read(receipt) if item['name'] == name)
    if item['exit_code'] != 0:
        raise SystemExit('failed check: ' + name)
    return item

results = [passed_run('verification-go-test.json', name) for name in ('go-vet', 'go-build', 'deploy-tests')]
results += [passed_run('verification-structure-final.json', name) for name in ('structure-final', 'build-receipt')]
results += [passed_run('verification-vuln-windows.json', 'vuln-windows'),
            passed_run('verification-vuln-linux-final.json', 'vuln-linux-final')]
race = read('race-real-source-receipt.json')
binary = read('vuln-gateway-binary-receipt.json')
if race['exit_code'] or binary['exit_code']:
    raise SystemExit('race or binary scan failed')
e2e = read('e2e-verified/receipt.json')
if e2e['status'] != 'PASS' or not all(item['passed'] for item in e2e['checks']):
    raise SystemExit('final E2E failed')
if any(item['forced'] or item['exit_code'] for item in e2e['shutdown']):
    raise SystemExit('owned services did not close cleanly')
if read('race-routing-fixture-final-receipt.json')['exit_code']:
    raise SystemExit('updated routing test fixture race check failed')
if any(item['exit_code'] for item in read('compose-receipt.json')):
    raise SystemExit('Compose configuration check failed')
build = read('build/build-receipt.json')
if build['status'] != 'PASS':
    raise SystemExit('build failed')
for name, expected in build['source_sha256'].items():
    if sha(ROOT / name) != expected:
        raise SystemExit('production source drift: ' + name)
for name, expected in build['binaries_sha256'].items():
    if sha(HERE / 'build' / name) != expected:
        raise SystemExit('binary drift: ' + name)
before = read('source-before.json')
with zipfile.ZipFile(HERE / 'source-before.zip') as archive:
    for name, info in before.items():
        if hashlib.sha256(archive.read(name)).hexdigest() != info['sha256']:
            raise SystemExit('preimage archive mismatch: ' + name)
after = read('source-after.json')
for name, info in after.items():
    if sha(ROOT / name) != info['sha256']:
        raise SystemExit('final source inventory drift: ' + name)
with zipfile.ZipFile(HERE / 'source-after.zip', 'x', compression=zipfile.ZIP_DEFLATED) as archive:
    for name in sorted(after):
        archive.write(ROOT / name, name)
for name, info in after.items():
    if sha(ROOT / name) != info['sha256']:
        raise SystemExit('source changed during archive: ' + name)

run_log = (HERE / 'e2e-verified/run-all.log').read_text(encoding='utf-8', errors='replace')
suite_names = re.findall(r'^\s*\[PASS\] (.+)$', run_log, flags=re.MULTILINE)
tail = run_log[run_log.rfind('################ 汇总 ################'):]
summary = re.findall(r'^\s*\[PASS\] (.+)$', tail, flags=re.MULTILINE)
if len(summary) != 10 or '[FAIL]' in tail:
    raise SystemExit('incomplete functional regression summary')
table = '''| 检查 | 最终结果 | 原始证据 |
|---|---|---|
| Go1.27.4 全量普通测试、vet、结构及全部功能回归 | 10/10 汇总项通过 | [最终 run-all](e2e-verified/run-all.log) |
| 全量竞态测试 `go test -race -p 1 -mod=readonly ./... -count=1`（测试镜像专用链接布局） | 全部包通过，无 race 告警；后续仅路由测试夹具改动，所属包复验通过 | [全量日志](race-real-source.log)、[收据](race-real-source-receipt.json)、[夹具复验](race-routing-fixture-final.log) |
| `go build -p 1 -mod=readonly ./...`、独立 gateway/mock 构建 | 通过，身份 security-audit-20261111 | [构建检查](go-build.log)、[构建身份](build/build-receipt.json) |
| 部署入口单测 | 6/6 通过 | [日志](deploy-tests.log) |
| 两份 Compose 的全 profile 配置展开 | 通过，9 个宿主映射均为回环 | [静态收据](compose-receipt.json)；没有启动容器 |
| Windows / Linux 目标源码符号漏洞扫描 | 通过，无已知漏洞报告 | [Windows](vuln-windows.log)、[Linux](vuln-linux-final.log) |
| 新 gateway 二进制漏洞扫描 | 通过，无已知漏洞报告 | [日志](vuln-gateway-binary.log)、[收据](vuln-gateway-binary-receipt.json) |
| 隔离 HTTP 安全检查 | 14 项通过；凭据/私密测试正文未进入 gateway 日志 | [最终 E2E 收据](e2e-verified/receipt.json) |
| 演示冒烟 / 官方 SDK | 20 项 / 13 项通过 | [冒烟](e2e-verified/review-smoke.log)、[SDK 含在全量日志](e2e-verified/run-all.log) |
| 进程关闭 | 自有 4 个服务均协作退出 0，无强杀 | [关闭记录](e2e-verified/receipt.json) |

保留失败过程：初次全量测试暴露省略温度的旧预热夹具，已改为显式 0 并增加缺省温度跳过断言。首次功能回归的 Mock 标签与配置过滤不匹配，修正外部启动夹具后，P4 18 项单独通过。另一次普通全测暴露旧路由测试把指标有效位清空后的随机平局误当确定选点：原夹具 100 次失败 6 次；把 GPU/队列同批更新并断言最低成本策略后 100 次全通过，生产实现没有因此更改，[前后证据](m7-fixture-proof/)。最终整套回归重新通过。竞态检测先后受系统 TEMP 权限、GCC 中文路径和目录 junction 导致的源码遍历检查影响；使用 ASCII 工具/临时路径且回到真实源码目录后全量通过。没有把这些基础设施或夹具失败删掉或算成安全缺陷复现；固定链接布局仅作用于测试程序，生产二进制及系统 ASLR 配置未改。
'''
report = HERE / 'REPORT.md'
content = report.read_text(encoding='utf-8')
if '待最终验证收据汇总。' not in content:
    raise SystemExit('report has already been finalized')
report.write_text(content.replace('待最终验证收据汇总。', table), encoding='utf-8')
receipt = dict(status='PASS', completed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
               changed_files=len(read('changed-files.json')), captured_before_files=len(before), captured_after_files=len(after),
               regression_summary=summary, verification=results, race=race, binary_scan=binary,
               source_archive='source-after.zip', real_gpu=False, real_redis=False, docker_runtime=False,
               historical_artifacts_rewritten=False, published=False)
(HERE / 'FINAL-RECEIPT.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
names = ['REPORT.md', 'FINAL-RECEIPT.json', 'changes.patch', 'changed-files.json', 'source-before.zip',
         'source-before.json', 'source-before-supplemental.json', 'source-after.zip', 'source-after.json',
         'build/build-receipt.json', 'build/gateway.exe', 'build/mock-backend.exe']
(HERE / 'DELIVERY-SHA256.json').write_text(json.dumps({name:sha(HERE/name) for name in names}, indent=2), encoding='utf-8')
print(json.dumps({key:receipt[key] for key in ('status','changed_files','captured_before_files','captured_after_files')}, ensure_ascii=False))
