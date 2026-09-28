// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 两阶段调度——硬过滤剔除不可用实例，多因子成本评分选出目标，并发放准入租约。
//       本模块是"选哪个实例"这一决策的唯一权威。
// 允许修改: 本文件、internal/routing/ 下的文件、config/*.yaml 中的 routing 段。
// 禁止修改: 其他模块不得复制过滤或评分规则；权重与门控默认值变更必须走接口文档。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---

// Package routing 实现两阶段调度：硬过滤 + 多因子成本评分。
//
// 设计依据（任务书 8.1）：
//
//	第一阶段 HardFilter：剔除模型/版本不匹配、健康检查失败、熔断打开、
//	                     上下文容量不足、已达并发上限的实例；
//	第二阶段 Cost 评分：对候选实例计算成本，取最低分；分差极小时用加权
//	                     随机打散，避免所有请求同时涌向同一节点。
//
// 为什么是"打分"而不是"规则优先级"：
// 规则优先级（先按显存排、显存相同再按并发排）在高维场景下会产生字典序偏差——
// 一个显存 0.30 但并发爆满的节点会排在显存 0.31 的空闲节点之前。
// 加权求和把多个维度折算到同一量纲，才能真实反映"综合成本"。
package routing

import (
	"fmt"
	"math"
	"math/rand"
	"sort"
	"strings"
	"sync"
	"time"

	"maas-smart-gateway/internal/registry"
)

// Weights 是成本函数的权重配置。
//
// 命名对应任务书 8.1 的成本函数：
//
//	Cost(i) = w1·GPU(i) + w2·Concurrency(i) + w3·EWMA_TTFT(i)
//	        + w4·EWMA_TPOT(i) + w5·Queue(i) + w6·ContextMismatch(i)
//	        − w7·PrefixAffinity(i)
type Weights struct {
	GPU             float64 `yaml:"gpu"`
	Concurrency     float64 `yaml:"concurrency"`
	EWMATTFT        float64 `yaml:"ewma_ttft"`
	TPOT            float64 `yaml:"tpot"`
	Queue           float64 `yaml:"queue"`
	ContextMismatch float64 `yaml:"context_mismatch"`
	PrefixAffinity  float64 `yaml:"prefix_affinity"`
}

// DefaultWeights 返回任务书建议的初值。
//
// 注意 PrefixAffinity 单独处理：它在成本函数里是**奖励项**（减号），
// 因此这里存的是正值，打分时做减法。
func DefaultWeights() Weights {
	return Weights{
		GPU:             0.25,
		Concurrency:     0.25,
		EWMATTFT:        0.20,
		TPOT:            0, // 默认关闭，必须先完成固定轨迹验证。
		Queue:           0.15,
		ContextMismatch: 0.15,
		PrefixAffinity:  0.20,
	}
}

// Validate 校验权重取值，权重必须非负。
func (w Weights) Validate() error {
	type named struct {
		name string
		val  float64
	}
	for _, n := range []named{
		{"gpu", w.GPU},
		{"concurrency", w.Concurrency},
		{"ewma_ttft", w.EWMATTFT},
		{"tpot", w.TPOT},
		{"queue", w.Queue},
		{"context_mismatch", w.ContextMismatch},
		{"prefix_affinity", w.PrefixAffinity},
	} {
		if n.val < 0 || math.IsNaN(n.val) || math.IsInf(n.val, 0) {
			return fmt.Errorf("权重 %s 取值非法: %v（必须为非负数）", n.name, n.val)
		}
	}
	return nil
}

// Sum 返回正向权重之和，用于归一化成本分到 0~1 区间。
func (w Weights) Sum() float64 {
	return w.GPU + w.Concurrency + w.EWMATTFT + w.TPOT + w.Queue + w.ContextMismatch
}

// Config 是调度器配置。
type Config struct {
	Weights Weights
	// EWMAAlpha 传递给注册中心用于更新平滑值。
	EWMAAlpha float64
	// MaxConcurrencyPerInstance 是单实例并发上限，超过则从候选中剔除。
	// 0 表示不限制。
	MaxConcurrencyPerInstance int64
	// TTFTNormalizeMS 是 EWMA TTFT 的归一化上界。
	// 超过该值一律记为 1.0。
	TTFTNormalizeMS float64
	// TPOTNormalizeMS 是 EWMA TPOT 的归一化上界（毫秒/token）。
	// TPOT 权重为 0 时该字段不影响成本。
	TPOTNormalizeMS float64
	// QueueNormalize 是队列深度的归一化上界。
	QueueNormalize float64
	// TieEpsilon 是判定"分差极小"的阈值，在此区间内用加权随机打散。
	TieEpsilon float64
	// HysteresisBonus 是给"当前已承载流量较多的节点"的迟滞奖励。
	//
	// 作用：防止两个节点得分极为接近时，请求在它们之间高频来回跳动。
	// 通过给正在服务的节点一点额外优势，让流量选择保持稳定。
	HysteresisBonus float64

	// ExplorationBonus 是给"长时间未被选中的实例"的探索奖励。
	//
	// 作用：打破"失宠 → 无流量 → 无新样本 → EWMA 保持旧值 → 继续失宠"
	// 的闭环。不加这一项时，两个同规格实例可能长期维持 70/30 的倾斜，
	// 使其中一个排队加深、整体 P99 变差。
	//
	// 幅度应远小于正常权重（默认成本的 2% 量级），
	// 只用于把被忽略的节点拉回竞争，不参与正常的负载权衡。
	ExplorationBonus float64

	// CumulativeShareMargin 是"派发份额门控"的余量。
	//
	// 含义：某实例近期派发占比超过公平份额 (1+CumulativeShareMargin) 倍时，
	// 亲和奖励被完全取消。两个健康实例下公平份额是 0.5，
	// 余量 0.5 意味着占比到 0.75 就归零。
	//
	// **默认关闭（0）**，这是消融实验的结论，不是偷懒：
	//
	//	开启（0.5）：5 轮 23 req/s，最大倾斜 3.0%，P99 452.0ms，吞吐 22.97 req/s
	//	关闭（0）  ：5 轮 23 req/s，最大倾斜 3.4%，P99 452.0ms，吞吐 22.88 req/s
	//
	// 差异完全落在噪声内。它最初是为"两个相同实例长期 80/20 倾斜"而加的，
	// 但倾斜的真正原因是熔断被客户端取消误触发（见 registry.OnRequestEndCanceled），
	// 修好之后倾斜自行消失——也就是说这道门控并不是倾斜的解药。
	//
	// 为什么选择关闭而不是保留默认开启：它在一种**合理**场景下是有害的——
	// 三个实例中有一个确实更慢时，流量本就该向快的两个集中，
	// 而这道门控会把这种集中误判为倾斜并取消亲和，白白丢掉前缀复用收益。
	// 没有任何实测收益、却在合理场景下有害的机制，不应该默认生效。
	//
	// 保留代码与配置项的理由：实例数较多（≥4）时它可能重新有价值，
	// 届时可用 cumulative_share_margin 开启而无需改代码。
	CumulativeShareMargin float64

	// ContextSafetyMarginTokens 是上下文容量判断的安全余量（token）。
	//
	// 为什么需要它：请求实际占用的上下文 = 输入 + **输出** + 模板开销。
	// 只按输入长度判断容量，会在"输入刚好放得下、但输出放不下"时把请求
	// 送进一个它装不下的实例，表现为后端报错或输出被截断——
	// 这类失败在压测里会被记成后端故障，掩盖了它其实是调度错误。
	// 默认 128：覆盖 chat 模板与少量输出，又不至于让容量判断过于保守。
	ContextSafetyMarginTokens int

	// ContextHardRatio 是上下文硬过滤阈值（相对 max_context 的比例）。
	//
	// ratio = required / max_context，超过该值即从候选中剔除。
	// 取 0.90 而不是 1.0：容量留下 10% 余量，避免把请求塞到容量边缘——
	// 边缘状态下 KV cache 几乎没有腾挪空间，后端更容易出现长尾延迟甚至失败。
	ContextHardRatio float64
}

// DefaultConfig 返回默认调度配置。
func DefaultConfig() Config {
	return Config{
		Weights:                   DefaultWeights(),
		EWMAAlpha:                 0.2,
		MaxConcurrencyPerInstance: 64,
		TTFTNormalizeMS:           3000,
		TPOTNormalizeMS:           50,
		QueueNormalize:            16,
		TieEpsilon:                0.02,
		HysteresisBonus:           0.0,
		ExplorationBonus:          0.02,
		CumulativeShareMargin:     0, // 默认关闭，理由见 Config.CumulativeShareMargin
		ContextSafetyMarginTokens: 128,
		ContextHardRatio:          0.90,
	}
}

// FilterReason 说明一个实例为何被剔除。
type FilterReason string

// 硬过滤的剔除原因。
const (
	ReasonNotHealthy   FilterReason = "节点不健康"
	ReasonBreakerOpen  FilterReason = "熔断已打开"
	ReasonContextFull  FilterReason = "上下文容量不足"
	ReasonConcurrency  FilterReason = "已达并发上限"
	ReasonModelMissing FilterReason = "模型不在该实例上"
)

