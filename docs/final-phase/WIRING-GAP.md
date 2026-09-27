<!--
  本目录是「最终收口阶段」的交付文档与证据报告（入库副本）。
  为遵守仓库跨设备路径规范（AGENTS.md 铁律 7 / docs/governance/path-and-naming-standard.md），
  入库副本做了**声明式路径替换**；逐字原件保留在实验工作区（不在仓库内）。占位符含义：
      <WORKSPACE>  本机项目工作区根目录
      <HOME>       本机用户目录
      <MODELS>     GGUF 模型所在目录
      <ABS>        其它本机绝对路径前缀
  只替换路径前缀文本；**数字、结论、判据、代码行号一律未改**。
-->
# WIRING-GAP.md — M0 → M12 接线缺口审计（只读）

**审计对象**：`<WORKSPACE>\ict-industry-education-innovation-develop`（Go MaaS 网关，17 模块 M0..M16）
**审计范围**：M0 `internal/config/config.go`、M12 `cmd/gateway/main.go`、M7 `internal/routing/`、M8 `internal/cache/`、`config/*.yaml`
**审计性质**：**静态、只读**。本次审计**未在仓库内写入/格式化/删除任何字节**（未跑 `go build` / `go test` / `go vet` / `gofmt`；只用了 `Get-Content`、`Select-String`、`Get-ChildItem` 与 grep 工具）。所有辅助脚本写在仓库外的 `<WORKSPACE>\tools\l3\_b14\`。
**本文件位置**：`<WORKSPACE>\tools\l3\_b14\WIRING-GAP.md`（仓库外）

> **读取时点**：全部证据读取于 2026-09-27 06:20–06:40 之间。核对时点各文件状态：
> `cmd/gateway/main.go` 40,898 B / `internal/config/config.go` 111,147 B / `config/config.example.yaml` 06:16:17 —— **审计期间未变**；
> 但 `internal/api/server.go` 与 `internal/api/projection.go` 在 06:30–06:40 之间**被其它 agent 改动过**（本审计全程只读）。
> 因此 §4 的插入点一律用**唯一文本锚点**（不用行号）；§2 的行号是 `main.go` 在 40,898 B 版本下的行号，重跑 `Select-String` 即可对齐。

## 方法（可复现）

1. **M0 侧**：解析 `internal/config/config.go` 中 `RoutingConfig` 及其全部嵌套 struct（递归），得到 **116 个叶子字段**（含 `yaml` 标签、Go 字段路径、行号、默认值注释）。
2. **M12 侧**：对每个叶子字段检查 `cmd/gateway/main.go` 全文是否出现 **`cfg.Routing.<字段路径>`** 连续字符串（M12 全部用 Go 字段名读写，不出现 YAML 标签字面量，因此"标签是否出现"必须用字段路径判定；两者不一致处已在 §1 逐条说明）。
3. **护符模式**：正则 `if\s+(v\s*:=\s*)?cfg\.Routing\S*\s*;\s*v\s*>\s*0\s*\{` 与 `if\s+cfg\.Routing\S*\s*>\s*0\s*\{` 枚举全部 `> 0` 护符（66 处）。
4. **M7 默认值**：抽取 `internal/routing` 下全部 `Default*Config()` / `Default*` 常量（非测试文件）。
5. **M7 兜底**：抽取 `internal/routing` 下全部 `func normalize*Config(`（13 个）——这是判断"0 到底被谁吃掉"的关键第二层。
6. **归因**：搜索 `<WORKSPACE>\tools\l3\_work\*\PATCH.md`（7 份，共 ~1.4 MB）中每个 `diff --git a/... b/...` 段内**新增的 `+` 行**，按文件归类。**用 grep/Select-String，未整文件通读。**

一条复现命令（PowerShell）：

```powershell
Select-String -Path 'cmd\gateway\main.go' -Pattern 'if\s+(v\s*:=\s*)?cfg\.Routing\S*\s*;\s*v\s*>\s*0\s*\{'
Select-String -Path 'internal\config\config.go' -Pattern 'yaml:"'          # 116 个 Routing 叶子标签
Select-String -Path 'internal\routing\*.go' -Pattern '^func normalize\w+\(' # 13 个兜底函数
```

---

## 0. 先纠正一个前提：这五股补丁**基本没有动 M0**

任务背景说"五股补丁向 M0 添加了新配置键（signals 14 键 + 1 常量、admit 7 键、l3 13 键）"。逐股核对 PATCH.md 的 `diff --git` 文件清单后，事实是：

| 补丁流 | 是否改了 `internal/config/config.go` | 新增配置键的实际落点 | 是否已合并进树 |
| --- | --- | --- | --- |
| `l3-m8` | **是**（`+111` 行，其中 15 行含 `yaml:"`） | `cache.l3.*`（**不是 `routing.*`**） | 是（`internal/cache/semantic_stage1.go` 存在） |
| `m7-signals` | **否**（0 行） | `internal/routing/scheduler.go` 的 `Config.ServiceCurve ServiceCurveConfig`（**14 个字段、全部无 yaml 标签**）+ `servicecurve.go` 的 `DefaultServiceCurve*` 常量 | 是（`servicecurve.go` 71 KB 存在） |
| `m7-admit` | **否**（0 行） | `internal/routing/knee.go` 的 `KneeConfig`（6 个**带 yaml 标签**的字段）+ `admission.go` 的 `AdmissionConfig.Knee KneeConfig \`yaml:"knee"\`` = 7 键 | 是（`knee.go` 存在） |
| `m7-control` | 否 | 只改 M7 内部结构与观测视图（`prefix_benefit.go`、`control.go`） | 是 |
| `m11-project` | 否 | 只改 `internal/api`、`internal/metrics` | 是 |
| `m7-affinity` | 否 | 只改 `internal/routing` | 是 |
| `prefix-aware` | 否 | 应为 `internal/routing/prefix_aware.go` | **未合并**（文件不存在） |

**结论先行**：`m7-signals` / `m7-admit` 的 21 个"新配置键"**从来没有写进 M0**。它们只存在于 M7 自己的 struct（有 yaml 标签或没有），而**唯一被 YAML 解码的结构只有 `config.Config`**（`config.Load` 用 `yaml.NewDecoder(...).KnownFields(true)` 只解到 `Config`）。因此这些键不是"配了但没接线"，而是**根本没有键可配**——详见 §1B。

判定依据（可复现）：

```powershell
# 每份 PATCH.md 里，只有 l3-m8 在 internal/config/config.go 段内新增过 yaml 标签
Select-String -Path '<WORKSPACE>\tools\l3\_work\*\PATCH.md' -Pattern '^\+.*yaml:"'   # 15 行，全部来自 l3-m8
# M0 里根本没有 service_curve / knee / window_samples / redispatch 这些键
Select-String -Path 'internal\config\config.go' -Pattern 'WindowSamples|KneeFallback|DefaultStreams|RequestFactor|Redispatch'
# → 0 匹配
```

---

## §1 Dead keys（M0 有它，M12 从不读它）

### §1A 字面结论（严格按"YAML 标签从未出现在 main.go"这一判据）

遍历 `RoutingConfig` 全部叶子字段 **116 个**，用 `cfg.Routing.<字段路径>` 连续字符串判定 M12 是否读取：

| yaml key | Go 字段路径 | 类型 | 代码里的默认值 | 它控制什么（取自其文档注释） | 疑似由哪股补丁加入 |
| --- | --- | --- | --- | --- | --- |
| `routing.progress.chunk_interval` | `Routing.Progress.ChunkInterval` | `int` | **16**（默认值在 M11：`internal/api/server.go` `progressSettings()` 的 `chunkInterval, intervalMS = 16, 500`） | 「每多少个输出增量块更新一次进度（取先到者）」（config.go 注释：`// ChunkInterval 是每多少个输出增量块更新一次进度（取先到者）。`） | unknown（M0 里没有它的 patch 归属；不在五股补丁的任何 `internal/config/config.go` 新增行中） |
| `routing.progress.interval_ms` | `Routing.Progress.IntervalMS` | `int` | **500**（同上，M11 侧默认） | 「进度更新的最长间隔（毫秒）」 | unknown（同上） |

**但这两个键不是死键——它们在 M11 有活的消费者。** 证据（`internal/api/server.go`，`progressSettings()`）：

```go
	if v := cfg.Routing.Progress.ChunkInterval; v > 0 {
		chunkInterval = v
	}
	if v := cfg.Routing.Progress.IntervalMS; v > 0 {
		intervalMS = v
	}
```

M11 通过 `cfg := s.cfg.Load()` 拿到的是**同一份 `*config.Config`**（M12 在 `main.go` 里执行 `handler := api.New(cfg, logger, adapter, ...)`，把整个 `cfg` 交出去），所以 `routing.progress.*` 的接线责任在 M11 而不在 M12。**M12 不读它是对的，不是缺陷。**

还有一个机械扫描的假阳性需要点明：

| yaml key | Go 字段路径 | 为什么不是死键 |
| --- | --- | --- |
| `routing.strategy` | `Routing.Strategy` | main.go 里确实没有 `cfg.Routing.Strategy` 字面量，但 `sc.Strategy = cfg.RoutingStrategy()`（M0 的收敛方法，`func (c *Config) RoutingStrategy() string` 内部读 `c.Routing.Strategy`）。**它是活的。** |

> **§1A 结论：`routing.*` 段里真正"M0 有、无人读"的键 = 0 个。** 这是一个否定结果，但它是可用的：它证明"合并报告说这些功能不可调参"的原因**不在 `routing.*` 的 M12 抄写上**（那一段的 116 个字段里 114 个被 M12 明确读取，另 2 个由 M11 读取）。缺口在别处，见 §1B。

### §1B 真正的死键（三个族，共 38 个键）

#### 族 A：M0 **有**键、`config.example.yaml` **写了**键、M12 **从不读**（= 任务描述里"功能可用但不可调参"的准确形态）

来源：`l3-m8`（13 键，补丁 `internal/config/config.go` 段 `+111` 行；起 `SemanticCacheConfig`，`internal/config/config.go` 中 `// Stage1 是 L3 第一阶段（纯本地候选规划，零网络）的参数。`）

| yaml key | Go 字段路径 | 类型 | 代码里的默认值（M8） | 它控制什么 | 疑似由哪股补丁加入 |
| --- | --- | --- | --- | --- | --- |
| `cache.l3.stage1.enabled` | `Cache.L3.Stage1.Enabled` | `*bool` | `&true`（`DefaultStage1Options()`：`enabled := true`） | 第一阶段本地候选规划的总开关；显式 false = 单阶段消融基线 | l3-m8 |
| `cache.l3.stage1.local_budget_us` | `Cache.L3.Stage1.LocalBudgetUS` | `int` | 2000 µs（`LocalBudget: 2 * time.Millisecond`） | 本地计算预算，超预算即升级到第二阶段 | l3-m8 |
| `cache.l3.stage1.index_refresh_ms` | `Cache.L3.Stage1.IndexRefreshMS` | `int` | 30000 ms | 本地索引新鲜度窗口 / 多副本可见性上界 | l3-m8 |
| `cache.l3.stage1.index_max_entries` | `Cache.L3.Stage1.IndexMaxEntries` | `int` | 10000 | 本地索引条目上限（0 → 沿用 `max_entries`） | l3-m8 |
| `cache.l3.stage1.posting_fanout` | `Cache.L3.Stage1.PostingFanout` | `int` | 64 | 关键词候选集上限，超过即升级到第二阶段 | l3-m8 |
| `cache.l3.stage1.repeat_miss_ttl_ms` | `Cache.L3.Stage1.RepeatMissTTLMS` | `int` | **0（默认关闭）** | 「同一围栏 + 同一问题刚判过不命中」的负缓存时长 | l3-m8 |
| `cache.l3.stage1.repeat_miss_capacity` | `Cache.L3.Stage1.RepeatMissCapacity` | `int` | 4096 | 负缓存容量 | l3-m8 |
| `cache.l3.max_concurrent_queries` | `Cache.L3.MaxConcurrentQueries` | `int` | 16（`DefaultSemanticTuning()`） | L3 查询并发上限（防把 embedding/重排打爆） | l3-m8 |
| `cache.l3.acquire_timeout_ms` | `Cache.L3.AcquireTimeoutMS` | `int` | 2 ms（`AcquireTimeout: 2 * time.Millisecond`） | 等一个 L3 并发槽位的上限；拿不到立即回源 | l3-m8 |
| `cache.l3.min_stage2_budget_ms` | `Cache.L3.MinStage2BudgetMS` | `int` | 20 ms（`MinStage2Budget: 20 * time.Millisecond`） | 进入第二阶段前要求的客户端剩余 deadline | l3-m8 |
| `cache.l3.fp_sample_capacity` | `Cache.L3.FPSampleCapacity` | `int` | 64 | false positive 脱敏样本环容量 | l3-m8 |
| `cache.l3.breaker.failure_threshold` | `Cache.L3.Breaker.FailureThreshold` | `int` | 5（`DefaultSemanticBreakerOptions()`） | L3 依赖熔断：连续失败多少次打开 | l3-m8 |
| `cache.l3.breaker.open_ms` | `Cache.L3.Breaker.OpenMS` | `int` | 3000 ms（`Open: 3 * time.Second`） | L3 依赖熔断打开时长 | l3-m8 |

**证据（M12 侧确无读取）**：`main.go` 里 `cache.SemanticOptions{...}` 字面量（锚点行 `cacheOpts.Semantic = &cache.SemanticOptions{`）只填了 `Enabled/Mode/KnowledgeRevision/ContextWindowTokens/ChunkTokens/ChunkOverlapTokens/DenseCandidates/SparseCandidates/FusedCandidates/RerankCandidates/QueryBudget/ProfileQueueCapacity/MaxEntries/TTL/ShadowSampleRatio/Score/Embedding/Reranker/VectorStore` 共 19 项，而 `cache.SemanticOptions` 有 **20** 个字段，未填的两个正是 `Stage1 Stage1Options` 与 `Tuning SemanticTuningOptions`（`internal/cache/semantic.go`: `// Stage1 配置 L3 第一阶段（本地候选规划）。...`）。这 13 个键全部落在这两个字段里。

```powershell
Select-String -Path 'cmd\gateway\main.go' -Pattern 'Stage1|MaxConcurrentQueries|AcquireTimeoutMS|MinStage2BudgetMS|FPSampleCapacity|Cache\.L3\.Breaker'
# → 0 匹配（main.go 里的 "Breaker" 命中全部是 cfg.BreakerSettings() / registry.BreakerConfig，与 cache.l3.breaker 无关）
```

#### 族 B：M0 **没有**键、M7 有字段、M12 从不赋值（"连键都不存在"——比"不可调参"更严重）

**B1. `m7-signals`：`routing.service_curve.*`（14 键）**

| 键（文档/代码里使用的名字） | Go 字段路径 | 类型 | 代码里的默认值 | 它控制什么 | 疑似由哪股补丁加入 |
| --- | --- | --- | --- | --- | --- |
| `routing.service_curve.window_samples` | `routing.Config.ServiceCurve.WindowSamples` | `int` | 64 | 每个 {后端 × 输出档位} 单元格保留的样本数 | m7-signals |
| `routing.service_curve.window_ttl_ms` | `…WindowTTLMS` | `int` | 60000 | 样本保鲜期（0 = 不过期） | m7-signals |
| `routing.service_curve.min_samples` | `…MinSamples` | `int` | 8 | 置信度门槛 | m7-signals |
| `routing.service_curve.knee_tolerance` | `…KneeTolerance` | `float64` | 0.10 | 拐点判据的相对余量 | m7-signals |
| `routing.service_curve.knee_slope_default` | `…KneeSlopeDefault` | `float64` | 0.08 | 样本不足时的放大斜率 | m7-signals |
| `routing.service_curve.knee_fallback_streams` | `…KneeFallbackStreams` | `float64` | 6.0（0 = 复用 `amplification_guard.knee_inflight`） | 在线估计不可用时的拐点并发 | m7-signals |
| `routing.service_curve.max_amplification` | `…MaxAmplification` | `float64` | 4.0 | 放大系数上限 | m7-signals |
| `routing.service_curve.ttft_budget_ratio` | `…TTFTBudgetRatio` | `float64` | 0.70 | TTFT 预算比例（相对按档基线） | m7-signals |
| `routing.service_curve.tpot_budget_ratio` | `…TPOTBudgetRatio` | `float64` | 0.80 | TPOT 预算比例 | m7-signals |
| `routing.service_curve.gateway_dispatch_overhead_ms` | `…GatewayDispatchOverheadMS` | `float64` | **0（= 不建模）** | 网关派发固定开销，计入 predicted_ttft | m7-signals |
| `routing.service_curve.baseline_ttft_p99_ms` | `…BaselineTTFTP99MS` | `map[string]float64` | `{}`（空 = 三级回退） | 按输出档位的 TTFT P99 基线 | m7-signals |
| `routing.service_curve.baseline_pure_tpot_p99_ms` | `…BaselinePureTPOTP99MS` | `map[string]float64` | `{}` | 按输出档位的纯 decode TPOT P99 基线 | m7-signals |
| `routing.service_curve.baseline_warmup_samples` | `…BaselineWarmupSamples` | `int` | 32 | 冻结按档基线所需样本数 | m7-signals |
| `routing.service_curve.tie_epsilon` | `…TieEpsilon` | `float64` | 0.02（0 = 沿用 `routing.tie_epsilon`） | service_curve 模式下的 tie 阈值 | m7-signals |

**四处证据，每一处都可单独证伪这个功能**：

1. **M0 无键**：`config.go` 中 `ServiceCurve|WindowSamples|KneeFallback|BaselineTTFTP99` → 0 匹配。
2. **M12 无赋值**：`Select-String -Path 'cmd\gateway\main.go' -Pattern 'ServiceCurve'` → 0 匹配；`sc := routing.DefaultConfig()` 之后的全部 `sc.X = ...` 里没有 `sc.ServiceCurve`（且 M7 的 `DefaultConfig()` **本身也没填** `ServiceCurve`，见 §4 注）。
3. **开关也关着**：唯一的开关是 `routing.strategy: service_curve`，而 **M0 的 `Validate` 会拒绝这个取值**——

   ```go
   	switch c.Routing.Strategy {
   	case "", RoutingStrategyWeightedCost, RoutingStrategyEstimatedCompletion,
   		RoutingStrategyCapacityAware:
   	default:
   		errs = append(errs, fmt.Errorf(
   			"routing.strategy 取值非法: %q（可选 %q / %q / %q）", ...))
   	}
   ```

   `RoutingStrategyServiceCurve` 这个常量在 M0 里**不存在**（`M7` 里叫 `StrategyServiceCurve = "service_curve"`，`internal/routing/servicecurve.go`）。所以配 `strategy: service_curve` **启动即失败**，而不是静默回落。
4. **文档却在推销它**：`internal/routing/servicecurve.go` 的注释写着「基线来自配置（`routing.service_curve.baseline_*`）」，`docs/interfaces/routing.md` 里出现 `routing.service_curve.`（前缀）。即**文档承诺了一组不存在的键**。

**B2. `m7-admit`：`routing.admission.knee.*`（7 键 = 6 字段 + `knee` 块本身）**

| 键 | Go 字段路径 | 类型 | 代码里的默认值 | 它控制什么 | 疑似由哪股补丁加入 |
| --- | --- | --- | --- | --- | --- |
| `routing.admission.knee` | `routing.AdmissionConfig.Knee` | `KneeConfig` | `DefaultKneeConfig()` | knee 准入参数块（挂在 `routing.admission` 之下） | m7-admit |
| `routing.admission.knee.enabled` | `…Knee.Enabled` | `bool` | **false** | knee 路径的显式开关 | m7-admit |
| `routing.admission.knee.default_streams` | `…Knee.DefaultStreams` | `int64` | 4（`DefaultKneeDefaultStreams`） | 样本不足时使用的解码流下界 | m7-admit |
| `routing.admission.knee.min_streams` | `…Knee.MinStreams` | `int64` | 2（受 `MinKneeStreamFloor` 收敛） | 槽位地板 | m7-admit |
| `routing.admission.knee.min_samples` | `…Knee.MinSamples` | `int64` | 5 | 「在线拐点可用」的最小样本数 | m7-admit |
| `routing.admission.knee.request_factor` | `…Knee.RequestFactor` | `int64` | 2 | 请求数预算相对 knee 的倍数 | m7-admit |
| `routing.admission.knee.tokens_per_stream` | `…Knee.TokensPerStream` | `int64` | 2048 | 每条解码流的预计 Token 工作量 | m7-admit |

证据：`main.go` 的 admission 段（`adm := routing.DefaultAdmissionConfig()` 到 `sc.Admission = adm`）只写了 `Enabled` / `Default`（5 字段）/ `Overrides` / `Fallback`，**没有 `adm.Knee = ...`**；`Select-String -Path 'cmd\gateway\main.go' -Pattern '\.Knee'` 只命中 `cfg.Routing.AmplificationGuard.KneeInflight`（另一个键）。M0 里也没有 `knee` 键（`Select-String -Path 'internal\config\config.go' -Pattern 'knee'` 只命中 `amplification_guard.KneeInflight` 的注释）。

**并且它还有第二个独立阻断点**：knee 的自动接管靠 `NewScheduler` 里的类型断言

```go
	if ks, ok := any(reg).(KneeSource); ok {
		s.kneeSource = ks
	}
```

而 `internal/registry`（M4）**没有实现 `KneeConcurrency(model, instanceID string) (int64, int64, bool)`**（`Select-String -Path 'internal\registry\*.go' -Pattern 'KneeConcurrency|KneeSource'` → 0 匹配；唯一实现是测试里的 `fakeKneeSource`）。M7 自己的注释承认了这一点：「断言失败（**今天就是这种情况**）⇒ kneeSource 为 nil ⇒ knee 路径在 `routing.admission.enabled` 打开且显式配置 `knee.enabled: true` 之前完全不生效」。而 `knee.enabled` **既没有 M0 键、也没有 M12 接线** ⇒ **knee 特性在出厂二进制里是彻底的死代码：两个入口都被堵死。**

**B3. `m7-admit`：`routing.queue.max_redispatch_attempts`（1 键）**

| 键 | Go 字段路径 | 类型 | 代码里的默认值 | 它控制什么 | 疑似由哪股补丁加入 |
| --- | --- | --- | --- | --- | --- |
| `routing.queue.max_redispatch_attempts` | `routing.QueueConfig.MaxRedispatchAttempts` | `int` | 3（`DefaultQueueMaxRedispatchAttempts`） | 队列内「原子复检 + 选点」的次数上限 | m7-admit |

M0 的 `RoutingQueueConf` 有 9 个键，**没有这一个**（`Select-String -Path 'internal\config\config.go','config\config.example.yaml' -Pattern 'redispatch'` → 0 匹配）；`main.go` 的 queue 段也没有它。而 `docs/interfaces/routing.md` 里 `routing.queue.max_redispatch_attempts` 出现 **2 次**（其中一次写明「不超过 `routing.queue.max_redispatch_attempts`」「默认 3」）。**文档写了一个不存在的键。**

#### 族 C：M7 有字段、M0 从来没有键、也非五股补丁新增（3 键）

| 键 | Go 字段路径 | 类型 | 代码里的默认值 | 它控制什么 | 疑似由哪股补丁加入 |
| --- | --- | --- | --- | --- | --- |
| `routing.exploration_bonus` | `routing.Config.ExplorationBonus` | `float64` | **0.02**（`DefaultConfig()` 里 `ExplorationBonus: 0.02`） | 给「长时间未被选中的实例」的探索奖励，打破失宠闭环 | unknown（M7 既有字段，不在五股补丁任何 `+` 行中） |
| `routing.context_safety_margin_tokens` | `routing.Config.ContextSafetyMarginTokens` | `int` | **128** | 上下文容量判断的安全余量（覆盖输出 + 模板开销） | unknown |
| `routing.context_hard_ratio` | `routing.Config.ContextHardRatio` | `float64` | **0.90** | 上下文硬过滤阈值（相对 `max_context` 的比例） | unknown |

`config.go` 里检索 `ExplorationBonus|ContextSafetyMargin|ContextHardRatio` → **0 匹配**；`main.go` 里检索 `sc.ExplorationBonus|sc.ContextSafetyMarginTokens|sc.ContextHardRatio` → **0 匹配**（`DefaultConfig()` 填了值，之后无人覆盖）。

### §1 汇总

| 族 | 描述 | 键数 | 其中"既不可调参、也无文档 YAML" |
| --- | --- | --- | --- |
| §1A | M0 有键、M12 不读（`routing.*`） | 2（**且都由 M11 读取 → 实为 0 个死键**） | 0 |
| 族 A | M0 有键 + example YAML 写了键 + M12 不读（`cache.l3.*`） | **13** | 0（example.yaml 写了；capacity.yaml 没写） |
| 族 B | M0 **没有**键，M7 有字段，M12 不赋值 | **22**（14 + 7 + 1） | 22 |
| 族 C | M7 既有字段，M0 从来没有键 | **3** | 3 |
| **合计真正死键** | | **38** | **25** |

---

## §2 `v > 0` 陷阱，分类

`main.go` 里 `cfg.Routing.*` 的 `> 0` 护符共 **66 处**（正则见 §0）。下表逐条给出：护符所在行、配置键、目标字段（M7 struct 字段）、**目标字段的代码默认值**（取自 M7 `Default*Config()`，非注释）、0 是否是合法取值、理由。

**判定规则（明确写出来，便于复核）**：
- **yes** = 0 是该参数**有意义的运行点**，且与运行时默认值**不同** ⇒ 配 0 会被静默丢弃、实验实际跑的是默认值。
- **unknown** = 0 是有可能被实验者选中的端点，但文档既未承认也未排除。
- **no** = 0 落在该参数的合法定义域之外（比值 / 归一化分母 / 除数 / 计数下界），"未配置"是它唯一的读法。
- **可执行集合 = yes + unknown = 26 个键。**

| line | config key | target field | default | 0 legit? | reason |
| --- | --- | --- | --- | --- | --- |
| 489 | `routing.max_concurrency_per_instance` | `sc.MaxConcurrencyPerInstance` | 64 | **yes** | M7 `Config` 注释明写「0 表示不限制」，消费端 `scheduler.go` 就是 `if maxConc > 0 && inflight >= maxConc` ⇒ 0 在 M7 是有效语义；**M7 无兜底**（`grep 'MaxConcurrencyPerInstance <='` 无匹配）⇒ M12 是唯一阻断者。**保证陷阱。** |
| 492 | `routing.ttft_normalize_ms` | `sc.TTFTNormalizeMS` | 3000 | no | 归一化分母；M7 `NewScheduler` 也把 `<= 0` 收敛成 3000 |
| 495 | `routing.queue_normalize` | `sc.QueueNormalize` | 16 | no | 同上 |
| 501 | `routing.tpot_normalize_ms` | `sc.TPOTNormalizeMS` | 50 | no | 同上 |
| 504 | `routing.decode_queue_normalize` | `sc.DecodeQueueNormalize` | 16 | no | 同上 |
| 507 | `routing.decode_tokens_normalize` | `sc.DecodeTokensNormalize` | 2048 | no | 同上 |
| 510 | `routing.tie_epsilon` | `sc.TieEpsilon` | 0.02 | **yes** | 0 = 「取消同分随机打散」（选点变确定性）是有意义的消融；M7 `scheduler.go` 另有 `if cfg.TieEpsilon <= 0 { cfg.TieEpsilon = 0.02 }` ⇒ **双重阻断** |
| 531 | `routing.estimate.decode_capacity` | `sc.DecodeCapacity` | 4.0 | no | 并行 decode 流数；0 会让预计排队时间发散 |
| 534 | `routing.estimate.default_output_tokens` | `sc.DefaultOutputTokens` | 256 | no | Token 计数；0 使长请求被估成免费 |
| 537 | `routing.estimate.max_tokens_scan_bytes` | `sc.MaxTokensScanBytes` | 262144 | **unknown** | 0 = 「干脆不解析请求体，一律用 default_output_tokens」，是可做的消融；文档只说 0 = 未配置 |
| 548 | `routing.overload.token_budget_per_instance` | `oc.TokenBudgetPerInstance` | 16384 | **unknown** | 0 可以被读成「不限预算」——`routing.admission.default.max_inflight_tokens` 的 0 正是"不限制"且**是无条件传递的**；同一个配置文件里两种"0"含义相反 |
| 551 | `routing.overload.enter_ratio` | `oc.EnterRatio` | 0.80 | no | 比值 |
| 554 | `routing.overload.exit_ratio` | `oc.ExitRatio` | 0.60 | no | 比值 |
| 557 | `routing.overload.congest_enter_ratio` | `oc.CongestEnterRatio` | 0.50 | no | 比值 |
| 560 | `routing.overload.congest_exit_ratio` | `oc.CongestExitRatio` | 0.35 | no | 比值 |
| 563 | `routing.overload.congested_max_output_tokens` | `oc.CongestedMaxOutputTokens` | 256 | **unknown** | 0 = 「拥塞态一条都不接」是可能的实验（硬关闭拥塞档） |
| 566 | `routing.overload.decode_queue_threshold` | `oc.DecodeQueueThreshold` | 16 | no | 0 会让任何非空队列都算过载 |
| 569 | `routing.overload.tpot_median_ratio` | `oc.TPOTMedianRatio` | 1.50 | no | 倍数阈值 |
| 572 | `routing.overload.tpot_median_exit_ratio` | `oc.TPOTMedianExitRatio` | 1.20 | no | 倍数阈值 |
| 575 | `routing.overload.tpot_worsen_windows` | `oc.TPOTWorsenWindows` | 3 | **unknown** | 0 = 「第一个窗口就算恶化」（取消连续要求）是合法消融 |
| 578 | `routing.overload.kv_cache_threshold` | `oc.KVCacheThreshold` | 0.90 | no | 比例 |
| 581 | `routing.overload.kv_cache_exit_ratio` | `oc.KVCacheExitRatio` | 0.70 | no | 比例 |
| 597 | `routing.output_pools.short_max_tokens` | `pool.ShortMaxTokens` | 128 | **unknown** | 0 = 「取消短档」（档位塌陷消融）；M7 `normalizeOutputPoolConfig` 会把 `<=0` 收敛回 128 |
| 600 | `routing.output_pools.medium_max_tokens` | `pool.MediumMaxTokens` | 256 | **unknown** | 同上 |
| 603 | `routing.output_pools.xlong_min_tokens` | `pool.XLongMinTokens` | 1024 | **unknown** | 0 = 「所有请求都算超长档」是可做的消融 |
| 623 | `routing.output_pools.xlong.token_budget_per_instance` | `pool.XLongTokenBudgetPerInstance` | 0（= 沿用 `overload.token_budget_per_instance`） | no | **这个 `> 0` 是正确的**：0 的语义就是"沿用通用预算"，护符恰好实现它。（副作用：**"超长档不限预算"无法表达**。） |
| 635 | `routing.affinity_override.reduce_ratio` | `ao.ReduceRatio` | 1.2 | no | 倍数阈值 |
| 638 | `routing.affinity_override.break_ratio` | `ao.BreakRatio` | 1.5 | no | 倍数阈值 |
| 641 | `routing.affinity_override.floor_factor` | `ao.FloorFactor` | 0.2 | **yes** | 定义域 [0,1]，0 是"降权区间下端系数 = 0"这一自然扫描端点；M0 注释把 0 保留给"未配置"并指向 `break_ratio`，但**扫描 `floor_factor ∈ {0,0.2,0.5,1.0}` 的实验者会看到 0 与 0.2 结果完全相同**，从而错判"这个参数低端没作用"。M7 `normalizeAffinityOverrideConfig` 也把 `<=0` → 0.2 ⇒ **双重阻断** |
| 652 | `routing.queue.short_capacity` | `qc.ShortCapacity` | 256 | **unknown** | 0 = 「短队列容量 0」；`queue.enabled:false` 是更干净的等价开关。M7 兜底 `<=0` → 256 |
| 655 | `routing.queue.long_capacity` | `qc.LongCapacity` | 64 | **unknown** | 同上 |
| 658 | `routing.queue.long_reserved_share` | `qc.LongReservedShare` | 0.2 | **yes** | 0 = 「不给长请求任何保底份额」正是这个机制本身的消融对照；M0 注释说 0 = 未配置，M7 兜底 `<= 0 → 0.2` ⇒ **双重阻断** |
| 661 | `routing.queue.max_wait_ms` | `qc.MaxWaitMS` | 2000 | **unknown** | 0 = 「一秒都不等」（≈ 关闭队列）。M7 兜底 `<=0` → 2000 |
| 664 | `routing.queue.retry_interval_ms` | `qc.RetryIntervalMS` | 50 | **yes** | 0 = 「放行节流关掉」——M7 该字段存在的唯一理由就是防止"一次容量释放唤醒全部等待者"，所以"关掉节流"是最自然的对照实验。M7 兜底 `<=0` → 50 ⇒ **双重阻断** |
| 685 | `routing.capacity.queue_weight` | `cc.QueueWeight` | 1.0 | **yes** | 0 = 「work 里丢掉等待中请求这一项」＝项级关闭；与 `beta_p95_tpot` / `gamma_queue_wait` / `uncertainty_weight` 的"0 = 关闭"完全同构（后三者 0 就是默认值）。M7 `normalizeCapacityConfig` 有**专门一个 `if c.QueueWeight == 0 { c.QueueWeight = d.QueueWeight }`** ⇒ **双重阻断，且 M7 的兜底是刻意为之的** |
| 688 | `routing.capacity.token_weight` | `cc.TokenWeight` | 1.0 | **yes** | 同 685（M7 同样有 `if c.TokenWeight == 0 { → 1.0 }`）⇒ **双重阻断** |
| 691 | `routing.capacity.target_tokens` | `cc.TargetTokens` | 2048 | no | 归一化分母 |
| 694 | `routing.capacity.kv_penalty_slope` | `cc.KVPenaltySlope` | 1.0 | **yes** | **M0 的注释自己就承认 0 有意义**：「0 = 用 M7 默认 1.0；**配成 0 想要表达"不惩罚"**时请把 `kv_pressure_threshold` 也留 0」，而 `> 0` 护符让"不惩罚"永远无法表达。M7 只把 `< 0` 收敛 ⇒ **M12 是唯一阻断者，改一行即可生效** |
| 700 | `routing.capacity.kv_pressure_exit_threshold` | `cc.KVPressureExitThreshold` | 0.80 | no | 比例 |
| 703 | `routing.capacity.throughput_alpha` | `cc.ThroughputAlpha` | 0.2 | **unknown** | 0 = 吞吐估计冻结（EWMA 关闭）；M7 把 `<=0` 收敛 ⇒ 双重阻断 |
| 706 | `routing.capacity.throughput_ttl_ms` | `cc.ThroughputTTLMS` | 10000 | no | M0 注释明确指示「"永不过期"请用一个很大的正数表达」，0 不是合法取值 |
| 709 | `routing.capacity.min_throughput` | `cc.MinThroughput` | 1.0 | no | 防除零下界 |
| 727 | `routing.capacity.beta_p95_tpot` | `cc.BetaP95TPOT` | **0（关闭）** | no | 默认值本身就是 0 且 0 的含义就是"该项关闭" ⇒ 配 0 与默认逐位相同，**无观察到的陷阱**（见下方"默认 0 + `> 0`"专表） |
| 730 | `routing.capacity.p95_tpot_normalize_ms` | `cc.P95TPOTNormalizeMS` | 50 | no | 归一化分母 |
| 733 | `routing.capacity.gamma_queue_wait` | `cc.GammaQueueWait` | **0（关闭）** | no | 同 727 |
| 736 | `routing.capacity.queue_wait_normalize_ms` | `cc.QueueWaitNormalizeMS` | 1000 | no | 归一化分母 |
| 739 | `routing.capacity.uncertainty_weight` | `cc.UncertaintyWeight` | **0（关闭）** | no | 同 727 |
| 780 | `routing.fair_share.quantum` | `fs.Quantum` | 1.0 | no | 赤字补充基准；0 = 永不补充 |
| 800 | `routing.adaptive.min_slots` | `ac.MinSlots` | 1 | no | 0 槽位 = 永不接单；M7 兜底 `<=0` → 1 |
| 803 | `routing.adaptive.max_slots` | `ac.MaxSlots` | 64 | no | 槽位数上界；0 无意义 |
| 806 | `routing.adaptive.initial_slots` | `ac.InitialSlots` | **0 → 取 `MinSlots`** | no | 目标默认值就是 0，配 0 与默认**逐位相同**；M7 `normalizeAdaptiveConfig` 也把 `<=0` → `MinSlots` ⇒ 无观察到陷阱（见专表） |
| 809 | `routing.adaptive.decrease_factor` | `ac.DecreaseFactor` | 0.5 | no | 必须严格落在 (0,1)；0 = 槽位塌陷到 0，不是"不降" |
| 812 | `routing.adaptive.increase_step` | `ac.IncreaseStep` | 1 | **unknown** | 0 = 「只降不升」的 AIMD 非对称消融；M7 兜底 `<=0` → 1 ⇒ 双重阻断 |
| 815 | `routing.adaptive.cooldown_ms` | `ac.CooldownMS` | 5000 | **unknown** | 0 = 「取消冷却」（震荡上界）是可做的对照；M7 只收敛 `< 0` ⇒ **M12 是唯一阻断者** |
| 818 | `routing.adaptive.worsen_windows` | `ac.WorsenWindows` | 3 | **unknown** | 0 = 单窗口即降 |
| 829 | `routing.adaptive.target_utilization` | `ac.TargetUtilization` | 0.80 | no | 仅诊断/报告，且 0 比例无意义 |
| 832 | `routing.adaptive.tail_alpha` | `ac.TailAlpha` | 0.3 | no | 0 = 平滑冻结；必须落在 (0,1] |
| 839 | `routing.tail_guard.trigger_ratio` | `tg.TriggerRatio` | 0.85 | no | 倍数阈值 |
| 842 | `routing.tail_guard.recovery_ratio` | `tg.RecoveryRatio` | 0.70 | no | 倍数阈值 |
| 845 | `routing.tail_guard.worsen_windows` | `tg.WorsenWindows` | 3 | **unknown** | 0 = 取消"连续 N 窗口"要求 |
| 848 | `routing.tail_guard.hold_ms` | `tg.HoldMS` | 10000 | **yes** | 0 = 「不设最短保持」——**M0 注释描述的正好是 0 的那个反事实**：「没有它，一次瞬时抖动会在下一个窗口就退出保护」。M7 侧 `normalizeTailGuardConfig` 只收敛 `< 0`，而 `heldLongEnough := now.Sub(st.guardSince) >= time.Duration(tg.HoldMS)*time.Millisecond` 在 0 下恒为真 ⇒ **M12 是唯一阻断者，改一行即可生效** |
| 857 | `routing.amplification_guard.knee_inflight` | `ag.KneeInflight` | 6 | no | 0 = 「任何并发都已越拐点」；M7 兜底 `<=0` → 6 |
| 860 | `routing.amplification_guard.trigger_ratio` | `ag.TriggerRatio` | 0.85 | no | 倍数阈值 |
| 863 | `routing.amplification_guard.recovery_ratio` | `ag.RecoveryRatio` | 0.70 | no | 倍数阈值 |
| 866 | `routing.amplification_guard.worsen_windows` | `ag.WorsenWindows` | 3 | **unknown** | 0 = 取消连续窗口要求 |
| 869 | `routing.amplification_guard.hold_ms` | `ag.HoldMS` | 10000 | **yes** | 同 848（`control.go` 里 `now.Sub(st.ampSince) >= time.Duration(ag.HoldMS)*time.Millisecond` 同一形态）⇒ **M12 是唯一阻断者，改一行即可生效** |

### §2.1 可执行集合（yes + unknown，共 **26** 个键）

**yes（10）**：`routing.max_concurrency_per_instance`(489)、`routing.tie_epsilon`(510)、`routing.affinity_override.floor_factor`(641)、`routing.queue.long_reserved_share`(658)、`routing.queue.retry_interval_ms`(664)、`routing.capacity.queue_weight`(685)、`routing.capacity.token_weight`(688)、`routing.capacity.kv_penalty_slope`(694)、`routing.tail_guard.hold_ms`(848)、`routing.amplification_guard.hold_ms`(869)。

**unknown（16）**：`estimate.max_tokens_scan_bytes`(537)、`overload.token_budget_per_instance`(548)、`overload.congested_max_output_tokens`(563)、`overload.tpot_worsen_windows`(575)、`output_pools.short_max_tokens`(597)、`output_pools.medium_max_tokens`(600)、`output_pools.xlong_min_tokens`(603)、`queue.short_capacity`(652)、`queue.long_capacity`(655)、`queue.max_wait_ms`(661)、`capacity.throughput_alpha`(703)、`adaptive.increase_step`(812)、`adaptive.cooldown_ms`(815)、`adaptive.worsen_windows`(818)、`tail_guard.worsen_windows`(845)、`amplification_guard.worsen_windows`(866)。

### §2.2 分两级破坏的"yes"键（**只改 M12 不够**）

| config key | M12 护符 | M7 兜底（`internal/routing`） | 只改 M12 的结果 |
| --- | --- | --- | --- |
| `routing.tie_epsilon` | `> 0` | `scheduler.go` `if cfg.TieEpsilon <= 0 { cfg.TieEpsilon = 0.02 }` | 仍然被吃成 0.02 ⇒ **无效** |
| `routing.affinity_override.floor_factor` | `> 0` | `normalizeAffinityOverrideConfig`：`if c.FloorFactor <= 0 { → 0.2 }` | 仍然 0.2 ⇒ **无效** |
| `routing.queue.long_reserved_share` | `> 0` | `normalizeQueueConfig`：`<= 0 → 0.2` | 仍然 0.2 ⇒ **无效** |
| `routing.queue.retry_interval_ms` | `> 0` | `normalizeQueueConfig`：`<= 0 → 50` | 仍然 50 ⇒ **无效** |
| `routing.capacity.queue_weight` | `> 0` | `normalizeCapacityConfig`：`if c.QueueWeight == 0 { → 1.0 }` | 仍然 1.0 ⇒ **无效** |
| `routing.capacity.token_weight` | `> 0` | `normalizeCapacityConfig`：`if c.TokenWeight == 0 { → 1.0 }` | 仍然 1.0 ⇒ **无效** |

**只有 4 个"yes"键改 M12 一行就能生效**（M7 只收敛负数或完全不收敛）：
`routing.max_concurrency_per_instance`（M7 无兜底，消费端 `maxConc > 0`）、`routing.capacity.kv_penalty_slope`（只收敛 `< 0`）、`routing.tail_guard.hold_ms`、`routing.amplification_guard.hold_ms`（只收敛 `< 0`）。

### §2.3 "默认值是 0 且护符是 `> 0`"专表（任务点名的那一类）

机械筛出 4 处，**逐条核对后结论是：这 4 处全部无害，不是陷阱。**

| line | key | target default | 为什么无害 |
| --- | --- | --- | --- |
| 727 | `capacity.beta_p95_tpot` | 0 | 0 既是含义（"该项关闭"）又是默认值；配 0 与不配逐位相同，实验者不会得到"参数无效"的错误结论 |
| 733 | `capacity.gamma_queue_wait` | 0 | 同上 |
| 739 | `capacity.uncertainty_weight` | 0 | 同上 |
| 806 | `adaptive.initial_slots` | 0（0 的语义是"取 `MinSlots`"） | M7 `normalizeAdaptiveConfig` 也把 `<=0` → `MinSlots`，护符保持 0 ⇒ 语义一致，无可观察差异 |

> 反向提醒：`capacity.tie_epsilon`（`*float64`，默认 **0.002**）不是这一类——它是**指针**，`nil` 与"显式 0"被正确区分（`main.go` 用 `if v := ...; v != nil`），而 0 的语义是"沿用 `routing.tie_epsilon`"（`scheduler.go`：`if capacityMode && cfg.Capacity.TieEpsilon > 0 { epsilon = cfg.Capacity.TieEpsilon }`）。**这两个键的写法值得作为全仓的正面样板。**

### §2.4 未发现的错误（否定结果，值得记录）

- **bool / 指针字段被 `> 0` 误用：0 处。** 全部 bool/指针 Routing 字段都用了正确的写法：`Enabled` 直接赋值；`CumulativeShareMargin`(516)、`LogDecisions`(155)、`KVPressureThreshold`(697)、`Capacity.TieEpsilon`(712)、`BreakOnOverload`(644) 用 `!= nil`。
- **`>= 0` 护符：0 处。** 全仓 `cfg.Routing.*` 只有 `> 0`、`!= nil`、`!= ""`、无条件赋值四种形态。
- **无条件赋值（0 可设，正确）**：`sc.Weights.*`（10 项）、`sc.HysteresisBonus`、`sc.Strategy`、`oc.Enabled`、`pool.Enabled`、`pool.XLongEndpoints`、`ao.Enabled`、`qc.Enabled`、`qc.TokenRatePerInstance`、`qc.TokenBurstPerInstance`、`qc.AgingMS`、`cc.KVPressureThreshold`、`cc.TieEpsilon`、`adm.Enabled`、`adm.Default.*`（5 项）、`adm.Overrides`、`fs.Enabled`、`fs.InstanceWeights`、`ac.Enabled`、`ac.BaselineTailMS`、`ac.BaselineTailByInstance`、`tg.Enabled`、`ag.Enabled`、`reg` 选项里的 `Progress.InstantAlpha/TPOTWindow/FallbackTokensPerChunk`。

### §2.5 出厂配置正在教这个陷阱

`config/config.example.yaml`（**恰好就是 `main.go` 无 `-config` 时的默认路径**，见 `resolveAbsolutePath(*configPath, "MAAS_GATEWAY_PROJECT_ROOT", "config/config.example.yaml")`）在 `routing:` 段里成片写 `0`，并配注释「0 = 用 M7 默认 X」——其中 5 行正好落在 §2.1 的 yes 集合里：

| config.example.yaml 行 | 内容 |
| --- | --- |
| 220 | `floor_factor: 0.0         # 0 = 用 M7 默认 0.2。降权区间下端的系数（0~1）` |
| 242 | `long_reserved_share: 0.0    # 0 = 用 M7 默认 0.2。长请求最低出队份额（必须 < 1）` |
| 265 | `queue_weight: 0.0             # 0 = 用 M7 默认 1.0。等待中请求数在 work 里的权重` |
| 266 | `token_weight: 0.0             # 0 = 用 M7 默认 1.0。在途 Token 折算成"等价请求数"的系数` |
| 268 | `kv_penalty_slope: 0.0         # 0 = 用 M7 默认 1.0。KV 软惩罚斜率（分数最高放大到 1+slope 倍）` |

也就是说：**操作者照抄 example 写 0，配置校验通过、启动无警告、日志无异常，而生效值与写 1.0 的默认完全一样。** 外加 `config.capacity.yaml` 第 285 行 `initial_slots: 0  # 0 = 取 min_slots`（这一处无害，见 §2.3）。

---

## §3 YAML 键覆盖（`config/config.example.yaml` / `config/config.capacity.yaml`）

### §3.1 §1A 的两个键

| yaml key | 在 example.yaml | 在 capacity.yaml | 判定 |
| --- | --- | --- | --- |
| `routing.progress.chunk_interval` | **有**（注释「0 = 用默认 16。每多少个输出增量块更新一次」） | 无（capacity.yaml 整个没有 `progress:` 块） | 非 DOUBLE-DEAD；且 M11 读它 |
| `routing.progress.interval_ms` | **有** | 无 | 同上 |

### §3.2 族 A（`cache.l3.*`，13 键）——**"接受但忽略"型**

| yaml key | example.yaml | capacity.yaml |
| --- | --- | --- |
| `cache.l3.stage1` 整块（7 键：`enabled` / `local_budget_us` / `index_refresh_ms` / `index_max_entries` / `posting_fanout` / `repeat_miss_ttl_ms` / `repeat_miss_capacity`） | **有**（`config.example.yaml` 第 95–102 行整块写出） | **无**（capacity.yaml 的 `cache.l3` 没有 `stage1`） |
| `cache.l3.max_concurrent_queries` | **有**（第 104 行，注释「防止一次压测把 embedding / 重排服务打爆」） | **无** |
| `cache.l3.acquire_timeout_ms` | **有**（第 105 行） | **无** |
| `cache.l3.min_stage2_budget_ms` | **有**（第 106 行） | **无** |
| `cache.l3.fp_sample_capacity` | **有**（第 107 行） | **无** |
| `cache.l3.breaker.failure_threshold` / `.open_ms` | **有**（第 110 行 `breaker: {failure_threshold: 5, open_ms: 3000}`） | **无** |

**这 13 个键是本轮审计里最危险的一类**：`config.Load` 用 `dec.KnownFields(true)`（拼错的键必须报错）、M0 的 `Validate` **逐键校验**它们（`internal/config/config.go` 第 1578–1589 行是一张 `{"cache.l3.stage1.local_budget_us", l3.Stage1.LocalBudgetUS}` 形式的非负校验表，第 1602–1616 行还校验了 `min_stage2_budget_ms < query_budget_ms`、`acquire_timeout_ms < query_budget_ms`、`stage1.index_refresh_ms < ttl_seconds*1000` 三条交叉约束），所以**写进去 100% 不报错、还会被认真校验一遍**；但 M12 一个字都不传给 `cache.SemanticOptions`，**值静默失效**。换句话说：**这套配置的"校验通过"与"实际生效"之间没有任何关系**。这正好是 `config.go` 顶部注释最痛恨的那种失败模式（「配置项看起来生效、实际被零值吃掉」）。它们**不算 DOUBLE-DEAD**（example.yaml 有），但在 `config.capacity.yaml` 视角下 13/13 全缺。

### §3.3 族 B / C（25 键）——**DOUBLE-DEAD（实际是 TRIPLE-DEAD）**

下列键**既不在 M12、也不在 example.yaml、也不在 capacity.yaml**；并且（族 B/C）**在 M0 里也不存在**——它们所在的 struct 根本不是 YAML 解码目标，因此连"被零值吃掉"的机会都没有：

- **`routing.service_curve.*`（14 键，全部）** —— **DOUBLE-DEAD**
- **`routing.admission.knee` + `knee.enabled` / `default_streams` / `min_streams` / `min_samples` / `request_factor` / `tokens_per_stream`（7 键，全部）** —— **DOUBLE-DEAD**
- **`routing.queue.max_redispatch_attempts`（1 键）** —— **DOUBLE-DEAD**
- **`routing.exploration_bonus` / `routing.context_safety_margin_tokens` / `routing.context_hard_ratio`（3 键）** —— **DOUBLE-DEAD**

证据：`Select-String -Path 'config\*.yaml' -Pattern 'service_curve|knee|redispatch|exploration_bonus|context_hard_ratio|context_safety_margin'` → 在 **16 个 YAML 文件里 0 匹配**（唯一命中是 `stage1` 与 `max_concurrent_queries` 这两个 l3 键）。

### §3.4 反向缺口：M12 接了线，但两个 YAML 都没写

| 键族 | M12 | example.yaml | capacity.yaml |
| --- | --- | --- | --- |
| `routing.amplification_guard.*`（6 键：`enabled` / `knee_inflight` / `trigger_ratio` / `recovery_ratio` / `worsen_windows` / `hold_ms`） | **全部接线**（`main.go` 的 `ag := routing.DefaultAmplificationGuardConfig()` 段） | **无** | **无** |
| `routing.adaptive.*`（11 键） | 全部接线 | **无** | 有 |
| `routing.tail_guard.*`（5 键） | 全部接线 | **无** | 有 |
| `routing.overload.*` / `routing.queue.*` / `routing.affinity_override.*` / `routing.progress.*` | 全部接线 | 有 | **无** |

`amplification_guard` 是唯一"两个 YAML 都没有"的已接线键族——功能可用、可调参，但操作者翻配置样例时看不到它（只能去读 `docs/interfaces/config.md`）。

---

## §4 精确改动清单（**仅为提案，本次审计未做任何修改**）

> 放置位置一律用**唯一文本锚点**表示，不引用行号（本仓库行号会漂移：`internal/api/server.go` 刚从 135 KB 涨到 147,032 B）。
> 锚点唯一性已逐个用 `Select-String -SimpleMatch` 验证（`occurrences=1`）。

### 4.0 先决条件：这些改动**只改 M12 是无效的**

| # | 死键族 | 只改 M12 会怎样 | 必须一起改什么 |
| --- | --- | --- | --- |
| P1 | `cache.l3.*`（13 键） | ✅ **只改 M12 就够**（M0 有键、M8 有目标字段 `Stage1` / `Tuning`） | 无 |
| P2 | `routing.service_curve.*`（14 键） | ❌ 无效：`routing.Config.ServiceCurve` 无 yaml 标签，M0 也没有对应键；`strategy: service_curve` 还会被 `Validate` 拒绝 | 需要 M0 新增键 + 放宽 `strategy` 枚举（跨模块，按 AGENTS.md 铁律 5 应先报告） |
| P3 | `routing.admission.knee.*`（7 键） | ❌ 无效：M0 无键；且即便接上，`KneeSource` 在生产上无人实现 ⇒ knee 依然不生效 | 需要 M0 新增键 + **M4 实现 `KneeConcurrency`**（跨模块） |
| P4 | `routing.queue.max_redispatch_attempts`（1 键） | ❌ 无效：M0 无键 | 需要 M0 新增键 |
| P5 | §2.1 的 6 个"双重阻断"键 | ❌ 只改 M12 无效（见 §2.2） | 需要同时改 M7 的 `normalize*Config`，或改用指针语义 |

### 4.1 P1：`cache.l3` 13 键（**建议优先做，唯一"纯 M12 改动即生效"**）

**(a) 插入点 1** —— 在**包含 `if l3 := cfg.Cache.L3; l3 != nil && l3.Enabled {` 的那一行之后**（该锚点唯一），插入：

```go
		// L3 第一阶段的参数。指针语义与 cache.l1_admission.enabled 同一约定：
		// nil = 没表态（M8 默认开启），显式 false = 单阶段消融基线。
		st1 := cache.DefaultStage1Options()
		if l3.Stage1.Enabled != nil {
			st1.Enabled = l3.Stage1.Enabled
		}
		if v := l3.Stage1.LocalBudgetUS; v > 0 {
			st1.LocalBudget = time.Duration(v) * time.Microsecond
		}
		if v := l3.Stage1.IndexRefreshMS; v > 0 {
			st1.IndexRefresh = time.Duration(v) * time.Millisecond
		}
		if v := l3.Stage1.IndexMaxEntries; v > 0 {
			st1.IndexMaxEntries = v
		}
		if v := l3.Stage1.PostingFanout; v > 0 {
			st1.PostingFanout = v
		}
		// repeat_miss_ttl_ms：0 既是"未配置"也是"关闭负缓存"，两种读法同解，
		// 因此这里**必须无条件传递**——用 `> 0` 会把这个键变成不可关闭。
		st1.RepeatMissTTL = time.Duration(l3.Stage1.RepeatMissTTLMS) * time.Millisecond
		if v := l3.Stage1.RepeatMissCapacity; v > 0 {
			st1.RepeatMissCapacity = v
		}

		// L3 第二阶段的准入与诊断容量。这一段没有"0 是合法取值"的键
		// （并发上限、超时、预算门、样本环容量，0 一律是"未配置"），
		// 所以沿用本文件主流的 `> 0` 惯例即可。
		tuning := cache.DefaultSemanticTuning()
		if v := l3.MaxConcurrentQueries; v > 0 {
			tuning.MaxConcurrentQueries = v
		}
		if v := l3.AcquireTimeoutMS; v > 0 {
			tuning.AcquireTimeout = time.Duration(v) * time.Millisecond
		}
		if v := l3.MinStage2BudgetMS; v > 0 {
			tuning.MinStage2Budget = time.Duration(v) * time.Millisecond
		}
		if v := l3.FPSampleCapacity; v > 0 {
			tuning.FPSampleCapacity = v
		}
		if v := l3.Breaker.FailureThreshold; v > 0 {
			tuning.Breaker.FailureThreshold = v
		}
		if v := l3.Breaker.OpenMS; v > 0 {
			tuning.Breaker.Open = time.Duration(v) * time.Millisecond
		}
```

**(b) 插入点 2** —— 在**包含 `VectorStore: cache.SemanticVectorStoreOptions{Driver: l3.VectorStore.Driver,` 的那一行之后**（该锚点唯一，它是 `cache.SemanticOptions{...}` 字面量的最后一个字段），插入两行：

```go
				Stage1: st1,
				Tuning: tuning,
```

**为什么 `repeat_miss_ttl_ms` 用无条件赋值**：M0 注释明写「**0 是有意义的取值：默认关闭。**」；M8 的 `DefaultStage1Options()` 也是 `RepeatMissTTL: 0`。若照抄 `> 0`，0 会被 M8 默认值接管——而 M8 默认值恰好也是 0，所以**当前巧合下无害**，但一旦 M8 把默认改成非 0（例如 30s 负缓存），这个键就会变成"改不动"，且症状与"配置无效"无法区分。**无条件传递是唯一与文档语义一致的写法。**

### 4.2 P2：`routing.service_curve.*`（14 键，需要三方协同）

**(a) M0（`internal/config/config.go`）** —— 在 `RoutingConfig` 里、**紧接在包含 `AmplificationGuard RoutingAmplificationGuardConf \`yaml:"amplification_guard"\`` 的那一行之后**，加一段新 struct 与字段（`routing_strategy.go` 的枚举常量同步加 `RoutingStrategyServiceCurve = "service_curve"`，并在 `Validate` 的 `switch c.Routing.Strategy` 里加一个 `case`，锚点：**包含 `case "", RoutingStrategyWeightedCost, RoutingStrategyEstimatedCompletion,` 的那一行**，改成三值并列并追加第四行 `RoutingStrategyServiceCurve:`）。

**(b) M12** —— 在**包含 `sc.AmplificationGuard = ag` 的那一行之后**（唯一锚点）插入。**注意护符选择**：

```go
	// 服务曲线 + 双预算 slack（m7-signals）。开关是 sc.Strategy == "service_curve"，
	// 本段没有 Enabled。四个键的 0 是**有意义的取值**，必须用 `>= 0` / 无条件传递：
	//   window_ttl_ms                0 = 样本不过期
	//   knee_fallback_streams        0 = 复用 amplification_guard.knee_inflight
	//   gateway_dispatch_overhead_ms 0 = 不建模网关派发开销（本轮禁止压测时的默认）
	//   tie_epsilon                  0 = 沿用 routing.tie_epsilon
	// 其余键的 0 = "配置里没写"，`> 0` 与本文件既有惯例一致，且 M7 的
	// normalizeServiceCurveConfig 对它们本来就是 `<= 0` 收敛（两侧同解）。
	scv := routing.DefaultServiceCurveConfig()
	scv.WindowSamples = cfg.Routing.ServiceCurve.WindowSamples
	scv.WindowTTLMS = cfg.Routing.ServiceCurve.WindowTTLMS
	scv.MinSamples = cfg.Routing.ServiceCurve.MinSamples
	scv.KneeTolerance = cfg.Routing.ServiceCurve.KneeTolerance
	scv.KneeSlopeDefault = cfg.Routing.ServiceCurve.KneeSlopeDefault
	scv.KneeFallbackStreams = cfg.Routing.ServiceCurve.KneeFallbackStreams
	scv.MaxAmplification = cfg.Routing.ServiceCurve.MaxAmplification
	scv.TTFTBudgetRatio = cfg.Routing.ServiceCurve.TTFTBudgetRatio
	scv.TPOTBudgetRatio = cfg.Routing.ServiceCurve.TPOTBudgetRatio
	scv.GatewayDispatchOverheadMS = cfg.Routing.ServiceCurve.GatewayDispatchOverheadMS
	scv.BaselineWarmupSamples = cfg.Routing.ServiceCurve.BaselineWarmupSamples
	scv.TieEpsilon = cfg.Routing.ServiceCurve.TieEpsilon
	if len(cfg.Routing.ServiceCurve.BaselineTTFTP99MS) > 0 {
		scv.BaselineTTFTP99MS = cfg.Routing.ServiceCurve.BaselineTTFTP99MS
	}
	if len(cfg.Routing.ServiceCurve.BaselinePureTPOTP99MS) > 0 {
		scv.BaselinePureTPOTP99MS = cfg.Routing.ServiceCurve.BaselinePureTPOTP99MS
	}
	sc.ServiceCurve = scv
```

> **这里必须用无条件赋值（而不是 `if v > 0`）**：`routing.DefaultConfig()` **本身没有填** `ServiceCurve`（`DefaultConfig()` 的返回字面量里没有这一项，见 `internal/routing/scheduler.go`），因此"从默认值出发"对这一段不成立——真正的兜底发生在 `NewScheduler` 里的 `normalizeServiceCurveConfig`。只有在 M12 里无条件写入 `0`，才能让 `window_ttl_ms: 0` / `knee_fallback_streams: 0` / `gateway_dispatch_overhead_ms: 0` / `tie_epsilon: 0` 这四个"0 有意义"的键真正生效。

**(c) 不做的部分**：M7 侧 `routing.Config.ServiceCurve` 的字段**没有 yaml 标签**，因此这 14 个键必须由 M0 新增**同名新键**（建议 `routing.service_curve.*`，与 `servicecurve.go` 注释里已经写好的 `routing.service_curve.baseline_*` 对齐）；**不要**给 M7 的 struct 加 yaml 标签了事——那只会再造一个"文档里有、解码器够不到"的装饰性标签（当前 `knee.go` / `admission.go` 里的标签就是这种状态）。

### 4.3 P3：`routing.admission.knee.*`（7 键）

**(a) M0**：在 `RoutingAdmissionConf` 里、**紧接在包含 `Fallback string \`yaml:"fallback"\`` 的那一行之后**，加 `Knee RoutingKneeConf \`yaml:"knee"\`` 及新 struct。

**(b) M12**：在**包含 `adm.Fallback = cfg.Routing.Admission.Fallback` 的那一行之后**（唯一锚点）插入：

```go
	// knee 准入（m7-admit）：0 一律是"用 M7 默认"，且 M7 的
	// normalizeKneeConfig 对六个字段全部做 `<= 0` 收敛，因此 `> 0` 与
	// 无条件赋值同解（与 §4.1 的 repeat_miss_ttl_ms 不同，这里 0 不代表
	// 任何独立语义）。Enabled 是 bool，直接赋值。
	adm.Knee.Enabled = adm.Knee.Enabled || cfg.Routing.Admission.Knee.Enabled
	if v := cfg.Routing.Admission.Knee.DefaultStreams; v > 0 {
		adm.Knee.DefaultStreams = v
	}
	if v := cfg.Routing.Admission.Knee.MinStreams; v > 0 {
		adm.Knee.MinStreams = v
	}
	if v := cfg.Routing.Admission.Knee.MinSamples; v > 0 {
		adm.Knee.MinSamples = v
	}
	if v := cfg.Routing.Admission.Knee.RequestFactor; v > 0 {
		adm.Knee.RequestFactor = v
	}
	if v := cfg.Routing.Admission.Knee.TokensPerStream; v > 0 {
		adm.Knee.TokensPerStream = v
	}
```

（`adm := routing.DefaultAdmissionConfig()` 已经带 `Knee: DefaultKneeConfig()`，所以只需要逐字段覆盖；`adm.Knee.Enabled` 那行写成 `=` 即可，上面写成 `||` 只是为了在"未来 M7 默认改为 true"时不回退——按当前默认 false，两种写法等价。）

**(c) 但光接线不够 —— 必须同时解决信号源**：`scheduler.go` 的断言 `if ks, ok := any(reg).(KneeSource); ok` 今天恒为 false。M7 的注释自己给了两条路，且**推荐第 ① 条**（「**M12 一行都不用改**」）：
① 让 M4 `*registry.Registry` 实现 `KneeConcurrency(model, instanceID string) (knee int64, samples int64, ok bool)`；
② 或在 M12 里 `sched.SetKneeSource(adapter)`（需要一个把 `registry.Signals` 两个字段包成方法的适配器）。
**两条都在 M12 之外**（① 改 M4，② 改 M12 但要新增 M4 的信号字段），按 AGENTS.md 铁律 5，**改 P3 之前必须先报告并取得决定**。

### 4.4 P4：`routing.queue.max_redispatch_attempts`（1 键）

**(a) M0**：在 `RoutingQueueConf` 里、**紧接在包含 `AgingMS int \`yaml:"aging_ms"\`` 的那一行之后**，加 `MaxRedispatchAttempts int \`yaml:"max_redispatch_attempts"\``。

**(b) M12**：在**包含 `qc.AgingMS = cfg.Routing.Queue.AgingMS` 的那一行之后**（唯一锚点，且在 `sc.Queue = qc` 之前）插入：

```go
	// 队列内"原子复检 + 选点"的次数上限。0 仍是"配置里没写"
	// （M7 normalizeQueueConfig 对 `<= 0` 收敛到 3），所以 `> 0` 即可。
	if v := cfg.Routing.Queue.MaxRedispatchAttempts; v > 0 {
		qc.MaxRedispatchAttempts = v
	}
```

### 4.5 P5：§2.1 的 26 个键（护符修正提案）

**(a) 4 个"单点可修"的 yes 键** —— 把 `>` 改成 `>=`，其余不动：

| 锚点（唯一文本） | 现在 | 改成 |
| --- | --- | --- |
| `if cfg.Routing.MaxConcurrencyPerInstance > 0 {` | `> 0` | `>= 0`（并在上面补一行注释：0 = 不限制，见 M7 `Config` 注释与消费端 `if maxConc > 0`） |
| `if v := cfg.Routing.Capacity.KVPenaltySlope; v > 0 {` | `> 0` | `>= 0`（M0 自己的注释就要求 0 = "不惩罚"可表达） |
| `if v := cfg.Routing.TailGuard.HoldMS; v > 0 {` | `> 0` | `>= 0`（0 = 不设最短保持，`heldLongEnough` 在 0 下恒真） |
| `if v := cfg.Routing.AmplificationGuard.HoldMS; v > 0 {` | `> 0` | `>= 0`（同上） |

**(b) 6 个"两级破坏"的 yes 键** —— **不要**只改 M12（改了也没有效果，见 §2.2）。推荐改用本仓库已有的**指针三态样板**（照抄 `CumulativeShareMargin *float64` / `KVPressureThreshold *float64` / `Capacity.TieEpsilon *float64` 的处理）：

```go
// M0 侧（示例：routing.capacity.queue_weight）
QueueWeight *float64 `yaml:"queue_weight"`
// M12 侧
if v := cfg.Routing.Capacity.QueueWeight; v != nil {
	cc.QueueWeight = *v
}
// M7 侧（必须一起改，否则 normalize 仍会把 0 吃掉）
if c.QueueWeight < 0 { c.QueueWeight = d.QueueWeight }   // 删掉 `if c.QueueWeight == 0 {...}`
```

同样的三处改动适用于 `capacity.token_weight`、`queue.long_reserved_share`、`queue.retry_interval_ms`、`affinity_override.floor_factor`、`routing.tie_epsilon`。**这是一次跨 M0/M7/M12 的接口改动**，须同步 `docs/interfaces/config.md` 的「对外接口」与「变更记录」（铁律 3）。

**(c) 16 个 unknown 键** —— 本轮**不建议改代码**，建议先改文档：在 `config.example.yaml` 与 `docs/interfaces/config.md` 里对这 16 个键逐条写明「0 在本实现里**不可表达**，最小值是 1（或 0.001）」。理由：这 16 个键里 11 个即便改 M12 也过不了 M7 的 `<= 0` 兜底，而"改一个键要动三个模块"在实验前夜是高风险动作；把边界写进文档同样能防止实验者得出"该参数无效"的错误结论。

### 4.6 §1A 的两个键：**不需要任何改动**

`routing.progress.chunk_interval` / `interval_ms` 由 M11 通过 `handler := api.New(cfg, ...)` 共享的同一份 `*config.Config` 直接读取（`internal/api/server.go` 的 `progressSettings()`）。在 M12 里再加一次转抄只会造出第二份真相来源——这正是 `progressSettings()` 上方注释警告的事（「散落一份在接入层就是第二个真相来源」）。**建议在 `docs/interfaces/gateway.md` 里补一句"`routing.progress.*` 由 M11 直接消费，M12 不转抄"，以免后续审计重复把它判成死键。**

---

## §5 计数与结论

| 指标 | 数值 |
| --- | --- |
| `RoutingConfig` 递归叶子字段总数 | **116** |
| §1A：M0 有键但 `main.go` 未出现其字段路径的键 | **2**（`progress.chunk_interval`、`progress.interval_ms`）——**且两者都由 M11 消费，故真死键 = 0** |
| §1B 真正死键 | **38** = 族 A 13（`cache.l3.*`）+ 族 B 22（`service_curve` 14 + `knee` 7 + `max_redispatch_attempts` 1）+ 族 C 3 |
| 其中 DOUBLE-DEAD（M0/M12/两个样例 YAML 全无） | **25**（族 B 22 + 族 C 3；因 M0 也无键，实为 TRIPLE-DEAD） |
| "YAML 接受但静默忽略"（族 A） | **13**，且 13/13 都写在 `config.example.yaml` 里 |
| `main.go` 中 `cfg.Routing.*` 的 `> 0` 护符 | **66 处** |
| 其中 0 是合法取值（yes） | **10** |
| 其中 0 是否合法存疑（unknown） | **16** |
| **可执行集合（yes + unknown）** | **26 个键** |
| "默认 0 + `> 0`"组合（任务点名的保证陷阱） | **4 处**，逐条核对后**全部无害**（§2.3） |
| 只改 M12 一行即可生效的 yes 键 | **4**（`max_concurrency_per_instance`、`capacity.kv_penalty_slope`、`tail_guard.hold_ms`、`amplification_guard.hold_ms`） |
| 需跨模块协同才能生效 | **7**（6 个双重阻断键 + `knee` 的信号源） |
| bool/指针字段被 `> 0` 误用 | **0** |

**结论（诚实版）**：

合并报告说的「功能可用但不可调参」**对 `cache.l3` 那一股（13 键）是准确的，对整个五股合并则是严重低估，而且归因归错了模块**。真实情况分三层：

1. **`routing.*` 的 116 个字段里没有任何"死键"** —— M12 抄写得很完整（114 个直接读，2 个由 M11 读）。任务预设的"M0 有键、M12 不读"在 `routing` 段**不成立**，这是一个否定结果。
2. **`m7-signals` / `m7-admit` 的 21 个配置键从来没有进过 M0。** 它们只作为 M7 自己的 struct 字段存在（其中 `KneeConfig` 那 6 个还带着 yaml 标签——**装饰性标签，任何 YAML 都解不到它们**，因为唯一的解码目标是 `config.Config`）。更糟的是两处**双保险封死**：`strategy: service_curve` 会被 M0 的 `Validate` **直接拒绝启动**（枚举里没有它），而 knee 的自动接管依赖一个**在生产代码里无人实现的 `KneeSource` 接口**（只有测试里的 `fakeKneeSource`），M7 自己的注释承认「今天就是这种情况」。所以这两股不是"不可调参"，而是**不可启用**：出厂二进制里 `servicecurve.go`（71 KB）与 `knee.go`（16 KB）是死代码，唯一能激活它们的方式是改源码重新编译。**这一点比"不可调参"严重一个量级。**
3. **`v > 0` 陷阱确实存在，而且被出厂样例配置主动教给了操作者。** 66 处护符里 26 个键的 0 是（或可能是）合法取值；其中 `config.example.yaml`（**默认配置路径**）自己在 5 个这样的键上写了 `0`，配着「0 = 用 M7 默认 X」的注释。更要紧的是：这 26 个键里有 **6 个即便修好 M12 也依然被 M7 的 `normalize*Config` 吃掉**（`queue_weight` 与 `token_weight` 甚至是 M7 里**专门为 0 写的一个 `if` 分支**），也就是说"改 M12 那一行"对这个陷阱**不是充分修复**——排查这类实验结论时必须同时看 M7 的兜底函数。

**给实验者的最短可操作建议**：在做参数搜索之前，(a) 先从 §2.1 的 26 个键里剔除"打算扫 0"的那些，或改用 `1e-9` 之类的近零正数；(b) 对 §2.2 的 6 个键，**不要**相信"我把它配成 0 了"——它们在 M7 侧必然回到默认值；(c) `service_curve` / `knee` 相关的一切实验**目前无法通过配置进行**，不要把"没有效果"读成"机制无效"。

---

## 附：本次审计产出的中间证据文件（均在仓库外）

| 文件 | 内容 |
| --- | --- |
| `<WORKSPACE>\tools\l3\_b14\_scan_out.txt` | M0 `RoutingConfig` 116 个叶子字段 × M12 读取情况全表 |
| `<WORKSPACE>\tools\l3\_b14\_scan_m7_out.txt` | `routing.Config` 29 个字段 × `sc.` 赋值情况 |
| `<WORKSPACE>\tools\l3\_b14\_scan_configs_out.txt` | 全仓 `*Config/*Options` struct 里 M12 从不引用的字段 |
| `<WORKSPACE>\tools\l3\_b14\_defaults_out.txt` | M7 全部 `Default*Config()` 函数体 |
| `<WORKSPACE>\tools\l3\_b14\_norm_out.txt` | M7 全部 13 个 `normalize*Config()` 函数体 |
| `<WORKSPACE>\tools\l3\_b14\_patchfiles_out.txt` | 7 份 PATCH.md × 触及文件清单 + 新增 yaml 键 |
| `<WORKSPACE>\tools\l3\_b14\_ex_routing.txt` / `_cap_routing.txt` | 两个样例 YAML 的 `routing.*` 键清单 |

