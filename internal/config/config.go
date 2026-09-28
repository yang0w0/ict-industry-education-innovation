// --- 模块边界声明 ---
// 模块: M0 配置契约 (internal/config/)
// 职责: 加载 YAML 为强类型结构、严格校验、环境变量展开、收敛默认值语义。
//       本模块只描述数据，不含任何运行时行为（无网络、无 goroutine、无业务判断）。
// 允许修改: 本文件、internal/config/ 下的文件、config/*.yaml、.env.example。
// 禁止修改: 其他模块只允许读 config.Config 的取值，不得修改本模块。
// 接口文档: docs/interfaces/config.md
// 改接口时必须同步: docs/interfaces/config.md 的「对外接口」与「变更记录」
// ---

// Package config 负责加载与校验网关的外置配置。
//
// 设计约束（对应赛题"配置文件需脱敏、权重可调整、支持热更新"的要求）：
//   - 所有可调策略（权重、TTL、超时、限流）都必须外置，不写死在代码里；
//   - 密钥不进入仓库：配置里只放占位符，真实值通过环境变量注入；
//   - 校验失败必须在启动时立即失败，不允许带病运行。
package config

import (
	"errors"
	"fmt"
	"math"
	"os"
	"regexp"
	"strings"
	"time"

	"gopkg.in/yaml.v3"
)

// envRefPattern 匹配 ${VAR} 与 ${VAR:-default} 形式的环境变量占位符。
var envRefPattern = regexp.MustCompile(`\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}`)

// Config 是网关的完整配置树。
type Config struct {
	Server    ServerConfig  `yaml:"server"`
	Auth      AuthConfig    `yaml:"auth"`
	Models    []ModelConfig `yaml:"models"`
	Logging   LoggingConfig `yaml:"logging"`
	Cache     CacheConfig   `yaml:"cache"`
	Routing   RoutingConfig `yaml:"routing"`
	Breaker   BreakerConf   `yaml:"breaker"`
	Collector CollectorConf `yaml:"collector"`
	Prefix    PrefixConf    `yaml:"prefix"`
	Metrics   MetricsConf   `yaml:"metrics"`
	RateLimit RateLimitConf `yaml:"rate_limit"`
	Upstream  UpstreamConf  `yaml:"upstream"`
	Retry     RetryConf     `yaml:"retry"`
}

// RetryConf 控制跨节点重试。
//
// 重试是**放大器**：它能救回偶发失败，也能把局部故障放大成全局故障。
// 因此默认只开一次、只覆盖"后端明确表示自己不可用"的失败，
// 并且整体受预算约束。
type RetryConf struct {
	// Enabled 关闭后所有失败直接返回，不做跨节点重试。
	Enabled *bool `yaml:"enabled"`

	// BudgetRatio 是重试量相对请求量的上限（令牌桶的补充速率）。
	// 默认 0.05，即"重试不超过正常请求的 5%"。
	//
	// 为什么必须有预算：故障期失败请求会集中出现，若不加限制，
	// 重试会让发往后端的请求量翻倍，把"一个实例坏了"升级成"整集群过载"。
	BudgetRatio float64 `yaml:"budget_ratio"`

	// BudgetBurst 是允许的突发重试数（桶容量）。
	//
	// 不能设为 0：低流量下 5% 的预算长期不足 1 个令牌，
	// 会让重试等于完全关闭——而恰恰是低流量时重试的收益最确定。
	BudgetBurst float64 `yaml:"budget_burst"`
}

// RetrySettings 返回重试配置的最终取值。
func (c *Config) RetrySettings() (enabled bool, ratio, burst float64) {
	enabled = true
	if c.Retry.Enabled != nil {
		enabled = *c.Retry.Enabled
	}
	ratio = c.Retry.BudgetRatio
	if ratio <= 0 {
		ratio = 0.05
	}
	burst = c.Retry.BudgetBurst
	if burst <= 0 {
		burst = 5
	}
	return enabled, ratio, burst
}

// UpstreamConf 是与后端推理服务通信的参数。
//
// 为什么必须有超时（这是实测暴露出来的）：
//
//	长稳测试中出现"极少数请求永久挂起"——goroutine 栈显示它们卡在
//	net/http 的 roundTrip 上等待响应头，而对应的后端当时是健康的。
//	上游客户端刻意不设 Client.Timeout（长回答的流式响应不能被总时长掐断），
//	于是**只要有一个连接在发完请求后再也没有回应，这个请求就会永久占用
//	一个客户端连接与一个 goroutine**。压测里表现为吞吐缓慢下滑：
//	worker 被一个个卡死，10 分钟后全部 160 个 worker 都被占满、彻底停摆。
//
//	ResponseHeaderTimeout 只限制"发出请求到收到响应头"这一段，
//	**不影响已经开始的流式响应**——首 Token 之后生成多久都不受它约束。
//	因此它是这类网关的正确超时位置：既堵住了无限等待，又不打断长回答。
type UpstreamConf struct {
	// ResponseHeaderTimeoutMS 是等待后端响应头的上限（毫秒）。0 表示使用默认值。
	ResponseHeaderTimeoutMS int `yaml:"response_header_timeout_ms"`
}

// DefaultUpstreamResponseHeaderTimeout 是等待响应头的默认上限。
//
// 取 60 秒：真实推理引擎在排队很深时，首 Token 延迟达到几十秒是可能的
// （赛题的 32K 上下文场景尤其如此），因此不能取太短；
// 但它必须存在——"无上限"会让一个坏连接永久吃掉一个请求槽位。
const DefaultUpstreamResponseHeaderTimeout = 60 * time.Second

