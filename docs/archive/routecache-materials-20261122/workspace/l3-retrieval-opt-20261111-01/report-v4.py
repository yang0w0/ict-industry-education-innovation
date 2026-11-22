"""Summarize immutable raw evidence without replacing failed historical attempts."""
import csv
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(name):return json.loads((h.OUT/name).read_text(encoding='utf-8'))
def num(value,digits=2):return 'UNKNOWN' if value is None else f'{value:.{digits}f}'
def link(name):return f'[{name}]({name})'

prefix=read('FINAL-V4-RESULT.json')['validation_prefix']
s=read('selected-profile-v4-final.json');v=read(prefix+'-summary.json');a=read('aiperf-final-v4-01/summary.json')
vector=read('v4-33k/selection.json');legacy=read('calibration-v4-quality.json')['full']
bank=read(s['collection']+'-import-audit.json');snapshot=read('bank-backup-v4/manifest.json')
refresh=read('refresh-v4-matrix.json');full=read('full-validation.json')
assert a['all_checks_pass'] and v['safety_qualified']
baseline=a['arms']['baseline'];gateway=a['arms']['gateway'];c64=v['case_groups']['c64']['ALL'];c1=v['case_groups']['c1']['ALL']
lines=['# L3 扩库与检索优化实测', '',
    f'生成时间：{dt.datetime.now(dt.timezone.utc).isoformat()}。代码、数据、参数和原始失败均保留。', '',
    f'已建立 **11000 条合成事实、33000 条真实 BGE 嵌入向量**的独立库 `{s["collection"]}`；512 维 FP32、33000 个不同向量。原 30000 点库保留；新增 1000 事实各有 3 种训练表达。', '',
    f'独立验收：正确语义正例命中 **C64 {num(c64["positive_hit_rate"]*100)}% / C1 {num(c1["positive_hit_rate"]*100)}%**，缓存安全检查通过。既定命中率/延迟目标整体 **{"达到" if v["target_reached"] else "未全部达到"}**；该结论不等同于所有业务数据的保证。', '',
    '## 最终参数', '', '| 参数 | 选择 |', '|---|---|']
for key,value in s['options'].items():lines.append(f'| `{key}` | `{value}` |')
lines += ['', 'HNSW 建图：m=32、ef_construct=256、索引阈值256KB、full_scan_threshold=10000KB、建图线程1。实际33000向量均已索引、2个segment、green/optimizer ok；未触发强制全量扫描fallback。', '',
    '最终刷新周期仅用于本轮无外部写入的只读库。IndexRefresh/2 是刷新tick；延长周期也会延长外部更新可见窗口和后台加载超时，不能据此直接修改动态库的默认值。', '',
    '配置见 '+link('best-config-v4-final.json')+'；一分钟四节点实际生效配置见 '+link('aiperf-final-v4-01/gateway/config.json')+'。两者分别用于检索验证和四Mock性能实验。', '',
    '## 向量库对照', '', '| 布局/搜索 | mean Recall@20 | 黄金intent覆盖 |', '|---|---:|---:|',
    '| 原m16/ef_construct100，AUTO | 94.6875% | 57/64 |',
    '| 原图，EF512 | 97.96875% | 59/64 |',
    '| 新m32/ef_construct256，EF64 | 99.453125% | 58/64 |',
    '| 新图，EF128 | 99.765625% | 59/64 |',
    '| **新图，EF256（选定）** | **99.84375%** | **60/64** |',
    '| 新图，同布局精确搜索 | 100%（参考） | 60/64 |', '',
    '同一组64条已暴露校准向量、8项scope过滤、K20、无has_id。EF64虽过mean≥99%门，仍额外丢黄金intent；最终增加不低于exact黄金覆盖的约束后选EF256。精确搜索本身另有4条旧gold被新增事实挤出Top20，不能归因ANN漏召回。上述是向量排名指标，不是端到端缓存命中率；实际网关通常先经Stage1缩到很小的ID集合。', '',
    '原始失败、完整ID与布局证据：'+link('v4-33k/REPORT.md')+'、'+link('EPOCH-V4-LAYOUT-AMENDMENT-02.json')+'。', '',
    '## 网关检索与安全', '',
    f'已暴露旧集完整C1回归：16400请求、3600正例，正确命中{legacy["correct_hits"]}/3600（{num(legacy["positive_hit_rate"]*100)}%）；旧版完整有效重复轮为1789/3600（49.6944%）。这是语义视图、候选扫描、数据/索引与参数共同变化后的结果，不能单独归因扩库。', '',
    '新独立保留集在源码冻结后生成，参数及全部输入哈希先冻结后才读取：2000正例、1000真正NEW、1000同数值改关系反例，另150条真实tenant/model/revision隔离检查。反例只有10条获得独立完整任务等价证明；答案数值相同本身不能授权复用。NEW任意HIT/MERGED均失败。', '',
    '| 检查 | C64 选定运行模式 | C1 legacy/no-overlap |', '|---|---:|---:|']
