"""Render the reviewable report from analyze_p50.py outputs, without raw rereads."""
from pathlib import Path
import json

P=Path(__file__).resolve().parent
x=json.loads((P/'analysis.json').read_text(encoding='utf8'))
def f(v):return '—' if v is None else f'{v:.6f}'
def ratio(a,b):return (b/a-1)*100
def dist(s):return ' / '.join(f(s.get(k)) for k in ('mean','p50','p95','p99'))
def m(s,k):return s[k].get('mean')
names={'mock-a_to_mock-a_MISS':'快→快 MISS','mock-a_to_mock-b_MISS':'快→慢 MISS','mock-b_to_mock-a_MISS':'慢→快 MISS','mock-b_to_mock-b_MISS':'慢→慢 MISS','correct_HIT':'正确 HIT','ALL_COMMON':'全部共同输入'}
lines=['# P50 请求分组与共同输入诊断','',
'## 结论','',
'两项 P50 退化真实存在，主要受损人群是直连时落快节点、经过网关后仍需回源的共同输入；其中快→快 MISS 也大范围变慢，因此不能解释成只有分组比例变化或“统计假象”。慢节点请求整体改善、正确 HIT 改善，与快节点 MISS 变慢可以同时发生。',
'',
'原生 D 的中位数恰好落在 5904 条快节点与 5903 条慢节点的分界：TTFT P50 是最大快样本 245.786000 ms，TPOT P50 是最大快样本 12.333480392157 ms/Mock 工作单位。G 中位数落在忙快节点 MISS 内部。样本奇偶及两分布交界决定 D 中位数的位置；快节点 MISS 的实际排队与 decode 膨胀决定 G 的较高中位数。不能把整个变化全部归于任一因素。',
'',
'## 数据闭合与统计定义','',
'- D=11807，G=20028；共同 session/input=11807，D 独有=0，G 新增前缀=8221。全部 payload SHA 与冻结输入逐一相等，消费集合分别等于输入前11807/20028条。无首波、最慢样本、异常或分组筛除。',
'- 逐请求 TTFT 使用原生 profile_export.jsonl 的 time_to_first_token；TPOT 从完整原始 SSE 首末非空正文时间差/(声明工作单位 N−1) 独立重算，并逐条核对原生 inter_token_latency。HIT 单帧 TPOT=0。',
'- 原生 owning source `aiperf/metrics/metric_dicts.py:54-105` 的标量聚合排序后按零基 `(n−1)×q` 线性插值。源码当前文件 SHA 已记录；未声称它有独立的运行时冻结副本。更强的数值证据是两臂 TTFT/TPOT 的 P50/P95/P99 从全部逐条记录重算均与保留原生结果在1e−7内相等。',
'- MISS 节点和排队/执行数据来自两台 Mock 的物理 `mock_request_stages`，按真实回源 request_id 唯一关联；G HIT 均无物理回源、Do=0。正确性采用保留的3746次 SAFE_REPLAY 全量验收，不把本脚本误称为一次新的内容协议审计。',
'',
'| 指标 | D 原生 P50 | G 原生 P50 | 变化 |','| --- | ---: | ---: | ---: |']
for key,label in [('time_to_first_token','TTFT ms'),('inter_token_latency','TPOT ms/Mock单位')]:
 a=x['native_values']['D'][key]['p50'];b=x['native_values']['G'][key]['p50']
 lines.append(f'| {label} | {a:.12f} | {b:.12f} | +{ratio(a,b):.4f}% |')
lines+=['','## 全量与分组分布','','每个单元格按“均值 / P50 / P95 / P99”。所有 TPOT 单位均为 ms/Mock 工作单位。','',
'| 分组 | n | 占本臂% | TTFT ms | TPOT |','| --- | ---: | ---: | --- | --- |']
for k in ['D/ALL','G/ALL','D/COMMON','G/COMMON','D/NEW','G/NEW','D/REPEAT','G/REPEAT','G/HIT','G/MISS','G/NEW/MISS','G/REPEAT/HIT','G/REPEAT/MISS','D/mock-a','G/mock-a','D/mock-b','G/mock-b']:
 s=x['groups'][k];lines.append(f'| {k} | {s["n"]} | {s["share_arm_pct"]:.4f} | {dist(s["ttft_ms"])} | {dist(s["tpot_ms"])} |')
