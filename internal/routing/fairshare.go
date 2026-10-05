// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 按「后端 × 输出长度档位」的公平调度——用 deficit round robin
//       在 {实例 × short/medium/long/xlong} 这 8 个桶之间分配放行机会，
//       保证每个后端收到各档请求的构成与整体到达构成一致。
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 量子、各档权重一律来自 Config（M0），不得硬编码。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---

package routing

import (
	"fmt"
	"math"
	"sort"
	"strings"
)

// ---------------------------------------------------------------- 配置

// FairShareConfig 是按「后端 × 输出长度档位」公平调度的配置，
// 全部来自 M0 的 `routing.fair_share`。
//
// **问题**：只在总量上做负载均衡时，ON 面与 OFF 面的**请求构成**会不一致——
// 一个把长输出请求系统性挪到快节点、把短请求挪到慢节点的策略，pooled 口径
// 看起来有收益，而按输出长度分层的口径仍然失败。这类失真在没有分层约束时
// 无法从总量指标上察觉。
//
// **做法**：为 {实例 × 档位} 的每个组合维护一个 deficit 计数，用 DRR 分配
// "放行机会"。分数仍然决定**顺序**（谁先拿），DRR 只决定**份额**
// （每个实例在每个档位上拿多少）。两层分开之后，评分可以继续按速度优化，
// 而各档的构成不会被评分改变。
//
// **为什么权重只能按实例给、不能按档位给**（这是一条刻意的设计约束）：
//
//	按实例给 → 每个档位的分配比例都被缩放成同一个比值，
//	           因此"某实例的各档构成"仍然等于整体到达构成 → 构成一致成立。
//	按档位给 → 某一档被单独缩放，该实例的构成随即偏离整体构成 →
//	           正是本机制要消除的那类失真。
//
// 所以本结构只提供 `InstanceWeights`，**不提供按档位的权重**。
//
// **`Enabled` 默认 false**：关闭时本结构一次都不读，选点与成本分与引入本项
// 之前逐位一致。
type FairShareConfig struct {
	// Enabled 是总开关。
	Enabled bool `yaml:"enabled"`

	// Quantum 是每轮为每个候选桶补充赤字额度的基准（默认 1.0）。
	//
	// 它必须来自配置而不是硬编码（铁律 6）。物理含义是"一个请求"，
	// 因此实际取值就是 1.0；它同时决定赤字的取值范围，
	// 配成非 1 的值不会改变份额比例（所有桶一起被缩放），只改变
	// deficit 的绝对值与"欠了几次"的读数。
	Quantum float64 `yaml:"quantum"`

	// InstanceWeights 是**按实例**的份额权重（实例 ID → 权重，缺省 1.0）。
	//
	// 它让"快节点多拿一些"与"各实例的档位构成一致"这两件事同时成立：
	// 权重对**所有档位一致地**缩放，因此各实例内部的档位构成不变。
	//
	// 例：`{mock-a: 1.75}` 表示 mock-a 在每个档位上拿 1.75/2.75 ≈ 64%，
	// 而它的短/中/长/超长构成仍与整体到达构成相同。
	//
	// 未列出的实例权重为 1.0。权重必须为正：为 0 会让该实例永远拿不到
	// 放行机会（症状是"这台完全没有流量"，而配置看上去只是"权重小一点"）。
	InstanceWeights map[string]float64 `yaml:"instance_weights"`
}

// 按档公平调度的默认参数。
const (
	// DefaultFairShareQuantum 是默认的每轮赤字额度。
	DefaultFairShareQuantum = 1.0
	// DefaultFairShareWeight 是未列出实例的默认份额权重（等分）。
	DefaultFairShareWeight = 1.0
)

// DefaultFairShareConfig 返回按档公平调度的默认参数（**Enabled 为 false**）。
func DefaultFairShareConfig() FairShareConfig {
	return FairShareConfig{
		Enabled:         false,
		Quantum:         DefaultFairShareQuantum,
		InstanceWeights: nil,
	}
}

