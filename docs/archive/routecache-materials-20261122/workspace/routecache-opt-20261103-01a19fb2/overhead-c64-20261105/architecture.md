# C64 实际架构与有界实验

源：既有 B24 集成检出，candidate-v24.json，二进制 SHA256 8aa1304ec46cfbe4899cd64700594838aa84dc7d41f3b8d42600e009db1a4001。主开发目录保持原状。

调用：HTTP/鉴权/限流 → body/JSON/模型校验 → 参数与 messages 规范化/安全缓存键 → L1/内存 L2 → SingleFlight → L3 本地规划/工作流准入 → embedding/Qdrant/rerank → 派发协调/路由/租约 → HTTP 上游 → SSE 读取/可见内容检查/下游写出 → 精确写回/语义 profile 入队 → 指标与日志 → Close/取消/释放。

|模块|实际开关|依赖|已有观测|待验证问题|
|---|---|---|---|---|
|接入/鉴权/限流|鉴权开启；rate_limit.enabled=true，默认 QPS 不限|租户映射、请求 context|gateway_auth、status|首正文前成本；不可移除鉴权与取消|
|解析/规范化/键|启用；messages 复用已解析 RawMessage|M8 参数/字节契约|gateway_parse、cache_exact|ExtractParams 仍需解析；memo 全局锁是否有可测成本尚未知|
|L1/L2|开启；L1 admission；L2=memory|租户/模型/版本/参数完整键|cache_status/cache_level、缓存统计|有限唯一输入下覆盖可能很低，须实测；无 Redis RPC|
|SingleFlight|开启；完整键|安全可缓存性、生产者/订阅者取消|MERGED、join 日志|是否有相同键并发；不可从代码存在推断收益|
|L3 本地规划|开启；enforce；acquire_timeout=2ms；workflow=4|本地索引/安全 fact gate|semantic_observation、semantic_reason、Stage1 决策|本地工作与工作流排队需分别看；新增输入可能直接 MISS|
|embedding/向量/rerank|CPU embedding/reranker + Qdrant；search=32|本地模型/新 collection|语义阶段 trace、RPC/pool 观测、依赖 CPU/RSS|仅实际走远程路径者纳入成本；缺测未知|
|lookup/回源协调|execution_core=staged，overlap_upstream=false|实际 Stage1 事件、lookup 完成、context|request_execution、semantic_observation、adapter invoke|候选分支等 lookup；definite_miss/escalate 可重叠；收尾等待/取消是否产生无效工作|
|路由/前缀|weighted_cost，单 Mock；prefix=false；queue=true|注册/健康/EWMA/租约|queue_wait/dispatch、route_explain|单节点下路由选择收益有限；前缀未执行，不虚构消融|
|上游连接/请求|现有 Adapter/复用连接；原超时不变|HTTP transport/context|conn_wait、wrote_request、upstream_headers|连接等待、后端等待与上游实际工作不可混同|
|SSE 读取/转发|原实现，不改分块/输出|读者/写者/visibility、取消|first_token/decode、upstream_first_visible/downstream_flush|decode 包含上游等待；Flush 返回不等同客户端收到；逐请求 TPOT 用首末正文/工作单位|
|写回/学习|精确写回；语义有界后台队列|安全门、profile writer|profile_enqueue、handler_finalize、cache stats|非流式代码有同步 Store；本次 SSE 是否阻塞仅以实际流式路径/计时判断|
|日志/指标|access_log/info、metrics/accept_timing/latency_phases 开启|有界环/日志 writer|原 JSON、Prometheus、进程资源|本轮所有臂同采样；观测自身成本尚未知|
|收尾/释放|Close/FinishWork/OnRequestEnd、执行核 close|请求取消/producer/租约|response_terminal/handler_finalize、进程关闭、后端 quiescence|原生 read marker 在 HTTP context 退出前，完整资源释放耗时缺测|

串行：鉴权→解析→精确查询→启动 L3/派发协调；SSE 主读写路径按帧推进。并行：L3 lookup 与 routing/HTTP 可能重叠；profile 学习与其他请求重叠；SingleFlight 有生产者/订阅者。semantic 全跨度、conn_wait、upstream_headers、backend_queue、prefill 有嵌套/重叠，不相加。

分类：本轮检查尚未复现新的正确性缺陷。重复参数解析、memo 锁、协调等待与收尾为有代码依据的性能疑点；无效 RPC、连接不复用、锁竞争和取消后浪费是否存在仍须本轮逐请求/后端记录证明。复杂度本身不是瓶颈证据。

## 预注册矩阵

12 臂顺序：D/F/F/D；F/min/min/F；F/legacy/legacy/F。每组 AB/BA，全部保留；只在资源或完整性失败时停止，不因性能差挑轮次或补发。

F=当前 B24 staged 全网关。legacy 仅将 cache.l3.execution_core 从 staged 改成 legacy。min 仅使用 cache.enabled=false（使依赖缓存组件整体不装配）；保留鉴权/协议/限流/路由/超时/取消/资源释放/相同日志指标，前缀本来关闭。min 是缓存依赖组边界，不称单组件成本。

全部使用原生 AIPerf C64/w8/RP4/60s，原有限6000序列与种子、max_tokens512、无循环/截齐/补样；新进程/collection、同4请求 prime，禁用缓存时 profile 收敛不适用并明确记录；所有依赖仍启动保持拓扑资源一致。Mock 二进制/曲线/参数/SSE 完全不改。后续只按实测排序提出一项修改，须定向正确性与同条件复验；收益落于 AB/BA 波动写不确定。

预算：原已计费41262/86400秒；新增最多12×250=3000秒，预计44262秒；保护14640秒；扣除预留后27498秒。现存约23.21GiB；采用逐臂450MiB活动预测 + 后续每臂28MiB关闭存储上限 + 16MiB报告预留。仅新建实验自己的、关闭证明齐全的 Qdrant 状态可经独占读/sha256/gzip roundtrip/恢复映射后归档；不碰历史证据。每臂重做全库存和RAM门，16GiB稳定30秒、原生启动12GiB、运行7.5GiB，MC及其他应用不干预。

扩展矩阵暂不发压：精确缓存/合并只能按可用安全依赖组；L3关闭为检索与学习依赖组；Stage1开关需核验现有契约；日志/指标保留共同逐请求证据后才可独立比较；SSE读取/写回/取消不能为消融而破坏协议。扩展需新的有界成本预注册，不自动执行无效模块。
