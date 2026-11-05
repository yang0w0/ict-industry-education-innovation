# -*- coding: utf-8 -*-
"""语义缓存验收数据集 · 内容源 B：否定 / 版本 / 型号 / 层级。

布局与写作约束见 `dataset_source_a.py` 的文件头。本文件只放内容，不含逻辑。
"""

GROUPS = []

GROUPS.append(("negation", [
    (
        "neg-batch-export",
        "supports_batch_export",
        {"supports_batch_export": "true"},
        "该系统支持批量导出，对吗？",
        [
            "能不能一次性把多条记录导出去？",
            "批量导出这个功能是有的吧？",
        ],
        [
            ("not", "negation", "该系统不支持批量导出，对吗？",
             {"supports_batch_export": "false"}),
            ("single-only", "negation", "该系统只支持单条导出，不支持批量导出，对吗？",
             {"supports_batch_export": "false", "supports_single_export": "true"}),
        ],
    ),
    (
        "neg-cache-stale",
        "hit_returns_stale",
        {"hit_returns_stale": "true"},
        "缓存命中会返回旧数据，对吗？",
        [
            "命中缓存时拿到的是过期内容吗？",
            "缓存命中的结果有可能是过期的吗？",
        ],
        [
            ("not", "negation", "缓存命中不会返回旧数据，对吗？",
             {"hit_returns_stale": "false"}),
            ("l1-only", "negation", "只有 L1 命中会返回旧数据，对吗？",
             {"hit_returns_stale": "false", "layer": "L1"}),
        ],
    ),
    (
        "neg-retry-idempotent-only",
        "retry_only_idempotent",
        {"retry_only_idempotent": "true"},
        "重试只对幂等请求生效，对吗？",
        [
            "是不是只有幂等请求才会被重发？",
            "只有幂等请求才允许重试，对吗？",
        ],
        [
            ("not", "negation", "重试不只对幂等请求生效，对吗？",
             {"retry_only_idempotent": "false"}),
            ("not-any", "negation", "重试对幂等请求不生效，对吗？",
             {"retry_only_idempotent": "false"}),
        ],
    ),
    (
        "neg-stream-fully-cached",
        "stream_full_cache",
        {"stream_full_cache": "true"},
        "流式响应会被完整缓存下来，对吗？",
        [
            "SSE 的完整内容也会进缓存吗？",
            "流式结果同样会被完整缓存吗？",
        ],
        [
            ("not", "negation", "流式响应不会被完整缓存下来，对吗？",
             {"stream_full_cache": "false"}),
            ("first-chunk-only", "negation", "流式响应只会缓存首块内容，对吗？",
             {"stream_full_cache": "false", "cache_scope": "first_chunk"}),
        ],
    ),
    (
        "neg-l3-write-on-miss",
        "l3_write_on_miss",
        {"l3_write_on_miss": "true"},
        "未命中的请求会被写进知识库，对吗？",
        [
            "miss 的查询会加入知识库吗？",
            "没有命中时也会把这次请求存起来吗？",
        ],
        [
            ("not", "negation", "未命中的请求不会被写进知识库，对吗？",
             {"l3_write_on_miss": "false"}),
            ("hit-only", "negation", "只有命中的请求才会被写进知识库，对吗？",
             {"l3_write_on_miss": "false", "l3_write_on_hit": "true"}),
        ],
    ),
    (
        "neg-fallback-round-robin",
        "allow_fallback_rr",
        {"allow_fallback_rr": "true"},
        "所有实例都不可用时允许降级到轮询，对吗？",
        [
            "没有可用实例时会不会退化成简单轮询？",
            "降级机制允许回落到轮询吗？",
        ],
        [
            ("not", "negation", "所有实例都不可用时不允许降级到轮询，对吗？",
             {"allow_fallback_rr": "false"}),
            ("once", "negation", "只允许降级到轮询一次，对吗？",
             {"allow_fallback_rr": "true", "fallback_max_times": "1"}),
        ],
    ),
    (
        "neg-sensitive-cacheable",
        "sensitive_cacheable",
        {"sensitive_cacheable": "false"},
        "敏感内容不可以被缓存，对吗？",
        [
            "命中敏感规则的请求会被排除在缓存之外吗？",
            "涉敏的内容不会进缓存吧？",
        ],
        [
            ("not", "negation", "敏感内容可以被缓存，对吗？",
             {"sensitive_cacheable": "true"}),
            ("l2-only", "negation", "敏感内容只需跳过 L1、仍可以写入 L2，对吗？",
             {"sensitive_cacheable": "true", "skip_layer": "L1"}),
        ],
    ),
    (
        "neg-halfopen-limited-traffic",
        "halfopen_allows_all",
        {"halfopen_allows_all": "false"},
        "半开状态下只放行少量探测流量，对吗？",
        [
            "熔断半开时会限制试探请求的数量吗？",
            "半开阶段不会把流量全放过吧？",
        ],
        [
            ("all", "negation", "半开状态下会放行全部流量，对吗？",
             {"halfopen_allows_all": "true"}),
            ("none", "negation", "半开状态下不放行任何流量，对吗？",
             {"halfopen_allows_all": "false", "halfopen_allows_probe": "false"}),
        ],
    ),
    (
        "neg-shadow-affects-user",
        "shadow_affects_user",
        {"shadow_affects_user": "false"},
        "shadow 模式不会改变返回给用户的结果，对吗？",
        [
            "影子模式只记录、不影响真实响应吗？",
            "在 shadow 下用户拿到的还是原来的答案吧？",
        ],
        [
            ("affects", "negation", "shadow 模式会改变返回给用户的结果，对吗？",
             {"shadow_affects_user": "true"}),
            ("replay", "negation", "shadow 模式下命中会直接回放给用户，对吗？",
             {"shadow_affects_user": "true", "shadow_replay": "true"}),
        ],
    ),
]))

