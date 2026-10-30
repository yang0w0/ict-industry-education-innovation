# 可视化监控交接文档

## 1. 任务目的与边界

本任务负责把 RouteCache Gateway 已经暴露的 Prometheus 指标，以 Grafana 看板的形式用于演示和答辩。核心要回答三件事：

1. 当前请求量、首字延迟和异常情况如何；
2. 缓存是否真实命中，并减少了后端推理；
3. 后端的 GPU/显存水位、缓存命中与吞吐是否处于可接受的平衡，而非用缓存把流量压到一个拥堵实例。

本任务的范围是监控、看板、演示脚本和截图证据，**不修改网关请求主链路、调度算法、缓存算法或 Prometheus 指标口径**。当前已有 Grafana 基础看板；负责人应以完善演示和核验看板准确性为主，不需要从零开发 Web 管理后台。独立 Web 管理后台属于可选加分项，不能替代本文件所列的 Grafana 证据链。

## 2. 现有资产与负责人可修改范围

| 资产 | 位置 | 用途 |
| --- | --- | --- |
| Grafana 看板（唯一来源） | `deploy/grafana/dashboards/routecache-dashboard.json` | 已有 23 个面板；修改面板只能改此文件 |
| Grafana 自动装载配置 | `deploy/grafana/provisioning/dashboards/routecache.yml` | 容器每 30 秒扫描一次看板文件 |
| Prometheus 数据源配置 | `deploy/grafana/provisioning/datasources/prometheus.yml` | 固定数据源 UID `routecache-prom` |
| Prometheus 抓取配置 | `deploy/prometheus/prometheus.yml` | 每 15 秒抓取网关与两个 Mock 后端 |
| 演示环境编排 | `deploy/docker-compose.yml` | 网关、Redis、Mock、Prometheus、Grafana 及可选压测服务 |
| 指标契约 | `docs/interfaces/metrics.md` | 指标名、标签、单位和枚举的唯一依据 |
| 部署契约 | `docs/interfaces/deploy.md` | 端口、挂载、服务名和启动方式的唯一依据 |
| 压测器契约 | `docs/interfaces/tooling.md` | 负载参数、轨迹对照和 CSV 字段定义 |

负责人只需读写 `deploy/grafana/`、`deploy/prometheus/`、`deploy/docker-compose.yml` 及本交接文档。若要新增或改名指标，必须交由指标负责人同时修改 `internal/metrics/`、对应调用方和看板；不得在 Grafana 中自行拼造不存在的指标。

## 3. 所需软件、网络与运行条件

### 必需软件

| 软件 | 用途 | 要求 |
| --- | --- | --- |
| Docker Desktop（Windows）或 Docker Engine（Linux/macOS） | 启动完整演示环境 | 必须包含 Docker Compose v2，命令为 `docker compose` |
| 现代浏览器 | 打开 Grafana、Prometheus 和网关调试接口 | Chrome、Edge 或 Firefox 均可 |
| Git（推荐） | 查看并提交看板 JSON 的修改 | 用于团队协作，不参与运行 |

本演示环境使用容器镜像 `redis:7-alpine`、`prom/prometheus:latest` 和 `grafana/grafana:latest`。镜像由 Docker 首次启动时下载。Mock 后端模拟 vLLM 指标，因此**不需要真实 GPU、真实模型权重或真实 API Key**即可完成演示。

### 端口与资源

| 服务 | 本机地址 | 用途 |
| --- | --- | --- |
| 网关 | `http://127.0.0.1:8080` | 请求入口、`/metrics`、调试接口 |
| Grafana | `http://127.0.0.1:3000` | 正式可视化页面；匿名只读，无需登录 |
| Prometheus | `http://127.0.0.1:9090` | 核验抓取状态和临时执行 PromQL |
| Redis | 不映射到本机端口 | L2 缓存和跨副本亲和共享，仅容器网络使用 |

开始前确认本机端口 `3000`、`8080`、`9090` 未被占用，并保证 Docker 至少能使用 4 个运行容器的资源。若学校网络不能拉取镜像，应在有网络的机器预先拉取镜像或使用经批准的镜像缓存；不得修改仓库配置写入个人镜像地址。

## 4. 一键启动与健康核验

在仓库根目录执行：

```powershell
docker compose -f deploy/docker-compose.yml up --build
```

