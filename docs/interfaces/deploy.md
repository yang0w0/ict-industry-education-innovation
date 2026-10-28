# 接口文档 · M15 部署与运行

## 职责与边界

负责把可执行程序变成**可复现的运行环境**：镜像、编排、监控模板、一键启动脚本。

它定义了「改完怎么生效」——这是 agent 最容易搞错的事。因此本模块的契约重点是**端口、服务名、挂载与参数**，而不是代码。

| 路径 | 允许读写 |
| --- | --- |
| `deploy/Dockerfile`、`docker-compose.yml`、`start.ps1`、`start.sh`、`README.md` | ✅ 本模块 |
| `deploy/prometheus/`、`deploy/grafana/` | ✅ 本模块（但看板引用的指标名属 M2，改名必须两边同步） |
| `cmd/`、`services/`、`tools/` | ❌ 被构建的对象 |
| `config/config.docker.yaml` | ❌ 属 M0（本模块只挂载它） |
| `internal/` | ❌ 完全不涉及 |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### Dockerfile

| 属性 | 值 |
| --- | --- |
| 构建阶段 | `golang:1.27-alpine AS builder` |
| 运行阶段 | `alpine:3.20` |
| 构建方式 | 静态二进制，`-trimpath -ldflags "-s -w"` |
| 产出二进制 | `/out/gateway`、`/out/mock-backend`、`/out/loadgen`、`/out/baseline` |
| 默认入口 | `ENTRYPOINT ["/app/gateway"]`，`CMD ["-config", "/app/config/config.example.yaml", "-listen", "0.0.0.0:8080"]` |
| 健康检查 | `wget -qO- http://127.0.0.1:8080/healthz` |

**同一个镜像承载四种二进制**（通过 `entrypoint` 覆盖切换），例如 compose 里 mock 服务用 `entrypoint: ["/app/mock-backend"]`。

`COPY` 源路径是 Docker 构建上下文相对路径。Compose 的 `build.context: ..` 以 `deploy/docker-compose.yml` 为基准指向仓库根，因此不需要把任何设备专属绝对路径写入文件或环境变量。

### docker-compose 服务与端口

| 服务 | 端口 | 作用 |
| --- | --- | --- |
| `redis` | 6379 | L2 缓存与亲和跨副本共享 |
| `gateway` | **8080** | 网关 |
| `mock-a` | 9001（容器内） | Mock 后端（快节点） |
| `mock-b` | 9001（容器内） | Mock 后端 |
| `mock-slow` | 9001（容器内） | Mock 后端（慢节点） |
| `prometheus` | 9090 | 抓取指标 |
| `grafana` | 3000 | 看板 |
| `demo-loadgen` | — | 演示用压测 |
| `qdrant`（`l3` profile） | 6333 | L3 语义缓存的本地向量库；数据保存在具名卷 `qdrant-l3-data` |
| `l3-embedding`（`l3` profile） | 18081 | TEI CPU Embedding 服务，固定镜像 `cpu-1.9` 与模型 `BAAI/bge-small-zh-v1.5` |
| `l3-reranker`（`l3` profile） | 18082 | TEI CPU Reranker 服务，固定镜像 `cpu-1.9` 与模型 `BAAI/bge-reranker-base` |
| `l3-init`（`l3` profile） | — | 一次性创建维度为 512 的 `routecache-l3-dev` collection |

**网关在 compose 中的启动参数**：`-config /app/config/config.docker.yaml -listen 0.0.0.0:8080`。

### 本地 L3 验证 profile

`config/config.dev.yaml` 的 L3 默认使用本机 `127.0.0.1:6333` / `18081` / `18082`。
先启动依赖，再启动本地 Mock 与网关：

```text
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 up -d qdrant l3-embedding l3-reranker l3-init
pwsh -File deploy/start.ps1 -GatewayPort 18080
```

首次启动会下载两个模型；TEI 使用 CPU 镜像，只用于正确性与 L3 命中验证，**不得用它的性能数据申报决赛成绩**。网关的启动探针会校验 Embedding、Qdrant collection/向量维度及 Reranker，任一未就绪时都拒绝监听。

