package routing

import (
	"math"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ------------------------------------------------------------------
// M6：单位正确的瞬时 TPOT（毫秒/输出 Token）
// ------------------------------------------------------------------
//
// 这一组用例的共同前提：**块口径**的瞬时 TPOT 由 `WorkTicket.Advance`
// 的真实路径产生（每 6ms 推进一个块），因此它的量级由 sleep 决定；
// **Token 口径**的值是同一次观测按"本次实际生成了几个块 / 几个 Token"
// 折算出来的。两者刻意不同，断言才有区分力。

// driveBlockTPOT 用真实路径造出块口径的瞬时 TPOT。
//
// 返回该实例（已在 reg 里）与当前的块口径读数。
func driveBlockTPOT(reg *registry.Registry, id string, blocks int, sleep time.Duration) float64 {
	inst := reg.Get(id)
	tk := inst.BeginWork(1024)
	tk.StartDecode()
	for i := 0; i < blocks; i++ {
		time.Sleep(sleep)
		tk.Advance(int64(i + 1))
	}
	return reg.Get(id).Snapshot().Signals.InstantTPOTMS
}

// TestInstantTPOTTokenUnitPrefersUsageDerivedValue 是 M6 修正的核心断言。
//
// 构造：块口径瞬时 TPOT 已经存在，然后按"本次真实用了 4 个块生成 2 个
// Token"（块/Token = 4）走一次单位修正 ——
//
//	期望的 Token 口径 = 块口径 × 4
//
// 之所以必须验这个数而不是"有没有写"，是因为被修的缺陷正是**量纲**：
// 只验存在性的话，一个把块口径原样抄过去的实现也能通过，
// 而那恰恰是修好之前的（错的）行为。
func TestInstantTPOTTokenUnitPrefersUsageDerivedValue(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	blockTPOT := driveBlockTPOT(reg, "e1", 4, 6*time.Millisecond)
	if blockTPOT <= 0 {
		t.Fatalf("前置条件不成立：块口径瞬时 TPOT 应已产生，实际 %v", blockTPOT)
	}

	inst := reg.Get("e1")
	// 流末 usage：4 个块 → 2 个输出 Token ⇒ 块/Token = 4/(2−1) = 4。
	inst.OnRequestDecodeUnit(1.0, 8, 2, 4, 0)

	sig := inst.Snapshot().Signals
	if sig.InstantTPOTTokenSamples != 1 {
		t.Fatalf("应写入 1 个单位正确的样本，实际 %d", sig.InstantTPOTTokenSamples)
	}
	want := blockTPOT * 4
	if math.Abs(sig.InstantTPOTTokenMS-want) > 1e-9 {
		t.Fatalf("Token 口径应为 %.6f（= %.6f × 4），实际 %.6f",
			want, blockTPOT, sig.InstantTPOTTokenMS)
	}
	if sig.InstantTPOTTokenDerived {
		t.Fatal("有流末 usage 时必须标记为**实测**（Derived=false），不是折算值")
	}
	if sig.InstantTPOTTokenAt.IsZero() {
		t.Fatal("时间戳必须被写入（新鲜度判断依赖它）")
	}
	// **既有块口径信号一字未改**：这是跨二进制可比性的保证。
	if sig.InstantTPOTMS != blockTPOT {
		t.Fatalf("既有块口径信号不得被改动：%.6f → %.6f", blockTPOT, sig.InstantTPOTMS)
	}
}

// TestInstantTPOTTokenUnitFallsBackAndMarksDerived 锁定兜底折算的**标记**。
//
// 拿不到 usage 时按配置系数折算，且必须把 InstantTPOTTokenDerived 置真：
// 报告里"这个数是实测的还是估的"必须能区分，否则就是拿推断当确证。
func TestInstantTPOTTokenUnitFallsBackAndMarksDerived(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	blockTPOT := driveBlockTPOT(reg, "e1", 3, 6*time.Millisecond)
	inst := reg.Get("e1")

	// completionTokens = 0（后端不回 usage），兜底系数 2 块/Token。
	inst.OnRequestDecodeUnit(1.0, 0, 0, 0, 2)

	sig := inst.Snapshot().Signals
	if sig.InstantTPOTTokenSamples != 1 {
		t.Fatalf("兜底折算也应写入样本，实际 %d", sig.InstantTPOTTokenSamples)
	}
	// 1 个块 = 2 个 Token ⇒ 块/Token = 0.5 ⇒ 毫秒/Token = 毫秒/块 × 0.5。
	want := blockTPOT * 0.5
	if math.Abs(sig.InstantTPOTTokenMS-want) > 1e-9 {
		t.Fatalf("兜底折算值应为 %.6f，实际 %.6f", want, sig.InstantTPOTTokenMS)
	}
	if !sig.InstantTPOTTokenDerived {
		t.Fatal("兜底折算必须被标记为折算值（Derived=true）")
	}
}

// TestInstantTPOTTokenUnitAbsentWhenNothingToConvert 锁定"不写未知值"。
//
// 既没有 usage、也没有兜底系数（配置为 0）时**不写新信号**：
// 写一个 0 会被读成"每 Token 零耗时"= 无限快，方向危险；
// 而既有块口径信号必须原样保留（回退路径因此不会比以前更差）。
func TestInstantTPOTTokenUnitAbsentWhenNothingToConvert(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	blockTPOT := driveBlockTPOT(reg, "e1", 3, 6*time.Millisecond)
	inst := reg.Get("e1")

	inst.OnRequestDecodeUnit(1.0, 0, 0, 0, 0)

	sig := inst.Snapshot().Signals
	if sig.InstantTPOTTokenSamples != 0 || sig.InstantTPOTTokenMS != 0 {
		t.Fatalf("无可折算来源时不得写新信号，实际 samples=%d value=%v",
			sig.InstantTPOTTokenSamples, sig.InstantTPOTTokenMS)
	}
	if sig.InstantTPOTMS != blockTPOT {
		t.Fatalf("既有块口径信号必须原样保留：%.6f → %.6f", blockTPOT, sig.InstantTPOTMS)
	}
}

// TestPickInstantTPOTPrefersTokenUnit 锁定 M7 侧的读取顺序。
//
// 新信号可用时**必须**被优先选中（否则 M6 修了也等于没修）。
// 两个口径的值刻意不同，因此"取到了 Token 口径"这件事是可分辨的。
func TestPickInstantTPOTPrefersTokenUnit(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	inst := reg.Get("e1")
	blockTPOT := driveBlockTPOT(reg, "e1", 4, 6*time.Millisecond)
	inst.OnRequestDecodeUnit(1.0, 8, 2, 4, 0)

	sig := inst.Snapshot().Signals
	tokenTPOT := sig.InstantTPOTTokenMS
	if blockTPOT <= 0 || tokenTPOT <= 0 || math.Abs(tokenTPOT-blockTPOT) < 1e-6 {
		t.Fatalf("前置条件不成立：block=%.3f token=%.3f（用例失去区分力）", blockTPOT, tokenTPOT)
	}

	s := newTestScheduler(t, reg, 100)
	got, ok, src := s.pickInstantTPOT(inst.Snapshot(), registry.ClusterStats{})
	if !ok {
		t.Fatal("应当取到瞬时 TPOT")
	}
	if src != "instant_token" {
		t.Fatalf("有单位正确的样本时来源应为 instant_token，实际 %s", src)
	}
	if math.Abs(got-tokenTPOT) > 1e-9 {
		t.Fatalf("应取 Token 口径的 %.3f，实际 %.3f", tokenTPOT, got)
	}

	// 折算值的来源标签必须能区分出来 —— 只有它走了兜底分支。
	inst.OnRequestDecodeUnit(1.0, 0, 0, 0, 2)
	got, ok, src = s.pickInstantTPOT(inst.Snapshot(), registry.ClusterStats{})
	if !ok || src != "instant_token_derived" {
		t.Fatalf("折算值的来源标签应为 instant_token_derived，实际 %.3f / %s", got, src)
	}
}

// TestPickInstantTPOTFallsBackToBlockUnit 锁定回退路径。
//
// 新信号没有样本时**必须**回退到块口径的原值（而不是跳过 instant 档
// 直接用结束时的 EWMA）：非流式请求不产生新信号，跳过会让它们
// 比改动前更差。
func TestPickInstantTPOTFallsBackToBlockUnit(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	blockTPOT := driveBlockTPOT(reg, "e1", 3, 6*time.Millisecond)
	if blockTPOT <= 0 {
		t.Fatalf("前置条件不成立：block=%.3f", blockTPOT)
	}

	s := newTestScheduler(t, reg, 100)
	got, ok, src := s.pickInstantTPOT(reg.Get("e1").Snapshot(), registry.ClusterStats{})
	if !ok || src != "instant" {
		t.Fatalf("无新信号时应回退到块口径（来源 instant），实际 %.3f / %s", got, src)
	}
	if math.Abs(got-blockTPOT) > 1e-9 {
		t.Fatalf("回退值应为块口径的 %.3f，实际 %.3f", blockTPOT, got)
	}
}