// MetricsConf 是可观测配置。
type MetricsConf struct {
	// Enabled 控制是否暴露 /metrics。
	Enabled bool `yaml:"enabled"`
	// StatsIntervalMS 是运行时状态（实例健康、熔断、缓存条目数）
	// 同步为指标的周期。
	//
	// 取值理由：这些是 Gauge 型状态量，更新频率只需足以让看板不显示
	// 停滞数据即可。5 秒是经验值——太频繁会让 Prometheus 产生大量
	// 重复样本，太慢则故障时的状态变化看不出来。
	StatsIntervalMS int `yaml:"stats_interval_ms"`
}

// RateLimitConf 是限流配置。
type RateLimitConf struct {
	// Enabled 总开关。默认关闭。
	//
	// 默认关闭的理由：限流阈值必须由业务方根据真实容量确定。
	// 给一个"看起来合理"的默认值（例如 100 QPS）在生产上可能
	// 过于宽松或过于严格，两种都会造成问题。
	Enabled bool `yaml:"enabled"`
	// DefaultQPS 是租户默认的每秒请求上限。0 表示不限制。
	DefaultQPS int `yaml:"default_qps"`
	// DefaultBurst 是租户默认的并发上限。0 表示不限制。
	//
	// 对大模型网关来说，并发上限往往比 QPS 更关键：
	// 单次请求可能持续数十秒，QPS 低但并发高同样会打满后端。
	DefaultBurst int `yaml:"default_burst"`
	// GlobalQPS 是全局每秒请求上限。
	GlobalQPS int `yaml:"global_qps"`
	// GlobalBurst 是全局并发上限。
	GlobalBurst int `yaml:"global_burst"`
	// IdleTTLSeconds 是租户计数的空闲回收时间。
	//
	// 必须回收：租户 ID 来自请求头，攻击者可以用随机租户 ID
	// 制造无限多的计数条目，把限流器本身变成内存耗尽攻击面。
	IdleTTLSeconds int `yaml:"idle_ttl_seconds"`
	// Tenants 是租户级覆盖。
	Tenants map[string]TenantQuotaConf `yaml:"tenants"`
}

// TenantQuotaConf 是单个租户的配额。
type TenantQuotaConf struct {
	QPS   int `yaml:"qps"`
	Burst int `yaml:"burst"`
}

// PrefixConf 是前缀亲和目录配置。
//
// 对应赛题原文点名的机制："针对重复的系统提示词（System Prompt）或高频问答，
// 设计一套应用层或推理层的前缀缓存（Prefix Cache）机制，以减少重复计算。"
// 推理层的 KV 复用由 vLLM 等引擎完成；网关这一侧负责**把请求送回已经
// 缓存了该前缀的实例**，让引擎的缓存真正被命中。
type PrefixConf struct {
	// Enabled 控制是否启用前缀亲和。
	Enabled bool `yaml:"enabled"`
	// TTLSeconds 是亲和记录的有效期。
	//
	// 默认 300 秒（5 分钟）：vLLM 的 KV 会在显存压力下被换出，换出后
	// 亲和记录就失效了。宁可多失效几次（损失少量亲和收益），也不要把
	// 请求送到一个早已没有该前缀缓存的实例上——那比不做亲和更慢。
	TTLSeconds int `yaml:"ttl_seconds"`
	// MaxInstancesPerPrefix 限制单个前缀保留的实例记录数。
	MaxInstancesPerPrefix int `yaml:"max_instances_per_prefix"`
}

// RoutingConfig 是调度器的可调参数。
//
// 全部外置的理由：权重必须能在压测中现场调整以观察效果，
// 若写死在代码里，"调整算法权重"这一演示动作就需要重新编译，无法现场演示。
type RoutingConfig struct {
	// Weights 是成本函数各项权重。
	Weights RoutingWeights `yaml:"weights"`
	// EWMAAlpha 是 EWMA 平滑系数，取值 (0,1)，越大越贴近瞬时值。
	EWMAAlpha float64 `yaml:"ewma_alpha"`
	// MaxConcurrencyPerInstance 是单实例并发上限，超过则从候选剔除。
	MaxConcurrencyPerInstance int64 `yaml:"max_concurrency_per_instance"`
	// TTFTNormalizeMS 是 EWMA TTFT 的归一化上界（毫秒）。
	TTFTNormalizeMS float64 `yaml:"ttft_normalize_ms"`
	// TPOTNormalizeMS 是 EWMA TPOT 的归一化上界（毫秒/token）。
	// 仅当 routing.weights.tpot 大于 0 时参与选点；0 时由 M7 的默认值兜底。
	TPOTNormalizeMS float64 `yaml:"tpot_normalize_ms"`
	// QueueNormalize 是队列深度的归一化上界。
	QueueNormalize float64 `yaml:"queue_normalize"`
	// TieEpsilon 是判定分差极小的阈值，在此区间内用加权随机打散。
	TieEpsilon float64 `yaml:"tie_epsilon"`
	// HysteresisBonus 是给已承载流量节点的迟滞奖励，减少决策抖动。
	HysteresisBonus float64 `yaml:"hysteresis_bonus"`
	// CumulativeShareMargin 是"派发份额门控"的余量，0 表示关闭该门控。
	//
	// 用指针而不是普通 float64：YAML 里没写这一项时指针为 nil，
	// 程序回落到 M7 的默认值（当前为 0，即关闭）；若用普通 float64，未配置与
	// "显式配置为 0（关闭）"无法区分，会导致默认关闭——
	// 这类"配置项看起来生效、实际被零值吃掉"的问题极难排查。
	CumulativeShareMargin *float64 `yaml:"cumulative_share_margin"`
	// LogDecisions 控制是否在访问日志中记录完整决策明细。
	LogDecisions *bool `yaml:"log_decisions"`
}