**三个 Mock 服务的容量参数统一为 `queue-threshold=16` / `max-inflight=200`**；代码默认值、本地启动器与初赛压测使用相同口径，保证曲线可比较。

### 监控配置

| 路径 | 作用 |
| --- | --- |
| `deploy/prometheus/prometheus.yml` | 抓取网关与 Mock 后端的指标 |
| `deploy/grafana/provisioning/datasources/prometheus.yml` | 数据源自动装载 |
| `deploy/grafana/provisioning/dashboards/routecache.yml` | 看板自动装载 |
| `deploy/grafana/dashboards/routecache-dashboard.json` | 看板 JSON（**唯一一份**，compose 直接挂载） |

⚠️ **看板 JSON 直接引用 M2 的指标名**。改动 M2 的指标名或标签必须同步改这里，否则看板会静默变空（Prometheus 不会报错，面板只是没有数据）。

`deploy/grafana/dashboards/routecache-dashboard.json` 引用 `routecache_instance_gpu_usage_ratio`，名称与 0~1 的比例值域一致。

主机监控档 deploy/prometheus/prometheus.host.yml 抓取 host.docker.internal:18080。启动主机网关时显式传入 -listen 0.0.0.0:18080；该档用于 L1/L2 Mock 消融监控，不能作为 L3 验收。原 8280 端口可能落入 Windows 保留范围。

### 一键启动脚本

| 脚本 | 平台 | 行为 |
| --- | --- | --- |
| `deploy/start.ps1` | Windows | 起 Mock ×2 + 网关 |
| `deploy/start.sh` | Linux / macOS | 同上 |

两个脚本都会在使用前检查路径来源：显式设置的 `MAAS_GATEWAY_PROJECT_ROOT`、`MAAS_GATEWAY_ARTIFACTS_ROOT` 和 `MAAS_GATEWAY_GO_BIN` 必须本来就是绝对路径；配置文件参数可为绝对路径，也可为仓库相对路径，后者一律相对项目根解析并禁止越界。Windows 启动器通过 `ProcessStartInfo.ArgumentList` 传参，项目根目录、配置文件路径包含空格时不会被拆分。

两者的参数口径一致（用于保持「同一实验在两个平台可比」）：

| 节点 | 参数 |
| --- | --- |
| `mock-a`（快） | `-base-latency-ms 120 -tpot-ms 8 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200` |
| `mock-b`（慢） | `-base-latency-ms 260 -tpot-ms 14 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200` |

本地脚本显式传入这两个容量参数，不依赖代码默认值。

**端口变量**：脚本用变量（`$MockAPort` / `$MockBPort` / `$GatewayPort`，`MOCK_A_PORT` / `MOCK_B_PORT` / `GATEWAY_PORT`）定义端口，避免硬编码散落。

### 环境变量契约

Compose 内的构建上下文和挂载源使用相对 Compose 文件位置的仓库路径，不要求设置项目根变量。以下环境变量只在覆盖脚本自动发现结果或引用项目外资源时使用：

| 变量 | 用途 |
| --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | 仓库根目录（可选覆盖；设置时必须为绝对路径） |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | 日志、报告与压测产物根目录（可选） |
| `MAAS_GATEWAY_CONFIG_PATH` | 本机私有配置（可选） |
| `MAAS_GATEWAY_GO_BIN` | Go 不在 PATH 时指向 `go.exe`（可选） |
| `MAAS_GATEWAY_LLAMA_EXE` / `MAAS_GATEWAY_LLAMA_MODEL` | 真机相位的引擎与模型（可选） |
| `ROUTECACHE_L3_*` | Docker L3 的知识版本、Embedding、Qdrant 与 Reranker 参数；使用 `deploy/l3-dev.env` 提供本地开发值 |

```powershell
docker compose --env-file deploy/l3-dev.env -f deploy/docker-compose.yml --profile l3 up --build
```

仓库内不会记录盘符、用户名或某次克隆位置。若从仓库根以外调用，可为 `-f` 传入当前设备上的 Compose 文件位置；文件内部仍保持可移植相对路径。

### 产物落点

