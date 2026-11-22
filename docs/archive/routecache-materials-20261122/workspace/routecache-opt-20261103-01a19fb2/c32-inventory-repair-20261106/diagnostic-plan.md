# 一次真实 Qdrant 动态文件库存专项计划（尚未执行）

目标是验证新库存采样器面对真实 Qdrant payload_index `.sst` / `.log` 生成及消失时的行为。此项不复测旧健康验收，不运行网关、Mock、embedding、reranker 或 AIPerf，不推断 compaction 已被证明。旧失败原生组、半写导出、停止链与1300秒费用全部保留。

执行入口为本目录 `diagnostic.py`，物理所有者固定 `../ir32/d01/c032/nt/dependencies`，仍位于原库存根内；不得使用 eq32/ep32 数据。使用原Qdrant1.15.1二进制、原paths.qdrant_config、512维Cosine/单segment/WAL1MiB和原8个keyword索引，不改任何运行或集合参数。

根控制器先完成新scanner/retry的离线正负对照与实际调用绑定审查，保存带SHA的readiness、单独诊断准入及本计划。执行入口须验证这些身份、账本、完整库存口径及无运行中窗口。未通过不启动。最多一次，失败不自动重试、不加量、不扩大存储。

固定边界：1个Qdrant进程、1个集合、256个最大同时存活synthetic点、24个epoch。每epoch依次 upsert 256点、为256点设置原8个payload字段、删除ID1..128，共72次mutation，epoch按3秒间隔进行；再加1次建集合、8次建索引、1次读集合、1次读取剩余点，共83次业务HTTP，另仅1次health请求用于启动确认，共84次HTTP。禁止请求重试或重启；不创建其它集合。保留全部请求响应，HTTP证据上限48MiB，body单次上限2MiB。

独立文件观察器每25ms观察本所有者payload_index，最多8192轮、4096条变化、8MiB日志；记录实际普通文件身份、创建和消失，不人为删除Qdrant文件。文件变动也可能来自刷新/优化，不能仅凭名字证明内部compaction过程。

在epoch1三次mutation和对应capture全部写入之后，调用正式相同的新LiveInventory API连续完成两次完整原14唯一根采样（底层保留原16行含2别名），每次原3attempt/45秒/8MiB边界不变，期间更新并发进行。启动前预创建84×3个HTTP证据文件以及变化/resource/events追加日志；HTTP捕获只更新原文件内容和长度，避免本工具新建文件干扰dynamic entry_added判定。Qdrant内部文件仍真实动态。每次collect的实际时限取min(45秒,统一工作或清理剩余-2秒)，剩余不足2秒不新开collect。所有后台线程为non-daemon，清理join共享同一240秒outer；线程未退出明确FAIL并保存状态。新诊断根在原RouteCache根内，不新增库存根，不排除历史、缓存或报告。自有容量也用同scanner计量；所有源码、回执、请求、日志及数据库文件均计入。无完整采样不计算完整字节。

两次fullroots样本各自报告采样区间内真实target turnover数量和自然retry是否触发。没有自然retry不能声称真实重试覆盖；真实turnover观察、自然重试覆盖和离线合成重试验收分别披露。

时间从第一次真实激活前的统一Deadline开始，200秒工作+40秒清理，整个流程240秒；原250秒预留和激活前计费规则不变，失败费用保留。记录原bank的GROUP_RESERVED→LOAD_CHARGED_BEFORE_ACTIVATION→PHASE_CLOSED→GROUP_RESERVATION_CLOSED，不退款。当前只读账本64412，诊断激活后64662；保护14640和C64预留1000不变，诊断后未预留6098；之后若另行正式四臂全额5200计费则69862、未预留898。财务空间与正式存储GO分开。

固定自有存储上限 **256MiB**，在任何真实数据前确定，包含物理ir32和本专项全部交付物；运行中不得加量。诊断准入使用全部原库存实际存量+256MiB，原24GiB/32GiB、内存与磁盘门不变；未来完整四臂预测2924431086字节继续保留，正式组必须诊断结束后重新库存再裁决，诊断成功不授予其storage GO。

PASS要求：固定操作全完成，响应完整且无请求错误；原配置/二进制一致；两次完整原roots采样成功且无未核实错误；真实观测到至少一个payload_index `.sst`或`.log`普通文件创建及一个消失，且至少一项created_then_disappeared在一完整fullscan区间内发生；新scanner完整性、同一身份或有证据的动态消失规则通过；容量/时间/进程清理通过。没观测到真实turnover则 `INSUFFICIENT_DYNAMIC_COVERAGE`；只有全流程变化、两scan区间均无变化则 `INSUFFICIENT_SCAN_INTERVAL_DYNAMIC_COVERAGE`；即使health或读回成功也不算专项PASS。不得通过合成删除替代本项覆盖，也不因覆盖不足再次专项。

真实运行前计划、程序、依赖和readiness须由根控制器冻结；本文件与audit-stop-chain.json只准备，不扣账或启动。