// RoutingWeights 对应成本函数 Cost(i) 的各项权重。
type RoutingWeights struct {
	GPU             float64 `yaml:"gpu"`
	Concurrency     float64 `yaml:"concurrency"`
	EWMATTFT        float64 `yaml:"ewma_ttft"`
	TPOT            float64 `yaml:"tpot"`
	Queue           float64 `yaml:"queue"`
	ContextMismatch float64 `yaml:"context_mismatch"`
	PrefixAffinity  float64 `yaml:"prefix_affinity"`
}

// BreakerConf 是熔断器阈值。
type BreakerConf struct {
	FailureThreshold int `yaml:"failure_threshold"`
	SuccessThreshold int `yaml:"success_threshold"`
	CooldownMS       int `yaml:"cooldown_ms"`
}

// CollectorConf 是健康探测与指标采集周期。
type CollectorConf struct {
	HealthIntervalMS  int `yaml:"health_interval_ms"`
	MetricsIntervalMS int `yaml:"metrics_interval_ms"`
	// MetricsLabelFilters 覆盖 vLLM /metrics 的标签过滤口径。条目形如
	// `model_name=mock`；特殊条目 `*` 表示显式不按标签过滤。
	// 留空时保持安全默认：已知 backend_model 时按 model_name 精确过滤。
	MetricsLabelFilters []string `yaml:"metrics_label_filters"`
}

// ServerConfig 是接入层的监听与超时配置。
type ServerConfig struct {
	Listen              string `yaml:"listen"`
	ReadHeaderTimeoutMS int    `yaml:"read_header_timeout_ms"`
}

// AuthConfig 控制 API Key 校验行为。
type AuthConfig struct {
	APIKeys        []string `yaml:"api_keys"`
	AllowAnonymous bool     `yaml:"allow_anonymous"`

	// AdminAPIKeys 是管理接口（/admin/*）专用的密钥集合。
	//
	// 为什么必须与业务密钥分开：/admin/models 能摘除模型、/admin/reload 能改
	// 后端地址。若它们与业务密钥共用同一份白名单，那么**任何一个能调推理接口的
	// 业务方都能改路由拓扑**——这是权限提升，不是便利性问题。
	//
	// 未配置时的行为由 AllowAdminWithAPIKey 决定，见下。
	AdminAPIKeys []string `yaml:"admin_api_keys"`

	// AllowAdminWithAPIKey 允许在日常演示中用业务密钥调用管理接口。
	//
	// 默认 false（安全优先）：未配置 admin_api_keys 时，管理接口直接返回 403
	// 并说明原因，而不是悄悄放行业务密钥。
	// 演示环境若确实想省事，显式打开它即可——**显式**是这里的关键：
	// 一个默认放行的权限开关，在评审或生产里没有人会记得它开着。
	AllowAdminWithAPIKey bool `yaml:"allow_admin_with_api_key"`

	// KeyTenants 把 API Key 映射到租户标识。
	//
	// 为什么需要显式映射：租户是缓存键的第一个维度，也是限流的计价单位。
	// 若租户标识可以由调用方自行声明（例如任取一个 X-Tenant-Id），
	// 那么任何持有合法密钥的调用方都能读写**别人的缓存命名空间**、
	// 并消耗别人的配额——这属于越权，不是配置灵活性问题。
	//
	// 未在此表中的密钥退回到"key:<密钥哈希>"这一稳定标识：
	// 仍然是不可伪造的（由密钥派生），只是不与业务租户名对齐。
	KeyTenants map[string]string `yaml:"key_tenants"`

	// TrustedProxies 是可信反向代理的地址（IP 或 CIDR）。
	//
	// 只有当请求来自这些地址时，才接受调用方自带的 X-Tenant-Id 头。
	// 语义是"代理已经完成了鉴权与租户判定，并把结论放在头里"。
	// 直接暴露给客户端的部署**不应**配置它——否则该头就变成了可伪造的输入。
	TrustedProxies []string `yaml:"trusted_proxies"`
}

// KeyTenantMap 返回密钥到租户的映射副本。
func (c *Config) KeyTenantMap() map[string]string {
	out := make(map[string]string, len(c.Auth.KeyTenants))
	for k, v := range c.Auth.KeyTenants {
		if k != "" && v != "" {
			out[k] = v
		}
	}
	return out
}

// AdminKeySet 返回管理密钥集合。
func (c *Config) AdminKeySet() map[string]struct{} {
	set := make(map[string]struct{}, len(c.Auth.AdminAPIKeys))
	for _, k := range c.Auth.AdminAPIKeys {
		if k != "" {
			set[k] = struct{}{}
		}
	}
	return set
}

// ModelConfig 描述一个对外模型名及其全部后端实例。
type ModelConfig struct {
	Name         string `yaml:"name"`
	BackendModel string `yaml:"backend_model"`
	// CacheRevision 是缓存一致性的权威版本来源。模型权重、检索语料、
	// 系统提示词或会改变输出的服务端策略变更时必须递增/替换该值；网关
	// 会据此切换命名空间并向其它副本传播 L1 失效。为空时兼容性回落到
	// backend_model，但生产配置应显式填写，避免把部署名误当版本号。
	CacheRevision string           `yaml:"cache_revision"`
	MaxContext    int              `yaml:"max_context"`
	Endpoints     []EndpointConfig `yaml:"endpoints"`
}

