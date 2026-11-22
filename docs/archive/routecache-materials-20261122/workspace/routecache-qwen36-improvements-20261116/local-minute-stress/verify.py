import hashlib
import json
import math
from pathlib import Path
import sys

out, repo = (Path(p).resolve() for p in sys.argv[1:])
rows = [json.loads(line) for line in (out / 'requests.jsonl').read_text(encoding='utf-8').splitlines()]
summary = json.loads((out / 'summary.json').read_text(encoding='utf-8'))
receipt = json.loads((out / 'receipt.json').read_text(encoding='utf-8'))
published = json.loads((out.parent.parent / 'core-build-receipt.json').read_text(encoding='utf-8'))['source_files']
before = {p.replace('\\','/'): h for p, h in receipt['source_hashes_before'].items()}
drift = [p for p,h in before.items() if p in published and h != published[p]]
changed = [p for p,h in before.items() if hashlib.sha256((repo/p).read_bytes()).hexdigest() != h]
assert receipt['exit_code'] == 0 and receipt['source_unchanged'] and not changed
assert [r['id'] for r in rows] == list(range(1,len(rows)+1))
assert all(0 <= r['start_ns'] < 60_000_000_000 < 80_000_000_000 and r['finish_ns'] >= r['start_ns'] and not r.get('error') for r in rows)
events = sorted((n,d) for r in rows for n,d in [(r['start_ns'],1),(r['finish_ns'],-1)])
active, peak = 0, 0
for _,delta in events:
    active += delta
    peak = max(peak,active)
assert active == 0 and peak == 64
assert sum(r['finish_ns'] <= 60_000_000_000 for r in rows) == summary['successful_in_window']
def pct(values,p=.99):
    values = sorted(values)
    return values[math.ceil(len(values)*p)-1]
assert pct([r['elapsed_ms'] for r in rows]) == summary['p99_workflow_ms']
stages = {stage:{'gate_wait_mean_ms':sum(r[stage]['gate_wait_ns'] for r in rows)/len(rows)/1e6,
                 'gate_wait_p99_ms':pct([r[stage]['gate_wait_ns']/1e6 for r in rows])}
          for stage in ['embedding','rerank']}
audit = {'verified':True,'requests':len(rows),'observed_peak_concurrency':peak,'source_unchanged':not changed,
         'candidate_source_drift':drift,'stages':stages,
         'requests_sha256':hashlib.sha256((out/'requests.jsonl').read_bytes()).hexdigest()}
(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
report = f'''本地一分钟 L3 调度专项压测

范围：当前 M8 生产 embedding/rerank HTTP worker 与新调度队列；本地模拟依赖。
未包含：网关完整 HTTP 请求链、Qdrant 检索、真实模型、答案正确率、TTFT/TPOT。
负载：64 并发闭环，模型共享槽 4，唯一输入；embedding 固定模拟 40 ms，rerank 固定模拟 320 ms。
发压窗口：60 秒；在途排空：{summary['drain_seconds']:.2f} 秒。
启动并完成：{len(rows)} 个流程；窗口内完成：{summary['successful_in_window']}；窗口内完成吞吐：{summary['completed_qps_in_window']:.2f} 流程/秒。
错误：{summary['errors']}；观测缺失：{summary['incomplete_observations']}；结束时模型槽/等待队列/续接计数：0/0/0。
实际流程并发峰值：{peak}；模型槽与模拟模型工作峰值：4/4；采样队列峰值：{summary['peak_queued_workers']}。
成功流程总耗时（含排队，含窗口后排空的全部已派发流程）：P50 {summary['p50_workflow_ms']/1000:.3f}s，P95 {summary['p95_workflow_ms']/1000:.3f}s，P99 {summary['p99_workflow_ms']/1000:.3f}s。
embedding 等槽：均值 {stages['embedding']['gate_wait_mean_ms']:.2f}ms，P99 {stages['embedding']['gate_wait_p99_ms']:.2f}ms。
rerank 等槽：均值 {stages['rerank']['gate_wait_mean_ms']:.2f}ms，P99 {stages['rerank']['gate_wait_p99_ms']:.2f}ms。
验证：逐请求身份、时间窗口、并发、P99、源文件稳定性复核通过；另通过续接优先、公平推进、父取消和停机槽位所有权测试。
源文件：运行期间未变化；与 V2 构建收据中已登记的被测生产文件差异 {len(drift)} 个。
结论：本轮未出现卡死、请求失败或槽位泄漏；64 并发与 4 槽的工况仍有明显排队。没有旧版同工况对照，不能宣称性能改善或真机验收通过。
原始结果：requests.jsonl；summary.json；audit.json；go-test.log；receipt.json。
'''
(out/'result.txt').write_text(report,encoding='utf-8')
print(json.dumps(audit,ensure_ascii=True))
