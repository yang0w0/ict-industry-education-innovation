package metrics

// 本文件是 B15 冻结 §7「高基数防护」的可证伪测试。
//
// --- 模块边界声明 ---
// 模块: M2 指标口径 (internal/metrics/)
// 职责: 断言新增家族的标签基数**不超过**冻结文件给出的上界。
// 允许修改: 本文件、internal/metrics/ 下的文件。
// 禁止修改: internal/api/（调用点在那里）。
// 接口文档: docs/interfaces/metrics.md
// ---

import (
	"sort"
	"testing"

	"github.com/prometheus/client_golang/prometheus"
)

// seriesCount 返回一个家族的**时间序列条数**（即标签组合数）。
//
// 用"条数"而不是"样本数"：基数爆炸的定义就是标签组合数，
// 而同一个标签组合无论写入多少次都只占一条序列。
func seriesCount(t *testing.T, reg *prometheus.Registry, name string) int {
	t.Helper()
	families, err := reg.Gather()
	if err != nil {
		t.Fatalf("Gather 失败: %v", err)
	}
	for _, f := range families {
		if f.GetName() == name {
			return len(f.GetMetric())
		}
	}
	return 0
}

// labelValuesOf 返回一个家族某个标签的**去重取值集合**。
func labelValuesOf(t *testing.T, reg *prometheus.Registry, name, label string) []string {
	t.Helper()
	families, err := reg.Gather()
	if err != nil {
		t.Fatalf("Gather 失败: %v", err)
	}
	seen := map[string]bool{}
	for _, f := range families {
		if f.GetName() != name {
			continue
		}
		for _, metric := range f.GetMetric() {
			for _, lp := range metric.GetLabel() {
				if lp.GetName() == label {
					seen[lp.GetValue()] = true
				}
			}
		}
	}
	out := make([]string, 0, len(seen))
	for v := range seen {
		out = append(out, v)
	}
	sort.Strings(out)
	return out
}

// junkLabels 是一批**故意越界**的标签值：模拟 M7 侧字段漂移
// （改名、加前缀、写中文自由文本、把请求 ID 塞进来）。
//
// 它代表的是真实风险：`violation_reason` / `transition_reason` 在 M7 里
// 都是字符串字段，一次重构就可能产出新取值。缺少闸门时，这些值会
// **永久**占住时间序列（Prometheus 不会遗忘已出现的标签组合）。
var junkLabels = []string{
	"", "unknown", "UNKNOWN", "ttft_over_budget_v2", "TTFT_OVER_BUDGET",
	"req-8f3a-4c1b", "在途 9 > 拐点 6", "tenant-42", "prompt:你好",
	"a/b/c", "x" + string(rune(0x4e2d)),
}

// TestSchedViolationCardinalityBound 断言违约家族的基数上界。
//
// 冻结 §7：`violation_reason` ≤ §3 条目数（12）、`tier` ≤ 4、`backend` ≤ 实例数。
// 构造上界 = 12 × 4 × 实例数。测试用 3 个实例 ⇒ 144。
func TestSchedViolationCardinalityBound(t *testing.T) {
	m := New()
	backends := []string{"mock-a", "mock-b", "mock-c"}

	// 全部合法组合。
	for _, b := range backends {
		for _, tier := range Tiers {
			for _, reason := range ViolationReasons {
				m.RecordSchedViolation(b, tier, reason)
			}
		}
	}
	// 越界取值必须被拒绝，不得新增任何序列。
	for _, b := range backends {
		for _, tier := range append(append([]string{}, Tiers...), junkLabels...) {
			for _, reason := range append(append([]string{}, ViolationReasons...), junkLabels...) {
				m.RecordSchedViolation(b, tier, reason)
			}
		}
	}
	// 空 backend 不得写入。
	for _, reason := range ViolationReasons {
		m.RecordSchedViolation("", TierShort, reason)
	}

	bound := len(ViolationReasons) * len(Tiers) * len(backends)
	if got := seriesCount(t, m.registry, "routecache_sched_violation_total"); got != bound {
		t.Errorf("sched_violation_total 的序列数应为上界 %d（12 reason × 4 tier × 3 backend），实际 %d"+
			"——越界取值泄漏成了新序列", bound, got)
	}
	if got := labelValuesOf(t, m.registry, "routecache_sched_violation_total", "violation_reason"); len(got) != len(ViolationReasons) {
		t.Errorf("violation_reason 的取值集合应恰为冻结 §3 的 %d 项，实际 %d 项：%v",
			len(ViolationReasons), len(got), got)
	}
	if got := labelValuesOf(t, m.registry, "routecache_sched_violation_total", "tier"); len(got) != len(Tiers) {
		t.Errorf("tier 的取值集合应恰为 %d 项，实际 %d 项：%v", len(Tiers), len(got), got)
	}
}

