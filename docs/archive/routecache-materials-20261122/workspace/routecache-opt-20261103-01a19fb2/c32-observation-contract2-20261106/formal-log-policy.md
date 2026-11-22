# 正式四臂固定日志内容门

A/B使用同一源、阈值与原资源采样cadence。每次原own/aggregate资源采集之前与之后，只读核验自有Qdrant、gateway的stdout/stderr四份原gzip。原LogCapture、read65536、压缩、flush、stop/drain/export/exit均不改，不创建请求或服务。观察开销不扣除。

原capture没有live gzip/raw flush；少量输出可缓冲到更多输出或close。因此live状态始终live_observation_complete=False、timely_live_detection_guaranteed=False，只拒绝当时已可见完整记录中的错误，不能把pending冒充PASS。原close/capture.finish之后必须解到唯一gzip member的完整EOF/footer，UTF8与记录必须完整闭合，capture线程已结束且无error，decoded长度与SHA精确一致；在primary acceptance之前再次核验。晚到或缓冲错误使本臂失败，不启动下一臂。

错误规则在新数据前固定：ERROR/FATAL/PANIC/CRITICAL严重级别、非空JSON error/err/errors字段，以及与真实专项相同的权限、共享、storage error、os error5/32、failed to flush/write/read/save/open/create/rename/remove模式。JSON message/msg也核验；不做因果豁免、不忽略WARN中的存储失败。原gzip保留，不复制decoded日志，只在小回执记录角色、行号、错误类型及SHA。

每流compressed上限64MiB、decoded上限256MiB、单条记录或pending行上限1MiB；解压块64KiB。单臂回执上限1MiB，计入原unknown64MiB预测范围。缺文件、父链/文件身份改变、截断、reparse/type、共享/权限、解码错误、额外member/尾部、不完整终态或长度/SHA不符均FAIL。限额是停止门，不是过滤或截断额度。

同一事实也进入reporter完整性输入，裁决v2本身与七项指标阈值不改。原始错误和部分导出保留；日志门失败不能仅凭native HTTP成功改判候选保留。