// normalizeFairShareConfig 把"配置里没写"（0 值）的参数替换成默认值。
//
// 实例权重必须为正：权重为 0（或负数）会让该档的该实例永远拿不到赤字，
// 表现为"这一台完全没有流量"——静默且极难定位。非法值一律**删除该条目**
// （回落到 1.0），而不是整体拒绝加载：一个笔误不该让整个网关起不来，
// 但必须让它退回到有明确定义的默认行为。
func normalizeFairShareConfig(f FairShareConfig) FairShareConfig {
	d := DefaultFairShareConfig()
	if f.Quantum <= 0 || math.IsNaN(f.Quantum) || math.IsInf(f.Quantum, 0) {
		f.Quantum = d.Quantum
	}
	if len(f.InstanceWeights) > 0 {
		norm := make(map[string]float64, len(f.InstanceWeights))
		for id, w := range f.InstanceWeights {
			if strings.TrimSpace(id) == "" {
				continue
			}
			if w <= 0 || math.IsNaN(w) || math.IsInf(w, 0) {
				continue
			}
			norm[id] = w
		}
		f.InstanceWeights = norm
	}
	return f
}

// WeightFor 返回某实例的份额权重。
//
// 它**只按实例取值、与档位无关**，这是"构成一致"能成立的前提，
// 理由见 FairShareConfig 的说明。
func (f FairShareConfig) WeightFor(instanceID string) float64 {
	if len(f.InstanceWeights) == 0 {
		return DefaultFairShareWeight
	}
	if w, ok := f.InstanceWeights[instanceID]; ok && w > 0 {
		return w
	}
	return DefaultFairShareWeight
}

// FairShareDescription 返回一句话描述生效形态，供启动日志确认。
func (f FairShareConfig) FairShareDescription() string {
	if !f.Enabled {
		return "off"
	}
	weights := "equal"
	if len(f.InstanceWeights) > 0 {
		ids := make([]string, 0, len(f.InstanceWeights))
		for id := range f.InstanceWeights {
			ids = append(ids, id)
		}
		// 排序后再拼接：map 遍历顺序随机，不排序会让同一次实验的两条启动
		// 日志看起来不一样，事后比对时会被误判成"配置变了"。
		sort.Strings(ids)
		parts := make([]string, 0, len(ids))
		for _, id := range ids {
			parts = append(parts, fmt.Sprintf("%s:%g", id, f.InstanceWeights[id]))
		}
		weights = strings.Join(parts, "/")
	}
	return fmt.Sprintf("on(quantum=%g, instance_weights=%s)", f.Quantum, weights)
}

// ---------------------------------------------------------------- DRR 状态

// drrBucket 是 {实例 × 输出档位} 组合的赤字计数。
//
// deficit 的语义是"这个组合还欠几次放行机会"：
//
//	> 0  它被派发得比应得份额少，应当优先拿机会
//	< 0  它被派发得比应得份额多，应当让给别的组合
//
// 与既有 dispatchShare（指数衰减的派发占比）的区别：后者回答
// "整体上谁拿得多"，本结构回答"**在这一档上**谁拿得多"。
// 只有一个数字时，长请求全部去了 A、短请求全部去了 B 这种构成失真
// 在总量上是看不见的——这正是本项要解决的问题。
type drrBucket struct {
	deficit float64
	// granted 是该组合累计实际派发次数，供诊断与"ON/OFF 构成一致"的核对。
	// 它与 M2 的 output_class_decisions_total 是同一个事实的两个观测面：
	// 指标面按时间聚合，这里给出调度器内部当下的即时值。
	granted int64
}

// drrKey 构造桶的内部键。用 \x00 分隔而不是 '-' 或 '|'：
// 实例 ID 是外部输入，可能包含任何可打印字符，用可打印分隔符会让
// "a-b" + "c" 与 "a" + "b-c" 撞到同一个键上。
func drrKey(instanceID string, class OutputClass) string {
	return instanceID + "\x00" + class.String()
}

// displayBucket 把内部键渲染成人读形式（`<instance>|<class>`）。
//
// 决策日志、诊断接口与 `Decision.FairShareBucket` 一律用它，
// 而不是把带 \x00 的内部键直接暴露出去：日志里的不可见控制字符会让
// "为什么改写到了这一台"在 grep/对比时完全对不上。
func displayBucket(instanceID string, class OutputClass) string {
	return instanceID + "|" + class.String()
}

// ---------------------------------------------------------------- 选择

