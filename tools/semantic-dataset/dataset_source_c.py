# -*- coding: utf-8 -*-
"""语义缓存验收数据集 · 内容源 C：实体 / 缓存层级 / 产品名 / 接口名。

布局与写作约束见 `dataset_source_a.py` 的文件头。本文件只放内容，不含逻辑。
"""

GROUPS = []

GROUPS.append(("entity", [
    (
        "ent-owner-team",
        "owner_team",
        {"owner_team": "调度组"},
        "这个模块由调度组负责，对吗？",
        [
            "该模块的归属团队是调度组吗？",
            "这个模块的 owner 是调度组吗？",
        ],
        [
            ("cache-team", "entity", "这个模块由缓存组负责，对吗？",
             {"owner_team": "缓存组"}),
            ("api-team", "entity", "这个模块由接入组负责，对吗？",
             {"owner_team": "接入组"}),
        ],
    ),
    (
        "ent-escalation-contact",
        "escalation_contact",
        {"escalation_contact": "张伟"},
        "升级联系人是张伟，对吗？",
        [
            "出问题该找张伟吗？",
            "该事项的升级对接人是张伟吗？",
        ],
        [
            ("li-na", "entity", "升级联系人是李娜，对吗？",
             {"escalation_contact": "李娜"}),
            ("wang-qiang", "entity", "升级联系人是王强，对吗？",
             {"escalation_contact": "王强"}),
        ],
    ),
    (
        "ent-upstream-service",
        "upstream_service",
        {"upstream_service": "vllm-server"},
        "这个网关的上游是 vllm-server，对吗？",
        [
            "背后接的推理服务是 vllm-server 吗？",
            "上游实例跑的是 vllm-server 吗？",
        ],
        [
            ("mock-backend", "entity", "这个网关的上游是 mock-backend，对吗？",
             {"upstream_service": "mock-backend"}),
            ("tgi-server", "entity", "这个网关的上游是 tgi-server，对吗？",
             {"upstream_service": "tgi-server"}),
        ],
    ),
    (
        "ent-vector-db",
        "vector_db",
        {"vector_db": "Qdrant"},
        "向量数据存在 Qdrant 里，对吗？",
        [
            "L3 的向量库用的是 Qdrant 吗？",
            "向量检索是走 Qdrant 吗？",
        ],
        [
            ("redis", "entity", "向量数据存在 Redis 里，对吗？",
             {"vector_db": "Redis"}),
            ("milvus", "entity", "向量数据存在 Milvus 里，对吗？",
             {"vector_db": "Milvus"}),
        ],
    ),
    (
        "ent-tenant",
        "tenant",
        {"tenant": "acme"},
        "这个配额属于租户 acme，对吗？",
        [
            "该额度是给 acme 这个租户的吗？",
            "acme 租户占用的就是这份配额吗？",
        ],
        [
            ("globex", "entity", "这个配额属于租户 globex，对吗？",
             {"tenant": "globex"}),
            ("initech", "entity", "这个配额属于租户 initech，对吗？",
             {"tenant": "initech"}),
        ],
    ),
    (
        "ent-region",
        "region",
        {"region": "华东"},
        "服务部署在华东区，对吗？",
        [
            "这批实例在华东地域吗？",
            "部署的地域是华东吗？",
        ],
        [
            ("north", "entity", "服务部署在华北区，对吗？",
             {"region": "华北"}),
            ("south", "entity", "服务部署在华南区，对吗？",
             {"region": "华南"}),
        ],
    ),
    (
        "ent-oncall",
        "oncall",
        {"oncall": "王强"},
        "今天的值班人是王强，对吗？",
        [
            "当前 oncall 是王强吗？",
            "今晚值班的是王强吗？",
        ],
        [
            ("chen-jing", "entity", "今天的值班人是陈静，对吗？",
             {"oncall": "陈静"}),
            ("zhao-min", "entity", "今天的值班人是赵敏，对吗？",
             {"oncall": "赵敏"}),
        ],
    ),
    (
        "ent-gpu-vendor",
        "vendor",
        {"vendor": "英伟达"},
        "显卡供应商是英伟达，对吗？",
        [
            "这批卡是英伟达的吗？",
            "GPU 是从英伟达采购的吗？",
        ],
        [
            ("huawei", "entity", "显卡供应商是华为，对吗？",
             {"vendor": "华为"}),
            ("cambricon", "entity", "显卡供应商是寒武纪，对吗？",
             {"vendor": "寒武纪"}),
        ],
    ),
    (
        "ent-approver",
        "approver",
        {"approver": "赵敏"},
        "这个发布单由赵敏审批，对吗？",
        [
            "审批人是赵敏吗？",
            "上线单的批准人是赵敏吗？",
        ],
        [
            ("zhou-tao", "entity", "这个发布单由周涛审批，对吗？",
             {"approver": "周涛"}),
            ("sun-lei", "entity", "这个发布单由孙磊审批，对吗？",
             {"approver": "孙磊"}),
        ],
    ),
]))