// Rejected 记录一个被剔除的实例及原因。
type Rejected struct {
	InstanceID string
	Reason     FilterReason
	Detail     string
}

// ScoreBreakdown 是一次打分的完整明细，用于决策日志与消融实验。
type ScoreBreakdown struct {
	InstanceID string

	// 各归一化后的因子取值（0~1，亲和度为 0~1 的奖励）
	GPUNorm         float64
	ConcurrencyNorm float64
	TTFTNorm        float64
	TPOTNorm        float64
	QueueNorm       float64
	ContextNorm     float64
	AffinityNorm    float64

	// ContextRatio 是"请求需要的上下文 / 实例上限"，用于解释 ContextNorm
	// 为什么高：是"容量浪费"（ratio 很小）还是"逼近上限"（ratio 接近 0.9）。
	// 只看 ContextNorm 无法区分这两种完全相反的成因。
	ContextRatio float64

	// EffectiveInflight 是"真实在途 + 未提交预留"，即硬过滤与并发归一化
	// 实际使用的口径。RawInflight 是注册中心侧的真实在途计数。
	// 两者分开暴露，是为了让"为什么这个实例被判定为繁忙"可直接核对。
	EffectiveInflight int64

	// AffinityRaw 是未经过负载门控的原始亲和度。
	AffinityRaw float64
	// AffinityGate 是负载门控系数（0~1）。两者相乘得到 AffinityNorm。
	//
	// 把这两个值单独暴露出来，是为了让决策日志与消融实验能回答
	// "亲和的收益到底有多少被负载保护吃掉了"——这是调优时最常见的问题。
	AffinityGate float64

	// InstantGate / DispatchGate 是 AffinityGate 的两个分量，最终值取两者最小值。
	//
	//	InstantGate   绝对负载 + 瞬时并发占比门控
	//	DispatchGate  近期派发份额门控
	//
	// 分开暴露的理由：只看最终值无法判断亲和是被"实例太忙"取消的
	// 还是被"份额超了"取消的，而这两者的处置方式完全不同。
	InstantGate  float64
	DispatchGate float64
	// DispatchShare 是该实例近期的派发占比，用于验证倾斜是否真的被察觉。
	DispatchShare float64

	// 各因子对最终成本的贡献（含权重），便于解释"主要是什么因素决定的"
	Contribution map[string]float64

	// TTFTStale 表示该实例的 EWMA 因信号陈旧而未被直接采用，
	// 而是向集群中位数回退。详见 applyStalenessDecay。
	TTFTStale bool
	// TPOTStale 表示 decode 时延样本过期，已向集群中位数回退。
	TPOTStale bool

	// ExplorationBonus 是本次打分中"探索奖励"实际扣减的成本。
	// 大于 0 说明该实例因长时间未被选中而获得了额外机会。
	ExplorationBonus float64

	// Cost 是最终成本分，越小越优先。
	Cost float64
	// Raw 是归一化前的主要原始值，便于人工核对。
	RawTTFTMS    float64
	RawTPOTMS    float64
	RawInflight  int64
	RawQueue     int64
	RawGPU       float64
	GPUDataValid bool
}

// Decision 是一次调度决策的完整记录。
type Decision struct {
	Model    string
	Chosen   string
	Cost     float64
	Strategy string

	// 关键：记录为什么没选别人。这是"决策日志可解释"的核心证据，
	// 也是消融实验（逐个关闭特征看收益变化）的数据基础。
	Candidates []ScoreBreakdown
	Rejected   []Rejected

	// ClusterMedianTTFTMS 记录本次决策使用的集群中位数，
	// 用于说明新节点的 EWMA 初值来源。
	ClusterMedianTTFTMS float64
	// ClusterMedianTPOTMS 是 TPOT 冷启动与陈旧回退使用的集群中位数。
	ClusterMedianTPOTMS float64
}

// Explain 生成决策的可读说明，写入访问日志。
func (d *Decision) Explain() string {
	if d == nil {
		return ""
	}
	var sb strings.Builder
	sb.WriteString("选中 ")
	sb.WriteString(d.Chosen)
	sb.WriteString(fmt.Sprintf(" (cost=%.4f, 策略=%s)", d.Cost, d.Strategy))
	if len(d.Rejected) > 0 {
		sb.WriteString("; 剔除 ")
		for i, r := range d.Rejected {
			if i > 0 {
				sb.WriteString(", ")
			}
			sb.WriteString(r.InstanceID)
			sb.WriteString("(")
			sb.WriteString(string(r.Reason))
			sb.WriteString(")")
		}
	}
	return sb.String()
}

// TopFactors 返回贡献最大的前 n 个因子，用于日志里一句话说明决策依据。
func (b *ScoreBreakdown) TopFactors(n int) []string {
	type kv struct {
		k string
		v float64
	}
	items := make([]kv, 0, len(b.Contribution))
	for k, v := range b.Contribution {
		items = append(items, kv{k, v})
	}
	sort.Slice(items, func(i, j int) bool {
		return math.Abs(items[i].v) > math.Abs(items[j].v)
	})
	if n > len(items) {
		n = len(items)
	}
	out := make([]string, 0, n)
	for i := 0; i < n; i++ {
		out = append(out, fmt.Sprintf("%s=%.3f", items[i].k, items[i].v))
	}
	return out
}

// Estimator 提供请求侧的上下文长度估计，用于计算上下文不匹配度。
type Estimator interface {
	// EstimateContextTokens 估算请求需要的上下文长度（Token 数）。
	EstimateContextTokens(model string, body []byte) int
}

// AffinityProvider 提供前缀亲和度查询（P3 阶段接入）。
type AffinityProvider interface {
	// Affinity 返回 0~1 的亲和度：1 表示该实例很可能已缓存该前缀。
	Affinity(model, instanceID string, body []byte) float64
}

// Scheduler 实现两阶段调度。
type Scheduler struct {
	cfg      Config
	reg      *registry.Registry
	est      Estimator
	affinity AffinityProvider

	// mu 保护随机源与决策统计。
	mu  sync.Mutex
	rnd *rand.Rand
	// reserved 记录各实例已派发但尚未结束的请求数（乐观预留）。
	// 详见 reserve 的说明。
	reserved map[string]*reservation

	// dispatches 是各实例的**指数衰减**派发计数，用于计算稳定的流量份额。
	// 相比瞬时并发，这个量才能真正反映"某一侧是否长期占据多数流量"。
	// 详见 dispatchShare 的说明。
	dispatches    map[string]float64
	dispatchTotal float64

	// 决策日志开关
	logDecisions bool

	// 统计
	totalDecisions int64
	filteredOut    int64
}

// NewScheduler 创建调度器。
func NewScheduler(cfg Config, reg *registry.Registry, est Estimator) (*Scheduler, error) {
	if err := cfg.Weights.Validate(); err != nil {
		return nil, err
	}
	if cfg.TTFTNormalizeMS <= 0 {
		cfg.TTFTNormalizeMS = 3000
	}
	if cfg.TPOTNormalizeMS <= 0 {
		cfg.TPOTNormalizeMS = 50
	}
	if cfg.QueueNormalize <= 0 {
		cfg.QueueNormalize = 16
	}
	if cfg.TieEpsilon <= 0 {
		cfg.TieEpsilon = 0.02
	}
	return &Scheduler{
		cfg: cfg,
		reg: reg,
		est: est,
		// 固定种子不可取：那会让所有网关副本做出完全相同的选择，
		// 在压测里表现为"打散失效"。这里用时间种子。
		rnd:          rand.New(rand.NewSource(time.Now().UnixNano())),
		logDecisions: true,
	}, nil
}

// SetAffinityProvider 注入前缀亲和度提供者（P3 阶段调用）。
func (s *Scheduler) SetAffinityProvider(p AffinityProvider) { s.affinity = p }

// SetWeights 热更新权重，返回是否成功。
func (s *Scheduler) SetWeights(w Weights) error {
	if err := w.Validate(); err != nil {
		return err
	}
	s.mu.Lock()
	s.cfg.Weights = w
	s.mu.Unlock()
	return nil
}

// Weights 返回当前权重。
func (s *Scheduler) Weights() Weights {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.cfg.Weights
}

// SetLogDecisions 控制是否记录决策明细（压测时可关闭以降低开销）。
func (s *Scheduler) SetLogDecisions(on bool) {
	s.mu.Lock()
	s.logDecisions = on
	s.mu.Unlock()
}

// Stats 返回调度器统计。
func (s *Scheduler) Stats() (decisions, filteredOut int64) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.totalDecisions, s.filteredOut
}

// Pick 执行一次调度决策，并返回一个准入租约。
// needContextTokens 为请求预估的上下文长度，用于容量与不匹配度计算。
//
// 返回值中的 *Lease 是本轮修复的核心（见 Lease 的说明）：
// 调用方必须么 Commit（正常路径）要么 Cancel（提前返回），否则预留会一直挂着。
// 惯用法：
//
//	view, dec, lease, err := sched.Pick(model, body)
//	if err != nil { return err }
//	defer lease.Cancel()   // 任何提前返回都自动释放预留
//	inst.OnRequestStart()
//	lease.Commit()         // 预留立刻移交，此后只算一份
func (s *Scheduler) Pick(model string, body []byte) (registry.InstanceView, *Decision, *Lease, error) {
	return s.PickExcluding(model, body, nil)
}