lines+=['','D使用原生双URL round_robin。按cohort分开后，D/NEW 快/慢=2884/3020，D/REPEAT 快/慢=3020/2883；NEW P50 与 REPEAT P50 本身也跨越不同分布，不能仅凭某一总体分位将所有普通请求归为同一种变化。','',
'## 共同输入按实际节点配对','','占比的分母分别为11807共同输入、20028条G请求。分位是组内原值分位；两臂分位之差不等于逐对差值分位。逐对差值完整保存在 analysis.json / paired-requests.csv。','',
'| 组 | n | 占共同% / 占G% | D TTFT 均/P50/P95/P99 | G TTFT 均/P50/P95/P99 | TTFT变慢n |',
'| --- | ---: | ---: | --- | --- | ---: |']
for k in names:
 s=x['paired'][k];lines.append(f'| {names[k]} | {s["n"]} | {s["share_common_pct"]:.4f} / {s["share_G_pct"]:.4f} | {dist(s["D"]["ttft_ms"])} | {dist(s["G"]["ttft_ms"])} | {s["ttft_worse"]} |')
lines+=['','| 组 | D TPOT 均/P50/P95/P99 | G TPOT 均/P50/P95/P99 | TPOT变慢n | 两项同时变慢n | 同工作单位数n |',
'| --- | --- | --- | ---: | ---: | ---: |']
for k in names:
 s=x['paired'][k];lines.append(f'| {names[k]} | {dist(s["D"]["tpot_ms"])} | {dist(s["G"]["tpot_ms"])} | {s["tpot_worse"]} | {s["both_worse"]} | {s["output_units_equal"]} |')
lines+=['','共同输入正确 HIT 共2428：原D快节点1275、慢节点1153；两项均全部改善。G另有1318个正确HIT来自新增前缀。HIT配对仅33对输出工作单位数相同，SAFE_REPLAY允许返回已有正确语义答案；此处不能假设所有配对的输出长度、正文或占用轨迹相等。全部MISS节点配对的工作单位数均相同，但占用/到达/反馈仍未被控制。共同输入全体TTFT变慢4630（39.2140%），其中快→快3069、快→慢1552、慢→慢9；TPOT变慢4624。该统计是两次实际观测差异，并非“网关使这些请求变慢”的控制变量因果估计。','',
'### NEW / REPEAT 在节点配对内的分布','',
'| 队列 | 配对组 | n | D/G TTFT均值 | D/G TPOT均值 | D/G TTFT P50 | D/G TPOT P50 |',
'| --- | --- | ---: | --- | --- | --- | --- |']
for co,cg in x['paired_cohorts'].items():
 for k,s in cg.items():
  if not s['n']:continue
  lines.append(f'| {co} | {names[k]} | {s["n"]} | {f(m(s["D"],"ttft_ms"))} / {f(m(s["G"],"ttft_ms"))} | {f(m(s["D"],"tpot_ms"))} / {f(m(s["G"],"tpot_ms"))} | {f(s["D"]["ttft_ms"].get("p50"))} / {f(s["G"]["ttft_ms"].get("p50"))} | {f(s["D"]["tpot_ms"].get("p50"))} / {f(s["G"]["tpot_ms"].get("p50"))} |')
lines+=['','### G新增输入前缀','','| 组 | n | 占G% | TTFT均/P50/P95/P99 | TPOT均/P50/P95/P99 |','| --- | ---: | ---: | --- | --- |']
for k in ['ALL','NEW','REPEAT','HIT','MISS','mock-a','mock-b']:
 s=x['groups']['G/EXTRA/'+k];lines.append(f'| {k} | {s["n"]} | {s["share_G_pct"]:.4f} | {dist(s["ttft_ms"])} | {dist(s["tpot_ms"])} |')
