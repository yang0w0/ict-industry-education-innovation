// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 基于近期观测生成有限等待计划，最终准入仍由 PickExcluding 执行。
// 接口文档: docs/interfaces/routing.md
// ---
package routing

import (
	"math"
	"time"

	"maas-smart-gateway/internal/registry"
)

type HybridWaitProgress struct {
	InstanceID string                    `json:"instance_id"`
	Progress   registry.WorkProgressView `json:"progress"`
}

// HybridWaitProgress observes fast instances without changing a reservation.
func (s *Scheduler) HybridWaitProgress(model string, fastOnly map[string]bool) []HybridWaitProgress {
	if s == nil || s.reg == nil || fastOnly == nil {
		return nil
	}
	var rows []HybridWaitProgress
	for _, view := range s.reg.Instances(model) {
		if fastOnly[view.ID] {
			continue
		}
		if inst := s.reg.Get(view.ID); inst != nil {
			rows = append(rows, HybridWaitProgress{InstanceID: view.ID, Progress: inst.WorkProgressSnapshot()})
		}
	}
	return rows
}

// HybridWaitSignal is a post-selection diagnostic snapshot, not a forecast.
// Nil timings and ages mean unavailable, not zero.
type HybridWaitSignal struct {
	InstanceID        string   `json:"instance_id"`
	EffectiveInflight int64    `json:"effective_inflight"`
	ActiveDecode      int64    `json:"active_decode"`
	OutstandingTokens int64    `json:"outstanding_tokens"`
	TTFTMS            *float64 `json:"ttft_ms"`
	TTFTAgeMS         *int64   `json:"ttft_age_ms"`
	TPOTMS            *float64 `json:"tpot_ms"`
	TPOTAgeMS         *int64   `json:"tpot_age_ms"`
}

// HybridWaitSignals observes fast candidates only after a wait plan has been
// selected. Concurrent changes mean it is not the plan's atomic snapshot.
func (s *Scheduler) HybridWaitSignals(model string, fastOnly map[string]bool) []HybridWaitSignal {
	if s == nil || s.reg == nil || fastOnly == nil {
		return nil
	}
	load := s.captureSchedLoad()
	now := time.Now()
	positive := func(value float64, valid bool) *float64 {
		if !valid || value <= 0 || math.IsNaN(value) || math.IsInf(value, 0) {
			return nil
		}
		return &value
	}
	age := func(at time.Time) *int64 {
		if at.IsZero() || at.After(now) {
			return nil
		}
		value := now.Sub(at).Milliseconds()
		return &value
	}
	var result []HybridWaitSignal
	for _, v := range s.reg.Instances(model) {
		if fastOnly[v.ID] {
			continue
		}
		sig := v.Signals
		row := HybridWaitSignal{InstanceID: v.ID, EffectiveInflight: s.effectiveInflightFrom(v, load), ActiveDecode: sig.ActiveDecode, OutstandingTokens: sig.TokensInflight}
		row.TTFTMS = positive(sig.EWMATTFTMS, sig.EWMASamples > 0)
		if row.TTFTMS != nil {
			row.TTFTAgeMS = age(sig.LastSampleAt)
		}
		row.TPOTMS = positive(sig.EWMATPOTMS, sig.EWMATPOTSamples > 0)
		if row.TPOTMS != nil {
			row.TPOTAgeMS = age(sig.LastDecodeSampleAt)
		}
		result = append(result, row)
	}
	return result
}

// PlanHybridWait compares observed TTFT, not a prediction of when work finishes.
// It returns exclusions for a subsequent ordinary, atomic PickExcluding.
func (s *Scheduler) PlanHybridWait(model string, body []byte, exclude map[string]bool, maxWait time.Duration) (map[string]bool, time.Duration, bool) {
	if s == nil || maxWait <= 0 {
		return nil, 0, false
	}
	s.mu.Lock()
	cfg := s.cfg
	s.mu.Unlock()
	if cfg.Strategy != StrategyFirstToken || !cfg.Queue.Enabled {
		return nil, 0, false
	}
	tokens := 0
	if s.est != nil {
		tokens = s.est.EstimateContextTokens(model, body)
	}
	need := tokens + cfg.ContextSafetyMarginTokens
	load := s.captureSchedLoad()
	type candidate struct {
		id   string
		cost float64
		busy bool
	}
	var candidates []candidate
	best := math.MaxFloat64
	now := time.Now()
	views := s.reg.Instances(model)
	for _, v := range views {
		if exclude[v.ID] || v.Signals.EWMASamples == 0 || v.Signals.LastSampleAt.IsZero() || now.Sub(v.Signals.LastSampleAt) > stalenessFull {
			continue
		}
		cost := v.Signals.EWMATTFTMS
		if cfg.InputIsolation.Enabled {
			cost = inputFirstTokenCost(v, cost, tokens)
		}
		if cost <= 0 || math.IsNaN(cost) || math.IsInf(cost, 0) {
			continue
		}
		reason, _, filtered := s.hardFilterLoaded(v, need, cfg.ContextHardRatio, load)
		if filtered && reason != ReasonConcurrency {
			continue
		}
		candidates = append(candidates, candidate{v.ID, cost, filtered})
		if cost < best {
			best = cost
		}
	}
	if len(candidates) < 2 {
		return nil, 0, false
	}
	limit := best + cfg.TieEpsilon*best
	busyFast, availableSlow := false, false
	slowCost := math.MaxFloat64
	fastOnly := make(map[string]bool, len(exclude)+len(candidates))
	for id, excluded := range exclude {
		if excluded {
			fastOnly[id] = true
		}
	}
	// Unknown or stale instances must not enter the fast-only attempt.
	for _, v := range views {
		fastOnly[v.ID] = true
	}
	for _, c := range candidates {
		if c.cost <= limit {
			if !c.busy {
				return nil, 0, false
			}
			delete(fastOnly, c.id)
			busyFast = true
			continue
		}
		fastOnly[c.id] = true
		if !c.busy {
			availableSlow = true
			if c.cost < slowCost {
				slowCost = c.cost
			}
		}
	}
	if !busyFast || !availableSlow {
		return nil, 0, false
	}
	differenceMS := slowCost - best
	if differenceMS < float64(maxWait)/float64(time.Millisecond) {
		maxWait = time.Duration(differenceMS * float64(time.Millisecond))
	}
	if maxWait <= 0 {
		return nil, 0, false
	}
	return fastOnly, maxWait, true
}