> ⚠️ **这条命令需要 L3 环境变量**：严格编排的网关用 `:?` 强制要求 7 个 `ROUTECACHE_L3_*`，
> 缺任何一项 Compose 会在插值阶段直接失败（**不是**配置写错）。
> 若只是要看看板、不需要语义缓存，用**评审编排**（L3 关闭，无需任何环境变量）：
>
> ```powershell
> docker compose -f deploy/docker-compose.review.yml --profile monitoring up -d --build --wait
> ```
>
> 注意两套编排的宿主端口不同：评审编排是网关 `18090`、Prometheus `19090`、Grafana `13000`；
> 下文 4.x 小节列出的 `8080` / `9090` / `3000` 属于严格编排。

等待 `gateway`、`prometheus`、`grafana` 处于运行状态后，在另一终端执行：

```powershell
docker compose -f deploy/docker-compose.yml ps
```

然后依次访问：

1. `http://127.0.0.1:8080/healthz`：应证明网关健康；
2. `http://127.0.0.1:9090/targets`：`routecache-gateway` 与两个 `mock-backend` target 都应为 **UP**；
3. `http://127.0.0.1:3000`：在文件夹 **RouteCache** 中打开已预装看板。

若需要一键持续产生演示流量，另开终端执行：

```powershell
docker compose -f deploy/docker-compose.yml --profile demo up
```

该 profile 会先等待网关健康、复位演示状态，然后以 30 req/s、40 秒、50% 重复请求的轨迹执行压测。它使用并发 64、预热 8 秒、`max_tokens=48`、System Prompt 重复 30 次，适合现场快速展示缓存、QPS 与 TTFT 的动态变化。

默认演示 API Key 是 `sk-docker-demo`，仅限本地容器演示。需要替换时，在启动前临时设置环境变量 `ROUTECACHE_API_KEY`，不要将真实 Key 写入 YAML、看板变量、截图或文档。

停止环境使用：

```powershell
docker compose -f deploy/docker-compose.yml down
```

只有明确需要清空 Prometheus 与 Grafana 历史数据时才使用 `down -v`；该命令会删除命名卷中的时序和 Grafana 数据。

## 5. 当前演示配置与必须记录的参数

所有答辩截图、录屏和性能结论旁必须记录以下参数，避免把不同实验条件下的曲线混在一起。

| 类别 | 当前 Compose 演示值 | 说明 |
| --- | --- | --- |
| Prometheus 抓取周期 | 15 秒 | Grafana 数据源 `timeInterval` 同为 15 秒；短于一个抓取周期的波动不可作为结论 |
| 网关指标快照周期 | 5 秒 | 实例 GPU/健康等状态由网关定期刷新 |
| 缓存 | L1 + Redis L2 启用 | Redis 256 MB，`allkeys-lru`；不要把 L1 命中和 L2 命中混为一个指标 |
| mock-a / mock-b 基础首字延迟 | 120 ms | 两个节点逐字相同，作为公平缓存对照 |
| mock-a / mock-b TPOT | 8 ms | 每输出 Token 的基础耗时 |
| 排队阈值 / 最大在途 | 16 / 200 | 决定负载—延迟曲线的拐点，禁止在同一对照中任意改动 |
| 排队斜率 / 最大排队延迟 | 30 ms / 800 ms | 影响饱和后的 TTFT |
| TPOT 批处理阈值 / 斜率 | 6 / 0.08 | 用于模拟批量增加时 TPOT 变慢 |
| 前缀缓存容量 / 命中保留比例 | 64 / 0.25 | 命中后仅保留 25% 的 prefill 延迟 |
| demo 负载 | 30 req/s，40 s，50% 重复 | 仅用于现场演示，不等价于正式竞赛成绩 |

可选的 `routing` profile 会启动 `mock-slow`，其基础首字延迟为 900 ms，用于演示调度器自动降低慢节点流量。它与“两个完全对等实例的缓存对照”是两种不同实验，不要混在同一张对比图中。

## 6. 看板要展示什么，以及如何解释

打开 RouteCache 看板后，将时间范围设为“最近 5 分钟”、自动刷新设为 5 秒或 10 秒。展示时按以下顺序讲解。

