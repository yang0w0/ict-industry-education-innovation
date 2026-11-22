# AIPerf 0.13 原生定时闭环核查（离线，revision2）

六档真实 CLI 解析通过；未发压、未准入。源码 SHA、行号、resolved phase 与原生组件定向验证封存在同名 JSON。v16 和二进制不变。

原生参数为 `--benchmark-duration 600 --benchmark-grace-period 120 --request-count CAP --concurrency C --workers-max min(C,16) --record-processors 4`，保留 sequential/no-fixed-schedule、原模型、streaming、请求120秒、raw导出和HTTP trace。两臂可同用原生NOTICE日志保留phase事件。

phase在workers ready后启动perf时钟。600秒停止新派发，已派发请求正常排空；grace120是phase720秒的返回截止。超期会取消并可能强制完成，窗口无效。全部截止前派发请求及其正常尾部完整纳入；120秒请求超时不是成功排空保证。

停止条件是OR。请求上限仅安全兜底，sent>=cap保守无效，即使与duration同时到达。SequentialSampler源码会无限回绕，因此输入必须不少于cap条唯一请求，逐ID核验实际无回绕。CLI只验证文件存在，本次64行文件仅用于解析，绝不能直接用来运行定时窗。

原first-start到last-start>=600秒与原生600秒停止派发相矛盾。新定时协议须明确使用native发压phase600秒，并分别列真实首末start、原生span、排空及总墙时。native benchmark_duration取首请求至末响应，可能包含drain，不能用其补足600秒。保留NOTICE phase事件及所有可得时点；没有直接sent_end时如实区分源码约束和直接观测。

安全cap6000*C：6000/24000/48000/96000/192000/384000。C1先基于现65536语料构造独立矩阵manifest及固定seed无放回NEW顺序，C4/C8原容量亦足，无需巨master。后档先扩展自然改写及未见任务事实，冻结语义意图、唯一性和hash。条件粗上界约2*C*(600/.280+1)+1依赖NEW真实生成和冻结Mock最短120ms+20*8ms；它只是容量估算，不能当成绩或全策略不可行性证明。

Root已按新增用户原句决议：母序列严格成对50/50，NEW事实及顺序固定seed无放回随机；两臂共用同master/rules而不要求同ID全集。定时截断/排空的实际issued、completed各类别数及偏差全部保留披露，不补发、不删尾、不均衡挑样。不先宣称偏差最多1；先用native counter与session_num/master关联证明实际人群，无法证明的差异如实列出查因。

Native sent不是独立HTTP starts见证：CreditIssuer先increment_sent再await router.send_credit。原生completed包含非cancel错误返回并另列errors，cancel另计。有效窗必须native sent=completed=全raw行数=全scalar/trace唯一UUID数=sidecar UUID数，且cancel/errors为0，再核全部session_num与master、响应头和Gateway日志。无效窗保留全部差异，不能从成功记录反推分母。元数据credit_issued和HTTPstart时点保留符号、时钟与观测限制。

现observerv2每PID8192/8MiB、四PID，C1总量6000可按最坏单PID容纳；C4起不能按平均分证明容量，须新容量revision、gate和资源独审。read-marker在SSE-loop后、HTTP asyncwith退出前；Γ和占用使用同scope，完整HTTP return仍未知。peak仅验0<peak<=C，均值与持续情况照实报告。

六配对计划10920纯load、7200名义计分秒，各臂outer900+10预扣910。当前32762/86400与保护14640保持。矩阵初始exploratory不算正式；C32/C64各3正式对照建议成本10920，算术可容保护hold但并非准入。原资料无额外长稳具体数值，保留原连续600×3门，不增设或取消。没有释放hold、预扣、服务或压力。
