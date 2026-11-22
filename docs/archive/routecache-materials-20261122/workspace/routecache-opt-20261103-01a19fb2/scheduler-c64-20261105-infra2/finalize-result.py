"""Close this measured candidate without changing the active B24 source or runtime."""
import datetime, hashlib, importlib.util, json, msvcrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
def read(path):
    return json.loads(Path(path).read_text('utf-8'))
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

spec = importlib.util.spec_from_file_location('_final_s1_contract', HERE/'recover-arm04-v3.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
plan, graph = module.verify_binding()
with (BASE/'dispatch.global.lock').open('r+b') as guard:
    guard.seek(0)
    msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
    try:
        assert read(BASE/'dispatch-owner.json')['state'] == 'closed'
        review = read(HERE/'independent-final-review.json')
        assert review['passed'] and not review.get('issues')
        switch_review = read(HERE/'independent-switch-review.json')
        assert switch_review['passed'] and not switch_review.get('issues')
        for receipt in (review,switch_review):
            for name,digest in receipt['source_sha256'].items():
                path = Path(name) if Path(name).is_absolute() else HERE/name
                assert sha(path) == digest, 'Review no longer matches: '+name
        assert read(HERE/'final-producer-clock-ledger-audit.json')['passed']
        assert read(HERE/'report-pipeline-verification.json')['passed']
        summary = read(HERE/'SUMMARY.json')
        verdict = read(HERE/'verdict.json')
        assert verdict['summary_sha256'] == sha(HERE/'SUMMARY.json')
        assert verdict['failed_gates'] == ['pair_1:TPOT_all_request_mean_ms_per_Mock_unit']
        assert not verdict['candidate_retained'] and verdict['retained_baseline'] == 'B24'
        assert [row['issued'] for row in summary['arms']] == [1608,1615,1597,1567]
        for arm in (1,4):
            receipt = BASE/'sc64i2'/f'a{arm:02d}'/('revalidated-v2.json' if arm==1 else 'revalidated-v3.json')
            assert read(receipt)['passed']
        for arm in (2,3):
            assert read(BASE/'sc64i2'/f'a{arm:02d}/result.json')['state'] == 'complete'
        current_path = BASE/'queue-c64-20261105/CURRENT.json'
        current = read(current_path)
        assert current['version'] == 'B24' and not current['candidate_B25_retained']
        charge = graph.bench.charged()
        assert charge == 49512
        runtime = plan['runtime']
        for key in ('control','candidate','mock'):
            assert sha(runtime[key]['path']) == runtime[key]['sha256']
        evidence = [HERE/name for name in ('SUMMARY.json','verdict.json','ANALYSIS.md','SWITCHING.md','SWITCHING-DETAILS.md','supplementary-numeric-check.json',
                    'independent-final-review.json','independent-switch-review.json','final-producer-clock-ledger-audit.json',
                    'validator-amendment-v2.json','validator-amendment-v3.json')]
        evidence += [BASE/'scheduler-c64-20261105'/name for name in
                    ('source-candidate.json','source-s1-vs-b24.patch','preregistration.json','S1-BOUNDARIES.md')]
        decision = {
            'schema':'routecache_s1_rejected_freeze_v1',
            'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'retained_baseline':'B24', 'candidate':'S1', 'candidate_retained':False,
            'reason':verdict['failed_gates'], 'order':['B24','S1','S1','B24'],
            'issued_successful_requests':6387, 'errors_timeouts_cancellations':0,
            'runtime':runtime, 'source_candidate_retained_for_review':True,
            'active_CURRENT_unchanged':{'path':str(current_path),'sha256':sha(current_path)},
            'budget':{'initial_charged_seconds':48262,'charged_seconds':charge,'limit_seconds':86400,
                      'task_charged_seconds':1250,'valid_ABBA_charged_seconds':1000,
                      'failed_activation_charged_seconds':250,'postprocessing_recovery_extra_seconds':0,
                      'protected_seconds':14640,'unprotected_available_seconds':86400-charge-14640},
            'not_executed':'independent confirmation, full-cache integration, service-gap matrix, role swap and physical node expansion; main gate failed',
            'race':'not executed successfully; runtime load error 0xc0000139',
            'formal_targets_unchanged':True,
            'evidence':{str(path):sha(path) for path in evidence}}
        save(HERE/'frozen-decision.json',decision)
        text = '''# S1 结果与冻结决定

S1 未通过完整预注册门，运行基线继续冻结 B24。S1 源码、二进制及全部结果保留供审阅；没有合入第二个调度机制。

S1 仅将 weighted_cost 的并发归一化分母从硬上限尺度，改为同次全模型快照的最大有效在途（含未提交预留，下限 1）。原子准入、真实工作生命周期和速度回退保持原行为。隔离 B24 已重建出与封存二进制完全相同的 SHA，B25 未进入基线。

|指标|正序 B24→S1|反序 B24→S1|
|---|---:|---:|
|客户端 TTFT P99|1555.950→1078.589 ms（−30.680%）|1576.781→1060.915 ms（−32.716%）|
|全请求 TPOT|27.3954→28.5887 ms/Mock工作单位（+4.356%）|28.7046→28.9044（+0.696%）|
|原生成功 RPS|+0.513%|+1.343%|

控制 P99 波动为 1.329883%，两对 P99 均超过冻结的 5% 最小收益门。唯一未通过项是正序全请求 TPOT 退化 4.356%，超过 3% 上限；P50/P95、RPS、工作吞吐及采样 CPU/RSS 门均通过。因此 S1 是本轮已测方案中尾延迟更好的候选，仍不满足整体保留约束。工作吞吐沿用注册的原生 benchmark_duration；原生 RPS 使用 observation_duration，先前“同分母”的文字假设已勘误，原字段、公式和门限均未改变。

实际决策证据显示，B24 最长快节点连续派发为 482/330 次，S1 为 34/31 次；S1 实际节点切换反而增加。慢节点份额由 B24 的 14.30%/19.91% 变为约 36.7%。B24 的最低分多次随完成反馈更新的 TTFT/TPOT 翻转；两节点 queue/decode queue 均缺测，不能归因于五秒队列遥测。S1 更早响应本地工作量，削弱长串集中和极慢路径，但更多慢节点工作与节点内变化合计产生上述 TPOT 代价。比例本身不构成错误，混合分解只为算术核对，不能冒充独立因果效应。

例如 S1 的 7.9848998 秒决策：快/慢节点有效在途为 38/24，实记分母 38；慢节点的并发贡献优势 −0.0708502 抵消了历史速度项劣势 +0.0559784，实际条件选择概率约 79.592%。这是实际选点的信号与贡献解释，不是把某条反事实轨迹算作性能成绩。

四臂共 6387 条原生请求完整保留，全部成功；未按成功数截齐或删尾。首、末 B24 原生窗口已完成后的后处理错误均在同一批数据上恢复，未重发；原错误记录和时钟精度校验修订均保留。另一次实际失败启动的 250 秒照常计费，启动前资源拒绝未发请求。

同一事后诊断阈值 TTFT≥1500ms 的请求数依次为 47/1608、0/1615、0/1597、82/1567；800ms queue_rule 截顶数为 1098、2、0、967（各以该臂完整请求数为分母）。它们是补充解释指标，不是更改后的保留门。四条初始化输入同序同参数，但初始化节点分配依次为(快4/慢0)、(快0/慢4)、(快4/慢0)、(快0/慢4)。因此本轮包含策略从初始化即生效的轨迹，不能声称各节点初始历史样本相同，也不把结果当作严格匹配每节点历史后的纯选点对照。

全包构建/测试、7 项原 S1 定向测试、4 项补充边界测试与结构校验通过。32 goroutine 共 1024 次真实生命周期已排空；这不证明动态稳定性。race 因环境加载错误未成功执行。低负载过度惩罚快节点、过滤前高占用节点稀释分母、快照分母与实时分子截顶三项性能边界均已记录，未混入候选修复。

累计账本 49512/86400 秒，本任务增加 1250 秒，保护预留 14640 秒不动，可用 22248 秒。主门失败，因此未执行留出复验、完整缓存集成或更大的场景矩阵；不将未执行项目记为通过或失败。原 50%/20%/30% 目标及真实模型正式验收独立保留。

- [源码差分](../scheduler-c64-20261105/source-s1-vs-b24.patch) · [源码/二进制身份](../scheduler-c64-20261105/source-candidate.json)
- [完整指标和判门](ANALYSIS.md) · [全部原生字段](complete-metrics.html) · [切换点与代价解释](SWITCHING.md) · [切换实例及统一阈值核对](SWITCHING-DETAILS.md)
- [独立复核](independent-final-review.json) · [冻结回执](frozen-decision.json) · [边界与测试](../scheduler-c64-20261105/S1-BOUNDARIES.md)
- [首臂重验](../sc64i2/a01/revalidated-v2.json) · [末臂重验](../sc64i2/a04/revalidated-v3.json) · [下一步执行提示](NEXT-PROMPT.txt)
'''
        (HERE/'RESULT.md').write_text(text,encoding='utf-8')
        graph.bench.event(event='OFFLINE_S1_ABBA_REJECTED_CLOSED',phase=module.run.SCOPE,
            receipt=str(HERE/'frozen-decision.json'),receipt_sha256=sha(HERE/'frozen-decision.json'),
            retained_version='B24',candidate_retained=False,charged_seconds=0,charged_total_seconds=charge,
            recovered_existing_arms=[1,4],new_business_requests=0)
        ledger=BASE/'load-ledger.jsonl'
        save(HERE/'latest-ledger.json',{'at_utc':decision['at_utc'],'path':str(ledger),'sha256':sha(ledger),**decision['budget']})
        files=[path for path in HERE.rglob('*') if path.is_file() and path.name!='publication-manifest.json' and '__pycache__' not in path.parts]
        save(HERE/'publication-manifest.json',{'schema':'scheduler_s1_publication_v1',
            'files':{str(path.relative_to(HERE)):sha(path) for path in files},
            'native_inputs_are_external_and_bound_by':'SUMMARY.json and per-arm native source manifests',
            'ledger_sha256':sha(ledger),'decision_sha256':sha(HERE/'frozen-decision.json')})
        print(json.dumps({'retained':'B24','candidate_retained':False,'native_requests':6387,'charge':charge,'files':len(files)}))
    finally:
        guard.seek(0)
        msvcrt.locking(guard.fileno(),msvcrt.LK_UNLCK,1)