| 演示顺序 | 看板区域 / 面板 | 观察点 | 正确结论 |
| --- | --- | --- | --- |
| 1 | 服务总览：QPS、在途、5xx、背压 | 有持续请求、5xx 与拒绝不异常上升 | 网关正在工作且未因保护机制失稳 |
| 2 | 延迟：P99/P95/P50 TTFT、TPOT | 首先看 P99 TTFT；TPOT 只对流式请求有意义 | 缓存或亲和应改善首字等待，不能只看平均延迟 |
| 3 | 缓存效果：命中率、L1/L2、SingleFlight、写入 | 命中率上升，命中按 L1/L2 分层可查，并发相同请求可产生 merged | 命中减少后端重复推理；`MERGED` 也代表避免了一次额外推理 |
| 4 | 调度与负载：实例选择、在途、健康、熔断、GPU 水位 | 流量未长期压向一个忙节点；故障节点被摘除 | 缓存收益没有以牺牲系统稳定性为代价 |
| 5 | 前缀亲和与负载门控 | 原始亲和度、门控系数、调度成本 | 门控低时亲和被主动削弱，说明负载保护优先于 KV 复用 |
| 6 | 吞吐与异常 | prompt/completion tokens/s、重试、上游失败、缓存写入失败 | 输出吞吐可持续，异常计数应保持低位或为零 |

### GPU 利用率与缓存命中率的正确表述

题目中常说“GPU 利用率”，而当前指标的精确定义是 `routecache_instance_gpu_usage_ratio`：后端上报的 GPU/显存水位，值域为 **0 到 1**。例如 `0.72` 应表述为“约 72% 水位”，不能显示为 “0.72%”。

在 Mock 演示中，该值来自 Mock 提供的 vLLM 兼容指标，是**可重复的 GPU/显存负载模拟值，不是物理 GPU 的真实硬件利用率**。因此答辩时应明确说明“Mock 环境用同口径指标模拟后端 GPU/显存水位；接入真实 vLLM 后将显示真实实例上报值”。

缓存命中率采用：

```promql
sum(rate(routecache_cache_layer_hits_total[5m]))
/
clamp_min(sum(rate(routecache_cache_lookups_total[5m])), 0.001)
```

它体现的是 L1/L2 精确缓存的命中。前缀缓存的效果不能用这一个比率代替，应结合 TTFT、`routecache_affinity_raw`、`routecache_affinity_gate` 和后端 `vllm:gpu_prefix_cache_hit_rate` 共同解释。

### “实现平衡”的最小证据链

至少准备两组同负载、同输入轨迹、同后端参数的截图或导出图：

1. 对照组：缓存关闭或基线方案；
2. 优化组：缓存和前缀亲和开启。

两组都同时展示 QPS、P99 TTFT、缓存命中率、实例 GPU/显存水位、实例选择速率与错误率。只有当优化组在相同负载下表现为“命中增加、P99 TTFT 下降，同时 GPU 水位没有持续顶满、单实例在途没有失控、5xx/拒绝没有增加”时，才能表述为算力成本与吞吐的有效平衡。

正式对照实验必须使用 `loadgen` 的固定轨迹模式，不能仅用临时随机压测比较两面；轨迹可确保请求内容、顺序和计划派发时刻一致。原始 CSV 应输出到仓库外的制品目录，并在报告中记录负载参数、后端参数、预热和时间范围。

## 7. 常用 PromQL 与核验入口

以下查询可在 Prometheus 的 Graph 页面或 Grafana Explore 中执行。

| 目的 | PromQL |
| --- | --- |
| 总 QPS | `sum(rate(routecache_requests_total[1m]))` |
| P99 TTFT | `histogram_quantile(0.99, sum by (le) (rate(routecache_ttft_seconds_bucket[5m])))` |
| 缓存命中率 | `sum(rate(routecache_cache_layer_hits_total[5m])) / clamp_min(sum(rate(routecache_cache_lookups_total[5m])), 0.001)` |
| L1/L2 命中速率 | `sum by (layer) (rate(routecache_cache_layer_hits_total[5m]))` |
| 被合并的同键并发请求 | `sum(rate(routecache_cache_singleflight_merged_total[5m]))` |
| 每实例调度速率 | `sum by (backend_id) (rate(routecache_route_decisions_total[5m]))` |
| 每实例 GPU/显存水位 | `routecache_instance_gpu_usage_ratio` |
| 每实例在途 / 健康 | `routecache_instance_inflight` / `routecache_instance_healthy` |
| P99 TPOT | `histogram_quantile(0.99, sum by (le) (rate(routecache_tpot_seconds_bucket[5m])))` |

辅助 HTTP 核验接口：

