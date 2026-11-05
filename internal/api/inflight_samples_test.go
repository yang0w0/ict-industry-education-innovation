package api

import (
	"math"
	"testing"
)

// ------------------------------------------------------------------
// M11：在途采样窗口（`instance_inflight_above_knee_ratio` 的输入）
// ------------------------------------------------------------------

// TestInflightSamplesSlidingWindow 锁定"滑出窗口的样本要从未越界计数里扣掉"。
//
// 这是本组里最容易写错的一处：只累加不扣减的实现会让占比**只增不减**，
// 而它在短窗口、长实验下看起来完全正常（第一条读数就是对的），
// 只有在某个实例"曾经越界、后来一直很空"时才会暴露——而那恰好是
// 我们要报告的那种情况（"压回 ≤ 6 之后占比应该掉下来"）。
func TestInflightSamplesSlidingWindow(t *testing.T) {
	w := &inflightSamples{}
	const knee = 6
	const window = 4

	// 前 4 个采样全部越界 ⇒ 占比 1.0。
	var ratio float64
	for i := 0; i < window; i++ {
		var ok bool
		ratio, ok = w.observe(10, knee, window)
		if !ok {
			t.Fatal("第一个样本之后就应当可以给出占比")
		}
	}
	if math.Abs(ratio-1.0) > 1e-9 {
		t.Fatalf("窗口内全部越界时占比应为 1.0，实际 %v", ratio)
	}

	// 再采 4 个全部在拐点以内：窗口完全换血后占比必须回到 0。
	for i := 0; i < window; i++ {
		ratio, _ = w.observe(2, knee, window)
	}
	if math.Abs(ratio) > 1e-9 {
		t.Fatalf("窗口换血后占比必须回到 0（只累加不扣减的实现会停在上一个值），实际 %v", ratio)
	}

	// 交替：占比应为 0.5。
	ratio, _ = w.observe(10, knee, window)
	ratio, _ = w.observe(10, knee, window)
	if math.Abs(ratio-0.5) > 1e-9 {
		t.Fatalf("窗口内 2/4 越界时占比应为 0.5，实际 %v", ratio)
	}
}

// TestInflightSamplesKneeBoundary 锁定拐点边界是**严格大于**。
//
// 语义与放大守卫完全一致（`inflight > knee`）：Mock 的
// `tpotForCurrentLoad()` 在 `inflight ≤ 6` 时精确返回 tpot、从 7 起放大，
// 因此"正好 6"不算在放大区里。指标与守卫必须同一边界——
// 否则"守卫在 6 才触发、占比却把 6 也算成越界"，两个数放在一起无法解释。
func TestInflightSamplesKneeBoundary(t *testing.T) {
	w := &inflightSamples{}
	// 拐点值本身：不算越界。
	if ratio, _ := w.observe(6, 6, 1); ratio != 0 {
		t.Fatalf("在途恰好等于拐点时不算在放大区（占比应为 0），实际 %v", ratio)
	}
	// 拐点 + 1：算越界。
	if ratio, _ := w.observe(7, 6, 1); ratio != 1 {
		t.Fatalf("在途为拐点 + 1 时应算在放大区（占比应为 1），实际 %v", ratio)
	}
}
