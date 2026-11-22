"""Publish independent design decisions and the preserved prearm denial."""
import datetime,hashlib,json,pathlib
HERE=pathlib.Path(__file__).resolve().parent
BASE=HERE.parent
def read(p):return json.loads(pathlib.Path(p).read_text('utf-8'))
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(name,v):
 p=HERE/name
 if p.exists():raise FileExistsError(p)
 p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n','utf-8')
guard=read(HERE/'guard-screen.json');reg=read(HERE/'preregistration.json')
assert guard['signal_gate_pass'] and {a['arm'] for a in guard['arms']}=={2,3}
assert read(HERE/'s2-closure.json')['decision']=='CLOSE_CURRENT_DESIGN'
source=read(HERE/'native-dg22/source-candidate.json')
root=pathlib.Path(source['source_root'])
assert all(sha(root/n)==v for n,v in source['candidate_source_files'].items())
assert read(HERE/'online-validation.json')['go_test_all_exit_code']==0
assert read(HERE/'independent-online-review.json')['status']=='PASS_FOR_NATIVE_PREPARATION_ONLY'
watch=read(HERE/'native-dg22/resource-watch-01.json')
assert max(s['available_bytes'] for s in watch['samples'])<watch['required_bytes']
old=BASE/'scheduler-s2-20261105';manifest=read(old/'publication-manifest.json')
assert all(sha(old/n)==v for n,v in manifest['files'].items())
initial=read(HERE/'input-verification.json');assert sha(BASE/'load-ledger.jsonl')==initial['ledger_sha256']
native_gates=['baseline noise <=5%','each-pair TTFT P99 gain >=max(5%,2*noise)',
              'P50/P95/mean TPOT regression <=5%/3%/3%','RPS/work throughput drop <=3%/3%',
              'CPU/success increase <=10%, peak RSS increase <=15%, unchanged absolute limits',
              'errors/timeouts/cancellations/missing/leaks=0, actual concurrency=64']
verdict={'schema':'routecache_followup_final_decisions_v1','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'retained_baseline':'B24','S2':'CLOSED: zero reliably aligned response/load pairs; no new identifiable R information',
 'S1_DG22':'SEALED_CANDIDATE_PENDING_NATIVE_RESOURCE_GATE','candidate_retained_as_baseline':False,
 'offline_signal_pass':True,'online_implementation_and_tests_pass':True,
 'first_S2_failure':'same-node same-work same-time relevant total-inflight exposure alignment, 0/6387',
 'first_DG22_unmet_condition':'prearm available RAM < unchanged 16 GiB; no services or native workload activated',
 'native_performance':'UNKNOWN_NOT_MEASURED','native_attempts':1,'activated_arms':0,'issued_native_requests':0,
 'pair_gates':{f'pair_{i}':{g:'UNKNOWN' for g in native_gates} for i in [1,2]},
 'new_charge_seconds':0,'ledger_sha256_unchanged':initial['ledger_sha256'],
 'budget':{'charged_seconds':49512,'limit_seconds':86400,'protected_seconds':14640,
           'nonprotected_unspent_seconds':22248,'pending_campaign_reservation_seconds':1000,
           'unreserved_available_seconds':21248,'new_activated_charge_seconds':0},
 'no_intervention_in_other_tasks_or_MC':True,'old_evidence_unchanged':True,
 'not_validated':['native ABBA performance','independent unused-input confirmation','online concentration and feedback recovery','full-cache integration','homogeneous/small gaps/role reversal/physical scale','real-model competition targets'],
 'evidence':['alignment-audit.json','s2-closure.json','reconstruction.json','guard-screen.json','guard-source-freeze.json',
             'online-validation.json','independent-online-review.json','native-dg22/source-candidate.json',
             'native-dg22/plan.json','native-dg22/preflight-denied-01/receipt.json','native-dg22/resource-watch-01.json']}