// PickExcluding 与 Pick 相同，但把 exclude 中的实例排除在候选之外。
//
// 用途是跨节点重试：第一次失败的实例不应被再次选中——
// 在同一个坏节点上重试只会把延迟翻倍，还多烧一次后端资源。
//
// 全部候选都被排除时返回 ErrNoEndpoint 而不是 ErrAllAtCapacity：
// "没有别的节点可试了"与"大家都忙"是两件事，前者说明重试没有意义，
// 后者说明应当退避后再试。
func (s *Scheduler) PickExcluding(model string, body []byte, exclude map[string]bool) (registry.InstanceView, *Decision, *Lease, error) {
	s.mu.Lock()
	weights := s.cfg.Weights
	cfg := s.cfg
	s.mu.Unlock()

	views := s.reg.Instances(model)
	if len(exclude) > 0 {
		kept := make([]registry.InstanceView, 0, len(views))
		for _, v := range views {
			if exclude[v.ID] {
				continue
			}
			kept = append(kept, v)
		}
		views = kept
	}
	if len(views) == 0 {
		return registry.InstanceView{}, nil, nil, ErrNoEndpoint
	}

	needTokens := 0
	if s.est != nil {
		needTokens = s.est.EstimateContextTokens(model, body)
	}
	// 实际占用 = 输入 + 输出 + 模板开销。只按输入判断容量会在
	// "输入放得下、输出放不下"时把请求送进装不下它的实例。
	requiredTokens := needTokens + cfg.ContextSafetyMarginTokens

	decision := &Decision{Model: model, Candidates: []ScoreBreakdown{}, Rejected: []Rejected{}}

	// ---------- 第一阶段：硬过滤 ----------
	candidates := make([]registry.InstanceView, 0, len(views))
	for _, v := range views {
		if reason, detail, drop := s.hardFilter(v, requiredTokens, cfg.ContextHardRatio); drop {
			decision.Rejected = append(decision.Rejected, Rejected{
				InstanceID: v.ID, Reason: reason, Detail: detail,
			})
			continue
		}
		candidates = append(candidates, v)
	}

	if len(candidates) == 0 {
		s.mu.Lock()
		s.filteredOut++
		s.mu.Unlock()
		// 区分"后端坏了"与"后端只是忙"。
		//
		// 若全部实例都仅因并发上限被剔除，说明系统是健康的、只是过载，
		// 应当返回可重试的错误（503 + Retry-After）而不是 502。
		// 详见 ErrAllAtCapacity 的说明。
		if allAtCapacity(decision.Rejected) {
			return registry.InstanceView{}, decision, nil, ErrAllAtCapacity
		}
		return registry.InstanceView{}, decision, nil, ErrNoEndpoint
	}

	// ---------- 第二阶段：成本评分 ----------
	// 计算打分的基准集群统计。
	//
	// TTFT 基准只用**新鲜样本**估计：陈旧样本携带的是过期信息，
	// 参与估计会把基准本身带偏（详见 freshMedianTTFT 的说明）。
	stats := s.reg.Stats(model)
	stats.MedianTTFTMS = freshMedianTTFT(views, stats.MedianTTFTMS)
	stats.MedianTPOTMS = freshMedianTPOT(views, stats.MedianTPOTMS)
	decision.ClusterMedianTTFTMS = stats.MedianTTFTMS
	decision.ClusterMedianTPOTMS = stats.MedianTPOTMS

	scored := make([]ScoreBreakdown, 0, len(candidates))
	for _, v := range candidates {
		b := s.score(v, requiredTokens, stats, weights, body)
		scored = append(scored, b)
	}
	decision.Candidates = scored

	// 找最低成本。
	sort.SliceStable(scored, func(i, j int) bool { return scored[i].Cost < scored[j].Cost })
	best := scored[0]

	// 分差极小时用加权随机打散，避免所有请求同时涌向同一个节点。
	// 这是"抖动"与"稳定"之间的关键平衡点：完全按最低分会在
	// 两个几乎等价的节点间产生确定性偏好，失去负载均衡意义。
	preferred := best
	strategy := "lowest_cost"
	if len(scored) > 1 && (scored[1].Cost-best.Cost) <= cfg.TieEpsilon {
		preferred = s.pickRandomAmongTies(scored, best.Cost, cfg.TieEpsilon, weights)
		strategy = "tie_break_weighted_random"
	}

	// ---------- 第三阶段：原子准入 ----------
	//
	// 为什么必须把"检查并发上限"和"占住名额"合成一个原子步骤：
	//
	//	硬过滤里的并发检查是**读**，reserve 是**写**。两者之间隔着打分与
	//	排序，中间有可观的时间窗。一批并发决策会在这个窗口里
	//	**同时读到同一个旧值、同时通过检查**，然后一起 reserve——
	//	于是全部被接纳，实例并发冲到上限之上。
	//
	//	实测证据：3 个实例、上限 8、100 个并发 goroutine，
	//	仅靠"先检查后预留"时并发峰值达到 10~13（上限的 1.25~1.6 倍）。
	//	这不是理论问题：超卖直接变成后端的排队深度，而排队正是 P99 的主要来源。
	//
	// 现在的顺序：按成本从低到高**依次尝试原子预留**，第一个成功的就是选中者。
	// 首选仍是原来的最低成本（或 tie-break 结果），它失败时自然退到次优——
	// 这比"直接拒绝"更好：容量还在别的实例上，没必要让请求失败。
	maxConc := s.maxConcPerInstance()
	order := make([]ScoreBreakdown, 0, len(scored))
	order = append(order, preferred)
	for _, c := range scored {
		if c.InstanceID != preferred.InstanceID {
			order = append(order, c)
		}
	}

	for _, c := range order {
		if s.tryReserve(c.InstanceID, maxConc) {
			decision.Chosen = c.InstanceID
			decision.Cost = c.Cost
			decision.Strategy = strategy
			s.mu.Lock()
			s.totalDecisions++
			s.mu.Unlock()
			// 回查选中实例的完整信息。
			for _, v := range candidates {
				if v.ID == c.InstanceID {
					return v, decision, s.newLease(v.ID), nil
				}
			}
			break
		}
		decision.Rejected = append(decision.Rejected, Rejected{
			InstanceID: c.InstanceID,
			Reason:     ReasonConcurrency,
			Detail:     fmt.Sprintf("原子预留失败：实时在途 + 预留已达上限 %d", maxConc),
		})
	}

	// 全部候选都在准入这一步被拒：系统健康但过载，调用方应收到 503 + Retry-After。
	s.mu.Lock()
	s.filteredOut++
	s.mu.Unlock()
	return registry.InstanceView{}, decision, nil, ErrAllAtCapacity
}

// maxConcPerInstance 读取单实例并发上限。
func (s *Scheduler) maxConcPerInstance() int64 {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.cfg.MaxConcurrencyPerInstance
}

// tryReserve 原子地尝试为实例预留一个名额。
//
// 返回 false 表示"实时在途 + 已有预留"已达上限，调用方应退到下一个候选。
//
// 锁的顺序：先拿调度器锁，再读注册中心（读锁）。注册中心不认识调度器，
// 因此不存在反向的锁依赖，不会构成环。
//
// 读的顺序（先预留、后实时在途）见 effectiveInflight 的说明：
// 反过来会出现"漏算一个正在占用的名额"的情况，方向是危险的。
func (s *Scheduler) tryReserve(instanceID string, maxConc int64) bool {
	if instanceID == "" {
		return false
	}
	s.mu.Lock()
	defer s.mu.Unlock()

	var live int64
	if s.reg != nil {
		if inst := s.reg.Get(instanceID); inst != nil {
			live = inst.InFlight()
		}
	}

	if s.reserved == nil {
		s.reserved = make(map[string]*reservation)
	}
	r, ok := s.reserved[instanceID]
	if !ok {
		r = &reservation{}
		s.reserved[instanceID] = r
	} else if r.count > 0 && time.Since(r.updatedAt) > reservationTTL {
		// 超时自愈：泄漏的预留不应永久占着名额。
		r.count = 0
	}

	if maxConc > 0 && live+int64(r.count) >= maxConc {
		return false
	}

	r.count++
	r.updatedAt = time.Now()

	// 累加派发计数：公平份额门控需要一个**稳定**的份额度量，
	// 见 dispatchShare 的说明。
	//
	// 只有真正被接纳的请求才计入派发份额——被拒绝的尝试若也计数，
	// 会让"份额"反映的是尝试次数而不是实际流量，门控据此做出的判断没有意义。
	//
	// 用指数衰减而不是固定窗口：固定窗口在每个窗口边界都要清零，
	// 清零后份额在重新积累到足够样本之前不可用，形成周期性盲区；
	// 衰减则让每一次派发都平滑地挤压历史，任何时刻都有可用的度量。
	if s.dispatches == nil {
		s.dispatches = make(map[string]float64, 4)
	}
	for id := range s.dispatches {
		s.dispatches[id] *= dispatchDecay
	}
	s.dispatchTotal *= dispatchDecay
	s.dispatches[instanceID]++
	s.dispatchTotal++
	return true
}