// EndpointConfig 描述一个后端推理实例。
type EndpointConfig struct {
	ID     string `yaml:"id"`
	URL    string `yaml:"url"`
	Weight int    `yaml:"weight"`

	// MetricsAdapter 指定该实例的指标解析方式：
	// "auto"（空值时的默认）| "vllm" | "llamacpp" | "nvml-sidecar"。
	//
	// 为什么需要显式配置而不是全靠自动识别：
	// 自动识别依赖指标文本里的前缀（vllm: / llamacpp:），一旦后端换了引擎
	// 或者 /metrics 被代理到别处，识别会静默失败、所有信号变成"未知"。
	// 显式配置让这类偏差在启动时就暴露，而不是等到调度变差才被发现。
	MetricsAdapter string `yaml:"metrics_adapter,omitempty"`

	// MetricsSidecarURL 是该实例所在机器上 NVML sidecar 的指标地址。
	//
	// 只有 llama.cpp 这类**不暴露 GPU 利用率**的引擎才需要它；
	// 缺省时 GPU 字段保持"未知"，绝不用 0 冒充（0 会被调度器读成"完全空闲"）。
	MetricsSidecarURL string `yaml:"metrics_sidecar_url,omitempty"`

	// MaxContext 是该实例实际可用的上下文长度；0 表示沿用模型级配置。
	//
	// 为什么必须能按实例指定：容量是**实例属性**而不是模型属性。
	// 同一个模型可以有一台 `-c 4096` 的小卡和一台 `-c 32768` 的大卡，
	// 两者能接的请求完全不同。若强制所有实例共用一个 MaxContext，
	// 调度器的"最佳适配"就失去了可比较的对象——
	// waste/risk 两项对所有候选都是同一个常数，等于没做适配。
	// 更糟的是硬过滤会用一个错误的容量去判断，把小实例放行到装不下的请求。
	MaxContext int `yaml:"max_context,omitempty"`
}

// LoggingConfig 控制日志级别与访问日志。
type LoggingConfig struct {
	Level     string `yaml:"level"`
	AccessLog bool   `yaml:"access_log"`
}

// CacheConfig 是多级缓存配置。
type CacheConfig struct {
	Enabled bool     `yaml:"enabled"`
	L1      L1Config `yaml:"l1"`
	L2      L2Config `yaml:"l2"`
	// L3 是 ECHO-32 长上下文语义缓存的配置。nil 表示本轮不装配 L3；
	// 即使填了完整块，Enabled=false 也只冻结参数，不允许产生影子记录或命中。
	L3 *SemanticCacheConfig `yaml:"l3"`
	// Policy 是可缓存性门控覆盖项。留空则使用代码中的保守默认值
	// （temperature>0 与带工具调用的请求不缓存）。
	Policy *CachePolicyConfig `yaml:"policy"`
}

// CachePolicyConfig 是可缓存性门控的可调项。
type CachePolicyConfig struct {
	// AllowNonZeroTemperature 允许缓存 temperature>0 的请求。
	// 默认 false：temperature>0 意味着调用方期望随机性，
	// 返回缓存结果是语义错误，不只是性能取舍。
	AllowNonZeroTemperature bool `yaml:"allow_non_zero_temperature"`
	// TemperatureThreshold 是允许缓存的最大 temperature（含）。
	TemperatureThreshold float64 `yaml:"temperature_threshold"`
	// DenyTools 禁止缓存带工具调用的请求。
	DenyTools bool `yaml:"deny_tools"`
	// DenyStream 禁止缓存流式请求。
	DenyStream bool `yaml:"deny_stream"`
	// SensitiveBypassOnly 让命中敏感规则的请求"只读不写"，
	// 而不是完全拒绝缓存。
	SensitiveBypassOnly bool `yaml:"sensitive_bypass_only"`
	// MaxCacheableTokens 是允许缓存的上下文长度上限，0 表示不限制。
	MaxCacheableTokens int `yaml:"max_cacheable_tokens"`
}

// L1Config 是进程内热缓存配置。
type L1Config struct {
	MaxEntries int                `yaml:"max_entries"`
	TTLSeconds int                `yaml:"ttl_seconds"`
	Admission  *L1AdmissionConfig `yaml:"admission"`
}

// L1AdmissionConfig controls conditional L2 → L1 promotion. A nil block
// leaves the cache module's conservative defaults intact. Enabled is a pointer
// so a missing value and an explicit false (baseline write-through mode) are
// distinguishable.
type L1AdmissionConfig struct {
	Enabled      *bool `yaml:"enabled"`
	MinFrequency int   `yaml:"min_frequency"`
	Counters     int   `yaml:"counters"`
	ResetAfter   int   `yaml:"reset_after"`
}

// L2Config 是分布式缓存配置。
type L2Config struct {
	Driver     string `yaml:"driver"`
	TTLSeconds int    `yaml:"ttl_seconds"`
	RedisAddr  string `yaml:"redis_addr"`
	// RedisPassword 是 Redis 认证密码。生产实例通常开启 requirepass，
	// 因此必须有这个字段；建议通过环境变量注入而不是写在文件里。
	RedisPassword string `yaml:"redis_password"`
	// RedisDB 是 Redis 逻辑库编号，默认 0。
	//
	// 用它做隔离不如用 key_prefix 稳妥：SELECT 是连接级的，
	// 连接池复用连接时容易混淆。保留该字段主要是为了兼容既有部署。
	RedisDB int `yaml:"redis_db"`
	// LockTTLSeconds 是跨副本领导者锁的租约时长（秒），默认 60。
	//
	// 含义：持有者崩溃后，该键最多被阻塞这么久就能被其他副本接手。
	// 太小会让慢推理被误判为崩溃（两个副本同时算，白费算力）；
	// 太大则崩溃后的恢复变慢。
	LockTTLSeconds int `yaml:"lock_ttl_seconds"`
}

