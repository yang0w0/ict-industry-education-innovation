# 部署与使用指南

本文件说明 RouteCache Gateway 的**完整部署流程**与**日常使用方式**：怎么在本机、在容器里、在一台全新的机器上把它跑起来，怎么配置它，怎么验证它真的跑对了，以及跑起来之后各类接口怎么调。

**读者**：需要把网关部署到某台机器上并实际使用它的人（评审、复现者、运维、后续接手者）。

**不覆盖**：迁移到组委会真实推理集群的现场流程见 [final-competition-runbook.md](final-competition-runbook.md)；模块内部实现细节见 [docs/interfaces/](../interfaces/)；本机开发环境变量约定的原始说明见 [local-development.md](local-development.md)。

---

## 1. 系统组成

### 1.1 进程与端口

网关不是单体：完整环境由四个进程组成，外加可选的可观测性与 L3 依赖。

| 进程 | 构建目标 | 默认端口 | 作用 |
| --- | --- | --- | --- |
| 网关 | `cmd/gateway` | `8080`（实验环境用 `8090`） | 本文档的主角。OpenAI 兼容接入、路由、缓存、限流、可观测性 |
| Mock 后端 A | `services/mock-backend` | `9001` | 模拟「快节点」：`-base-latency-ms 120 -tpot-ms 8` |
| Mock 后端 B | `services/mock-backend` | `9002` | 模拟「慢节点」：`-base-latency-ms 260 -tpot-ms 14` |
| 直连基线代理 | `tools/baseline` | `8090`（`-addr` 可改；消融时网关占 8090，它改到 `8091`） | 赛题 Baseline 对照面：只做协议透传 + 轮询分发，**不带**缓存、健康探测、动态调度、熔断与亲和 |

Mock 后端的两个关键容量参数**在四个文件里被同时引用**（`deploy/start.ps1`、`deploy/start.sh`、`deploy/docker-compose.yml`、`deploy/docker-compose.review.yml`），统一实验基准是 `-queue-threshold 16 -max-inflight 200`。改这四处必须同步，否则实验曲线的拐点会漂移。

⚠️ **各入口的 Mock 参数并不相同，数据不可混用**：

| 入口 | `mock-a` | `mock-b` |
| --- | --- | --- |
| `deploy/docker-compose.review.yml`（评审默认） | `120 / 8` | `120 / 8`（逐字相同） |
| `deploy/docker-compose.yml`（`mock-a` / `mock-b`） | `120 / 8` | `120 / 8`（逐字相同） |
| `deploy/start.ps1` / `start.sh`（本地） | `120 / 8` | `260 / 14`（一快一慢） |

格式为 `base-latency-ms / tpot-ms`。两个编排的 Mock 还带 `-queue-slope-ms 30`、
`-max-queue-delay-ms 800`、`-tpot-batch-threshold 6`、`-tpot-batch-slope 0.08`、
`-prefix-cache-capacity 64`、`-prefix-cache-hit-factor 0.25`；两个本地启动脚本**不传**后四项。

可选组件：

| 组件 | 端口 | 何时需要 |
| --- | --- | --- |
| Redis | `6379` | 需要 L2 跨进程缓存或生产级 L3 时 |
| Prometheus | `9090` | 需要抓取 `/metrics` 时 |
| Grafana | `3000` | 需要看板时 |
| Qdrant | `6333`（REST）/ `6334`（gRPC） | **仅 L3 语义缓存** |
| L3 embedding 服务 | `18081`（Compose）/ `9102`（本机 llama.cpp） | **仅 L3 语义缓存** |
| L3 reranker 服务 | `18082`（Compose）/ `9103`（本机 llama.cpp） | **仅 L3 语义缓存** |

### 1.2 请求数据流

```text
调用方（curl / OpenAI SDK / loadgen）
   │  POST /v1/chat/completions
   ▼
[M11 接入层]  鉴权 → 租户识别 → 限流 → 请求体解析
   │
   ├─► [M8 多级缓存]  L1 精确缓存（进程内）→ L2（Redis / 内存）→ L3（语义，需显式开启）
   │        命中 → 直接回放，不再调用后端；响应头带 X-Cache-Status: HIT
   │
   └─► 未命中
         ▼
      [M7 调度]  两阶段选点（服务曲线 / 容量感知 / 加权轮询）
         ▼
      [M4 实例注册与熔断]  只把请求派给健康实例
         ▼
      [M3 上游适配]  转发到选中的后端（流式 SSE 透传）
         ▼
      Mock 后端 / 真实推理服务
```

---

## 2. 环境要求

| 依赖 | 版本 | 是否必需 | 说明 |
| --- | --- | --- | --- |
| Go | **1.27.x**（工具链） | 仅构建时**必需** | `go.mod` 只钉 `go 1.27` 次版本，不钉补丁号——钉死补丁会让装了 `1.27.0` 的机器直接拒绝编译 |
| 预编译二进制 | — | 可选 | 交付包 `bin/` 下随包附带 `gateway` / `mock-backend` / `loadgen`；**若走交付包且 `bin/` 有货，可以不装 Go** |
| Python | 3.x | 可选 | 仅分析脚本与 `tests/contract_openai_sdk.py` 需要；仓库不把 Python 作为运行时依赖 |
| Docker + Compose | v2 | 可选 | 仅容器化部署路径需要 |
| PowerShell | 7（`pwsh`） | 仅 Windows 脚本 | 仓库内 24 个脚本是无 BOM UTF-8 风格；**Windows PowerShell 5.1 会因中文被误读而静默失败**，请装 PowerShell 7 |
| curl / wget | — | 可选 | 健康检查与手工验证 |

> **Go 不在 `PATH` 时**：设置 `MAAS_GATEWAY_GO_BIN` 指向 `go` 可执行文件的绝对路径。仓库内**不允许**写入任何本机绝对路径（铁律 7），所以这个路径只能由环境变量提供。

---

## 3. 部署路径 A：本机一键脚本（最快）

### 3.1 Windows

在仓库根目录执行：

```powershell
pwsh -File deploy/start.ps1
```

可选参数：

```powershell
pwsh -File deploy/start.ps1 -GatewayPort 8080 -MockAPort 9001 -MockBPort 9002 `
  -Config config/config.dev.yaml -SkipBuild
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `-GatewayPort` | `8080` | 网关监听端口 |
| `-MockAPort` / `-MockBPort` | `9001` / `9002` | 两个 Mock 后端端口 |
| `-Config` | `config/config.dev.yaml` | 配置文件。**相对路径以项目根为基准解析，且不得越出项目根** |
| `-SkipBuild` | 关 | 跳过构建，直接用 `bin/` 下已有的二进制 |

### 3.2 Linux / macOS

```bash
bash deploy/start.sh
GATEWAY_PORT=8080 bash deploy/start.sh
```

