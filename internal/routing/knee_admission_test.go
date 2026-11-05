package routing

import (
	"math"
	"math/rand"
	"sync"
	"testing"
	"time"
)

// ------------------------------------------------------------------
// 第 5 步 · 分离式准入（每实例自己的 knee）
//
// 本文件全部用例都不经过 tie 抽签：`admissionCfg` 里已经把
// `TieEpsilon` 显式置 0。原因见本仓库的既有教训——分差落在 tie 阈值内
// 会走**加权随机抽签**，于是"选点必须一致"这类断言变成概率性通过。
// 断言的是"谁被剔除、各自的槽位上限是多少"，与抽签无关。
// ------------------------------------------------------------------

// 冻结字面量：断言的**期望值不得取自被测实现**。
//
// 这几条常量原来是直接引用被测包的 `DefaultKneeDefaultStreams` /
// `MinKneeStreamFloor` 做比较——那是一条**恒真断言**：把被测常量改成
// 别的值，断言两侧一起变，测试永远通过（实测：`DefaultKneeDefaultStreams`
// 4→8 与 4→2 两个变异在旧写法下**全绿逃逸**，而 4→1 之所以被抓到，
// 只是因为 knee 归一化里还有一条地板收敛把结果夹回了 2）。
//
// 因此把期望值写成本文件自己的字面量：
//
//	wantKneeDefaultStreams = 4  `DefaultKneeDefaultStreams` 的冻结值
//	wantKneeStreamFloor    = 2  `MinKneeStreamFloor` 的冻结值（根治 0→1 的硬地板）
const (
	wantKneeDefaultStreams = int64(4)
	wantKneeStreamFloor    = int64(2)
)

// fakeKneeSource 是可控的"纯 TPOT 随负载曲线"拐点源。
//
// 它同时统计被调用的次数：验收要求"关闭时一次都不读"，
// 只看结果无法区分"读了但没用"与"根本没读"。
type fakeKneeSource struct {
	mu      sync.Mutex
	knees   map[string]int64
	samples map[string]int64
	calls   int64
}

func newFakeKneeSource() *fakeKneeSource {
	return &fakeKneeSource{knees: map[string]int64{}, samples: map[string]int64{}}
}

func (f *fakeKneeSource) set(instance string, knee, samples int64) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.knees[instance] = knee
	f.samples[instance] = samples
}

func (f *fakeKneeSource) KneeConcurrency(_, instanceID string) (int64, int64, bool) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.calls++
	knee, ok := f.knees[instanceID]
	if !ok {
		return 0, 0, false
	}
	return knee, f.samples[instanceID], true
}

func (f *fakeKneeSource) callCount() int64 {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.calls
}

// kneeCfg 返回一份"准入开 + knee 开"的配置，实例上限刻意设成 12——
// 它**不等于**任何实例的 knee，用来证明"不是把所有实例压到同一个常数"。
func kneeCfg(mutate func(*Config)) Config {
	sc := admissionCfg(AdmissionBudget{MaxDecodeStreams: 12}, func(c *Config) {
		c.Admission.Knee.Enabled = true
	})
	sc.TieEpsilon = 0
	if mutate != nil {
		mutate(&sc)
	}
	return sc
}