save('verdict.json',verdict)
lines=['# 离线裁决与原生入场结果','',
 '**保持 B24。S2 关闭；唯一独立候选 S1-DG22 已通过离线信号门和在线实现验证，保留为封存待测候选，尚不能替代 B24。原生首臂在激活前被原 16 GiB 内存门拒绝；没有负载、没有新增计费，性能全部 UNKNOWN。**','',
 '## S2 的独立关闭决定','',
 '第一处不满足：同节点、同批实际工作单位、同时间段的响应与相关负载没有可靠对齐，0/6387。冻结 Mock 每步读取总在途；旧 R 拟合使用活跃解码。完整生成 D 含首正文之前的模拟步骤，网关曝光从首正文后的 Flush 起，缺少该段对应工作单位/逐步负载；异步日志时间也不能替代后端采样 epoch。故不进入附加拟合，不用完整直方图猜填未观测响应，不删 R 或改分母，不放宽原 80% 门。关联预测与新增请求的因果拖累均不能混称。','',
 '|臂|正式请求|all 单精确/精确混合/32+|decode 单精确/精确混合/32+|可靠同段配对|',
 '|---|---:|---|---|---:|',
 '|1 B24|1608|5 / 114 / 1489|12 / 371 / 1225|0|',
 '|2 S1|1615|38 / 555 / 1022|26 / 1556 / 33|0|',
 '|3 S1|1597|13 / 557 / 1027|22 / 1554 / 21|0|',
 '|4 B24|1567|7 / 154 / 1406|10 / 386 / 1171|0|','',
 '直方图三类互斥，缺失/无效均0；无法可靠对齐是另一维，6387/6387，不能从这些桶中相减。全在途任意32+为4944/6387，活跃解码任意32+为2450/6387。[逐节点/逐请求/相邻负载与时钟证据](alignment-audit.json)、[审计说明](alignment-audit.md)、[S2 独立关闭回执](s2-closure.json)。相邻负载的曝光次数只是描述性分布，真正同段响应支撑为0，误差保持UNKNOWN。','',
 '原切分4155留出决策、8310候选、7286/7286忙节点R未知、完整可评估0不变。64次配方换点中仅28次双D有效且均无回退；所有290次双D无回退决策均在第三臂。valid数值、本节点历史、当前负载邻域支撑三者分列，不能以fallback仍valid声称信号可靠。','',
 '## 唯一独立候选 S1-DG22','',
 '只在S1真实原选择预计解码更慢时改选一次。总在途+本请求作为条件特征，按节点×可见长度档×宽4占用cell预测请求总体T/D；前10秒已完成数据拟合固定均值，10～20秒自身节点/同cell数据校准P95绝对误差，20秒后诊断评估。fit/cal各至少8样本，无跨节点借误差或缺测回退。D差必须严格大于双方D误差之和；保守首正文损失上界不得超过22.2×保守解码节省下界。此为关联预测，不是逐工作步R模型。所有既有样本均已看过，属于诊断数据，不是独立留出复验。','',
 '[冻结判定规则](preregistration.json)、[离线源码/输入封存](guard-source-freeze.json)、[筛查完整结果](guard-screen.json)、[逐决策](guard-decisions.jsonl.gz)、[cell样本/误差/ID](guard-cells.json)、[独立逐2088条复算](independent-guard-review.json)。','',
 '|项目|S1 第2臂|S1 第3臂|','|---|---:|---:|']
arms=guard['arms']
for label,key in [('全部原生记录','full_native_requests'),('20秒前决策','first20_decisions'),('10秒前已完成fit','fit_completed_requests'),('10～20秒决策','calibration_window_10_to20_decisions'),('20秒前已完成且有fit支持的cal','calibration_requests_with_supported_fit'),('20秒后诊断分母','evaluation_requests_including_unknown'),('T/D及校准双侧完整支撑','fully_supported'),('条件改选次数','redirects')]:
 lines.append('|'+label+'|'+str(arms[0][key])+'|'+str(arms[1][key])+'|')
lines += ['|完整支撑率|99.905%|99.904%|','|改选方向|mock-b→mock-a 384次|mock-b→mock-a 380次|',
 '|全轨迹最长串 原→固定态改选|34→685|31→750|','|全轨迹切换 原→固定态改选|769→269|734→256|','',
 '两臂分别超过80%且均有误差之外的可靠机会，离线信号门通过。固定状态单步改选明显重新集中，但没有反馈改派后的新占用、历史或请求到达，不能当作线上收益或伤害，也没有事后新增集中度拒绝门。100ms/1s集中度、顺序重叠/同刻的不确定性均在筛查JSON中保留。','',
 '原S1选择3212/3212由原生request_id、网关日志、switch记录三方关联并全部位于概率support内；实际非argmin490/476次，不用最低分替代抽签。单支持确定首选281/265，多支持RNG精确重执行UNKNOWN 1334/1332。原子预留完整重执行UNKNOWN，存在effective−raw=-1的实际反例，不能把非原子差当预留数。[完整重建](reconstruction.json)、[重建边界](reconstruction.md)。这些UNKNOWN与已经观测到的真实选择分别陈述。','',
 '## 在线实现与验证','',
 '[源码及二进制身份](native-dg22/source-candidate.json)、[相对B24补丁](source-dg22-vs-b24.patch)、[运行时SHA](native-dg22/candidate-runtime.json)、[构建信息](native-dg22/build-info.txt)。新DG22隔离副本从B24完整patch再叠加冻结S1建立；不修改旧S2目录/源码，也不改变Mock、缓存、流式分块或负载。仅M0/M7/M11/M12路由及必要观测/交接改变。','',
 'M7将统一guard快照、改选、原子预留串行衔接；CommitRegistered把真实工作登记和预留转移置于同一边界，避免双计。取消/重试/完成保留实际生命周期，不预测释放。M11直接用首正文monotonic time减选点完成时刻，仅完整成功、明确Mock单位、无重试样本训练；每臂前4初始化不训练，第5次正式选择起锚。原生前必须核验初始化四次全部成功且无重试。','',
 '[全仓验证](online-validation.json)：build ./...、test ./...、structurecheck全部通过；M0 2项、M12 1项、M7 9项、M11 20项定向通过，含1024并发生命周期和真实handler路径。race本轮仅尝试一次，仍0xc0000139环境加载失败，未执行成功；[本轮原错](api-race.log)与[旧原错](../scheduler-s2-20261105/race-core.log)均保留。[M11验证](api-validation.json)、[M7早期失败摘要](m7-initial-test-failures.md)、[独立在线审阅](independent-online-review.json)与全部失败记录保留。','',
 '## 原生入场及逐配对门','',
 '[四臂冻结计划](native-dg22/plan.json)、[runner验证](native-dg22/runner-validation.json)、[runner身份](native-dg22/runner-freeze.json)。C64/w8/RP4、60秒、两台冻结异构Mock，缓存和L3关闭，输入/种子/初始化/排空/观察器保持原协议；B24严格配置解析不识别新字段，唯一路由配置差为候选新增decode_guard节，其余逐字段规范化一致。','',
 '首臂B24①激活前，原Stable16GiB门发现可用15250087936字节（约14.20GiB）而要求17179869184字节。随后12个样本的60秒只读观察始终不足16GiB，未重新入场。没有接管或干预其他任务/MC，没有降低保护或资源门。[拒绝原错与封存回执](native-dg22/preflight-denied-01/receipt.json)、[原始arm日志](native-dg22/arm-01.log)、[只读资源观察](native-dg22/resource-watch-01.json)。','',
 '|原门|正序 B24①/DG22②|反序 B24④/DG22③|','|---|---|---|']
