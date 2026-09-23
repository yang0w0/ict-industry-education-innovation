# 决赛现场配置与测试操作手册

本手册把 RouteCache Gateway 迁移到组委会指定的真实推理集群。它不替代赛题最终通知；模型名、模型 revision、推理后端、PPU 指标接口与副本数均以现场确认结果为准。

## 1. 配置包

| 文件 | 用途 |
| --- | --- |
| `config/final.example.yaml` | 完整优化网关，默认使用 32K 上下文、双副本、Redis L2 与前缀亲和。 |
| `config/final.nocache.example.yaml` | 关闭精确响应缓存与请求合并，用于消融。 |
| `config/final.noaffinity.example.yaml` | 关闭前缀亲和，用于消融。 |
| `tests/final-preflight.ps1` | 在正式压测前校验配置、服务可达性、模型身份和可选指标能力。 |
| `tests/final-benchmark.ps1` | 以直连后端为 Baseline，生成固定轨迹，交替运行并保存可复算证据。 |

三个 YAML 都只有示例值。现场通过 `MAAS_GATEWAY_FINAL_*` 环境变量设置模型名、后端模型名、缓存 revision、两个副本地址、Redis 地址和两类 API key；不得把这些实际值写回仓库。

`max_context` 已固定为题面要求的 32768。`max_concurrency_per_instance` 的示例值 8 不是现场最优值：应依据指定模型、引擎参数、PPU/GPU 显存和副本数标定后再修改，并在压测结果中保存该配置快照。

## 2. 现场预检

先在现场设置绝对路径的 `MAAS_GATEWAY_PROJECT_ROOT` 与仓库外的 `MAAS_GATEWAY_ARTIFACTS_ROOT`，构建 `bin/gateway.exe` 与 `bin/loadgen.exe`，再启动真实后端、Redis 和使用完整配置的网关。

运行预检时提供网关地址、直接后端地址和最终模型名。`-RequireMetrics` 用于确认网关可抓指标；只有已经确认引擎缓存指标语义后，才加 `-RequirePrefixMetric`。`-ProbeInference` 会对网关和直连端各发送一个 1-token 的流式请求，因此应在访问权限已经确认后使用。

```powershell
pwsh -File tests/final-preflight.ps1 `
  -GatewayUrl <gateway-url> `
  -DirectUrl <direct-openai-compatible-backend-url> `
  -Model <organiser-confirmed-model-name> `
  -RequireMetrics -RequirePrefixMetric -ProbeInference
```

预检输出的 `final-preflight.json` 不包含 API key，但记录模型、两个目标地址和配置 hash；应放在仓库外的产物目录，与实验材料一起保存。

## 3. 正式 A/C 对照

题面 Baseline 是不经过智能网关的直接后端调用。因此 `final-benchmark.ps1` 的 A 面直接指向官方 OpenAI 兼容后端；仓库中的 `tools/baseline` 只可作为额外的“朴素轮询”解释面，不能替代计分 Baseline。

脚本默认每面 10 分钟、50% 固定重复请求与 50% 固定随机新请求、两个轮次交替顺序，并使用同一 JSONL 轨迹。它将每面前的网关缓存和实例统计清空。真实后端的 Prefix Cache、队列和引擎状态必须由现场平台的重置方法清理，因此正式运行必须提供 `-BackendResetScript`；该脚本接收 `-Face` 和 `-Round` 两个参数，成功返回退出码 0。`-AllowWarmBackend` 仅用于调试，结果会被标记为不可计分。

`-BackendArgumentsFile` 是一份现场创建的纯文本记录，至少包括模型 revision、Tokenizer/聊天模板、推理引擎版本、PPU/GPU 与驱动、上下文、并发/批处理和 Prefix Cache 相关参数。它会被复制并以 SHA-256 记录，但不应写入密钥。

```powershell
pwsh -File tests/final-benchmark.ps1 `
  -DirectUrl <direct-openai-compatible-backend-url> `
  -GatewayUrl <gateway-url> `
  -Model <organiser-confirmed-model-name> `
  -Rate <calibrated-open-loop-rate> `
  -BackendArgumentsFile <absolute-backend-arguments-file> `
  -BackendResetScript <absolute-platform-reset-script>
```

只有每一面均零失败、零未完成、供给速率达标、派发迟到 P99 不超过 1 秒且后端冷态已重置时，JSON 的 `score_ready` 才为 `true`。结果保留 P99 TTFT、TPOT P99、TPOT 均值、吞吐、固定轨迹 hash、配置 hash、后端参数 hash、逐面 CSV 与汇总 JSON。题面没有明确 TPOT 分位口径，报告应同时呈现 TPOT P99 和均值，不能只选择有利口径。

## 4. 消融与材料边界

使用 `final.nocache.example.yaml` 与 `final.noaffinity.example.yaml` 时，必须保持模型、后端副本、速率、固定轨迹和后端参数不变。前缀亲和实验的 `PrefixPool` 必须至少为 2；单前缀无法区分每个副本自然预热与网关选点带来的收益。

报告中将精确响应 `HIT`、SingleFlight `MERGED` 和免后端推理比例分开统计。缓存回放降低的是端到端首字等待，不应写成模型 decode 加速；只有同一批真实流式生成请求的 TPOT 数据可以用来说明解码阶段变化。
