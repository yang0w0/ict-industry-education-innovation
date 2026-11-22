"""Seal the verified shadow integration and record its actual limits."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
parser = argparse.ArgumentParser()
parser.add_argument('--attempt', default='01')
parser.add_argument('--blackbox', default='blackbox-01')
args = parser.parse_args()
CHECKS = OUT / ('checks-' + args.attempt)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


checks = read(CHECKS / 'checks.json')
assert checks['all_checks_pass']
review = read(OUT / 'independent-review.json')
assert review['all_checks_pass']
for name, value in review['source_sha256'].items():
    assert sha(ROOT / name) == (value['sha256'] if isinstance(value, dict) else value), name
tested = read(CHECKS / 'tested-source-after.json')
assert all(sha(ROOT / name) == value for name, value in tested.items())
assert read(OUT / 'prior-benchmark-integrity.json')['all_checks_pass']
blackbox = read(OUT / args.blackbox / 'receipt.json')
assert blackbox['all_checks_pass']
assert blackbox['binary_sha256'] == sha(CHECKS / 'gateway.exe')
mock_cases = {}
for attempt, decision in (('01', 'equivalent'), ('02', 'different'), ('03', 'unknown')):
    result = read(OUT / ('blackbox-' + attempt) / 'receipt.json')
    assert result['all_checks_pass'] and result['binary_sha256'] == sha(CHECKS / 'gateway.exe')
    assert read(OUT / ('blackbox-' + attempt) / 'cleanup.json')['all_checks_pass']
    assert all(not arm['closure']['forced'] and arm['closure']['exit_code'] == 0 for arm in result['arms'].values())
    mock_cases[decision] = result
prior = OUT.parent / 'l3-retrieval-opt-20261111-01/aiperf-resume-20261112-01'
assert all(sha(prior / name) == value['sha256'] for name, value in read(prior / 'delivery-sha256.json')['files'].items())
changed = checks['changed_existing_files']
new = checks['new_source_files']
counts = {}
for name in ('m8-directed-final-02.log', 'm0-directed.log'):
    p = OUT / name
    if p.exists():
        test_names = re.findall(r'^=== RUN\s+(\S+)', p.read_text(encoding='utf-8', errors='replace'), re.M)
        counts[name] = dict(top_tests=sum('/' not in name for name in test_names),
                            subtests=sum('/' in name for name in test_names))
lines = [
    'RouteCache 答案复核影子接入验收（2026-11-12）',
    '结论：已实现默认关闭的影子接入；按用户选择使用Mock判定模型，编译、回归、竞态与三态HTTP黑盒通过。',
    '未开启新的缓存放行路径；模型Equivalent仅为影子意见，不改变原Hit、Entry、Score、Margin或原拒绝。',
    '',
    '实现范围：',
    '1. M0：reuse_shadow配置、有效默认、严格有界校验、默认关闭样例。',
    '2. M8：完整证明/明确冲突/未能证明三态；仅允许通过硬围栏的未知单问进入有界影子检索、重排、三文本复核。',
    '3. M12：有效参数逐字段装配，保持原运行模式与鉴权。',
    '4. 明确数值/单位/否定/所求/输出合同冲突、历史/证据/上下文及七围栏/TTL异常不送模型放宽。',
    '5. 总时限、最多2候选、非等待并发槽、进程调用预留上限、取消与Quiesce回收；新增出站无环境代理/重试/重定向。',
    '6. Stats只含计数与延时，关闭时新增快照缺席；不记录完整正文、答案、密钥、模型响应或敏感URL。',
    '',
    '实际验证：',
]
for item in checks['checks']:
    lines.append('  ' + item['name'] + ': exit ' + str(item['exit_code']) + ', ' + f"{item['seconds']:.2f}s")
lines.extend([
    '  假模型HTTP黑盒：默认关闭时判定调用0；启用时完整问题/候选原问题/完整答案进入判定，Equivalent计数增加，但用户仍收到原MISS及原origin测试正文。',
    '  Mock分别返回Equivalent、Different、Unknown，各自独立进程中对应计数+1、其余不增，真实主路径均保持原MISS和origin正文。',
    '  三轮共6个测试网关均退出0、无强杀；所有自有PID和监听端口已清理。',
    '  该黑盒使用自有回环假服务和memory向量库、原生HTTP seed；不伪称真实BGE/LLM或真实向量召回质量测试。',
    '  独立审查发现并关闭：Qdrant锁对象复制、直构配置校验差异、未知任务中明确所求冲突遗漏；另补禁用L3但启用影子的直构拒绝。',
    '  race仅测试映像沿用已验证的Windows固定image链接兼容参数，生产构建保持普通参数。',
    '  全仓测试前后源码SHA一致；此前4Mock压测126份封存文件哈希一致。',
    '',
    '当前限制：',
    '  本轮按用户要求使用受控Mock判定，不运行真实判定模型；真实准确率、抗注入能力、候选召回及命中/延时收益均NOT_RUN。',
    '  BGE embedding/reranker不是三文本判定模型。httptest或黑盒Equivalent不证明语义正确率。',
    '  staged核可提前取消父调用，影子也随之取消；离线评估可显式用legacy，不剥离请求取消。',
    '  MaxCalls为单进程调用预留上限，取消可消耗名额而没有HTTP出站；不能当实际出站计数。',
    '  同步影子具有真实计算与等待成本，本轮未做真实性能对照。',
    '  本轮没有改知识库、旧测试数据或既有阈值；没有实际缓存放行、真实模型质量或正式B24性能验收。',
    '',
    '既有文件改动：', *['  ' + name for name in changed],
    '新增源码：', *['  ' + name for name in new],
    '',
    '证据：checks-' + args.attempt + '/checks.json、independent-review.json、' + args.blackbox + '/receipt.json、各原始日志与before源码备份。',
    '后续执行提示词见NEXT-STEP.txt。',
])
with (OUT / 'REPORT.txt').open('x', encoding='utf-8') as stream:
    stream.write('\n'.join(lines) + '\n')
with (OUT / 'NEXT-STEP.txt').open('x', encoding='utf-8') as stream:
    stream.write('继续本轮RouteCache影子验证，判定模型仍按用户选择使用Mock。先读REPORT.txt及checks/独立审查/三态HTTP黑盒收据，核对当前源码SHA。影子意见继续不用于缓存放行，保持原缓存行为；在独立进程、隔离只读知识库和新输出目录中冻结源码/二进制/Mock脚本/响应序列/全部预算后，扩展并发与压力下的三态、取消、预算耗尽和资源关闭模拟。Mock响应必须明确是受控脚本结果，不按预期HIT或GT白名单修改生产行为，不将Equivalent模拟计数称为语义准确率或实际L3命中提升。保留所有原始记录、错误、性能分位和未知项，不改旧数据、围栏或阈值。若后续决定测试真实判定模型，再明确Endpoint/Model/凭据环境变量或无鉴权约定，另行冻结并审查新留出集。\n')
receipt = dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(), all_checks_pass=True,
     changed_existing_files=changed, new_source_files=new, source_sha256=tested,
     check_receipt=str(CHECKS / 'checks.json'), blackbox_receipt=str(OUT / args.blackbox / 'receipt.json'),
     mock_decisions_tested=list(mock_cases), judge_mode='user-requested mock simulation',
     directed_test_counts=counts, real_model_evaluated=False, actual_reuse_enabled=False,
     source_unchanged_during_validation=True)
with (OUT / 'FINAL-RECEIPT.json').open('x', encoding='utf-8') as stream:
    json.dump(receipt, stream, ensure_ascii=False, indent=2)
files = {p.relative_to(OUT).as_posix(): dict(sha256=sha(p), bytes=p.stat().st_size)
         for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name != 'delivery-sha256.json'}
with (OUT / 'delivery-sha256.json').open('x', encoding='utf-8') as stream:
    json.dump(dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(), files=files), stream, indent=2)
print(json.dumps(dict(all_checks_pass=True, changed_existing_files=changed, new_source_files=new,
      sealed_files=len(files), real_model_evaluated=False), ensure_ascii=False))
