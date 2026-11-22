# Deployment Assets

<!-- --- 模块边界声明 --- -->
<!-- 模块: M15 部署与运行 (deploy/)                                    -->
<!-- 接口文档: docs/interfaces/deploy.md                               -->
<!-- 生效范围: deploy/ 全目录（含 Dockerfile / compose / Prometheus / Grafana / 启动脚本） -->
<!-- 允许修改: 本目录下的编排、看板与启动脚本                          -->
<!-- 禁止修改: internal/、cmd/、services/ 里的源码；镜像构建参数若需变更， -->
<!--           改 deploy/Dockerfile 与 docker-compose.yml，不要改业务代码 -->
<!-- 注意: Mock 后端的容量参数（-queue-threshold / -max-inflight）在此目录内 -->
<!--       被 start.ps1 / start.sh / docker-compose.yml / docker-compose.review.yml -->
<!--       四处引用，修改必须同步，并与 services/mock-backend/ 的默认值保持一致 -->
<!--       （统一实验基准为 16 / 200）                                  -->
<!-- 改接口时必须同步: docs/interfaces/deploy.md 的「对外接口」与「变更记录」 -->
<!-- --- -->

此目录保存容器编排、监控模板与一键启动脚本。

| 路径 | 用途 |
| --- | --- |
| `Dockerfile` | 多阶段构建，产出静态二进制（gateway / mock-backend / loadgen / baseline） |
| `docker-compose.review.yml` | **评审默认入口**：网关 + 两个对等 Mock + Redis，L3 关闭 |
| `review.cmd` / `review.ps1` / `review.sh` | 评审一键启动：检查 Docker、构建、等待健康与就绪、显示地址；Windows 双击入口自动打开浏览器 |
| `docker-compose.yml` | 严格 L3 部署：L3=enforce，强制注入 L3 依赖；另有 routing / demo / l3 profile |
| `start.ps1` / `start.sh` | Windows / Linux·macOS 本地启动（Mock ×2 + 网关，不经容器） |
| `prometheus/prometheus.yml` | 抓取网关与 Mock 后端的指标 |
| `grafana/provisioning/` | Grafana 数据源与看板自动装载配置 |
| `grafana/dashboards/` | 看板 JSON（唯一一份，compose 直接挂载） |
| `l3-dev.env` | 本机 L3 演示用的环境变量取值（不是密钥） |

---

## 一、评审默认入口（Mock 功能演示，L3 关闭）

> **Mock 功能演示，L3 关闭。**
> 后端是 M13 的仿真服务，返回的正文是**仿真输出**，不是任何真实模型的推理结果；
> 响应耗时是 Mock 的仿真时延，**不得当作真实模型性能**。
> 本入口**默认不下载** Embedding / Reranker 模型，也不需要 GPU。

### 1. 前置依赖

| 依赖 | 要求 |
| --- | --- |
| Docker Engine / Docker Desktop | 含 **Compose v2**（命令是 `docker compose`，不是 `docker-compose`） |
| 可用磁盘 | 镜像与构建缓存约 1 GB 量级（首次构建需拉取 `golang:1.27-alpine` 与 `alpine:3.20`） |
| 网络 | 首次构建需要访问镜像仓库与 Go 模块代理（构建参数默认走 `https://goproxy.cn,direct`） |
| 端口 | 宿主 `18090`（网关）；开启监控 profile 时另需 `19090`、`13000` |
| GPU / 真实模型 / Redis（宿主） | **不需要**。编排自带一个 Redis 容器 |

### 2. 启动（从仓库根执行）

Windows 双击 `deploy/review.cmd`，或执行下列命令；Linux / macOS 使用 Shell 入口：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/review.ps1 -OpenBrowser
```

```bash
sh deploy/review.sh
```

脚本从自身位置定位编排，支持从任意目录调用。Windows 在 Docker 引擎未运行时会尝试启动已安装的 Docker Desktop；首次构建需联网。全部容器健康且 `/readyz` 返回 200 后才显示网关地址 `http://127.0.0.1:18090` 与 OpenAI `base_url` `http://127.0.0.1:18090/v1`。浏览器打开无需鉴权的 `/healthz`；网关提供 API，没有网页首页。双击入口保留窗口，失败时显示排查命令并返回非零码。关闭窗口后容器继续运行。

