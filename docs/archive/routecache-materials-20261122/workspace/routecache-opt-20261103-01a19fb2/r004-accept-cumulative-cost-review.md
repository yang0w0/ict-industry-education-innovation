# R4 M11累计Accept成本假设核查

当前证据不支持该假设，不改生产callback，不为它安排新AIPerf或完整配对。这里核的是累计成本，不以“没有单次大stall”直接否定。

复用旧002全部1152条精确关联新连接，gap−wait逐请求合计3.7432ms、均3.249µs。按客户端TCP start的首1024条（恰为最早100ms内全体）起发跨度69.7366ms，Accept墙钟跨度1619.4771ms，application-gap合计1.5662ms。Accept wait大不能直接推断内核队列/重传，客户端start也不是实测SYN到达。

源码同步路径仅time.Now、计数/定长ring mutex、两个包装分配；ConnContext做一次ring、sync.Map.Store和context.WithValue。没有O(n)显式扫描、crypto或同步日志writer；ring排序只在debug快照，不在Accept路径。

为核量化0，外部overlay编译实际M11实现并接fake listener，无socket/HTTP服务或请求。3次200ms微基准：unwrapped fake Accept4.735–5.480ns/op；wrapped Accept74.05–81.23ns/op；wrapped+ingress、1024项map及Active/Closed完整hooks273.8–313.7ns/op。最大观测均值外推1024条约0.321ms、1152条0.361ms，仅为该fixture平均成本外推，不是生产负载下的硬上界。解释500ms/1024连接需约488.3µs/条，1s需976.6µs/条，现无这种成本的证据。

时钟校准真实发现1百万次time.Now读取每次均仅8个正增量、约0.5ms阶梯，因此不能把旧大量0值当作无工作，也不能将3.7432ms当硬物理上界。长批次微基准在该量化分辨率之外估均值，补足这一限制；未覆盖生产锁竞争、GC/Go调度或系统调用尾部。

生产源码前后SHA一致，临时Go构建目录已空。准备时误将新overlay目录建在source checkout根，Go因BASE日志路径不存在未启动；已核精确4项归属后原目录移入BASE并修映射，失败回执保留。没有clean/reset或触碰他人文件。

结论只是否有依据修改M11观测同步路径，不能宣称已定位连接尾根因。即使另有连接优化，也仍须解释NEW约1177ms上游阶段和NEW窗口门如何改善。正式完成0、账本32512/86400及保护14640保持。
