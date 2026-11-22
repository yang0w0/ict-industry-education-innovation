"""Seal an offline candidate and close its admission gate; never starts load."""
import argparse, datetime, difflib, hashlib, json, pathlib, subprocess

HERE = pathlib.Path(__file__).resolve().parent
BASE = HERE.parent
FILES = ['internal/routing/s2_policy.go', 'internal/routing/s2_policy_test.go',
         'internal/routing/s2_replay_test.go', 'docs/interfaces/routing.md']
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(pathlib.Path(p).read_text('utf-8'))
def save(name, value):
    (HERE/name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8')
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()

def seal(source):
    parent = BASE/'continuation-20261104-01a1a6b3/candidate-b24/candidate-v24.json'
    identity = read(parent)
    mismatches = [name for name, expected in identity['source_files'].items()
                  if name not in FILES and sha(source/name) != expected]
    assert not mismatches, mismatches
    assert sha(source/'internal/routing/scheduler.go') == sha(BASE/'scheduler-c64-20261105/source/scheduler-b24.go')
    parts = []
    for name in FILES:
        old = subprocess.run(['git','show',identity['source_commit']+':'+name],cwd=source,capture_output=True)
        before = old.stdout.decode('utf-8') if old.returncode == 0 else ''
        assert name != 'docs/interfaces/routing.md' or 'diff --git a/docs/interfaces/routing.md' not in (parent.parent/'source-v24.patch').read_text('utf-8')
        after = (source/name).read_text('utf-8')
        parts.append(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+name if before else '/dev/null',tofile='b/'+name)))
    (HERE/'source-s2-core-vs-b24.patch').write_text(''.join(parts),'utf-8')
    owned = {name:sha(source/name) for name in FILES}
    local = ['preregistration.json','prepare-replay.py','replay-input.json.gz','replay-preparation.json','closeout.py']
    save('source-candidate.json', {'schema':'s2_offline_core_seal_v1','at_utc':now(),'source_root':str(source),
         'base_commit':identity['source_commit'],'parent_b24_seal':{'path':str(parent),'sha256':sha(parent)},
         'unchanged_b24_sealed_files':len(identity['source_files'])-sum(n in FILES for n in identity['source_files']),
         'source_files':owned,'offline_files':{n:sha(HERE/n) for n in local},
         'patch_sha256':sha(HERE/'source-s2-core-vs-b24.patch'),
         'gateway_s2_binary':None,'gateway_adapter':'NOT_IMPLEMENTED: signal gate must pass first',
         'control':read(BASE/'scheduler-c64-20261105/source-candidate.json')['runtime']['control'],
         'ledger_sha256':sha(BASE/'load-ledger.jsonl'),'online_baseline':'B24'})
    print(json.dumps({'sealed':True,'source_files':len(owned),'gateway_admitted':False}))