// fairShareChoice 是一次按档公平调度的结果。
type fairShareChoice struct {
	// Chosen 是最终应当派发的实例 ID。
	Chosen string
	// Redirected 为 true 表示 DRR 把首选改成了别的实例（份额约束生效）。
	Redirected bool
	// From 是被改掉的原首选（仅在 Redirected 为 true 时有意义）。
	From string
	// Bucket 是本次决策所属的桶（"<instance>|<class>"，便于日志阅读）。
	Bucket string
	// Deficit 是选中桶在本次判定前的赤字，供解释"为什么改到了它"。
	Deficit float64
}

// fairShareChoose 用 deficit round robin 在候选之间分配放行机会。
//
// 算法（每个档位一组独立的 DRR）：
//
//  1. 首选（评分最优者）的桶赤字 ≥ 0 → 直接用它。**评分决定顺序**。
//  2. 否则在所有候选里找赤字最大的桶；它 ≥ 0 → 改用它（份额约束生效）。
//  3. 全部候选的赤字都 < 0 → 说明这一轮已经发够了，为每个候选补
//     `quantum × weight`，回到第 1 步。
//
// 第 1 步必须在第 2 步之前：它保证"评分仍然说了算"——DRR 只在首选
// 已经超发时才介入。反过来（先比赤字再比评分）会让分数完全失效，
// 退化成纯轮询。
//
// 本函数**不写状态**：赤字的扣减发生在调用方真正预留成功之后，
// 否则一次失败的预留会白扣掉一个份额，让该实例被无理由地少派发。
func (s *Scheduler) fairShareChoose(
	preferred string,
	scored []ScoreBreakdown,
	class OutputClass,
	cfg FairShareConfig,
) fairShareChoice {
	choice := fairShareChoice{Chosen: preferred, Bucket: displayBucket(preferred, class)}
	if !cfg.Enabled || len(scored) <= 1 || preferred == "" {
		return choice
	}

	quantum := cfg.Quantum
	if quantum <= 0 {
		quantum = DefaultFairShareQuantum
	}

	// 候选实例 ID 去重：scored 每个候选一条，正常情况下已经唯一，
	// 但按 ID 去重能让"同一个实例出现两次"这种上游异常不会让它的
	// 份额被算两遍。
	ids := make([]string, 0, len(scored))
	seen := make(map[string]bool, len(scored))
	for _, b := range scored {
		if b.InstanceID == "" || seen[b.InstanceID] {
			continue
		}
		seen[b.InstanceID] = true
		ids = append(ids, b.InstanceID)
	}
	if len(ids) <= 1 || !seen[preferred] {
		return choice
	}

	// 每个实例每轮的赤字额度 = quantum × 该实例的份额权重。
	//
	// 只按实例加权、与档位无关：这样每个档位的分配比例都被缩放成同一个
	// 比值，"该实例的各档构成"因此仍然等于整体到达构成。
	credit := make(map[string]float64, len(ids))
	total := 0.0
	for _, id := range ids {
		w := cfg.WeightFor(id)
		credit[id] = quantum * w
		total += w
	}
	if total <= 0 {
		return choice
	}

	// maxRounds 是补充轮数的上限。它只用于封顶极端情况（首选被严重超发，
	// 例如它刚从长期独占里出来）：上限内按 DRR 走，超过上限直接把机会给
	// 赤字最大的候选——那是 DRR 的公平方向，同时保证本函数一定有返回值。
	const maxRounds = 8

	s.mu.Lock()
	defer s.mu.Unlock()

	defOf := func(id string) float64 {
		if b, ok := s.fairShare[drrKey(id, class)]; ok {
			return b.deficit
		}
		return 0
	}

	for round := 0; round < maxRounds; round++ {
		if d := defOf(preferred); d >= 0 {
			choice.Chosen = preferred
			choice.Bucket = displayBucket(preferred, class)
			choice.Deficit = d
			return choice
		}
		// 找一个赤字非负的候选。按 ids 的原始顺序取第一个就够：
		// ids 的顺序来自 scored，而 scored 已经按 Cost 升序排过，
		// 因此"第一个额度非负者"天然是**评分更优**的那个——
		// 顺序与份额两层准则在这里仍然保持"评分优先"。
		positive := ""
		for _, id := range ids {
			if defOf(id) >= 0 {
				positive = id
				break
			}
		}
		if positive != "" {
			choice.Chosen = positive
			choice.Redirected = positive != preferred
			if choice.Redirected {
				choice.From = preferred
			}
			choice.Bucket = displayBucket(positive, class)
			choice.Deficit = defOf(positive)
			return choice
		}
		// 全部为负：开新一轮。
		if s.fairShare == nil {
			s.fairShare = make(map[string]*drrBucket, 8)
		}
		for _, id := range ids {
			k := drrKey(id, class)
			b, ok := s.fairShare[k]
			if !ok {
				b = &drrBucket{}
				s.fairShare[k] = b
			}
			b.deficit += credit[id]
		}
	}

	// 超过轮数上限：把机会给赤字最大的候选（DRR 的公平方向）。
	choice.Chosen = ids[0]
	maxDef := math.Inf(-1)
	for _, id := range ids {
		if d := defOf(id); d > maxDef {
			maxDef, choice.Chosen = d, id
		}
	}
	choice.Redirected = choice.Chosen != preferred
	if choice.Redirected {
		choice.From = preferred
	}
	choice.Bucket = displayBucket(choice.Chosen, class)
	choice.Deficit = maxDef
	return choice
}