GROUPS.append(("version", [
    (
        "ver-param-default-on",
        "version",
        {"version": "v2"},
        "这个参数在 v2 中默认开启，对吗？",
        [
            "v2 里它是默认打开的吗？",
            "从第 2 版开始这个开关默认就是开的吗？",
        ],
        [
            ("v3", "version", "这个参数在 v3 中默认开启，对吗？",
             {"version": "v3"}),
            ("v1", "version", "这个参数在 v1 中默认开启，对吗？",
             {"version": "v1"}),
        ],
    ),
    (
        "ver-api-deprecated",
        "version",
        {"version": "v1"},
        "v1 接口已经废弃了，对吗？",
        [
            "旧版 v1 的 API 是不是不再维护了？",
            "v1 那一套接口已经停止支持了吗？",
        ],
        [
            ("v2", "version", "v2 接口已经废弃了，对吗？",
             {"version": "v2"}),
            ("v3", "version", "v3 接口已经废弃了，对吗？",
             {"version": "v3"}),
        ],
    ),
    (
        "ver-field-renamed",
        "version",
        {"version": "v3"},
        "这个字段在 v3 中被改名了，对吗？",
        [
            "v3 里这个字段换名字了吗？",
            "从 v3 开始字段名就不一样了吗？",
        ],
        [
            ("v4", "version", "这个字段在 v4 中被改名了，对吗？",
             {"version": "v4"}),
            ("v2", "version", "这个字段在 v2 中被改名了，对吗？",
             {"version": "v2"}),
        ],
    ),
    (
        "ver-bugfix",
        "version",
        {"version": "2.1.4"},
        "这个缺陷在 2.1.4 修复了，对吗？",
        [
            "该问题是 2.1.4 版本修掉的吗？",
            "2.1.4 里面已经包含这个修复了吗？",
        ],
        [
            ("v215", "version", "这个缺陷在 2.1.5 修复了，对吗？",
             {"version": "2.1.5"}),
            ("v213", "version", "这个缺陷在 2.1.3 修复了，对吗？",
             {"version": "2.1.3"}),
        ],
    ),
    (
        "ver-config-schema",
        "version",
        {"version": "v2"},
        "当前配置 schema 是 v2，对吗？",
        [
            "配置文件用的是 v2 schema 吗？",
            "现在加载的是第二版配置结构吗？",
        ],
        [
            ("v3", "version", "当前配置 schema 是 v3，对吗？",
             {"version": "v3"}),
            ("v1", "version", "当前配置 schema 是 v1，对吗？",
             {"version": "v1"}),
        ],
    ),
    (
        "ver-protocol-sse",
        "version",
        {"version": "v2"},
        "流式协议在 v2 中支持 SSE，对吗？",
        [
            "v2 的协议支持 SSE 吗？",
            "SSE 是从 v2 才开始支持的吗？",
        ],
        [
            ("v3", "version", "流式协议在 v3 中支持 SSE，对吗？",
             {"version": "v3"}),
            ("v1", "version", "流式协议在 v1 中支持 SSE，对吗？",
             {"version": "v1"}),
        ],
    ),
    (
        "ver-sdk-min",
        "version",
        {"version": "1.8.0"},
        "SDK 的最低要求是 1.8.0，对吗？",
        [
            "客户端 SDK 至少要用 1.8.0 吗？",
            "低于 1.8.0 的 SDK 就不受支持了吗？",
        ],
        [
            ("v190", "version", "SDK 的最低要求是 1.9.0，对吗？",
             {"version": "1.9.0"}),
            ("v170", "version", "SDK 的最低要求是 1.7.0，对吗？",
             {"version": "1.7.0"}),
        ],
    ),
    (
        "ver-go-toolchain",
        "version",
        {"version": "1.27"},
        "这个模块要求 Go 1.27 及以上，对吗？",
        [
            "最低支持的 Go 版本是 1.27 吗？",
            "得用 Go 1.27 才能编译这个模块吗？",
        ],
        [
            ("v126", "version", "这个模块要求 Go 1.26 及以上，对吗？",
             {"version": "1.26"}),
            ("v128", "version", "这个模块要求 Go 1.28 及以上，对吗？",
             {"version": "1.28"}),
        ],
    ),
    (
        "ver-vector-api",
        "version",
        {"version": "v1"},
        "这个集合使用的是 Qdrant v1 接口，对吗？",
        [
            "向量库走的是 v1 版 API 吗？",
            "访问向量库用的是第一版接口吗？",
        ],
        [
            ("v2", "version", "这个集合使用的是 Qdrant v2 接口，对吗？",
             {"version": "v2"}),
            ("v3", "version", "这个集合使用的是 Qdrant v3 接口，对吗？",
             {"version": "v3"}),
        ],
    ),
]))