// TestKneePerInstanceNotGlobalCap 是第 5 步的核心断言（验收 ①）：
// 两个拐点不同的实例各自被压到**各自**的 knee，而不是一个全局常数。
//
// 反例构造：把全局 `max_decode_streams` 设成 12。若实现是"统一压到 6"
// 或"统一用配置值"，两个实例的上限会相等；只有"每实例独立维护 knee"
// 才会得到 3 与 9 这一对不同的值。
func TestKneePerInstanceNotGlobalCap(t *testing.T) {
	reg := buildRegistry(t, 32768, "mock-a", "mock-b")
	seedTTFTAndTPOT(reg, "mock-a", 100, 8)
	seedTTFTAndTPOT(reg, "mock-b", 400, 14)

	src := newFakeKneeSource()
	src.set("mock-a", 3, 50) // 快节点：拐点低
	src.set("mock-b", 9, 50) // 慢节点：拐点高（base 更大）

	s := newSchedulerFromConfig(t, kneeCfg(nil), reg, 100)
	s.SetKneeSource(src)

	limits := s.KneeStreamLimits()
	if limits["mock-a"] != 3 {
		t.Fatalf("mock-a 应被压到它自己的 knee=3，实际 %d", limits["mock-a"])
	}
	if limits["mock-b"] != 9 {
		t.Fatalf("mock-b 应被压到它自己的 knee=9，实际 %d", limits["mock-b"])
	}
	if limits["mock-a"] == limits["mock-b"] {
		t.Fatalf("两个实例的拐点不同，槽位上限不得相同：%v", limits)
	}
	for id, got := range limits {
		if got == 6 {
			t.Fatalf("实例 %s 的上限被压成全局常数 6，违反了「不得把所有实例静态压到 6」", id)
		}
	}
	// 生效预算（准入真正用的那一份）必须与 KneeStreamLimits 同口径。
	if b, ok := s.EffectiveAdmissionBudgetFor("mock-a"); !ok || b.MaxDecodeStreams != 3 {
		t.Fatalf("mock-a 生效槽位应为 3，实际 %d（active=%v）", b.MaxDecodeStreams, ok)
	}
	if b, ok := s.EffectiveAdmissionBudgetFor("mock-b"); !ok || b.MaxDecodeStreams != 9 {
		t.Fatalf("mock-b 生效槽位应为 9，实际 %d（active=%v）", b.MaxDecodeStreams, ok)
	}
}

// TestKneeBlocksFastNodeAtItsOwnKnee 把上一个用例的结果变成**行为**断言：
// 快节点在它自己的 knee 处被挡下，而同负载下慢节点仍然可用。
func TestKneeBlocksFastNodeAtItsOwnKnee(t *testing.T) {
	build := func(kneeOn bool) (*Scheduler, *Decision) {
		reg := buildRegistry(t, 32768, "mock-a", "mock-b")
		// mock-a 明显更便宜（TTFT 100 vs 400）⇒ 没有 knee 时它必然是首选。
		seedTTFTAndTPOT(reg, "mock-a", 100, 8)
		seedTTFTAndTPOT(reg, "mock-b", 400, 14)
		// 两个实例都到 3 条解码流：这在 mock-a 的 knee=3 上，在 mock-b 的 knee=9 之下。
		setActiveDecode(t, reg, "mock-a", 3)
		setActiveDecode(t, reg, "mock-b", 3)

		sc := kneeCfg(nil)
		if !kneeOn {
			sc.Admission.Knee.Enabled = false
		}
		s := newSchedulerFromConfig(t, sc, reg, 100)
		if kneeOn {
			src := newFakeKneeSource()
			src.set("mock-a", 3, 50)
			src.set("mock-b", 9, 50)
			s.SetKneeSource(src)
		}
		_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
		if err != nil {
			t.Fatalf("选点失败: %v", err)
		}
		if lease != nil {
			lease.Cancel()
		}
		return s, dec
	}

	// 关闭 knee：mock-a 不被剔除，并且它就是首选——证明下面的剔除确实是 knee 造成的。
	_, decOff := build(false)
	foundA := false
	for _, r := range decOff.Rejected {
		if r.InstanceID == "mock-a" {
			foundA = true
		}
	}
	if foundA {
		t.Fatalf("knee 关闭时 mock-a 不得被剔除，实际 %+v", decOff.Rejected)
	}
	if decOff.Chosen != "mock-a" {
		t.Fatalf("knee 关闭时首选应是更便宜的 mock-a，实际 %s", decOff.Chosen)
	}

	// 打开 knee：mock-a 在**它自己的** knee 上被解码流预算挡下，改选 mock-b。
	_, decOn := build(true)
	if decOn.Chosen != "mock-b" {
		t.Fatalf("knee 打开时 mock-a 已达自己的拐点，应改选 mock-b，实际 %s", decOn.Chosen)
	}
	var hit *Rejected
	for i := range decOn.Rejected {
		if decOn.Rejected[i].InstanceID == "mock-a" {
			hit = &decOn.Rejected[i]
		}
	}
	if hit == nil {
		t.Fatalf("mock-a 应被剔除，实际 %+v", decOn.Rejected)
	}
	if hit.Reason != ReasonCapacityGate || hit.Dimension != DimensionDecodeStreams {
		t.Fatalf("mock-a 应因解码槽位被剔除（%s/%s），实际 %s/%s",
			ReasonCapacityGate, DimensionDecodeStreams, hit.Reason, hit.Dimension)
	}
	if got := AdmissionRejectReasonOf(*hit); got != AdmissionRejectDecodeSlots {
		t.Fatalf("准入拒绝原因应为 %s，实际 %s", AdmissionRejectDecodeSlots, got)
	}
}

