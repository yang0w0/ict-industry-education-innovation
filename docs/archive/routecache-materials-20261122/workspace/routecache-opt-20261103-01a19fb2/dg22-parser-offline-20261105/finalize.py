"""Report existing closed O/P evidence; no process, RPC or benchmark entry."""
from pathlib import Path
import csv
import gzip
import hashlib
import json

HERE=Path(__file__).resolve().parent
DATA=HERE/'analysis/results-01'
METRICS=['gateway_pre_Do_ms','backend_queue_wall_ms','backend_prefill_wall_ms',
         'backend_after_prefill_to_first_content_ms','client_first_body_TTFT_ms']


def read(path):return json.loads(Path(path).read_text('utf-8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def new(path,text):
    with Path(path).open('x',encoding='utf-8') as stream:stream.write(text)
def dump(path,value):new(path,json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def link(label,path):return f'[{label}]({Path(path).as_posix()})'
def f(value):return '—' if value is None else f'{value:+.3f}'


def main():
    summary=read(DATA/'SUMMARY.json');focused=read(HERE/'review/focused-tail-review.json')
    validation=read(HERE/'analysis/validation.json');manifest=read(HERE/'evidence/input-manifest.json')
    assert focused['passed'] and focused['main_agent_all_common_group_tail_and_5key_delta_fields_recomputed_equal']
    assert validation['passed'] and focused['full_common_input_count']==4139
    changed=[path for path,row in manifest['files'].items() if sha(path)!=row['sha256']]
    assert not changed
    assert [r['common_identical_input_denominator'] for r in summary['pairs']]==[2102,2037]
    statistics={}
    with gzip.open(DATA/'group-statistics.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line)
            statistics[(r['pair'],r['comparison_group'],r['node_direction'],r['phase_stratum'],r['tail_subset'])]=r
    def cell(pair,group,node='ALL',phase='ALL',tail='ALL'):
        return statistics[(pair,group,node,phase,tail)]
    def delta(row,metric,stat='mean'):return row['metrics'][metric]['P_minus_O'][stat]
    selected=[]
    for key,row in statistics.items():
        pair,group,node,phase,tail=key
        if group not in ('LOST_HIT','BOTH_MISS_SAME_NODE','BOTH_MISS_SWITCH_NODE'):continue
        if phase not in ('ALL','FIT_FIT','CAL_CAL','PHASE_TRANSITION','EVAL_EVAL'):continue
        if tail not in ('ALL','PRIMARY_BOTH_NOT_ABOVE','P_OWN_NATIVE_P99_TAIL'):continue
        out={k:row[k] for k in ('pair','comparison_group','node_direction','phase_stratum','tail_subset','requests')}
        for metric in METRICS:
            for stat in ('mean','median','p95','positive_count','negative_count','zero_count'):
                out[metric+'_P_minus_O_'+stat]=delta(row,metric,stat)
        selected.append(out)
    with (HERE/'key-comparisons.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(selected[0]));writer.writeheader();writer.writerows(selected)
    columns=['pair','O_arm','P_arm','input_id','cohort','frozen_payload_sha256','text_sha256',
      'comparison_group','node_direction','phase_pair','primary_O_native_P99_threshold_ms','primary_tail_class',
      'P_own_native_P99_threshold_ms','P_above_own_native_P99','O_response_request_id','P_response_request_id']
    for side in ('O','P'):
        columns += [side+'_guard_phase']+[side+'_'+metric for metric in METRICS]
    columns += ['P_minus_O_'+metric for metric in METRICS]
    counts=[]
    with (HERE/'all-common-request-comparisons.csv').open('x',encoding='utf-8-sig',newline='') as output:
        writer=csv.DictWriter(output,fieldnames=columns);writer.writeheader()
        for pair in (1,2):
            with gzip.open(DATA/f'pair-{pair}-all-common-inputs.csv.gz','rt',encoding='utf-8-sig',newline='') as stream:
                rows=list(csv.DictReader(stream))
            counts.append(len(rows));writer.writerows({key:r[key] for key in columns} for r in rows)
    assert counts==[2102,2037]
    review=read(HERE/'review/timing-review.json')
    fitcal=sum(r['counts'].get('fitcal_not_redirected',0) for r in review['arm_clock_guard_checks'])
    assert fitcal==2171
    md=['# 本轮 O/P 共同输入的拟合／校准阶段离线诊断','',
      '没有证据支持“拟合／校准阶段统一增加回源前开销，因而造成全部慢尾”的说法。两组重复的局部变化是：快节点换到慢节点时prefill与首正文前工作段变长；慢节点拟合期少数真正尾请求的prefill后段也变长。全组与尾部必须分开，底层原因仍未完全识别。','',
      '仅使用本轮dp30v3：O①/P②、O④/P③，共同输入2102/2037条。按ID＋payload SHA＋文本SHA＋cohort逐一匹配，4139行全部保留；额外P-only275/185条另存，不截齐原生性能分母。旧D臂27/46不是本轮慢尾，没有纳入。',
      '', '## 分组与参照口径','',
      '|分组|正序条数|反序条数|首正文逐请求Δ均值：正序 / 反序，ms|',
      '|---|---:|---:|---|']
    for group,label in [('LOST_HIT','原HIT→补丁MISS'),('BOTH_MISS_SAME_NODE','两边MISS、同节点'),('BOTH_MISS_SWITCH_NODE','两边MISS、换节点')]:
        a,b=cell(1,group),cell(2,group)
        md.append(f"|{label}|{a['requests']}|{b['requests']}|{f(delta(a,METRICS[-1]))} / {f(delta(b,METRICS[-1]))}|")
    md += ['', '另保留原MISS→补丁HIT257/235条、两边HIT479/407条，以对齐全部分母。上表换节点的聚合值混合了两个相反方向，不能直接当作拟合开销。',
      '', 'Δ均为先按输入计算P−O，再汇总；正数表示补丁更慢，不是两个群体P95/P99相减。主“超线”使用对应O的原生P99：466.756125/467.683416ms，同一条线同时判断O/P。四类计数为上穿40/39、下穿19/21、两边超线3/0、两边未超线2040/1977。479ms只作次要固定标记。',
      '', '真正补丁尾另定义为P超过其完整窗口原生P99（482.877220/491.512274ms），分别24/23条，全部属于本轮共同输入。按结果选出的尾部统计仅作描述，不代替全组或因果对照。',
      '', '## 优先核对拟合与校准','',
      '四臂2171条实际fit/calibration选择记录全部Original=Chosen、redirected=false，reason均为fit_or_calibration_preserve_S1。因此跨臂a↔b变化不是这些记录中的guard重定向。phase是实际选择上下文；HIT没有该上下文，不按墙钟补成fit/calibration。',
      '', '下表只取两边MISS且同节点；全量保留未超线记录，单位ms，均为逐请求Δ均值。',
      '', '|阶段／配对|N|回源前|后端队列|prefill|prefill后→首正文|客户端首正文|',
      '|---|---:|---:|---:|---:|---:|---:|']
    for phase,label in (('FIT_FIT','拟合→拟合'),('CAL_CAL','校准→校准')):
        for pair in (1,2):
            r=cell(pair,'BOTH_MISS_SAME_NODE',phase=phase)
            md.append('|'+ '|'.join([f'{label}／{pair}',str(r['requests'])]+[f(delta(r,k)) for k in METRICS])+'|')
    md += ['', '同节点全组首正文在两对的拟合／校准均略快。回源前在拟合两组异号，校准均值略增但中位数接近0，不支持统一新增拟合延迟。进一步按相同ID重复核对：同节点fit-fit交集82条，Δ首正文同为正15、同为负35、异号32；cal-cal交集58条，同正10、同负20、异号28。没有把4139次出现当作互相独立样本池化。',
      '', '主phase全组fit-fit242/241条包含换节点，首正文Δ均值+2.530/−7.038ms；cal-cal192/195条为−5.696/−0.836ms。跨阶段还包括calibration→fit36/35、evaluation→calibration74/54。重叠分层不相加；相同输入的到达进度、学习锚和当时系统状态仍可能不同。',
      '', '## 哪些变化在两组重复出现','',
      '**1．按换节点方向分开，prefill与后段差异重复出现。** a为快节点（120ms／8ms基础参数），b为慢节点（240ms／16ms）；这是同一冻结Mock的实际argv。',
      '', '|方向／阶段|N正序/反序|prefill Δ均值 正/反|prefill后→首正文 Δ均值 正/反|客户端首正文 Δ均值 正/反|',
      '|---|---|---|---|---|']
    for node in ('mock-a->mock-b','mock-b->mock-a'):
        for phase,label in (('FIT_FIT','拟合'),('CAL_CAL','校准')):
            a,b=cell(1,'BOTH_MISS_SWITCH_NODE',node,phase),cell(2,'BOTH_MISS_SWITCH_NODE',node,phase)
            values=[f'{node}／{label}',f"{a['requests']}/{b['requests']}"]
            values += [f'{f(delta(a,k))} / {f(delta(b,k))}' for k in METRICS[2:]]
            md.append('|'+ '|'.join(values)+'|')
    md += ['', 'a→b各层首正文差值全部为正，b→a全部为负。a→b约+120ms的prefill特征也存在于未超线参照，不能把换到慢节点本身等同于跨越P99线；回源前长尾与首正文前工作段还会影响是否入尾。节点选择是处理后的观察分层，不能据此证明换节点的上游原因。',
      '', '**2．慢节点拟合中的稀疏尾，重复变长的是prefill之后的首正文前工作段。** 完整b→b fit-fit26/31条，该后段Δ均值+6.672/+4.718ms，首正文Δ均值+5.227/+7.052ms，但中位数为+2.486/−1.534ms，说明均值受少数尾部拉动。',
      '', '|b→b拟合：本轮真尾／未超线参照|N|回源前Δ|队列Δ|prefillΔ|后段Δ|首正文Δ|',
      '|---|---:|---:|---:|---:|---:|---:|']
    for pair in (1,2):
        for tail,label in (('P_OWN_NATIVE_P99_TAIL','P真尾'),('PRIMARY_BOTH_NOT_ABOVE','O线两边未超')):
            r=cell(pair,'BOTH_MISS_SAME_NODE','mock-b->mock-b','FIT_FIT',tail)
            md.append('|'+ '|'.join([f'{pair}／{label}',str(r['requests'])]+[f(delta(r,k)) for k in METRICS])+'|')
    md += ['', '两组同节点拟合真尾仅一个重复输入MX1-REPEAT-000002：后段分别增加30.054/42.016ms、首正文增加26.883/58.449ms。不能把这一个重复案例推广为全部拟合请求；源日志行号和四个实际request_id在独立焦点CSV。',
      '', '换节点拟合的P真尾各9条，均a→b：prefill约+120.091/+120.360ms、后段+107.741/+125.975ms、首正文+242.384/+266.332ms；重复尾ID仅000004。校准同节点真尾仅1/0条、换节点8/1条且跨对尾ID交集均0，不支持“校准阶段重复变慢”的结论。',
      '', '**3．HIT丢失两组都带来完整回源路径，但不是本轮真尾的全部解释。** 35/81条首正文Δ均值+388.426/+381.087ms。原HIT的回源前、backend queue/prefill等字段为空，只有P侧绝对耗时，未填0制造差值。P侧fit/cal记录仅1/16条，其余34/65条是evaluation。P真尾中该类仅1/24和4/23；其余尾请求原本就MISS。许多丢失HIT仍未超线，不等于它们没有明显变慢。',
      '', '**没有跨对复现的全局解释：** 两边MISS同节点全时期队列Δ均值正序+28.980ms、反序−4.089ms；首正文+33.748/−4.045ms。正序总体排队增加不能移植成反序或全部拟合／校准的共同原因。',
      '', '## 时间边界与仍不可识别的原因','',
      '- 网关同钟链：handler→adapter_dispatch→Adapter.Do返回→上游首正文→下游首flush。后两点有实际单调elapsed；Do返回是可用stream200响应边界，不伪称独立HTTP headers callback。',
      '- 6236条MISS的网关同钟链可代数闭合。DoStart与adapter_dispatch仍有6条差异（最大1.6454ms）；phase的headers/first_token与DoReturn切分有2条约0.53ms差异。各套原值都保留，未强行抹成同一事件。',
      '- Mock queue/prefill/首正文用另一时钟，嵌套在网关等待内，不能再重复加到网关链。三段之和与Mock起点仍有queue_start/probe边界残差，原记录保留；不把它命名成额外队列。',
      '- prefill结束到首正文含Mock工作步、SSE聚合／写出及调度影响。当前没有逐步／flush／CPU调用栈分界，无法将两组+30/+43ms精确分配给生成、聚合或操作系统调度，更不能直接归为模型生成变慢。',
      '- 实际候选point/score/margin未公开，无法还原丢失HIT的候选竞争原因；日志判门是已观察结果，不是所有底层原因。',
      '- AnchorAt与SelectedAt、每cell fit/cal计数、当前占用和提交标记都有保留，但submitted不等于accepted。训练按完成观察时间接受，跨阶段完成可能进入另一窗口；缺精确全局accepted快照，无法证明样本接受变化导致了本次慢尾。guard没有重定向也不证明后台训练／调度毫无开销。',
      '- 同输入不是同发出时刻、队列、缓存历史或学习状态。phase、节点和尾标记都是处理后分层，只有两次固定顺序对照，不能据同向均值作因果或显著性结论。客户端与网关的总耗时残差也不命名为网络延迟。',
      '- prefix_hit/saving与放大字段保留原始值；MISS记录的raw0不等于已证明物理放大倍率为0，不据此消除批次状态的不确定性。',
      '', '## 交付与验证','',
      link('4139条逐请求精简可读CSV',HERE/'all-common-request-comparisons.csv')+' · '+link('关键分层均值／中位数／P95／方向计数',HERE/'key-comparisons.csv'),
      '', link('正序完整逐请求字段',DATA/'pair-1-all-common-inputs.csv.gz')+' · '+link('反序完整逐请求字段',DATA/'pair-2-all-common-inputs.csv.gz')+' · '+link('全部分层统计',DATA/'group-statistics.jsonl.gz'),
      '', link('独立37条拟合／校准真尾明细',HERE/'review/focused-tail-review.csv')+' · '+link('独立全量时钟审查',HERE/'review/timing-review.json')+' · '+link('独立焦点复核',HERE/'review/focused-tail-review.json'),
      '', '本轮仅离线读取：0服务、0 RPC、0 Go构建、0压测请求、0负载记费。136项原关键输入SHA最终重核无变化；318/544受控基线及原／补二进制不变，缓存阈值0.55、margin0.05和隔离未调整。账本仍57262秒。',
      '', link('最终回执',HERE/'final-verification.json')+' · '+link('后续提示词',HERE/'next-execution-prompt.txt')]
    new(HERE/'REPORT.md','\n'.join(md)+'\n')
    prompt='''本轮离线诊断已完成，不需要重跑已有压测来重复结论，也不自动授权任何新实验。\n\n先读本目录REPORT.md、final-verification.json及review/focused-tail-review.json。仅本轮dp30v3 O1/P2、O4/P3的2102/2037共同输入；旧D27/46已排除。完整4139逐请求CSV与未超线参照均保留。\n\n已观察：fit/cal同节点全组未普遍变慢；慢节点fit的稀疏P真尾4/5条，queue变化0、prefill近不变，prefill后到首正文+30/+43ms；跨两对同tailID仅000002。a→b fit/cal的prefill约+120ms、首正文约+200ms，b→a方向相反；2171条fit/cal全preserve S1，无guard重定向。LOST_HIT35/81条增加完整origin路径，但仅占P真尾1/24、4/23；不能据丢失HIT一项解释全部P99退化。\n\n若继续，只在明确新任务scope下围绕已留的request_id、阶段边界和未超线同组参照复核。真实候选point/score、精确accepted训练计数、首正文前逐工作步/flush/调度分界缺证保持UNKNOWN。不能把semantic并行span或Mock嵌套时长重复加总；不能从phase标签、节点选择或结果选尾作直接因果推断。现有离线证据不足的归因应停在不足，不调缓存阈值/margin、不叠第二解析改动、不预填未来答案、不自行重跑负载。\n\n当前318/544受控基线与原/补binary保持。账本57262、保护14640、C64待用1000、未预留13498，以新账本为准。本提示词是交接草案。\n'''
    new(HERE/'next-execution-prompt.txt',prompt)
    verification={'schema':'DG22_closed_OPPO_offline_final_v1','passed':True,'source_plan_sha256':summary['plan_sha256'],
      'native_requests_checked':8738,'common_inputs_by_pair':counts,'all_common_rows_retained':4139,
      'all_input_SHA_checked':len(manifest['files']),'changed_original_inputs':changed,
      'independent_all_group_tail_and_five_delta_fields_equal':True,'fitcal_preserve_S1_count':fitcal,
      'old_D_27_46_included':False,'new_services':0,'new_RPC':0,'new_Go_builds':0,'new_benchmark_requests':0,
      'new_load_charge_seconds':0,'parser_cache_threshold_isolation_or_old_evidence_changed':False,
      'ledger_total_seconds':57262,'protected_seconds':14640,'C64_pending_seconds':1000,'unreserved_seconds':13498,
      'actual_P_own_tail_counts':[24,23],'actual_same_node_fit_tail_counts':[4,5],
      'principal_limit':'Local paired observations; no point/score, exact global accepted training population, per-work-step/flush/scheduler causal isolation.'}
    dump(HERE/'final-verification.json',verification)
    files=[p for p in HERE.rglob('*') if p.is_file()]
    size=sum(p.stat().st_size for p in files)
    assert size+256*1024<16*1024**2
    dump(HERE/'evidence-index.json',{'source_input_manifest':str(HERE/'evidence/input-manifest.json'),
      'all_outputs_bytes_before_this_index':size,'hard_budget_bytes':16*1024**2,
      'files':[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in files],
      'new_benchmark_requests':0,'new_load_charge_seconds':0})
    print(json.dumps({'finalized':True,'common_inputs':counts,'protected_SHA_unchanged':len(manifest['files']),
      'fitcal_preserve_S1':fitcal,'new_output_bytes':size,'new_requests':0,'new_charge_seconds':0}))


if __name__=='__main__':main()
