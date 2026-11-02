# RouteCache 验收管理服务 0.2.0

独立 Go 1.27 标准库模块。实际发布通过 `deploy/acceptance/` 包装；不得在当前正式压测主机上构建、启动或运行本服务的测试。

在隔离 CI/机器执行 `go test ./...`、`go build -trimpath -o acceptance-manager .`。运行参数仅 `-config`，必须为 JSON 配置绝对路径。服务默认仅 loopback，远程访问用 HTTPS ingress 或 SSH 转发。API 与状态语义见 `docs/interfaces/acceptance-manager.md`。

配置例（凭据文件内容由安装器随机生成，至少 24 字符，不把 key 填进 JSON）：

```json
{
  "listen": "127.0.0.1:18781",
  "data_dir": "/var/lib/routecache-acceptance",
  "management_token_file": "/etc/routecache-acceptance/management.key",
  "gateway_key_file": "/etc/routecache-acceptance/gateway.key",
  "gateway_admin_key_file": "/etc/routecache-acceptance/gateway-admin.key",
  "gateway_url": "http://127.0.0.1:18782",
  "connector_url": "http://127.0.0.1:18781",
  "loadgen_path": "/opt/routecache-acceptance/current/bin/loadgen",
  "server_mode": "shared",
  "resource_manifest": "/etc/routecache-acceptance/resource.json",
  "max_requests": 10000,
  "max_concurrency": 200,
  "max_trace_bytes": 67108864,
  "max_task_bytes": 536870912,
  "max_history": 1000,
  "max_subscribers": 32,
  "request_timeout_seconds": 60,
  "drain_seconds": 30
}
```

示例 shared 模式只提供已存结果观察，真实/Mock/模型探测全部关闭。仅独立安装器可明确创建 dedicated 模式资源清单并启动专属网关；Mock 程序由每任务启动，不常驻复用。清单 schema 为 `dedicated-installed-v1`，包含 `resource_id,gateway_url,mode,lease_path`，Mock 另含 `mock_path,mock_url,mock_model`；`lease_path` 必须绝对路径。资源占用或未知遗留任务拒绝新启动，不可简单移除 marker 冒称已排空。

四个 Mock 预设初始值：

| 预设 | prefill ms | decode ms/工作单位 | batch threshold / slope / max |
| --- | ---: | ---: | --- |
| 轻量正常服务 | 120 | 8 | 0 / 0 / 1 |
| 较高首字延迟 | 800 | 8 | 0 / 0 / 1 |
| 慢速生成 | 120 | 40 | 0 / 0 / 1 |
| 负载退化 | 120 | 8 | 6 / 0.08 / 4 |

共同初始值：seed=20261102，输出工作单位范围 20–80，queue threshold=16、slope=40 ms、cap=1500 ms，prefix capacity=64、hit factor=0.25，max inflight=200，error/overload probability=0。高级修改仍记录预设名与全部实际参数，不把修改后的参数冒称原预设。

Mock API 使用完整 `mock_config` 对象，字段名为 `preset,seed,prefill_ms,decode_ms,tokens_min,tokens_max,batch_threshold,batch_slope,batch_max,queue_threshold,queue_slope_ms,queue_cap_ms,prefix_cache_capacity,prefix_hit_factor,max_inflight,error_rate,overload_rate`。tokens 字段为现有引擎 flag 名，产品含义是 **Mock 工作单位**。

参数界限：prefill 0–10000 ms；decode 1–1000 ms/工作单位；单位范围 1–4096 且 min≤max；batch threshold 0–200、slope 0–1、max 1–16；queue threshold 0–200、slope 0–1000 ms、cap 0–10000 ms；prefix capacity 0–4096、factor 0–1；max inflight 1–200；两类注入概率各 0–1 且和≤1；seed 为有符号 64 位整数。JSON 不接受 NaN/Infinity。

实际执行为**最多 10000 个请求或最长所选时长，先到者停止发送**；在途请求继续排空。完整输入集合会按原序循环，计划重复率可能高于原始输入的重复率。展开轨迹超过容量整体拒绝。每任务输出默认 512 MiB 门槛，达到即请求停止并将结果标记失败；在途响应仍可能产生有限尾部增长。内存中请求身份最多 100000，图点最多 3600，展示内容限前 8 个固定身份、每响应 2 MiB；统计与响应归档覆盖全部请求。达到展示采集限额明确失败，不静默截断。

输入条数不能超过安装的请求预算；预算 10 收到 11 条会整体返回 400，不创建 trace/资源锁/子进程，不增大预算或丢弃第 11 条。回放源计划若超过当前预算，同样整体拒绝且保留源文件。图点恢复可用 `after_sequence`，序列范围、截窗及未知历史均由服务端返回；历史文件读取同时受 4 MiB 与 3600 点限制。缺口用显式标记保留，不能用零值补曲线。

