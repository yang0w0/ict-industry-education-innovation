本次只读诊断协议草案；不执行服务、RPC、Go、原生负载、历史文件修改或第二项解析改动。不进行性能因果归因，不改变既有未通过的增量裁决。

输入仅限计划 bf36bf84eaea3dee5320dc1263a5ec8ccee3e67c44ee527cec1e078cb9cf3072 的 dp30v3 四臂 O/P/P/O。全量分母为 2102、2377、2222、2037，共8738；全部已发请求保留。HIT、MISS、UNKNOWN字段组、未超线样本都保留；四臂16条真实初始化单列。318/544、169/297为独立C1基线，不能加入原生分母。旧D④其余27、D⑤其余46，以及库存失败的dp30v2/O1均排除本次拟合/校准总体。

共同已发输入正序2102、反序2037，仅作相同ID/payload/text/cohort的诊断子集。正序新增257/丢失35、反序新增235/丢失81均保留；P多发275/185条另列，不截成相同完成数来重算正式窗口指标。相同输入不代表相同缓存历史、队列、guard状态或独立随机处理效应。

原生TTFT、首正文TTFT、后端queue/prefill及guard选择到首正文分开命名。需要按479ms观察时，使用原生TTFT >479 与 ≤479 两组，等于479留在未超线组，缺测另列；479只是旧绝对观察值，不替代同期保护线。不得仅拟合慢尾、把首正文分位冒充原生分位、把prefill后余段全命名为排队。

拟合/校准的时间锚必须来自每条真实 decode_guard_decision.AnchorAt。不能用benchmark开始、首个MISS、首个完成或同ID另一臂时间替代。保留原reported phase，并另用SnapshotCompletedAt核查 dgPhase：早于anchor+10000ms为fit，达到10000而早于20000ms为calibration，达到20000ms为evaluation；warmup=true单列initialization。源码未给fit设相对时间下界，微小负时间差保留并标明，不能删去。缺anchor/时间/phase为UNKNOWN。RFC3339Nano比较应保留整数ns精度，不先四舍五入毫秒改边界。

训练事件另按真实 observed_at 核查，不能只用请求决策阶段：ObserveDecodeGuard在 observed_at<fitEnd 时进入fit；校准还要求 selected_at≥fitEnd、selected_at<calEnd、observed_at<calEnd。跨界完成、无观测、过龄、重复、warmup或非法单位均单列。submitted=true仅证明调用被提交；调用返回值没有在M11字段中暴露，不得当accepted=true。缓存HIT不作有效回源训练样本；staged预选/预留/取消不当成功Do，实际HIT仍以Do=0为准。

配置固定：fit 10000ms、calibration end 20000ms、最少fit/cal样本各8、最大样本年龄60000ms、误差分位0.95、occupancy带宽4、tradeoff22.2。cell维度为实际node、prompt/output band、(projected_inflight−1)//4。源码 dgBand 找首个严格大于值的边界：prompt=[<128,128–<512,512–<2048,2048–<8192,≥8192]；output=[<128,128–<256,256–<1024,≥1024]。边界值不能向下放入前一桶。

route_policy如非原包字段则保持UNKNOWN。实际可读字段 route_strategy、route_explain、candidate_scores[].selection_strategy分别保留，禁止无说明合成同一个策略值。配置、节点argv/status、raw行号和冻结源码入口见configuration-anchors.json；节点prefill参数120/240ms、基础TPOT8/16ms不是首正文TTFT保证值。正文前工作步/SSE聚合、执行/flush/调度细分不全时保持缺测。

原生实际候选point/score/margin未公开时保持UNKNOWN，不用C1 fixture、未来答案或标签补值。不得降低threshold0.55、margin0.05、隔离/TTL规则，也不根据这些离线结果修改解析、重选窗口或重发负载。统计表必须显式给全量、有效测量数和缺测数；若分组不能覆盖原分母，先报告差额。

证据/预算基线见baseline.json与input-manifest.json。账本当前57262，保护14640、C64待用1000、未预留13498；本诊断不预留或计费。只取轻量host观察，不重新扫描全库存或给任何新负载准入。结束需复核冻结输入、账本与两生产binary SHA未变；所有结论限既有冻结Mock场景，不外推真实PPU/Qwen或补齐未测对照。