对应环境变量：`GATEWAY_PORT`、`MOCK_A_PORT`、`MOCK_B_PORT`、`CONFIG`。

### 3.3 脚本实际做了什么

两条脚本的行为是一致的，按顺序是：

1. **解析绝对根目录**。优先取 `MAAS_GATEWAY_PROJECT_ROOT`（**必须是绝对路径，否则直接 `throw`**），否则由脚本自身位置往上推一层。然后把当前目录切到根目录——**因此可以在任意当前目录调用，行为不变**。
2. **校验配置文件路径**。相对路径按项目根展开；判定展开结果是否越出项目根，越出即报错 `仓库相对的 Config 不得越出项目根目录`。
3. **检查 Go 工具链**。没有 `go` 就尝试 `MAAS_GATEWAY_GO_BIN`；都没有则明确报错并给出用法，不静默失败。
4. **构建**。默认设置 `GOPROXY=https://goproxy.cn,direct`（已设置则不覆盖），用 **Go 模块导入路径**（`maas-smart-gateway/cmd/gateway`）而不是文件系统相对路径来构建，产出 `bin/gateway` 与 `bin/mock-backend`。
5. **启动 Mock ×2**，参数如上表；等待 800 ms。
6. **启动网关**，`-config <配置> -listen 127.0.0.1:<端口>`；等待 2 秒。
7. **健康确认**。`GET :9001/health`、`GET :9002/health`、`GET :8080/healthz`，逐个打印结果，任一失败则整轮标记未就绪。
8. **守住生命周期**。任一子进程退出即整体收尾；`Ctrl+C` 触发 `finally` 块杀掉全部子进程——**不留孤儿进程**。

### 3.4 看到什么算成功

```text
=== RouteCache Gateway 一键启动 ===
仓库根目录: <project-root>
配置文件:   <project-root>/config/config.dev.yaml
Go: go version go1.27.1 windows/amd64

[构建] 编译 gateway 与 mock-backend ...
构建完成

[启动] Mock 后端 ×2 ...
[启动] 网关 ...

[检查] 服务健康状态 ...
  mock :9001 -> ok
  mock :9002 -> ok
  gateway :8080 -> ok

全部就绪。验证命令：...
```

---

## 4. 部署路径 B：Docker Compose

### 4.0 评审默认入口（Mock 功能演示，L3 关闭）—— 先看这里

```bash
docker compose -f deploy/docker-compose.review.yml up -d --build --wait
```

**不需要真实模型上游、不需要 GPU、不需要向量库，也不下载任何 Embedding / Reranker 模型。**

| 项 | 值 |
| --- | --- |
| 拉起的服务 | `gateway` / `mock-a` / `mock-b` / `redis`（可选 `--profile monitoring` 再加 `prometheus` / `grafana`） |
| 访问地址 | <http://127.0.0.1:18090> |
| 业务密钥 | `sk-review-demo`（演示占位值） |
| 管理密钥 | `sk-review-admin-only`（仅 `/admin/*`） |
| 最小验证 | `pwsh -File tests/review-smoke.ps1` |
| 停止 | `docker compose -f deploy/docker-compose.review.yml down -v` |

项目名固定为 `routecache-review`，与严格编排的 `routecache-gateway` **资源隔离**（容器名、网络、卷都不共用，宿主端口也错开），两套编排可以同时存在。

⚠️ 这一条演示的是 **Mock 仿真输出**，不是真实模型推理；响应耗时不是真实模型性能。
它的缓存命中是 **L1/L2 精确命中**，**不是语义命中**（L3 默认关闭）。
完整说明见 [`deploy/README.md`](../../deploy/README.md)。

### 4.1 严格部署（含 L3，默认不含）

```bash
docker compose -f deploy/docker-compose.yml up --build
```

⚠️ 这条命令**在干净环境下会直接失败**：见下一节的硬门槛（缺 7 个 `ROUTECACHE_L3_*` 变量，Compose 在插值阶段就拒绝）。它是严格 L3 部署入口，不是评审一键入口。

**默认拉起**：`gateway`（8080）、`mock-a`、`mock-b`、`redis`、`prometheus`（9090）、`grafana`（3000）。

Compose 内的构建上下文和挂载源都相对 `deploy/docker-compose.yml` 所在目录解析，**换盘符或换克隆位置时无需修改任何变量**。

### 4.2 ⚠️ Compose 路径有一个硬门槛

`docker-compose.yml` 的 `gateway` 服务用 `:?` 语法**强制要求**下列环境变量，缺任何一项 Compose 会在启动容器之前就拒绝：

```text
ROUTECACHE_L3_KNOWLEDGE_REVISION   ROUTECACHE_L3_EMBEDDING_ENDPOINT
ROUTECACHE_L3_EMBEDDING_MODEL      ROUTECACHE_L3_QDRANT_ADDRESS
ROUTECACHE_L3_QDRANT_COLLECTION    ROUTECACHE_L3_RERANKER_ENDPOINT
ROUTECACHE_L3_RERANKER_MODEL
```
可选变量是 `ROUTECACHE_L3_EMBEDDING_API_KEY`、`ROUTECACHE_L3_QDRANT_API_KEY`、`ROUTECACHE_L3_RERANKER_API_KEY`（默认空值）和 `ROUTECACHE_API_KEY`（默认 `sk-docker-demo`）。`deploy/l3-dev.env` 列出全部必填与可选变量；演示密钥不可用于共享或生产部署。

因为 `config/config.docker.yaml` 的 `l3:` 段是 `enabled: true` + `mode: "enforce"`——容器配置**默认把 L3 当生产主链路**。

仓库已备好一份本机开发值，配合 `l3` profile 使用：

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/l3-dev.env --profile l3 up --build
```

`--profile l3` 会额外拉起 `qdrant`、`l3-embedding`、`l3-reranker` 与一次性的 `l3-init`（建集合）。

**如果你只想跑精确缓存、不需要 L3**：**不要改 `config/config.docker.yaml`**。
它是严格部署配置，L3=enforce 是它的生产语义；把它降级会让"语义缓存已上线"这个结论失效。
正确做法是用**另一份配置 + 另一份编排**，也就是 §4.0 的评审入口：

```bash
docker compose -f deploy/docker-compose.review.yml up -d --build --wait
```

它用 `config/config.review.yaml`（`l3.enabled: false`，不引用任何 `ROUTECACHE_L3_*` 变量），
既不需要 `--env-file`，也不会解析缺失的 L3 必填变量。

### 4.3 其他 profile

| profile | 额外拉起 | 用途 |
| --- | --- | --- |
| `l3` | `qdrant` + `l3-embedding` + `l3-reranker` + `l3-init` | 语义缓存 |
| `routing` | `mock-slow`（`-base-latency-ms 900`） | 验证调度器能否避开慢节点 |
| `demo` | `demo-loadgen` | **一条命令既起服务又跑出对照数据**——评审不用自己准备压测工具 |

### 4.4 只用镜像，不用 Compose

```bash
docker build -f deploy/Dockerfile -t routecache-gateway:latest .
docker run --rm -p 8080:8080 \
  -v "${PWD}/config:/app/config:ro" \
  routecache-gateway:latest -config /app/config/config.dev.yaml
