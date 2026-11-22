"""Render aggregate results without simulation, raw rereads or performance claims."""
from pathlib import Path
import json

P=Path(__file__).resolve().parent
def main():
 x=json.loads((P/'replay-summary.json').read_text(encoding='utf8'))
 receipt=json.loads((P/'replay-test-receipt.json').read_text(encoding='utf8'))
 extraction=json.loads((P/'event-extraction.json').read_text(encoding='utf8'))
 A=x['frozen'];B=x['online_epochs']
 lateA=[e for e in A['Epochs'] if e['Epoch']>=3];lateB=[e for e in B['Epochs'] if e['Epoch']>=3]
 publications=sum(e['PublishedModels'] for e in B['Epochs'])
 maxcells=max(e['MaximumUsedCells'] for e in B['Epochs'])
 fixed=max(e['State'].get('online_state_fixed_bytes',0) for e in B['Epochs'])
 lines=['# 真实Go函数的历史事件回放','',
  '## 结论','',
  f'本次回放测试结果：**{"PASS" if receipt["passed"] else "FAIL"}**。frozen复现{A["HypotheticalRedirects"]}次实际历史改派、{A["BothSupported"]}次双节点supported；逐请求chosen/reason/node-supported状态差异{A["FrozenDecisionMismatches"]}。online_epochs在固定历史反馈流下接纳{B["Accepted"]}次观测、观察到{publications}次cell版本发布，最多使用{maxcells}个有界slot。',
  '',
  f'逻辑第60秒以后（epoch≥3）online接纳{sum(e["Accepted"] for e in lateB)}次，双supported{sum(e["BothSupported"] for e in lateB)}次；frozen分别{sum(e["Accepted"] for e in lateA)}次和{sum(e["BothSupported"] for e in lateA)}次。因此可直接判定“超过启动窗便永久停止接纳有效样本”的结构性限制在此真实实现/事实流下是否解除；不以改派次数本身评价性能。',
  '',
  '**没有产生新的TTFT、TPOT、RPS或因果收益结论。** online的假设选择若与历史真实执行节点不同，仍仅将历史真实节点的合法完成反馈训练到该节点，绝不虚构假设节点响应或使用未来输出长度派发。',
  '',
  '## 事件与时间可见性','',
  f'- 原始G日志提取{extraction["records"]}条guard请求（16282测量MISS＋4初始化），3746条无guard HIT只记原始分母，不伪造guard事件。decision/finish/observation合计{extraction["events"]}事件。',
  f'- 同ns跨类型组{extraction["mixed_kind_ties"]}，其中decision/observation同ns组{extraction["decision_observation_tie_groups"]}。排序为ns→decision→finish→observation→captured sequence；采用保守decision-first，不把同时刻完成当作已知过去。',
  '- decision仅输入捕获的Original、两节点raw/reserved/projected占用和请求可见长度；候选真实 `evaluateDecodeGuardAt` 计算支持和选点，真实 `finishDecodeGuardDecision` 处理实际选择上下文，真实 `observeDecodeGuardAt` 接纳/拒绝完成反馈。Python只抽取事件和生成报告，没有复制预测/训练算法。',
  '- 新online实现的锁内ModelReadAt/processingAt在旧日志中不存在；本回放明确使用captured SnapshotCompletedAt/ObservedAt作为受控逻辑时钟。实际候选运行中的锁延迟与临近边界处理时刻仍未知；frozen逐条复现同时提供原事件还原的校验。',
  '- hypothetical选择在finish之前立即累计并写差异CSV；随后ctx.Chosen按历史真实节点完成，仅作固定轨迹shadow训练。这不重建新策略本应改变的在途/缓存/反馈/请求到达轨迹。',
  '',
  '## 完整人口与总体机制','',
  '| 模式 | 测量决策 | 初始化 | submitted含初始化 | accepted | rejected | 双supported | 假设改派 | 与历史节点不同 | frozen逐决策差异 |',
  '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
 for a in (A,B):
  values=[str(a[k]) for k in ('Decisions','Warmups','Submitted','Accepted','Rejected','BothSupported','HypotheticalRedirects','ShadowDiffersFromHistorical')]
  values.append(str(a['FrozenDecisionMismatches']) if a['Mode']=='frozen' else '—（不适用）')
  lines.append('| '+a['Mode']+' | '+' | '.join(values)+' |')
 lines+=['','## 每epoch接纳、支持与发布','','每epoch20秒；−1是初始化，30是末尾完成期的部分epoch。新版本发布计数从实际slot的cell+version变化观测，不把epoch递增视作发布。expired列是历史事件时刻实际可观察到已过期模型的去重计数，未声称覆盖无流量时每个物理过期瞬间。builder样本总量峰值是所有已用cell的builder样本数之和，非单cell峰值。frozen未使用online固定slot容器，相关资源列标—；不表示legacy模型无样本，legacy模型数量见State.frozen_cells，逐node样本/支持与既有零负载诊断闭合。完整逐node原因、fit/cal门覆盖、样本最老年龄和实际cell版本在对应replay JSON。','',
 '| 模式/epoch | 决策 | submitted / accepted / rejected | 0/1/2 supported | 假设改派 | 新发布 / 观察过期 | 最大online slot | builder fit/cal样本总量峰值 |',
 '| --- | ---: | --- | --- | ---: | --- | ---: | --- |']
 for a in (A,B):
  for e in a['Epochs']:
   online=a['Mode']=='online_epochs'
   publication=f'{e["PublishedModels"]}/{e["ExpiredModelObservations"]}' if online else '—'
   slots=str(e['MaximumUsedCells']) if online else '—'
   samples=f'{e["MaximumBuilderFitSamples"]}/{e["MaximumBuilderCalibrationSamples"]}' if online else '—'
   lines.append(f'| {a["Mode"]}/{e["Epoch"]} | {e["Decisions"]} | {e["Submitted"]}/{e["Accepted"]}/{e["Rejected"]} | {e["ZeroSupported"]}/{e["OneSupported"]}/{e["BothSupported"]} | {e["HypotheticalRedirects"]} | {publication} | {slots} | {samples} |')
 lines+=['','## 容量与计算耗时边界','',
  f'- online固定状态（含64slot的两sample ring和有序残差数组）inline大小为{fixed}字节；这是 `unsafe.Sizeof(*state)` 实测结构大小，非整个Go进程RSS或完整调度对象上界。所有64slot数组一次分配，不按输入或事件数增长。本轨迹峰值使用{maxcells}slot。源实现独立资源单测负责更广的容量上界。',
  '- 每epochJSON包含EvaluationNS/ObservationNS、单次最大值和State。计时包围真实函数；它们是本机顺序离线调用的耗时，受调度/GC影响，不是服务延迟、生产锁争用或吞吐预测；ElapsedNS还包含回放排序外的聚合/输出，不能替代请求路径成本。',
  '- 输入16286条、事件48858条和最多16282行shadow差异CSV均有显式上界。输出仅epoch/node/cell aggregate，不再复制全量原始日志或每决策全部预测状态。',
  '',
  '## 已知与未知','',
  '已知：真实函数的持续训练、同epoch fit/cal版本、发布与旧active使用行为在捕获事实流上的表现；frozen兼容性；各类支持/回退和存储/计算量。',
  '',
  '未知：真实新策略反馈轨迹中的覆盖、锁争用、实际选点/缓存联动、P50受损群体是否改善以及TTFT/TPOT/RPS收益。固定历史shadow无论支持或假设改派多少，都不能填这些反事实。下一步仅供审阅的ABBA方案见PERFORMANCE-PREREGISTRATION.md，本轮NOT_RUN、零预扣，B24保持。',
  '',
  '## 复现','',
  '```powershell',
  'python prepare_events.py',
  'python run_replay.py --source <isolated-candidate-root>',
  'python render_replay.py',
  '```','',
  '测试文件位于候选 `internal/routing/online_epochs_replay_test.go`；普通单测在未设置ROUTECACHE_REPLAY_INPUT/OUTPUT时跳过此数据依赖用例。run_replay.py设置共享cache、-p2、CGO0、GOENV/GOWORK off、readonly module、GOPROXY/GOSUMDB off；没有HTTP、AIPerf、Mock或网关服务。输入SHA/源码SHA和不变校验见event-extraction.json、replay-test-receipt.json。','']
 (P/'REPLAY-RESULT.md').write_text('\n'.join(lines),encoding='utf8')
 print('REPLAY-RESULT.md rendered')

if __name__=='__main__':main()
