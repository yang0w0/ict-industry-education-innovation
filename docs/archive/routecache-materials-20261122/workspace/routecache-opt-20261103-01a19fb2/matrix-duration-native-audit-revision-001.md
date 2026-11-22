# AIPerf 0.13 原生定时闭环核查（离线）

六档真实 CLI 解析通过；未发压、未准入。源码 SHA、行号、resolved phase 与原生组件定向验证封存在同名 JSON。v16 和二进制不变。

原生参数为 `--benchmark-duration 600 --benchmark-grace-period 120 --request-count CAP --concurrency C --workers-max min(C,16) --record-processors 4`，保留 sequential/no-fixed-schedule、原模型、streaming、请求120秒、raw导出和HTTP trace。两臂可同用原生NOTICE日志保留phase事件。

phase在workers ready后启动perf时钟。600秒停止新派发，已派发请求正常排空；grace120是phase720秒的返回截止。超期会取消并可能强制完成，窗口无效。全部截止前派发请求及其正常尾部完整纳入；120秒请求超时不是成功排空保证。

停止条件是OR。请求上限仅安全兜底，sent>=cap保守无效，即使与duration同时到达。SequentialSampler源码会无限回绕，因此输入必须不少于cap条唯一请求，逐ID核验实际无回绕。CLI只验证文件存在，本次64行文件仅用于解析，绝不能直接用来运行定时窗。

原first-start到last-start>=600秒与原生600秒停止派发相矛盾。新定时协议须明确使用native发压phase600秒，并分别列真实首末start、原生span、排空及总墙时。native benchmark_duration取首请求至末响应，可能包含drain，不能用其补足600秒。保留NOTICE phase事件及所有可得时点；没有直接sent_end时如实区分源码约束和直接观测。

安全cap暂拟6000*C：6000/24000/48000/96000/192000/384000。C1/C4/C8可只读复用现65536母池，无需复制或生成大master。后档先扩展自然改写及未见任务事实，冻结语义意图、唯一性和hash。条件粗上界约2*C*(600/.280+1)+1依赖NEW真实生成和冻结Mock最短120ms+20*8ms；它只是容量估算，不能当成绩或全策略不可行性证明。

不同count意味着两臂消费同冻结母序列的不同前缀，逐ID全集不同，必须在修订协议明示。原生截止可能留下奇数尾，完整保留。实际精确50/50若仍为硬门，奇数窗无效；不能删尾、补无分请求或重跑挑偶数。近50/50容差是否授权须root按新用户原句先冻结，此文不默许。

现observerv2每PID8192/8MiB、四PID，C1总量6000可按最坏单PID容纳；C4起不能按平均分证明容量，须新容量revision、gate和资源独审。read-marker在SSE-loop后、HTTP asyncwith退出前；Γ和占用使用同scope，完整HTTP return仍未知。peak仅验0<peak<=C，均值与持续情况照实报告。

六配对计划10920纯load、7200名义计分秒，各臂outer900+10预扣910。当前32762/86400与保护14640保持，原长稳及C32/C64各3正式独立配对预算未核定前不定稿。没有释放hold、预扣、服务或压力。
