# R4 Mock动态时序与可行性界（只读、非成绩）

实际Mock源码/包来源已复核：main.go SHA 249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa 与portable build-source-manifest完全一致，release-manifest绑定实际exe 9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7。这是已有构建来源核验，未新构建复现。

queue只按入场I0计算一次；decode每工作单位重读whole inflight，包含queue/prefill/完整decode，已选Sleep不会随随后I下降缩短。首8单位才有真实正文，全部N单位后usage/DONE并返回handler，随后才归还真实I。自然单user输入无可复用prefix；不能改消息或参数制造prefill收益。

更强逐请求联合必要条件：令a为client start，u8/uN为真实上游首8/末正文，f/l为客户端首末正文，则TTFT+(N−1)TPOT=l−a≥uN−a，且f≥u8。目标同时满足必须有u8−a≤T*、uN−a≤T*+(N−1)U*。buffer只能移动first-content时间与窗口，不能让后端生成提前结束。R3 T*=851.281155ms，U*=20.655141ms。

native65536线性P99允许最多656个请求超过T*；NEW32768最近秩P99允许最多327个超过U*。两个坏群可能不同，至少31785个NEW必须同时满足。不能把两个1%当同一群，也不能删除尾部、延迟DONE/EOF/清理或提前FinishWork。

对P≥120ms、无prefix的新请求，若I0≥39，固定queue至少690ms，即使后8步全8ms，首正文也至少874ms，超过R3 TTFT门851.281ms。该入场必要界允许任意后来I轨迹和诚实buffer；它不是所有I0≤38策略可持续、也不是所有合法Gateway都不可能达标的证明。

仅做三条有限离线轨迹：直连C1024、理想REPEAT全瞬时的Gateway FIFO1024、同理想命中的pulse16全排空。N统一50、queue jitter固定15ms、无连接/OS/IO开销、确定事件tie-order，全部是模型假设，不是真实PRNG或AIPerf。每条轨迹额外计算首正文等到32单位时的指标，不重新生成工作、不延迟结束。

|条件轨迹|首正文gate|TTFT P99 ms|全请求TPOT均值 ms|NEW窗口P99 ms|完整响应>120s|
|---|---:|---:|---:|---:|---:|
|FIFO_backend_limit1024+direct|8|1176.000|27.428571|27.428571|0|
|FIFO_backend_limit1024+direct|32|1944.000|11.755102|11.755102|0|
|FIFO_backend_limit1024+idealREPEAT|8|1176.000|13.714286|27.428571|0|
|FIFO_backend_limit1024+idealREPEAT|32|1944.000|5.877551|11.755102|0|
|pulse16_drain_fully+idealREPEAT|8|53155.200|6.171429|12.342857|0|
|pulse16_drain_fully+idealREPEAT|32|53500.800|2.644898|5.289796|0|

这些有限模拟只检验具体策略假设；不等于全部合法策略的数学上界，也不用于选择有利Mock输出或计入成绩。低在途/脉冲必须支付Gateway等待；首正文缓冲若只缩短交付窗口而加重TTFT，不算全部目标路径。

动态反例：同刻FIFO进入64个请求（首个N80，其余63个N20，J0，无按长度排序），正常DONE才释放。长请求首正文376.000ms、末正文1718.720ms、窗口16.996456ms，虽改善NEW窗口，但33/64首正文超过R3 TTFT门。它不是实际冻结长度分布；证明固定K表不能推出所有动态策略不可能。

联合占用必要界（参数化，R3仅示例）：至少32112 NEW的winning生成入场I0≤38，此子集并存在途永远≤38。对当前已完整验证NEW实际长度剔除最多656个最长者，有S_good≥Σ(120+8N)=16510.160s，因此业务跨度至少434.478s。若120s是真实完整请求耗时上界D，ΣTTFT≤(65536−656)T*+656D，Σ真实body窗口≤79×65536×μ*。令Γ=Σ(真实client读流结束−最后正文)，则实测完整HTTP均并发≤38×(前两上界+Γ)/S_good。

Γ未取得完整读流结束独立见证，保持null，不能用on_request_end响应头、Gateway finalize或日志秒数补齐。仅条件计算：Γ=0时上述并发上界565.217；若实际完整读流均并发为1012，则需要Γ总计至少194117.331s（均2961.995ms/请求）。1012为规划示例，非套用名义1024或声称已验证当前完整读流并发。D=120s还缺OS超时/排空超限δ，未来候选N会变、同轮D指标也会变，须重算，故不是全策略不可能结论。

已有004 Mock stderr保留request_id、相对queue/prefill/first-content/generation-done、decode墙钟与输出单位。缺绝对receipt、I0、逐step I和handler-return release；秒级日志前缀来自异步consumer且4096满会丢，不能反推真实backend arrival或release。只读每臂前两条prime证明字段存在，不宣称计分覆盖。

最少补观测先复用Gateway dispatch/首末正文/reader-close与既有Mock相对阶段。要识别动态gate，真正缺的是同request ID的backend admitted receipt与真实release单调时戳、I0/whole-I转移与覆盖/丢弃计数。Gateway实际派发率可独立报告，不能冒称后端接收率。尚无值得native扫参或完整配对的策略正证据；先独立复核本模型和局部条件，保留未测/条件边界。源码、协议、Mock、预算与正式三次复验未改。