原始输入、SSE 响应、CSV 和逐事件归档属于私有证据；只有鉴权用户可从白名单下载。JSON report 是单独的脱敏报告。未知模型 profile 默认 off，TPOT 不可用并展示生成窗口；仅服务端已登记 `visible-logprobs-bytes-v1` 的模型会显式请求 logprobs，并逐请求核对 usage=N、真实 token bytes 的范围/长度/hash 与可见内容完全一致后给出 TPOT。数值仍是内容接收分块时序估算，不是逐 token 精确时延；不支持、缺失、reasoning/tool/audio、多 choice、计数矛盾、单 token/单内容事件都保留明确原因，不自动重发请求。Mock decode 的单位是 ms/work_unit，SSE data 事件数不能表示 token 数。

`max_concurrency` 缺省 200，新 dedicated 安装可明确设置 300；客户端服从 health 能力，旧服务缺字段时回退 200。并发 300 不提高网关准入、排队或 Mock 默认 max inflight=200，因此真实过载应保留 503/失败，而不是修改后端阈值消除失败。实际在途从 HTTP 区间统计，不用 worker 配置值代替。真实 L3 命中只来自明确 `cache_layer=L3`，累计/滚动 `cache_hits_by_layer` 与 unknown_layer_hits 分开。

模型发现失败可手动填写 ID。所有推理验证及性能请求经过独立网关；所属无 key 本地引擎直接登记专用 loopback endpoint，业务 Bearer 仅在网关前门验证，不向引擎透传。报告据实际路径记录 `manager_auth_proxy_in_path`。外部带 key API 的认证代理属于可选能力，当前 M3 契约不复制业务 Authorization，端到端鉴权未接通时明确失败、不显示可用。网关 `/admin/models` 为运行时临时注册，manager 重启后将真实连接降为待验证；网关重启后需重新接入验证。未连接模型时显示待配置。

异常恢复：保存未知任务的 `interrupted` 状态和资源 marker。管理员需要核对 `process.json`、Mock process 身份、原始账本及 OS 进程已退出后，才可将对应资源 marker 归档到恢复证据并允许新任务；没有自动解除或杀进程 API。升级和卸载先确认 health `resource_busy=false`、`reconciliation_required=false`，并检查 marker 不存在。默认保留所有配置与私有数据。

当前源码附针对性测试，不含本轮执行成功声明。应在独立 CI 运行管理层单测、打包 smoke、安装升级卸载及完整桌面流程；正式性能验收与真实模型/GPU 接入仍需专门批准的隔离环境。

本地模型使用安装者批准的 `local_model_roots` 与 `local_engine_manifest`，固定 Linux x64 llama.cpp b7626 CPU 引擎与 SHA256；发现/登记、所属进程健康、网关注册回读、网关真实流式验证分开显示。每次加载使用新缓存版本；活动任务不能停止/删除登记。停止只操作所属进程并摘除其网关映射，权重默认保留，原始引擎输出不暴露给客户端。完整 JSON 与操作契约见 M17 接口文档。

标准 D/O 通过独立 `/standard/*` API 导入 exact-byte Ed25519 签名包，复核资产/协议/runner hash、批准有效期、密钥撤销和资源身份。`standard_trusted_keys_file` 只含公钥；`standard_runner_manifest` 固定已安装的冻结协议 runner、SHA256 与资源，缺省不安装/不启用。材料 verified、安装授权、执行归账与 runner 原始 validity 分开；原始正式协议由受信 runner 执行，管理器不重定义阈值或生成 PASS。单测所属子进程 fixture 仅验证编排且明确返回 FAIL，不能作为正式 D/O 或真实模型验收证据。

可选 `system_prompt` 默认空；显式填写才形成 Mock 共享前缀场景。每条输入及系统前缀各最多 64 KiB，系统前缀计入 4 MiB 聚合预算。只在私有 configuration/trace 中保存正文，报告存前缀长度与哈希。发现接口失败也会保留 10 分钟 `discovery_id` 凭据会话；之后选择模型或手动 ID 不要求桌面留存 key，过期需重新输入。默认模型选择通过 `GET /models.default_model_id` 返回给客户端，实际测试仍指定 model。

审计通过的主动停止或排空超时可封存并导出，保留 aborted/drain_timeout 和完整失败分母，不能宣称正式通过。完整性审计失败的已退出任务可导出明确标记的诊断报告，未知数量为 null；资源 marker 保留，禁止后续启动直到人工核对。强杀或 interrupted 不升级为完成。
