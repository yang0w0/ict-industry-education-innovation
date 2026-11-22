import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parent
REPO=Path(sys.argv[1]).resolve()
sha=lambda b:hashlib.sha256(b).hexdigest()
build=json.loads((ROOT/'build-receipt.json').read_text())
assert build['source_unchanged']
assert all(sha((REPO/p).read_bytes())==h for p,h in build['source_files'].items())
assert sha((ROOT/'gateway').read_bytes())==build['builds'][0]['sha256']
assert sha((ROOT/'core-source.tar.gz').read_bytes())==build['source_archive_sha256']
campaign=ROOT/'campaign'
script=(campaign/'campaign.py').read_text(encoding='utf-8')
script=re.sub(r'^# Retained V3 binding:.*$', '# Frozen V5 build/source binding; see build-receipt.json.',script,flags=re.M)
script=re.sub(r'^EXPECTED_GATEWAY = ".*"$', 'EXPECTED_GATEWAY = '+json.dumps(build['builds'][0]['sha256']),script,flags=re.M)
script=re.sub(r'^EXPECTED_SOURCE_SNAPSHOT = ".*"$', 'EXPECTED_SOURCE_SNAPSHOT = '+json.dumps(build['source_archive_sha256']),script,flags=re.M)
(campaign/'campaign.py').write_text(script,encoding='utf-8')
readme=(campaign/'README.txt').read_text(encoding='utf-8')
readme+='\nFinal root binding: both expected digests now match build-receipt.json.\n'
(campaign/'README.txt').write_text(readme,encoding='utf-8')
with (ROOT/'campaign-final-tests.log').open('wb') as log:
    p=subprocess.run([sys.executable,'-B','-m','unittest','discover','-p','test_*.py','-v'],cwd=campaign,stdout=log,stderr=subprocess.STDOUT)
if p.returncode: raise RuntimeError('campaign tests failed')
manifest={p.name:sha(p.read_bytes()) for p in campaign.iterdir() if p.is_file() and p.name!='file-manifest.json'}
(campaign/'file-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
testlog=(ROOT/'go-test-serial-final.log').read_text(encoding='utf-8')
assert 'FAIL' not in testlog and 'maas-smart-gateway/tools/structurecheck' in testlog
assert all(row['exit_code']==0 for row in json.loads((ROOT/'local-functional-rerun/receipt.json').read_text())['suites'])
delivery=ROOT/'delivery'
delivery.mkdir(exist_ok=False)
def copy(source, relative):
    target=delivery/relative
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source,target)
for name in ['gateway','core-source.tar.gz','tail-race.patch','build-receipt.json']:
    copy(ROOT/name,name)
for p in campaign.iterdir():
    if p.is_file(): copy(p,p.name)
for name in ['config/config.l3-c32-resource.example.yaml','internal/api/tail_race.go','internal/api/tail_race_probe.go',
             'internal/api/tail_race_test.go','internal/api/tail_race_selection_test.go','internal/api/tail_race_probe_test.go',
             'internal/config/semantic_tail_race.go','internal/config/semantic_tail_race_test.go',
             'docs/interfaces/api.md','docs/interfaces/config.md','docs/interfaces/deploy.md',
             'deploy/acceptance/l3/l3ctl.py','deploy/acceptance/l3/test_resources.py','deploy/acceptance/l3/README.md']:
    copy(REPO/name,'review/'+name)
for name in ['go-test-final.log','go-test-serial-final.log','http2-recheck.log','existing-execution-tests.log','campaign-final-tests.log',
             'cpu-probe-tests.log','cpu-probe-race-tests.log','cpu-probe-validation.json']:
    copy(ROOT/name,'validation/'+name)
for folder,extensions in [('validation-agent',{'.log','.json','.txt'}),('local-functional',{'.log','.json'}),('local-functional-rerun',{'.log','.json'})]:
    for p in (ROOT/folder).iterdir():
        if p.is_file() and p.suffix in extensions: copy(p,'validation/'+folder+'/'+p.name)
v4=ROOT.parent/'v4-resources'
for name in ['cpu-service-threads.patch','validation.json','server-commands.txt','windows-targeted-tests.log','wsl-resource-tests.log']:
    copy(v4/'cpu-agent'/name,'resources/'+name)
for p in (v4/'validation-agent').rglob('*'):
    if p.is_file() and p.suffix in {'.json','.jsonl','.txt','.log','.go','.py'}:
        copy(p,'resources/pool-comparison/'+p.relative_to(v4/'validation-agent').as_posix())