GROUPS.append(("cache-layer", [
    (
        "cl-l1-ttl",
        "layer",
        {"layer": "L1", "ttl": "30", "unit": "秒"},
        "L1 缓存 TTL 是 30 秒，对吗？",
        [
            "进程内那一层的存活时间是 30 秒吗？",
            "第一级缓存的 TTL 是 30 秒吗？",
        ],
        [
            ("l2", "layer", "L2 缓存 TTL 是 30 秒，对吗？",
             {"layer": "L2", "ttl": "30", "unit": "秒"}),
            ("l3", "layer", "L3 缓存 TTL 是 30 秒，对吗？",
             {"layer": "L3", "ttl": "30", "unit": "秒"}),
        ],
    ),
    (
        "cl-l2-ttl",
        "layer",
        {"layer": "L2", "ttl": "1800", "unit": "秒"},
        "L2 缓存 TTL 是 1800 秒，对吗？",
        [
            "跨副本那一层的存活时间是 1800 秒吗？",
            "第二级缓存的 TTL 是 1800 秒吗？",
        ],
        [
            ("l1", "layer", "L1 缓存 TTL 是 1800 秒，对吗？",
             {"layer": "L1", "ttl": "1800", "unit": "秒"}),
            ("l3", "layer", "L3 缓存 TTL 是 1800 秒，对吗？",
             {"layer": "L3", "ttl": "1800", "unit": "秒"}),
        ],
    ),
    (
        "cl-l1-scope",
        "layer",
        {"layer": "L1", "scope": "进程内"},
        "L1 是进程内缓存，对吗？",
        [
            "第一级缓存只在本进程里吗？",
            "L1 的作用域是单个进程吗？",
        ],
        [
            ("l2", "layer", "L2 是进程内缓存，对吗？",
             {"layer": "L2", "scope": "进程内"}),
            ("l3", "layer", "L3 是进程内缓存，对吗？",
             {"layer": "L3", "scope": "进程内"}),
        ],
    ),
    (
        "cl-l2-scope",
        "layer",
        {"layer": "L2", "scope": "跨副本共享"},
        "L2 是跨副本共享的，对吗？",
        [
            "第二级缓存能在多个副本之间共享吗？",
            "L2 是所有副本共用的吗？",
        ],
        [
            ("l1", "layer", "L1 是跨副本共享的，对吗？",
             {"layer": "L1", "scope": "跨副本共享"}),
            ("l3", "layer", "L3 是跨副本共享的，对吗？",
             {"layer": "L3", "scope": "跨副本共享"}),
        ],
    ),
    (
        "cl-l3-store",
        "layer",
        {"layer": "L3", "store": "Qdrant"},
        "L3 的向量存在 Qdrant 里，对吗？",
        [
            "第三级缓存的向量落在 Qdrant 吗？",
            "L3 是用 Qdrant 做向量存储的吗？",
        ],
        [
            ("l2", "layer", "L2 的向量存在 Qdrant 里，对吗？",
             {"layer": "L2", "store": "Qdrant"}),
            ("l1", "layer", "L1 的向量存在 Qdrant 里，对吗？",
             {"layer": "L1", "store": "Qdrant"}),
        ],
    ),
    (
        "cl-lookup-order",
        "lookup_order",
        {"lookup_order": "先 L1 再 L2"},
        "查询顺序是先 L1 再 L2，对吗？",
        [
            "是不是先看进程内、再看跨副本？",
            "查找时先查第一级再查第二级吗？",
        ],
        [
            ("l2-first", "layer", "查询顺序是先 L2 再 L1，对吗？",
             {"lookup_order": "先 L2 再 L1"}),
            ("l2-l3", "layer", "查询顺序是先 L2 再 L3，对吗？",
             {"lookup_order": "先 L2 再 L3"}),
        ],
    ),
    (
        "cl-clear-on-restart",
        "cleared_on_restart",
        {"cleared_on_restart": "L1"},
        "重启网关会清空 L1，对吗？",
        [
            "进程重启之后第一级缓存会丢吗？",
            "L1 在进程重启后就不见了吗？",
        ],
        [
            ("l2", "layer", "重启网关会清空 L2，对吗？",
             {"cleared_on_restart": "L2"}),
            ("l3", "layer", "重启网关会清空 L3，对吗？",
             {"cleared_on_restart": "L3"}),
        ],
    ),
    (
        "cl-hit-header",
        "hit_header",
        {"hit_header": "X-Cache-Layer"},
        "命中层级由 X-Cache-Layer 响应头标识，对吗？",
        [
            "哪一层命中的是通过 X-Cache-Layer 看的吗？",
            "X-Cache-Layer 这个头用来标记命中层级吗？",
        ],
        [
            ("status", "layer", "命中层级由 X-Cache-Status 响应头标识，对吗？",
             {"hit_header": "X-Cache-Status"}),
            ("hit", "layer", "命中层级由 X-Cache-Hit 响应头标识，对吗？",
             {"hit_header": "X-Cache-Hit"}),
        ],
    ),
    (
        "cl-l3-mode",
        "l3_mode",
        {"l3_mode": "shadow"},
        "L3 现在跑在 shadow 模式，对吗？",
        [
            "语义缓存当前是影子模式吗？",
            "L3 的运行模式是 shadow 吗？",
        ],
        [
            ("enforce", "layer", "L3 现在跑在 enforce 模式，对吗？",
             {"l3_mode": "enforce"}),
            ("off", "layer", "L3 现在跑在 off 模式，对吗？",
             {"l3_mode": "off"}),
        ],
    ),
]))

