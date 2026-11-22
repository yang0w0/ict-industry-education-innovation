RouteCache C32 共享模型槽扩容候选

本候选仅准备配置与复测入口，未连接服务器、未启动服务或发压。

冻结参数
- ROUTECACHE_MODEL_SLOTS 默认16；控制组设为4。它映射到 cache.l3.max_concurrent_queries。
- 仅接受ASCII十进制整数1..64；上限与本轮完整查询票据64对应。非法值在创建结果目录、导入服务器压测模块或启动任何服务前失败。
- complete_lookup_max_workflows=64；vector_store.search_concurrency=32。
- embedding/reranker.max_concurrent_requests=0/0。该对照不混入上轮未胜出的1/1服务限制；非0/0环境值直接失败。
- GOMAXPROCS 保持原4，仅用于网关进程；本轮单独比较共享模型槽，不把网关CPU上限同时改变。
- 模型、score.threshold/margin、候选数、业务超时、故障/取消语义均继承现有原配置。CPU embedding/reranker服务线程由独立部署配置控制，单变量对照中两组必须一致。
- 仅C32，D/G各60秒；短smoke仍为C2、每臂3秒。完整输入、原始失败、排空与质量门禁保留。

入口
在两个全新、独立目录分别准备完整交付依赖和本次开机验证的inputs/、engines.json、setup-status.json、plan-validation.json。串行运行，不能并行发压。
控制组：
  ROUTECACHE_MODEL_SLOTS=4 ROUTECACHE_SERVICE_LIMITS=0,0 python3 campaign.py smoke
  ROUTECACHE_MODEL_SLOTS=4 ROUTECACHE_SERVICE_LIMITS=0,0 python3 campaign.py
候选组（另一个新目录）：
  ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_SERVICE_LIMITS=0,0 python3 campaign.py smoke
  ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_SERVICE_LIMITS=0,0 python3 campaign.py

RUN_ID包含共享槽数，生成配置、plan和逐窗manifest均登记resource_profile。现有二进制与源码摘要绑定没有更改。
配置文件仍由原配置深拷贝后生成，不覆盖原配置。每个窗口目录禁止覆盖；重跑使用全新目录。
整批预热只要有一个错误种子、截断或无效JSON就保存失败证据并停止；不会跳过质量门禁或丢弃错误样本。

仓库 config/config.l3-c32-resource.example.yaml 是使用既有字段的独立Mock示例，可由网关 -check-config 校验；它不替代真实Qwen模型配置。真实复测使用campaign.py对原运行配置的有限覆盖。

本地验证
python -B -m unittest test_resource_campaign test_seed_quality test_campaign_quality：10项通过。
现有V3 Windows候选加载新YAML并执行-check-config：exit 0。
这不是服务器性能结果，不证明16槽优于4槽；实际需要逐请求TTFT/TPOT、总吞吐、错误率、依赖排队与CPU资源对照。
