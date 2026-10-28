# Deployment Assets

<!-- --- 模块边界声明 --- -->
<!-- 模块: M15 部署与运行 (deploy/)                                    -->
<!-- 接口文档: docs/interfaces/deploy.md                               -->
<!-- 生效范围: deploy/ 全目录（含 Dockerfile / compose / Prometheus / Grafana / 启动脚本） -->
<!-- 允许修改: 本目录下的编排、看板与启动脚本                          -->
<!-- 禁止修改: internal/、cmd/、services/ 里的源码；镜像构建参数若需变更， -->
<!--           改 deploy/Dockerfile 与 docker-compose.yml，不要改业务代码 -->
<!-- 注意: Mock 后端的容量参数（-queue-threshold / -max-inflight）在此目录内 -->
<!--       被 start.ps1 / start.sh / docker-compose.yml 三处引用，修改必须三处同步， -->
<!--       并与 services/mock-backend/ 的默认值保持一致（统一实验基准为 16 / 200） -->
<!-- 改接口时必须同步: docs/interfaces/deploy.md 的「对外接口」与「变更记录」 -->
<!-- --- -->

此目录保存容器编排、监控模板与一键启动脚本。

| 路径 | 用途 |
| --- | --- |
| `Dockerfile` | 多阶段构建，产出静态二进制（gateway / mock-backend / loadgen / baseline） |
| `docker-compose.yml` | 完整演示环境：网关 + 两个对等 Mock 后端 + Redis + Prometheus + Grafana |
| `start.ps1` / `start.sh` | Windows / Linux·macOS 一键启动（Mock ×2 + 网关） |
| `prometheus/prometheus.yml` | 抓取网关与 Mock 后端的指标 |
| `grafana/provisioning/` | Grafana 数据源与看板自动装载配置 |
| `grafana/dashboards/` | 看板 JSON（唯一一份，compose 直接挂载） |

## 路径规则

Compose 内的构建上下文和挂载源都相对 `deploy/docker-compose.yml` 所在目录解析，仓库换盘符或换克隆位置时无需修改变量：

```powershell
docker compose -f deploy/docker-compose.yml up --build
```

`Dockerfile` 内的 `COPY` 源路径也是构建上下文相对路径。上述写法不包含设备专属绝对路径；若从仓库根以外的位置调用，只需把 `-f` 后的文件位置传对，无需改 Compose 文件。

Windows 基础功能演示见 [demo/README.md](demo/README.md)。
