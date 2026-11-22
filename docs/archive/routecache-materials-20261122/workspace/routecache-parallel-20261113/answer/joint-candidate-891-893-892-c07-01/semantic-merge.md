# 两个交叉文件的实际合并记录

共同基线是891，893在这两个路径与891相同。server.go逐处应用892的11段和C07的4段；不是整文件取任一侧。最终5149个LF，SHA `b8bdc21f6f3ee2acbdde779e9f69c92f0dca2d57cb50fefc2fdfa5ea6c202372`，与协调独立内存合并参考一致。api.md除变更记录同点插入外不重叠；该处C07记录在前、892记录在后，两条保留。另加一段明确联合范围/资格不转移的接口说明，属于本作者显式文档增量，无新增Go改动/产品路径。

`MERGE-OPERATIONS.json` 保留每段共同基线/侧边坐标和替换摘要，`merge-diffs` 保留联合文件相对四方的差异。server输入本来均LF；仅合并后的api.md统一为UTF-8/LF，C07原始CRLF字节另存inputs。其余898个文件逐字节取对应原输入，不进行格式化。

| 语义位置 | 合并后真实源点 | 保留及交互判断 |
|---|---|---|
| 普通源stream | server.go:2425–2463、3038–3046、3085–3089、3121–3170、3201–3206 | 非live源响应新建同reader的ordinary pump，handler只接收行/缓冲分隔/ready快照；DONE仍走原字节与终态逻辑，首可见内容/Flush判据保留。C07未改这段，也未新增reader或Do。未宣称任意巨行内存峰值有界。 |
| replay/subscriber | cache_handler.go:22起、426起；server.go:2427、2492–2498 | 缓存replay使用既有recordCacheHit/replayAsStream，live subscriber保持原完整帧路径；ordinary只包非live源stream。不把缓存交付、subscriber或单纯路由choice计成实际Do。 |
| 共享真实cleanup | ordinary_stream.go:104–119、191–203；adapter.go:70–115 | pump停读后M3用同reader清理，等待真实CleanupDone，再经过BeforePumpExit才关闭done；handler等待cleanup/pump/watcher后归还reader。Abort/Close API返回与cleanup完成分开，M3不等待pump自锁。SSE侧的StreamCleanupNotifier/Abort实现原字节保留。 |
| 终态账户 | server.go:2443–2463、3201–3206 | ordinary.close屏障先于guard.doneMark、finishRequest/OnRequestEnd及WorkTicket释放；slotReleased维持原一次收口。C07容量累计A/D不在此回减，不把资源归还当作新的D或远端完成证明。 |
| 单次实际Do | server.go:1352–1409；scalar_observation.go:85–123 | lease_transfer_enter→真实register/Commit→dispatch_registered→capacityChoice取得→prepareAttempt创建本次entry/trace；仅callAdapter内recordAttempt后进入adapter.Do。prepare/选择不是实际调用。旁路cache胜出或pre-adapter skip不提交D。 |
| retry/cancel/write callback | server.go:1383–1422；scalar_observation.go:85–123 | 每个真实重试重新构造entry/context/httptrace，单entry重复通知幂等；WroteRequest多回调只更新原attempt写出观测，不增D。保留父trace组合/原取消上下文，写错误/客户端取消仍走SSE终态屏障；未新增重派发或放宽原重试/取消预算。 |
| 标量与L3诊断 | server.go:528–540、4885–4893；M8六文件取893 | C07 phases OR capacity启用scalar，M8 Observer仍仅phases；完整L3 Diagnostic沿原test/loopback/env门。893的raw-ID摘要/真实shadow路径/候选与终因分离原字节保留，容量choice只作观察，不反馈路由/准入/打分。 |

上述是交叉增量的静态一致性判断，不是Go语法/格式、race、死锁、真实HTTP或性能通过。A为成功准入累计，D为实际方法entry累计，均不等于实时inflight/远端物理执行；noDo/多entry关联/代号/时间/溢出与有效位边界仍按C07文档。熵失败限定不因合并扩大。

P06原两overlay只绑定普通stream hook/pump/cleanup/真实退出源点，不承担capacity token/ctx/trace证明；该族由capacity fixtures负责。原P06资格与run_once硬绑定892不能转移。原作者98b将依据本新map及两个最终文件只读核兼容，E2E唯一负责人维护新控制器。

配置明确分线：DEFAULT/HANDLER及CAPACITY-FUNCTIONAL来自**891公共回归配置**，不是工程R0；queue0.10/十权重/3配置端点与冻结G0 queue0.15/六权重/8端点/显式decode_guard有实差，不能因同名weighted_cost相减性能。工程配对由原L3工程线从G0独立派生。联合功能handler固定capacityON/phasesOFF/log_decisions=true，仅L3环境开关反序变化；其capacity成本范围是legacy scalar+capacity整包，未测性能。功能capacity两臂共同phasesON且log同值，只切capacity，但仍不构成R0工程成本归因。