// TestKneeSamplesInsufficientFallsBackToConfigFloor 是验收 ②：
// 样本不足时回退**配置下界**，且不小于 2（绝不停在 1）。
func TestKneeSamplesInsufficientFallsBackToConfigFloor(t *testing.T) {
	reg := buildRegistry(t, 32768, "mock-a")
	seedTTFTAndTPOT(reg, "mock-a", 100, 8)

	src := newFakeKneeSource()
	// 样本数 1 < MinSamples(5)：拐点值即使报成 8 也不得被采用——
	// 样本不足时的正确动作是"用配置下界"，不是"用一个猜出来的拐点"，
	// 更不是"压到 0 或 1"。
	src.set("mock-a", 8, 1)

	s := newSchedulerFromConfig(t, kneeCfg(nil), reg, 100)
	s.SetKneeSource(src)

	snap := s.KneeSnapshot()
	got, ok := snap["mock-a"]
	if !ok {
		t.Fatalf("mock-a 应出现在 knee 读数里，实际 %+v", snap)
	}
	if got.Source != KneeSourceConfig {
		t.Fatalf("样本不足时必须回退配置下界（source=%s），实际 %s", KneeSourceConfig, got.Source)
	}
	if got.Knee != wantKneeDefaultStreams {
		t.Fatalf("回退值应是配置下界 %d，实际 %d", wantKneeDefaultStreams, got.Knee)
	}
	// 等式断言（原来是 `< MinKneeStreamFloor` 这种**不等式弱形态**）：
	// 不等式在"地板被改小"或"常量被改小"时依然成立，抓不到
	// `DefaultKneeDefaultStreams` 4→2（下调到地板）这一类变异。
	// 期望值来自本文件声明的冻结字面量，**不引用被测常量**。
	if got.EffectiveStreams != wantKneeDefaultStreams {
		t.Fatalf("生效槽位必须恰好等于配置下界 %d，实际 %d",
			wantKneeDefaultStreams, got.EffectiveStreams)
	}
	if got.EffectiveStreams == 1 {
		t.Fatal("样本不足时不得停在 1 个槽位（历史缺陷：slots 长期=1、成功率崩掉）")
	}
	// 配置把下界写成 1：必须被收敛到地板，而不是照单全收。
	narrow := kneeCfg(func(c *Config) {
		c.Admission.Knee.DefaultStreams = 1
		c.Admission.Knee.MinStreams = 1
	})
	sc := normalizeAdmissionConfig(narrow.Admission)
	// 去冗余：原来这里引用的是被测常量 `MinKneeStreamFloor`，改成
	// **本文件声明的冻结字面量**（地板仍是 2）。引用被测常量时，把常量
	// 改成 1 会让断言两侧一起变、测试永远通过——那是一条恒真断言。
	if sc.Knee.DefaultStreams != wantKneeStreamFloor || sc.Knee.MinStreams != wantKneeStreamFloor {
		t.Fatalf("低于地板的配置下界必须被收敛到 %d，实际 default=%d min=%d",
			wantKneeStreamFloor, sc.Knee.DefaultStreams, sc.Knee.MinStreams)
	}
}