```

> ⚠️ **`docker run` 这条路径同样会撞上 L3 门槛。** `Dockerfile` 的默认 `CMD` 用的是 `config.example.yaml`，而镜像里的 `config.example.yaml` 与 `config.docker.yaml` **两份的 L3 都是开着的**。
> 镜像里现在还有第三份 `config.review.yaml`（L3 关闭），没有 L3 依赖时把 `-config` 换成它即可：
> `routecache-gateway:latest -config /app/config/config.review.yaml`
> （注意它的后端地址默认是 Compose 服务名 `mock-a` / `mock-b`，裸 `docker run` 时需要挂载一份改成 `127.0.0.1` 的配置或用环境变量覆盖）。见 6.2。

`Dockerfile` 是多阶段构建：构建阶段 `golang:1.27-alpine`，运行阶段 `alpine:3.20`，**运行镜像里没有 Go 工具链**。二进制用 `-trimpath` 编译（去掉本机绝对路径，对应 NFR-06）、`-s -w` 去符号表。镜像内只拷贝脱敏后的 `config.example.yaml`、`config.docker.yaml` 与 `config.review.yaml`，**绝不把开发配置或密钥打进镜像**。容器以非 root 用户 `gateway`（uid 10001）运行。

---

## 5. 部署路径 C：手工逐步启动（推荐用于理解）

一键脚本把四件事压成了一条命令。要看清每一步、或要接自己的真实后端时，用这个顺序：

```powershell
# 0. 设根目录（可选，但设了就能从任意当前目录执行后续命令）
$env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path '<project-root>').Path

# 1. 构建
go build -o bin/gateway.exe      maas-smart-gateway/cmd/gateway
go build -o bin/mock-backend.exe maas-smart-gateway/services/mock-backend
go build -o bin/loadgen.exe      maas-smart-gateway/tools/loadgen

# 2. 先只校验配置，不启动（最快发现配置错误的方式）
bin/gateway.exe -config config/config.dev.yaml -check-config

# 3. 起两个 Mock 后端
bin/mock-backend.exe -addr 127.0.0.1:9001 -node-id mock-a -base-latency-ms 120 -tpot-ms 8 `
  -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200
bin/mock-backend.exe -addr 127.0.0.1:9002 -node-id mock-b -base-latency-ms 260 -tpot-ms 14 `
  -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200     # 另开一个终端

# 4. 起网关
bin/gateway.exe -config config/config.dev.yaml -listen 127.0.0.1:8080
```

网关启动时会**把解析后的配置绝对路径打进日志**——路径写错会在头几行就暴露，而不是拖到运行期才以别的形式失败。

`-check-config` 是排查清单里的第一条：它能拦掉绝大部分「起不来」的问题，而且不占端口。

---

## 6. 配置详解

### 6.1 该用哪份配置

仓库 `config/` 下按用途分几类（另有若干实验期候选配置留在同一目录，不在此表逐一列出）：

| 用途 | 文件 | 备注 |
| --- | --- | --- |
| **入门 / 一键脚本默认** | `config.dev.yaml` | 监听 `127.0.0.1:8080`，`logging.level: debug`，**L3 开着**（见 6.2） |
| **脱敏样例** | `config.example.yaml` | 给外部读者看的完整字段说明，**不含任何真实值**；容器镜像里带的就是它。**L3 也开着** |
| **容器** | `config.docker.yaml` | 走 `${VAR:-default}` 占位符，**由程序在启动时展开**，因此文件本身不含密钥，可以安全入镜像。L3 是 `enforce` 语义 |
| **评审演示** | `config.review.yaml` | 走 `${VAR:-default}` 占位符；**L3 关闭**，后端地址默认是 Compose 服务名，演示密钥为占位值。是 `deploy/docker-compose.review.yml` 的配套配置 |
| **消融** | `config.nocache.yaml`、`config.noaffinity.yaml`、`config.nogate.yaml`、`config.routingonly.yaml`、`config.final.baseline.yaml`、`config.final.servicecurve.yaml` | 每个文件对应一个消融开关，**L3 关闭** |
| **容量感知** | `config.capacity.yaml`、`config.capacity.on.yaml`、`config.capacity.off.yaml` | 开关 `routing.capacity`，但 **L3 是开着的**（见 6.2） |
| **真机** | `config.real.yaml`、`config.real.replica.yaml` | 需要 `MAAS_GATEWAY_LLAMA_EXE` / `MAAS_GATEWAY_LLAMA_MODEL`；L3 关闭 |

**不要凭文件名猜 L3 状态**——完整的实测清单在 6.2。

### 6.2 ⚠️ 必读：L3 依赖是启动前的硬门槛

这是**跨机部署最容易踩的一个坑**，必须单独说明。

`config.dev.yaml` 的 L3 是开着的：

```yaml
cache:
  l3:
    enabled: true
    mode: "shadow"
    knowledge_revision: "local-dev-l3-v1"