GROUPS.append(("model", [
    (
        "mdl-gpu",
        "gpu",
        {"gpu": "A100"},
        "这个实例用的是 A100 显卡，对吗？",
        [
            "该节点的 GPU 是 A100 吗？",
            "实例上挂的卡是 A100 吗？",
        ],
        [
            ("h100", "model", "这个实例用的是 H100 显卡，对吗？",
             {"gpu": "H100"}),
            ("a800", "model", "这个实例用的是 A800 显卡，对吗？",
             {"gpu": "A800"}),
        ],
    ),
    (
        "mdl-serving",
        "serving_model",
        {"serving_model": "qwen2.5-14b-instruct"},
        "默认对外模型名是 qwen2.5-14b-instruct，对吗？",
        [
            "网关默认路由到 qwen2.5-14b-instruct 吗？",
            "不带 model 字段时会用 qwen2.5-14b-instruct 吗？",
        ],
        [
            ("qwen7b", "model", "默认对外模型名是 qwen2.5-7b-instruct，对吗？",
             {"serving_model": "qwen2.5-7b-instruct"}),
            ("qwen32b", "model", "默认对外模型名是 qwen2.5-32b-instruct，对吗？",
             {"serving_model": "qwen2.5-32b-instruct"}),
        ],
    ),
    (
        "mdl-reranker",
        "reranker_model",
        {"reranker_model": "bge-reranker-base"},
        "重排用的是 bge-reranker-base，对吗？",
        [
            "精排阶段加载的是 bge-reranker-base 吗？",
            "rerank 模型是 bge-reranker-base 吗？",
        ],
        [
            ("large", "model", "重排用的是 bge-reranker-large，对吗？",
             {"reranker_model": "bge-reranker-large"}),
            ("v2m3", "model", "重排用的是 bge-reranker-v2-m3，对吗？",
             {"reranker_model": "bge-reranker-v2-m3"}),
        ],
    ),
    (
        "mdl-embedding",
        "embedding_model",
        {"embedding_model": "bge-small-zh-v1.5"},
        "向量化用的是 bge-small-zh-v1.5，对吗？",
        [
            "Embedding 模型是 bge-small-zh-v1.5 吗？",
            "把问题转成向量的是 bge-small-zh-v1.5 吗？",
        ],
        [
            ("base", "model", "向量化用的是 bge-base-zh-v1.5，对吗？",
             {"embedding_model": "bge-base-zh-v1.5"}),
            ("large", "model", "向量化用的是 bge-large-zh-v1.5，对吗？",
             {"embedding_model": "bge-large-zh-v1.5"}),
        ],
    ),
    (
        "mdl-instance-spec",
        "instance_spec",
        {"instance_spec": "8 核 16G"},
        "实例规格是 8 核 16G，对吗？",
        [
            "每台机器配的是 8 核 16G 吗？",
            "节点规格写的是 8 核 16G 吗？",
        ],
        [
            ("16c32g", "model", "实例规格是 16 核 32G，对吗？",
             {"instance_spec": "16 核 32G"}),
            ("4c8g", "model", "实例规格是 4 核 8G，对吗？",
             {"instance_spec": "4 核 8G"}),
        ],
    ),
    (
        "mdl-disk",
        "disk_type",
        {"disk_type": "NVMe"},
        "实例用的是 NVMe 固态盘，对吗？",
        [
            "本地盘是 NVMe 固态吗？",
            "存储介质是 NVMe 吗？",
        ],
        [
            ("sata", "model", "实例用的是 SATA 固态盘，对吗？",
             {"disk_type": "SATA"}),
            ("hdd", "model", "实例用的是机械硬盘，对吗？",
             {"disk_type": "HDD"}),
        ],
    ),
    (
        "mdl-cpu-arch",
        "cpu_arch",
        {"cpu_arch": "x86_64"},
        "部署环境是 x86_64 架构，对吗？",
        [
            "跑在 x86_64 上吗？",
            "目标平台是 x86_64 吗？",
        ],
        [
            ("arm64", "model", "部署环境是 arm64 架构，对吗？",
             {"cpu_arch": "arm64"}),
            ("riscv64", "model", "部署环境是 riscv64 架构，对吗？",
             {"cpu_arch": "riscv64"}),
        ],
    ),
    (
        "mdl-nic-speed",
        "nic_speed",
        {"nic_speed": "10Gbps"},
        "网卡是 10Gbps 的，对吗？",
        [
            "机器上配的是万兆网卡吗？",
            "网络带宽是 10Gbps 吗？",
        ],
        [
            ("25gbps", "model", "网卡是 25Gbps 的，对吗？",
             {"nic_speed": "25Gbps"}),
            ("1gbps", "model", "网卡是 1Gbps 的，对吗？",
             {"nic_speed": "1Gbps"}),
        ],
    ),
    (
        "mdl-quant",
        "quant",
        {"quant": "f16"},
        "模型量化格式是 f16，对吗？",
        [
            "GGUF 用的是 f16 量化吗？",
            "权重以 f16 精度存放吗？",
        ],
        [
            ("q4km", "model", "模型量化格式是 q4_k_m，对吗？",
             {"quant": "q4_k_m"}),
            ("q80", "model", "模型量化格式是 q8_0，对吗？",
             {"quant": "q8_0"}),
        ],
    ),
]))