// SemanticCacheConfig 是 ECHO-32 语义缓存的跨模块配置契约。
//
// 它只描述参数，不选择或初始化任何外部服务。M8 消费它实现检索与缓存，
// M12 负责装配；M0 不进行网络访问。enabled 缺省为 false，避免未完成的
// 语义检索在升级配置后意外进入请求路径。
type SemanticCacheConfig struct {
	Enabled bool `yaml:"enabled"`
	// Mode 只能是 shadow 或 enforce。shadow 只记录候选与评估，不返回语义缓存答案。
	Mode string `yaml:"mode"`
	// KnowledgeRevision 是检索语料、系统提示词或知识快照的版本边界；启用时必填。
	KnowledgeRevision string `yaml:"knowledge_revision"`

	ContextWindowTokens  int                       `yaml:"context_window_tokens"`
	ChunkTokens          int                       `yaml:"chunk_tokens"`
	ChunkOverlapTokens   int                       `yaml:"chunk_overlap_tokens"`
	DenseCandidates      int                       `yaml:"dense_candidates"`
	SparseCandidates     int                       `yaml:"sparse_candidates"`
	FusedCandidates      int                       `yaml:"fused_candidates"`
	RerankCandidates     int                       `yaml:"rerank_candidates"`
	QueryBudgetMS        int                       `yaml:"query_budget_ms"`
	ProfileQueueCapacity int                       `yaml:"profile_queue_capacity"`
	MaxEntries           int                       `yaml:"max_entries"`
	TTLSeconds           int                       `yaml:"ttl_seconds"`
	ShadowSampleRatio    float64                   `yaml:"shadow_sample_ratio"`
	Score                SemanticScoreConfig       `yaml:"score"`
	Embedding            SemanticEmbeddingConfig   `yaml:"embedding"`
	VectorStore          SemanticVectorStoreConfig `yaml:"vector_store"`
	Reranker             SemanticRerankerConfig    `yaml:"reranker"`
}

// SemanticScoreConfig 是证据约束判定的四项分数与安全阈值。
// 四个权重在启用 L3 时必须全部非负且和为 1。
type SemanticScoreConfig struct {
	Question  float64 `yaml:"question"`
	Evidence  float64 `yaml:"evidence"`
	Session   float64 `yaml:"session"`
	Slots     float64 `yaml:"slots"`
	Threshold float64 `yaml:"threshold"`
	Margin    float64 `yaml:"margin"`
}

// SemanticEmbeddingConfig 描述查询和异步 Context Profile 使用的向量服务。
// API key 必须由环境变量展开，不能直接写入仓库配置。
type SemanticEmbeddingConfig struct {
	Endpoint  string `yaml:"endpoint"`
	Model     string `yaml:"model"`
	APIKey    string `yaml:"api_key"`
	TimeoutMS int    `yaml:"timeout_ms"`
}

// SemanticVectorStoreConfig 描述语义索引。driver=memory 仅允许 shadow 开发与单元测试；
// enforce 必须使用 qdrant，以保证重启后索引与版本边界可追溯。
type SemanticVectorStoreConfig struct {
	Driver     string `yaml:"driver"`
	Address    string `yaml:"address"`
	Collection string `yaml:"collection"`
	APIKey     string `yaml:"api_key"`
}

// SemanticRerankerConfig 描述 Top-N 候选的交叉重排服务。
type SemanticRerankerConfig struct {
	Endpoint  string `yaml:"endpoint"`
	Model     string `yaml:"model"`
	APIKey    string `yaml:"api_key"`
	TimeoutMS int    `yaml:"timeout_ms"`
}

// Load 读取配置文件，展开环境变量占位符，并完成校验。
func Load(path string) (*Config, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("读取配置文件失败: %w", err)
	}

	expanded, err := expandEnv(string(raw))
	if err != nil {
		return nil, err
	}

	var cfg Config
	dec := yaml.NewDecoder(strings.NewReader(expanded))
	dec.KnownFields(true) // 拼错的配置项必须报错，而不是被静默忽略
	if err := dec.Decode(&cfg); err != nil {
		return nil, fmt.Errorf("解析配置文件失败: %w", err)
	}

	if err := cfg.Validate(); err != nil {
		return nil, err
	}
	return &cfg, nil
}

// expandEnv 展开 ${VAR} 与 ${VAR:-default}。
// 未设置且无默认值的占位符会返回错误，避免把字面量 "${X}" 当成密钥使用。
func expandEnv(s string) (string, error) {
	var missing []string
	out := envRefPattern.ReplaceAllStringFunc(s, func(m string) string {
		groups := envRefPattern.FindStringSubmatch(m)
		name := groups[1]
		if v, ok := os.LookupEnv(name); ok {
			return v
		}
		// `:-` 后可以合法地为空（例如功能默认关闭时的可选凭据）。
		// 不能只判断 groups[2] 是否非空，否则 `${OPTIONAL:-}` 会被误报为
		// 缺失环境变量，无法表达“缺失时安全地使用空字符串”。
		if strings.Contains(m, ":-") {
			return groups[2]
		}
		missing = append(missing, name)
		return ""
	})
	if len(missing) > 0 {
		return "", fmt.Errorf("配置引用了未设置的环境变量: %s", strings.Join(missing, ", "))
	}
	return out, nil
}