```

而 `cmd/gateway/main.go` 在**监听端口之前**就做依赖探活：

```go
if l3 := cfg.Cache.L3; l3 != nil && l3.Enabled {
    // ... 装配缓存
    if cacheOpts.Semantic != nil && cacheOpts.Semantic.Enabled {
        if err := orch.ProbeSemantic(ctx); err != nil {
            return fmt.Errorf("L3 依赖就绪检查失败: %w", err)
        }
    }
}
```

`deploy/start.ps1` 与 `deploy/start.sh` 默认用的正是 `config.dev.yaml`，而这两个脚本里**没有任何一行**涉及 L3、Docker 或 profile。

**结论**：在依赖未就绪的机器上，一键脚本会**在监听端口之前退出**，`/healthz` 永远连不上，看起来像「网关启动失败」。

三种解法，任选其一：

| 解法 | 做法 | 适用 |
| --- | --- | --- |
| **换评审入口（推荐）** | `docker compose -f deploy/docker-compose.review.yml up -d --build --wait`，或 `pwsh -File deploy/start.ps1 -Config config/config.review.yaml` | **只做功能演示 / 只跑精确缓存**：两份配置都关掉了 L3，零语义依赖 |
| 起依赖 | `docker compose -f deploy/docker-compose.yml --env-file deploy/l3-dev.env --profile l3 up -d` | 确实要用语义缓存 |
| 关 L3 | 把配置里的 `l3.enabled` 改成 `false` | 自建配置时；**不要**改 `config.docker.yaml` / `config.dev.yaml`（那是严格部署语义） |
| 换配置 | 换用下面「L3 关闭」那一组配置 | 跑消融时本来就在用这些 |

#### 各配置的 L3 实测状态

不要凭文件名猜。下表由逐个文件实测 `l3:` 段得出：

| L3 状态 | 配置 |
| --- | --- |
| **`enabled: true`（需要依赖）** | `config.dev.yaml`、`config.docker.yaml`、`config.example.yaml`、**`config.capacity.yaml`**、**`config.capacity.on.yaml`**、**`config.capacity.off.yaml`**、`final.example.yaml` |
| **`enabled: false`（可直接起）** | `config.nocache.yaml`、`config.noaffinity.yaml`、`config.nogate.yaml`、`config.routingonly.yaml`、`config.preliminary.yaml`、`config.real.yaml`、`config.real.replica.yaml`、`final.nocache.example.yaml`、`final.noaffinity.example.yaml`、**`config.review.yaml`** |
| **`l3:` 下只有注释、无键（等价关闭）** | `config.final.baseline.yaml`、`config.final.servicecurve.yaml`、`config.final.servicecurve.rounda.yaml` |

两处特别容易踩的：

- **三个 `config.capacity*.yaml` 名字里带「容量」，但它们的 L3 是开着的。** 做容量感知消融时如果不看这一段，会直接卡在 L3 探活。
- **`config.final.baseline.yaml` / `config.final.servicecurve.yaml` 的 `l3:` 段下面只有注释**，注释文字是「⚠️ 本段当前为**关闭态**，下面的端点/参数是"启用时该写什么"的记录」。YAML 里这解析成 `null`，网关据此跳过语义缓存——**「看起来写了一堆端点」不等于「开着」**。

**参考：本机实测的 L3 依赖端点**（`on-ttft.yaml` 与 `config.final.servicecurve.yaml` 的注释里记着）：

```text
embedding  127.0.0.1:9102/v1/embeddings
reranker   127.0.0.1:9103/v1/rerank
Qdrant     127.0.0.1:6333   （collection routecache-l3-dev，vectors size=512 Cosine）
```

**注意不是 `18081` / `18082`**——那是 Compose 里容器内端口映射到宿主后的值，本机 llama.cpp 直跑时用的是 `9102` / `9103`。两个端口集是不同部署形态，不要混用。

### 6.3 配置顶层结构

```yaml
server:        # 监听地址、读头超时
auth:          # 业务密钥 / 管理密钥 / 匿名开关
models:        # 模型拓扑：模型名、后端模型名、cache_revision、max_context、endpoints[]
logging:       # level、access_log
cache:         # enabled / L1 / L2 / L3
routing:       # 权重、EWMA、各类归一化、strategy 与七个子策略段
breaker:       # 熔断阈值与冷却
collector:     # 健康与指标采集间隔
prefix:        # 前缀亲和 TTL 与每前缀最大实例数
metrics:       # Prometheus 开关与统计间隔
rate_limit:    # QPS / Burst / 全局桶 / 空闲 TTL
upstream:      # 上游响应头超时
retry:         # 重试预算
```

### 6.4 几段关键配置

**`server`**

```yaml
server:
  listen: "127.0.0.1:8080"
  read_header_timeout_ms: 10000
```

> **刻意不设 `WriteTimeout`。** SSE 是长连接，任何写超时都会把正常的长回答拦腰截断。只限制「读完请求头」的时间，不限制「写响应」的时间。

**`auth`** —— 管理密钥与业务密钥**必须分离**：

```yaml
auth:
  api_keys: ["sk-dev-local-only"]        # 业务密钥：调 /v1/chat/completions
  admin_api_keys: ["sk-admin-local-only"] # 管理密钥：调 /admin/*、/debug/*
  allow_anonymous: false
  allow_admin_with_api_key: false        # 默认 false：不让业务密钥提权成管理密钥
```

`allow_admin_with_api_key` 默认 `false` 是刻意的——**默认放行等于把权限提升藏进默认值里**。

**`models`** —— 模型拓扑决定路由的候选集：

```yaml
models:
  - name: "qwen2.5-14b-instruct"          # 对外暴露的模型名
    backend_model: "qwen2.5-14b-instruct" # 实际转发给后端的模型名
    cache_revision: "qwen2.5-14b-instruct-r1"
    max_context: 32768
    endpoints:
      - id: "mock-a"
        url: "http://127.0.0.1:9001"
        weight: 1
      - id: "mock-b"
        url: "http://127.0.0.1:9002"
        weight: 1
```

`cache_revision` 是**缓存版本围栏**：改动它会让该模型的旧缓存条目立即失效，且新旧在途请求都被围栏约束——这是模型升级时避免「旧请求回填新版本缓存」的机制。

**`routing.service_curve`** —— 两阶段调度里「服务曲线」策略的预算参数：

```yaml
routing:
  strategy: "service_curve"
  service_curve:
    window_samples: 64              # 每个 {后端 × 档位} 单元格保留的最近样本数
    min_samples: 8                  # 置信度门槛：低于它 ConfidenceLow，为 0 则 ConfidenceInvalid
    knee_tolerance: 0.10            # 拐点判据：TPOT 比该实例最低上界高出这个比例即越过拐点
    knee_fallback_streams: 0.0      # 0 = 复用 routing.amplification_guard.knee_inflight
    max_amplification: 4.0          # 放大系数上限，必须 ≥ 1
    ttft_budget_ratio: 0.70         # TTFT 预算 = 0.70 × 按档 baseline_ttft_p99_ms
    tpot_budget_ratio: 0.80         # TPOT 预算 = 0.80 × 按档 baseline_pure_tpot_p99_ms
    gateway_dispatch_overhead_ms: 0.0
    baseline_warmup_samples: 32     # 达到该样本数后按档基线被冻结，不再随负载漂移
```

**`cache`** —— 三层，可逐层关闭：

```yaml
cache:
  enabled: true
  l1: { max_entries: 10000, ttl_seconds: 30 }                 # 进程内精确缓存
  l2: { driver: "memory", ttl_seconds: 1800, redis_addr: "" } # driver: memory | redis
  l3: { enabled: true, mode: "shadow", ... }                  # 语义缓存（见 6.2）
```

**`rate_limit`** —— 默认关闭：

```yaml
rate_limit:
  enabled: false
  default_qps: 0      # 0 = 不限
  default_burst: 0
  global_qps: 0
  global_burst: 0
  idle_ttl_seconds: 600
```

### 6.5 环境变量

| 变量 | 作用 | 要求 |
| --- | --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | 仓库根目录 | 若设置则必须是**绝对路径**；不设则由脚本/源文件位置推导 |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | 日志、生成文档、渲染页、压测产物 | **必须是绝对路径**，建议放在仓库外 |
| `MAAS_GATEWAY_CONFIG_PATH` | 本地私有配置 | 绝对路径，或仓库相对且以项目根解析 |
| `MAAS_GATEWAY_GO_BIN` | `go` 不在 `PATH` 时的可执行文件 | 必须是绝对路径且存在 |
| `MAAS_GATEWAY_LLAMA_EXE` | llama.cpp `llama-server` | 真机相位，绝对路径 |
| `MAAS_GATEWAY_LLAMA_MODEL` | gguf 模型文件 | 真机相位，绝对路径 |
| `GOPROXY` | 模块代理 | 脚本默认设为 `https://goproxy.cn,direct`，已设置则不覆盖 |

