# a03 现有启用链与最窄资格

2026-11-15，A/M7，轻量只读审查。S01 独占期间不做原始日志回放/磁盘扫描，不运行 Go/HTTP，不改封存源码、a01/a02/a03 配置或主测。**a03 保持 HOLD。**

**结论：没有第二个 Enabled。** `servicecurve.go:198-209` 明确没有 Enabled，`routing.strategy=service_curve` 使 `scheduler.go:2039/2116/2193/2296` 进入投影、预算及排序，成功预留后 `2479` 复制实际派发对象的预测证据。切换策略即可取用现有能力；并不保证已有观测、可信曲线或双门达标。

**训练与取用独立。** `ObserveDecode:1310-1401` 只在 nil scheduler/空实例名时直接返回；不检查 strategy。`TPOTValid && TPOTPureMS>0` 才写该样本 TPOT，阶段有效才写纯 Prefill/queue facts，随后所有调用都会 put `{backend|output_class}` 与档位窗口。`ServiceCurveSnapshot:1413` 明确其它策略也可有窗口。M11 是否实际调用该入口仍须有同次功能证据，M4 EWMA 有值不能替代证明。

**Q02 顶层0是另一套计数。** Q02 OFF/ON 的 `after.json.gateway_debug_instances` 都只有 enabled/instances/scheduler，scheduler 也只有 decisions_total/no_candidate_total/weights；没采集带 Explain 的 service_curve.cells。ON 节点顶层 sample_count 均0，而 signals.sample_count 是10/10/6/6。按 `control.go:1983,2036` 与 `api.md:1346`，顶层是 guard 的 ControlStateView.SampleCount，**不是**曲线 `ServiceCell.Samples/TPOTSamples`。不能归因为 strategy 关闭或 minSamples 拒样，也不能反向证明窗口已有数据。

**默认和样本门。** M0 接口缺省承诺 window64、TTL60000ms、min8、baseline_warmup32；M7 常量见324-344，NewScheduler1431归一并把 knee fallback 复用既有6。MinSamples 是置信度门：有正TPOT但不足8为 low，零正TPOT为 invalid，足够为 high；并不阻止写入，low 也可参与选点（1535）。Q02 假使观测均入同档，10条可高、6条只能低，绝不能把门改成6来制造PASS。M7直接构造 Config 的 TTL=0 保留“不过期”；a03经 M0 的真实生效设置应在资格中保存，不能用裸Go零值冒充配置缺省。

**冷态与真实输入。** 无 cell 时 base 从已验证EWMA→backend→cluster回退；全无则 invalid，绝不读块口径 instant（1781-1868、2085）。纯 Prefill优先有效阶段信号；a03默认 legacy 保留无阶段时的历史回退，不等于纯阶段质量已通过。排队预测仍是 `legacy_knee_tpot`，不是 observed；输入含当前 ActiveDecode、`max(gateway pending, fresh backend queue)` 和本请求，解码 legacy 投影/完成时负载拟合保持原义。ExposureTraining=false、decode_load_mode=legacy、ttft_queue_mode=legacy；不暗开其它模式。单一负载档只能给基准，不能识别 knee；min8不等于曲线可辨识（938）。

**预算与窗口限制。** baseline 先配置→已有冻结→临时窗口；跨节点、同输出档位的TTFT和TPOT各达到32样本后，只有真实Pick的 advance=true 才冻结，Explain不冻结（1206）。没有两维基线时回退候选预测中位数；全无维度cost=1，low/invalid与来源须保留（2137）。内部ratio=.70/.80不是同期RR系统P99证明。另有静态TTL边界：read795只有dirty或ring长度变化才重算，TTL过滤在重算块内；put标dirty。读缓存后无新put跨TTL再读可继续返回旧agg，ServiceCellFor也不单独检查SignalAt（1455）。该反例尚未执行，不能称动态PASS/FAIL或C128根因；它限制a03长期新鲜度资格，不影响已封两策略。

**一项功能计划，等待S01后root另发票。** 复用Q02已有功能资格输入/日志/四节点/二进制/清理机制，只用a03已封策略配置与两个既有诊断flag ON；最多32 fixture、C≤8、输出128，不调任何算法数值。保存冷态及16/32条完成后的既有 `GET /debug/instances?explain=Qwen3.8-27B` 全响应和每条实际路由证据。按request-id核对完整成功、one origin、usage128/DONE、D/128、M11 target、对应short cell的Samples/TPOTSamples，再查实际128请求的service_cell/fallback来源、投影、ratio成本与成功reserve。若既有日志未含实际候选scores，先由M11 owner确认记录面，不执行无法证明取用的计划。不能只看Explain：按现有接口nil body会用默认输出256/medium，与实际128/short cell不同，诊断窗口证据和实际成本证据必须分开。

这项资格只回答 wire→callback→cell→实际投影/排序是否可用，不以32条保证四节点均≥8、不补样/降低门槛、不评性能。无调用证据、覆盖不足、只有fallback或冷态时照实UNKNOWN；guard顶层0不作为失败。通过也不授a03ready，是否进入下一候选及C128同条件双门仍由root在S01之后裁定。
