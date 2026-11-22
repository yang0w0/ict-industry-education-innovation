# 下一轮最小任务：固定 80 请求有限 Mock 探针

先读取本轮最终报告和 `next-finite-mock-protocol.json` 的实际准入结论。此文件只是下一轮任务，本轮不执行探针、不解除普通入口。

在原项目原地工作，使用新的独占产物目录；旧 ls31/lp31/li31 只读。保留既有未提交修改，不复制仓库、不 worktree、不提交推送。不改 M8 身份、精确键、评分、.55/.05、七围栏、TTL、生产默认或普通 semantic_perf 性能门禁。

1. 基于现有Diagnostic、ControlledClient和原生采集实现一个显式有界入口或独占适配器；避免调用原500/arm探针和六轮正式矩阵。严格采用`next80-config-freeze.json`及两份已通过Go -check-config的JSON模板：每臂一个现有Mock节点、memory L2、相同基配置，仅cache.enabled与cache.l3.enabled两开关一起关闭/开启，业务网关stage1=3s；如用原生空库维护私有网关则只有该零业务helper=30s。只替换已声明的独占地址/collection/env，不改其他字段；现有测试夹具入口保持关闭。先验证停止派发、有限drain、输出关闭和每条唯一终态，再冻结实际源码、gateway/model/DLL、物化配置及请求身份，并执行Go -check-config。
2. 严格复用 `next-finite-mock-inputs.json` 的问题、原标签和顺序：每臂 warmup 6、formal 32，两个阶段互不重复，A 后 C。全部 stream=true、max_tokens=64、temperature=0、最大在途1、阶段内每秒1条，保留原trace索引及实际dispatch lateness。这是新的有界工作负载，不冒充原max_tokens=512、80/s的正式矩阵；A关闭缓存，C使用既有精确缓存与语义enforce，属于整方案对照。
3. C 无条件额外仅4次同参数原生MISS建源（即使旧源未过期也不复用旧nonstreaming源），完整保存SSE、重组response、usage、实际v2 ID、全payload与真实512向量；不得重算期望原生ID。80次总账为4建源+12warmup+64formal，fixture=0，不追加重试替换失败。原始绝对TTL不延长；用这四次新采保证本轮有效期。
4. 初始语义候选只有四个真实源，与已验1024/8192存储复制collection分开；后续全部新ID和同ID更新逐项绑定已完成请求、冻结intent_id及实际opaqueID/fullbody/usage，并记录候选前缀，保守最多42 profiles。ans-*只是数据标签，不能当Mock HTTP.id，也不能默默只接受初4源而拒绝同intent正常写回。复制点不算独立语义样本。实际新采完整payload/usage/向量分布在formal前落盘冻结，并明确与本轮参考长度的变化。
5. 沿用匹配 Qdrant、512/Cosine/WAL1/target segment1/indexing_threshold10000KB、原生八 keyword、模型 CPU 各4线程及原线程配置因素。整棵新树硬1GiB/提前768MiB/收尾64MiB；每动作实测并估算，宿主空闲卷≥2GiB、可用内存≥6GiB。所有服务串行、自有 PID+创建身份登记，退出核实后仅清理已登记无链接自有目录。
6. 分开建源/warmup/formal/drain；先报成功失败、真正L3及完整来源、绝对 TTFT/首可见 TTFT/时长和资源，再报有限样本描述性分位数。缓存单事件交付间隔只算交付时间，不算解码加速。首个确定错误复用、缺来源/无效输出、未解决扫描或预算失败立即停止新增派发；有限 drain 后保留全部现场，未知终态/强杀不得判通过。

最终只给该冻结四源 Mock 的正确性、交付与资源观察。真实生成安全、真实 tokenizer、长答案、1024独立向量、8192全HNSW、断电恢复与正式P99均属于未验证范围，不临时把它们增加为这个窄探针的无关前置门槛。
