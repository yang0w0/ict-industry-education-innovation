"""Closed C64 paired numbers, queue tradeoffs and C30 configuration parity."""
import json
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import sha,save,utc

s=json.loads((HERE/'SUMMARY.json').read_text('utf-8'))
verification=json.loads((HERE/'verification.json').read_text('utf-8'))
prior=json.loads((BASE/'heterogeneous-c30-20261105/verification.json').read_text('utf-8'))
assert verification['normalized_config_SHA256']==prior['normalized_config_SHA256']
arms={a['index']:a for a in s['arms']}
lines=['# C64基线与网关数值','',
       '节点、网关配置、二进制、输入、worker8、record processor4及观测与C30相同。本轮客户端并发64，每臂60秒；跨轮归一化网关配置SHA一致。C30与C64未交错做并发因素ABBA，跨轮差值仅作描述。', '',
       '|指标|基线①|网关①|基线②|网关②|','|---|---:|---:|---:|---:|']
rows={}
for metric,fn in [('TTFT均值(ms)',lambda a:a['native_TTFT_ms']['avg']),('TTFT P95(ms)',lambda a:a['native_TTFT_ms']['p95']),
    ('TTFT P99(ms)',lambda a:a['native_TTFT_ms']['p99']),('全请求TPOT均值',lambda a:a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']),
    ('NEW窗口P99',lambda a:a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99']),('RPS',lambda a:a['native_request_throughput']['avg']),
    ('完成数',lambda a:a['issued']),('真实回源',lambda a:a['real_backend_calls']),('Mock工作量',lambda a:a['backend_work_Mock_units']),
    ('后端排队均值(ms)',lambda a:next(r['avg'] for r in a['stage_distributions'] if r['stage']=='backend/queue_wall_ms'))]:
    values=[fn(arms[i]) for i in (1,2,4,3)];rows[metric]=values
    lines.append('|'+metric+'|'+'|'.join(f'{v:.5f}' if isinstance(v,float) else str(v) for v in values)+'|')
lines += ['', '基线为等权轮询，网关为动态调度，两者都启用相同完整缓存。TPOT与NEW窗口单位ms/Mock工作单位，不是真实模型token。', '',
          '|配对|指标|动态相对轮询变化|','|---|---|---:|']
for r in s['comparisons']:
    lines.append(f'|{r["order"]}|{r["metric"]}|{r["relative_change"]*100:+.3f}%|')
lines += ['', '|臂|路由|快节点回源|慢节点回源|快占比|快排队均值(ms)|慢排队均值(ms)|HIT|',
          '|---|---|---:|---:|---:|---:|---:|---:|']
for i,a in arms.items():
    f=a['per_node']['mock-a'];b=a['per_node']['mock-b']
    lines.append(f'|{i}|{a["variant"]}|{f["origin_calls"]}|{b["origin_calls"]}|{100*f["origin_calls"]/(f["origin_calls"]+b["origin_calls"]):.3f}%|{f["queue_ms"]["avg"]:.5f}|{b["queue_ms"]["avg"]:.5f}|{a["cache_status_counts"]["HIT"]}|')
lines += ['', 'TTFT降低与排队降低是不同结论；以各配对实际数值判断，不相加阶段P99、不用总体P99差当组件开销。固定并发闭环会补发，完成数、HIT和后端工作量不截齐；吞吐改善不能自动称为NEW生成加速。', '',
          f'四臂共{sum(a["issued"] for a in arms.values())}条，全成功；错误、超时、取消、原生记录/TPOT缺失为0。实际并发峰值均64；均值分别'+
          '/'.join(f'{arms[i]["observed_read_marker_concurrency"]["mean"]:.3f}' for i in (1,2,3,4))+'，边界为请求start至原生reader-loop后标记，非连接释放。', '',
          '原始完整指标、分组和资源见[完整指标表](complete-metrics.html)，JSON/CSV/JSONL及真实CLI见[索引](evidence-index.json)。本轮为路由依赖组实验，不是直连D/O或PPU/Qwen验收；B24源码不变、B25不保留决定不变。', '',
          '本轮保守计费1000秒；累计48262/86400秒，保护预留14640秒不动，可用23498秒。MC/其他应用未干预。', '']
(HERE/'ANALYSIS.md').write_text('\n'.join(lines),'utf-8')
save(HERE/'comparison-columns.json',{'columns':['baseline_forward','gateway_forward','baseline_reverse','gateway_reverse'],'metrics':rows,
    'C30_C64_normalized_gateway_configuration_equal':True,'configuration_sha256':verification['normalized_config_SHA256']})
with (HERE/'RESULT.md').open('a',encoding='utf-8') as f:
    f.write('\n## 基线与网关并列数值\n\n见[并列指标与排队、派发解释](ANALYSIS.md)，及[机器可读数值](comparison-columns.json)。\n')
manifest=HERE/'publication-manifest.json';backup=HERE/'publication-manifest-initial.json'
shutil.copyfile(manifest,backup);value=json.loads(manifest.read_text('utf-8'))
value.update(at_utc=utc(),previous_manifest_sha256=sha(backup))
value['files'].update({str(HERE/n):sha(HERE/n) for n in ('RESULT.md','ANALYSIS.md','comparison-columns.json','analyze.py')})
save(manifest,value)
print(json.dumps({'native_requests':sum(a['issued'] for a in arms.values()),'configuration_equal_to_C30':True,'metrics':rows}))
