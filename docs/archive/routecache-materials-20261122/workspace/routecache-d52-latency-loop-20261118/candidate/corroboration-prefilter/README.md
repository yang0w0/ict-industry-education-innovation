# C32/C64 本地候选

构建以已测的 `b2161d2b7c437c69413eb4da6df449ba38d502662971b6c2859beedc1e5ecea8` 和其 `corroboration-query-close/.build/candidate.json` 为父本。运行 `python -B candidate/corroboration-prefilter/build.py` 可离线复建并核对 SHA、Linux ELF64 和定向 Go 测试。收据和日志保存在本目录。

只有双来源 enforce、配置的重排上限不超过 5、关闭 `suppress_ambiguous_writeback` 和 `repeat_miss` 时才启用。前者的低 margin 结果可能抑制学习，后者可能写入负缓存，因此这两类配置继续评分。双来源模式沿用既有的决策 memo 旁路和最终版本围栏，shadow 沿用原路径。未调用的重排不会记为依赖成功或失败。本次没有调整回源准入、完成写入和后台预热。

只有真实检索、原向量与插槽过滤和原 shortlist 截断全部完成后，才检查是否可能构成独立来源配对。任意可能配对都会保留全批竞争者，继续原评分、margin、答案 guard 和存储二次确认。未来的 `StoredAt` 在评分期间可能变为有效，因此保留给原路径按确认时点检查。预测出的单条仅跳过可选发起，实际返回仍决定是否重排。提前退回会撤销其推测等待者。已有共享调用的其他等待者仍可继续。

`source_no_possible_pair` 单独计数，表示实际 shortlist 未评分且缺少配对必要条件。现有确定性拒绝仍先执行。C32 的 834 次评分调用、64 个 singleton 和 482 个 low_margin 来自输入口径。这两组总计 546 只能作为针对这两组的筛查上界。评分后出现 `source_singleton` 也可能只说明当时赢家无合格支持者，无法据此推断整个评分前 shortlist。可跳过次数、节省时间和真实质量变化均未测。

定向测试经真实 Go 查找、回写和 HTTP 客户端运行，本地 fixture 提供依赖响应。`repeat_miss` 已将启用后的 map 访问统一放在 `repeatMu` 下，保持 TTL、容量、过期和写入后清理语义。集成 fixture 等待清理完成后断言负缓存命中，另有测试并发执行查询、记录和清理。当前已测配置关闭 `repeat_miss`，这项修复对该配置无运行行为变化，也不增加锁操作。

原始失败证据保留于 首次竞态日志（原始记录路径 `.build/repeat-miss-fallback-race.log`）。旧候选 `5ea57293064e` 的二进制、回执和当时的测试日志保留于 [归档](prior-5ea57293064e/receipt.json)。修复后的构建和本地测试结果见 [当前回执](receipt.json)。

没有连接 D52，没有启动网关或跑性能测试。真实 C32/C64 串行验证由主聊天决定。