server='''RouteCache V5：服务器待执行变更（服务器关闭，本轮没有部署）

1. 网关
本包 gateway 是 Linux amd64；保留续接优先调度、新增默认关闭的 tail_race。
放到新目录，chmod +x gateway，不覆盖旧二进制和原始压测证据。
完整生产源码见 core-source.tar.gz，身份见 build-receipt.json。

2. CPU 与共享模型槽
先验证4槽、重排 -t 4 -tb 4、-np 1；embedding先保持原参数。
扩容候选：共享模型槽16、embedding -t 4 -tb 4、reranker -t 8 -tb 8，均 -np 1。
工作流仍64、向量并发32、embedding/reranker.max_concurrent_requests仍0/0。
线程选择与历史路径命令见 resources/server-commands.txt；历史路径须开机后重新核验。
新版l3ctl支持独立 --embedding-threads / --reranker-threads；省略时继承 --threads。
资源包布局与历史server目录不同，不把未经核验的旧目录直接交给新版资源管理器。

3. 可选慢查询并行回源
cache.l3.tail_race:
  enabled: false
  delay_ms: 250
  max_concurrent: 4
  max_buffer_bytes: 65536
默认关闭；打开时只在已等250ms且有正常原子准入容量时发一次上游。
headers、role、reasoning、usage、空delta、DONE都不能赢；完整合法缓存HIT或完整正文事件选择一路。
首正文胜出取消L3；缓存胜出取消上游。上游名额持有到真实清理与工作释放。
没有队列余量保证：正常M7准入成功只证明网关有可接纳容量，不证明GPU无内部排队。
超限前缀/失败/非SSE继续等待完整L3并复用同一次Do，不制造第二次生成。

4. 开机后的复测
先检查当前服务、端口、进程身份及旧任务退出状态。不要沿用关机前PID。
沿原流程在每个全新候选目录准备 inputs/、本次开机的 engines.json、setup-status.json、plan-validation.json。
campaign仍依赖原工具资产、原配置和真实服务，并非无需准备即可运行的独立环境。
先通过整批种子质量门禁；任一错误/截断停止，禁止删除错误种子后继续。
所有实际对照串行进行，保留启动突发和全部失败；主窗C32，每个D/G窗口60秒。
同一对照固定模型、GPU、输出上限、线程和输入，不把非同时或不同工况结果拼成配对证据。

4槽对照（新目录，先smoke再主测）：
ROUTECACHE_MODEL_SLOTS=4 ROUTECACHE_TAIL_RACE=0 python3 campaign.py smoke
ROUTECACHE_MODEL_SLOTS=4 ROUTECACHE_TAIL_RACE=0 python3 campaign.py

16槽资源候选（另一个新目录）：
ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_TAIL_RACE=0 python3 campaign.py smoke
ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_TAIL_RACE=0 python3 campaign.py

竞速候选（再一个新目录，线程与上一个16槽对照完全相同）：
ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_TAIL_RACE=1 python3 campaign.py smoke
ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_TAIL_RACE=1 python3 campaign.py

ROUTECACHE_SERVICE_LIMITS固定0,0（默认），GOMAXPROCS仍4。每次配置、输入及身份由manifest封存。
输出TTFT P99/最大值、全请求TPOT、吞吐、失败/正确率及GPU排队和额外Do成本；不能只报缓存命中收益。
回退：关闭tail_race；恢复原槽数/服务线程和旧网关，独立保留候选证据。
'''
(delivery/'server-changes.txt').write_text(server,encoding='utf-8')
result='''本地实现完成；服务器关闭，实机C32效果未验证。
已保留续接优先；独立服务线程可配；16槽扩容样例与4槽对照齐备；有条件并行回源默认关闭。
并行回源有延时触发、全局名额、原子准入、完整正文选择、唯一Do、字节保留和清理/取消屏障。
发现并修复了缓存HIT可能掩盖已发生上游预读错误的归因问题。

验证：Linux/Windows构建、M0配置校验、完整Go测试串行终检通过；新handler7项/13工况，probe7项；配置52项，M0全模块364项，离线campaign15项通过。
HTTP功能覆盖冒烟、动态路由、缓存、前缀、防击穿、可靠性、官方SDK；测试自有Mock进程已全部退出。
首轮run-all保留了尚在修正的500测试断言和测试凭据配置失败；对应修正后定向重跑通过。
首次最终并行Go测试出现既有HTTP2 2秒时限超时；独立复验及-p 1终检通过，原失败日志保留。
Windows race运行时启动失败0xc0000139，WSL无现成Go/gcc，因此竞态检测未通过验证。
功能HTTP回归运行的是读错归因收口前的默认关闭构建；最终源码的handler专项及全套Go测试覆盖归因修复，当前交付二进制已重建。

已有M8局部60秒4/16槽比较为P99约2811→2667ms（约5.1%），吞吐基本不变；仅模拟单槽E40/R80服务，非整网关/真模型效果。
原报告C32 TTFT P99恶化和模型质量问题不能据本地结果宣称解决；本包保留质量门禁、原阈值和未验证边界。
'''
(delivery/'result.txt').write_text(result,encoding='utf-8')
validation={'go_final':'go test ./... -p 1 -count=1 (GOMAXPROCS=4), passed','go_build':'go build ./... and linux/windows gateway builds passed',
            'config_checks':'disabled resource YAML + enabled JSON, placeholder-only environment, passed',
            'functional_suites':'run-all first attempt + corrected P3/P4 rerun, passed except superseded Go failure; see retained logs',
            'race':'NOT_VERIFIED: Windows 0xc0000139, WSL tools unavailable','server':'OFF; not deployed or real-benchmarked',
            'linux_binary_sha256':build['builds'][0]['sha256'],'source_sha256':build['source_archive_sha256']}
(delivery/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2),encoding='utf-8')
files={p.relative_to(delivery).as_posix():sha(p.read_bytes()) for p in delivery.rglob('*') if p.is_file() and p.name!='file-manifest.json'}
(delivery/'file-manifest.json').write_text(json.dumps(files,ensure_ascii=False,indent=2),encoding='utf-8')
archive=ROOT.parent/'server-change-package-v5.zip'
with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(delivery.rglob('*')):
        if p.is_file(): z.write(p,p.relative_to(delivery).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert all(sha(z.read(p))==h for p,h in files.items())
receipt={'archive':str(archive),'sha256':sha(archive.read_bytes()),'files_verified':len(files),'bytes':archive.stat().st_size}
(ROOT/'package-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