容器额外变量见 [4.2](#42--compose-路径有一个硬门槛)。

**绝对不要把上面任何真实值写回仓库。** 铁律 7 禁止在源码、脚本、配置、文档、CI 定义里出现盘符或个人目录；CI 有路径扫描在拦。

---

## 7. 网关命令行参数

网关门面的 flag 只有五个：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `-config <path>` | `config/config.example.yaml` | 配置文件路径。**推荐仓库相对路径**，以项目根为基准解析 |
| `-listen <addr>` | 取配置里的 `server.listen` | 覆盖监听地址，例如 `127.0.0.1:8080` |
| `-routing <strategy>` | `dynamic` | `dynamic`（两阶段动态调度）或 `round_robin`（P0 加权轮询基线，用于消融对照） |
| `-version` | — | 打印版本号后退出 |
| `-check-config` | — | **仅校验配置文件后退出**（不占端口，排查第一步） |

```powershell
bin/gateway.exe -version
bin/gateway.exe -config config/config.dev.yaml -check-config
bin/gateway.exe -config config/config.dev.yaml -listen 127.0.0.1:8090
bin/gateway.exe -config config/config.example.yaml -routing round_robin   # 消融基线
```

---

## 8. 验证部署成功

按层次逐级验证，**任一层失败就不要往下走**——越往下，失败现象越难归因。

### 第 1 层：进程存活

```bash
curl -s http://127.0.0.1:8080/healthz
```

只检查网关自身，不需要任何外部依赖，**永远应该是第一个被验证的**。如果这里就不通，问题在进程或端口，与后端无关。

### 第 2 层：就绪（有候选实例）

```bash
curl -s http://127.0.0.1:8080/readyz
```

就绪的判据是**至少一个模型有候选实例**。与 `/healthz` 分开的意义：进程活着，但没有可用后端，是两种不同的故障，运维需要能区分。

> `config.dev.yaml` 里还声明了一个 `mock-small` 模型指向 `9003`，而一键脚本只起 `9001` / `9002`。所以 `mock-small` 会是「无候选实例」——这**不影响 `/readyz`**（只要 `qwen2.5-14b-instruct` 有实例就算就绪）。

### 第 3 层：Mock 后端

```bash
curl -s http://127.0.0.1:9001/health
curl -s http://127.0.0.1:9002/health
```

### 第 4 层：端到端推理

```bash
curl -N -X POST http://127.0.0.1:8080/v1/chat/completions \
  -H 'Authorization: Bearer sk-dev-local-only' \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5-14b-instruct","messages":[{"role":"user","content":"你好"}],"stream":true}'
```

`-N` 关闭 curl 的缓冲，否则流式响应会攒到最后一次性显示。

**看响应头**才是重点：

```bash
curl -s -D - -o /dev/null -X POST http://127.0.0.1:8080/v1/chat/completions \
  -H 'Authorization: Bearer sk-dev-local-only' -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5-14b-instruct","messages":[{"role":"user","content":"你好"}]}'
```

第一次调用应该是 `X-Cache-Status: MISS`，**原样重发同一条请求**第二次应该变成 `HIT`，并多出 `X-Cache-Layer` 与 `Age`。**这一对观察是缓存确实工作的最小证据**。

### 第 5 层：指标

```bash
curl -s http://127.0.0.1:8080/metrics | head -50
```

`/metrics` **仅在 `EnableMetrics` 装配后注册**；`config.example.yaml` 与 `config.dev.yaml` 里 `metrics.enabled` 都是 `true`。

### 第 6 层：现成的回归套件

```powershell
# 功能回归，约 1 分钟
pwsh -File tests/run-all.ps1

# 追加压测资产（会重启网关），约 10 分钟
pwsh -File tests/run-all.ps1 -IncludeBenchmark
```

`tests/run-all.ps1` 会按环境自动降级：不支持 `-race` 时改用普通 `go test` 并调整标签——**不会因为环境不支持就伪称通过**。

### 第 7 层：结构校验（改过文档或结构才需要）

```powershell
pwsh -File tests/structure-gate.ps1
# 等价写法
go run ./tools/structurecheck -root (Resolve-Path '.').Path
```

---

## 9. 使用：业务接口

### 9.1 HTTP 路由表

| 方法与路径 | 鉴权 | 用途 |
| --- | --- | --- |
| `POST /v1/chat/completions` | 业务密钥 | 业务推理，兼容 OpenAI |
| `GET /v1/models` | 业务密钥 | 模型列表，兼容 `client.models.list()` |
| `GET /healthz` | **无** | 进程存活。只检查网关自身 |
| `GET /readyz` | **无** | 就绪检查。至少一个模型有候选实例 |
| `GET /debug/instances` | 管理密钥 | 实例实时信号与熔断状态 |
| `GET /debug/cache` | 管理密钥 | 缓存分层统计 |
| `GET /debug/affinity` | 管理密钥 | 亲和目录统计 |
| `GET /debug/ratelimit` | 管理密钥 | 限流统计 |
| `GET /metrics` | **无**（标准实践是网络层隔离） | Prometheus 抓取 |
| `GET/POST/DELETE /admin/models` | 管理密钥 | 运行时模型管理 |
| `POST /admin/reload` | 管理密钥 | 从配置文件声明式热加载拓扑 |
| `/debug/pprof/*` | 无 | **仅 debug 构建** |

方法不符时返回 **405**（例如 `GET /v1/chat/completions`）。

### 9.2 curl：流式与非流式

流式（默认，推荐用于验证 TTFT）：

```bash
curl -N -X POST http://127.0.0.1:8080/v1/chat/completions \
  -H 'Authorization: Bearer sk-dev-local-only' \
  -H 'Content-Type: application/json' \
  -d '{
        "model": "qwen2.5-14b-instruct",
        "messages": [{"role": "user", "content": "用一句话说明什么是网关"}],
        "stream": true,
        "max_tokens": 128
      }'
```

非流式：把 `"stream": true` 去掉或设为 `false`。

**强制重新生成**（绕过缓存）：

```bash
curl -N -X POST http://127.0.0.1:8080/v1/chat/completions \
  -H 'Authorization: Bearer sk-dev-local-only' \
  -H 'X-Cache-Control: no-cache' \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5-14b-instruct","messages":[{"role":"user","content":"你好"}],"stream":true}'
```

### 9.3 OpenAI SDK

网关兼容 OpenAI 协议，把 `base_url` 指过来即可：

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8080/v1", api_key="sk-dev-local-only")

# 模型列表，等价于 GET /v1/models
for m in client.models.list().data:
    print(m.id)

stream = client.chat.completions.create(
    model="qwen2.5-14b-instruct",
    messages=[{"role": "user", "content": "你好"}],
    stream=True,
)
for chunk in stream:
    if chunk.choices and chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="", flush=True)