| 产物 | 位置 |
| --- | --- |
| 编译后的二进制 | 仓库内被忽略的 `bin/`（由 `start.ps1` 使用） |
| 压测原始数据 | 由 `-out-dir` 或 `MAAS_GATEWAY_ARTIFACTS_ROOT` 决定，**仓库外优先** |
| 交付材料 | `docs/deliverables/`（由 M14 的脚本生成） |
| Prometheus / Grafana 数据 | 具名卷 `prometheus-data` / `grafana-data` |

**原始大文件不入 Git**（见 `../governance/project-standards.md`）。

## 禁止事项

1. **不得把真实密钥或本机路径写进 `deploy/`。** 环境模板只放占位符。CI 会扫描 `.yml` / `.yaml` / `.json` / `.ps1` / `.sh` 里的盘符路径。
2. **不得改指标名而不改看板。** 见上文。
3. **不得改服务名或端口而不更新 `README.md` 与 `tests/`。** 脚本按端口连接。
4. **不得删掉 Grafana 看板的自动装载配置。** 没有它看板不会出现在 Grafana 里，而症状只是「面板是空的」。
5. **不得在 `Dockerfile` 里把 `COPY` 源路径改成绝对路径。** Docker 规范不允许，且 `deploy/README.md` 已说明这是唯一合理的例外。
6. **不得让 `start.ps1` 与 `start.sh` 的参数口径不一致。** 两者存在的意义就是「同一实验跨平台可比」。
7. **不得只改一处 Mock 容量参数。** 代码默认值、Compose、本地启动器和压测脚本必须同次更新。
8. **不得把构建产物（`bin/`、`output/`）提交进仓库。**

越界时应怎么办：需要新增一个服务（例如向量库）→ 这是 M15 单模块改动，在本文档「变更记录」登记并更新服务/端口表。**若新增服务需要新的配置项**，那是 M0 的改动，走铁律 4。

## 变更记录

| 日期 | 变更 |
| 2026-09-30 | 主机 Prometheus 抓取端口改为 18080，避开 Windows 保留的 8198–8297；主机网关使用命令行 listen 覆盖，不改 M0 配置。 |
| --- | --- |
| 2026-09-28 | 修复 Docker L3 环境变量拼写漂移：Compose、L3 环境模板和容器配置统一使用 `ROUTECACHE_L3_*`。完整 Compose 启动命令现在显式携带 `deploy/l3-dev.env` 与 `l3` profile，避免网关因必填 L3 参数缺失而循环重启。 |
| 2026-09-28 | 明确 `l3` profile 只是本机启动方式可选；ECHO-32 本身是最终必选能力。profile 用于本机 L3 Enforce 正确性验证，不进入默认性能演示。 |
| 2026-09-22 | 修复 D7、D11：GPU 看板改用 `instance_gpu_usage_ratio`；Mock 容量参数在代码、Compose、两套本地启动器与初赛压测统一为 16 / 200。 |
| 2026-09-22 | Compose 的构建上下文和只读配置挂载改为相对 Compose 文件位置的仓库路径，取消 `MAAS_GATEWAY_PROJECT_ROOT` 的必填要求，换盘符或换克隆位置时无需修改环境变量。 |
| 2026-09-22 | 一键启动脚本先验证项目外环境变量的原始值为绝对路径；配置文件参数允许基于项目根的仓库相对路径；`start.ps1` 改用 `ProcessStartInfo.ArgumentList` 传递参数，修复中文、空格及不同盘符项目路径下 `-config` 被拆分的问题；提示的验证命令改为绝对路径。 |
| 2026-09-20 | 首次编写。冻结契约：`Dockerfile` 的两阶段构建、四种二进制产出与默认入口/CMD；compose 的 8 个服务与端口（网关 8080 / Prometheus 9090 / Grafana 3000 / Redis 6379 / Mock 9001）；prometheus 与 grafana 的自动装载路径、看板 JSON 为唯一一份；`start.ps1` / `start.sh` 的节点参数口径（快 120/8、慢 260/14）；6 个 `MAAS_GATEWAY_*` 环境变量；产物落点与「原始大文件不入 Git」。 |