停止：`powershell -NoProfile -ExecutionPolicy Bypass -File deploy/review.ps1 -Stop`，或使用下文的 Compose 停止命令。Windows 入口使用系统自带 Windows PowerShell，无需另装 PowerShell 7。

也可直接运行 Compose：

```bash
docker compose -f deploy/docker-compose.review.yml up -d --build --wait
```

`--wait` 会等到所有服务的健康检查通过才返回；任一服务起不来时命令以非零码退出，
**不会**出现"打印了全部就绪但其实没起来"的情况。失败原因看：

```bash
docker compose -f deploy/docker-compose.review.yml ps
docker compose -f deploy/docker-compose.review.yml logs gateway
```

### 3. 启动的服务与访问地址

| 服务 | 容器内 | 宿主访问地址 | 说明 |
| --- | --- | --- | --- |
| `gateway` | `0.0.0.0:8080` | <http://127.0.0.1:18090> | 网关 |
| `mock-a` | `0.0.0.0:9001` | 不映射到宿主 | 仿真后端，参数与 `mock-b` 逐字相同 |
| `mock-b` | `0.0.0.0:9001` | 不映射到宿主 | 仿真后端 |
| `redis` | `6379` | 不映射到宿主 | L2 缓存（跨进程共享） |

可选监控（**默认不启动**，需要看板时显式开启）：

```bash
docker compose -f deploy/docker-compose.review.yml --profile monitoring up -d --build --wait
# Prometheus http://127.0.0.1:19090    Grafana http://127.0.0.1:13000（匿名只读，看板已预装）
```

### 4. 演示鉴权方式

| 用途 | 密钥 | 说明 |
| --- | --- | --- |
| 业务接口 `/v1/*` | `sk-review-demo` | `Authorization: Bearer REDACTED` |
| 管理接口 `/admin/*` | `sk-review-admin-only` | 与业务密钥**分离**；用业务密钥调 `/admin/*` 返回 403 `admin_forbidden` |
| 诊断只读视图 `/debug/cache` `/debug/instances` 等 | `sk-review-demo`（业务密钥） | 见下方「已知偏差」 |
| 诊断写操作（`?action=reset`）与 `/debug/pprof/*` | `sk-review-admin-only`（管理密钥） | 与实现一致，不在该偏差范围内 |

两个密钥都是**演示占位值**，写在 `config/config.review.yaml` 里，可被环境变量
`ROUTECACHE_REVIEW_API_KEY` / `ROUTECACHE_REVIEW_ADMIN_KEY` 覆盖。
它们不是真实密钥，也不适用于共享或生产部署。

> **已知偏差（D13）**：`docs/interfaces/api.md` 的路由表把 `/debug/instances`、`/debug/cache`、
> `/debug/affinity`、`/debug/ratelimit` 写成"管理密钥"，但当前实现里这些**只读视图**走**业务密钥**
> （用管理密钥调用返回 401）。⚠️ 别把它扩大成"所有 `/debug/*` 都用业务密钥"：写操作
> （`?action=reset`）与 `/debug/pprof/*` 走的是**管理密钥**，与契约一致；`/admin/*` 也认管理密钥。
> 仓库自带的 `demo` profile 也是用业务密钥调只读诊断面的，说明这是既有行为。本轮只登记、未改 M11 实现。

### 5. 最小验证请求

一条命令跑完 6 类验证（健康、鉴权失败、模型列表、非流式 chat、流式 chat、缓存命中证据）：

```powershell
pwsh -File tests/review-smoke.ps1
```

或手工发一条非流式请求：

```bash
curl -sS -X POST http://127.0.0.1:18090/v1/chat/completions \
  -H 'Authorization: Bearer REDACTED' \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5-14b-instruct","messages":[{"role":"user","content":"你好"}],"temperature":0,"max_tokens":32}'
```

手工发一条流式请求（观察 SSE）：

```bash
curl -N -sS -X POST http://127.0.0.1:18090/v1/chat/completions \
  -H 'Authorization: Bearer REDACTED' \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5-14b-instruct","messages":[{"role":"user","content":"你好"}],"temperature":0,"max_tokens":32,"stream":true}'
```

### 6. 查看日志

```bash
docker compose -f deploy/docker-compose.review.yml logs -f gateway
docker compose -f deploy/docker-compose.review.yml logs -f mock-a
```

### 7. 停止

```bash
docker compose -f deploy/docker-compose.review.yml down -v
```

