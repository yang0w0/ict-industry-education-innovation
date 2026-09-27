// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: **knee 准入**——按每个实例**自己的**服务曲线拐点（knee concurrency）
//       收紧该实例的准入预算，把它稳定在 knee 附近，而不是把所有实例
//       统一压到一个全局常数上。
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: knee 的全部参数来自 Config（M0），不得硬编码；
//           knee 的**估计**（"纯 TPOT 随负载曲线"的在线拟合）不属于本文件
//           ——那是 M7 信号层的职责，本文件只**消费**它，绝不另起一套采样。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---

package routing

import (
	"fmt"
	"sort"
	"strings"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------- knee 来源

// knee 取值的来源标签。
//
// 它会出现在诊断接口与启动日志里，不参与 M2 的标签口径。
const (
	// KneeSourceOnline 表示本次用的是**在线估计**的拐点（信号层给了样本）。
	KneeSourceOnline = "online"
	// KneeSourceConfig 表示样本不足，回退到**配置下界**。
	//
	// 它是冷启动与稀疏负载下的**正常**来源，不是异常：网关刚起来时
	// 一个 TPOT 样本都没有，此时用配置下界比用一个猜出来的拐点安全。
	KneeSourceConfig = "config"
	// KneeSourceOff 表示 knee 路径未启用（默认）。
	KneeSourceOff = "off"
)

// MinKneeStreamFloor 是 knee 解码流槽位的**硬地板**。
//
// **它不是可配置项，也不得被任何配置压到 1。** 历史缺陷：
// 槽位从 0 起步、经 `min_slots` 落到 1，于是每个实例只允许一条解码流，
// 准入门把其余请求全部挡下并最终 503——表面上是"TPOT 变好了"，
// 实际是"大部分请求根本没被服务"。地板取 2 的含义是：
// 任何实例在任何时刻都至少允许两条解码流并行，
// 低于这个数就不再是"控制并发"，而是"拒绝服务"。
const MinKneeStreamFloor = int64(2)

// knee 参数的默认值。
const (
	// DefaultKneeDefaultStreams 是样本不足时的**配置下界**（knee 的冷启动值）。
	//
	// 取 4：它与 `routing.output_pools` 的 xlong 档解码预算、
	// 以及本机 Mock 无放大区（`inflight ≤ 6`）同量级，是一个"不激进但可用"
	// 的起点。**绝不能取 1**：那等于把每个实例在冷启动期压到单流。
	DefaultKneeDefaultStreams = int64(4)
	// DefaultKneeMinStreams 是 knee 生效时的槽位地板。
	//
	// 取 2（= MinKneeStreamFloor）。配置可以把它写得更大，写得更小会被
	// 收敛回地板——见下文的硬约束说明。
	DefaultKneeMinStreams = int64(2)
	// DefaultKneeMinSamples 是"在线拐点可用"所需的最小样本数。
	//
	// 取 5：拐点是对"纯 TPOT 随负载"这条曲线的估计，样本太少时它由噪声
	// 主导。样本不足**不是**用 0 或 1 顶替，而是回退配置下界。
	DefaultKneeMinSamples = int64(5)
	// DefaultKneeRequestFactor 是**请求数**预算相对 knee 的倍数。
	//
	// 为什么请求数预算要单独给一个倍数而不是直接等于 knee：
	// knee 描述的是**解码**并发，而一个刚被派发的请求在收到首 Token 之前
	// 还占着 prefill / 等待位。请求数预算 = knee × 2 表达的是
	// "knee 条在解码，另有大约同样多还在 prefill 或排队"。
	// 它与解码流预算是**两个维度**，因此必须分开计、分开拒绝。
	DefaultKneeRequestFactor = int64(2)
	// DefaultKneeTokensPerStream 是**每条解码流**的预计 Token 工作量。
	//
	// 于是 Token 预算 = knee × 本值。它让 long / xlong 请求按**预计 decode
	// token 计费**：一条 1024 Token 的请求占的额度是 32 Token 请求的 32 倍，
	// 而不是"和短请求一样占一个名额"。
	DefaultKneeTokensPerStream = int64(2048)
)

// KneeConfig 是 knee 准入的参数。
//
// 它挂在 `routing.admission` 之下（`AdmissionConfig.Knee`），因为 knee
// 是准入的一种收紧方式而不是另一套准入：判定仍然只发生在
// `admissionVerdict`（硬过滤读检查）与 `tryReserve`（原子判定）两处。
type KneeConfig struct {
	// Enabled 是 knee 路径的显式开关。
	//
	// 默认 false。**但它不是唯一入口**：信号层一旦注入 `KneeSource`
	// （见 `SetKneeSource`），knee 会在准入总开关打开时自动接管——
	// 这样信号层合并后不需要改 M12 的装配即可生效。
	Enabled bool `yaml:"enabled"`

	// DefaultStreams 是样本不足时使用的解码流下界（0 = 用默认值 4）。
	DefaultStreams int64 `yaml:"default_streams"`

	// MinStreams 是槽位地板（0 = 用默认值 2）。
	//
	// 小于 `MinKneeStreamFloor` 的取值会被收敛到地板：地板是
	// "低于它就不再是控制并发而是拒绝服务"的物理下界，不是调参口。
	MinStreams int64 `yaml:"min_streams"`

	// MinSamples 是"在线拐点可用"的最小样本数（0 = 用默认值 5）。
	MinSamples int64 `yaml:"min_samples"`

	// RequestFactor 是请求数预算相对 knee 的倍数（0 = 用默认值 2）。
	RequestFactor int64 `yaml:"request_factor"`

	// TokensPerStream 是每条解码流的预计 Token 工作量（0 = 用默认值 2048）。
	TokensPerStream int64 `yaml:"tokens_per_stream"`
}

// DefaultKneeConfig 返回 knee 的默认参数（**Enabled 为 false**）。
func DefaultKneeConfig() KneeConfig {
	return KneeConfig{
		Enabled:         false,
		DefaultStreams:  DefaultKneeDefaultStreams,
		MinStreams:      DefaultKneeMinStreams,
		MinSamples:      DefaultKneeMinSamples,
		RequestFactor:   DefaultKneeRequestFactor,
		TokensPerStream: DefaultKneeTokensPerStream,
	}
}

// normalizeKneeConfig 收敛未配置与越界的取值。
func normalizeKneeConfig(k KneeConfig) KneeConfig {
	d := DefaultKneeConfig()
	if k.DefaultStreams <= 0 {
		k.DefaultStreams = d.DefaultStreams
	}
	// 配置下界本身也不得低于地板：它是"样本不足时用什么"，
	// 用一个低于地板的数会让冷启动期直接违反地板。
	if k.DefaultStreams < MinKneeStreamFloor {
		k.DefaultStreams = MinKneeStreamFloor
	}
	if k.MinStreams <= 0 {
		k.MinStreams = d.MinStreams
	}
	if k.MinStreams < MinKneeStreamFloor {
		k.MinStreams = MinKneeStreamFloor
	}
	if k.MinSamples <= 0 {
		k.MinSamples = d.MinSamples
	}
	if k.RequestFactor <= 0 {
		k.RequestFactor = d.RequestFactor
	}
	if k.TokensPerStream <= 0 {
		k.TokensPerStream = d.TokensPerStream
	}
	return k
}

// KneeDescription 返回一句话描述生效形态，供启动日志确认。
//
// 存在的理由与 AdmissionDescription / QueueDescription 相同：
// knee 的参数分散在开关、下界、地板、样本门槛与两个折算倍数里，
// "这轮实验到底按谁的拐点压"必须能一眼确认。
func (k KneeConfig) KneeDescription() string {
	if !k.Enabled {
		return "off"
	}
	return fmt.Sprintf(
		"on(default_streams=%d, min_streams=%d, min_samples=%d, request_factor=%d, tokens_per_stream=%d)",
		k.DefaultStreams, k.MinStreams, k.MinSamples, k.RequestFactor, k.TokensPerStream)
}

// ---------------------------------------------------------------- 信号源

// KneeSource 是 **M7 信号层**提供的拐点读取口。
//
// 语义：返回该实例在"纯 TPOT 随负载曲线"上的**拐点并发**——
// 也就是"再往上加并发，TPOT 开始明显被放大"的那个并发数。
//
// 实现方（m7-signals / M4）需要提供：
//
//	KneeConcurrency(model, instanceID string) (knee int64, samples int64, ok bool)
//
//	ok = false        样本不足或信号缺失 ⇒ M7 回退配置下界（**不是 0，也不是 1**）
//	knee <= 0         视为无有效拐点（同上）
//	samples           参与拟合的样本数，与 `MinSamples` 比较
//
// **为什么是一个接口而不是直接读字段**：`registry.Signals` 目前没有 knee
// 字段，而 M4 不属于本模块（铁律 1 / 5）。定义接口之后有两种接入方式，
// 都不需要改 M7：
//
//	① `*registry.Registry` 直接实现本接口 ⇒ `NewScheduler` 用类型断言
//	   自动接管，**M12 一行都不用改**；
//	② M12 注入一个适配器（例如把 `Signals.KneeConcurrency` /
//	   `Signals.KneeSamples` 两个字段包成方法）。
//
// M7 **不自己估计 knee**：那会造出第二套采样与第二个真相来源，
// 而两者的一致性没法靠测试长期守住。
type KneeSource interface {
	KneeConcurrency(model, instanceID string) (knee int64, samples int64, ok bool)
}

// KneeReading 是某实例当前生效的 knee 读数，供诊断与测试观察。
type KneeReading struct {
	// Knee 是本次采用的拐点并发（在线估计或配置下界）。
	Knee int64
	// Samples 是信号层报告的样本数（配置回退时为 0）。
	Samples int64
	// Source 是取值来源：`online` / `config`。
	Source string
	// EffectiveStreams 是折进准入门之后的解码流槽位上限。
	//
	// 它与 `Knee` 可能不同：还要与配置的 `max_decode_streams` 取较小者，
	// 并抬到地板之上。
	EffectiveStreams int64
}

// SetKneeSource 注入拐点信号源（M7 信号层 / M4）。
//
// 传 nil 表示撤销注入。注入之后，只要准入总开关（`routing.admission.enabled`）
// 是打开的，knee 就会接管解码流槽位预算——不需要额外配置项。
func (s *Scheduler) SetKneeSource(src KneeSource) {
	if s == nil {
		return
	}
	s.mu.Lock()
	s.kneeSource = src
	s.mu.Unlock()
}

// kneeSourceSnapshot 读当前注入的信号源。
func (s *Scheduler) kneeSourceSnapshot() KneeSource {
	if s == nil {
		return nil
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.kneeSource
}

// KneeSnapshot 返回各实例当前生效的 knee 读数。
//
// 与 AdmissionSnapshot / CapacitySnapshot 同一用途：knee 是"读数 → 判定"
// 之间的输入，一旦读错口径，症状是"某个实例被无理由地压到极少槽位"——
// 把它读出来，这类问题就从"看不见"变成"一眼可见"。
func (s *Scheduler) KneeSnapshot() map[string]KneeReading {
	out := make(map[string]KneeReading)
	if s == nil || s.reg == nil {
		return out
	}
	s.mu.Lock()
	cfg := s.cfg
	s.mu.Unlock()
	if !s.kneeEnabled(cfg) {
		return out
	}
	for _, v := range s.reg.AllInstances() {
		limit, src, samples := s.kneeStreamLimit(v, cfg)
		configured := cfg.Admission.BudgetFor(v.ID).MaxDecodeStreams
		out[v.ID] = KneeReading{
			Knee:             limit,
			Samples:          samples,
			Source:           src,
			EffectiveStreams: effectiveKneeStreamLimit(limit, configured, cfg.Admission.Knee),
		}
	}
	return out
}

// kneeFloorOf 返回生效的槽位地板（**恒 >= MinKneeStreamFloor**）。
func kneeFloorOf(k KneeConfig) int64 {
	floor := k.MinStreams
	if floor < MinKneeStreamFloor {
		floor = MinKneeStreamFloor
	}
	return floor
}

// kneeEnabled 报告 knee 路径本次是否生效。
//
// 三个条件缺一不可：
//
//	① 准入总开关 `routing.admission.enabled` 打开
//	   —— knee 只收紧**准入**预算，准入关着时它无处落地；
//	② 要么显式配置 `routing.admission.knee.enabled: true`，
//	   要么信号层已经注入了 `KneeSource`（自动接管，见 KneeSource 的说明）。
//
// 两个入口都关 ⇒ 本函数返回 false ⇒ knee 那一段**一次都不读**，
// 选点、成本分与错误码与引入本项之前逐位一致。
func (s *Scheduler) kneeEnabled(cfg Config) bool {
	if !cfg.Admission.Enabled {
		return false
	}
	if cfg.Admission.Knee.Enabled {
		return true
	}
	return s.kneeSourceSnapshot() != nil
}

// kneeStreamLimit 返回某实例本次采用的拐点与来源。
//
// 返回 (拐点, 来源, 样本数)。样本不足或信号缺失时返回**配置下界**
// （`Knee.DefaultStreams`，且已被 normalize 抬到 >= 2），
// 而不是 0、也不是 1。
func (s *Scheduler) kneeStreamLimit(
	v registry.InstanceView,
	cfg Config,
) (limit int64, source string, samples int64) {
	k := cfg.Admission.Knee
	if src := s.kneeSourceSnapshot(); src != nil {
		knee, samples, ok := src.KneeConcurrency(v.Model, v.ID)
		if ok && knee > 0 && samples >= k.MinSamples {
			return knee, KneeSourceOnline, samples
		}
		// 有源但样本不足：**不是**用一个猜出来的值，而是回退配置下界。
		// 注意这里仍把样本数带出去，让诊断能回答"为什么现在还在用下界"。
		return k.DefaultStreams, KneeSourceConfig, samples
	}
	return k.DefaultStreams, KneeSourceConfig, 0
}

// effectiveKneeStreamLimit 把拐点折成**生效**的解码流槽位上限。
//
// 三个动作，顺序不能反：
//
//	① 与配置的 `max_decode_streams` 取较小者（0 = 配置不限制）
//	② 抬到地板 `kneeFloorOf` 之上
//	③ 再抬一次：地板必须在最终值上成立
//
// 第 ②③ 步是**硬约束**而不是调参：配置把 `max_decode_streams` 写成 1、
// 或信号层报出一个 1，都会让该实例退化成单流，
// 而"单流"在压测里的表现是"成功率崩掉、TPOT 看起来很好"——
// 也就是本项要根治的那个历史缺陷。M0 会在加载阶段拒绝
// `max_decode_streams < knee.min_streams` 的配置，这里是兜底。
func effectiveKneeStreamLimit(limit, configured int64, k KneeConfig) int64 {
	floor := kneeFloorOf(k)
	if limit <= 0 {
		limit = floor
	}
	if configured > 0 && configured < limit {
		limit = configured
	}
	if limit < floor {
		limit = floor
	}
	return limit
}

// kneeBudgetFor 把 knee 折进某实例的**三项**准入预算。
//
// 三项是**分离**的，各自有独立上限与独立拒绝原因（禁止事项 24）：
//
//	请求数       knee × RequestFactor   → 在途请求数（含 prefill / 排队）
//	Token 工作量 knee × TokensPerStream → long / xlong 按预计 decode token 计费
//	解码流槽位   knee（夹到配置上限与地板之间）
//
// **只在配置里那一项为 0（未限制）时才派生**：部署方显式写了上限时，
// 那是更强的声明，派生值不得覆盖它。
func kneeBudgetFor(b AdmissionBudget, kneeLimit int64, k KneeConfig) AdmissionBudget {
	floor := kneeFloorOf(k)
	if b.MaxInflightRequests <= 0 {
		b.MaxInflightRequests = kneeLimit * k.RequestFactor
	}
	if b.MaxInflightTokens <= 0 {
		b.MaxInflightTokens = kneeLimit * k.TokensPerStream
	}
	b.MaxDecodeStreams = effectiveKneeStreamLimit(b.MaxDecodeStreams, 0, k)
	if b.MaxDecodeStreams > kneeLimit {
		b.MaxDecodeStreams = kneeLimit
	}
	if b.MaxDecodeStreams < floor {
		b.MaxDecodeStreams = floor
	}
	return b
}

// KneeStreamLimits 返回各实例当前生效的解码流槽位上限（`<实例>|<上限>`）。
//
// 给诊断与测试用：验收要求"两个不同 knee 的实例各自被压到**各自**的 knee
// 而不是一个全局常数"，这条要求必须能一次性读出来，而不是去逐条比对
// 决策日志里的 `Rejected.Detail`。
func (s *Scheduler) KneeStreamLimits() map[string]int64 {
	out := make(map[string]int64)
	if s == nil || s.reg == nil {
		return out
	}
	s.mu.Lock()
	cfg := s.cfg
	s.mu.Unlock()
	if !s.kneeEnabled(cfg) {
		return out
	}
	for _, v := range s.reg.AllInstances() {
		limit, _, _ := s.kneeStreamLimit(v, cfg)
		configured := cfg.Admission.BudgetFor(v.ID).MaxDecodeStreams
		out[v.ID] = effectiveKneeStreamLimit(limit, configured, cfg.Admission.Knee)
	}
	return out
}

// KneeLimitsDescription 返回一句话描述各实例生效的槽位上限，供报告与启动日志。
//
// 实例按 ID 排序后再拼接：map 遍历顺序随机，不排序会让同一次实验的两条
// 日志看起来不一样，事后比对时被误判成"配置变了"。
func (s *Scheduler) KneeLimitsDescription() string {
	limits := s.KneeStreamLimits()
	if len(limits) == 0 {
		return "off"
	}
	ids := make([]string, 0, len(limits))
	for id := range limits {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	parts := make([]string, 0, len(ids))
	for _, id := range ids {
		parts = append(parts, fmt.Sprintf("%s=%d", id, limits[id]))
	}
	return strings.Join(parts, " ")
}