for gate in native_gates:lines.append('|'+gate+'|UNKNOWN|UNKNOWN|')
lines += ['','四臂均未激活，没有新AIPerf原生JSON/CSV/CLI执行结果或请求性能记录；TTFT均值/P50/P95/P99、全请求平均TPOT、NEW窗口P99、RPS、工作量/s、错误/超时/取消、网关等待与后端等待等全部原生性能为UNKNOWN，不能用离线改选次数代替。冻结计划中的CLI只是待执行命令。主门及独立未用输入复验均未执行；S1-DG22不能纳入运行基线。','',
 '## 预算与交接','',
 '账本保持49,512/86,400秒；新增激活和计费均0。保护14,640秒不动，非保护未花总额22,248秒；其中本四臂待用预留1,000秒，未预留可用21,248秒。失败是启动前资源拒绝，不是候选性能失败；没有启动后失败臂，也没有为修报告重发。[初始证据/账本核验](input-verification.json)、[最终回执](verdict.json)。','',
 'S2 的关闭决定完整保留；DG22信号和实现已通过，只在资源满足后续跑原冻结计划。真实反馈、原生ABBA及独立复验、缓存集成/角色互换/更大节点数、真实模型原竞赛50%/20%/30%目标均未验证。固定Mock诊断不作为真实模型成绩。待恢复的具体入口见[续跑提示词](RESUME-PROMPT.txt)。']
(HERE/'RESULT.md').write_text('\n'.join(lines)+'\n','utf-8')
(HERE/'RESUME-PROMPT.txt').write_text('''续跑已封存 S1-DG22 原生实验，不重开已关闭 S2、不扫参数。先读本目录 RESULT.md、verdict.json、native-dg22/plan.json、source-candidate.json、candidate-runtime.json、preflight-denied-01/receipt.json；核对全部SHA、最新账本与资源归属。B24仍冻结。若原Stable16GiB及所有原资源/预算门未满足，保持阻塞，不干预MC或其他任务，不改门槛。
资源满足后，使用已保留AIPerf venv，PYTHONUTF8=1，从native-dg22/run.py verify开始，再按activate 1、2、3、4串行执行原计划B24/DG22/DG22/B24。原第一臂尚未启动任何服务/负载，预拒绝证据已经复制封存，不能覆盖失败记录。不得重新prepare或换输入/源码/二进制/配置，若最新外部状态不兼容须先给具体证据。
每臂发压60s、C64/w8/RP4，先核对4次初始化成功且无重试。每激活臂250秒照计，原四臂计划待用预留1000秒，保护14640秒不动。当前累计49512秒，非保护未花总22248秒（扣待用预留后未预留21248秒）。全部请求保留。后处理失败仅用recover或新离线恢复脚本在原数据上恢复，不重发。
完整报告原生指标、逐request关联、网关等待和后端等待独立区间及guard上下文，单独执行每对原门；任何UNKNOWN不判胜。主门通过才在未用输入排列做独立ABBA复验。离线384/380次改选与685/750长串是冻结轨迹诊断，不是性能收益。最后保持CHANGED/VALIDATION/DONE交付，禁止把固定Mock结果写作真实模型正式验收。
''','utf-8')
files=[p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='publication-manifest.json']
save('publication-manifest.json',{'schema':'followup_evidence_manifest_v1','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':{str(p.relative_to(HERE)).replace('\\','/'):sha(p) for p in files}})
print(json.dumps({'S2':'CLOSED','DG22':'PENDING_RESOURCE_GATE','baseline':'B24','native_requests':0,'new_charge':0,'manifest_files':len(files)}))
