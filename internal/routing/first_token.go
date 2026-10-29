// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 可选的首字延迟优先排序；复用现有硬过滤、原子准入及容量释放队列。
// 允许修改: internal/routing/。
// 禁止修改: 不读Mock参数，不迁移已派发请求，不绕过容量预算。
// 接口文档: docs/interfaces/routing.md
// ---

package routing

import (
	"math"
	"time"
)

// firstTokenCost uses observed latency, including observed queueing. It is not
// a prediction of an unobserved future completion. Unknown values never mean zero.
func firstTokenCost(observed, median, fallback float64) float64 {
	for _, value := range []float64{observed, median, fallback} {
		if value > 0 && !math.IsNaN(value) && !math.IsInf(value, 0) {
			return value
		}
	}
	return math.MaxFloat64
}

// firstTokenPreferred only balances load inside the best latency band. A lower
// concurrency cannot promote a materially slower candidate above that band.
// Pick still rechecks all budgets atomically and tries the remaining candidates
// if the preferred node filled after the scoring snapshot.
func firstTokenPreferred(sorted []ScoreBreakdown, epsilon float64) ScoreBreakdown {
	best := sorted[0]
	limit := best.Cost + epsilon
	for _, candidate := range sorted[1:] {
		if candidate.Cost > limit {
			break
		}
		if candidate.EffectiveInflight < best.EffectiveInflight {
			best = candidate
		}
	}
	return best
}

// Probe only an idle, previously observed node outside the best latency band.
// Pick caps this particular reservation at one, including concurrent selectors.
// A stale slow estimate cannot attract a burst merely by decaying to the median.
func firstTokenProbe(sorted []ScoreBreakdown, epsilon float64) (ScoreBreakdown, bool) {
	limit := sorted[0].Cost + epsilon
	var oldest ScoreBreakdown
	found := false
	for _, candidate := range sorted {
		if candidate.Cost <= limit || !candidate.TTFTSignalValid || candidate.EffectiveInflight != 0 ||
			candidate.TTFTSignalAgeMS < float64(stalenessFull/time.Millisecond) {
			continue
		}
		if !found || candidate.TTFTSignalAgeMS > oldest.TTFTSignalAgeMS {
			oldest, found = candidate, true
		}
	}
	return oldest, found
}