GROUPS.append(("product", [
    (
        "prd-gateway-name",
        "product_name",
        {"product_name": "RouteCache Gateway"},
        "产品名是 RouteCache Gateway，对吗？",
        [
            "这个网关对外叫 RouteCache Gateway 吗？",
            "展示用的产品名是 RouteCache Gateway 吗？",
        ],
        [
            ("smartroute", "product", "产品名是 SmartRoute Gateway，对吗？",
             {"product_name": "SmartRoute Gateway"}),
            ("proxy", "product", "产品名是 RouteCache Proxy，对吗？",
             {"product_name": "RouteCache Proxy"}),
        ],
    ),
    (
        "prd-metric-namespace",
        "namespace",
        {"namespace": "routecache_"},
        "Prometheus 指标前缀是 routecache_，对吗？",
        [
            "指标名都带 routecache_ 前缀吗？",
            "监控指标的命名空间是 routecache_ 吗？",
        ],
        [
            ("maas", "product", "Prometheus 指标前缀是 maas_，对吗？",
             {"namespace": "maas_"}),
            ("gateway", "product", "Prometheus 指标前缀是 gateway_，对吗？",
             {"namespace": "gateway_"}),
        ],
    ),
    (
        "prd-go-module",
        "module_path",
        {"module_path": "maas-smart-gateway"},
        "Go module 名是 maas-smart-gateway，对吗？",
        [
            "go.mod 里的模块路径是 maas-smart-gateway 吗？",
            "导入路径用的是 maas-smart-gateway 吗？",
        ],
        [
            ("maas-gateway", "product", "Go module 名是 maas-gateway，对吗？",
             {"module_path": "maas-gateway"}),
            ("smart-gateway", "product", "Go module 名是 smart-gateway，对吗？",
             {"module_path": "smart-gateway"}),
        ],
    ),
    (
        "prd-component",
        "component",
        {"component": "gateway"},
        "网关可执行组件名是 gateway，对吗？",
        [
            "编译出来的二进制叫 gateway 吗？",
            "这个组件名是 gateway 吗？",
        ],
        [
            ("routecache", "product", "网关可执行组件名是 routecache，对吗？",
             {"component": "routecache"}),
            ("maas", "product", "网关可执行组件名是 maas，对吗？",
             {"component": "maas"}),
        ],
    ),
    (
        "prd-cache-key-prefix",
        "key_prefix",
        {"key_prefix": "routecache:l2:"},
        "L2 缓存键前缀是 routecache:l2:，对吗？",
        [
            "跨副本缓存的 key 前缀是 routecache:l2: 吗？",
            "L2 的键是以 routecache:l2: 开头的吗？",
        ],
        [
            ("l1", "product", "L2 缓存键前缀是 routecache:l1:，对吗？",
             {"key_prefix": "routecache:l1:"}),
            ("maas", "product", "L2 缓存键前缀是 maas:l2:，对吗？",
             {"key_prefix": "maas:l2:"}),
        ],
    ),
    (
        "prd-qdrant-collection",
        "collection",
        {"collection": "routecache-l3-dev"},
        "Qdrant 集合名是 routecache-l3-dev，对吗？",
        [
            "开发环境的向量集合叫 routecache-l3-dev 吗？",
            "L3 用的集合是 routecache-l3-dev 吗？",
        ],
        [
            ("prod", "product", "Qdrant 集合名是 routecache-l3-prod，对吗？",
             {"collection": "routecache-l3-prod"}),
            ("test", "product", "Qdrant 集合名是 routecache-l3-test，对吗？",
             {"collection": "routecache-l3-test"}),
        ],
    ),
    (
        "prd-request-id-header",
        "request_id_header",
        {"request_id_header": "X-Request-Id"},
        "请求追踪头是 X-Request-Id，对吗？",
        [
            "用 X-Request-Id 来做请求关联吗？",
            "请求 ID 是通过 X-Request-Id 传的吗？",
        ],
        [
            ("trace", "product", "请求追踪头是 X-Trace-Id，对吗？",
             {"request_id_header": "X-Trace-Id"}),
            ("correlation", "product", "请求追踪头是 X-Correlation-Id，对吗？",
             {"request_id_header": "X-Correlation-Id"}),
        ],
    ),
    (
        "prd-env-prefix",
        "env_prefix",
        {"env_prefix": "MAAS_GATEWAY_"},
        "环境变量前缀是 MAAS_GATEWAY_，对吗？",
        [
            "配置类环境变量都以 MAAS_GATEWAY_ 开头吗？",
            "环境变量用的是 MAAS_GATEWAY_ 前缀吗？",
        ],
        [
            ("routecache", "product", "环境变量前缀是 ROUTECACHE_，对吗？",
             {"env_prefix": "ROUTECACHE_"}),
            ("gateway", "product", "环境变量前缀是 GATEWAY_，对吗？",
             {"env_prefix": "GATEWAY_"}),
        ],
    ),
    (
        "prd-dashboard",
        "dashboard",
        {"dashboard": "routecache-overview"},
        "Grafana 看板名是 routecache-overview，对吗？",
        [
            "总览看板叫 routecache-overview 吗？",
            "监控大盘的名字是 routecache-overview 吗？",
        ],
        [
            ("maas", "product", "Grafana 看板名是 maas-overview，对吗？",
             {"dashboard": "maas-overview"}),
            ("detail", "product", "Grafana 看板名是 routecache-detail，对吗？",
             {"dashboard": "routecache-detail"}),
        ],
    ),
]))

