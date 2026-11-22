# M5 lifecycle audit — v12
只读；未改源码、未测试、未发压。源根为当前integration checkout，HEAD 2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac；candidate-v12.json runtime SHA-256 75802cb201876914a07b3f239c532e42be1f05b338f5c873a3c5d61ecc2e5c4b。git diff HEAD -- internal/collector为空。M14拟议v13只改_test，不据此推定新runtime。

## 已核实的M5实现
M5不持有请求租约。internal/collector/collector.go:252-270启动立即采一轮、随后周期采集；:387-401每实例抓取后等待该轮完成；:474-510解析、记录有效率、UpdateMetrics写M4。adapter.go:92-103将后端running/waiting映射为Running/Waiting及同源DecodeQueue；:113-114采Mock专有num_decoding_tokens。后端running涵盖queue/prefill/decode，不等于网关Concurrency，更不等于已StartDecode的ActiveDecode。采集间隔内状态未知。

## 三类资源及交接
M11 owner已核对冻结源码，详见current-lifecycle-m11-calls.md；以下server.go为当前调用行。M3/M4/M7内部仍仅接口依据，未跨界读实现；静态顺序不等于运行时长。
1. Reserve：M7 Lease临时预占并发与预计Token。routing.md:294-310规定Commit/Cancel幂等，Commit后Cancel不重复减。
2. Register/BeginWork→Commit：:1176 guard.start→:2040 OnRequestStart；:1191 BeginWork(Decision.RequiredTokens)；:1204 lease.Commit，真实顺序Start→BeginWork→Commit。真实登记后交接、释放预留，不能当同一把锁持有到流末。routing.md:318-321示例顺序与其:324正文相反，M11符合正文。
3. FirstBody/Progress：:2734-2743完整首可见内容只StartDecode，绝无FinishWork；:2762-2765累计绝对progressChunks，:2260-2276按块数/时间间隔Advance(:2274)。剩余量是预计工作量，块数不是精确token，也不是后端真实Gauge（registry.md:92-111）。
4. 正常UpstreamDONE→ReaderCleanup：:2774先写DONE行；:2790-2791识别并MarkStreamComplete，在separator/Flush前，和backend.md:114“结束标记前”措辞有差异。:2887 CloseWithReader(reader)→:2888 releaseSchedulerSlot；DONE不是HTTP EOF/清理完成。
5. FinishWork/Release：:2297-2308 guard.doneMark→finishRequest（:1575/1584 OnRequestEnd释放Concurrency）→releaseCurrentWork(:1135-1141)→releaseWork(:1831-1844)→sched.FinishWork。后者按routing.md:238先work.Finish再唤醒；内部未实证。api.md:404-407旧NotifyCapacityRelease表述不可替代实际调用。
6. 分支差异：正常清理后pipeStream defer于:2215归还reader；异常/取消/EOF未显式CloseWithReader，先finish返回、归还reader，再outer resp.Close(:1424)。这是与backend.md:118不同的静态次序，M3内部效果未核验。发送取消:1269/1379经guard.release→:2061 OnRequestEndCanceled；流写断:2726及ctx取消:2934走finish(ttft,false)→OnRequestEnd(...false)+MarkSuccess，不能称所有取消均中立。

## 当前可测与reason
metrics.md:132、161-173提供instance_inflight、instance_tokens_inflight、instance_active_decode及有效时瞬时TPOT/压力；后端decode_queue/decoding_tokens在:144-145。这些是采样状态，不能反推每请求槽位寿命。
api.md:244-250标量观测有handler_enter、adapter_dispatch、WroteRequest first/last/count/errors、upstream_first_visible、可见Flush返回、response_terminal、handler_finalize。first_visible排除role/usage/DONE，不是原始首body；finalize包含先前drain等工作，不是handler返回/EOF。
reason须分开：routing.md:424-433的stage=filter/reserve与gate/dimension是拒绝归因；api.md:431-439的queue_capacity_admission_reason是精确准入原因，M2部分Token预算仍折叠为Concurrency。它们都不是请求结束或释放原因。当前接口未提供逐请求reserve/commit/work_finish/reader_cleanup完成时刻及释放reason，不假设已有。

## R3证据与缺口
复用bottleneck-projection-r003.md的/metrics结果，不读active raw：D82/O52样本，backend running均值1001.756/1001.635，最小127/263，全部样本≥44；支持实际高在途，不能证明间隔内始终饱和。
mean-slot-hold、实际stage-arrival、有等待者时occupancy均未测。完成数/业务秒不是backend实际到达率；cap配置/P50/命中率不能补出这些量。
现有诊断已足够支持当前高在途，无须扩M5实现/事件框架，未改资源控制策略。槽位寿命所缺仅为reserve/commit、work_finish+真实结束原因、reader_cleanup完成时刻及与等待者同刻的占用样本；本轮保持未测。若后续独立限制启动阶段，仍须持续保留真实inflight/decode记账至各自完成，不能首正文释放真实工作。
