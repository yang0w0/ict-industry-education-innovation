# RouteCache Gateway

面向大模型推理服务的 OpenAI 兼容网关，提供负载感知路由、分层缓存、前缀亲和、限流、熔断和可观测性。

分支：`latest-version`；更新日期：2026-10-28；Go module：`maas-smart-gateway`。本分支从 `ll` 整理，包含本地工作树中的实现、测试及交付材料。

## 当前状态

- 网关、Mock 后端、压测工具、Redis L2 和可选 L3 语义缓存已有实现。功能实现、测试通过与赛题性能达标分别判断。
- 整理快照时，构建、静态检查、Go 测试、结构检查、方案文档同步检查及 Windows 基础演示通过，见 [验证记录](docs/governance/latest-version-validation.json)。外部服务用例可能因缺少服务而跳过，不能据此认定 Redis/L3 实网验收通过。
- 最新 200 RPS Mock 对照中，L3 开启相对直连的 NEW 客户端 TPOT P99 仅降低 **0.2067%**，**未达到降低 20% 的要求**。该单轮实验不代表真实模型成绩，也不足以证明稳定的微小收益。
- 当前分支未重新验收 Docker 全栈、Redis 多副本共享、真实模型性能或真实多节点路由收益。历史报告的结论保留其原有时间和场景边界。