`down` 只回收**本项目**（项目名 `routecache-review`）自己的容器、网络与卷，
不会影响 `routecache-gateway` 项目的任何资源。
`-v` 额外删除本项目的匿名卷；不加 `-v` 时数据卷保留。

### 8. 默认启用 / 需要额外步骤

| 能力 | 默认评审入口 | 说明 |
| --- | --- | --- |
| 网关接入与 OpenAI 兼容 | ✅ 启用 | `/v1/chat/completions`、`/v1/models` |
| 智能路由（两阶段动态调度） | ✅ 启用 | 两个对等 Mock 之间选点 |
| **L1 进程内缓存** | ✅ 启用 | 精确命中 |
| **L2 跨进程缓存（Redis）** | ✅ 启用 | 编排自带 Redis，命中层是真实共享层 |
| 前缀亲和 | ✅ 启用 | Mock 带前缀 KV 复用参数，可观察亲和目录 |
| 限流（429 演示） | ✅ 启用 | 租户 `limit-demo`：qps 3 / burst 2 |
| 指标 `/metrics` | ✅ 启用 | 监控 profile 下可被 Prometheus 抓取 |
| Prometheus / Grafana | ⭕ 可选 | `--profile monitoring` |
| **L3 语义缓存** | ❌ **关闭** | 见下一节；默认入口不下载任何语义模型 |
| 真实模型推理 | ❌ 不包含 | 本入口只有 Mock 仿真输出 |

---

## 二、显式 L3 入口（需要额外依赖，未默认开启）

> ⚠️ **本节流程本轮只做了静态核对，没有在本机实际启动验证**（语义模型需要联网下载，
> 成本高且与默认评审入口无关）。凡标「未验证」处均为此。

### 1. 会发生什么

| 项目 | 值 |
| --- | --- |
| 需要下载的模型 | `BAAI/bge-small-zh-v1.5`（Embedding，**512 维**）与 `BAAI/bge-reranker-base`（Reranker） |
| 模型服务 | Hugging Face TEI **CPU** 镜像 `cpu-1.9`（不是 GPU） |
| 向量库 | Qdrant `v1.15.1`，collection 名 `routecache-l3-dev`，**向量维度 512**，距离 Cosine |
| 网络 | 首次启动需访问 Hugging Face 下载模型（国内网络可能需要镜像或预热） |
| 磁盘 | 模型权重落在两个具名卷里（`l3-embedding-models` / `l3-reranker-models`），量级为百 MB～GB |
| 内存 | 两个 CPU 推理服务常驻，内存占用显著高于默认入口 |

**Embedding 模型、向量维度与 Reranker 的对应关系不能混**：
`bge-small-zh-v1.5` 决定 512 维，collection 必须是 512 维；
`bge-reranker-base` 只负责 Top-N 交叉重排，不产生向量。
换 Embedding 模型就必须换维度并重建 collection，否则网关启动探针会直接失败。

TEI 用的是 CPU 镜像，只用于**正确性与 L3 命中验证**，
**不得用它的性能数据申报成绩**（见 `docs/interfaces/deploy.md`）。

### 2. 宿主机地址 vs Compose 内部地址

| 对象 | Compose 内部地址（容器间用） | 宿主机地址（本机 curl 用） |
| --- | --- | --- |
| Embedding | `http://remote-host.invalid:80/v1/embeddings` | <http://127.0.0.1:18081> |
| Reranker | `http://remote-host.invalid:80/rerank` | <http://127.0.0.1:18082> |
| Qdrant | `http://qdrant:6333` | <http://127.0.0.1:6333> |

`deploy/l3-dev.env` 里写的是**内部地址**（网关容器按它访问）；
宿主机自查用右列。**容器里不能用 127.0.0.1 指代别的容器**。

### 3. 启动顺序：先依赖与 collection，再启动网关

```bash
# 第 1 步：只起 L3 依赖与一次性建集合任务（此时网关还没起）
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 \
  up -d qdrant l3-embedding l3-reranker l3-init

# 第 2 步：确认依赖与 collection 真的就绪（这一步不能跳）
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 ps
curl -fsS http://127.0.0.1:6333/collections/routecache-l3-dev
curl -fsS http://127.0.0.1:18081/health
curl -fsS http://127.0.0.1:18082/health

# 第 3 步：确认就绪后才启动网关
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 \
  up -d --build --wait gateway
```