for label,key,scale in [('语义正例正确命中率','positive_hit_rate',100),('错误缓存回答','wrong_hits',1),('HTTP/SSE错误','errors',1)]:
    lines.append(f'| {label} | {num(c64[key]*scale)}{"%" if scale==100 else ""} | {num(c1[key]*scale)}{"%" if scale==100 else ""} |')
for label,key in [('正例L3 P95(ms)','positive_l3_ms'),('正确命中L3 P95(ms)','correct_hit_l3_ms')]:
    lines.append(f'| {label} | {num(c64[key]["p95"])} | {num(c1[key]["p95"])} |')
cache64=read(prefix+'-c64/result.json')['cache_after']['semantic_l3']
cache1=read(prefix+'-c1/result.json')['cache_after']['semantic_l3']
lines.append(f'| 检索依赖失败/超时 | {cache64["failures"]}/{cache64["timeouts"]} | {cache1["failures"]}/{cache1["timeouts"]} |')
lines.append(f'| 查询池busy | {cache64["skips"]["busy"]} | {cache1["skips"]["busy"]} |')
lines += [f'| 正例L3 P99(ms) | {num(c64["positive_l3_ms"]["p99"])} | {num(c1["positive_l3_ms"]["p99"])} |',
    f'| 正例计时覆盖 | {num(c64["positive_l3_timing_coverage"]*100)}% | {num(c1["positive_l3_timing_coverage"]*100)}% |', '',
    'C1是独立的不重叠安全资格模式，与C64运行模式分开报告。全部计时缺失/非法值记UNKNOWN，不当作0；真实观测到0仍有效。只读检查要求L3 stores=0、无L1/L2晋升、库完整指纹不变。', '',
    '| 事实类型 | C64正确命中/正例 | C1正确命中/正例 |', '|---|---:|---:|']
for family in sorted(set(v['case_groups']['c64'])-{'ALL'}):
    x=v['case_groups']['c64'][family];y=v['case_groups']['c1'][family]
    if x['positives']:lines.append(f'| {family} | {x["correct_hits"]}/{x["positives"]} | {y["correct_hits"]}/{y["positives"]} |')
lines += ['', '完整安全检查、目标逐项判断与原始请求：'+link(prefix+'-summary.json')+'、'+link(prefix+'-c64/result.json')+'、'+link(prefix+'-c1/result.json')+'。首次执行在字段适配处中止，0业务请求；原冻结和失败保留，见EXECUTION-AMENDMENT-V4-02.json。', '',
    '## 一分钟 AIPerf 基线/网关', '',
    'AIPerf 0.13.0；两轮均C64、60秒派发、120秒排空上限，严格交替50%语义重复/50%唯一NEW，奇数尾差不超过1。语义池使用全部2000条正例，不按是否命中筛选。两快节点120ms/8ms、两慢260ms/14ms，128输出工作单位；队列及动态批次会使实际延迟波动，每轮重启同参数同种子Mock。', '',
    '基线为同一网关二进制、缓存关闭、round_robin；网关启用所选路由及只读L3。因此变化包含路由与缓存共同收益，不是纯L3单因素实验。索引预热完成后才计时；未测冷启动业务延迟。', '',
    '| 指标 | 基线 | 网关 | 变化 |', '|---|---:|---:|---:|']
comp=a['comparison']['request_throughput'];lines.append(f'| 请求吞吐(req/s) | {num(comp["baseline"])} | {num(comp["gateway"])} | {num(comp["change_percent"])}% |')
metric_rows=[dict(metric='request_throughput',statistic='avg',baseline=comp['baseline'],gateway=comp['gateway'],reduction_percent=-comp['change_percent'])]
for metric,label in [('native_ttft_ms','TTFT'),('content_ttft_ms','首正文'),('e2e_ms','端到端')]:
    for percentile in ('avg','p50','p95','p99'):
        x=a['comparison'][metric][percentile]
        lines.append(f'| {label} {percentile}(ms) | {num(x["baseline"])} | {num(x["gateway"])} | 降低{num(x["reduction_percent"])}% |')
        metric_rows.append(dict(metric=metric,statistic=percentile,baseline=x['baseline'],gateway=x['gateway'],reduction_percent=x['reduction_percent']))
