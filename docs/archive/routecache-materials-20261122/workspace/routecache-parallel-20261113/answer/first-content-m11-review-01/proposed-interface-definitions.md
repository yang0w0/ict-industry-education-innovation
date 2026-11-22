# 拟定M11接口定义（数据合同，非实现）

这是独立审查附件，不修改合并6481605f…、reader草案或M4实现。所有字段/状态是下一合同的拟定接口，不表示891已经采集或20用例已执行。

| 记录 | 固定/可空字段 | 不得越界的含义 |
|---|---|---|
| RequestKey | gateway_process_session、internal_request_nonce；external request_id仅关联 | 不信外部重复request id作为去重/训练唯一键 |
| AttemptKey | RequestKey、actual_do_sequence、model、selected_backend_id、dispatch_identity_generation、registry_epoch | 只有进入业务Do才创建；generation复制选点快照，epoch/唯一序号缺失为UNKNOWN，不在final读新registry补值 |
| FirstResult | AttemptKey、body_mode、source_kind、event_seq、predicate_version、firstness(known/unknown/absent)、quality(uncensored/censored/unknown)、O_elapsed_ns/P_elapsed_ns、clock_domain/origin、reason | 有firstness并不意味着可复用答案；observer只按值发布一次，不拥有仲裁/关闭/账户 |
| SelectionRecord | RequestKey、C_elapsed_ns、selected_source、reason、winning_attempt可空、producer_ref可空 | existing arbiter真实提交处；cache/Join可无origin attempt；headers选择理由不包装成正文先到 |
| SubscriberDelivery | RequestKey、source_kind、producer_ref/AttemptKey、subscriber_id、event_seq、W_ready_elapsed_ns、write_return_elapsed_ns、n/err、F_elapsed_ns、R_probe与独立clock_domain、status_committed/body_committed、server_written_complete | W只是准备写；F只是实际network Flush返回；R无probe为空；producer空Flush永无F/R；cached/live bytes不变成该subscriber的origin样本 |
| AttemptTerminal | AttemptKey、selected_source、upstream_source_complete、producer_cancel_cause、per-subscriber delivery_ref、Close实际完成、pump_join完成、lookup_join完成、reader_return/work_release、FinalResult资格及reason | 这些是独立事实和barrier；不得从Close调用/queue唤醒推断Write或远端已停；失败/未知不默认success |
| CacheMaterialDecision | 当前完整条目/原始源的M8 policy result、request/key/version binding、complete/truncated/collector_disabled | 不从FirstResult/O/P/W/F/R或HTTP200推导完整条目。完整源材料与具体客户端成功交付不同；现有live/JSON准入不被本观察接口偷改 |

时间统一同进程、同单调起点的elapsed_ns，int64为单位而非精度宣称；C与O可任意先后，fragment写出允许W<O。D/O/P同域才可比较；Unix、客户端、Mock时钟不能直接相减。body_mode=nonstream_json时O_SSE为空而非absent：已经得到完整Body不等于知道源首字节/首token时刻。tool-only可协议成功但没有可见SSE delta；不得误填正文或通用答案证明。

source_kind至少区分 origin_real、cache_complete、live_producer、live_subscriber、synthetic_terminal。回放主体可有provenance指向生产者，但不得给没有Do的follower生成新的AttemptKey。生成/重试与后端generation变更必须隔离；final之前的事实不允许决策读取为新训练样本，不用P/final时刻刷新O年龄。

新reader owner与业务owner的边界：owner持有唯一reader和owned片段；原arbiter提交C；实际sink标W/写结果/F；M11在原完成路径记录barrier及资格，M4只消费不可变记录。正常/abort都不得并发第二drain；先真实Close+reader/pump停止，再归池/释放对应上游工作。lookup join单独记录，是否在某账户释放之前需要等待由Q05明确。不能在selection锁里Close/Join/等队列/执行外部训练回调。

现行完整frame live A可签功能oracle。fragment journal B、任意巨帧透明+全链内存、N_owner、总体Write/Join上界及live训练聚合subject仍为具体待定项；已知M0/M8默认资源与network deadline另表给出，不因这些待定否定所有ordinary/live场景。所有新反馈仍默认不启用，不改R0/现有scoring。