// fairShareCommit 在预留成功后扣减对应桶的赤字。
//
// 必须由**真正预留成功**的那个实例调用，而不是首选实例：`tryReserve`
// 失败时会按排序继续尝试下一个候选，实际派发的对象可能不是首选。
// 用首选去扣会让"没派发出去的实例被记一次超发"，份额随之漂移。
//
// **这里只扣减、不补充**。补充只发生在"全部候选的赤字都为负"时
// （`fairShareChoose` 的新一轮）。若在这里也补一次，赤字的净变化恒为 0
// （+quantum −1 再 −1 …），实例将永远保持赤字非负，
// DRR 随之完全失效——选点退回纯评分，而表面上"公平调度是开着的"。
func (s *Scheduler) fairShareCommit(instanceID string, class OutputClass) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.fairShare == nil {
		s.fairShare = make(map[string]*drrBucket, 8)
	}
	k := drrKey(instanceID, class)
	b, ok := s.fairShare[k]
	if !ok {
		b = &drrBucket{}
		s.fairShare[k] = b
	}
	b.deficit--
	b.granted++
}

// FairShareSnapshot 返回各 {实例 × 档位} 桶的赤字与累计派发次数。
//
// 键的格式是 `<instance>|<class>`（人读用；内部键用的是 \x00 分隔）。
// 暴露它的理由与 ReservedSnapshot 相同：份额机制一旦算错，症状是
// "某一档的请求总是去同一台"——而那在 pooled 指标上完全看不出来。
func (s *Scheduler) FairShareSnapshot() map[string]float64 {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make(map[string]float64, len(s.fairShare))
	for k, b := range s.fairShare {
		out[strings.ReplaceAll(k, "\x00", "|")] = b.deficit
	}
	return out
}

// FairShareGranted 返回各 {实例 × 档位} 桶的累计派发次数。
//
// 这是"ON 面与 OFF 面的请求构成是否一致"最直接的证据：把两个面各自的
// 这张表除以总数，得到的分布应当逐档相同。它与 M2 的
// `output_class_decisions_total{model,backend_id,class}` 同源，
// 区别只在于这里不经过时间聚合。
func (s *Scheduler) FairShareGranted() map[string]int64 {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make(map[string]int64, len(s.fairShare))
	for k, b := range s.fairShare {
		if b.granted == 0 {
			continue
		}
		out[strings.ReplaceAll(k, "\x00", "|")] = b.granted
	}
	return out
}

// FairShareClassComposition 计算某实例上各档的构成占比，供报告直接引用。
//
// 返回 map[class]share，分母是该实例实际派发的总数。它存在的意义是
// 把"构成是否一致"这件事变成一次可直接调用的计算，而不是让报告脚本
// 各自去聚合两套指标——两套聚合口径迟早会漂移。
func (s *Scheduler) FairShareClassComposition(instanceID string) map[string]float64 {
	s.mu.Lock()
	defer s.mu.Unlock()
	counts := make(map[string]int64, len(OutputClassNames))
	var total int64
	for i, name := range OutputClassNames {
		if b, ok := s.fairShare[drrKey(instanceID, OutputClass(i))]; ok {
			counts[name] = b.granted
			total += b.granted
		}
	}
	out := make(map[string]float64, len(counts))
	if total == 0 {
		return out
	}
	for name, n := range counts {
		out[name] = float64(n) / float64(total)
	}
	return out
}
