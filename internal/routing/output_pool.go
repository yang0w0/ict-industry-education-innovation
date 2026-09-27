// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 长短请求分池——按请求的**预计输出长度**归档，并让不同档位走不同的
//       调度逻辑（档位专属权重、超长档的独立实例池与严格 Token 配额）。
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 档位阈值、各档权重、超长档的池与配额一律来自 Config（M0），不得硬编码。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---

package routing

import (
	"fmt"
	"strings"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------- 档位定义
//
// 为什么需要分池（任务书第 4 项）：不同输出长度的请求，瓶颈在不同的阶段。
//
//	短输出  < 128     TTFT 与队列长度主导——请求做完 prefill 就快结束了，
//	                  decode 时间占比很小，为 TPOT 做的权衡没有意义。
//	中输出  128~255   TTFT 与 TPOT 都要看——两个阶段的时间量级接近。
//	长输出  ≥ 256     TPOT、剩余 Token 与 decode 容量主导——decode 时间
//	                  随长度线性增长，TTFT 的一次波动远不如 decode 慢更贵。
//	超长输出 很大     不能与短请求共用同一池：一条超长请求会长期占住
//	                  decode 批次，把同一实例上所有短请求的 TTFT 一起拖慢。
//
// 把 32 Token 与 1024 Token 的请求交给同一套权重，等于假设"输出长度对
// 选点不重要"。而 1024 Token 在 8ms/Token 下要 8.2 秒，32 Token 只要
// 0.26 秒——同一个决策对前者可能是灾难、对后者无感。
//
// **档位口径与 M14 的 loadgen 档位表逐值对齐**（`short`/`medium`/`long`/
// `xlong`，其内置 max_tokens 为 96/192/384/1024）：96 < 128 → short，
// 192 ∈ [128,256) → medium，384 ∈ [256,1024) → long，1024 ≥ 1024 → xlong。
// 这样压测 CSV 的 `length_tier` 与网关侧的档位是同一套名字，
// 按档统计不需要任何映射表——映射表本身就是一处会漂移的口径。
type OutputClass int

const (
	// OutputClassShort 是短输出档：赢在 TTFT 与队列长度。
	OutputClassShort OutputClass = iota
	// OutputClassMedium 是中输出档：TTFT 与 TPOT 平衡。
	OutputClassMedium
	// OutputClassLong 是长输出档：赢在 TPOT、剩余 Token 与 decode 容量。
	OutputClassLong
	// OutputClassXLong 是超长输出档：独立实例池或严格 Token 配额。
	OutputClassXLong
)

// OutputClassNames 是档位的稳定名字，顺序与常量一致。
//
// 名字与 M14 的 `-length-mix` 档位名一致（short/medium/long/xlong），
// 这样按档统计 TTFT/TPOT 时两侧不需要映射。
var OutputClassNames = []string{"short", "medium", "long", "xlong"}

// String 返回档位名，用于日志、指标标签与诊断接口。
func (c OutputClass) String() string {
	if int(c) < 0 || int(c) >= len(OutputClassNames) {
		return "unknown"
	}
	return OutputClassNames[c]
}

// StateCode 返回稳定的枚举数值，供 M2 与诊断接口使用，0~3 依次为
// short / medium / long / xlong。与 BreakerState、OverloadState 的处理一致：
// 需要跨模块传递时给数字，名字由消费方映射。
func (c OutputClass) StateCode() int {
	if int(c) < 0 || int(c) >= len(OutputClassNames) {
		return -1
	}
	return int(c)
}

// ---------------------------------------------------------------- 配置

// OutputPoolConfig 是长短请求分池的配置，全部来自 M0 的 `routing.output_pools`。
//
// **`Enabled` 默认 false**：关闭时本结构不参与任何决策——候选集合不变、
// 权重不变、Token 预算不变，因此选点与成本分与引入分池之前**逐位一致**
// （回归测试 `TestOutputPoolsOffKeepsCostBitIdentical` 断言
// `math.Float64bits` 相等）。要启用必须显式配置。
type OutputPoolConfig struct {
	// Enabled 是总开关。
	Enabled bool

	// 档位阈值（预计输出 Token 数），语义是**左闭右开**：
	//
	//	short   [0, ShortMaxTokens)
	//	medium  [ShortMaxTokens, MediumMaxTokens)
	//	long    [MediumMaxTokens, XLongMinTokens)
	//	xlong   [XLongMinTokens, +∞)
	ShortMaxTokens  int
	MediumMaxTokens int
	XLongMinTokens  int

	// 各档权重覆盖。nil 表示该档沿用基础权重（`Config.Weights`）。
	//
	// 用指针而不是值：值类型的零值无法与"显式把某一项配成 0"区分，
	// 而"把 tpot 权重显式配成 0"正是短档的合理配置。
	ShortWeights  *Weights
	MediumWeights *Weights
	LongWeights   *Weights
	XLongWeights  *Weights

	// XLongEndpoints 是超长档专属的实例池（实例 ID 列表）。
	//
	// 为空表示**不限制**（超长档可以去任何实例）；非空时，超长档请求
	// 只会落在列表内的实例上，其余实例一律硬过滤剔除。
	//
	// 为什么需要它：一条超长请求会长期占住 decode 批次。与短请求共用实例时，
	// 它把同一批次里所有短请求的 TTFT 一起拖慢；反过来，短请求的持续涌入
	// 也会不断打断超长请求的 decode 连续性。物理上这是"两种工作负载不应
	// 混跑"，配置上它就是一个实例 ID 列表。
	XLongEndpoints []string

	// XLongTokenBudgetPerInstance 是超长档在单实例上的严格 Token 工作量配额。
	//
	// 0 表示不额外限制（沿用 `Overload.TokenBudgetPerInstance`）；配置为正数时
	// **覆盖**通用预算——超长档的额度是一次显式声明，不是对通用预算的微调。
	//
	// 与通用预算同样必须**与并发名额一起原子预留**（见 `tryReserve`）：
	// 只在硬过滤里做读检查，一批几乎同时到达的超长请求会同时读到
	// "配额还剩一点"，然后一起涌进同一个实例。
	XLongTokenBudgetPerInstance int64
}

// 档位阈值的默认值。
//
// 前两档与任务书口径一致（短 <128、中 128~255），第三档取 256（与
// `collector.long_output_tokens` 和过载门 `CongestedMaxOutputTokens`
// 的默认值相同——同一个系统里不应该有两个互相矛盾的"长回答"定义），
// 超长档取 1024（与 M14 的 xlong 档上限一致）。
const (
	// DefaultShortMaxTokens 是短档上界（不含）。
	DefaultShortMaxTokens = 128
	// DefaultMediumMaxTokens 是中档上界（不含）。
	DefaultMediumMaxTokens = 256
	// DefaultXLongMinTokens 是超长档下界（含）。
	DefaultXLongMinTokens = 1024
)

// DefaultOutputPoolConfig 返回各档阈值的默认值与**建议的各档权重**。
//
// 建议权重的共同性质：每一档的正向权重之和仍然是 1.0（`PrefixAffinity`
// 作为奖励项不计入 `Sum()`），因此归一化基准与基础权重一致，各档成本分
// 之间可以直接比较——否则"长档成本分看起来更低"可能只是归一化基准不同。
//
// 各档的取舍依据：
//
//	short   TTFT .30 / queue .20：短请求的体验由"多久开始出字"决定，
//	        decode 只占很小一段，长档才关心的 TPOT 项在这里权重为 0。
//	medium  两项都看：TTFT .20 / queue .13 配 TPOT .05 / decode_queue .05，
//	        两个阶段的时间量级接近，任何一边压死都会让另一边变差。
//	长档    TPOT .20 / decode_queue .10 / decode_tokens .10：decode 时间
//	        随长度线性增长，这是长请求真正该避开的量；TTFT 降到 .10。
//	xlong   进一步把 TTFT 压到 .05、TPOT 提到 .25、decode 两项各 .15：
//	        超长请求的 decode 时间以秒计，为它省 50ms 的 TTFT 毫无意义。
func DefaultOutputPoolConfig() OutputPoolConfig {
	return OutputPoolConfig{
		Enabled:         false,
		ShortMaxTokens:  DefaultShortMaxTokens,
		MediumMaxTokens: DefaultMediumMaxTokens,
		XLongMinTokens:  DefaultXLongMinTokens,

		ShortWeights: &Weights{
			GPU: 0.20, Concurrency: 0.20, EWMATTFT: 0.30, Queue: 0.20, ContextMismatch: 0.10,
			PrefixAffinity: 0.20,
		},
		MediumWeights: &Weights{
			GPU: 0.22, Concurrency: 0.22, EWMATTFT: 0.20, Queue: 0.13, ContextMismatch: 0.13,
			PrefixAffinity: 0.20,
			TPOT:           0.05, DecodeQueue: 0.05,
		},
		LongWeights: &Weights{
			GPU: 0.15, Concurrency: 0.15, EWMATTFT: 0.10, Queue: 0.10, ContextMismatch: 0.10,
			PrefixAffinity: 0.20,
			TPOT:           0.20, DecodeQueue: 0.10, DecodeTokens: 0.10,
		},
		XLongWeights: &Weights{
			GPU: 0.10, Concurrency: 0.10, EWMATTFT: 0.05, Queue: 0.10, ContextMismatch: 0.10,
			PrefixAffinity: 0.20,
			TPOT:           0.25, DecodeQueue: 0.15, DecodeTokens: 0.15,
		},

		// 默认不给超长档指定实例池，也不额外收紧配额：这两件事都依赖
		// 部署拓扑（哪些实例更宽），只有部署方知道，代码不该替它猜。
		XLongEndpoints:              nil,
		XLongTokenBudgetPerInstance: 0,
	}
}

// normalizeOutputPoolConfig 把"配置里没写"（0 值）的阈值替换成默认值。
//
// 逐字段兜底而不是整体替换，理由与 normalizeOverloadConfig 相同：
// 只配了 xlong.endpoints 的部署不应该因此丢掉三个阈值。
//
// 权重指针**不在这里兜底**：nil 是有意义的取值（"这一档沿用基础权重"），
// 拿 DefaultOutputPoolConfig 的建议权重去填 nil，会让"只开了开关、
// 什么都没配"的部署悄悄换掉全部四档权重——那是行为变更，不是兜底。
// 建议权重只在 M12 装配时按"未配置"填入，由配置层可见。
func normalizeOutputPoolConfig(p OutputPoolConfig) OutputPoolConfig {
	d := DefaultOutputPoolConfig()
	if p.ShortMaxTokens <= 0 {
		p.ShortMaxTokens = d.ShortMaxTokens
	}
	if p.MediumMaxTokens <= 0 {
		p.MediumMaxTokens = d.MediumMaxTokens
	}
	if p.XLongMinTokens <= 0 {
		p.XLongMinTokens = d.XLongMinTokens
	}
	// 阈值必须严格递增，否则档位区间为空或重叠，分类结果无法解释。
	// M0 的 Validate 已经拦过一次；这里再兜一次是因为直接构造 Config 的
	// 调用方（测试、嵌入式使用）绕过了 M0 的校验，而一个配反的阈值
	// 会让某个档位永远取不到——静默且极难定位。
	if p.MediumMaxTokens <= p.ShortMaxTokens {
		p.MediumMaxTokens = p.ShortMaxTokens + 1
	}
	if p.XLongMinTokens <= p.MediumMaxTokens {
		p.XLongMinTokens = p.MediumMaxTokens + 1
	}
	return p
}

// ---------------------------------------------------------------- 纯函数

// Classify 用**预计输出长度**把请求归档。
//
// 输入应当是保守估计（`max_tokens`，缺失时用 `DefaultOutputTokens`），
// 而不是"猜这次会输出多少"：无法准确预测时，用一个偏大的上限能保证
// 长请求不会被误判成短请求（安全方向）；反过来会让一条 1024 Token 的
// 请求以"短请求"的身份进入短档池，把那个池的 TTFT 拖垮。
func (p OutputPoolConfig) Classify(expectedOutput int) OutputClass {
	switch {
	case expectedOutput < p.ShortMaxTokens:
		return OutputClassShort
	case expectedOutput < p.MediumMaxTokens:
		return OutputClassMedium
	case expectedOutput < p.XLongMinTokens:
		return OutputClassLong
	default:
		return OutputClassXLong
	}
}

// WeightsFor 返回该档生效的权重。
//
// 未启用分池、或该档没有权重覆盖时，返回 base **原值**（不是副本的改动版），
// 这是"分池关闭时成本分逐位一致"的实现保证：关闭时调用方拿到的就是
// `Config.Weights` 本身。
func (p OutputPoolConfig) WeightsFor(class OutputClass, base Weights) Weights {
	if !p.Enabled {
		return base
	}
	var override *Weights
	switch class {
	case OutputClassShort:
		override = p.ShortWeights
	case OutputClassMedium:
		override = p.MediumWeights
	case OutputClassLong:
		override = p.LongWeights
	case OutputClassXLong:
		override = p.XLongWeights
	}
	if override == nil {
		return base
	}
	return *override
}

// EndpointAllowed 判断该档的请求是否允许发往指定实例。
//
// 只有超长档会受实例池约束，其余档一律放行——短/中/长档共用同一批实例
// 是常态，强行给它们也分池只会把一个可用的实例空置。
func (p OutputPoolConfig) EndpointAllowed(class OutputClass, instanceID string) bool {
	if !p.Enabled || class != OutputClassXLong || len(p.XLongEndpoints) == 0 {
		return true
	}
	for _, id := range p.XLongEndpoints {
		if id == instanceID {
			return true
		}
	}
	return false
}

// TokenBudgetFor 返回该档在单实例上的 Token 工作量预算。
//
// base 是通用预算（未启用过载门时为 0）。超长档配置了专属配额时**覆盖**
// base，而不是取两者的较小值：专属配额是一次显式声明（"超长档最多占这么多"），
// 不是对通用预算的微调。取较小值会让"想给超长档放宽"的配置无法表达。
func (p OutputPoolConfig) TokenBudgetFor(class OutputClass, base int64) int64 {
	if !p.Enabled || class != OutputClassXLong {
		return base
	}
	if p.XLongTokenBudgetPerInstance > 0 {
		return p.XLongTokenBudgetPerInstance
	}
	return base
}

// PoolDescription 返回一句话描述当前分池配置，供启动日志与诊断接口使用。
//
// 存在的理由：分池的四个开关分散在配置的多个字段里，"这轮实验到底开没开、
// 超长档限制在哪些实例上"必须能一眼确认，而不是回去逐字读 YAML。
func (p OutputPoolConfig) PoolDescription() string {
	if !p.Enabled {
		return "off"
	}
	pool := "all"
	if len(p.XLongEndpoints) > 0 {
		pool = strings.Join(p.XLongEndpoints, "/")
	}
	return fmt.Sprintf("on(short<%d, medium<%d, long<%d, xlong>=%d, xlong_pool=%s, xlong_budget=%d)",
		p.ShortMaxTokens, p.MediumMaxTokens, p.XLongMinTokens, p.XLongMinTokens, pool,
		p.XLongTokenBudgetPerInstance)
}

// poolVerdict 判定某实例是否因分池的「独立实例池」或「严格 Token 配额」
// 被剔除，返回剔除原因（空表示放行）。
//
// 这里的配额检查是**读检查**，它与 `tryReserve` 里的原子预留在同一条路径上
// 各做一次，理由与既有的并发上限完全一致：
//
//	读检查负责"给出明确的剔除原因"（否则调用方只能看到一条含糊的
//	"原子预留失败"），原子预留负责"不超卖"（读检查与预留之间隔着打分与
//	排序，一批并发请求会同时读到同一份旧值）。
//	只有读检查没有原子预留 = 超卖；只有原子预留没有读检查 = 无法解释。
//
// tokensInflight 必须传**有效值**（实时工作量 + 未提交预留），
// 与 `tryReserve` 看到的是同一个量。
func poolVerdict(v registry.InstanceView, tokensInflight int64, class OutputClass, pool OutputPoolConfig) (FilterReason, string, bool) {
	if !pool.Enabled {
		return "", "", false
	}
	if !pool.EndpointAllowed(class, v.ID) {
		return ReasonOutputPoolExcluded, fmt.Sprintf(
			"超长档实例池限定为 [%s]，本实例不在其中", strings.Join(pool.XLongEndpoints, " ")), true
	}
	// base 传 0：这里只关心**该档专属配额**。通用 Token 预算不在这里判，
	// 它由 tryReserve 统一原子预留（硬过滤里再读一遍会让两处口径分叉）。
	if budget := pool.TokenBudgetFor(class, 0); budget > 0 && tokensInflight >= budget {
		return ReasonXLongQuota, fmt.Sprintf(
			"超长档 Token 配额 %d 已满（当前工作量 %d）", budget, tokensInflight), true
	}
	return "", "", false
}