lines+=['','共同输入G TTFT P50=320.500900、TPOT P50=13.5876865，新增前缀分别320.613500、13.6309019；总体320.528350、13.6077843。新增前缀不能解释共同输入中的退化，也不能删去以改善总体结论。','',
'## 实际排序位置','',
'| 臂/指标 | 样本n | 一基中位位置 | 两端值 | 两端节点/请求 |',
'| --- | ---: | --- | --- | --- |']
for role,ms in x['median_order'].items():
 for metric,s in ms.items():
  a,b=s['endpoints'];lines.append(f'| {role}/{metric} | {s["n"]} | {s["one_based_ranks"]} | {f(a[metric])} / {f(b[metric])} | {a["node"]}:{a["label"]} / {b["node"]}:{b["label"]} |')
lines+=['','- D：全部5904条快节点TTFT≤245.786，全部5903条慢节点TTFT≥475.4291；TPOT快节点≤12.3334804、慢节点≥19.4628778。第5904条恰是快节点最大值，奇数中位数无跨节点平均。完整邻域见 median-neighborhood.csv。',
'- G：TTFT中位点下侧3746个HIT加6268条快节点MISS，合计到第10014位；第10014/10015条分别320.5224/320.5343，两条实际queue=58.012/51.063ms，决策快节点raw_inflight均为16。TPOT中位两端13.607639655/13.607929032为快节点MISS，queue=114.980/118.320ms，决策raw_inflight均18。',
'- G快慢TPOT尾部有少量重叠（快最大15.8076、慢最小14.9277），但中位两端仍明确属于快节点MISS；G TTFT快慢尾部也有少量重叠，不可宣称完全分离。',
'',
'## 真实受损人群与阶段证据','',
'快→快 MISS 3077条，占共同输入26.061%、全部G15.3635%；3069条两项同时变慢。TTFT均值189.321670→323.116396（+70.6706%），TPOT均值7.159211→13.147060（+83.6384%）。它们沿用同一快节点，不能用“改到慢节点”解释。',
'',
'| 快→快子组 | n | D/G TTFT均 | D/G TPOT均 | G queue均 | TTFT/TPOT变慢n |',
'| --- | ---: | --- | --- | ---: | --- |']
for k,s in x['fast_to_fast'].items():
 lines.append(f'| {k} | {s["n"]} | {f(m(s["D"],"ttft_ms"))} / {f(m(s["G"],"ttft_ms"))} | {f(m(s["D"],"tpot_ms"))} / {f(m(s["G"],"tpot_ms"))} | {f(m(s["G"],"queue_ms"))} | {s["ttft_worse"]}/{s["tpot_worse"]} |')
lines+=['','| 共同节点组 | D/G queue均ms | D/G prefill均ms | D/G prefill后至首正文均ms | D/G decode_wall/N | D/G 客户端TTFT−Mock首正文均ms |',
'| --- | --- | --- | --- | --- | --- |']
for k in ['mock-a_to_mock-a_MISS','mock-a_to_mock-b_MISS','mock-b_to_mock-a_MISS','mock-b_to_mock-b_MISS']:
 s=x['paired'][k];vals=[]
 for key in ('queue_ms','prefill_ms','post_prefill_first_ms','backend_d_ms','client_minus_backend_first_ms'):
  vals.append(f'{f(m(s["D"],key))} / {f(m(s["G"],key))}')
 lines.append('| '+names[k]+' | '+' | '.join(vals)+' |')