GROUPS.append(("api", [
    (
        "api-debug-cache",
        "path",
        {"path": "/debug/cache"},
        "缓存管理接口是 /debug/cache，对吗？",
        [
            "查缓存状态是走 /debug/cache 吗？",
            "缓存调试端点是 /debug/cache 吗？",
        ],
        [
            ("l3", "endpoint", "缓存管理接口是 /debug/l3，对吗？",
             {"path": "/debug/l3"}),
            ("prefix", "endpoint", "缓存管理接口是 /debug/prefix，对吗？",
             {"path": "/debug/prefix"}),
        ],
    ),
    (
        "api-admin-models",
        "path",
        {"path": "/admin/models"},
        "模型管理接口是 /admin/models，对吗？",
        [
            "运行时改模型是走 /admin/models 吗？",
            "/admin/models 是用来管理模型的吗？",
        ],
        [
            ("instances", "endpoint", "模型管理接口是 /admin/instances，对吗？",
             {"path": "/admin/instances"}),
            ("backends", "endpoint", "模型管理接口是 /admin/backends，对吗？",
             {"path": "/admin/backends"}),
        ],
    ),
    (
        "api-chat-completions",
        "path",
        {"path": "/v1/chat/completions"},
        "推理接口是 /v1/chat/completions，对吗？",
        [
            "对话补全是走 /v1/chat/completions 吗？",
            "聊天请求发到 /v1/chat/completions 吗？",
        ],
        [
            ("completions", "endpoint", "推理接口是 /v1/completions，对吗？",
             {"path": "/v1/completions"}),
            ("responses", "endpoint", "推理接口是 /v1/responses，对吗？",
             {"path": "/v1/responses"}),
        ],
    ),
    (
        "api-embeddings",
        "path",
        {"path": "/v1/embeddings"},
        "向量接口是 /v1/embeddings，对吗？",
        [
            "取向量是走 /v1/embeddings 吗？",
            "Embedding 的端点是 /v1/embeddings 吗？",
        ],
        [
            ("rerank", "endpoint", "向量接口是 /v1/rerank，对吗？",
             {"path": "/v1/rerank"}),
            ("encode", "endpoint", "向量接口是 /v1/encode，对吗？",
             {"path": "/v1/encode"}),
        ],
    ),
    (
        "api-admin-reload",
        "path",
        {"path": "/admin/reload"},
        "配置热重载接口是 /admin/reload，对吗？",
        [
            "重新加载配置是走 /admin/reload 吗？",
            "/admin/reload 是用来触发重载的吗？",
        ],
        [
            ("restart", "endpoint", "配置热重载接口是 /admin/restart，对吗？",
             {"path": "/admin/restart"}),
            ("config", "endpoint", "配置热重载接口是 /admin/config，对吗？",
             {"path": "/admin/config"}),
        ],
    ),
    (
        "api-healthz",
        "path",
        {"path": "/healthz"},
        "健康检查接口是 /healthz，对吗？",
        [
            "存活探针打的是 /healthz 吗？",
            "检查网关是否健康用 /healthz 吗？",
        ],
        [
            ("readyz", "endpoint", "健康检查接口是 /readyz，对吗？",
             {"path": "/readyz"}),
            ("livez", "endpoint", "健康检查接口是 /livez，对吗？",
             {"path": "/livez"}),
        ],
    ),
    (
        "api-metrics",
        "path",
        {"path": "/metrics"},
        "指标接口是 /metrics，对吗？",
        [
            "Prometheus 抓取的端点是 /metrics 吗？",
            "监控数据是从 /metrics 拉的吗？",
        ],
        [
            ("stats", "endpoint", "指标接口是 /stats，对吗？",
             {"path": "/stats"}),
            ("debug-metrics", "endpoint", "指标接口是 /debug/metrics，对吗？",
             {"path": "/debug/metrics"}),
        ],
    ),
    (
        "api-pprof",
        "path",
        {"path": "/debug/pprof/"},
        "性能分析接口是 /debug/pprof/，对吗？",
        [
            "抓 profile 是走 /debug/pprof/ 吗？",
            "pprof 的端点是 /debug/pprof/ 吗？",
        ],
        [
            ("trace", "endpoint", "性能分析接口是 /debug/trace，对吗？",
             {"path": "/debug/trace"}),
            ("vars", "endpoint", "性能分析接口是 /debug/vars，对吗？",
             {"path": "/debug/vars"}),
        ],
    ),
    (
        "api-admin-method",
        "method",
        {"method": "POST"},
        "模型管理接口用 POST 方法，对吗？",
        [
            "改模型是发 POST 请求吗？",
            "/admin/models 接受 POST 吗？",
        ],
        [
            ("put", "endpoint", "模型管理接口用 PUT 方法，对吗？",
             {"method": "PUT"}),
            ("patch", "endpoint", "模型管理接口用 PATCH 方法，对吗？",
             {"method": "PATCH"}),
        ],
    ),
]))
