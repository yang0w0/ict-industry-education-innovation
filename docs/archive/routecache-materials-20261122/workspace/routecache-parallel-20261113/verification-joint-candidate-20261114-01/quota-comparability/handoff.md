# 联合候选配额与同负载可比性准备

本包仅离线准备。900是派单预期，最终source、完整CFG、输入/初始bank、workload与实际backend未冻结；尚不具备正式可比性或运行准入。
产品仅由90d7写；9a61独立验收、9c11资源资格各自负责。原888/891资格与旧G e657配置均不自动继承。

|维度|共同要求|角色差异/容易误判处|必需原件|
|---|---|---|---|
|source|同一最终source/源码清单与SHA，D所用Mock也绑定同一包|D不运行gateway；G运行最终gateway，差异仅已冻结角色定义|final source ZIP+逐文件manifest+gateway/Mock SHA|
|config|共同请求参数和backend设置相同；完整CFG与差异allowlist冻结|D是真双backend直连，不是cache-off B；G仅允许预注册机制差异|完整D/G配置、环境白名单、精确diff及SHA|
|input_bank|同一请求输入bank、序列映射、文件SHA和数据版本|角色专有缓存存储不等于输入bank|输入bank manifest/path/SHA/行数/行ID及payload hash契约|
|order_seed|同一sequential采样算法、seed、循环/耗尽策略、顺序映射|闭环吞吐不同可导致实际前缀不同，须按预注册分布判据核验|最终seed与顺序策略SHA、实际request ordinal链|
|load_model|并发32、600秒issue；原profile提案120秒grace/cap48000/4 workers/2 processors待最终绑定|原profile为no-fixed-schedule闭环；当前joint实际N/硬上限UNKNOWN，不从旧工程池继承|最终AIPerf解析配置及实际到达/活跃并发、issue开始结束证明|
|realized_mix|NEW/REPEAT、长度、类别/语种/轮次、输出长度的实际分布可比|完整请求数量可不同；差异容许范围或周期平衡证明必须事前冻结|事前容差/证明及每臂实际全请求类别、输入/输出units分布|
|model_backend|相同model alias及真实backend类型、节点数、二进制/权重/Mock曲线/seed|DeepSeek33BV3只是原alias；联合候选最终backend不得从旧包自动继承|backend manifest、实际解析模型/两节点实例、Mock或真实模型类型|
|output_termination|max输出、stop/EOS、流模式、temperature、tokenizer/计量units及终止策略相同|缓存一次重放可能改变帧数，不能通过缩短答案或单位差异制造TPOT收益|请求策略SHA、每请求输出units/finish_reason、答案完整性与usage/timing证据|
|initial_bank|每臂独立启动；初始bank、容量、TTL、seed admission及版本可审|D不经缓存；G的冷/暖策略、初始内容与预热副作用须预注册|G初始bank manifest/SHA和复位方式；D无缓存说明；不在线Reset伪装fresh|
|prime|原方案每臂4次初始化调用、请求ID/内容、目标、时间和副作用单列|G额外控制RPC不复制给D冒充业务；这些请求不进600秒业务分母|实际4 prime与health/readiness/control RPC清单及父scope|
|terminal_denominator|保留success/error/timeout/cancelled/not_dispatched五类全人口|停止首失败，保留失败臂；不删失败、不补臂、不换次序|native完整导出、all_rows/dispatched与五类计数核对|
|tpot_denominator|全请求等权TPOT主指标，保留真实native replay零；另报合格TPOT行数|缺失/无效TPOT或失败使主门不能通过，不补零；origin-only仅诊断|原始native逐行TPOT及units契约、单帧replay零的适用证明|
|ttft_tail|每臂全请求native TTFT linear P99，按D/G逐对比较|不混轮、不按HIT筛选；零D基准、缺行或失效指标不计算提升率|native TTFT原字段、完整人口、分位算法与逐对结果|
|errors_cancellation|同一超时120秒、取消传播与失败终止策略|失败/超时/取消/not_dispatched计数非零则完整性门不通过|真实终态、错误、取消/超时证据和对应进程清理|
|clocks|记录实际budget/startup/prime/issue/native/export/drain/cleanup/return边界|UTC用于跨进程对齐；monotonic/clock_id用于时差；前台命令wall不替全窗|同scope clock_id、绝对截止线、首次stop、实际退出/归还收据|
|shared_processes|以PID+creation identity+原scope归属共享依赖一次|不将同一Qdrant/Mock/observer uptime重复摊给每臂，signal包含于父项|进程实例/子树/端口和stdio闭合，batch父scope与引用边|
|resources|同资源资格与执行根/卷规则，稳定RAM与磁盘增长门满足|两角色固有依赖差异单列；不以历史空闲点值或容器健康代替资格|最终source/CFG/银行对应真实资源门及独占窗口证据|
|quota_authority|明确当前适用单位、完整计量边界、资金归属、可用额证明|USER_ONLY财权；旧66072/8540/9800/230与机器票不构成新可用资金|当前范围规则+实际批准/额度证明；本轮不读取live ledger|

C32按DG/GD/DG六臂各600秒；每对TTFT P99至少下降40%、全请求等权mean TPOT至少下降30%，冲刺50%/40%。三对各自通过，不能混轮/删失败/仅取HIT分母。
纯issue下界3600秒=60分钟；旧控制器1305秒/臂的生命周期参考合计7830秒=130.5分钟，仅在新控制器沿用并证明适用时成立，且不含外置provision/诊断/独立资格。它不是当前费用。
C64原D/G各60秒、历史保护账桶1030独立；条件化生命周期两臂1010秒，C32+C64共8840秒，仍不含外置工作与实际归还超限。
完整新生命周期预算、实际计费规则、已证明可用配额及差额均UNKNOWN。旧66072只作历史已接受快照，不读live ledger；旧9800/230不能升级新批准。当前无采购/扣款/转拨，也不求空白批准。
600秒闭环吞吐不同会改变实际输入前缀/NEW-REPEAT和输出units分布；同SHA/seed不等于实际负载分布已可比。请求数可不同，容差或周期平衡证明必须在开跑前冻结，当前不编造阈值。
路由b871f2f6来源仅给工程G0上下文：tagged-template逻辑2209557373B、public65536池、C32×60 OFFONONOFF均不是新formal workload；当前实际N/硬上限UNKNOWN。handler8 draft全CFG不同，不能跨减成本；引用labels路径/SHA但未打开。
TTFT采用完整native人口linear P99。TPOT另列全请求/合格行数，原生replay零保留；失败或无效/缺失TPOT不能丢行、补零或升级主门通过。Mock单位不能包装真实模型生成速度。
measurement.py仅为可执行离线量算定义，不是正式控制器或raw-native适配器；最终适配器/来源SHA和实际source/clock/closure证据仍待绑定。当前40/30达标UNKNOWN，命中率均值方程不能证明P99。
当前授权的工程准备不等待货币费率。具体八类必缺输入与负责人见REQUIRED-INPUTS.json，只经组长一次转交；资源/正式窗口/792/新Go/HTTP/扫描均未获本包授权。

离线自检：python -B test_measurement.py。未来归一化文件仅量算：python -B measurement.py --normalized-data <file.json>。不要执行旧finance或原控制器。