// TestSchedConfidenceCardinalityBound 断言置信度家族的基数上界（4 × 实例数）。
func TestSchedConfidenceCardinalityBound(t *testing.T) {
	m := New()
	backends := []string{"mock-a", "mock-b"}
	for _, b := range backends {
		for _, c := range SignalConfidences {
			m.RecordSchedConfidence(b, c)
		}
		for _, junk := range junkLabels {
			m.RecordSchedConfidence(b, junk)
		}
	}
	bound := len(SignalConfidences) * len(backends)
	if got := seriesCount(t, m.registry, "routecache_sched_confidence_total"); got != bound {
		t.Errorf("sched_confidence_total 应为 %d 条，实际 %d 条", bound, got)
	}
	if got := labelValuesOf(t, m.registry, "routecache_sched_confidence_total", "signal_confidence"); len(got) != len(SignalConfidences) {
		t.Errorf("signal_confidence 取值集合应恰为 %d 项，实际 %v", len(SignalConfidences), got)
	}
}

// TestSchedPredictionAndSlackBound 断言两个"kind × tier"直方图的基数上界。
//
// 冻结 §7 明文禁止把**预测值本身**放进标签，因此这里只有 2 × 4 = 8 条。
// 直方图是**一条**序列里带多个桶，不是每个观测值一条序列。
func TestSchedPredictionAndSlackBound(t *testing.T) {
	m := New()
	// 写入大量互不相同的观测值：它绝不该增加序列条数。
	for i := 0; i < 500; i++ {
		for _, kind := range PredictionKinds {
			for _, tier := range Tiers {
				m.ObserveSchedPredictionError(kind, tier, float64(i)-250)
				m.ObserveSchedSlack(kind, tier, float64(i)-250)
			}
			for _, junk := range junkLabels {
				m.ObserveSchedPredictionError(kind, junk, 1)
				m.ObserveSchedSlack(junk, junk, 1)
			}
		}
	}
	bound := len(PredictionKinds) * len(Tiers)
	if got := seriesCount(t, m.registry, "routecache_sched_prediction_error_ms"); got != bound {
		t.Errorf("sched_prediction_error_ms 应为 %d 条（观测值不进标签），实际 %d 条", bound, got)
	}
	if got := seriesCount(t, m.registry, "routecache_sched_slack_ms"); got != bound {
		t.Errorf("sched_slack_ms 应为 %d 条（观测值不进标签），实际 %d 条", bound, got)
	}
}