// Validate 校验配置的完整性。
func (c *Config) Validate() error {
	var errs []error

	if strings.TrimSpace(c.Server.Listen) == "" {
		errs = append(errs, errors.New("server.listen 不能为空"))
	}
	if len(c.Models) == 0 {
		errs = append(errs, errors.New("至少需要配置一个模型（models）"))
	}
	if !c.Auth.AllowAnonymous && len(c.Auth.APIKeys) == 0 {
		errs = append(errs, errors.New("auth.api_keys 为空时必须显式设置 auth.allow_anonymous 才能启动"))
	}

	seenModel := make(map[string]bool, len(c.Models))
	seenEndpoint := make(map[string]bool)
	for i, m := range c.Models {
		where := fmt.Sprintf("models[%d]", i)
		if strings.TrimSpace(m.Name) == "" {
			errs = append(errs, fmt.Errorf("%s.name 不能为空", where))
			continue
		}
		if seenModel[m.Name] {
			errs = append(errs, fmt.Errorf("%s.name 重复: %s", where, m.Name))
		}
		seenModel[m.Name] = true

		if m.BackendModel == "" {
			// 未显式指定时沿用对外模型名，保持"业务无感"。
			c.Models[i].BackendModel = m.Name
		}
		if strings.TrimSpace(m.CacheRevision) == "" {
			// 保留旧配置的行为，但将有效值写回强类型配置，后续调用方只从
			// CacheRevision 读取，版本来源不会散落在接入层的推断逻辑里。
			c.Models[i].CacheRevision = c.Models[i].BackendModel
		}
		if len(m.Endpoints) == 0 {
			errs = append(errs, fmt.Errorf("%s 未配置任何后端实例（endpoints）", where))
		}
		if m.MaxContext < 0 {
			errs = append(errs, fmt.Errorf("%s.max_context 不能为负数", where))
		}

		for j, e := range m.Endpoints {
			ewhere := fmt.Sprintf("%s.endpoints[%d]", where, j)
			if strings.TrimSpace(e.ID) == "" {
				errs = append(errs, fmt.Errorf("%s.id 不能为空", ewhere))
			}
			if seenEndpoint[e.ID] {
				errs = append(errs, fmt.Errorf("%s.id 全局重复: %s", ewhere, e.ID))
			}
			seenEndpoint[e.ID] = true

			if !strings.HasPrefix(e.URL, "http://") && !strings.HasPrefix(e.URL, "https://") {
				errs = append(errs, fmt.Errorf("%s.url 必须是 http/https 地址: %q", ewhere, e.URL))
			}
			if c.Models[i].Endpoints[j].Weight <= 0 {
				// 缺省权重为 1，表示与其他实例等价。
				c.Models[i].Endpoints[j].Weight = 1
			}
		}
	}

	switch c.Logging.Level {
	case "", "debug", "info", "warn", "error":
	default:
		errs = append(errs, fmt.Errorf("logging.level 取值非法: %q", c.Logging.Level))
	}

	switch c.Cache.L2.Driver {
	case "", "memory", "redis":
	default:
		errs = append(errs, fmt.Errorf("cache.l2.driver 取值非法: %q（可选 memory / redis）", c.Cache.L2.Driver))
	}
	if c.Cache.L2.Driver == "redis" && strings.TrimSpace(c.Cache.L2.RedisAddr) == "" {
		errs = append(errs, errors.New("cache.l2.driver=redis 时必须配置 cache.l2.redis_addr"))
	}
	if a := c.Cache.L1.Admission; a != nil {
		if a.MinFrequency < 0 {
			errs = append(errs, errors.New("cache.l1.admission.min_frequency 不能为负数"))
		}
		if a.Counters < 0 {
			errs = append(errs, errors.New("cache.l1.admission.counters 不能为负数"))
		}
		if a.ResetAfter < 0 {
			errs = append(errs, errors.New("cache.l1.admission.reset_after 不能为负数"))
		}
	}
	if l3 := c.Cache.L3; l3 != nil {
		switch l3.Mode {
		case "", "shadow", "enforce":
		default:
			errs = append(errs, fmt.Errorf("cache.l3.mode 取值非法: %q（可选 shadow / enforce）", l3.Mode))
		}
		if l3.Enabled && !c.Cache.Enabled {
			errs = append(errs, errors.New("cache.l3.enabled=true 时必须同时启用 cache.enabled"))
		}
		for _, item := range []struct {
			name string
			val  int
		}{
			{"cache.l3.context_window_tokens", l3.ContextWindowTokens},
			{"cache.l3.chunk_tokens", l3.ChunkTokens},
			{"cache.l3.chunk_overlap_tokens", l3.ChunkOverlapTokens},
			{"cache.l3.dense_candidates", l3.DenseCandidates},
			{"cache.l3.sparse_candidates", l3.SparseCandidates},
			{"cache.l3.fused_candidates", l3.FusedCandidates},
			{"cache.l3.rerank_candidates", l3.RerankCandidates},
			{"cache.l3.query_budget_ms", l3.QueryBudgetMS},
			{"cache.l3.profile_queue_capacity", l3.ProfileQueueCapacity},
			{"cache.l3.max_entries", l3.MaxEntries},
			{"cache.l3.ttl_seconds", l3.TTLSeconds},
			{"cache.l3.embedding.timeout_ms", l3.Embedding.TimeoutMS},
			{"cache.l3.reranker.timeout_ms", l3.Reranker.TimeoutMS},
		} {
			if item.val < 0 {
				errs = append(errs, fmt.Errorf("%s 不能为负数", item.name))
			}
		}
		if l3.ShadowSampleRatio < 0 || l3.ShadowSampleRatio > 1 || math.IsNaN(l3.ShadowSampleRatio) || math.IsInf(l3.ShadowSampleRatio, 0) {
			errs = append(errs, fmt.Errorf("cache.l3.shadow_sample_ratio 必须在 [0,1] 之间，实际 %v", l3.ShadowSampleRatio))
		}
		for _, item := range []struct {
			name string
			val  float64
		}{
			{"cache.l3.score.question", l3.Score.Question},
			{"cache.l3.score.evidence", l3.Score.Evidence},
			{"cache.l3.score.session", l3.Score.Session},
			{"cache.l3.score.slots", l3.Score.Slots},
			{"cache.l3.score.threshold", l3.Score.Threshold},
			{"cache.l3.score.margin", l3.Score.Margin},
		} {
			if item.val < 0 || math.IsNaN(item.val) || math.IsInf(item.val, 0) {
				errs = append(errs, fmt.Errorf("%s 必须为非负有限数，实际 %v", item.name, item.val))
			}
		}
		if l3.Enabled {
			if strings.TrimSpace(l3.KnowledgeRevision) == "" {
				errs = append(errs, errors.New("cache.l3.enabled=true 时必须配置 cache.l3.knowledge_revision"))
			}
			if l3.Mode != "shadow" && l3.Mode != "enforce" {
				errs = append(errs, errors.New("cache.l3.enabled=true 时必须显式配置 cache.l3.mode"))
			}
			if l3.ContextWindowTokens <= 0 || l3.ChunkTokens <= 0 || l3.ChunkOverlapTokens >= l3.ChunkTokens ||
				l3.DenseCandidates <= 0 || l3.SparseCandidates <= 0 || l3.FusedCandidates <= 0 || l3.RerankCandidates <= 0 ||
				l3.QueryBudgetMS <= 0 || l3.ProfileQueueCapacity <= 0 || l3.MaxEntries <= 0 || l3.TTLSeconds <= 0 ||
				l3.Embedding.TimeoutMS <= 0 || l3.Reranker.TimeoutMS <= 0 {
				errs = append(errs, errors.New("cache.l3.enabled=true 时所有容量、候选数、预算和超时必须为正数，且 chunk_overlap_tokens 必须小于 chunk_tokens"))
			}
			if l3.FusedCandidates > l3.DenseCandidates+l3.SparseCandidates || l3.RerankCandidates > l3.FusedCandidates {
				errs = append(errs, errors.New("cache.l3 候选数必须满足 fused_candidates <= dense_candidates + sparse_candidates 且 rerank_candidates <= fused_candidates"))
			}
			if l3.Score.Threshold <= 0 || l3.Score.Threshold > 1 || l3.Score.Margin <= 0 || l3.Score.Margin > 1 {
				errs = append(errs, errors.New("cache.l3.score.threshold 与 margin 必须在 (0,1] 之间"))
			}
			weights := l3.Score.Question + l3.Score.Evidence + l3.Score.Session + l3.Score.Slots
			if math.Abs(weights-1) > 1e-9 {
				errs = append(errs, fmt.Errorf("cache.l3.score 四项权重之和必须为 1，实际 %v", weights))
			}
			if strings.TrimSpace(l3.Embedding.Endpoint) == "" || strings.TrimSpace(l3.Embedding.Model) == "" ||
				strings.TrimSpace(l3.Reranker.Endpoint) == "" || strings.TrimSpace(l3.Reranker.Model) == "" {
				errs = append(errs, errors.New("cache.l3.enabled=true 时必须配置 embedding 与 reranker 的 endpoint 和 model"))
			}
			for _, item := range []struct {
				name string
				url  string
			}{
				{"cache.l3.embedding.endpoint", l3.Embedding.Endpoint},
				{"cache.l3.reranker.endpoint", l3.Reranker.Endpoint},
			} {
				if item.url != "" && !strings.HasPrefix(item.url, "http://") && !strings.HasPrefix(item.url, "https://") {
					errs = append(errs, fmt.Errorf("%s 必须是 http/https 地址: %q", item.name, item.url))
				}
			}
			switch l3.VectorStore.Driver {
			case "memory":
				if l3.Mode == "enforce" {
					errs = append(errs, errors.New("cache.l3.mode=enforce 不允许使用 memory vector_store"))
				}
			case "qdrant":
				if strings.TrimSpace(l3.VectorStore.Address) == "" || strings.TrimSpace(l3.VectorStore.Collection) == "" {
					errs = append(errs, errors.New("cache.l3.vector_store.driver=qdrant 时必须配置 address 和 collection"))
				}
			default:
				errs = append(errs, fmt.Errorf("cache.l3.vector_store.driver 取值非法: %q（可选 memory / qdrant）", l3.VectorStore.Driver))
			}
		}
	}

	// 路由权重必须非负：负权重会让某个因子变成"越大越好"，
	// 语义与成本函数相反，几乎必然是配置笔误，应当直接拒绝而不是默默生效。
	for _, w := range []struct {
		name string
		val  float64
	}{
		{"routing.weights.gpu", c.Routing.Weights.GPU},
		{"routing.weights.concurrency", c.Routing.Weights.Concurrency},
		{"routing.weights.ewma_ttft", c.Routing.Weights.EWMATTFT},
		{"routing.weights.tpot", c.Routing.Weights.TPOT},
		{"routing.weights.queue", c.Routing.Weights.Queue},
		{"routing.weights.context_mismatch", c.Routing.Weights.ContextMismatch},
		{"routing.weights.prefix_affinity", c.Routing.Weights.PrefixAffinity},
		{"routing.hysteresis_bonus", c.Routing.HysteresisBonus},
	} {
		if w.val < 0 || math.IsNaN(w.val) || math.IsInf(w.val, 0) {
			errs = append(errs, fmt.Errorf("%s 取值非法: %v（必须为非负数）", w.name, w.val))
		}
	}
	if c.Routing.EWMAAlpha != 0 && (c.Routing.EWMAAlpha <= 0 || c.Routing.EWMAAlpha >= 1) {
		errs = append(errs, fmt.Errorf("routing.ewma_alpha 必须在 (0,1) 之间，实际 %v", c.Routing.EWMAAlpha))
	}
	if c.Routing.TPOTNormalizeMS < 0 || math.IsNaN(c.Routing.TPOTNormalizeMS) || math.IsInf(c.Routing.TPOTNormalizeMS, 0) {
		errs = append(errs, fmt.Errorf("routing.tpot_normalize_ms 取值非法: %v（必须为非负有限数）", c.Routing.TPOTNormalizeMS))
	}
	if c.Breaker.FailureThreshold < 0 {
		errs = append(errs, errors.New("breaker.failure_threshold 不能为负数"))
	}
	if c.Breaker.CooldownMS < 0 {
		errs = append(errs, errors.New("breaker.cooldown_ms 不能为负数"))
	}
	if c.Collector.HealthIntervalMS < 0 || c.Collector.MetricsIntervalMS < 0 {
		errs = append(errs, errors.New("collector 的采集周期不能为负数"))
	}
	for _, spec := range c.Collector.MetricsLabelFilters {
		trimmed := strings.TrimSpace(spec)
		if trimmed == "" || trimmed == "*" {
			continue
		}
		key, value, ok := strings.Cut(trimmed, "=")
		if !ok || strings.TrimSpace(key) == "" || strings.TrimSpace(value) == "" {
			errs = append(errs, fmt.Errorf("collector.metrics_label_filters 条目 %q 必须为 标签=值 或 *", spec))
		}
	}
	if c.Prefix.TTLSeconds < 0 {
		errs = append(errs, errors.New("prefix.ttl_seconds 不能为负数"))
	}
	if c.Prefix.MaxInstancesPerPrefix < 0 {
		errs = append(errs, errors.New("prefix.max_instances_per_prefix 不能为负数"))
	}
	if c.Metrics.StatsIntervalMS < 0 {
		errs = append(errs, errors.New("metrics.stats_interval_ms 不能为负数"))
	}
	for _, q := range c.RateLimit.Tenants {
		if q.QPS < 0 || q.Burst < 0 {
			errs = append(errs, errors.New("rate_limit 的租户配额不能为负数"))
			break
		}
	}

	return errors.Join(errs...)
}