| 地址 | 用途 |
| --- | --- |
| `GET /metrics` | 查看网关实际暴露的指标文本 |
| `GET /debug/instances` | 查看实例健康、熔断与在途状态 |
| `GET /debug/cache` | 查看缓存层统计，与看板缓存指标对账 |
| `GET /v1/models` | 核验当前可用模型 |

除 `/healthz` 外，调试接口应按运行配置携带授权信息。不得把 Authorization 请求头、真实业务 Key 或完整私密提示词录入日志、看板标签、截图或材料。

## 8. 已知看板核验项（交接后优先处理）

在正式答辩前，负责人必须按指标契约逐项核对看板查询。当前 JSON 中至少有两项需要重点确认：

1. `routecache_route_decisions_total` 的实例标签契约名为 `backend_id`，因此“各实例被选中的速率”应按 `backend_id` 分组；若继续按 `instance` 分组，会丢失实例维度；
2. 熔断状态的权威枚举是 `0=closed`、`1=half_open`、`2=open`。若面板标题显示成其他顺序，应修改标题，不能据此解释运行状态。

这两项只涉及看板展示，可由可视化负责人修正；不要改变指标名、标签集合或网关代码。每次修改 JSON 后等待约 30 秒让 Grafana 自动扫描，再刷新页面确认生效。

## 9. 验收清单

交接完成前，请逐项打勾：

- [ ] 使用一条 Compose 命令能启动网关、Redis、Prometheus、Grafana 和两个 Mock 后端。
- [ ] Prometheus Targets 页面中网关与两个 Mock 后端均为 UP。
- [ ] Grafana 自动出现 RouteCache 看板，无需人工导入 JSON 或手工选择数据源。
- [ ] 看板能实时显示 QPS、P99 TTFT、TPOT、缓存命中率、L1/L2 命中、SingleFlight、实例在途/健康/GPU 水位、路由分布和异常计数。
- [ ] GPU/显存水位按 0–1 比例正确格式化为百分比，并在 Mock 演示中说明其模拟性质。
- [ ] 路由分布使用 `backend_id`，熔断状态的图例/标题使用 `0=closed, 1=half_open, 2=open`。
- [ ] 至少完成一轮 demo profile 压测并留存“开始前—压测中—压测后”的截图或录屏。
- [ ] 正式结论使用同一固定轨迹的对照实验，并记录负载、预热、时间范围、缓存状态和全部后端曲线参数。
- [ ] 截图、导出的时序和 CSV 不含真实 Key、Authorization 头、完整私密提示词或个人信息。

## 10. 故障排查

| 现象 | 优先检查 | 处理方式 |
| --- | --- | --- |
| Grafana 页面没有看板 | `docker compose ... ps`、Grafana 容器日志、自动装载挂载 | 确认 `deploy/grafana/provisioning/` 与唯一 JSON 均被只读挂载；不要在容器内另存一份 JSON |
| 看板显示 No data | Prometheus `/targets`、数据源 UID | 先让 target 变为 UP；数据源 UID 必须是 `routecache-prom` |
| GPU 图一直为 0 或无数据 | 后端 `/metrics`、指标适配器配置 | 区分“真实 0”与“未采集”；未采集时不能据此声称 GPU 空闲 |
| 缓存命中率为 0 | demo 是否有重复请求、缓存是否启用、`/debug/cache` | 用 demo profile 的 50% 重复请求复验；区分 `MISS`、`BYPASS`、`DISABLED` 与 `ERROR` |
| P99 无变化 | 是否有足够 5 分钟窗口数据、是否使用流式请求 | 等待至少一个抓取周期；TTFT 的 P99 需要足够样本，TPOT 只看流式 |
| 一台实例流量长期过高 | 路由分布标签、在途、GPU、亲和门控 | 先排除面板按错标签；再结合负载门控判断是否是合理的亲和或健康摘除结果 |

## 11. 交付物

可视化负责人最终应提交：

1. 经核验的 `routecache-dashboard.json`（若确有修改）；
2. 一份 3–5 分钟答辩演示脚本，包含启动、产生流量、看缓存/延迟/GPU 水位、解释平衡的顺序；
3. 至少三张带时间范围和实验参数说明的截图：服务总览、缓存与 TTFT、实例 GPU/路由分布；
4. 正式对照实验的固定轨迹、原始 CSV 的仓库外制品位置及参数快照；
5. 本验收清单的完成记录和已知限制说明。
