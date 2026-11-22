"""Describe observed routing/queue tradeoffs without attributing percentile sums."""
import json
from pathlib import Path
import sys
import shutil

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from helpers import sha,save,utc

s=json.loads((HERE/'SUMMARY.json').read_text('utf-8'))
arms={a['index']:a for a in s['arms']}
lines=['# C30结果解释','',
       '正反序两组动态调度TTFT P99分别降低19.13%/13.06%，RPS分别提高23.82%/10.11%。均值改善13.66%/0.46%，全请求TPOT改善20.24%/11.80%，NEW窗口P99改善32.74%/2.84%；后两项波动明显，不能只选正序宣布目标达成。','',
       '|臂|路由|真实回源|快节点占比|后端排队均值(ms)|后端排队P99(ms)|后端Mock工作量|HIT|',
       '|---|---|---:|---:|---:|---:|---:|---:|']
queue={}
for i,a in arms.items():
    q=next(r for r in a['stage_distributions'] if r['stage']=='backend/queue_wall_ms')
    fast=a['per_node']['mock-a']['origin_calls'];slow=a['per_node']['mock-b']['origin_calls']
    assert q['count']==fast+slow==a['real_backend_calls']
    queue[i]=q
    lines.append(f'|{i}|{a["variant"]}|{fast+slow}|{100*fast/(fast+slow):.3f}%|{q["avg"]:.5f}|{q["p99"]:.5f}|{a["backend_work_Mock_units"]}|{a["cache_status_counts"]["HIT"]}|')
lines += ['',
          f'正序后端排队均值{queue[1]["avg"]:.3f}→{queue[2]["avg"]:.3f}ms，反序{queue[4]["avg"]:.3f}→{queue[3]["avg"]:.3f}ms。动态并未普遍减少后端等待：快节点承担更多请求，其排队增加；慢节点排队下降。客户端尾延迟仍下降，这是本次异构节点路由的端到端结果，不能称为后端排队优化成功，也不能把组件P99相加或相减解释原因。', '',
          '两轮轮询的真实回源均1189次、59761个Mock工作单位；动态分别1422次/71226单位、1338次/67084单位。动态没有通过减少后端工作或拒绝请求换低延迟；闭环补发使请求数、命中数和工作量随之变化。新增完成量不能全部称为NEW生成加速。', '',
          '实际并发均值按臂29.422/29.721/29.671/29.428，峰值均30。总计6752条全部成功，错误、超时、取消和缺测记录为0，HIT上额外回源为0。所有源文件、原生统计、分组和资源见完整表。', '',
          '这是完整缓存相同条件下的既有路由依赖组对照，动态包含其按契约装配的采集/注册/前缀能力。不是直连D/O，也不是C30与原单节点C64的控制变量比较；原C64结论及B25不保留决定不变。没有新代码优化或正式验收资格。', '',
          '来源：SUMMARY.json、comparisons.csv、verification.json；原始统计字段逐值核对已通过。', '']
(HERE/'ANALYSIS.md').write_text('\n'.join(lines),'utf-8')
with (HERE/'RESULT.md').open('a',encoding='utf-8') as f:
    f.write('\n## 结果解释\n\n[调度收益、排队转移与后端负载变化](ANALYSIS.md)。两组P99和吞吐改善，但后端排队均值未下降，不称为减少排队的优化成功。\n')
manifest=HERE/'publication-manifest.json'
backup=HERE/'publication-manifest-initial.json'
shutil.copyfile(manifest,backup)
prior=json.loads(manifest.read_text('utf-8'))
prior.update(at_utc=utc(),previous_manifest_sha256=sha(backup))
prior['files'].update({str(HERE/n):sha(HERE/n) for n in ('RESULT.md','ANALYSIS.md','analyze.py')})
save(manifest,prior)
print(json.dumps({'backend_queue_mean_ms':{str(i):q['avg'] for i,q in queue.items()},'all_native_requests':sum(a['issued'] for a in arms.values()),'report':'RESULT.md'}))