// Lease 是一次调度决策的准入租约。
//
// 它修复的是一个"双计数"缺陷。原实现的生命周期是：
//
//	Pick          → reserve(id)          预留 +1
//	OnRequestStart→ Concurrency +1       真实在途 +1
//	请求结束       → defer Release(id)    预留 -1
//
// 于是**整个请求期间**该实例的 effectiveInflight = 真实在途 + 预留 = 2。
// 在并发上限为 4 的实例上，只要 2 个请求在飞，硬过滤与评分就会认为它已经满了——
// 把一个半空的实例判成满载，把流量赶向其它实例，甚至在全部实例都"看起来满"
// 时返回 503。并发越高，这个偏差越大（上限 N 的实例实际只能容纳 N/2）。
//
// 正确的生命周期是让预留的使命在**真实在途生效那一刻**就结束：
//
//	view, dec, lease, err := Pick(...)
//	defer lease.Cancel()    // 任何提前返回都自动释放预留
//	inst.OnRequestStart()   // 真实在途 +1
//	lease.Commit()          // 预留移交：此后该请求只被计一次
//
// Commit 与 Cancel 都幂等，且都只释放一次预留；
// 先 Commit 后 Cancel（defer 的常规顺序）不会重复扣减。
type Lease struct {
	s          *Scheduler
	instanceID string

	mu        sync.Mutex
	done      bool
	committed bool
}

// newLease 构造一个已持有预留的租约。
func (s *Scheduler) newLease(instanceID string) *Lease {
	return &Lease{s: s, instanceID: instanceID}
}

// InstanceID 返回租约对应的实例。
func (l *Lease) InstanceID() string {
	if l == nil {
		return ""
	}
	return l.instanceID
}

// Commit 把预留移交给真实在途计数。
//
// 调用时机：必须在 inst.OnRequestStart() **之后**。
// 提前调用会让"决策 → 计数"的环路出现一个空窗：预留已释放而真实计数还没加上，
// 同批次的其它决策就会重复选中同一个实例——那正是预留要解决的问题。
func (l *Lease) Commit() {
	if l == nil || l.s == nil {
		return
	}
	l.mu.Lock()
	if l.done {
		l.mu.Unlock()
		return
	}
	l.done, l.committed = true, true
	l.mu.Unlock()
	l.s.releaseReservation(l.instanceID)
}

// Cancel 释放预留而不提交。
//
// 用于所有"选点之后、发出请求之前"的提前返回路径（选点失败、请求体改写失败等）。
// 没有它，这些路径上的预留只能等 30 秒 TTL 自愈——
// 期间该实例会被持续低估，属于"一个错误分支导致的长期调度偏差"。
func (l *Lease) Cancel() {
	if l == nil || l.s == nil {
		return
	}
	l.mu.Lock()
	if l.done {
		l.mu.Unlock()
		return
	}
	l.done = true
	l.mu.Unlock()
	l.s.releaseReservation(l.instanceID)
}