// TestKneeNoSourceStillUsesConfigFloor 覆盖冷启动：网关刚起来，信号层
// 一个样本都没有（连 KneeSource 都没注入），此时用配置下界，且 >= 2。
func TestKneeNoSourceStillUsesConfigFloor(t *testing.T) {
	reg := buildRegistry(t, 32768, "mock-a")
	seedTTFTAndTPOT(reg, "mock-a", 100, 8)

	s := newSchedulerFromConfig(t, kneeCfg(nil), reg, 100)
	if s.kneeSourceSnapshot() != nil {
		t.Fatal("本用例不应有 knee 源")
	}
	limits := s.KneeStreamLimits()
	if limits["mock-a"] != wantKneeDefaultStreams {
		t.Fatalf("无信号时应使用配置下界 %d，实际 %d", wantKneeDefaultStreams, limits["mock-a"])
	}
	// 原来这里是 `< MinKneeStreamFloor` 的不等式弱形态。它抓着的是"地板常量的
	// 值"，那就直接把地板常量的值**钉死**——用本文件声明的字面量，而不是
	// 拿被测常量跟它自己比。
	if MinKneeStreamFloor != wantKneeStreamFloor {
		t.Fatalf("MinKneeStreamFloor 必须是 %d（根治 0→min_slots→1 的硬地板），实际 %d",
			wantKneeStreamFloor, MinKneeStreamFloor)
	}
}

