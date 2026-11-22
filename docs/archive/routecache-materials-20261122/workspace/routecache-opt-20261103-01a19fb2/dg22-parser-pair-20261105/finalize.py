"""Assemble verified existing evidence only; no service, network or load."""
from collections import Counter
from pathlib import Path
import csv
import gzip
import hashlib
import json

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
RESULTS=HERE/'interim/after-arm-04'
INDEPENDENT=HERE/'audit/native-final-review-01'
PLAN=HERE/'runner-v3/plan.json'
EXPECTED_PLAN='bf36bf84eaea3dee5320dc1263a5ec8ccee3e67c44ee527cec1e078cb9cf3072'


def read(path):return json.loads(Path(path).read_text('utf-8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def write(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:stream.write(value)
def dump(path,value):write(path,json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def link(label,path):return f'[{label}]({Path(path).as_posix()})'
def true(value):return str(value).lower()=='true'
def tree_size(root):return sum(p.stat().st_size for p in Path(root).rglob('*') if p.is_file())


def main():
    assert sha(PLAN)==EXPECTED_PLAN
    s=read(RESULTS/'SUMMARY.json');v=read(RESULTS/'verdict.json');ind=read(INDEPENDENT/'summary.json')
    assert ind['passed'] and not ind['issues'] and ind['plan_sha256']==EXPECTED_PLAN
    assert [a['index'] for a in s['arms']]==[1,2,3,4]
    assert v['both_pairs_valid'] and not v['both_pairs_incremental_gain_supported']
    arms={a['index']:a for a in s['arms']}
    assert [a['requests'] for a in (arms[i]['groups']['ALL'] for i in range(1,5))]==[2102,2377,2222,2037]
    for i in range(1,5):
        assert read(BASE/f'dp30v3/a{i:02d}/result.json')['state']=='complete'
        assert read(BASE/f'dp30v3/a{i:02d}/post-arm-correctness-verification.json')['passed']
    baseline=read(HERE/'retained-baseline.json')
    assert all(sha(path)==row['sha256'] for path,row in baseline['files'].items())
    assert baseline['observed_correct_recoveries']==318 and baseline['unique_recovered_input_ids']==169
    assert ind['ledger']['charged_total_seconds']==57262
    assert read(BASE/'dp30v2/a01/result.json')['state']=='failed'
    assert read(HERE/'prepare/owned-storage/recovered-final-receipt.json')['passed']
    assert read(HERE/'audit/owned-recovery-01/post-recovery-review.json')['passed']
    interim_bytes=tree_size(HERE/'interim');verification_bytes=tree_size(INDEPENDENT)
    assert interim_bytes<32*1024**2 and verification_bytes<8*1024**2

    parsed={}
    for i in range(1,5):
        with gzip.open(INDEPENDENT/f'arm-{i:02d}-independent-requests.csv.gz','rt',encoding='utf-8-sig',newline='') as stream:
            parsed[i]=list(csv.DictReader(stream))
    pairs=[]
    for number,(oi,pi) in enumerate(((1,2),(4,3)),1):
        o,p=arms[oi],arms[pi];row=v['pairs'][number-1];common=s['common_issued_diagnostics'][number-1]
        prior=[r for r in parsed[pi] if true(r['prior_recovered_169'])]
        assert len(prior)==169
        remaining=Counter(r['semantic_reason'] for r in prior if not true(r['correct_HIT']))
        hit_o=o['actual_correct_HIT']['rate_all_issued'];hit_p=p['actual_correct_HIT']['rate_all_issued']
        miss_o=o['groups']['MISS']['delivery_TPOT_ms_per_Mock_unit']['avg']
        miss_p=p['groups']['MISS']['delivery_TPOT_ms_per_Mock_unit']['avg']
        share_term=(hit_p-hit_o)*miss_o;miss_term=(1-hit_p)*(miss_o-miss_p)
        assert abs(share_term+miss_term-(row['O']['TPOT']-row['P']['TPOT']))<1e-10
        tail=[r for r in parsed[pi] if float(r['native_TTFT_ms'])>479]
        assert all(r['cache_status']=='MISS' for r in tail)
        pairs.append({'pair':number,'O_arm':oi,'P_arm':pi,'O_requests':len(parsed[oi]),'P_requests':len(parsed[pi]),
          'O_correct_HIT':o['actual_correct_HIT']['verified'],'P_correct_HIT':p['actual_correct_HIT']['verified'],
          'full_correct_HIT_count_delta':row['correct_HIT_count_delta'],
          'full_correct_HIT_rate_delta_pp':row['correct_HIT_rate_delta_percentage_points'],
          'common_issued':common['common_issued_identical_input_denominator'],
          'common_gained':common['correct_HIT_transitions']['False->True'],
          'common_lost':common['correct_HIT_transitions']['True->False'],
          'common_net_correct_HIT_gain':common['net_correct_HIT_increase'],
          '169_actual_native_recovered':sum(true(r['correct_HIT']) for r in prior),
          '169_remaining_reasons':dict(remaining),'native_P99_O_ms':row['O']['TTFT_P99'],'native_P99_P_ms':row['P']['TTFT_P99'],
          'native_P99_increase_fraction':-row['reduction_fraction']['TTFT_P99'],
          'all_request_mean_TPOT_O':row['O']['TPOT'],'all_request_mean_TPOT_P':row['P']['TPOT'],
          'all_request_mean_TPOT_reduction_fraction':row['reduction_fraction']['TPOT'],
          'native_RPS_O':row['O']['RPS'],'native_RPS_P':row['P']['RPS'],
          'native_RPS_increase_fraction':-row['reduction_fraction']['RPS'],
          'HIT_mean_TPOT':0,'MISS_mean_TPOT_O':miss_o,'MISS_mean_TPOT_P':miss_p,
          'arithmetic_mean_gain_from_hit_share_ms':share_term,
          'arithmetic_mean_gain_from_conditional_MISS_mean_ms':miss_term,
          'hit_share_term_fraction_of_mean_gain':share_term/(share_term+miss_term),
          'patched_native_over479_count':len(tail),'patched_native_over479_states':dict(Counter(r['cache_status'] for r in tail)),
          'patched_native_over479_backends':dict(Counter(r['backend_id'] for r in tail)),
          'patched_native_over479_positive_backend_queue':sum(float(r['backend_queue_ms'])>0 for r in tail),
          'incremental_acceptance_passed':row['incremental_gain_supported']})
    assert [r['169_actual_native_recovered'] for r in pairs]==[166,146]
    final={'schema':'DG22_existing_patch_native_C30_final_v1','passed_evidence_verification':True,
      'native_plan_sha256':EXPECTED_PLAN,'native_requests':8738,'correct_HITs':2502,'incorrect_or_UNKNOWN_HITs':0,
      'native_origin_Do':6236,'prime_origin_Do':16,'all_valid_round_Do':6252,
      'pairs':pairs,'original_P99_noise_fraction':v['original_P99_noise_fraction'],
      'patch_incremental_acceptance_passed':False,'retained_C1_recovery':318,'retained_C1_opportunities':544,
      'retained_C1_unique_recovered_IDs':169,'second_parser_change':False,
      'historical_D4_D5_audit':str(HERE/'audit/AUDIT.md'),
      'all_four_post_arm_quality_checks_passed':True,'all_owned_native_processes_closed':True,
      'interim_output_bytes':interim_bytes,'interim_reserved_bytes':32*1024**2,
      'independent_encoded_bytes':verification_bytes,'independent_reserved_bytes':8*1024**2,
      'charged_total_seconds':57262,'current_user_task_charge_seconds':1250,'successful_four_arm_charge_seconds':1000,
      'failed_original_O1_charge_retained_seconds':250,'protected_seconds':14640,'C64_pending_seconds':1000,
      'unreserved_seconds':13498,'contemporaneous_B24_full_or_DG22_disabled':'NOT_MEASURED',
      'formal_30_20_and_D_C_protection_rejudged':False,'new_business_requests_from_finalization':0,
      'metric_source':str(RESULTS),'independent_source':str(INDEPENDENT)}
    dump(HERE/'final-verification.json',final)

    md=['# 现有解析补丁的原生 C30 配对结果','',
      '补丁实际增加正确HIT、降低全请求平均TPOT并提高RPS，但两对TTFT P99都退化，未通过增量验收。原解析控制P99噪声仅0.19847%，低于5%；本轮结果不能归结为噪声超门。',
      '', '仅比较同配置DG22＋完整缓存的原解析O和已验证补丁P，顺序O/P/P/O，C30/w4/RP2、60秒、全部已发请求保留。没有第二项解析改动、阈值或隔离规则变化、未来答案预填。',
      '', '|比较|正确HIT / 全请求 O→P|HIT率增量|全请求平均TPOT O→P|TPOT降低|原生TTFT P99 O→P|P99变差|RPS O→P|RPS增加|',
      '|---|---|---:|---|---:|---|---:|---|---:|']
    for r in pairs:
        md.append(f"|O{r['O_arm']}→P{r['P_arm']}|{r['O_correct_HIT']}/{r['O_requests']}→{r['P_correct_HIT']}/{r['P_requests']}（+{r['full_correct_HIT_count_delta']}）|{r['full_correct_HIT_rate_delta_pp']:.2f}pp|{r['all_request_mean_TPOT_O']:.6f}→{r['all_request_mean_TPOT_P']:.6f}|{r['all_request_mean_TPOT_reduction_fraction']:.2%}|{r['native_P99_O_ms']:.6f}→{r['native_P99_P_ms']:.6f}ms|{r['native_P99_increase_fraction']:.2%}|{r['native_RPS_O']:.6f}→{r['native_RPS_P']:.6f}|{r['native_RPS_increase_fraction']:.2%}|")
    md += ['', 'TPOT单位为ms/Mock工作单位，按每条成功请求等权计算；TTFT P99、RPS保持AIPerf原生聚合。首正文P99另外保留，未用它替换原生分位。四臂8738条全部成功，2502个实际HIT均独立验明正确回放且Do=0，错误HIT/UNKNOWN均0。6236次原生MISS加16次真实初始化，Do合计6252。',
      '', '两对P99分别增加16.121095ms/23.828858ms。第一对P50还回退5.9954%，超过5%门；P95、TPOT/RPS、CPU和RSS的其余保护门通过。P99不退化门两对均失败，因此不判补丁通过或据此发布。',
      '', '## 正确HIT增加的可比口径','',
      '全部窗口HIT多314/184次，但补丁窗口也多发275/185条请求；所以另对相同ID、原始payload SHA、文本SHA和cohort逐一配对。全部窗口仍是正式TPOT/RPS等指标分母，共同子集仅诊断。',
      '', '|共同已发输入|原MISS→补丁正确HIT|原正确HIT→补丁MISS|净增加|',
      '|---|---:|---:|---:|',
      '|正序2102条|257|35|222|','|反序2037条|235|81|154|',
      '', '同一输入不代表相同缓存历史、排队或guard状态，不能把这些转移当作逐请求独立因果效应；丢失的35/81个原HIT也完整保留。',
      '', '## 已验证的318与本轮169个输入','',
      '原C1四来源正常lookup中的318/544、169/297基线文件SHA全部保持。这里的318没有加入性能命中数。169个ID在本轮四臂都实际出现，两个原解析臂全部MISS。',
      '', '|本轮补丁臂|169中实际恢复正确HIT|仍回源及实际判门|',
      '|---|---:|---|','|P②|166/169|3：2 stage2_admission_rejected、1 low_margin|',
      '|P③|146/169|23：3 stage2_admission_rejected、20 low_margin|',
      '', '实际候选point/score未被冻结网关公开，继续为UNKNOWN；没有用受控C1选点填充原生记录。',
      '', '## 收益与慢尾','',
      '|配对|HIT平均TPOT O/P|MISS平均TPOT O→P|',
      '|---|---:|---|']
    for r in pairs:md.append(f"|O{r['O_arm']}→P{r['P_arm']}|0 / 0|{r['MISS_mean_TPOT_O']:.6f}→{r['MISS_mean_TPOT_P']:.6f}|")
    md += ['', f"MISS均值只下降约0.88%；按固定O的MISS均值做算术分解，HIT占比提升解释全请求均值改善的{pairs[0]['hit_share_term_fraction_of_mean_gain']:.1%}/{pairs[1]['hit_share_term_fraction_of_mean_gain']:.1%}。这是样本均值分解，不是后端生成加速的因果证明。HIT单帧回放TPOT为0。补丁臂原生TTFT>479ms的请求全部是MISS，旧479数值仅作绝对观察，没有代替同期关缓存控制。",
      '', '## 旧D④/D⑤审计','',
      '169个已恢复ID在旧D④/D⑤各出现一次，当时全部MISS。D④首正文>479ms共28条，仅000016在169集合内，余27；D⑤首正文>同期C⑥ P99=455.778531ms共47条，同样仅000016在169集合内，余46。D⑤真正>479ms只有17条，不能把46写成>479ms的其余请求。',
      '', '其余27=12 NEW＋15 REPEAT，全部MISS；mock-b25/mock-a2，仅两条后端队列>0。其余46=9 NEW＋37 REPEAT，全部MISS且均mock-b，后端队列全部0。原生实际候选point/score/margin未公开，保留UNKNOWN。逐request_id的实际节点、判门、队列、prefill、首正文和原始行引用均在CSV。',
      '', 'Mock接口明确首正文前有工作步执行与SSE聚合；prefill结束到首正文的额外段不等于排队。具体执行/flush/调度细分缺测，不作精确归因。',
      '', link('逐请求审计',HERE/'audit/AUDIT.md')+' · '+link('分段分布',HERE/'audit/TAIL-STAGES.md'),
      '', '## 资源、费用与失败保留','',
      '- 已获明确批准的29历史文件硬链执行，原路径/内容/SHA保持；21份旧清单亦复核保持。',
      '- 首个未激活O/P计划含继承data.files旧SHA，保留并停止，0服务/0收费；实际输入与CLI正确，但新计划将元数据全部修正。',
      '- dp30v2 O①客户端exit0，但完整库存扫描24秒期间出现并消失的Qdrant日志未被预见证，按原default-deny失败；该臂不作有效性能，250秒费用保留。',
      '- 后续基础设施仅调整完整扫描的root/分支顺序，先读active Qdrant，全部13根、计数/排除/硬链去重、原witness/retry谓词、3次/45秒/8MiB均保持。四臂同一观察器；无第二解析改动。',
      '- 对本轮新生成、已关闭的8份副本去重并透明压缩23份失败现场文件，保留全部路径/字节/SHA。实际净回收127761792B；恢复inode/原allocation边界及映射留存。原执行器收尾被自持canonical句柄阻挡，exit1原日志保留；句柄释放后只读核对589 SHA及8/23状态通过，没有重放。',
      '- 初始预测578MiB=450 active＋3×24 closed＋16 report＋32 interim＋8 independent，未降低原门。完整13根和13.5GiB连续30秒/native前12GiB/运行7.5GiB门通过。新输入三文件硬链物化，仅创建新只读路径，全部实际字节和SHA相同。',
      f'- interim实占{interim_bytes}B<32MiB，独立复核{verification_bytes}B<8MiB。所有本轮自有原生进程已关闭。',
      '- 本次用户任务合计1250秒：成功四臂1000＋失败250；累计57262/86400。保护14640、C64待用1000保持，真正未预留13498。构建、存储与离线审计没有新负载计费。',
      '', '本轮没有新的同期B24完整缓存或DG22关缓存，故不正式重判30%/20%目标或D/C P99保护线。未测C64、比赛直连、真实PPU/Qwen；没有发布补丁或替换保留基线。',
      '', '## 证据入口','',
      link('冻结计划',PLAN)+' · '+link('完整原生指标',RESULTS/'REPORT.md')+' · '+link('两对裁决',RESULTS/'verdict.json')+' · '+link('原生CSV/JSON/实际CLI证据',RESULTS/'evidence-index.json'),
      '', link('独立逐原包复核',INDEPENDENT/'summary.json')+' · '+link('正序169逐条',INDEPENDENT/'pair-1-169-actual-native.csv')+' · '+link('反序169逐条',INDEPENDENT/'pair-2-169-actual-native.csv'),
      '', link('存储只读恢复收据',HERE/'prepare/owned-storage/recovered-final-receipt.json')+' · '+link('存储独立复核',HERE/'audit/owned-recovery-01/post-recovery-review.json')+' · '+link('最终机器回执',HERE/'final-verification.json')+' · '+link('后续执行提示词',HERE/'next-execution-prompt.txt')]
    write(HERE/'RESULT.md','\n'.join(md)+'\n')
    prompt=f'''本轮已完整完成，不自动授权任何新负载。先读 {HERE/'RESULT.md'}、final-verification.json、audit/native-final-review-01/summary.json。\n\n保留当前318/544受控正确恢复和原生产补丁2721b8…，不叠加第二项解析改动。原生O/P/P/O共有8738请求、2502正确HIT；正反序全TPOT降低14.50%/9.07%、RPS提高14.19%/9.61%，但P99变差3.45%/5.10%，原控制噪声0.19847%，故补丁未通过增量验收。共同issued净增加222/154正确HIT（新增257/235、丢失35/81）；固定169输入在P2/P3实际恢复166/146，不能用318C1机会当性能。\n\n下一步优先只读沿request_id追P2/P3的MISS慢尾与丢失HIT：真实候选/point/score未公开保持UNKNOWN；实际gate、selected backend、backend queue、prefill、首正文、guard阶段和训练锚用现成raw证据。166/146以外的3/23分别admission2/3、low_margin1/20，禁止调低阈值/margin或扩大online ID/标签规则。先判断瓶颈与缓存闭环竞争/调度的关系，不因已知性能退化挑选重跑。\n\n如后续明确授权新实验，另建独立namespace/冻结计划，沿当前已验priority observer保持完整13根、所有default-deny见证与3/45/8MiB规则、C30/w4/RP2/60s、全输入与所有失败，fresh预算/资源过门后才激活。旧dp30v1未激活元数据弃用、dp30v2 O1库存失败250秒、存储executor收尾exit1均保留；只读postcheck已验589SHA，不能重放已做8硬链/23压缩。恢复映射与physicalID/allocation边界见收据，未来写共享实体前先恢复独立副本。\n\n只有新同期B24完整缓存、DG22关缓存及同解析版本的完整对照才可正式重判30%/20%与D/C P99保护；本轮没有这些控制，不回填历史结果。累计57262，保护14640/C64待用1000，未预留13498秒，以最新账本为准。所有本轮进程已关闭；本提示词只是下一任务草案。\n'''
    write(HERE/'next-execution-prompt.txt',prompt)
    files=[HERE/name for name in ('RESULT.md','next-execution-prompt.txt','final-verification.json','finalize.py','retained-baseline.json','root-audit-check.json')]
    files += [PLAN,HERE/'runner-v3/preregistration.json',HERE/'runner-v3/native-admission.json',HERE/'prepare/build-receipt.json',HERE/'audit/actual-build-review.json']
    files += [RESULTS/name for name in ('SUMMARY.json','REPORT.md','verdict.json','evidence-index.json')]
    files += [INDEPENDENT/name for name in ('summary.json','evidence-sha256.json','pair-1-169-actual-native.csv','pair-2-169-actual-native.csv')]
    files += [HERE/'prepare/owned-storage'/name for name in ('application-journal.json','postcheck-failure-receipt.json','recovered-final-receipt.json')]
    files += [HERE/'audit/owned-recovery-01/post-recovery-review.json',HERE/'audit/AUDIT.md',HERE/'audit/TAIL-STAGES.md',HERE/'audit/evidence-sha256.json']
    for arm in read(RESULTS/'evidence-index.json'):
        assert arm['status']=='CLOSED'
        for f in arm['files']:
            path=Path(f['path']);assert sha(path)==f['sha256'];files.append(path)
    dump(HERE/'final-evidence-index.json',{'schema':'DG22_OPPO_final_evidence_index_v1','native_plan_sha256':EXPECTED_PLAN,
      'files':[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in dict.fromkeys(files)],
      'raw_recursive_manifests':[str(RESULTS/'evidence-index.json'),str(INDEPENDENT/'evidence-sha256.json'),str(HERE/'audit/evidence-sha256.json')],
      'new_business_requests':0})
    print(json.dumps({'finalized':True,'native_requests':8738,'correct_HITs':2502,'TPOT_reduction':[r['all_request_mean_TPOT_reduction_fraction'] for r in pairs],
      'P99_increase':[r['native_P99_increase_fraction'] for r in pairs],'acceptance':False,'interim_bytes':interim_bytes,
      'independent_bytes':verification_bytes,'total_charged':57262,'task_charged':1250}))


if __name__=='__main__':main()