// Committed 报告租约是否已提交，供测试与诊断使用。
func (l *Lease) Committed() bool {
	if l == nil {
		return false
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.committed
}

// reserve 为实例预留一个名额（不检查并发上限）。
//
// 绝大多数调用方应该走 Pick 的原子准入路径（tryReserve）。
// 这个不带上限检查的版本只用于测试与诊断脚本中手工构造"已有预留"的场景。
func (s *Scheduler) reserve(instanceID string) {
	s.tryReserve(instanceID, 0)
}

const dispatchDecay = 0.995

// dispatchShare 返回某实例在近期派发中的占比。
//
// 为什么不能只用瞬时并发做公平判断：
//
//	公平份额门控原本读 `Signals.Concurrency`（当前在途数），
//	但并发数波动极大——实测 23 req/s 下两个实例的在途数是 8 与 2，
//	占比 80%/20%。按"超过 2 倍公平份额才取消亲和"的规则，
//	80% 离 200% 的门槛还差得远，**门控完全不生效**。
//	结果是亲和形成自增强闭环：某一侧占先后持续占据约 80% 流量。
//
//	派发计数是累积量，比瞬时并发稳定一个数量级，
//	能真实反映"这一侧是不是长期拿走了大部分流量"。
//
// 返回 (占比, 是否可用)。样本不足时返回 false，调用方退回用瞬时并发。
func (s *Scheduler) dispatchShare(instanceID string) (float64, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()

	if s.dispatchTotal < dispatchMinSamples {
		// 样本太少，占比不可信（例如刚启动时只有 1 次派发）。
		return 0, false
	}
	return s.dispatches[instanceID] / s.dispatchTotal, true
}

// dispatchMinSamples 是派发份额可用的最小有效样本量。
//
// 衰减计数的有效样本量约为 1/(1-dispatchDecay) = 200，
// 取 30 作为下限：低于它说明服务刚启动或长时间空闲，
// 此时占比的分母太小、噪声太大，不如让调用方退回瞬时并发。
//
// 注意阈值不能取得太高：样本是从 0 开始积累的，
// 门槛就是"门控失效期"的长度。30 次派发在 23 req/s 下约 1.3 秒，
// 而若取 200（即一个完整窗口），服务启动后头 8.7 秒门控都不生效，
// 足够亲和把倾斜建立起来。
const dispatchMinSamples = 30.0

// releaseReservation 释放一次预留。
//
// 由 Lease.Commit（预留移交给真实在途）与 Lease.Cancel（提前返回）调用。
// 手工调用它只应该出现在"确实需要绕过租约"的场景；正常请求路径一律走租约，
// 否则又会回到"某条分支漏掉释放、预留长期偏高"的老问题上。
func (s *Scheduler) releaseReservation(instanceID string) {
	if s == nil || instanceID == "" {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	r, ok := s.reserved[instanceID]
	if !ok || r.count <= 0 {
		return
	}
	r.count--
	if r.count == 0 {
		delete(s.reserved, instanceID)
	}
}

// Release 释放之前为实例预留的名额。
//
// 保留它是为了兼容"先 reserve 再手工配对"的调用方（主要是测试）。
// 生产请求路径应该用 Pick 返回的 Lease。
func (s *Scheduler) Release(instanceID string) {
	s.releaseReservation(instanceID)
}

// reservation 是一个实例的预留记录。
type reservation struct {
	count int
	// updatedAt 用于超时自愈：预留本应是短暂状态，
	// 若长时间未更新且计数不归零，说明有路径漏掉了 Release。
	updatedAt time.Time
}

// reservedFor 返回实例当前的预留数，并顺带做过期清理。
//
// 超时自愈的必要性：预留是"乐观计数"，任何一条漏掉 Release 的路径
// 都会让它永久偏高，进而让门控长期低估该实例——那会把一个健康实例
// 变成"看起来永远超额"的坏节点，比不做预留更糟。
//
// 取 30 秒作为上限：正常请求的端到端耗时远小于它（实测 P99 约 1 秒），
// 因此超过这个时限仍未被释放的预留必定是泄漏。
func (s *Scheduler) reservedFor(instanceID string) int {
	s.mu.Lock()
	defer s.mu.Unlock()
	r, ok := s.reserved[instanceID]
	if !ok {
		return 0
	}
	if r.count > 0 && time.Since(r.updatedAt) > reservationTTL {
		delete(s.reserved, instanceID)
		return 0
	}
	return r.count
}

// reservationTTL 是预留记录的最长存活时间，用于自愈泄漏。
const reservationTTL = 30 * time.Second

// effectiveInflight 返回"真实在途 + 未提交的预留"，作为准入与公平份额判断的输入。
//
// 必须把两者相加，而不是只用真实在途：
// 真实在途滞后于决策，而预留正是为了补上这段滞后。
//
// **读取顺序是关键，不能颠倒。** 必须"先读预留，再读真实在途"：
//
//	提交路径是 OnRequestStart()（真实 +1）→ Commit()（预留 -1），
//	两步之间必然存在一个窗口。若先读真实在途、后读预留，
//	就可能读到"真实 +1 之前"的值与"预留 -1 之后"的值，
//	两者相加为 0 —— 一个正在被占用的名额被完全漏掉，准入就会超卖。
//	反过来（先预留后真实）最坏情况是短暂多算一个（读到了 -1 之前的预留
//	与 +1 之后的真实），方向是**保守**的：宁可少放一个，也不超卖。
//
// 另外这里刻意不使用调用方传入的 InstanceView.Signals.Concurrency：
// 快照是 Pick 开始时取的，几十个并发决策之间它已经过期，
// 用它做准入判断会让同一批请求一起挤进同一个实例——
// 实测中并发峰值冲到上限的 1.5 倍（上限 8 实测峰值 12）。
func (s *Scheduler) effectiveInflight(v registry.InstanceView) int64 {
	// 1) 先读预留。
	reserved := int64(s.reservedFor(v.ID))

	// 2) 再读注册中心里的**实时**在途计数。
	live := v.Signals.Concurrency
	if s.reg != nil {
		if inst := s.reg.Get(v.ID); inst != nil {
			live = inst.InFlight()
		}
	}
	return live + reserved
}

// Explain 返回一次"只打分不决策"的诊断结果，用于排查调度倾斜。
//
// 与 Pick 的区别：它不预留、不改变任何状态，因此可以随时调用而
// 不影响线上行为。存在的理由是——调度倾斜这类问题**只看最终分布
// 无法定位**：必须看到同一时刻两个实例各自的成本分项，
// 才能判断是哪个因子把决策推向了一侧。
//
// 返回每个候选的完整 ScoreBreakdown、集群统计与预留状态。
func (s *Scheduler) Explain(model string, body []byte) ([]ScoreBreakdown, registry.ClusterStats, map[string]int, error) {
	if s.reg == nil {
		return nil, registry.ClusterStats{}, nil, ErrNoEndpoint
	}

	s.mu.Lock()
	weights := s.cfg.Weights
	s.mu.Unlock()

	views := s.reg.Instances(model)
	if len(views) == 0 {
		return nil, registry.ClusterStats{}, nil, ErrNoEndpoint
	}

	stats := s.reg.Stats(model)
	stats.MedianTTFTMS = freshMedianTTFT(views, stats.MedianTTFTMS)
	stats.MedianTPOTMS = freshMedianTPOT(views, stats.MedianTPOTMS)

	needTokens := 0
	if s.est != nil {
		needTokens = s.est.EstimateContextTokens(model, body)
	}

	out := make([]ScoreBreakdown, 0, len(views))
	for _, v := range views {
		out = append(out, s.score(v, needTokens, stats, weights, body))
	}

	reserved := make(map[string]int, len(views))
	for _, v := range views {
		reserved[v.ID] = s.reservedFor(v.ID)
	}

	return out, stats, reserved, nil
}

// ReservedSnapshot 返回各实例当前的预留数，供诊断接口观测。
//
// 存在的理由：预留是"乐观计数"，任何一条漏掉 Release 的路径都会让它
// 持续偏高，进而让公平份额门控把健康实例误判为超额并长期剔除——
// 表现为"请求在网关内挂起、实例被无理由跳过"。
// 把预留数暴露出来，这类泄漏就从"看不见"变成"一眼可见"。
func (s *Scheduler) ReservedSnapshot() map[string]int {
	s.mu.Lock()
	defer s.mu.Unlock()

	out := make(map[string]int, len(s.reserved))
	now := time.Now()
	for id, r := range s.reserved {
		if r.count > 0 && now.Sub(r.updatedAt) > reservationTTL {
			delete(s.reserved, id)
			continue
		}
		out[id] = r.count
	}
	return out
}

// TotalReserved 返回全部实例的预留总数。
func (s *Scheduler) TotalReserved() int { return s.totalReserved() }

// ResetDispatchForTest 清空派发份额统计与预留计数。
//
// 仅供对照实验与诊断接口使用，不应出现在请求路径上。
//
// 为什么必须能清空：派发份额是**跨请求累积**的状态，
// 对照实验的每一轮若继承上一轮的倾斜历史，第二轮的头几秒
// 会基于上一轮的流量分布做门控决策，两轮就不再是独立样本。
//
// 清空 reserved 在请求在途时调用是安全的：漏掉的 Release 只会
// 命中不存在的键并直接返回，不会把计数减成负数。
func (s *Scheduler) ResetDispatchForTest() {
	if s == nil {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.dispatches = nil
	s.dispatchTotal = 0
	s.reserved = nil
}

// allAtCapacity 判断"全部剔除原因都是并发上限"。
//
// 必须要求**每一个**剔除原因都是并发上限：只要有一个实例是因为
// 不健康或熔断被剔除，就说明集群里确实有坏节点，此时返回 ErrNoEndpoint
// （后端故障语义）比返回"过载"更准确——不能用一个实例的"忙"
// 去掩盖另一个实例的"坏"。
func allAtCapacity(rejected []Rejected) bool {
	if len(rejected) == 0 {
		return false
	}
	for _, r := range rejected {
		if r.Reason != ReasonConcurrency {
			return false
		}
	}
	return true
}

// hardFilter 判定一个实例是否应被剔除。
//
// requiredTokens 是"输入 + 输出 + 安全余量"，hardRatio 是容量硬上限比例。
func (s *Scheduler) hardFilter(v registry.InstanceView, requiredTokens int, hardRatio float64) (FilterReason, string, bool) {
	if !v.Healthy {
		return ReasonNotHealthy, v.LastErr, true
	}
	if v.Breaker == registry.BreakerOpen {
		return ReasonBreakerOpen, "熔断冷却中", true
	}

	// 上下文容量：按比例留余量，而不是"刚好放得下就放行"。
	//
	// 旧判定是 requiredTokens > MaxCtx，即允许请求把上下文用到 100%。
	// 边缘状态下 KV cache 没有腾挪空间，后端更容易出现长尾甚至失败；
	// 而且 chat 模板本身也要占 token，实际可用量比 MaxCtx 更小。
	if v.MaxCtx > 0 && requiredTokens > 0 {
		if hardRatio <= 0 {
			hardRatio = 0.90
		}
		ratio := float64(requiredTokens) / float64(v.MaxCtx)
		if ratio > hardRatio {
			return ReasonContextFull,
				fmt.Sprintf("需要 %d tokens 占实例上限 %d 的 %.0f%%（硬上限 %.0f%%）",
					requiredTokens, v.MaxCtx, ratio*100, hardRatio*100), true
		}
	}

	s.mu.Lock()
	maxConc := s.cfg.MaxConcurrencyPerInstance
	s.mu.Unlock()

	// 用 effectiveInflight（真实在途 + 未提交的预留）而不是裸的在途计数：
	// 决策发生在 OnRequestStart 之前，裸计数看不到"刚被派发出去但还没开始"的请求，
	// 同批次的并发决策会一起涌向同一个实例。
	inflight := s.effectiveInflight(v)
	if maxConc > 0 && inflight >= maxConc {
		return ReasonConcurrency,
			fmt.Sprintf("在途 %d（含未提交预留）已达上限 %d", inflight, maxConc), true
	}
	return "", "", false
}

// score 计算单个实例的成本分。
func (s *Scheduler) score(v registry.InstanceView, requiredTokens int, stats registry.ClusterStats, w Weights, body []byte) ScoreBreakdown {
	// 有效的在途负载：真实在途 + 尚未提交的预留。
	// 评分必须看到与硬过滤同一份口径，否则会出现
	// "过滤时说它满了、评分时又说它很空"的自相矛盾。
	inflight := s.effectiveInflight(v)

	b := ScoreBreakdown{
		InstanceID:        v.ID,
		Contribution:      map[string]float64{},
		RawInflight:       v.Signals.Concurrency,
		EffectiveInflight: inflight,
		RawQueue:          v.Signals.QueueDepth,
		RawGPU:            v.Signals.GPUUsage,
		GPUDataValid:      v.Signals.GPUValid,
	}

	// --- 显存/计算水位 ---
	// 数据无效时用 0.5 而不是 0：既不能假设它空闲（会灌流量），
	// 也不该假设它满载（会饿死它）。取中间值表示"不确定"。
	if v.Signals.GPUValid {
		b.GPUNorm = clamp01(v.Signals.GPUUsage)
	} else {
		b.GPUNorm = 0.5
	}

	// --- 并发占比 ---
	// 归一化基准取"集群当前最大并发"与"实例上限"中的较大者，
	// 避免所有实例都空闲时归一化基准为 0 导致除零。
	denom := float64(stats.MaxConcurrency)
	s.mu.Lock()
	maxConc := float64(s.cfg.MaxConcurrencyPerInstance)
	s.mu.Unlock()
	if maxConc > denom {
		denom = maxConc
	}
	if denom <= 0 {
		denom = 1
	}
	b.ConcurrencyNorm = clamp01(float64(inflight) / denom)

	// --- EWMA TTFT ---
	// 冷启动偏置处理：没有样本的节点用集群中位数作为初值，
	// 而不是 0。否则新节点会被判定为"最快"从而瞬间吸走全部流量。
	ttft := v.Signals.EWMATTFTMS
	if v.Signals.EWMASamples == 0 {
		ttft = stats.MedianTTFTMS
	} else {
		ttft = s.applyStalenessDecay(ttft, stats.MedianTTFTMS, v.Signals)
	}
	b.RawTTFTMS = ttft

	// 记录该实例的 EWMA 是否被判定为"信号陈旧"。
	// 若大量候选都陈旧，说明采样率不足，应当调采集周期而不是继续调权重。
	b.TTFTStale = v.Signals.EWMASamples > 0 && ttft != v.Signals.EWMATTFTMS
	s.mu.Lock()
	ttftNorm := s.cfg.TTFTNormalizeMS
	s.mu.Unlock()
	if ttftNorm <= 0 {
		ttftNorm = 3000
	}
	b.TTFTNorm = clamp01(ttft / ttftNorm)

	// --- EWMA TPOT ---
	//
	// TPOT 只有成功流式请求在拿到 usage 后才可计算，因此它的样本数与
	// TTFT 独立。缺样本或已陈旧时均回退到集群中位数；若整个集群还没有
	// TPOT 观测，则取 0.5 中性值，避免将未知 decode 速度误判为最快。
	tpot := v.Signals.EWMATPOTMS
	if v.Signals.EWMATPOTSamples == 0 {
		tpot = stats.MedianTPOTMS
	} else {
		tpot = s.applyTPOTStalenessDecay(tpot, stats.MedianTPOTMS, v.Signals)
	}
	b.RawTPOTMS = tpot
	b.TPOTStale = v.Signals.EWMATPOTSamples > 0 && tpot != v.Signals.EWMATPOTMS
	s.mu.Lock()
	tpotNorm := s.cfg.TPOTNormalizeMS
	s.mu.Unlock()
	if tpotNorm <= 0 {
		tpotNorm = 50
	}
	if tpot <= 0 {
		b.TPOTNorm = 0.5
	} else {
		b.TPOTNorm = clamp01(tpot / tpotNorm)
	}

	// --- 队列深度 ---
	if v.Signals.QueueDepthVal {
		s.mu.Lock()
		qNorm := s.cfg.QueueNormalize
		s.mu.Unlock()
		if qNorm <= 0 {
			qNorm = 16
		}
		b.QueueNorm = clamp01(float64(v.Signals.QueueDepth) / qNorm)
	} else {
		b.QueueNorm = 0.5
	}

	// --- 上下文适配度 ---
	//
	// 目标有两层，且它们方向相反，必须同时表达：
	//
	//	1. **别浪费稀缺的长上下文**：4K 请求占满一个 32K 实例是浪费，
	//	   因为长上下文实例是少数。所以容量越富余，成本越高（waste 项）。
	//	2. **别把请求塞到容量边缘**：占用率接近上限时，KV cache 没有腾挪
	//	   空间，长尾延迟与失败概率都会上升。所以越接近上限，成本越高（risk 项）。
	//
	// 旧实现只有 `ratio := need / MaxCtx` 且直接当作成本，方向与注释所述**相反**：
	// ratio 越小成本越低，于是 4K 请求会优先选 32K 实例而不是 8K 实例——
	// 恰好是注释里说要避免的那件事。实测影响：长上下文节点被小请求占满，
	// 真正需要它的长请求只能去小节点，然后被硬过滤剔除。
	//
	// 现在的形态是"带安全余量的最佳适配"（best fit）：
	//
	//	waste = 1 - ratio                 容量富余带来的浪费
	//	risk  = clamp01((ratio-0.8)/0.1)^2 逼近上限带来的风险（0.9 以上由硬过滤拦截）
	//	cost  = 0.7*waste + 0.3*risk
	//
	// 取 0.7/0.3 的理由：浪费是"长期的资源错配"，风险是"这一次可能变慢"，
	// 前者在容量分层明显的集群里更常见也更贵，因此权重更高；
	// 但 risk 不能省——省掉它会让 90% 占用的实例看起来和 20% 占用一样好。
	if v.MaxCtx > 0 && requiredTokens > 0 {
		ratio := clamp01(float64(requiredTokens) / float64(v.MaxCtx))
		waste := 1 - ratio
		const riskStart, riskFull = 0.80, 0.90
		risk := 0.0
		if ratio > riskStart {
			risk = (ratio - riskStart) / (riskFull - riskStart)
			risk = clamp01(risk)
			risk *= risk // 平方：靠近上限时惩罚急剧上升，远离时几乎无感
		}
		b.ContextNorm = clamp01(0.7*waste + 0.3*risk)
		b.ContextRatio = ratio
	} else {
		b.ContextNorm = 0
		b.ContextRatio = 0
	}

	// --- 前缀亲和度（奖励项）---
	//
	// 亲和度必须经过负载门控，这是本项设计中最关键的一步。
	//
	// 问题：如果只因为"某实例很可能缓存了这个前缀"就把请求送过去，
	// 而该实例已经很拥堵，那么省下的 prefill 时间远小于多排的队列时间，
	// 净效果是**延迟变差**。
	//
	// 这不是理论担忧：赛题的压测流量是 50% 重复请求，热点前缀会高度集中
	// 在少数几个前缀上。亲和不加门控会把大量请求持续引向同一批实例，
	// 恰好把负载均衡破坏掉，直接推高 P99——而 P99 正是决赛 30 分的指标。
	//
	// 门控方式：用"剩余容量"作为缩放系数。实例越空闲，亲和奖励越接近满额；
	// 越接近饱和，奖励越趋近 0，负载保护自然接管决策。
	if s.affinity != nil {
		raw := clamp01(s.affinity.Affinity(v.Model, v.ID, body))
		gd := s.gateDetailAt(v, stats)
		b.AffinityRaw = raw
		b.AffinityGate = gd.Final
		b.InstantGate = gd.Instant
		b.DispatchGate = gd.Dispatch
		b.DispatchShare = gd.Share
		b.AffinityNorm = raw * gd.Final
	}

	// --- 加权求和 ---
	b.Contribution["gpu"] = w.GPU * b.GPUNorm
	b.Contribution["concurrency"] = w.Concurrency * b.ConcurrencyNorm
	b.Contribution["ewma_ttft"] = w.EWMATTFT * b.TTFTNorm
	b.Contribution["tpot"] = w.TPOT * b.TPOTNorm
	b.Contribution["queue"] = w.Queue * b.QueueNorm
	b.Contribution["context"] = w.ContextMismatch * b.ContextNorm
	b.Contribution["affinity"] = -(w.PrefixAffinity * b.AffinityNorm)

	// 错误率作为乘性惩罚而非加性因子。
	//
	// 理由：错误率高说明这个节点正在出问题，无论它当前多空闲都不该派流量。
	// 加性因子会被"很空闲"这一项抵消掉，乘性惩罚才能保证错误率高的节点
	// 在任何情况下都被压到后面。
	errPenalty := 1.0 + 2.0*clamp01(v.Signals.EWMAErrorRate)

	base := b.Contribution["gpu"] + b.Contribution["concurrency"] +
		b.Contribution["ewma_ttft"] + b.Contribution["tpot"] + b.Contribution["queue"] +
		b.Contribution["context"] + b.Contribution["affinity"]

	// 归一化到 0~1 便于跨配置比较（权重和可能不为 1）。
	// 归一化放在乘性惩罚之前，保证"错误率翻倍则成本翻倍"这一语义清晰。
	if sum := w.Sum(); sum > 0 {
		base /= sum
	}

	cost := base * errPenalty
	b.Contribution["error_penalty"] = cost - base

	// 迟滞：给当前已承载流量的节点一点优势，减少决策抖动。
	if s.cfg.HysteresisBonus > 0 && v.Signals.Concurrency > 0 {
		cost -= s.cfg.HysteresisBonus
	}

	// 探索奖励：长时间没被选中（因此没有新样本）的实例获得一点成本优势。
	//
	// 为什么必须有这一项：一个实例一旦因为某个原因失宠（EWMA 偏高、
	// 刚被熔断过、启动晚了），它就收不到流量；收不到流量就没有新样本；
	// 没有新样本，它的 EWMA 就一直是那个偏高的旧值——于是它永远失宠。
	//
	// 现实表现就是"两个同规格实例，一个忙死一个闲着"，整体 P99 变差
	// （实测中确曾出现 70/30 的倾斜）。
	//
	// 探索奖励打破这个闭环：越久没被采样，优势越大，最终会被选中一次；
	// 一旦选中并产生新样本，EWMA 就会更新，评估回到真实水平。
	// 幅度刻意很小（默认 0.02，约为成本满量程的 2%），
	// 只够把长期被忽略的节点拉回竞争，不会干扰正常的负载判断。
	if s.cfg.ExplorationBonus > 0 && !v.Signals.LastSampleAt.IsZero() {
		idle := time.Since(v.Signals.LastSampleAt)
		if idle > stalenessGrace {
			// 归一化到 [0,1]，超过探索窗口即给满额奖励。
			ratio := float64(idle-stalenessGrace) / float64(explorationWindow)
			if ratio > 1 {
				ratio = 1
			}
			cost -= s.cfg.ExplorationBonus * ratio
			b.ExplorationBonus = s.cfg.ExplorationBonus * ratio
		}
	}

	b.Cost = cost
	return b
}

// explorationWindow 是探索奖励达到满额所需的时间。
const explorationWindow = 15 * time.Second

// pickRandomAmongTies 在分差极小的候选集合中按"更优者权重更大"做随机抽取。
func (s *Scheduler) pickRandomAmongTies(scored []ScoreBreakdown, bestCost, epsilon float64, w Weights) ScoreBreakdown {
	ties := make([]ScoreBreakdown, 0, len(scored))
	for _, b := range scored {
		if b.Cost-bestCost <= epsilon {
			ties = append(ties, b)
		}
	}
	if len(ties) == 0 {
		return scored[0]
	}
	if len(ties) == 1 {
		return ties[0]
	}

	// 权重与"成本优势"成正比：成本越接近最优，权重越大，但不再是最低分必胜。
	// 这样既保持了偏好，又避免了确定性选择——若每次都选最低分，
	// 两个几乎等价的节点之间会形成固定偏好，负载均衡随之失效。
	totalW := 0.0
	ws := make([]float64, len(ties))
	for i, b := range ties {
		// +1e-9 保证最低分节点（差值为 0）的权重也不为 0，
		// 否则它会永远拿不到流量，反而变成另一种极端。
		ws[i] = (epsilon - (b.Cost - bestCost)) + 1e-9
		totalW += ws[i]
	}

	s.mu.Lock()
	r := s.rnd.Float64() * totalW
	s.mu.Unlock()

	acc := 0.0
	for i, b := range ties {
		acc += ws[i]
		if r <= acc {
			return b
		}
	}
	return ties[len(ties)-1]
}

// clamp01 把值限制到 [0,1]。
func clamp01(v float64) float64 {
	if math.IsNaN(v) {
		return 0
	}
	if v < 0 {
		return 0
	}
	if v > 1 {
		return 1
	}
	return v
}

// applyStalenessDecay 按信号新鲜度把 EWMA 向集群中位数回退。
//
// 解决的是一个自增强的流量倾斜问题，它源于"被摘除的节点反而看起来更快"：
//
//  1. 实例 A 因故被熔断摘除，这段时间它收不到任何请求；
//  2. A 的 EWMA 停在被摘除前的观测上，而实例 B 承接了全部流量；
//  3. B 因为排队等待，EWMA 升高（这是真实的、由负载导致的）；
//  4. A 恢复后，调度器比较 498ms(A) 与 783ms(B)，判定 A 更快；
//  5. 大量流量涌向 A，A 随即排队，P99 恶化；B 又变空闲……
//
// 结果就是本应分担负载的两个实例，实际变成"一个忙死一个闲着"，
// 整体 P99 明显变差。实测中这个倾斜可以达到 75% / 25%。
//
// 修正方式：一个很久没被采样的 EWMA 不代表它现在的速度，只代表
// "我们对它当前状态不了解"。因此按时间线性地把它的 TTFT 拉回集群基准——
// 刚恢复时先按平均水平参与竞争，随着它重新收到请求、产生新样本，
// EWMA 会自然收敛到真实值。
//
// 阈值取值：
//
//	grace 5 秒 ≈ 一个指标采集周期（collector 默认 5s）。超过一个周期
//	没有新样本，就说明这个实例在当前流量分布下没被选中，
//	它的 EWMA 已经不能代表"现在的它"。
//	full 20 秒 ≈ 两个熔断冷却（默认 10s）。保证被摘除过的节点恢复后
//	在 20 秒内以基准水平参与竞争，而不会长期带着旧观测占优。
const (
	stalenessGrace = 5 * time.Second
	stalenessFull  = 20 * time.Second
)

func (s *Scheduler) applyStalenessDecay(current, baseline float64, sig registry.Signals) float64 {
	if sig.LastSampleAt.IsZero() {
		// 没有时间戳（例如测试构造的信号或历史数据）：
		// 无法判断新鲜度，按原值使用，不引入额外不确定性。
		return current
	}

	stale := time.Since(sig.LastSampleAt)
	if stale <= stalenessGrace {
		return current
	}
	if stale >= stalenessFull {
		return baseline
	}

	ratio := float64(stale-stalenessGrace) / float64(stalenessFull-stalenessGrace)
	return current*(1-ratio) + baseline*ratio
}

// applyTPOTStalenessDecay 对 decode 时延使用与 TTFT 相同的安全回退。
// TPOT 的流量形态会随着输出长度和连续批大小变化；陈旧样本不能继续当作
// 当前实例的性能承诺，否则恢复节点会因旧的低 TPOT 获得不应有的偏好。
func (s *Scheduler) applyTPOTStalenessDecay(current, baseline float64, sig registry.Signals) float64 {
	if sig.LastTPOTSampleAt.IsZero() {
		return current
	}
	stale := time.Since(sig.LastTPOTSampleAt)
	if stale <= stalenessGrace {
		return current
	}
	if stale >= stalenessFull {
		return baseline
	}
	ratio := float64(stale-stalenessGrace) / float64(stalenessFull-stalenessGrace)
	return current*(1-ratio) + baseline*ratio
}

// freshMedianTTFT 计算**仅基于新鲜样本**的 TTFT 中位数。
//
// 为什么不能直接用全体样本的中位数作为回退基准：
//
//	集群中位数本身会被"被压垮的节点"抬高。设想 A 陈旧（300ms）、
//	B 正在承压（800ms），全体中位数是 550ms——正好落在两者之间。
//	把 A 拉到 550ms 之后，A 仍然比 B 快，倾向依然存在，
//	只是幅度小了一点。倾斜没有被真正消除。
//
//	正确做法是只用**新鲜样本**估计"这个集群在正常情况下的水平"。
//	陈旧样本携带的是过期信息，参与估计只会污染基准。
//	若所有样本都陈旧（极少见），退回全体中位数，至少不比现状更差。
func freshMedianTTFT(views []registry.InstanceView, fallback float64) float64 {
	fresh := make([]float64, 0, len(views))
	for _, v := range views {
		if v.Signals.EWMASamples == 0 {
			continue
		}
		if !v.Signals.LastSampleAt.IsZero() &&
			time.Since(v.Signals.LastSampleAt) > stalenessFull {
			continue
		}
		fresh = append(fresh, v.Signals.EWMATTFTMS)
	}
	if len(fresh) == 0 {
		return fallback
	}
	return medianOf(fresh)
}

// freshMedianTPOT 仅用仍新鲜的 decode 时延样本构造冷启动基准。
func freshMedianTPOT(views []registry.InstanceView, fallback float64) float64 {
	fresh := make([]float64, 0, len(views))
	for _, v := range views {
		if v.Signals.EWMATPOTSamples == 0 {
			continue
		}
		if !v.Signals.LastTPOTSampleAt.IsZero() && time.Since(v.Signals.LastTPOTSampleAt) > stalenessFull {
			continue
		}
		fresh = append(fresh, v.Signals.EWMATPOTMS)
	}
	if len(fresh) == 0 {
		return fallback
	}
	return medianOf(fresh)
}

// medianOf 计算中位数（不修改入参顺序）。
func medianOf(xs []float64) float64 {
	if len(xs) == 0 {
		return 0
	}
	cp := make([]float64, len(xs))
	copy(cp, xs)
	sort.Float64s(cp)
	n := len(cp)
	if n%2 == 1 {
		return cp[n/2]
	}
	return (cp[n/2-1] + cp[n/2]) / 2
}

// loadGate 返回负载门控系数，取值 [0,1]，1 表示"完全空闲，亲和奖励可以给满"。
//
// 门控有两个维度，缺一不可：
//
//  1. **绝对负载**：显存、队列、并发、错误率。只要有一个维度饱和，
//     这个实例就不适合再接收"为了亲和"的流量。
//
//  2. **相对负载**（fairShareGate）：该实例在当前在途请求中的占比
//     是否已明显超过公平份额。
//
// 第二项是实测中补上的。仅看绝对负载不够——曾出现这样的情况：
// 两个同规格实例，因为亲和记录只存在于其中一个上，全部流量都压给它，
// 另一个完全空闲；而承压实例的绝对负载只有约 20%，绝对门控完全不生效。
// 结果是单实例吞吐被压到 5.7 req/s、P99 反而比不走网关更差。
//
// 根因在于：亲和是一个**持续存在**的奖励（记录在 TTL 内不衰减、
// 且每次成功都会刷新），一旦某个实例占先就会一直占先，
// 没有任何机制把它拉回来。必须有一个按比例分配的上限约束它，
// 否则亲和会退化成"永远只用一个实例"。
// loadGateAt 是 loadGate 的入口，负责把"预留"计入相对负载判断。
//
// 为什么要单独一层：公平份额门控必须看到**有效的**在途量
// （真实在途 + 未释放的预留），否则同一批次内的并发决策
// 会基于同一份旧快照一起涌向同一实例。详见 reserve 的说明。
//
// 关键点：**分子与分母都要计入预留**。
// 只把分子（本实例）加上预留、分母仍用真实总数，会人为抬高占比，
// 让所有实例看起来都超额——门控会无差别地把亲和全部取消，
// 等于把优化关掉。曾经只改分子时就是这个后果。
func (s *Scheduler) loadGateAt(v registry.InstanceView, stats registry.ClusterStats) float64 {
	return s.gateDetailAt(v, stats).Final
}

// gateDetail 是负载门控的分解结果，供诊断接口与决策日志使用。
//
// 为什么要把两道门控的值都留出来：最终只暴露一个 AffinityGate 时，
// 无法判断某次取消亲和到底是"绝对负载高"还是"份额超了"——
// 而这两者的处置方式完全不同（前者要扩容量，后者是调度算法问题）。
type gateDetail struct {
	// Final 是最终生效的门控系数，等于各分量取最小值。
	Final float64
	// Instant 是瞬时并发/绝对负载门控的系数。
	Instant float64
	// Dispatch 是派发份额门控的系数。ShareValid 为 false 时它等于 1。
	Dispatch float64
	// Share 是该实例近期派发占比，ShareValid 为 false 时无意义。
	Share      float64
	ShareValid bool
}

// gateDetailAt 计算负载门控及其分解。
//
// 两道门控取**最小值**（即最严格的一个）而不是相乘：
// 相乘会让两道都不严重的门控叠加成严重惩罚（0.8×0.8=0.64），
// 使亲和在最需要它的时候被过度压制；取最小值则保证
// "只有真正触发的那一道"决定结果，可解释性也更强。
func (s *Scheduler) gateDetailAt(v registry.InstanceView, stats registry.ClusterStats) gateDetail {
	mine := s.effectiveInflight(v)

	// 分母：所有候选实例的有效在途之和。
	total := stats.TotalConcurrency + int64(s.totalReserved())

	instant := s.loadGateWith(v.Signals, stats, mine, total)

	gd := gateDetail{Final: instant, Instant: instant, Dispatch: 1}

	// 读一次配置：门控余量可在配置里调整或关闭（0 = 关闭）。
	s.mu.Lock()
	margin := s.cfg.CumulativeShareMargin
	s.mu.Unlock()

	// 第二道：派发份额门控。原理见 cumulativeShareGate。
	if share, ok := s.dispatchShare(v.ID); ok {
		gd.Share = share
		gd.ShareValid = true
		gd.Dispatch = cumulativeShareGate(share, stats, margin)
		gd.Final = math.Min(instant, gd.Dispatch)
	}

	return gd
}

// cumulativeShareGate 依据"该实例在近期派发中的占比"削减亲和奖励。
//
// 它与 fairShareGate 形状相同、阈值不同，差别在于输入量的**噪声水平**：
//
//	fairShareGate      输入瞬时并发占比，噪声大 → 必须留 1.0 倍余量（到 2 倍份额才归零）
//	cumulativeShareGate 输入衰减派发份额，噪声小 → 可以收紧到 0.5 倍余量
//
// 门槛为什么能收紧：之前把瞬时门控收紧到 0.25 倍余量时实测失稳
// （吞吐掉到 6.3 req/s、失败 114 次），原因是**噪声信号 + 激进阈值**
// 让门控在临界点反复抖动，调度在"给亲和 / 不给亲和"之间来回切换。
// 派发份额把噪声压掉了，同样的收紧不再引起抖动，而是形成平滑的负反馈。
//
// margin <= 0 表示关闭这道门控，直接返回 1（完全放行）。默认即为关闭。
//
// **关于这道门控的真实定位（消融实验结论，如实记录）**：
// 它最初是为了解决"两个相同实例长期 80/20 倾斜"而加的。
// 但后续定位到倾斜的真正原因是**熔断被客户端取消误触发**
// （见 registry.OnRequestEndCanceled）。修好之后：
//
//	不修 cancel：倾斜 70/30，P99 925.9ms
//	修 cancel   ：倾斜 50.6/49.4，P99 452.0ms
//
// 在此基础上做消融（其余条件完全相同，只改这一个参数）：
//
//	开启（0.5）：最大倾斜 3.0%，P99 452.0ms，吞吐 22.97 req/s
//	关闭（0）  ：最大倾斜 3.4%，P99 452.0ms，吞吐 22.88 req/s
//
// 差异落在噪声内，因此默认关闭。保留实现是为了在实例数更多、
// 或出现慢速漂移时可以用配置重新启用，而不必改代码。
func cumulativeShareGate(share float64, stats registry.ClusterStats, margin float64) float64 {
	if margin <= 0 {
		// 门控被显式关闭。
		return 1
	}

	healthy := stats.HealthyCount
	if healthy <= 1 {
		// 单实例部署下无所谓公平，亲和应完整生效。
		return 1
	}

	fair := 1.0 / float64(healthy)
	if share <= fair {
		return 1
	}
	excess := (share - fair) / (fair * margin)
	if excess >= 1 {
		return 0
	}
	return 1 - excess
}

// loadGate 保留原签名，供测试与不关心预留的调用方使用。
func (s *Scheduler) loadGate(sig registry.Signals, stats registry.ClusterStats) float64 {
	return s.loadGateWith(sig, stats, sig.Concurrency, stats.TotalConcurrency)
}

// loadGateWith 是门控的实际实现。
//
// inflight 是"本实例的有效在途"，totalInflight 是"集群的有效在途总数"。
func (s *Scheduler) loadGateWith(sig registry.Signals, stats registry.ClusterStats, inflight, totalInflight int64) float64 {
	gate := 1.0

	// 显存水位：信号无效时按不确定处理（0.5），与评分逻辑保持一致。
	if sig.GPUValid {
		gate = math.Min(gate, 1.0-clamp01(sig.GPUUsage))
	} else {
		gate = math.Min(gate, 0.5)
	}

	// 队列深度：归一化上界与评分逻辑一致。
	if sig.QueueDepthVal {
		const queueNorm = 16.0
		gate = math.Min(gate, 1.0-clamp01(float64(sig.QueueDepth)/queueNorm))
	}

	// 实例自身上报的并发：用 32 作为参考饱和点。
	// 这个值与 collector 的默认上限无关，只用于表达"这个实例有多忙"。
	if sig.BackendRunningVal {
		const runningNorm = 32.0
		gate = math.Min(gate, 1.0-clamp01(float64(sig.BackendRunning)/runningNorm))
	}

	// 错误率高的实例即使是空闲的，也不该因为亲和而拿到流量。
	gate = math.Min(gate, 1.0-clamp01(sig.EWMAErrorRate))

	// 相对负载：超过公平份额的部分按比例削减亲和奖励。
	effectiveStats := stats
	effectiveStats.TotalConcurrency = totalInflight
	gate = math.Min(gate, fairShareGate(inflight, effectiveStats))

	if gate < 0 {
		return 0
	}
	return gate
}

// totalReserved 返回全部实例的预留总数。
//
// 顺带做过期清理：泄漏的预留必须能被自愈，否则分母会长期偏大，
// 使所有实例的占比都显得偏低，门控形同虚设。
func (s *Scheduler) totalReserved() int {
	s.mu.Lock()
	defer s.mu.Unlock()

	now := time.Now()
	total := 0
	for id, r := range s.reserved {
		if r.count > 0 && now.Sub(r.updatedAt) > reservationTTL {
			// 过期预留：视为泄漏，清除。
			delete(s.reserved, id)
			continue
		}
		total += r.count
	}
	return total
}

// fairShareGate 依据"该实例在在途请求中的占比"削减亲和奖励。
//
//	占比 ≤ 公平份额        → 系数 1，不打折
//	占比达到 2 倍公平份额   → 系数 0，亲和奖励完全取消
//
// 门槛取 1.25 倍（而不是 2 倍）是实测调出来的。原取 2 倍时，
// 亲和仍然会形成自增强闭环：
//
//	某实例先服务了热点前缀 → 该前缀的亲和记录只存在于它身上
//	→ 所有同前缀请求都倾向它 → 它承接约 60% 流量
//	→ 占比 1.2 倍公平份额，门控只削掉两成亲和（0.20 → 0.16）
//	→ 0.16 的奖励仍然压过其他实例 → 占比继续上升 → 锁定在 60/40
//
// 实测在 14 req/s、16 并发下，这个闭环让单实例承压 60%，
// P99 从 680ms 恶化到 1270ms。分段采样显示倾斜从第 10 秒就已经形成。
//
// 收紧到 1.25 倍后，占比一旦超过公平份额 25% 就完全取消亲和奖励，
// 环流被打断：超额实例失去亲和优势，请求自然回到空闲实例，
// 而后者一旦服务了该前缀也会建立起自己的亲和记录。
//
// 之所以不取"超过即归零"（1.0 倍）：真实流量本就不均匀，且计数有精度限制，
// 留 25% 余量可避免门控在临界点上频繁抖动。
//
// 只在有多个健康实例时生效：单实例部署下无所谓公平，亲和应完整生效。
func fairShareGate(concurrency int64, stats registry.ClusterStats) float64 {
	healthy := stats.HealthyCount
	if healthy <= 1 {
		return 1
	}

	totalInflight := stats.TotalConcurrency
	if totalInflight <= 0 {
		// 集群当前完全空闲：没有倾斜可言，亲和可以完整生效。
		//
		// 这一条很关键：压测与生产中都大量存在"上一个请求刚结束、
		// 下一个还没进来"的间隙。若此时代码按 0 占比处理，
		// 亲和就会被无谓地取消掉，等于把优化白白关掉。
		return 1
	}

	share := float64(concurrency) / float64(totalInflight)
	fair := 1.0 / float64(healthy)

	if share <= fair {
		return 1
	}
	excess := (share - fair) / (fair * fairShareMargin)
	if excess >= 1 {
		return 0
	}
	return 1 - excess
}

// fairShareMargin 是"超出公平份额多少比例即完全取消亲和"的余量。
//
// 取 1.0（即占比达到 2 倍公平份额时归零）是实测选定的值。
// 曾收紧到 0.25 试图更激进地打断亲和闭环，结果反而更差：
// 门控过于频繁地取消亲和，使调度在"给亲和 / 不给亲和"之间来回切换，
// 实测出现吞吐掉到 6.3 req/s、失败 114 次的失稳。
//
// 结论：这个参数当前不是主要矛盾。真正导致高负载下 P99 变差的是
// 后端瞬时并发尖峰（见 artifacts/P5_FINDINGS.md 的分析），
// 继续收紧门控只会引入新的失稳。
const fairShareMargin = 1.0