// TestKneeInitialSlotsNearKneeNotMinSlots 锁定"严禁 0 → min_slots → 1"。
//
// 同一个输入分别走两条路径：
//
//	controlObserve（kneeHint=0）      → slots = min_slots = 1（**历史缺陷形态**）
//	controlObserveWithKnee（knee=5）  → slots = 5（校准后的 knee 附近）
//
// 前半段是**反证**：它证明这条断言不是恒真的——旧路径确实会停在 1。
func TestKneeInitialSlotsNearKneeNotMinSlots(t *testing.T) {
	reg := buildRegistry(t, 32768, "mock-a")
	seedTTFTAndTPOT(reg, "mock-a", 100, 8)
	reg.Get("mock-a").OnRequestEnd(1.0, 100, false)
	// 尾延迟样本：让控制器能读到信号（读数本身不参与本断言）。
	for i := 0; i < 8; i++ {
		reg.Get("mock-a").OnRequestDecode(1.0, 8, 64)
	}

	sc := kneeCfg(func(c *Config) {
		c.Adaptive.Enabled = true
		c.Adaptive.MinSlots = 1
		c.Adaptive.MaxSlots = 64
		c.Adaptive.InitialSlots = 0 // "0 = 取 min_slots"这条老语义
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	v := liveView(reg)
	now := time.Now()

	// 反证：不给 knee 提示就是旧行为（1 个槽位）。
	legacy := s.controlObserve(v, s.cfgSnapshotForTest(), now, false, 0)
	if legacy.Slots != 1 {
		t.Fatalf("反证前提不成立：旧路径应把首次槽位定为 min_slots=1，实际 %d", legacy.Slots)
	}

	// knee 生效：地板抬到 >= 2，初值取 knee 附近。
	s2 := newSchedulerFromConfig(t, sc, reg, 100)
	knee := int64(5)
	withKnee := s2.controlObserveWithKnee(v, s2.cfgSnapshotForTest(), now, false, 0, knee)
	if withKnee.Slots == 1 {
		t.Fatal("knee 生效时不得停在 1 个槽位（历史缺陷形态）")
	}
	// 原来这里是 `< MinKneeStreamFloor` 的不等式弱形态（把地板常量改小即恒真）。
	// 这里改成"地板常量的值必须被钉死"，语义断言由下面已有的
	// `withKnee.Slots != knee` 等式承担。
	if MinKneeStreamFloor != wantKneeStreamFloor {
		t.Fatalf("MinKneeStreamFloor 必须是 %d（根治 0→min_slots→1 的硬地板），实际 %d",
			wantKneeStreamFloor, MinKneeStreamFloor)
	}
	if withKnee.Slots != knee {
		t.Fatalf("initial_slots 必须取校准后的 knee 附近（%d），实际 %d", knee, withKnee.Slots)
	}
	if got := withKnee.effectiveStreamBudget(0); got != knee {
		t.Fatalf("生效槽位应为 %d，实际 %d", knee, got)
	}
}

// TestKneeBudgetKeepsShortLongSeparation 锁定短长分离：long/xlong 用满
// knee 槽位，short/medium 先让出为长请求保留的槽位；xlong 不得无限占用。
func TestKneeBudgetKeepsShortLongSeparation(t *testing.T) {
	reg := buildRegistry(t, 32768, "mock-a")
	seedTTFTAndTPOT(reg, "mock-a", 100, 8)

	src := newFakeKneeSource()
	src.set("mock-a", 6, 50)
	sc := kneeCfg(func(c *Config) { c.Admission.Default.ReservedDecodeStreamsLong = 2 })
	s := newSchedulerFromConfig(t, sc, reg, 100)
	s.SetKneeSource(src)

	b, ok := s.EffectiveAdmissionBudgetFor("mock-a")
	if !ok {
		t.Fatal("knee 生效时准入应当是 active 的")
	}
	if b.MaxDecodeStreams != 6 {
		t.Fatalf("生效槽位应为 knee=6，实际 %d", b.MaxDecodeStreams)
	}
	if got := effectiveDecodeStreamLimit(b, OutputClassXLong); got != 6 {
		t.Fatalf("xlong 档应能用满 6 条，实际 %d", got)
	}
	if got := effectiveDecodeStreamLimit(b, OutputClassLong); got != 6 {
		t.Fatalf("long 档应能用满 6 条，实际 %d", got)
	}
	if got := effectiveDecodeStreamLimit(b, OutputClassShort); got != 4 {
		t.Fatalf("short 档应让出 2 条（4），实际 %d", got)
	}
	if got := effectiveDecodeStreamLimit(b, OutputClassMedium); got != 4 {
		t.Fatalf("medium 档应让出 2 条（4），实际 %d", got)
	}
	// xlong 的上限必须**有限**：它不得无限占用所有解码槽位。
	if effectiveDecodeStreamLimit(b, OutputClassXLong) > b.MaxDecodeStreams {
		t.Fatal("xlong 不得越过该实例的解码流预算")
	}
	// 三项预算分离：请求数与 Token 工作量各自有独立上限。
	if b.MaxInflightRequests != 6*DefaultKneeRequestFactor {
		t.Fatalf("请求数预算应为 knee × %d = %d，实际 %d",
			DefaultKneeRequestFactor, 6*DefaultKneeRequestFactor, b.MaxInflightRequests)
	}
	if b.MaxInflightTokens != 6*DefaultKneeTokensPerStream {
		t.Fatalf("Token 工作量预算应为 knee × %d = %d，实际 %d",
			DefaultKneeTokensPerStream, 6*DefaultKneeTokensPerStream, b.MaxInflightTokens)
	}
}

// TestAdmissionRejectReasonsStaySeparate 是验收 ⑤：
// **请求数预算**与 **Token 预算**的拒绝原因必须可区分，不得合并成一个 reason。
func TestAdmissionRejectReasonsStaySeparate(t *testing.T) {
	reqReason := Rejected{
		InstanceID: "e1", Reason: ReasonConcurrency,
		Gate: GateCapacity, Dimension: DimensionInflightRequests,
	}
	tokReason := Rejected{
		InstanceID: "e1", Reason: ReasonCapacityGate,
		Gate: GateCapacity, Dimension: DimensionInflightTokens,
	}
	if reqReason.Reason == tokReason.Reason {
		t.Fatal("请求数预算与 Token 预算必须是两个不同的 FilterReason")
	}
	if got := AdmissionRejectReasonOf(reqReason); got != AdmissionRejectRequestBudget {
		t.Fatalf("请求数预算应映射为 %s，实际 %s", AdmissionRejectRequestBudget, got)
	}
	if got := AdmissionRejectReasonOf(tokReason); got != AdmissionRejectTokenBudget {
		t.Fatalf("Token 预算应映射为 %s，实际 %s", AdmissionRejectTokenBudget, got)
	}
	if AdmissionRejectReasonOf(reqReason) == AdmissionRejectReasonOf(tokReason) {
		t.Fatal("两条预算不得映射到同一个准入拒绝原因")
	}
	// 另两维同样各自独立。
	if got := AdmissionRejectReasonOf(Rejected{
		Reason: ReasonCapacityGate, Dimension: DimensionDecodeStreams,
	}); got != AdmissionRejectDecodeSlots {
		t.Fatalf("解码槽位应映射为 %s，实际 %s", AdmissionRejectDecodeSlots, got)
	}
	if got := AdmissionRejectReasonOf(Rejected{Reason: ReasonTokenRate}); got != AdmissionRejectTokenRate {
		t.Fatalf("Token 速率应映射为 %s，实际 %s", AdmissionRejectTokenRate, got)
	}
	if got := AdmissionRejectReasonOf(Rejected{Reason: ReasonNotHealthy}); got != AdmissionRejectNone {
		t.Fatalf("非准入原因不得被归入准入拒绝原因，实际 %s", got)
	}

	// 端到端：真的把两条预算分别打满，看决策给出的原因是否不同。
	run := func(t *testing.T, budget AdmissionBudget) *Decision {
		t.Helper()
		reg := buildRegistry(t, 32768, "mock-a")
		seedTTFTAndTPOT(reg, "mock-a", 100, 8)
		reg.Get("mock-a").OnRequestStart()
		reg.Get("mock-a").BeginWork(1 << 20)
		s := newSchedulerFromConfig(t, admissionCfg(budget, nil), reg, 100)
		_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
		if err == nil {
			if lease != nil {
				lease.Cancel()
			}
			t.Fatal("预算已满时不应派发成功")
		}
		return dec
	}
	decReq := run(t, AdmissionBudget{MaxInflightRequests: 1})
	decTok := run(t, AdmissionBudget{MaxInflightTokens: 1})
	if got := decReq.AdmissionRejectReason(); got != AdmissionRejectRequestBudget {
		t.Fatalf("请求数预算满时应报 %s，实际 %s（%+v）",
			AdmissionRejectRequestBudget, got, decReq.Rejected)
	}
	if got := decTok.AdmissionRejectReason(); got != AdmissionRejectTokenBudget {
		t.Fatalf("Token 预算满时应报 %s，实际 %s（%+v）",
			AdmissionRejectTokenBudget, got, decTok.Rejected)
	}
}

// TestKneeFloorSurvivesConfiguredOneStream 是上级（确认 3）要求的**专门断言**：
// **即使把 `max_decode_streams` 配成 1，地板仍然是 2**。
//
// 三个来源都必须被同一条地板兜住：
//
//	① 配置把 max_decode_streams 配成 1，而拐点很高（9）——配置不得把生效值压到地板之下
//	② 信号层报出的拐点本身就是 1（估计坏了）——估计值不得把生效值压到地板之下
//	③ 配置把 default_streams / min_streams 也配成 1 —— normalize 收敛回地板
//
// **反证**：把 knee 关掉（同时不注入信号源）后，同一个配置的生效值就是
// 配置原值 1——证明这条断言不是恒真的，地板确实来自 knee 那一段。
func TestKneeFloorSurvivesConfiguredOneStream(t *testing.T) {
	// 先把**常数本身**钉死。断言里刻意用字面量 2 而不是引用
	// `MinKneeStreamFloor`：数量级引用常量时，把常量改成 1 会让整条
	// 断言一起"跟着变"，测试永远通过——那是一条恒真断言。
	// 上级（确认 3）要求的就是"地板仍是 **2**"，因此这里写死 2。
	const wantFloor = int64(2)
	if MinKneeStreamFloor != wantFloor {
		t.Fatalf("MinKneeStreamFloor 必须是 %d（根治 0→min_slots→1 的硬地板），实际 %d",
			wantFloor, MinKneeStreamFloor)
	}

	sc := admissionCfg(AdmissionBudget{MaxDecodeStreams: 1}, func(c *Config) {
		c.Admission.Knee.Enabled = true
		c.Admission.Knee.DefaultStreams = 1 // 也会被收敛回地板
		c.Admission.Knee.MinStreams = 1
	})
	// normalize 层先收敛一次。
	norm := normalizeAdmissionConfig(sc.Admission)
	if norm.Knee.DefaultStreams != wantFloor || norm.Knee.MinStreams != wantFloor {
		t.Fatalf("低于地板的配置必须被收敛到 %d：default=%d min=%d",
			wantFloor, norm.Knee.DefaultStreams, norm.Knee.MinStreams)
	}

	build := func(kneeOn bool, kneeValue int64) *Scheduler {
		reg := buildRegistry(t, 32768, "mock-a")
		seedTTFTAndTPOT(reg, "mock-a", 100, 8)
		s := newSchedulerFromConfig(t, sc, reg, 100)
		if kneeOn {
			src := newFakeKneeSource()
			src.set("mock-a", kneeValue, 50)
			s.SetKneeSource(src)
		}
		return s
	}

	// ① 配置 1 + 拐点 9 ⇒ 生效 2（配置不得压到地板之下）
	s1 := build(true, 9)
	if got := s1.KneeStreamLimits()["mock-a"]; got != wantFloor {
		t.Fatalf("配置 max_decode_streams=1 时生效槽位仍必须是地板 %d，实际 %d", wantFloor, got)
	}
	b1, ok := s1.EffectiveAdmissionBudgetFor("mock-a")
	if !ok || b1.MaxDecodeStreams != wantFloor {
		t.Fatalf("生效预算里的槽位必须是 %d，实际 %d（active=%v）", wantFloor, b1.MaxDecodeStreams, ok)
	}
	// 地板之上，档位分离仍然成立：long/xlong 用满地板，short/medium 至少 1 条。
	if got := effectiveDecodeStreamLimit(b1, OutputClassXLong); got != wantFloor {
		t.Fatalf("xlong 生效槽位应为 %d，实际 %d", wantFloor, got)
	}
	if got := effectiveDecodeStreamLimit(b1, OutputClassShort); got < 1 {
		t.Fatalf("短档生效槽位必须 >= 1（保留数已被夹在上限−1 之内），实际 %d", got)
	}

	// ② 信号层报 1 ⇒ 同样被抬到地板
	s2 := build(true, 1)
	if got := s2.KneeStreamLimits()["mock-a"]; got != wantFloor {
		t.Fatalf("拐点估计为 1 时生效槽位仍必须是地板 %d，实际 %d", wantFloor, got)
	}

	// ③ 反证：关掉 knee（**连显式开关一起关**，且不注入信号源）⇒ 生效值就是
	// 配置原值 1（旧行为），证明地板确实来自 knee 那一段、而不是恒真的。
	reg3 := buildRegistry(t, 32768, "mock-a")
	seedTTFTAndTPOT(reg3, "mock-a", 100, 8)
	scOff := admissionCfg(AdmissionBudget{MaxDecodeStreams: 1}, nil)
	scOff.Admission.Knee.Enabled = false
	s3 := newSchedulerFromConfig(t, scOff, reg3, 100)
	if s3.kneeEnabled(s3.cfgSnapshotForTest()) {
		t.Fatal("反证构造有误：knee 应当是关闭的")
	}
	if b, _ := s3.EffectiveAdmissionBudgetFor("mock-a"); b.MaxDecodeStreams != 1 {
		t.Fatalf("knee 关闭时生效值应等于配置原值 1，实际 %d", b.MaxDecodeStreams)
	}
}

// TestKneeOffKeepsPickBitIdentical 是验收 ⑥（第 5 步侧）：
// 关闭新路径时与改前**逐位一致**，且 knee 源一次都不被读。
func TestKneeOffKeepsPickBitIdentical(t *testing.T) {
	build := func(withKneeCfg bool) (string, float64, []ScoreBreakdown, *fakeKneeSource) {
		reg := buildRegistry(t, 32768, "e1", "e2")
		seedTTFTAndTPOT(reg, "e1", 100, 10)
		seedTTFTAndTPOT(reg, "e2", 400, 10)

		sc := DefaultConfig()
		sc.MaxConcurrencyPerInstance = 100
		src := newFakeKneeSource()
		if withKneeCfg {
			// 塞进"一旦被读到就必然改变结果"的 knee 参数：
			// 拐点 1（远低于任何合理值）+ 下界 1 + 样本门槛 0。
			src.set("e1", 1, 999)
			src.set("e2", 1, 999)
			sc.Admission.Enabled = false
			sc.Admission.Default = AdmissionBudget{MaxDecodeStreams: 1}
			sc.Admission.Knee = KneeConfig{
				Enabled: true, DefaultStreams: 1, MinStreams: 1, MinSamples: 0,
				RequestFactor: 1, TokensPerStream: 1,
			}
		}
		s := newSchedulerFromConfig(t, sc, reg, 100)
		// 两个实例的 TTFT 是 100/400，分差落在 tie 阈值内 ⇒ 会走加权随机。
		// 固定随机源（本仓库既有教训：不固定时断言的是两次独立抽签相同）。
		s.rnd = rand.New(rand.NewSource(1))
		s.SetKneeSource(src)

		_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
		if err != nil {
			t.Fatalf("选点失败: %v", err)
		}
		if lease != nil {
			lease.Cancel()
		}
		if withKneeCfg && s.kneeEnabled(s.cfgSnapshotForTest()) {
			t.Fatal("测试构造有误：准入总开关关闭时 knee 不得生效")
		}
		return dec.Chosen, dec.Cost, dec.Candidates, src
	}

	plainChosen, plainCost, plainCands, plainSrc := build(false)
	loudChosen, loudCost, loudCands, loudSrc := build(true)

	if plainChosen != loudChosen {
		t.Fatalf("knee 关闭时选点不得改变：前 %s，后 %s", plainChosen, loudChosen)
	}
	if math.Float64bits(plainCost) != math.Float64bits(loudCost) {
		t.Fatalf("knee 关闭时成本分必须逐位一致：前 %v，后 %v", plainCost, loudCost)
	}
	if len(plainCands) != len(loudCands) {
		t.Fatalf("knee 关闭时候选数应一致：前 %d，后 %d", len(plainCands), len(loudCands))
	}
	for i := range plainCands {
		if math.Float64bits(plainCands[i].Cost) != math.Float64bits(loudCands[i].Cost) {
			t.Errorf("候选 %s 的成本分必须逐位一致：前 %v，后 %v",
				plainCands[i].InstanceID, plainCands[i].Cost, loudCands[i].Cost)
		}
	}
	// "一次都不读"：关闭态下 knee 源不得被调用。
	if got := loudSrc.callCount(); got != 0 {
		t.Fatalf("knee 关闭时不得读信号源，实际被调用 %d 次", got)
	}
	// 反向对照：打开时它必须真的被读到（否则上一条断言恒真、毫无意义）。
	reg := buildRegistry(t, 32768, "e1")
	sc := kneeCfg(nil)
	sOn := newSchedulerFromConfig(t, sc, reg, 100)
	sOn.SetKneeSource(plainSrc)
	_ = sOn.KneeStreamLimits()
	if plainSrc.callCount() == 0 {
		t.Fatal("knee 打开时必须读信号源（否则上一条断言是恒真的空断言）")
	}
}