// TestSchedValueFamiliesAreNotLabeled 断言"动态量不进标签"。
//
// 冻结 §7：`prefix_saving_tokens` / 预测耗时 / 压力值 / slack
// **一律用 Histogram/Gauge，不做标签**。这条测试是它的机械形式：
// 只要有人给这些家族加了第二个标签，标签名集合就会变，测试立刻失败。
func TestSchedValueFamiliesAreNotLabeled(t *testing.T) {
	m := New()
	m.ObserveSchedPrefixSaving("mock-a", 512)
	m.ObserveSchedProjectedDecodeLoad("mock-a", 3.5)
	m.ObserveSchedPredictionError(KindTTFT, TierShort, 10)
	m.ObserveSchedSlack(KindTTFT, TierShort, 10)
	m.SetGuardBaselineAge("mock-a", 1000)
	m.ObserveL3QueryLatency(L3StageTotal, 12)

	families, err := m.registry.Gather()
	if err != nil {
		t.Fatalf("Gather 失败: %v", err)
	}
	// 家族名 → 允许的标签集合（顺序无关）。
	want := map[string][]string{
		"routecache_sched_prefix_saving_tokens":  {"backend"},
		"routecache_sched_projected_decode_load": {"backend"},
		"routecache_sched_prediction_error_ms":   {"kind", "tier"},
		"routecache_sched_slack_ms":              {"kind", "tier"},
		"routecache_guard_baseline_age_ms":       {"instance"},
		"routecache_l3_query_latency_ms":         {"stage"},
	}
	for _, f := range families {
		allowed, ok := want[f.GetName()]
		if !ok {
			continue
		}
		if len(f.GetMetric()) == 0 {
			t.Errorf("%s 没有任何样本", f.GetName())
			continue
		}
		got := make([]string, 0, 4)
		for _, lp := range f.GetMetric()[0].GetLabel() {
			got = append(got, lp.GetName())
		}
		sort.Strings(got)
		if len(got) != len(allowed) {
			t.Errorf("%s 的标签集应为 %v，实际 %v", f.GetName(), allowed, got)
			continue
		}
		for i := range allowed {
			if got[i] != allowed[i] {
				t.Errorf("%s 的标签集应为 %v，实际 %v", f.GetName(), allowed, got)
				break
			}
		}
	}
}

// TestGuardFamilyCardinalityBound 断言守卫家族的基数上界。
func TestGuardFamilyCardinalityBound(t *testing.T) {
	m := New()
	instances := []string{"mock-a", "mock-b"}

	// guard_state 是枚举 Gauge：**无论切换多少次**，每个实例恒定 3 条。
	for i := 0; i < 20; i++ {
		for _, inst := range instances {
			for _, st := range GuardStates {
				m.SetGuardState(inst, st)
			}
			for _, junk := range junkLabels {
				m.SetGuardState(inst, junk)
			}
		}
	}
	if got, want := seriesCount(t, m.registry, "routecache_guard_state"),
		len(GuardStates)*len(instances); got != want {
		t.Errorf("guard_state 应为 %d 条（枚举 Gauge），实际 %d 条", want, got)
	}

	// guard_transition_total：11 个原因 × 实例数。
	for _, inst := range instances {
		for _, r := range TransitionReasons {
			m.RecordGuardTransitionReason(inst, r)
		}
		for _, junk := range junkLabels {
			m.RecordGuardTransitionReason(inst, junk)
		}
	}
	if got, want := seriesCount(t, m.registry, "routecache_guard_transition_total"),
		len(TransitionReasons)*len(instances); got != want {
		t.Errorf("guard_transition_total 应为 %d 条，实际 %d 条", want, got)
	}
	if got := labelValuesOf(t, m.registry, "routecache_guard_transition_total", "transition_reason"); len(got) != len(TransitionReasons) {
		t.Errorf("transition_reason 取值集合应恰为冻结 §5 的 %d 项，实际 %v", len(TransitionReasons), got)
	}
}

// TestGuardStateIsMutuallyExclusive 断言枚举 Gauge 的互斥性。
//
// 不把旧值写 0 时，一次状态切换会在看板上留下**两条同时为 1** 的时间序列，
// 于是"当前处于哪个状态"再也读不出来——这类问题在图上表现为
// "两个状态同时开着"，而它其实只是残留。
func TestGuardStateIsMutuallyExclusive(t *testing.T) {
	m := New()
	m.SetGuardState("mock-a", GuardStateTail)
	m.SetGuardState("mock-a", GuardStateAmp)

	families, err := m.registry.Gather()
	if err != nil {
		t.Fatalf("Gather 失败: %v", err)
	}
	ones := 0
	for _, f := range families {
		if f.GetName() != "routecache_guard_state" {
			continue
		}
		for _, metric := range f.GetMetric() {
			v := metric.GetGauge().GetValue()
			if v == 1 {
				ones++
			} else if v != 0 {
				t.Errorf("guard_state 只允许 0/1，实际 %v", v)
			}
		}
		if len(f.GetMetric()) != len(GuardStates) {
			t.Errorf("guard_state 应始终有 %d 条（含 0 值），实际 %d 条",
				len(GuardStates), len(f.GetMetric()))
		}
	}
	if ones != 1 {
		t.Errorf("同时只能有 1 个状态为 1，实际 %d 个（旧值没有归零）", ones)
	}
}