入口：[基础演示](#快速开始) · [Redis 使用](#redis-与分布式缓存) · [L3 与容器部署](#l3-与容器部署) · [性能结果](#性能结果与证据边界) · [正式报告与答辩稿](docs/deliverables/submission-20261028/README.md)

## 系统能力

| 能力 | 当前实现与边界 |
| --- | --- |
| 协议接入 | `/v1/chat/completions`、`/v1/models`，支持流式 SSE 转发；兼容范围见 [API 契约](docs/interfaces/api.md) |
| 调度与可靠性 | 实例过滤、动态评分、加权轮询对照、并发准入、健康检查、熔断与受预算约束的重试 |
| L1 热缓存 | 进程内缓存，使用频率门槛控制条目准入 |
| L2 响应缓存 | `memory` 或 `redis` 驱动；**只有 Redis 模式提供跨网关副本共享** |
| SingleFlight | 合并同键并发请求；Redis 模式另有跨副本锁与结果等待；`MERGED` 与缓存 `HIT` 分开统计 |
| L3 / ECHO-32 | 精确未命中后的语义候选规划、向量检索和重排；依赖外部服务，准确率与收益需独立验收 |
| 前缀亲和 | 依据前缀与实例观察辅助选点；网关本身不保存推理引擎的 KV Cache |
| 模型管理 | 管理接口可更新模型拓扑；不等于热更新鉴权、配额及全部运行配置 |
| 观测 | 分层缓存统计、实例状态、Prometheus 指标和 Grafana 配置 |

详细模块边界见 [接口总纲](docs/INTERFACES.md)。

## 环境要求

**依赖由所选配置决定，“最小演示无需外部服务”不代表完整项目没有外部依赖。**

| 使用方式 | 必要条件 | Redis / L3 状态 |
| --- | --- | --- |
| 从源码构建 | Go 1.27 或更高版本；首次构建需下载 Go 模块 | 构建本身不要求启动 Redis 或模型服务 |
| Windows 基础演示 | Go、Windows PowerShell 5.1 或更新版本，18080 / 19001 / 19002 端口空闲 | 内存 L2、L3 关闭；不需要 Redis、Docker、模型或向量库 |
| Redis L2 | 可访问的 Redis；配置驱动、地址及必要的认证 | 提供跨副本共享；Redis 无法连接时启动失败 |
| L3 语义缓存 | Embedding、Qdrant、Reranker 服务、匹配的模型与集合，以及配置要求的环境变量 | `shadow` 观察候选；`enforce` 才可回放语义命中 |
| Docker 全栈 | Docker Engine / Desktop、Compose、镜像和模型下载条件、相关端口与 L3 配置 | 现有容器配置同时开启 Redis L2 和 L3 |
| Python 工具 | Python 与各工具的 requirements 文件 | 不是启动 Go 网关的前置条件 |

本分支已验证的本机工具链为 Go 1.27.1，不承诺所有未来 Go 版本都已测试。依赖版本见 [go.mod](go.mod)、[go.sum](go.sum)；Python 工具另见各自依赖文件。

### 配置文件的实际默认值

| 配置 | L2 | L3 | 使用前注意 |
| --- | --- | --- | --- |
| [deploy/demo/config.demo.yaml](deploy/demo/config.demo.yaml) | `memory` | 关闭 | 基础演示专用，两个本地 Mock |
| [config/config.dev.yaml](config/config.dev.yaml) | `memory` | 开启，`shadow` | 需先准备其指向的本地 L3 服务 |
| [config/config.example.yaml](config/config.example.yaml) | `memory` | 开启，`enforce` | 须填写必需的环境变量，不是零依赖启动配置 |
| [config/config.docker.yaml](config/config.docker.yaml) | `redis` | 开启，`enforce` | 使用 Compose 网络内服务名及 `ROUTECACHE_L3_*` 变量 |

`shadow` 并不代表没有依赖。需要关闭 L3 时，在私有配置中明确设置 `cache.l3.enabled: false`；不要把所有配置统称为“L3 默认关闭”。`deploy/start.ps1` 默认选用开启 L3 的开发配置，因此也不是这里的最小演示入口。

## 快速开始

以下是本分支已验证的 **Windows Mock 基础功能演示**。它不加载真实模型，不验证分布式缓存或性能达标。

```powershell
git clone --branch latest-version https://github.com/yang0w0/ict-industry-education-innovation.git
cd ict-industry-education-innovation
go version
go build -o deploy/demo/gateway.exe ./cmd/gateway
go build -o deploy/demo/mock-backend.exe ./services/mock-backend
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/demo/start-demo.ps1 -Smoke
```

预期输出包含：

```text
Request 1: HTTP 200, cache=MISS
Request 2: HTTP 200, cache=HIT
PASS: health, OpenAI request, MISS/HIT and metrics. Mock only; no real model.
```

`-Smoke` 完成后清理本次进程。需要保持服务运行时执行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/demo/start-demo.ps1
```

网关监听 `http://127.0.0.1:18080`，两个 Mock 使用 19001 / 19002。按 Ctrl+C 停止；启动器只清理自己创建的进程。端口被占用时会报错，日志写入系统临时目录。

演示运行期间，在另一终端检查：

```powershell
curl.exe http://127.0.0.1:18080/healthz
curl.exe http://127.0.0.1:18080/readyz
curl.exe -H "Authorization: Bearer sk-dev-local-only" http://127.0.0.1:18080/v1/models
curl.exe -H "Authorization: Bearer sk-admin-local-only" http://127.0.0.1:18080/debug/cache
```

业务 Key `sk-dev-local-only` 与管理 Key `sk-admin-local-only` 均为公开的本地演示值。模型名 `qwen2.5-14b-instruct` 是接口标识，后端实际为 Mock。共享网络部署须替换演示密钥，并限制管理、调试及指标接口的网络访问。

Linux / macOS 可通过 `go build ./...` 构建；上述 `.exe` 与 PowerShell 流程针对 Windows。其他平台与高级部署入口见 [部署契约](docs/interfaces/deploy.md)，本次未重新验证其完整启动流程。

## Redis 与分布式缓存

**项目已实现 Redis，但基础演示及最新 280 输出单位/秒实验选择的是内存 L2。** 内存模式减少本地启动依赖；每个网关保存各自的数据，不能用它证明多副本共享。

需要共享缓存时，先准备可访问的 Redis，再复制一份已被 Git 忽略的私有配置：

```powershell
Copy-Item deploy/demo/config.demo.yaml config/config.local.yaml
```

将该副本中已有的 `cache.l2` 块改为以下内容，保留其他配置。下方为局部结构示意，**不要追加重复的 `cache` 或 `l2` 键**：

```yaml
cache:
  l2:
    driver: "redis"
    ttl_seconds: 1800
    redis_addr: "127.0.0.1:6379"
    redis_password: "${ROUTECACHE_REDIS_PASSWORD:-}"
    redis_db: 0
```

Redis 需要认证时，通过环境变量 `ROUTECACHE_REDIS_PASSWORD` 提供真实密码，不提交到仓库。仅填 Redis 地址不会切换驱动，必须设置 `driver: redis`。复制的演示配置仍保持 L3 关闭。

若复用演示的两个 Mock，先保持上一节不带 `-Smoke` 的演示运行，再在另一终端启动 Redis 模式网关：

```powershell
$env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path '.').Path
deploy/demo/gateway.exe -config config/config.local.yaml -check-config
deploy/demo/gateway.exe -config config/config.local.yaml -listen 127.0.0.1:18083
```

`-check-config` 只检查配置解析，不证明外部服务可用；正常启动才会连接 Redis。Redis 驱动连接失败时不会静默改用内存。

跨副本验收需再启动一个相同配置、不同监听端口的网关，连接同一 Redis、逻辑库及命名空间。向副本 A 写入新的可缓存请求，再向尚未处理该请求的副本 B 发送相同请求，检查 `X-Cache-Status: HIT` 与 `X-Cache-Layer: L2`。两次请求的租户、模型版本、消息及生成参数须一致；同一进程连发两次出现 HIT 不能证明共享。此处为验收方法，本次 README 更新未重新执行 Redis 集成测试。

### L1 不是无条件回填

可缓存结果写入 L2；L1 使用有界 **Count-Min Sketch** 记录近期访问频率，达到准入门槛后才提升为本机热点。L2 保存可复用结果，L1 保护当前进程的热工作集。

`HIT` 表示已有条目回放，`MERGED` 表示并发合并，`BYPASS` 表示门控跳过。temperature、工具调用、敏感内容等策略以配置和 [缓存契约](docs/interfaces/cache.md) 为准；合并比例不能冒充缓存命中率。

## L3 与容器部署

ECHO-32 在精确 L1/L2 未命中后执行语义候选规划、Embedding、Qdrant 检索与 Reranker 重排。`shadow` 观察候选，`enforce` 可参与回答回放；开启 `enforce` 不等于准确率和净收益已验收。

现有 Compose 使用 [config.docker.yaml](config/config.docker.yaml)，同时开启 Redis L2 与 L3。**裸执行 `docker compose -f deploy/docker-compose.yml up --build` 可能因缺少必填的 L3 环境变量而在解析阶段失败。**

仓库提供了公开的本地容器示例变量 [deploy/l3-dev.env](deploy/l3-dev.env)。参考流程如下，需能下载镜像和模型，且本次未验证 Docker 全栈：

```powershell
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 up -d qdrant l3-embedding l3-reranker l3-init
```

先检查依赖日志，等待 Embedding、Reranker 就绪及集合初始化成功，再启动网关和监控：

```powershell
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 up -d --build gateway mock-a mock-b redis prometheus grafana
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 logs gateway
```

此流程网关端口为 8080。`l3-embedding`、`qdrant` 等服务名适用于 Compose 网络，不可直接用于本机 Go 进程。配置解析通过后，仍需验证依赖连通性、模型维度与集合，失败时查看对应服务和网关日志。

停止容器并保留具名数据卷：

```powershell
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 down
```

真实推理引擎、模型权重、GPU 环境及业务数据需另行准备；Mock 容器不提供真实模型能力。

## 性能结果与证据边界

最新实验为 2026-10-28 单轮三组对照：直连 → L3 关闭 → L3 开启；每组 200 RPS、600 秒、120000 请求，16 个 Mock，512 模拟输出单位，输入含 50% 语义重复。L2 使用内存，关闭后端排队与 decode 负载放大，统一等权轮询与 HTTP/1.1。

| 指标 | 无网关直连 | 网关 L3 关闭 | 网关 L3 开启 |
| --- | ---: | ---: | ---: |
| 成功 / 计划请求 | 120000 / 120000 | 120000 / 120000 | 120000 / 120000 |
| 全部请求 TTFT 均值（ms） | 1999.804956 | 2000.550283 | 1007.199959 |
| 全部请求 TTFT P99（ms） | 2001.452301 | 2001.952802 | 2006.258000 |
| NEW 客户端 TPOT P99（ms/模拟单位） | 3.522865 | 3.550483 | 3.515584 |

L3 开启相对直连：全部 TTFT 均值降低 49.6351%，TTFT P99 未改善；NEW TPOT P99 降低 0.2067%，未达到 20%。L3 命中 59761 / 60000 条语义重复，NEW 误命中和命中答案指纹不匹配均为 0。该轮缓存回放减少了后端工作量，不能证明未命中新请求生成速度显著提升。

TTFT 计至首次非空正文；NEW TPOT 按有效未命中新请求的正文生成区间计算，不能把缓存命中样本填零混入。模拟输出单位不等于真实 tokenizer token；RPS 不等于每请求输出速率。定义、分母与审计见 [详细报告](docs/experiments/latest-20261028/fast280-20261028-183842/detailed-report.md)。

其他场景见 [最新实验索引](docs/experiments/latest-20261028/README.md) 和 [历史证据索引](experiments/evidence-index.md)。历史 50 RPS、3850 RPS、5000 RPS、真机与 Mock 数据不能混成同一成绩；旧版“全部完成”“卓越档”等表述不作为当前分支的验收结论。

## 检查与测试

从仓库根执行：

```powershell
go build ./...
go vet ./...
go test ./...
go run ./tools/structurecheck -root (Resolve-Path '.').Path
python tools/documents/verify_project_plan_sync.py
```

外部服务测试的跳过条件、端到端脚本及调用方式见 [测试说明](tests/README.md)。`tests/run-all.ps1` 是功能回归入口，不等于最小启动演示。Redis/L3、Docker、真实模型与 `-race` 的验收须单独记录；不以历史 PASS 代替当前结果。

## 跨设备路径规则

文档命令默认从仓库根执行。配置路径按显式的 `MAAS_GATEWAY_PROJECT_ROOT` 或可执行文件位置推导的项目根解析，脚本从自身位置推导根目录。需要覆盖根目录时，变量必须填写可访问的绝对路径；仓库文件不写个人盘符或目录。

真实密钥和本机配置放入已忽略的 `.env`、`config/config.local.*` 等文件，再通过部署环境或配置占位符注入。Go 程序不会因存在 `.env` 就自动将其加载到当前 shell；Compose 的 `--env-file` 与本机环境变量是不同的设置方式。详见 [路径与命名规范](docs/governance/path-and-naming-standard.md)。

## 目录与交付材料

| 位置 | 内容 |
| --- | --- |
| `cmd/gateway/`、`internal/` | 网关入口与核心模块 |
| `services/mock-backend/` | 可参数化的模拟后端 |
| `config/`、`deploy/` | 配置、镜像、编排、监控与启动脚本 |
| `tools/`、`tests/` | 压测、材料生成、结构检查和测试工具 |
| `data/`、`assets/` | 样例数据与素材 |
| [docs/interfaces/](docs/interfaces/) | 配置、缓存、API、部署等契约 |
| [docs/experiments/latest-20261028/](docs/experiments/latest-20261028/) | 最新实验报告、参数、审计汇总和校验清单 |
| [docs/deliverables/submission-20261028/](docs/deliverables/submission-20261028/) | 既有设计/测试报告、答辩 PPT 和备注 |
| [docs/archive/workspace-20261028/](docs/archive/workspace-20261028/) | 阶段材料与接手记录 |

正式报告、PPT 与当前源码日期及实验场景不同，查阅时保留各自边界。大型原始请求 CSV、日志、模型、向量库快照、工具链、二进制和 ZIP 未随 Git 分发；SHA-256 清单不代表原始文件已上传，逐行复算需另行取得原始数据。范围与回滚方式见 [分支说明](docs/governance/latest-version-upload.md)。

开发前阅读 [AGENTS.md](AGENTS.md)、[CONTRIBUTING.md](CONTRIBUTING.md) 和 [项目结构规范](docs/PROJECT_STRUCTURE.md)。