lines+=['','阶段解读：','',
'- 直接观测：快→快 D queue均0，G均66.863387ms；prefill仍约120ms。Mock从prefill结束到第一正文发送的阶段均值也增长；物理decode_wall/N从8.599478→15.795660。客户端TPOT发生在首正文之后，前置queue不能解释TPOT退化，decode服务膨胀是独立、可观测的伴随事实。',
'- 直接观测：2861条快→快出现正queue，占该组92.9802%、共同输入24.2314%、全部G14.2850%，这些请求TTFT和TPOT全部变慢。其决策时快节点raw_inflight均16.891646；全快→快均16.720182。按决策raw_inflight分层的完整分布见analysis.json，16/17/18/19档分别1198/1080/287/299条；queue均45.645/74.885/104.717/134.201ms。',
'- 直接观测：快→快G handler内dispatch启动均9.266399ms，lookup结束均9.165912ms；client TTFT减Mock首正文均差9.570527ms（D0.117754ms）。这些边界差含客户端、传输、网关、时钟与重叠，不能精确归因成单一“缓存耗时”。',
'- 已核实源码机制：冻结Mock `mock-main.frozen.go.txt:455-481`（源码blob SHA249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa，二进制9ae942…身份闭合见父目录mock-source-identity.json）按whole-request inflight（包含queue/prefill/decode）计算每步TPOT：≤6为base，>6为base×min(4,1+(inflight−6)×0.08)。755-868行每个输出单位重新读该占用并Sleep，首个非空SSE帧等待8个单位后发送。这证明占用相关decode放大会同时抬高首正文等待与后续TPOT；不能把这项占用当作decode-only batch size。',
'- G快节点承担10897次回源（MISS的66.9267%）；D快节点5904次且queue全0。重分流后快节点的queue和decode占用变重，慢节点queue则从336.088891ms降到0.025123ms。backend decode_wall/N包含首帧前8个单位；客户端TPOT=(首末正文间隔)/(N−1)采用不同边界，不能数值等同。仅靠配对统计无法分离guard、S1、缓存、客户端闭环或总吞吐提升的因果贡献，也无法重建每个单位Sleep前的精确历史inflight。',
'- 未知：同一请求若在相同到达/反馈/占用下撤销某组件会怎样。当前D/G是不同时间的闭环轨迹，不能由这些记录还原该反事实。无需为本诊断增加负载。',
'',
'### G第3分钟以后仍存在的配对差异','',
'按G首次credit+120秒分组，已在guard持续回退区间；共同前缀能覆盖的全部记录原样纳入。这里展示同节点快MISS的损伤在guard停止改派后仍存在，不能全部归因于此前733次改派。','',
'| 配对组 | n | D/G TTFT均ms | D/G TPOT均 | 两项同时变慢n |',
'| --- | ---: | --- | --- | ---: |']
for k,s in x['paired_G_minute3_onwards'].items():
 lines.append(f'| {names[k]} | {s["n"]} | {f(m(s["D"],"ttft_ms"))} / {f(m(s["G"],"ttft_ms"))} | {f(m(s["D"],"tpot_ms"))} / {f(m(s["G"],"tpot_ms"))} | {s["both_worse"]} |')
lines+=[
'',
'## 复现与证据','',
'```powershell',
f'python "{P / "analyze_p50.py"}"',
f'python "{P / "render_report.py"}"',
'```','',
'- `input-identities.json`：所有直接读取的冻结输入、原始导出、Mock/gateway日志、聚合原值、验收与owning源码SHA。',
'- `requests-D.csv` / `requests-G.csv`：全部31835条请求，节点、TTFT/TPOT、物理阶段及可见决策占用；不将完成后输出回填决策。',
'- `paired-requests.csv`：11807对及差值。`analysis.json`：全部分组/占比、配对差值分布、NEW/REPEAT细分、快→快占用分层、原生结果。',
'- `median-neighborhood.csv`：四个排序中位点各自±8条，真实一基位置与请求ID。`per-minute-node.csv`：每分钟节点/缓存分流与分布。',
'- 脚本验证：人口完整、输入前缀与payload一致、UUID/回源唯一、SSE无错、全部逐请求TPOT与原生一致、HIT无Do、MISS有真实节点、原生P50/P95/P99完整重算匹配。新增计费0，未启动任何服务。','']
(P/'P50-ANALYSIS.md').write_text('\n'.join(lines),encoding='utf8')
print('P50-ANALYSIS.md rendered')
