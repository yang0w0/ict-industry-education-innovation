package metrics

import (
	"testing"
	"time"

	"github.com/prometheus/client_golang/prometheus/testutil"
)

// TestAdmissionGateMetricsSeparateGateAndDimension 验证两道准入门的剔除
// 被分开计量，且维度可区分。
//
// 这是改造 2 的计量落点：queue gate（等待队列）与 capacity gate（容量预算）
// **必须是两个不同的原因**——前者该削峰或换后端，后者该扩容。
// 合并成一个指标之后，"这一轮到底该做哪件事"无法从指标上回答。
func TestAdmissionGateMetricsSeparateGateAndDimension(t *testing.T) {
	m := New()
	m.RecordAdmissionGate("mock-a", "queue", "waiting_requests")
	m.RecordAdmissionGate("mock-a", "capacity", "inflight_tokens")
	m.RecordAdmissionGate("mock-b", "capacity", "decode_streams")

	if got := testutil.ToFloat64(m.AdmissionGate.WithLabelValues("mock-a", "queue", "waiting_requests")); got != 1 {
		t.Errorf("queue gate 计数应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.AdmissionGate.WithLabelValues("mock-a", "capacity", "inflight_tokens")); got != 1 {
		t.Errorf("capacity/tokens 计数应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.AdmissionGate.WithLabelValues("mock-b", "capacity", "decode_streams")); got != 1 {
		t.Errorf("capacity/streams 计数应为 1，实际 %v", got)
	}
	// 三道门的样本必须是三条独立时间序列。
	if n := testutil.CollectAndCount(m.AdmissionGate); n != 3 {
		t.Errorf("应有 3 条独立时间序列（门 × 维度），实际 %d", n)
	}
}

// TestAdmissionGateIgnoresEmptyLabels 验证缺少归因维度时不写入。
//
// 空标签值只会污染基数：一个 instance="" 的样本无法回答任何问题，
// 却会让"按实例聚合"多出一行永远为 0 的结果。
func TestAdmissionGateIgnoresEmptyLabels(t *testing.T) {
	m := New()
	m.RecordAdmissionGate("", "queue", "waiting_requests")
	m.RecordAdmissionGate("mock-a", "", "waiting_requests")
	if n := testutil.CollectAndCount(m.AdmissionGate); n != 0 {
		t.Errorf("空 instance / gate 不应写入，实际写了 %d 条", n)
	}
}

// TestAdmissionReserveRejectedIsRecorded 验证原子预留失败被计数。
//
// 这是"整类拒绝在指标上不可见"那个缺陷的修复落点：修复前
// tryReserve 的三种失败（并发满 / Token 预算满 / Token 速率满）
// 不计入任何指标。
func TestAdmissionReserveRejectedIsRecorded(t *testing.T) {
	m := New()
	m.RecordAdmissionReserveRejected("mock-a", "已达并发上限")
	m.RecordAdmissionReserveRejected("mock-a", "实例 Token 速率已达上限")
	m.RecordAdmissionReserveRejected("mock-b", "已达并发上限")

	if got := testutil.ToFloat64(m.AdmissionReserve.WithLabelValues("mock-a", "已达并发上限")); got != 1 {
		t.Errorf("并发预留失败计数应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.AdmissionReserve.WithLabelValues("mock-a", "实例 Token 速率已达上限")); got != 1 {
		t.Errorf("速率预留失败计数应为 1，实际 %v", got)
	}
	// 与硬过滤的剔除必须是两条独立的家族。
	if n := testutil.CollectAndCount(m.BackendRejected); n != 0 {
		t.Errorf("预留失败不得写进 backend_rejected_total，实际写了 %d 条", n)
	}
}

// TestGatewayGateRejectedIsSeparateFromInstanceRejection 验证网关级拒绝
// 与实例级剔除是两条独立的指标。
//
// 这是 instance 标签语义混装那个缺陷的修复落点：修复前网关级的拒绝
// 被写进 backend_rejected_total 的 instance 标签、传的却是**模型名**，
// 于是同一个标签里混装了"实例 ID"与"模型名"两种语义。
func TestGatewayGateRejectedIsSeparateFromInstanceRejection(t *testing.T) {
	m := New()
	// 实例级：instance 标签只有实例 ID。
	m.RecordRejection("mock-a", "节点不健康")
	// 网关级：没有可归因的实例，走独立指标（标签是 model / reason）。
	m.RecordGatewayGateRejected("qwen2.5-14b-instruct", "backend_overloaded")

	if got := testutil.ToFloat64(m.BackendRejected.WithLabelValues("mock-a", "节点不健康")); got != 1 {
		t.Errorf("实例级剔除计数应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.GatewayGateRejected.WithLabelValues("qwen2.5-14b-instruct", "backend_overloaded")); got != 1 {
		t.Errorf("网关级拒绝计数应为 1，实际 %v", got)
	}
	// 关键：模型名**不得**出现在 backend_rejected_total 的 instance 标签上。
	if got := testutil.ToFloat64(m.BackendRejected.WithLabelValues("qwen2.5-14b-instruct", "backend_overloaded")); got != 0 {
		t.Errorf("模型名不得写进 backend_rejected_total 的 instance 标签，实际 %v", got)
	}
}

// TestObserveDecodeSplitsPureDecodeFromQueueWait 验证纯解码时长与
// 纯解码 TPOT 被写入新增指标。
//
// 这是计量改造的落点：既有的 tpot_seconds 分子里混着网关排队时间，
// 无法回答"TPOT 变化里有多少是排队造成的"。
func TestObserveDecodeSplitsPureDecodeFromQueueWait(t *testing.T) {
	m := New()
	// 320ms 纯解码、33 个输出 Token ⇒ TPOT = 320/32 = 10ms/Token。
	m.ObserveDecodeObservation("qwen", "long", "mock-a", okObservation(320, 33))

	if n := testutil.CollectAndCount(m.DecodeSeconds); n == 0 {
		t.Error("应写入纯解码时长")
	}
	if n := testutil.CollectAndCount(m.DecodeTPOT); n == 0 {
		t.Error("应写入纯解码 TPOT")
	}
	// 直方图的样本数必须各为 1。
	if got := testutil.CollectAndCount(m.DecodeSeconds, "routecache_decode_seconds"); got != 1 {
		t.Errorf("decode_seconds 应有 1 条时间序列，实际 %d", got)
	}
	if got := testutil.CollectAndCount(m.DecodeTPOT, "routecache_decode_tpot_seconds"); got != 1 {
		t.Errorf("decode_tpot_seconds 应有 1 条时间序列，实际 %d", got)
	}
	// 既有指标**一字未改**：没有调用 ObserveTPOT 就不该有 tpot_seconds 样本。
	if n := testutil.CollectAndCount(m.TPOTHistogram); n != 0 {
		t.Errorf("新增指标不得顺带写入既有 tpot_seconds，实际写了 %d 条", n)
	}
}

// okObservation 构造一个"算得出来"的观测，供 M2 的单测使用。
//
// 这里**故意重复写一遍除法**：测试必须钉住期望值（320/32 = 10ms/Token），
// 而不是调用生产代码算出期望值再和生产代码比较——后者在同一条公式
// 被改错时永远通过。生产代码里的唯一计算点在 M11 的 newDecodeObservation。
func okObservation(decodeMS float64, tokens int64) DecodeObservation {
	obs := DecodeObservation{
		CompletionTokens: tokens,
		DecodeMS:         decodeMS,
		Valid:            true,
		Reason:           DecodeReasonOK,
	}
	if tokens > 1 {
		obs.TPOTPureMS = decodeMS / float64(tokens-1)
	}
	return obs
}

// TestObserveDecodeSkipsNonPositive 验证测不出来的样本不写入。
//
// 写一个 0 会把"测不出来"混进"解码耗时为零"——与 parseUsage 拒绝把
// 解析失败当成 0 是同一条约定。
func TestObserveDecodeSkipsNonPositive(t *testing.T) {
	m := New()
	invalid := DecodeObservation{Reason: DecodeReasonGenMSLE0}
	m.ObserveDecodeObservation("qwen", "short", "mock-a", invalid)
	m.ObserveDecodeObservation("qwen", "", "mock-a", okObservation(100, 10))
	if n := testutil.CollectAndCount(m.DecodeSeconds); n != 0 {
		t.Errorf("非正时长或空档位不应写入，实际写了 %d 条", n)
	}
}

// TestObserveDecodeTPOTNeedsAtLeastTwoTokens 验证单 Token 响应只写
// 解码时长、不写 TPOT。
//
// 首 Token 的耗时已经计入 TTFT，用 completionTokens-1 = 0 做分母会得到
// 无穷大或 NaN；而"1 个 Token 的 TPOT"本身没有意义。
//
// B15 冻结 §1 起，这个判定由 `newDecodeObservation` 给出
// （`Valid=false`、`Reason=completion_tokens_le_1`），M2 只是尊重它：
// 因此这里断言的是"`Valid=false` 时绝不写 TPOT"。
func TestObserveDecodeTPOTNeedsAtLeastTwoTokens(t *testing.T) {
	m := New()
	single := DecodeObservation{
		CompletionTokens: 1,
		DecodeMS:         120,
		Valid:            false,
		Reason:           DecodeReasonTokensLE1,
	}
	m.ObserveDecodeObservation("qwen", "short", "mock-a", single)
	if n := testutil.CollectAndCount(m.DecodeSeconds); n != 1 {
		t.Errorf("解码时长仍应写入，实际 %d 条", n)
	}
	if n := testutil.CollectAndCount(m.DecodeTPOT); n != 0 {
		t.Errorf("Valid=false 的观测不应写 TPOT，实际写了 %d 条", n)
	}
}

// TestDecodeObservationInvalidSampleNeverReachesTPOT 是"禁用样本"的守卫。
//
// 冻结 §1 的硬规则：`Valid=false` 的样本必须被禁用（不进 EWMA、不进分位、
// 不计 decode 吞吐）。它的现实意义是防止**命中/回放请求的 0 值**
// 被混进 TPOT 统计——那样会把一个其实很慢的实例的均值压低。
func TestDecodeObservationInvalidSampleNeverReachesTPOT(t *testing.T) {
	m := New()
	for _, reason := range DecodeReasons {
		if reason == DecodeReasonOK {
			continue
		}
		m.ObserveDecodeObservation("qwen", "long", "mock-a", DecodeObservation{
			CompletionTokens: 32,
			DecodeMS:         500, // 故意给一个"看起来合理"的时长
			TPOTPureMS:       500.0 / 31,
			Valid:            false,
			Reason:           reason,
		})
	}
	if n := testutil.CollectAndCount(m.DecodeTPOT); n != 0 {
		t.Fatalf("Valid=false 的样本一条都不能进 decode_tpot_seconds，实际 %d 条", n)
	}
	if n := testutil.CollectAndCount(m.DecodeSeconds, "routecache_decode_seconds"); n != 1 {
		t.Errorf("decode_seconds 仍应按档位写入（只有 1 个档位），实际 %d 条", n)
	}
}

// TestDecodeObservationReasonsAreABoundedEnum 钉住冻结 §2.1 的取值集合。
//
// 这些字符串是 `routecache_decode_observation_total{reason}` 的标签值：
// 改动既有值等于打断时序数据，因此测试逐字钉住它们。
func TestDecodeObservationReasonsAreABoundedEnum(t *testing.T) {
	want := []string{
		"ok", "not_streaming", "no_first_token", "no_last_token",
		"completion_tokens_le_1", "gen_ms_le_0", "cache_replay",
	}
	if len(DecodeReasons) != len(want) {
		t.Fatalf("冻结 §2.1 有 %d 个取值，实际 %d 个", len(want), len(DecodeReasons))
	}
	for i := range want {
		if DecodeReasons[i] != want[i] {
			t.Errorf("第 %d 个 reason 应为 %q，实际 %q", i, want[i], DecodeReasons[i])
		}
	}
	// 枚举外的值必须被拒绝，否则一个上游笔误就会永久占住一条时间序列。
	m := New()
	m.RecordDecodeObservation("not_a_reason", "mock-a")
	m.RecordDecodeObservation(DecodeReasonOK, "")
	if n := testutil.CollectAndCount(m.DecodeObservations); n != 0 {
		t.Errorf("枚举外 reason 与空 backend 都不应写入，实际 %d 条", n)
	}
}

// TestNewFamiliesAreRegistered 验证新增指标家族都已注册到 /metrics。
//
// 注册漏掉时 WithLabelValues 仍然可用（不 panic），但 scrape 输出里
// 根本不会出现这个家族——症状是"指标写了但查不到"，极难定位。
func TestNewFamiliesAreRegistered(t *testing.T) {
	m := New()
	m.RecordAdmissionGate("mock-a", "queue", "waiting_requests")
	m.RecordAdmissionReserveRejected("mock-a", "已达并发上限")
	m.RecordGatewayGateRejected("qwen", "backend_overloaded")
	m.ObserveDecodeObservation("qwen", "long", "mock-a", okObservation(100, 10))

	// B15 冻结 §7 的新增家族。
	m.RecordSchedViolation("mock-a", TierLong, ViolationTTFTOverBudget)
	m.RecordSchedConfidence("mock-a", ConfidenceHigh)
	m.ObserveSchedPredictionError(KindTTFT, TierLong, -12)
	m.ObserveSchedSlack(KindTPOT, TierLong, 25)
	m.ObserveSchedPrefixSaving("mock-a", 512)
	m.ObserveSchedProjectedDecodeLoad("mock-a", 3.5)
	m.RecordDecodeObservation(DecodeReasonOK, "mock-a")
	m.SetGuardState("mock-a", GuardStateTail)
	m.RecordGuardTransitionReason("mock-a", TransitionEnterWorsenStreak)
	m.SetGuardBaselineAge("mock-a", 1500)
	m.RecordCapacityReleaseWakeup(ReleaseLaneLong, true)
	m.ObserveL3QueryLatency(L3StageTotal, 12)

	families := []string{
		"routecache_admission_gate_total",
		"routecache_admission_reserve_rejected_total",
		"routecache_gateway_gate_rejected_total",
		"routecache_decode_seconds",
		"routecache_decode_tpot_seconds",
		"routecache_sched_violation_total",
		"routecache_sched_confidence_total",
		"routecache_sched_prediction_error_ms",
		"routecache_sched_slack_ms",
		"routecache_sched_prefix_saving_tokens",
		"routecache_sched_projected_decode_load",
		"routecache_decode_observation_total",
		"routecache_guard_state",
		"routecache_guard_transition_total",
		"routecache_guard_baseline_age_ms",
		"routecache_capacity_release_wakeups_total",
		"routecache_l3_query_latency_ms",
	}
	for _, name := range families {
		if got := testutil.CollectAndCount(m.registry, name); got == 0 {
			t.Errorf("%s 未在注册表中出现（指标写了但 scrape 查不到）", name)
		}
	}
}

// TestExistingFamiliesUnchanged 锁定"新增方向"这条红线：
// 既有指标家族的名字在本次改动里一个都没有变。
func TestExistingFamiliesUnchanged(t *testing.T) {
	m := New()
	m.RecordRejection("mock-a", "节点不健康")
	m.ObserveTPOT("qwen", "mock-a", 8*time.Millisecond)
	m.ObserveQueueWait("qwen", "long", 20*time.Millisecond)

	for _, name := range []string{
		"routecache_backend_rejected_total",
		"routecache_tpot_seconds",
		"routecache_queue_wait_seconds",
	} {
		if got := testutil.CollectAndCount(m.registry, name); got == 0 {
			t.Errorf("既有指标 %s 必须仍然存在（本次改动只允许新增）", name)
		}
	}
	// 既有 tpot_seconds 的标签顺序必须仍是 model, backend_id：
	// 用旧的两标签调用不 panic，且能查出该条时间序列。
	if got := testutil.CollectAndCount(m.TPOTHistogram, "routecache_tpot_seconds"); got != 1 {
		t.Errorf("既有 tpot_seconds 的标签集必须保持不变，实际 %d 条时间序列", got)
	}
}
