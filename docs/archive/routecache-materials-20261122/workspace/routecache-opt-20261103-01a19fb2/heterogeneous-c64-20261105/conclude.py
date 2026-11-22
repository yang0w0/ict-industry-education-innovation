"""Seal the measured C64 tradeoffs and direct slowest1% evidence."""
import json
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from helpers import save,sha,utc
s=json.loads((HERE/'SUMMARY.json').read_text('utf-8'))
tails=json.loads((HERE/'tail-evidence.json').read_text('utf-8'))
assert sum(r['tail_count'] for r in tails['summaries'])==84
assert all(r['backends']=={'mock-b':r['tail_count']} and r['cache_paths']=={'MISS':r['tail_count']} for r in tails['summaries'])
assert all(r['phases']['gateway_pre_dispatch_ms']['count']==r['tail_count'] for r in tails['summaries'])
text='''
## 本轮判断

C64下动态网关没有稳定的整体收益：TTFT P99正/反序降低2.00%/2.36%，P95降低19.74%/23.30%，但TTFT均值增加21.30%/6.94%；RPS一组下降0.96%，另一组增加15.26%。全请求TPOT均值改善9.21%/21.81%，NEW窗口P99改善9.62%/10.17%。不能只用改善的分位数宣布调度优化成功。

动态组85.02%/87.12%的真实回源落在快节点，轮询约50%。快节点排队均值从约13ms升至681/694ms；全部回源的排队均值从392ms升至634/651ms。这些是直接阶段观测；不以总体分位数相减解释组件开销。

每臂最慢ceil(N×1%)共84条，全部为慢节点MISS。其后端排队均值约800ms、prefill约240ms、prefill后至首正文约514–515ms。派发前耗时也已从原Gateway单调边界逐条关联，完整分布与覆盖数见[尾部证据](tail-evidence.json)及[逐请求CSV](tail-requests.csv)。缺测不补零，后端精确入场占用仍未知。沿用Mock入场时一次计算排队等待的语义，没有修改Sleep、曲线或分块。

四臂真实回源为1605/1609/1599/1605次，后端工作量80938/81339/80385/80938个Mock单位，基本稳定；HIT为473/441/566/322。闭环完成数和缓存轨迹不同，第二组RPS提高不能直接称为NEW生成加速。

本轮无新代码优化；冻结B24保持，B25不保留决定不变。结果只属于本次C64快慢双节点、同缓存路由依赖组对照，不是直连D/O或整体目标验收。
'''
with (HERE/'ANALYSIS.md').open('a',encoding='utf-8') as f:f.write(text)
with (HERE/'RESULT.md').open('a',encoding='utf-8') as f:f.write('\n## 结论\n\n动态P95/P99有所改善，但均值恶化、吞吐方向不一致，后端排队均值增加；无稳定整体收益。详见[分析与尾部归因](ANALYSIS.md)。\n')
manifest=HERE/'publication-manifest.json';backup=HERE/'publication-manifest-before-tail.json'
shutil.copyfile(manifest,backup);value=json.loads(manifest.read_text('utf-8'))
value.update(at_utc=utc(),previous_manifest_sha256=sha(backup))
value['files'].update({str(HERE/n):sha(HERE/n) for n in ('RESULT.md','ANALYSIS.md','tail-evidence.json','tail-requests.csv','tails.py','conclude.py')})
save(manifest,value)
print(json.dumps({'all_native_requests':sum(a['issued'] for a in s['arms']),'tail_requests':84,
                  'gateway_dispatch_boundary_coverage':84,'stable_overall_routing_win':False,'retained_version':'B24'}))
