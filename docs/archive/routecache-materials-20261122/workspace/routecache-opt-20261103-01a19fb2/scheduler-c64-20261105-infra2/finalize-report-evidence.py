"""Finalize derived reports without changing native evidence or acceptance rules."""
from pathlib import Path
import gzip
import hashlib
import json

HERE = Path(__file__).resolve().parent

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def canonical(rows):
    return hashlib.sha256(('\n'.join(json.dumps(r, sort_keys=True, ensure_ascii=False, separators=(',', ':')) for r in rows)+'\n').encode()).hexdigest()

def lines(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return [json.loads(line) for line in stream]

receipts = []
for i in range(1, 5):
    arm = HERE / f'arm-{i:02d}'
    path = arm / 'switch-boundaries.jsonl.gz'
    source = arm / 'switch-decisions.jsonl.gz'
    decisions = {r['request_id']:r for r in lines(source)}
    original = lines(path)
    if original and 'before' not in original[0]:
        continue
    compact = []
    for row in original:
        assert row['before'] == decisions[row['before_request_id']]
        assert row['after'] == decisions[row['after_request_id']]
        compact.append({**{k:v for k,v in row.items() if k not in ('before','after')}, 'snapshot_reference':'switch-decisions.jsonl.gz'})
    restored = [{**{k:v for k,v in row.items() if k!='snapshot_reference'}, 'before':decisions[row['before_request_id']], 'after':decisions[row['after_request_id']]} for row in compact]
    assert restored == original
    before_sha = sha(path)
    before_bytes = path.stat().st_size
    temporary = path.with_suffix('.tmp')
    with gzip.open(temporary, 'wt', encoding='utf-8', compresslevel=9) as stream:
        for row in compact:
            stream.write(json.dumps(row, ensure_ascii=False)+'\n')
    assert lines(temporary) == compact
    temporary.replace(path)
    receipts.append({'arm':i, 'boundary_count':len(original), 'source_decisions_sha256':sha(source), 'old_compressed_sha256':before_sha, 'new_compressed_sha256':sha(path), 'canonical_original_sha256':canonical(original), 'canonical_reconstructed_sha256':canonical(restored), 'lossless_exact_object_roundtrip':True, 'old_bytes':before_bytes, 'new_bytes':path.stat().st_size})
if receipts:
    (HERE/'boundary-reference-verification.json').write_text(json.dumps({'scope':'Only duplicated derived snapshots replaced by request-id references; native evidence unchanged', 'arms':receipts}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

csv_receipts = []
for i in range(1, 5):
    path = HERE/f'arm-{i:02d}'/'switch-runs.csv'
    if not path.exists():
        continue
    compressed = path.with_suffix('.csv.gz')
    data = path.read_bytes()
    compressed.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
    assert gzip.decompress(compressed.read_bytes()) == data
    csv_receipts.append({'arm':i, 'source':str(path), 'archive':str(compressed), 'uncompressed_sha256':sha(path), 'compressed_sha256':sha(compressed), 'original_bytes':len(data), 'compressed_bytes':compressed.stat().st_size, 'byte_identical_roundtrip':True})
    path.unlink()
if csv_receipts:
    (HERE/'derived-csv-archive-verification.json').write_text(json.dumps({'scope':'Only this report derived run tables, original native evidence untouched', 'arms':csv_receipts}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

producer = HERE/'switch-analysis.py'
text = producer.read_text(encoding='utf-8')
text = text.replace("out/'switch-runs.csv'", "out/'switch-runs.csv.gz'")
text = text.replace("for row in switches:f.write(json.dumps(row,ensure_ascii=False)+'\\n')", "for row in switches:f.write(json.dumps({**{k:v for k,v in row.items() if k not in ('before','after')},'snapshot_reference':'switch-decisions.jsonl.gz'},ensure_ascii=False)+'\\n')")
old = 'S1若缩短连续集中派发，同时会增加节点切换次数'
new = 'S1在本次两对实测中缩短连续集中派发，同时增加节点切换次数'
old_storage = 'switch-boundaries.jsonl.gz保存每次实际切换或最低分翻转前后完整记录，贡献差变化和分解误差'
new_storage = 'switch-boundaries.jsonl.gz保存每次实际切换或最低分翻转的前后request_id引用、贡献差变化和分解误差；完整前后快照由同目录switch-decisions.jsonl.gz逐ID无损重建，boundary-reference-verification.json保留逐项一致与规范化SHA验证'
text = text.replace(old,new).replace(old_storage,new_storage)
producer.write_text(text,encoding='utf-8')
path = HERE/'SWITCHING.md'
text = path.read_text(encoding='utf-8').replace(old,new).replace(old_storage,new_storage)
link = '慢节点连续段与短窗突发、统一1500ms尾部诊断阈值、具体评分翻转、初始化分布及证据边界见 [SWITCHING-DETAILS.md](SWITCHING-DETAILS.md)。'
if link not in text:
    text += '\n'+link+'\n'
path.write_text(text,encoding='utf-8')

path = HERE/'ANALYSIS.md'
text = path.read_text(encoding='utf-8')
marker = '统计时间窗口勘误：'
if marker not in text:
    rows = []
    for arm in read(HERE/'SUMMARY.json')['arms']:
        duration = read(HERE/f'arm-{arm["index"]:02d}'/'native-all-metrics.json')['benchmark_duration']['avg']
        rps = arm['native_request_throughput']['avg']
        rows.append(f'|{arm["index"]}|{duration:.9f}|{arm["issued"]/rps:.9f}|')
    text += '\n'+marker+'预注册文字“same denominator as native RPS”的假设不成立。原生 request_throughput 原样保留，AIPerf以 metric_results.observation_duration 为其时间窗；benchmark_duration 为最晚响应减最早请求。Mock工作吞吐始终按预注册公式 sum(Mock工作单位)/native benchmark_duration 计算，未换分母、未重算原生RPS、未改保留门。下表第二时间窗仅由成功请求数/原生RPS反推展示，不冒充原生导出字段。\n\n|臂|工作吞吐分母 benchmark_duration sec|原生RPS隐含 observation_duration sec|\n|---|---:|---:|\n'+'\n'.join(rows)+'\n'
path.write_text(text,encoding='utf-8')
print(json.dumps({'compacted_arms':len(receipts), 'bytes_saved':sum(r['old_bytes']-r['new_bytes'] for r in receipts), 'directory_bytes':sum(p.stat().st_size for p in HERE.rglob('*') if p.is_file())}))
