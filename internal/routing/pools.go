// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 双池切分（TTFT 敏感池 / TPOT 敏感池）的纯逻辑：请求分池、候选过滤、
//       跨池保留容量的占用与释放。
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 池成员、保留槽位、溢出策略、输出长度阈值一律来自配置（M0），不得硬编码。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---

package routing

import (
	"fmt"
	"sync"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------- 池类别与溢出策略

const (
	// PoolClassTTFT 是 TTFT 敏感池：瓶颈在首字延迟（prefill + 排队）。
	PoolClassTTFT = "ttft"
	// PoolClassTPOT 是 TPOT 敏感池：瓶颈在逐 token 生成速度（decode 批次）。
	PoolClassTPOT = "tpot"
)

const (
	// PoolOverflowShared 允许跨池借用：外池实例在扣除其归属池的保留容量后
	// 仍有余额时可以承接本类请求。
	PoolOverflowShared = "shared"
	// PoolOverflowReject 完全禁止跨池借用：外池实例一律剔除。
	PoolOverflowReject = "reject"
	// PoolOverflowSupplemental 与 shared 同样允许跨池借用，但把本池实例排在
	// 外池实例之前——"先用自己人，人不够再借"。
	PoolOverflowSupplemental = "supplemental"
)

// ---------------------------------------------------------------- 剔除原因

// ReasonPoolForeign 表示实例不属于本次请求所属的池，而该池的溢出策略是"拒绝"。
//
// 它与 ReasonInputReserved 必须分开：前者是**拓扑约束**（这台机器根本不属于
// 我这一类），处置手段是"扩容或改池归属"；后者是**容量约束**（这台机器属于我，
// 但保留容量已经被占满），处置手段是"调保留槽位或限流"。合成一个值之后，
// 指标上无法回答"该扩池还是该改容量"。
const ReasonPoolForeign FilterReason = "跨池溢出"

// ReasonPoolReserved 表示外池实例在扣除其归属池的保留容量后已无余额可借。
//
// 同样是"忙"而不是"坏"：实例健康，只是跨池借用的额度用完了，计入 503 而不是 502。
const ReasonPoolReserved FilterReason = "跨池保留容量"

// ---------------------------------------------------------------- 配置

// PoolConfig 是 M0 的 `routing.pools` 配置在调度侧的镜像。
//
// M7 不 import 配置包（配置热更新与单元测试的依赖方向要求），
// 因此由装配方（M12）在启动与热更新时把配置翻译成本结构。
//
// `Enabled` 缺省 false：关闭时候选集合**逐字节不变**（同一个切片、不做任何分配），
// 因为本特性的全部效果都体现在候选过滤上，关闭时必须让调度路径与引入之前一致。
type PoolConfig struct {
	// Enabled 是总开关。关闭时 FilterPoolCandidates 原样返回候选。
	Enabled bool

	// TTFTMembers / TPOTMembers 是两个池的成员实例列表。
	// 一个实例只能属于一个池（配置校验保证），否则它无法确定自己该为谁保留容量。
	TTFTMembers []string
	TPOTMembers []string

	// TTFTReservedSlots / TPOTReservedSlots 是各池在**自己成员实例**上保留的
	// 并发槽位数，该容量对另一类别不可消费。
	TTFTReservedSlots int64
	TPOTReservedSlots int64

	// TTFTOverflow / TPOTOverflow 分别是两类请求的跨池溢出策略。
	TTFTOverflow string
	TPOTOverflow string

	// TPOTOutputTokenThreshold 是输出长度分界：预计输出 ≥ 该值的请求归 TPOT 池。
	// 阈值 ≤ 0 表示不启用切分，全部请求按 TTFT 敏感处理。
	TPOTOutputTokenThreshold int
}

// ---------------------------------------------------------------- 纯函数

// PoolClassOf 按预计输出 Token 数把请求归到某一类池。
//
// 分界是**闭区间下界**：≥ 阈值即 TPOT 敏感。理由是 decode 时间随输出长度线性
// 增长，一旦越过阈值，长输出请求的体验就完全由 TPOT 决定，把它和短请求放进
// 同一池会拖垮那一池的 TTFT（一条长请求会长期占住 decode 批次）。
//
// 阈值 ≤ 0 时一律判为 TTFT 敏感：没有阈值就没有切分的依据，
// 硬把请求推进 TPOT 池只会白白消耗另一池的保留容量。
func PoolClassOf(expectedOutputTokens int, cfg PoolConfig) string {
	if cfg.TPOTOutputTokenThreshold <= 0 {
		return PoolClassTTFT
	}
	if expectedOutputTokens >= cfg.TPOTOutputTokenThreshold {
		return PoolClassTPOT
	}
	return PoolClassTTFT
}

// PoolMembers 返回某个池类别的成员集合；类别未知时返回 nil。
//
// 返回 nil 而不是空集合是刻意的：调用方据此判断"这个类别根本没有配置成员"，
// 与"配置了成员但列表为空"区分开——前者不该被当成"这个池是空的所以一切都是外池"。
func PoolMembers(cfg PoolConfig, class string) map[string]struct{} {
	var ids []string
	switch class {
	case PoolClassTTFT:
		ids = cfg.TTFTMembers
	case PoolClassTPOT:
		ids = cfg.TPOTMembers
	default:
		return nil
	}
	members := make(map[string]struct{}, len(ids))
	for _, id := range ids {
		members[id] = struct{}{}
	}
	return members
}

// otherPoolClass 返回"另一个"池的类别。
func otherPoolClass(class string) string {
	if class == PoolClassTPOT {
		return PoolClassTTFT
	}
	return PoolClassTPOT
}

// ---------------------------------------------------------------- 保留容量占用

// PoolAccounting 记录每个实例上"正在占用其归属池保留容量"的请求数。
//
// 归属池由实例的池归属唯一决定（一个实例只能属于一个池），
// 因此这里只需要按实例计数，不必按 (实例, 类别) 二维计数。
type PoolAccounting struct {
	mu   sync.Mutex
	held map[string]int64
}

// NewPoolAccounting 返回一个空的占用账本。
func NewPoolAccounting() *PoolAccounting {
	return &PoolAccounting{held: make(map[string]int64)}
}

// Hold 记一次保留容量的占用。
func (a *PoolAccounting) Hold(instanceID string) {
	if a == nil || instanceID == "" {
		return
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.held == nil {
		a.held = make(map[string]int64)
	}
	a.held[instanceID]++
}

// Release 归还一次保留容量的占用。
//
// 释放次数多于占用时计数停在 0：账本少还一次会让该实例的跨池余额被永久高估，
// 那等于凭空多出一份可借用的容量。
func (a *PoolAccounting) Release(instanceID string) {
	if a == nil || instanceID == "" {
		return
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.held[instanceID] > 0 {
		a.held[instanceID]--
	}
}

// Held 返回该实例当前占用保留容量的请求数。
func (a *PoolAccounting) Held(instanceID string) int64 {
	if a == nil || instanceID == "" {
		return 0
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.held[instanceID]
}

// ---------------------------------------------------------------- 候选过滤

// FilterPoolCandidates 把候选限制到本次请求所属的池，并给出跨池借用的边界。
//
// 语义（cfg.Enabled 为 false 时直接原样返回候选，不做任何分配）：
//
//   - 本池成员是首选，不因保留容量不足而被剔除：保留容量本来就是为本池留的。
//   - 外池实例（即另一池的成员，或不属于任何池的实例）是否可以借用，由本次
//     请求所属池的溢出策略决定：
//     shared       允许借用，但外池实例的余额 = maxConcurrencyPerInstance -
//     外池保留槽位 - 该实例上被外池占用的保留容量；余额不足即剔除。
//     reject       一律剔除（ReasonPoolForeign）。
//     supplemental 与 shared 同样的余额约束，但返回顺序是"本池在前、外池在后"。
//
// 余额里的"被外池占用"一项不可省略：外池自己的请求已经在消耗这些实例的总容量，
// 不扣掉它就会把外池的保留容量借给本池，等于绕过了保留容量的存在意义。
//
// effectiveInflight 与 held 由调用方提供：前者报告实例当前的有效在途数，
// 后者报告该实例上外池已占用的保留容量数。两者缺省按 0 处理，
// 以免调用方尚未接入时 panic。
func FilterPoolCandidates(
	candidates []registry.InstanceView,
	class string,
	cfg PoolConfig,
	maxConcurrencyPerInstance int64,
	effectiveInflight func(instanceID string) int64,
	held func(instanceID string) int64,
) ([]registry.InstanceView, []Rejected) {
	return filterPoolCandidates(candidates, class, cfg, requestLimits{fallback: maxConcurrencyPerInstance}, effectiveInflight, held)
}

func filterPoolCandidates(
	candidates []registry.InstanceView,
	class string,
	cfg PoolConfig,
	limits requestLimits,
	effectiveInflight func(instanceID string) int64,
	held func(instanceID string) int64,
) ([]registry.InstanceView, []Rejected) {
	if !cfg.Enabled || len(candidates) == 0 {
		return candidates, nil
	}
	own := PoolMembers(cfg, class)
	if own == nil {
		// 类别未知：无从判断归属，剔除任何候选都是误伤，保持原样。
		return candidates, nil
	}
	other := PoolMembers(cfg, otherPoolClass(class))
	overflow := cfg.TTFTOverflow
	if class == PoolClassTPOT {
		overflow = cfg.TPOTOverflow
	}
	if overflow == "" {
		overflow = PoolOverflowShared
	}

	type kept struct {
		view registry.InstanceView
		own  bool
	}
	keptList := make([]kept, 0, len(candidates))
	var rejected []Rejected
	for _, v := range candidates {
		if _, ok := own[v.ID]; ok {
			keptList = append(keptList, kept{view: v, own: true})
			continue
		}
		if overflow == PoolOverflowReject {
			rejected = append(rejected, Rejected{
				InstanceID: v.ID,
				Reason:     ReasonPoolForeign,
				Detail:     fmt.Sprintf("%s 池不借用池外实例（溢出策略为拒绝）", class),
				Stage:      RejectStageFilter,
			})
			continue
		}
		// 外池实例：其归属池的保留容量必须原样留给归属类别。
		// 不属于任何池的实例没有归属池，因此没有保留槽位要保护（reserved=0）。
		reserved := int64(0)
		if _, ok := other[v.ID]; ok {
			reserved = otherPoolReservedSlots(cfg, class)
		}
		heldCount := int64(0)
		if held != nil {
			heldCount = held(v.ID)
		}
		if ceiling := limits.forInstance(v.ID); ceiling > 0 {
			// 外池可借的上限 = 总容量 - 归属池保留槽位。
			//
			// 保留容量的语义是"归属池的请求优先用掉最后这 R 个槽位"，
			// 因此外池请求最多只能占用 C-R 个槽位。
			limit := ceiling - reserved
			inflight := int64(0)
			if effectiveInflight != nil {
				inflight = effectiveInflight(v.ID)
			}
			// held 是归属池当前占用该实例的请求数（仍在预留阶段的那些）。
			// 扣掉它是为了不把"刚预留、还没提交"的归属池请求误算成外池占用。
			foreign := inflight - heldCount
			if foreign < 0 {
				foreign = 0
			}
			if limit <= 0 || foreign >= limit {
				rejected = append(rejected, Rejected{
					InstanceID: v.ID,
					Reason:     ReasonPoolReserved,
					Detail: fmt.Sprintf("跨池可借余额已满（上限 %d，当前外池占用 %d，归属池保留槽位 %d）",
						limit, foreign, reserved),
					Stage: RejectStageFilter,
				})
				continue
			}
		}
		keptList = append(keptList, kept{view: v, own: false})
	}

	out := make([]registry.InstanceView, 0, len(keptList))
	if overflow == PoolOverflowSupplemental {
		// 本池优先，但同一组内保持候选原序，避免同池实例之间的相对顺序被打乱。
		for _, k := range keptList {
			if k.own {
				out = append(out, k.view)
			}
		}
		for _, k := range keptList {
			if !k.own {
				out = append(out, k.view)
			}
		}
		return out, rejected
	}
	for _, k := range keptList {
		out = append(out, k.view)
	}
	return out, rejected
}

// otherPoolReservedSlots 返回外池在**其成员实例**上保留的槽位数。
//
// 保留容量永远属于归属池：TTFT 池的保留槽位是留给 TTFT 请求的，
// TPOT 请求不得消费，反之亦然。
func otherPoolReservedSlots(cfg PoolConfig, class string) int64 {
	if class == PoolClassTPOT {
		return cfg.TTFTReservedSlots
	}
	return cfg.TPOTReservedSlots
}

// ---------------------------------------------------------------- 调度器接线

// applyPoolIsolation 把候选限制到请求所属的池。
//
// 关闭时原样返回候选，不做任何分配——这是"关闭时路由行为与引入之前逐位一致"
// 的实现保证。
func (s *Scheduler) applyPoolIsolation(
	candidates []registry.InstanceView,
	class string,
	cfg Config,
	load *schedLoad,
) ([]registry.InstanceView, []Rejected) {
	if !cfg.Pools.Enabled || len(candidates) == 0 {
		return candidates, nil
	}
	// 有效在途需要实例快照（真实在途 + 预留），而回调只给实例 ID，
	// 因此这里先建一张 ID → 快照的表。分池关闭时这张表根本不会建立。
	views := make(map[string]registry.InstanceView, len(candidates))
	for _, v := range candidates {
		views[v.ID] = v
	}
	return filterPoolCandidates(
		candidates,
		class,
		cfg.Pools,
		cfg.requestLimits(),
		func(id string) int64 {
			view, ok := views[id]
			if !ok {
				return 0
			}
			return s.effectiveInflightFrom(view, load)
		},
		func(id string) int64 {
			if s == nil || s.poolAccounting == nil {
				return 0
			}
			return s.poolAccounting.Held(id)
		},
	)
}

// poolOwnsInstance 判断某池类别是否为该实例的归属池。
//
// 一个实例只属于一个池（配置校验保证），所以"归属"是实例的属性而不是请求的属性。
func (s *Scheduler) poolOwnsInstance(cfg Config, instanceID, class string) bool {
	if !cfg.Pools.Enabled || instanceID == "" || class == "" {
		return false
	}
	members := PoolMembers(cfg.Pools, class)
	if members == nil {
		return false
	}
	_, ok := members[instanceID]
	return ok
}
