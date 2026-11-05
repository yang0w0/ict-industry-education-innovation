// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 可选的首字延迟优先排序；复用现有硬过滤、原子准入及容量释放队列。
// 允许修改: internal/routing/。
// 禁止修改: 不读Mock参数，不迁移已派发请求，不绕过容量预算。
// 接口文档: docs/interfaces/routing.md
// ---

package routing

import (
	"maas-smart-gateway/internal/registry"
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

// Normalize observed total TTFT to the current input using separately measured
// prefill, never by pretending total TTFT itself is a prefill observation.
func inputFirstTokenCost(v registry.InstanceView, observed float64, tokens int) float64 {
	sig := v.Signals
	if tokens <= 0 || sig.PrefillSamples == 0 || sig.EWMAPrefillMS <= 0 || sig.EWMAPrefillMSPerToken <= 0 ||
		(!sig.LastPrefillSampleAt.IsZero() && time.Since(sig.LastPrefillSampleAt) > stalenessFull) {
		return observed
	}
	cost := math.Max(0, observed-sig.EWMAPrefillMS) + sig.EWMAPrefillMSPerToken*float64(tokens)
	if math.IsNaN(cost) || math.IsInf(cost, 0) || cost <= 0 {
		return observed
	}
	return cost
}

func applyInputFirstTokenCost(b *ScoreBreakdown, v registry.InstanceView, tokens int, cfg Config) {
	if cfg.Strategy != StrategyFirstToken || !cfg.InputIsolation.Enabled {
		return
	}
	b.Cost = inputFirstTokenCost(v, b.Cost, tokens)
	b.PredictedTTFTMS = b.Cost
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

// An unobserved node must eventually receive a sample; otherwise median
// imputation and stable ties can keep sending serial requests to one node.
// The existing per-model probe claim limits both cold and stale exploration.
func firstTokenColdProbe(sorted []ScoreBreakdown) (ScoreBreakdown, bool) {
	observed := false
	for _, candidate := range sorted {
		if candidate.TTFTSignalValid {
			observed = true
			break
		}
	}
	if !observed {
		return ScoreBreakdown{}, false
	}
	for _, candidate := range sorted {
		if !candidate.TTFTSignalValid && candidate.EffectiveInflight == 0 {
			return candidate, true
		}
	}
	return ScoreBreakdown{}, false
}

// claimFirstTokenProbe staggers stale-node probes per model using the existing
// staleness window. The oldest stale candidate is still chosen each time, so
// a continuously busy model cannot keep favoring the same slow node forever.
// Expired entries are pruned on claims to avoid retaining old model names.
func (s *Scheduler) claimFirstTokenProbe(model string, now time.Time) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	for key, last := range s.firstTokenProbes {
		if now.Sub(last) >= stalenessFull {
			delete(s.firstTokenProbes, key)
		}
	}
	if _, exists := s.firstTokenProbes[model]; exists {
		return false
	}
	if s.firstTokenProbes == nil {
		s.firstTokenProbes = make(map[string]time.Time)
	}
	s.firstTokenProbes[model] = now
	return true
}

// A failed atomic reservation did not actually dispatch a probe and must not
// consume the model's probe interval. A stale claim cannot remove a newer one.
func (s *Scheduler) releaseFirstTokenProbe(model string, claim time.Time) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if last, exists := s.firstTokenProbes[model]; exists && last.Equal(claim) {
		delete(s.firstTokenProbes, model)
	}
}