GROUPS.append(("tier", [
    (
        "tier-support",
        "support_tier",
        {"support_tier": "金牌"},
        "这个租户享受金牌支持，对吗？",
        [
            "该客户的售后等级是金牌吗？",
            "它是金牌支持级别的租户吗？",
        ],
        [
            ("silver", "tier", "这个租户享受银牌支持，对吗？",
             {"support_tier": "银牌"}),
            ("bronze", "tier", "这个租户享受铜牌支持，对吗？",
             {"support_tier": "铜牌"}),
        ],
    ),
    (
        "tier-priority",
        "priority",
        {"priority": "P0"},
        "这个故障的优先级是 P0，对吗？",
        [
            "该工单定级为 P0 吗？",
            "它是最高优先级的 P0 事件吗？",
        ],
        [
            ("p1", "tier", "这个故障的优先级是 P1，对吗？",
             {"priority": "P1"}),
            ("p2", "tier", "这个故障的优先级是 P2，对吗？",
             {"priority": "P2"}),
        ],
    ),
    (
        "tier-storage",
        "storage_tier",
        {"storage_tier": "热存储"},
        "这些数据放在热存储里，对吗？",
        [
            "数据落在热层吗？",
            "这批数据用的是热存储吗？",
        ],
        [
            ("cold", "tier", "这些数据放在冷存储里，对吗？",
             {"storage_tier": "冷存储"}),
            ("archive", "tier", "这些数据放在归档存储里，对吗？",
             {"storage_tier": "归档存储"}),
        ],
    ),
    (
        "tier-log-level",
        "log_level",
        {"log_level": "info"},
        "生产环境的日志级别是 info，对吗？",
        [
            "线上日志开到 info 吗？",
            "日志等级设成 info 了吗？",
        ],
        [
            ("debug", "tier", "生产环境的日志级别是 debug，对吗？",
             {"log_level": "debug"}),
            ("warn", "tier", "生产环境的日志级别是 warn，对吗？",
             {"log_level": "warn"}),
        ],
    ),
    (
        "tier-plan",
        "plan",
        {"plan": "企业版"},
        "这个租户用的是企业版套餐，对吗？",
        [
            "该账号订阅的是企业版吗？",
            "它买的是企业版吗？",
        ],
        [
            ("pro", "tier", "这个租户用的是专业版套餐，对吗？",
             {"plan": "专业版"}),
            ("basic", "tier", "这个租户用的是基础版套餐，对吗？",
             {"plan": "基础版"}),
        ],
    ),
    (
        "tier-sla",
        "sla",
        {"sla": "99.99%"},
        "可用性 SLA 承诺是 99.99%，对吗？",
        [
            "承诺的可用性是 99.99% 吗？",
            "SLA 目标是 99.99% 吗？",
        ],
        [
            ("999", "tier", "可用性 SLA 承诺是 99.9%，对吗？",
             {"sla": "99.9%"}),
            ("9995", "tier", "可用性 SLA 承诺是 99.95%，对吗？",
             {"sla": "99.95%"}),
        ],
    ),
    (
        "tier-risk",
        "risk_level",
        {"risk_level": "高"},
        "这个变更的风险等级是高，对吗？",
        [
            "该变更被判定为高风险吗？",
            "风险评级写的是「高」吗？",
        ],
        [
            ("medium", "tier", "这个变更的风险等级是中，对吗？",
             {"risk_level": "中"}),
            ("low", "tier", "这个变更的风险等级是低，对吗？",
             {"risk_level": "低"}),
        ],
    ),
    (
        "tier-approval",
        "approval_level",
        {"approval_level": "二级"},
        "这个操作需要二级审批，对吗？",
        [
            "该操作要过两道审批吗？",
            "审批层级要求是二级吗？",
        ],
        [
            ("l3", "tier", "这个操作需要三级审批，对吗？",
             {"approval_level": "三级"}),
            ("l1", "tier", "这个操作需要一级审批，对吗？",
             {"approval_level": "一级"}),
        ],
    ),
    (
        "tier-env",
        "env",
        {"env": "生产"},
        "这次变更上的是生产环境，对吗？",
        [
            "改动发布到线上环境了吗？",
            "这次是发到生产吗？",
        ],
        [
            ("staging", "tier", "这次变更上的是预发环境，对吗？",
             {"env": "预发"}),
            ("test", "tier", "这次变更上的是测试环境，对吗？",
             {"env": "测试"}),
        ],
    ),
]))