**为什么必须分两步**：网关在监听前会调用 M8 的 `ProbeSemantic`，
用固定探针校验 Embedding、Qdrant collection 与 Reranker，
任一未就绪就**退出码 1 拒绝监听**（`启动失败: L3 依赖就绪检查失败: ...`），
不会"静默降级后假装 L3 已启用"。先起依赖再起网关，就是为了让这一步探针第一次就通过。

**collection 契约**：`l3-init` 只在 collection 不存在时创建（512 维 / Cosine）；
**已存在时只校验、不删除也不重建**——维度不符会明确报错退出，交由人工判断。
不要用 `down -v` 去"修"一个维度不对的 collection，那会连同已有数据一起删掉。

### 4. 功能冒烟与性能验收分开

| 目的 | 做法 | 能得出什么 |
| --- | --- | --- |
| **功能冒烟** | 启动后发带 `X-Cache-Status` / `X-Cache-Layer` 的请求，检查 L3 语义命中确实出现 | L3 链路可用（Embedding → Qdrant → Reranker → 门控 → 回放） |
| **性能验收** | 独立的压测流程与协议（见 `tests/` 下对应脚本） | 性能数字 |

**功能冒烟的命中不等于性能达标**；反过来，CPU 镜像上的时延也不能代表真机。
两者必须分别陈述，不得混用。

### 5. 停止

```bash
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 down
```

---

## 三、本地启动（不经容器，Windows / Linux·macOS）

```powershell
pwsh -File deploy/start.ps1                                  # Windows
bash deploy/start.sh                                          # Linux / macOS
```

两条脚本都用 `config/config.dev.yaml`（**L3 开着**）。本机没有语义缓存依赖时，
网关会在监听前失败并打印 `L3 依赖就绪检查失败`。只想看 Mock 功能演示，用评审配置：

```powershell
pwsh -File deploy/start.ps1 -Config config/config.review.yaml
```

脚本会把 Mock 地址与 L2 驱动写进环境变量（`ROUTECACHE_REVIEW_MOCK_A_URL` /
`_B_URL` / `_L2_DRIVER=memory`），因此评审配置在本地也能直接跑通。

## 四、各启动入口的 Mock 参数（互不相同，数据不可混用）

| 入口 | `mock-a` | `mock-b` | 说明 |
| --- | --- | --- | --- |
| `deploy/docker-compose.review.yml` | `120 / 8` | `120 / 8` | **两个逐字相同**的节点（对照实验的公平前提） |
| `deploy/docker-compose.yml`（`mock-a` / `mock-b`） | `120 / 8` | `120 / 8` | 同上，另有 `mock-slow`（900 / 8）在 `routing` profile |
| `deploy/start.ps1` / `start.sh` | `120 / 8` | `260 / 14` | **一快一慢**，用于观察调度器降权 |

格式为 `base-latency-ms / tpot-ms`；三处的 `queue-threshold` / `max-inflight` 统一为
`16 / 200`（仓库统一实验基准，见 `docs/interfaces/mock-backend.md`）。
两个编排的 Mock 还带 `-queue-slope-ms 30`、`-max-queue-delay-ms 800`、
`-tpot-batch-threshold 6`、`-tpot-batch-slope 0.08`、
`-prefix-cache-capacity 64`、`-prefix-cache-hit-factor 0.25`；
两个本地启动脚本**不传**后四项（本地路径不跑批处理与前缀 KV 实验）。

> 早期 README 写"两个 Mock 参数一致，start.ps1 会自动这样配"——**这是错的**：
> `start.ps1` / `start.sh` 起的是一快一慢两个节点。已按上表更正。

---

## 五、路径规则

Compose 内的构建上下文和挂载源都相对 `deploy/docker-compose*.yml` 所在目录解析，
仓库换盘符或换克隆位置时无需修改变量：

```bash
docker compose -f deploy/docker-compose.review.yml up -d --build --wait
```

`Dockerfile` 内的 `COPY` 源路径也是构建上下文相对路径。上述写法不包含设备专属绝对路径；
若从仓库根以外的位置调用，只需把 `-f` 后的文件位置传对，无需改 Compose 文件。

镜像里只有三份脱敏配置：`config.example.yaml`、`config.docker.yaml`、`config.review.yaml`。
它们都只含占位符与演示密钥，**不含任何真实密钥或本机路径**。