def finish(source):
    sealed=read(HERE/'source-candidate.json')
    assert all(sha(source/n)==v for n,v in sealed['source_files'].items())
    assert all(sha(HERE/n)==v for n,v in sealed['offline_files'].items())
    assert sha(BASE/'load-ledger.jsonl')==sealed['ledger_sha256']
    assert sha(sealed['control']['path'])==sealed['control']['sha256']
    replay=read(HERE/'offline-replay.json');reg=read(HERE/'preregistration.json')
    fraction=replay['evaluable_decisions']/replay['evaluation_decisions']
    unknown=replay['busy_r_unknown']/replay['busy_candidate_predictions']
    gate=reg['offline_admission'];issues=[]
    if fraction<gate['minimum_fully_evaluable_holdout_decision_fraction']:issues.append('insufficient_fully_evaluable_decisions')
    if unknown>=gate['almost_all_unknown_busy_risk_fraction']:issues.append('almost_all_busy_risk_unknown')
    if replay['different_choices']<gate['minimum_recipe_choice_differences']:issues.append('recipes_do_not_diverge')
    assert issues, 'Do not auto-close a passing admission; implement online adapter and registered protocol first'
    tests=read(HERE/'validation.json');assert tests['routing_exit']==0 and tests['build_exit']==0 and tests['structure_exit']==0
    review=read(HERE/'independent-core-review.json')
    assert review.get('status')=='PASS_OFFLINE_SCOPE_ONLY', 'final independent review required'
    metrics=['TTFT P99 gain','TTFT P50 regression','TTFT P95 regression','all-request mean TPOT regression','native success RPS','Mock work throughput','CPU/success','peak RSS','errors/timeouts/cancels/missing/leaks','actual C64 concurrency']
    verdict={'schema':'s2_no_admission_closeout_v1','at_utc':now(),'retain':'B24','candidate_retained':False,
             'decision':'DO_NOT_ADMIT_CURRENT_S2_CORE','performance_verdict':'UNKNOWN_NOT_MEASURED',
             'first_failed_gate':'R observation identifiability and offline evaluability',
             'offline_failures':issues,'evaluable_fraction':fraction,'busy_R_unknown_fraction':unknown,
             'native_arms_activated':0,'native_metrics':{f'pair_{i}':{m:'UNKNOWN' for m in metrics} for i in (1,2)},
             'S1_historical_P99_gain_preserved_by_S2':'UNKNOWN; no S2 C64 samples, cross-round comparison forbidden',
             'budget':reg['budget'],'not_validated':['online adapter/atomic choose-reserve+M11 release wiring','native C64 ABBA','independent holdout ABBA','full-cache integration/HIT zero backend regression','homogeneous and 5/10/20% speed gaps','role-swap recovery performance','short congestion recovery','2/8/32/128 cost and real physical multinode','formal real-model competition targets'],
             'falsifiable_explanation':'Request-average D is not an instantaneous per-load response; clipped or variable decode exposure leaves no supported adjacent-load marginal estimate. Exact non-overflow phase intervals with valid per-unit duration, held out in time, could refute this for a future implementation; do not sweep weights.',
             'source_seal_sha256':sha(HERE/'source-candidate.json'),'ledger_unchanged':True}
    save('verdict.json',verdict)
    text=['# S2 去留决定：保持 B24，当前核心不准入发压','',
          '**先决信号门失败；S2 原生性能为 UNKNOWN。** 已实现并保留离线评分/预测核心、独立预留账本及测试，尚未接入网关。未启动 S2 gateway，也没有 B24/S2 新原生样本。不能声称已保住 S1 的约31%尾延迟收益或通过TPOT门。','',
          '## 冻结证据与范围','',
          '[B24/S1 核验](frozen-input-audit.json)逐项核对二进制、证据SHA、6387条原生记录和预算。S1 正序全请求TPOT +4.356% 超过3%，继续淘汰；B25未进入对照。隔离副本重放 B24 完整patch，所有受封存原文件除本次接口附录外保持身份；scheduler.go逐字节等于B24。','',
          '[架构检查](ARCHITECTURE.md)记录缺口；[补丁](source-s2-core-vs-b24.patch)、[源码/控制二进制身份](source-candidate.json)、[预注册](preregistration.json)、[独立复核](independent-core-review.json)。没有S2 gateway二进制；core test exe身份在validation.json。','',
          '## 离线信号与同快照比较','',
          '纯解码训练目标6387/6387有效，单位 ms/Mock工作单位；全部保留。可供R近似训练的≥80%单精确decode桶样本119/6387（1.863%），进一步排除任何32+后118。校准前20秒已完成的1976条中仅40条具备该负载样本；冻结每节点256条上限及相邻精确负载各≥2条规则，不根据回放结果改参。至少80%同负载也仍有至多20%混合暴露，不能声称因果外部性。','',
          '|项目|结果|','|---|---:|',f"|历史正式决策总数|{replay['decision_total']}|",f"|时间留出评估决策|{replay['evaluation_decisions']}|",f"|所有候选T/D/R均有效|{replay['evaluable_decisions']}（{fraction:.3%}）|",f"|忙节点R未知|{replay['busy_r_unknown']}/{replay['busy_candidate_predictions']}（{unknown:.3%}）|",f"|T/D/R回退候选次数|{replay['fallback_candidates']}|",f"|50/25与45/30不同选点|{replay['different_choices']}|",f"|其中全部候选可评估的不同选点|{replay['different_fully_evaluable_choices']}|",'',
          '[完整离线指标及不同选点实例](offline-replay.json)、[逐决策评分/信号年龄/来源/回退](recipe-decisions.jsonl.gz)、[原始信号覆盖及节点分层](signal-coverage.json)、[准备过程/关联/时钟校验](replay-preparation.json)。T是选点完成→首可见正文的条件均值，包含后端等待，不另加队列项；D使用已完成生成诊断，不用请求未来输出。两种配方共用同一预测器和快照；只训练校准截点之前已经完成的样本，留出期不再训练。历史快照自身不是原子全节点快照，比较不修复其历史偏差。不同选点只证明规则可能分流，未选节点反事实未知。','',
          f"留出期仅对历史实际选中节点的误差：{replay['selected_historical_holdout_error']}。预测误差不是客户端性能成绩；大量R缺失使权重5点变化不具备收益归因基础。手算交叉点22.222ms与旧16.667ms、超尺度继续增长均有定向测试。",'',
          '## 逐配对预注册门表','',
          '|门|正序 B24①/S2②|反序 B24④/S2③|','|---|---|---|',
          '|B24两臂P99噪声≤5%|UNKNOWN|UNKNOWN|','|P99收益≥max(5%,2×噪声)|UNKNOWN|UNKNOWN|',
          '|P50/P95/全请求均值TPOT退化≤5%/3%/3%|UNKNOWN|UNKNOWN|',
          '|RPS/工作吞吐降幅≤3%/3%|UNKNOWN|UNKNOWN|',
          '|CPU/成功请求、RSS增加≤10%/15%；原绝对门|UNKNOWN|UNKNOWN|',
          '|错误/超时/取消/缺失/泄漏=0；实际并发64|UNKNOWN|UNKNOWN|','',
          '**四臂未激活，没有新原生JSON/CSV/CLI或request_id关联索引可交付。** 不能用离线回放或旧S1数据补写S2指标；因此选点/派发等待、后端排队、首正文、解码、节点工作量、最慢1%、800ms截顶与切换轨迹全部S2原生指标均UNKNOWN。旧完整指标可查[冻结S1报告](../scheduler-c64-20261105-infra2/ANALYSIS.md)及其链接，但不充当S2成绩。','',
          '## 验证、预算与未验证范围','',
          '[验证回执](validation.json)：routing包、全部构建、结构校验通过；race环境错误 `0xc0000139`，未成功执行。独立账本1024次真实方法调用排空及取消测试只验证隔离状态机，不等于网关真实请求生命周期或选择+预留原子联接；该线上适配未实现。','',
          '新发压/激活/计费/预留均0秒，账本SHA保持不变：累计49,512/86,400秒，保护14,640秒，可用22,248秒。条件满足后的首组1000秒预记未执行，因为没有正式入场；未动MC或保护预留。','',
          '首先不满足的是R可识别性及可评估覆盖门，非TPOT实测越线。可证伪解释：完成请求的整体D无法在高变动、32+截顶负载下识别相邻负载边际响应；未来若取得精确未溢出的阶段负载与同阶段每步耗时，并在时间留出上验证支持率/误差，该解释可被推翻。不能仅放宽缺测门或循环扫权重。','',
          '未验证：线上适配、原生C64及独立ABBA、完整缓存/HIT零回源集成、同质/小速度差/角色互换恢复、短时拥堵恢复、2/8/32/128离线成本和真实多节点C64、真实模型竞赛验收。原50%/20%/30%目标独立保留；固定Mock历史不写成真实模型成绩。']
    (HERE/'RESULT.md').write_text('\n'.join(text)+'\n','utf-8')
    files=[p for p in HERE.iterdir() if p.is_file() and p.name!='publication-manifest.json']
    save('publication-manifest.json',{'schema':'s2_offline_evidence_manifest_v1','at_utc':now(),'files':{p.name:sha(p) for p in files}})
    print(json.dumps({'retain':'B24','native_arms':0,'offline_failures':issues,'new_charge':0}))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['seal','finish']);ap.add_argument('--source',required=True);a=ap.parse_args()
    source=pathlib.Path(a.source);assert source.is_absolute()
    (seal if a.action=='seal' else finish)(source)