// TestDecodeObservationCardinalityBound 断言 decode 观测家族的基数上界。
func TestDecodeObservationCardinalityBound(t *testing.T) {
	m := New()
	backends := []string{"mock-a", "mock-b"}
	for _, b := range backends {
		for _, r := range DecodeReasons {
			m.RecordDecodeObservation(r, b)
		}
		for _, junk := range junkLabels {
			m.RecordDecodeObservation(junk, b)
		}
	}
	bound := len(DecodeReasons) * len(backends)
	if got := seriesCount(t, m.registry, "routecache_decode_observation_total"); got != bound {
		t.Errorf("decode_observation_total 应为 %d 条，实际 %d 条", bound, got)
	}
	if got := labelValuesOf(t, m.registry, "routecache_decode_observation_total", "reason"); len(got) != len(DecodeReasons) {
		t.Errorf("reason 取值集合应恰为冻结 §2.1 的 %d 项，实际 %v", len(DecodeReasons), got)
	}
}

// TestCapacityReleaseWakeupIsBounded 断言唤醒家族的基数上界（lane × coalesced）。
func TestCapacityReleaseWakeupIsBounded(t *testing.T) {
	m := New()
	for i := 0; i < 50; i++ {
		for _, lane := range ReleaseLanes {
			m.RecordCapacityReleaseWakeup(lane, i%2 == 0)
		}
		for _, junk := range junkLabels {
			m.RecordCapacityReleaseWakeup(junk, true)
		}
	}
	if got, want := seriesCount(t, m.registry, "routecache_capacity_release_wakeups_total"),
		len(ReleaseLanes)*2; got != want {
		t.Errorf("capacity_release_wakeups_total 应为 %d 条，实际 %d 条", want, got)
	}
}

// TestL3StageEnumIsFrozen 断言 L3 stage 的取值集合被钉住。
//
// 冻结 §7 给出 5 个 stage；M11 当前只能测到 `total`，其余四个
// 留给 M8 暴露分阶段读数后使用。取值集合属于契约：先冻结、后填数，
// 比事后加取值安全（事后加取值可能撞上已有的历史序列）。
func TestL3StageEnumIsFrozen(t *testing.T) {
	want := []string{"stage1", "embed", "vector", "rerank", "total"}
	if len(L3Stages) != len(want) {
		t.Fatalf("冻结 §7 有 %d 个 stage，实际 %d 个", len(want), len(L3Stages))
	}
	for i := range want {
		if L3Stages[i] != want[i] {
			t.Errorf("第 %d 个 stage 应为 %q，实际 %q", i, want[i], L3Stages[i])
		}
	}
	m := New()
	for _, s := range L3Stages {
		m.ObserveL3QueryLatency(s, 1)
	}
	if got := seriesCount(t, m.registry, "routecache_l3_query_latency_ms"); got != len(L3Stages) {
		t.Errorf("L3 延迟直方图应有 %d 条序列，实际 %d 条", len(L3Stages), got)
	}
}

// TestNormalizeTierIsClosed 断言档位归一化是封闭的。
//
// M11 直接把 `Decision.OutputClass` 传进来；它是字符串字段，
// 一次改名就会让 tier 标签悄悄多出 4 个新取值。
func TestNormalizeTierIsClosed(t *testing.T) {
	for _, tier := range Tiers {
		if got, ok := NormalizeTier(tier); !ok || got != tier {
			t.Errorf("合法档位 %q 应原样通过，实际 (%q, %v)", tier, got, ok)
		}
	}
	for _, bad := range append(append([]string{}, junkLabels...), "SHORT", "extra_long", "短") {
		if got, ok := NormalizeTier(bad); ok {
			t.Errorf("非法档位 %q 必须被拒绝（否则 tier 基数会被撑大），实际 (%q, true)", bad, got)
		}
	}
}