```

仓库自带一份契约测试，直接验证 SDK 兼容性：

```bash
python tests/contract_openai_sdk.py
```

### 9.4 请求头契约

| 请求头 | 作用 |
| --- | --- |
| `Authorization: Bearer <key>`（或 `X-Api-Key`） | 业务密钥 / 管理密钥 |
| `X-Tenant-Id` | 指定租户。**仅当请求来自 `trusted_proxies` 中的地址时才被采信** |
| `X-Cache-Control: no-cache` | 显式绕过缓存（用于「重新生成」） |

**租户身份的取值优先级**（顺序本身就是安全设计）：

1. 配置里的 `key_tenants` 映射 —— 显式、可审计，生产正路；
2. **仅当请求来自可信代理时**才采信 `X-Tenant-Id`；
3. 否则用**密钥哈希**派生（不同密钥天然隔离，且不可伪造）；
4. 匿名模式 → `anonymous`。

**调用方不能自行声明租户。** 不可信来源的 `X-Tenant-Id` 会被忽略——这防的是「伪造成别人的租户去读别人的缓存」。

### 9.5 响应头契约

| 响应头 | 含义 |
| --- | --- |
| `X-Request-Id` | 请求 ID。**成功与失败都会带**，全链路排查用 |
| `X-Backend-Id` | 实际服务该请求的实例。仅在上游被调用时设置 |
| `X-Route-Strategy` | 策略名，如 `dynamic`。**仅在启用调度器时设置** |
| `X-Cache-Status` | 缓存结论，见下表 |
| `Retry-After` | 秒数字符串，**仅在限流拒绝时设置**，取值为 `int(retryAfter.Seconds()) + 1` |

缓存命中时额外带：`X-Cache-Layer`（`L1`/`L2`/`L3`）、`X-Semantic-Query-Ms`（仅本次执行 L3 查询时返回）、`Age`（条目年龄/秒）、`Content-Type`（**原样回放**缓存里存的类型）。

`X-Cache-Status` 的取值**大小写敏感**：

| 取值 | 含义 |
| --- | --- |
| `HIT` | 命中并回放 |
| `MERGED` | 被 SingleFlight 合并（同一时刻的相同请求只打一次后端） |
| `MISS` | 未命中且允许写入 |
| `BYPASS` | 门控拒绝，绕过缓存 |
| `DISABLED` | 缓存未启用 |
| `ERROR` | 缓存本身出错 |

Prometheus 的 `cache_status` 标签值、访问日志的 `cache_status` 字段与 HTTP 响应头**三处保持一致**，均为上述大写枚举。

### 9.6 错误码

`APIError.type` 到 HTTP 状态码有固定映射，共 9 类、14 个错误构造器。几个需要记住的：

| 情况 | 状态码 | `code` |
| --- | --- | --- |
| 未配置任何 `admin_api_keys` 且未开回落 | 403 | `admin_not_configured` |
| 密钥不在 `admin_api_keys` 且未开回落 | 403 | `admin_forbidden` |
| 客户端主动断开 | **499** | 不计入服务端失败 |
| 过载 | 503 | 与「故障（502）」严格区分 |

> **499 与 5xx 必须分清。** 把客户端取消记成服务端失败会**误熔断健康实例**，形成自我维持的降级——这是仓库明确列为高危险的操作。

重试规则：`maxRetries = 1`，仅 502/503/504 可重试（**不含 500**），判定顺序不可颠倒，**流式响应开始后不重试**。

---

## 10. 使用：运维接口

### 10.1 `/debug/*` 实时观测

```bash
KEY='Authorization: Bearer sk-admin-local-only'

# 实例实时信号与熔断状态
curl -s -H "$KEY" 'http://127.0.0.1:8080/debug/instances'

# 带调度决策解释（每个候选的预测值、预算、松弛量、违规原因、信号置信度）
curl -s -H "$KEY" 'http://127.0.0.1:8080/debug/instances?explain=qwen2.5-14b-instruct'

curl -s -H "$KEY" 'http://127.0.0.1:8080/debug/cache'
curl -s -H "$KEY" 'http://127.0.0.1:8080/debug/affinity'
curl -s -H "$KEY" 'http://127.0.0.1:8080/debug/ratelimit'
```

`?explain=<model>` 是排查「为什么选了它」的第一工具：它把调度器的**预测值**摊开，而不是只给结果。

### 10.2 `/admin/models` 运行时模型管理

```bash
KEY='Authorization: Bearer sk-admin-local-only'

# 查当前拓扑快照
curl -s -H "$KEY" http://127.0.0.1:8080/admin/models

# 注册 / 更新一个模型（body 为 config.ModelConfig）
curl -s -X POST -H "$KEY" -H 'Content-Type: application/json' \
  -d '{"name":"qwen2.5-14b-instruct","backend_model":"qwen2.5-14b-instruct",
       "cache_revision":"qwen2.5-14b-instruct-r2","max_context":32768,
       "endpoints":[{"id":"mock-a","url":"http://127.0.0.1:9001","weight":1}]}' \
  http://127.0.0.1:8080/admin/models

# 按名摘除
curl -s -X DELETE -H "$KEY" 'http://127.0.0.1:8080/admin/models?name=qwen2.5-14b-instruct'
```

校验规则：`name` 非空、`endpoints` 非空、`endpoints[].id` 与 `endpoints[].url` 非空。

> ⚠️ **关键语义：`POST` 与 `DELETE` 只在当前进程内生效，返回 `"persisted": false`。重启后全部丢失。**
>
> 需要持久化的正确做法是：**写进配置文件，然后调 `/admin/reload`**。

### 10.3 `/admin/reload` 声明式热加载

```bash
curl -s -X POST -H 'Authorization: Bearer sk-admin-local-only' \
  http://127.0.0.1:8080/admin/reload
```

从配置文件重新加载模型拓扑。**是声明式的**：以文件内容为准，不是增量打补丁。

如果启动时没有设置配置路径，`/admin/reload` 会**明确报告不可用**，而不是悄悄失败。

**缓存版本围栏的联动**：当 `POST /admin/models` 更新某模型的 `cache_revision`，或 `/admin/reload` 发现它变化时，网关会**先激活新版本围栏，再原子替换配置视图**；模型删除时调用 `RetireModel`。这保证**旧请求晚完成时不会回填到新版本的缓存里**。回滚只需把 `cache_revision` 改回目标版本再 reload——旧 L2 命名空间若仍在 TTL 内可以直接复用。

---

## 11. 使用：可观测性

### 11.1 Prometheus

```yaml
# prometheus.yml 片段
scrape_configs:
  - job_name: routecache-gateway
    static_configs:
      - targets: ['127.0.0.1:8080']
```

`deploy/prometheus/prometheus.yml` 已配好抓取网关与两个 Mock 后端。Compose 默认就把 Prometheus（9090）与 Grafana（3000）拉起来，看板 JSON 在 `deploy/grafana/dashboards/`，**只有一份**，Compose 直接挂载。

### 11.2 关键指标与日志字段

| 观测点 | 位置 |
| --- | --- |
| 请求总量与状态码 | `requests_total{status=...}` |
| 缓存结论 | `cache_status` 标签（大写枚举，与响应头一致） |
| 首字延迟 | 访问日志 `ttft_ms`、M2 `ttft_seconds` |
| 解码 TPOT | 访问日志 `tpot_ms`（**含网关排队**）与 `tpot_pure_ms`（**纯 decode，唯一口径**） |
| 调度决策 | `/debug/instances?explain=<model>`、访问日志的 `predicted_ttft_ms` / `violation_reason` 等字段 |
| 客户端取消 | `client_cancelled_total{model,stage}`，四个取消点分别是 `queued` / `sending` / `streaming` / `other` |

> **TPOT 有两个口径，不要混用。** `tpot_ms` 含网关排队时间，是已发布的端到端口径；`tpot_pure_ms` 是纯 decode 口径，是调度器唯一使用的信号。两者可以相差一个量级。

> **缓存命中不产生 decode 观测。** 回放请求没有真实的后端 decode 阶段，把它的 TPOT 喂进统计窗口会同时压低 TPOT 与 TTFT 均值，让「命中率高」看起来像「后端变快了」。网关在 `cache_status ∈ {HIT, MERGED}` 时直接跳过观测上报。

### 11.3 访问日志

`logging.access_log: true` 时每个请求一条结构化日志。日志**必须脱敏**：绝不记录 API Key、`Authorization` 头、完整私密提示词或个人信息。

---

## 12. 使用：压测工具 loadgen

`tools/loadgen` 是仓库自带的压测器，按固定 JSONL 轨迹回放请求。

```powershell
bin/loadgen.exe `
  -trace <trace.jsonl> `
  -url http://127.0.0.1:8090 `
  -concurrency 48 `
  -csv <output.csv> `
  -label F5 `
  -key 'sk-dev-local-only'
```

| 参数 | 说明 |
| --- | --- |
| `-trace` | 请求轨迹文件（每行一个请求规格） |
| `-url` | 目标地址 |
| `-concurrency` | 并发度 |
| `-csv` | 结果 CSV 输出路径 |
| `-label` | 本次运行的标签，写进 CSV |
| `-key` | 业务密钥 |
| `-out-dir` | 输出目录（**必须是绝对路径**） |

**产物位置优先级**：`-out-dir`（必须绝对）> `MAAS_GATEWAY_ARTIFACTS_ROOT`（必须绝对）> 可执行文件同级的 `artifacts` 目录。因此产物**永远不依赖当前工作目录**，也可以放在仓库外。

`tools/baseline` 是另一回事：它是**不经过网关的**直连代理，用于消融对照，不是「朴素轮询解释面」的计分 Baseline。

---

## 13. 复现六个消融面

仓库的消融实验固定六个面，每个面 10 分钟、至少 3 个交替轮次：

| 面 | 含义 | 使用的配置 |
| --- | --- | --- |
| F1 | 直连基线（不经网关） | `tools/baseline`（`-addr 127.0.0.1:8091 -backends http://127.0.0.1:9001,http://127.0.0.1:9002`） |
| F2 | 纯透传（网关开，全部优化关） | `p3-passthrough.yaml` |
| F3 | 仅精确缓存 | `p3-cache-only.yaml` |
| F4 | 仅 TTFT 路由 | `p3-ttft-only.yaml` |
| F5 | 缓存 + 路由 | `on-ttft.yaml` |
| F6 | 缓存 + 路由 + TPOT 约束 | `on-ttft-cap12.yaml` |

> **F2–F6 的五份配置不在本仓库的 `config/` 下**，而在实验证据树里（交付包内的 `evidence/phase1/cfg/`）。它们与 `config/config.final.*.yaml` 是**不同的文件**：前者是六面消融的固定快照（已被写进各面 `manifest.txt` 的 `config_sha`），后者是给外部读者看的、已脱敏的通用配置。
>
> 本仓库 `config/` 下另有一组**用途等价**的消融配置，适合自己动手复现时使用：`config.nocache.yaml`（关精确缓存）、`config.noaffinity.yaml`（关前缀亲和）、`config.nogate.yaml`（关网关排队）、`config.routingonly.yaml`（只留路由）、`config.capacity.on.yaml` / `config.capacity.off.yaml`（容量感知开关）。
>
> ⚠️ 前四个的 L3 是关闭的，**两个 `config.capacity.*` 的 L3 是开着的**——用它们之前先看 6.2。

六个面**必须逐个交替**运行，且使用**同一条轨迹**、同样的后端参数、同样的并发度——否则面与面之间的差异无法归因。

> ⚠️ **轨迹的坑：任何 2 路轮询都会把重档请求全压到一个副本上。**
>
> 轨迹生成器用 van der Corput 序列 `radicalInverse2(index)` 分配档位。由于 `radicalInverse2(2k) < 0.5 ≤ radicalInverse2(2k+1)`，且轻档边界恰好是 `0.5`，**所有短/中档请求都落在偶数下标、所有长/超长档都落在奇数下标**（实测 2400 行中 1200/1200 零交叉）。此时任何「偶数给 A、奇数给 B」的轮询都会确定性地把重档全部倒给同一个副本。
>
> 正式轮次用中性化后的 `trace-mixlen-formal-r1-exact-shuffled.jsonl` 规避这一点。

跑完之后的统计实现是**冻结的单一实现**（`_p3_report.py` 一类脚本），不允许每个面各算一遍。原始 CSV 与汇总 JSON 一同保存，供独立复算。

---

## 14. 故障排查

按现象查表。**先跑 `-check-config`，它能拦掉大半。**

| 现象 | 最可能的原因 | 排查动作 |
| --- | --- | --- |
| 一键脚本起来后 `/healthz` 连不上，日志停在 L3 相关行 | **L3 依赖未就绪**（见 6.2） | 起 Qdrant + embedding + reranker，或把 `l3.enabled` 改成 `false` |
| `go: command not found` | Go 不在 `PATH` | 装 Go 1.27，或设 `MAAS_GATEWAY_GO_BIN` 为绝对路径 |
| `MAAS_GATEWAY_PROJECT_ROOT 必须是绝对路径` | 环境变量设成了相对路径 | 设成绝对路径 |
| `仓库相对的 Config 不得越出项目根目录` | `-Config` 指到了仓库外 | 换仓库内的配置，或传绝对路径 |
| 构建卡住 / 超时 | 访问 `proxy.golang.org` 超时 | 设 `GOPROXY=https://goproxy.cn,direct` |
| `/readyz` 不通过 | 没有任何模型有可用候选实例 | 查 `models[].endpoints[]` 的 URL 是否真的可达；查 `/debug/instances` |
| 每次都是 `MISS`，从不 `HIT` | 请求不完全相同，或 `max_tokens` 不同 | 精确缓存的 key 是 `(system, prompt, max_tokens)` 三元组——**`max_tokens` 也在 key 里** |
| 亲和开了但零收益 | `ExtractPrefix` 的 `NormalizeMessages` 被改动 | 那是唯一的跨模块隐式字节契约，不要动 |
| 限流把正常请求拒了 | 桶容量或 QPS 设小了 | 查 `/debug/ratelimit`；`default_qps: 0` 表示不限 |
| `pwsh` 脚本无输出且退出码异常 | 只有 Windows PowerShell 5.1 | 装 PowerShell 7；**不要**为绕开而给脚本加 BOM |
| 中文路径下命令整体失败（exit 1，无输出） | 命令行里出现中文路径 | 把逻辑写进脚本文件用相对路径调用，结果 `Out-File` 到日志再读 |
| 长回答被截断 | 误设了 `WriteTimeout` | 网关刻意不设它；检查是否被反代/负载均衡加了超时 |
| `POST /admin/models` 成功但重启后没了 | **这是设计如此**（`persisted: false`） | 写进配置文件后调 `/admin/reload` |

### 排查顺序建议

```text
1. bin/gateway -config <配置> -check-config       # 配置本身对不对
2. curl /healthz                                  # 进程活没活
3. curl /readyz                                   # 有没有可用后端
4. curl /debug/instances                          # 实例信号与熔断状态
5. curl '/debug/instances?explain=<model>'        # 调度为什么这么选
6. curl /debug/cache                              # 缓存为什么没命中
7. 看网关日志头几行                                # 解析到的配置绝对路径对不对
```

---

## 15. 跨机迁移清单

换一台机器部署时按这张表过一遍。

### 不需要改的（有据可查）

| 事项 | 依据 |
| --- | --- |
| 源码路径 | 仓库 630 个文件里仅 3 个含盘符，且都是**有意保留的证据**（崩溃日志逐字引用、路径治理反例、Windows 路径单测夹具） |
| 运行时路径解析 | `cmd/gateway/main.go`：不依赖当前工作目录、不内置盘符；`-config` 以 `MAAS_GATEWAY_PROJECT_ROOT` 为基准解析 |
| Go 版本 | `go.mod` 只钉 `go 1.27` 次版本，不钉补丁号 |
| 端口 | 9001/9002/8080 都是 `127.0.0.1` 上的固定约定 |
| 构建参数 | `Dockerfile` 用 `-trimpath` 去掉本机绝对路径 |
| 启停脚本 | `deploy/start.ps1`（Windows）与 `deploy/start.sh`（Linux/macOS）各自从**自身位置**推导项目根 |

### 必须检查的

| 事项 | 做法 |
| --- | --- |
| 是否装了 Go | 交付包 `bin/` 有预编译二进制时可不装；**Git 仓库里 `bin/` 被忽略**，从 Git 克隆必须自己构建 |
| **L3 依赖** | 见 6.2。这是**唯一会让一键脚本直接起不来**的坑 |
| 端口是否被占 | 9001 / 9002 / 8080 / 8090 / 8091 / 6379 / 9090 / 3000 / 6333 / 9102 / 9103 |
| Python 3 | 分析脚本与 `tests/contract_openai_sdk.py` 需要 |
| PowerPoint / Word | 仅 `_ppt_overflow.ps1`、`_ppt_orphan.ps1`（版面门）与 `_export_pdf.ps1`（PDF 导出）需要；缺失时会显式标 SKIPPED，**不会假装通过** |
| 环境变量 | 见 6.5。至少确认 `MAAS_GATEWAY_PROJECT_ROOT` 是绝对路径 |

### 关于证据侧的驱动脚本

证据目录下的驱动脚本**多数写死了原机器的绝对路径**——它们是为原机器上的实验留痕而写的，**不保证在解包目录下开箱即用**。这一点已在证据目录的 `README.md` 中披露。

**但复算报告里的每一个数字都不需要它们**：汇总数据是自包含的 JSON，独立复算片段只用标准库。

---

## 16. 停止与清理

| 部署方式 | 停止方法 |
| --- | --- |
| `deploy/start.ps1` / `start.sh` | **`Ctrl+C`**——脚本的 `finally` / `trap` 会杀掉全部子进程，不留孤儿 |
| Docker Compose（严格 L3 编排） | `docker compose -f deploy/docker-compose.yml down`（加 `-v` 一并清数据卷） |
| Docker Compose（评审编排） | `docker compose -f deploy/docker-compose.review.yml down -v`（只回收 `routecache-review` 项目自己的资源） |
| `docker run` | `docker stop <container>`（用了 `--rm` 则自动清理） |
| 手工启动 | 逐个结束进程；Windows 可用 `Get-Process <名字> \| Stop-Process -Force` |

清理数据卷会一并删掉 Redis / Prometheus / Grafana / Qdrant 的持久化数据。

---

## 17. 相关文档

| 文档 | 内容 |
| --- | --- |
| [final-competition-runbook.md](final-competition-runbook.md) | 迁移到组委会真实推理集群的现场流程（预检、正式 A/C 对照） |
| [local-development.md](local-development.md) | 本机开发的环境变量与产物位置约定 |
| [docs/interfaces/deploy.md](../interfaces/deploy.md) | M15 部署与运行模块的接口契约 |
| [docs/interfaces/api.md](../interfaces/api.md) | M11 接入层契约：路由表、响应头、错误码的权威定义 |
| [docs/interfaces/config.md](../interfaces/config.md) | M0 配置契约：全部字段、默认值与校验语义 |
| [docs/interfaces/gateway.md](../interfaces/gateway.md) | M12 进程装配契约 |
| [docs/INTERFACES.md](../INTERFACES.md) | 模块边界总纲与八条铁律 |
| [deploy/README.md](../../deploy/README.md) | 部署资产目录说明 |
| [tests/README.md](../../tests/README.md) | 测试与验证套件 |
| [tools/README.md](../../tools/README.md) | 压测与材料工具 |
| [AGENTS.md](../../AGENTS.md) | AI agent 与自动化工具的强制入口 |

---

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | 首次编写。覆盖系统组成与端口、环境要求、三条部署路径（一键脚本 / Compose / 手工）、配置详解与 L3 启动门槛、命令行参数、七层验证、业务与运维接口用法、可观测性、压测工具、六面消融复现、故障排查表、跨机迁移清单与停止清理。 |