// MetricsInterval 返回状态同步周期。
func (c *Config) MetricsInterval() time.Duration {
	d := time.Duration(c.Metrics.StatsIntervalMS) * time.Millisecond
	if d <= 0 {
		return 5 * time.Second
	}
	return d
}

// RateLimitSettings 返回限流参数。
func (c *Config) RateLimitSettings() (enabled bool, ttl time.Duration, overrides map[string]TenantQuotaConf) {
	enabled = c.RateLimit.Enabled
	ttl = time.Duration(c.RateLimit.IdleTTLSeconds) * time.Second
	if ttl <= 0 {
		ttl = 10 * time.Minute
	}
	return enabled, ttl, c.RateLimit.Tenants
}

// PrefixOptions 返回前缀亲和目录参数，缺省项使用经过斟酌的默认值。
func (c *Config) PrefixOptions() (enabled bool, ttl time.Duration, maxInstances int) {
	enabled = c.Prefix.Enabled
	ttl = time.Duration(c.Prefix.TTLSeconds) * time.Second
	if ttl <= 0 {
		ttl = 5 * time.Minute
	}
	maxInstances = c.Prefix.MaxInstancesPerPrefix
	if maxInstances <= 0 {
		maxInstances = 8
	}
	return
}

// BreakerSettings 返回熔断器配置，缺省项使用保守默认值。
func (c *Config) BreakerSettings() (failure, success int, cooldown time.Duration) {
	failure, success = c.Breaker.FailureThreshold, c.Breaker.SuccessThreshold
	if failure <= 0 {
		failure = 3
	}
	if success <= 0 {
		success = 2
	}
	cooldown = time.Duration(c.Breaker.CooldownMS) * time.Millisecond
	if cooldown <= 0 {
		cooldown = 10 * time.Second
	}
	return
}

// CollectorIntervals 返回采集周期，缺省项使用默认值。
func (c *Config) CollectorIntervals() (health, metrics time.Duration) {
	health = time.Duration(c.Collector.HealthIntervalMS) * time.Millisecond
	if health <= 0 {
		health = 3 * time.Second
	}
	metrics = time.Duration(c.Collector.MetricsIntervalMS) * time.Millisecond
	if metrics <= 0 {
		metrics = 5 * time.Second
	}
	return
}

// Model 按对外模型名查找模型配置。
func (c *Config) Model(name string) (*ModelConfig, bool) {
	for i := range c.Models {
		if c.Models[i].Name == name {
			return &c.Models[i], true
		}
	}
	return nil, false
}

// APIKeySet 返回密钥集合，便于 O(1) 校验。
func (c *Config) APIKeySet() map[string]struct{} {
	set := make(map[string]struct{}, len(c.Auth.APIKeys))
	for _, k := range c.Auth.APIKeys {
		if k != "" {
			set[k] = struct{}{}
		}
	}
	return set
}