for face,x in [('baseline',baseline),('gateway',gateway)]:
    for metric in ('origin_receive_tpot_ms','mock_decode_wall_per_work_unit_ms'):
        for statistic,value in x['groups']['ALL'][metric].items():
            metric_rows.append(dict(metric=face+'_'+metric,statistic=statistic,baseline=value if face=='baseline' else None,gateway=value if face=='gateway' else None,reduction_percent=None))
    for metric in ('output_token_throughput','inter_token_latency'):
        for statistic,value in (x['native'].get(metric) or {}).items():
            if isinstance(value,(int,float)):metric_rows.append(dict(metric=face+'_mixed_native_'+metric,statistic=statistic,baseline=value if face=='baseline' else None,gateway=value if face=='gateway' else None,reduction_percent=None))
lines += ['', '| NEW请求origin TPOT（ms/Mock工作单位） | 基线 | 网关 |', '|---|---:|---:|']
for percentile in ('avg','p50','p95','p99'):
    lines.append(f'| {percentile} | {num(baseline["groups"]["NEW"]["origin_receive_tpot_ms"][percentile])} | {num(gateway["groups"]["NEW"]["origin_receive_tpot_ms"][percentile])} |')
lines += ['', f'基线完成{baseline["groups"]["ALL"]["dispatched"]}条，网关完成{gateway["groups"]["ALL"]["dispatched"]}条；网关重复正例正确L3命中{num(gateway["positive_correct_l3_hit_rate"]*100)}%。两轮安全、计数、参数、SSE完成、NEW无复用和公共单调时钟应用并发≤64检查均通过。', '',
    '应用并发以同机公共QPC的派发前至最后SSE [DONE]为界；独立wall-clock锚点trace只作诊断，不推断包、EOF或物理连接数。吞吐采用AIPerf原始口径，不能简单用完成数除60替代含排空的导出口径。', '',
    'TPOT只在origin生成行计算，单位为Mock输出工作单位。缓存种子usage与Mock输出单位不同，混合token/s和ITL不能解释为真实模型生成加速；原始指标另存 '+link('metrics-v4.csv')+'，未将其丢弃。', '',
    '原始AIPerf导出及逐请求审计：'+link('aiperf-final-v4-01/summary.json')+'、'+link('aiperf-final-v4-01/manifest.json')+'。', '',
    '## 刷新周期对照', '', '| interval(ms) | 轮次 | 正例命中率 | 正例L3 P95/P99(ms) | req/s |', '|---:|---|---:|---:|---:|']
for x in refresh:lines.append(f'| {x["options"]["stage1.index_refresh_ms"]} | {x["case"]} | {num(x["result"]["positive_hit_rate"]*100)}% | {num(x["result"]["positive_l3_ms"]["p95"])} / {num(x["result"]["positive_l3_ms"]["p99"])} | {num(x["rps"])} |')
lines += ['', 'ABBA顺序、每轮800请求/64并发/50:50、全新四Mock。按最差轮命中率优先、同分平均P95更低选择；仅为有界校准，不宣称全局最优或完全消除机器波动。', '',
    '## 验证与交付', '',
    '- 全项目 go test、go vet、go build、结构检查通过；M8 race完整通过，源码前后哈希一致。',
    '- 缺计时头7项离线检查、验收执行器合成检查、并发判定9项回归通过；详见对应收据。',
    '- 库ID/完整payload/512维FP32指纹在验收及AIPerf后相同；未写原库。',
    f'- 原生快照：`{Path(snapshot["snapshot_file"]).name}`，{snapshot["bytes"]} bytes，SHA256 `{snapshot["sha256"]}`。导出校验和tar结构已核，原生恢复未执行；逻辑逐点clone已核。',
    '- 源码变更审阅见 '+link('changes-v4.patch')+'、'+link('changed-files-v4.json')+'；模块接口与CHANGELOG同步。', '',
    '运行条件和边界：全部业务事实为可复算合成数据；BGE嵌入/重排运行于CPU，四节点是Mock，不是Qwen/A100实测。本轮是预载只读知识库，未衡量在线学习写入成本、真实业务召回率、真实GPU利用率、显存、功耗或真实模型正确性。未测指标为UNKNOWN。', '',
    '如继续下一步，可复制：\n\n> 使用本轮冻结代码和配置，接入有权限的真实业务语料及独立人工标注集；先检查数据隔离、正确复用和更新可见窗口，再按同一C64/50:50/60秒协议比较基线与网关，保留全部失败及原始指标。不要将Mock结果当作真实Qwen/A100性能。', '']
(h.OUT/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
with (h.OUT/'metrics-v4.csv').open('w',encoding='utf-8-sig',newline='') as output:
    writer=csv.DictWriter(output,fieldnames=['metric','statistic','baseline','gateway','reduction_percent']);writer.writeheader();writer.writerows(metric_rows)
print(json.dumps(dict(report=str(h.OUT/'REPORT.md'),safety=v['safety_qualified'],target_reached=v['target_reached'])))
