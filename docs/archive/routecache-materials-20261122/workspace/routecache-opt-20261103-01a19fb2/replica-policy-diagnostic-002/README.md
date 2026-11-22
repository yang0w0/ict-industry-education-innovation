本目录是001采样变量遮蔽失败后的同一辅助组修复重试；001不计成绩，旧250秒费用与全部失败/partial保留，不复用或补造未知Native后代/信用计数。仅修采样局部变量名和新目录身份，512/三Mock/两策略/价值门均不变。

本目录仅预备一次512请求机制诊断；prepare不启动服务、不发压、不预扣账。

比较顺序固定weighted_cost→first_token，均为Gateway/L3，均用三个原Mock副本。每臂512条冻结母序列前缀，NEW/REPEAT各256，C64、workers8、record processors4。模型别名DeepSeek33BV3，真实生成端仍为固定Go Mock，非真实模型token。两臂各使用新七进程栈和独立缓存、相同四条prime，prime不计成绩。Go与v16字节相同；v17新构建及独审身份独立绑定。除了routing.strategy及所需新实例端口/密钥/collection，两臂配置规范化摘要必须相同。

原weighted_cost是Cost加权随机选择；first_token是历史TTFT最佳2%带中按有效I选择并带陈旧探测，并非RR或全局least-inflight。现有RR→理想LLI有限仿真只说明条件空间，实际受益人数/节省保持null。

原生AIPerf为count-only512，不加duration。安装版不允许无duration时设置benchmark-grace-period，已离线验证并保留首次错误回执；不为此添加60秒截断。单请求timeout120s、native outer240s、每臂先扣250s且不退款。预算继承37012/86400，正式保护预留14640s；双臂预测900MiB、native启动前12GiB、原7.5GiB live/全局24GiB提前停止线保持。2000s为总辅助wall预测/合作式停止门；停止后仍须完成拥有进程清理并保留全部partial。只接受独审计划及fresh准入后运行。

报告必须同时给两臂绝对值：native TTFT均值/P50/P90/P95/P99；全量512逐请求算术平均TPOT；NEW生成窗口P99（最近秩）；完整错误分类/零错误；请求有效完成吞吐、输出交付吞吐、输出长度与总量、缓存交付与实际新生成分开；真实HTTP观测并发；NEW/REPEAT/HIT/MISS/L1/L2/L3/MERGED分组。原生其余指标全部保留。

逐请求通过label ID→client UUID→响应X-Request-Id→Gateway访问行关联；每个MISS再与三个原Mock独立日志的stage按request ID和node ID并集关联。拒绝同一ID跨节点重复、遗漏b/c、生成单位与usage不一致、HIT背后未解释的额外生成。prime和未发ID按集合排除，原日志不拼成伪造onefile。每个endpoint及NEW/MISS的TTFT、queue/prefill/decode等来源可测则报告，缺项null，重叠阶段不相加，不相减总体P99。resource原mock_*仍为node-a；新增mock_nodes是原metrics-only读取分支串行调用三次，各自begin/end/SHA/缺口；全库存/RSS扫描仍一次，不造精确到达率。

TPOT必须从每个完整请求真实首末正文间隔/(输出Mock单位数−1)，再对请求平均；合法单正文回放可以为0，缺时拒绝或null，不能补0。端点/NEW/MISS TTFTP99使用逐请求native scalar的线性(n−1)×.99，与整体native导出交叉核，官方未明确聚合口径不作官方结论。有效完成吞吐预声明为native request_throughput（全512均完整成功，另列native benchmarkduration、客户端实际wall及输出单位数），不将请求数/客户端业务跨度当后端到达率。

值得下一次同条件60s比较的门全部同时满足：零请求错误、NEW误复用及L1/L2/MERGED均0、完整证据；整体、NEW和MISS各自TTFTP99均至少下降15%且至少50ms；全量TPOT均值和NEW生成窗口P99均不得恶化超过2%；有效完成吞吐至少为控制98%。失败即否定本路线，不自动扩臂、调参或扫描。此门只评价后续实验价值，不是原冻结验收门。

512条/每族256条不足持续稳态或可靠尾部置信度；保留全部启动慢请求，不重跑挑结果。本比较没有直连臂，三Mock条件不同于原单Mock矩阵，不计正式配对，不保证全部Goal。所有source、native phase原文、raw/HTTPtrace、SSE/usage、read marker、processor归属、七producer PID/ctime及launcher闭包、资源停止和失败窗口完整保留。
