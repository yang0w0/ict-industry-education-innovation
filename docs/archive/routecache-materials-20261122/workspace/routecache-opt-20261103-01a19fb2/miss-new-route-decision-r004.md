# MISS/NEW 路线判别（只读，未实施策略）

依据当前candidate13 M8调用链、三模块接口及既有mock-curve-bound-audit.json、bottleneck-projection-r003.md、current-lifecycle-m11-calls.md、observation-lifecycle-m5-audit.md；未读M3/M4/M7实现，未新压测。历史条件投影不是全部优化不可能证明。

先分两条目标：root选定的acquireTimeout 2→8ms只能作为均值渐进诊断，不能作为NEW/TTFT全目标路径。diagnostic13真实653个rerank拒绝均REPEAT；root已核其TPOT均26.725787ms，同群全恢复且交付TPOT为0的sum/8192上界2.130364ms；全1364准入拒绝理想上界4.472513ms。这不是预期HIT或收益。NEW handler→dispatch均0.350240ms、dispatch→upstream首可见均1176.508950ms，先占用核验再比较2/8；不由2ms直接减掉后段1176ms。

NEW最有证据的机制方向是M7→M11真实启动节奏能否改变后端整请求在途，而不是改M8槽位或释放真实工作记账。R3实际NEW32768条；O全生成61498（其中28730 REPEAT MISS）。闭合Mock active采样O52次均≥44、均值1001.635，NEW queue_rule800为32741/32768；支持高负载区域，不能证明每一步连续饱和。现固定NEW时全部REPEAT置0，整体TTFTP99仍1183.504610ms、NEW窗口P99仍29.476485897ms；相应门槛851.281155/20.655141410ms。缓存门渐进改变未来到达可能使固定轨迹前提失效，但当前没有NEW负载变化证据。

冻结曲线的I含queue+prefill+decode整请求（mock-backend.md:124）。Q=min(800,30×(I0−16)+抖动)，每步d=8×min(4,1+.08×(I−6))ms；首可见等8步。现高I规则项800+120+8×32=1176ms；同prefill而真正孤立I≤6时为184ms，名义规则可减空间992ms，不是可实现的客户端收益承诺。固定N下d32→22.08（I≤28）可使名义步长减少31%；native交付TPOT还受首8步、输出长度与调度影响。

合法性：registry.md:92–109的BeginWork/StartDecode/Advance/Finish须保留至真实完成或取消；不能首正文FinishWork。routing.md:294–324的Lease在Start→BeginWork→Commit交接，不能把它伪称持有到EOF的同一资源。若引入独立“启动许可”，首正文只释放此许可，真实inflight/decode仍完整记账；须由M7原子准入/现有Queue接线，不能在M3另建第二队列绕过tryReserve（routing.md:2070–2072）。当前接口没有可直接据以断言存在的独立启动许可API，需要M7/M11 owner核实，不授权新增策略。

关键权衡：只减同时启动数不保证整请求I下降，已decode请求仍计I，I≥44时d仍32。反之，限制整生命周期至28虽可避倍率区，却把等待移到网关。极乐观示例：每个NEW均N20、Q0、d8、P120，则服务≥280ms，28个真实名额最多100 NEW/s，32768 NEW至少327.68s；实际Q/d更差。闭环C1024下即使REPEAT全瞬时命中，也会补发并积累NEW等待；不能把低单请求生成TPOT读成低端到端TTFT。这仅排除“限制28必达标”的直觉，不排除其它调度/缓存/连接机制。需要证明网关新增等待被实际后端等待/生成节省抵消，而非预设。

当前owner核实路径：M7 Pick/tryReserve→Queue.Enqueue→真实dispatch预算，M11 OnRequestStart/BeginWork/Commit→Adapter.Do→首可见→CloseWithReader→FinishWork（既有lifecycle报告的行号）。要求保持完整工作票据，分别核独立启动资源是否存在、真实permit持有时长、等待者存在时是否仍有可派发空闲容量。最少缺测是同进程真实gate/dispatch到达时刻、slot acquire→release累计hold与次数、等待者同刻used/limit/continuations、结束/清理与释放的边界。静态调用顺序或采样峰值不能替代时长。

只为2→8诊断，建议在原Observer/Stats补到此为止：workflow当次selected_limit/active_keys/memo witness；rerank gate返回瞬间used/limit/continuations（明确包含当前等待者）；实际slot分类started/finished/active及hold_ns累计，区分embedding/rerank/spec/profile与独立vector，均值只用finished hold/count。请求数、共享worker与RPC分开；Do级实际累计计数可测则加，投机/未观测共享工作不从query bool求和。512B/行长预算需重新实测，缺测null，0仅真测。不能加一般tracing。

remaining_ns和caller_ns不能精确重建真实start：caller无epoch；remaining要求知道实际deadline及该deadline的锚点。M11/调用方deadline、M8 QueryBudget、独立共享worker deadline可不同，joiner还可能看到别人的work；已知“配置1000ms”不足。只能作为有边界的剩余预算或elapsed，不补造arrival事件。

另审M8必MISS提前重排：semantic.go:1356/2059已对完整hybrid候选实现allLow或allTargetMismatch提前返回。故309 target_mismatch不能直接称新增可省RPC。一个更窄待审余量是固定shortlist(:1372–1374)后再次以原条件证明“实际完整重排批次全部不适用”；全池内唯一可适用候选可能被既有shortlist排在外。候选全量/shortlist资格未记录，已知309群可省机会仅0..309/8192=3.772%，实际worker/RPC节省也未知；不能将76 low_margin或5 low_score一并视为确定可提前拒绝。仅MISS正确性可由必要条件证明，原最终Reason/Score/Margin诊断可能改变，需明确而非假称全部等价；不删部分竞争候选、不改排序/门限。先占用核验优先，此项未实施。
