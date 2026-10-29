package routing

import (
	"math"

	"maas-smart-gateway/internal/registry"
)

const (
	InputClassShort = "short"
	InputClassLong  = "long"

	InputOverflowShared       = "shared"
	InputOverflowReject       = "reject"
	InputOverflowSupplemental = "supplemental"
)

// InputIsolationConfig is the M7 copy of routing.input_isolation.
// Enabled false does not read the other fields during Pick.
type InputIsolationConfig struct {
	Enabled             bool
	InputTokenThreshold int
	Members             []string
	ReservedSlots       int64
	Overflow            string
}

func normalizeInputIsolation(cfg InputIsolationConfig) InputIsolationConfig {
	if cfg.Overflow == "" {
		cfg.Overflow = InputOverflowSupplemental
	}
	return cfg
}

// ReasonInputReserved means a short request would consume a slot reserved for long inputs,
// or a long request is kept inside its pool. It is a busy reason, not a backend failure.
const ReasonInputReserved FilterReason = "长输入保留容量"

func (s *Scheduler) applyInputIsolation(
	candidates []registry.InstanceView,
	inputTokens int,
	stats registry.ClusterStats,
	cfg Config,
	load *schedLoad,
) ([]registry.InstanceView, []Rejected) {
	iso := cfg.InputIsolation
	if !iso.Enabled || len(candidates) == 0 {
		return candidates, nil
	}
	members := make(map[string]struct{}, len(iso.Members))
	for _, id := range iso.Members {
		members[id] = struct{}{}
	}
	long := inputTokens >= iso.InputTokenThreshold
	if !long {
		return s.keepShortInput(candidates, members, iso, cfg, load)
	}
	switch iso.Overflow {
	case InputOverflowShared:
		return candidates, nil
	case InputOverflowReject:
		return s.keepLongMembers(candidates, members, "长输入溢出策略为拒绝，不使用池外实例")
	default:
		return s.supplementLongInputs(candidates, members, stats, cfg, load)
	}
}

func (s *Scheduler) keepShortInput(
	candidates []registry.InstanceView,
	members map[string]struct{},
	iso InputIsolationConfig,
	cfg Config,
	load *schedLoad,
) ([]registry.InstanceView, []Rejected) {
	if iso.ReservedSlots <= 0 {
		return candidates, nil
	}
	kept := make([]registry.InstanceView, 0, len(candidates))
	var rejected []Rejected
	for _, v := range candidates {
		if _, ok := members[v.ID]; !ok {
			kept = append(kept, v)
			continue
		}
		limit := cfg.MaxConcurrencyPerInstance - iso.ReservedSlots
		if cfg.MaxConcurrencyPerInstance <= 0 || limit < 0 {
			limit = 0
		}
		if s.effectiveInflightFrom(v, load) >= limit {
			rejected = append(rejected, Rejected{
				InstanceID: v.ID,
				Reason:     ReasonInputReserved,
				Detail:     "短请求不能占用为长输入保留的槽位",
				Stage:      RejectStageFilter,
			})
			continue
		}
		kept = append(kept, v)
	}
	return kept, rejected
}

func (s *Scheduler) keepLongMembers(candidates []registry.InstanceView, members map[string]struct{}, detail string) ([]registry.InstanceView, []Rejected) {
	kept := make([]registry.InstanceView, 0, len(candidates))
	var rejected []Rejected
	for _, v := range candidates {
		if _, ok := members[v.ID]; ok {
			kept = append(kept, v)
			continue
		}
		rejected = append(rejected, Rejected{
			InstanceID: v.ID, Reason: ReasonInputReserved, Detail: detail, Stage: RejectStageFilter,
		})
	}
	return kept, rejected
}

func (s *Scheduler) supplementLongInputs(
	candidates []registry.InstanceView,
	members map[string]struct{},
	stats registry.ClusterStats,
	cfg Config,
	load *schedLoad,
) ([]registry.InstanceView, []Rejected) {
	var pool, extra []registry.InstanceView
	for _, v := range candidates {
		if _, ok := members[v.ID]; ok {
			pool = append(pool, v)
		} else {
			extra = append(extra, v)
		}
	}
	if len(pool) == 0 {
		return extra, nil
	}
	bestPool := math.MaxFloat64
	for _, v := range pool {
		if exp := s.expectedInputTTFT(v, stats, cfg, load); exp < bestPool {
			bestPool = exp
		}
	}
	bestExtra := math.MaxFloat64
	for _, v := range extra {
		if exp := observedInputTTFT(v, stats, cfg); exp < bestExtra {
			bestExtra = exp
		}
	}
	if !(bestExtra < bestPool) {
		rejected := make([]Rejected, 0, len(extra))
		for _, v := range extra {
			rejected = append(rejected, Rejected{
				InstanceID: v.ID,
				Reason:     ReasonInputReserved,
				Detail:     "等待池内节点的预计首字不慢于立即使用补充节点",
				Stage:      RejectStageFilter,
			})
		}
		return pool, rejected
	}
	kept := make([]registry.InstanceView, 0, len(candidates))
	var rejected []Rejected
	for _, v := range pool {
		if s.expectedInputTTFT(v, stats, cfg, load) <= bestExtra {
			kept = append(kept, v)
			continue
		}
		rejected = append(rejected, Rejected{
			InstanceID: v.ID,
			Reason:     ReasonInputReserved,
			Detail:     "池内节点排队后的预计首字慢于可立即服务的补充节点",
			Stage:      RejectStageFilter,
		})
	}
	for _, v := range extra {
		if observedInputTTFT(v, stats, cfg) <= bestPool {
			kept = append(kept, v)
			continue
		}
		rejected = append(rejected, Rejected{
			InstanceID: v.ID,
			Reason:     ReasonInputReserved,
			Detail:     "补充节点的观测首字并不快于等待池内节点",
			Stage:      RejectStageFilter,
		})
	}
	return kept, rejected
}

func observedInputTTFT(v registry.InstanceView, stats registry.ClusterStats, cfg Config) float64 {
	return firstTokenCost(v.Signals.EWMATTFTMS, stats.MedianTTFTMS, cfg.TTFTNormalizeMS)
}

// expectedInputTTFT adds one observed first-token interval when the member is
// already using its non-reserved slots. It is an in-process estimate, not a
// cross-process clock difference.
func (s *Scheduler) expectedInputTTFT(v registry.InstanceView, stats registry.ClusterStats, cfg Config, load *schedLoad) float64 {
	base := observedInputTTFT(v, stats, cfg)
	if cfg.MaxConcurrencyPerInstance <= 0 || cfg.InputIsolation.ReservedSlots <= 0 {
		return base
	}
	inflight := s.effectiveInflightFrom(v, load)
	if inflight >= cfg.MaxConcurrencyPerInstance-cfg.InputIsolation.ReservedSlots && inflight > 0 {
		return base + base
	}
	return base
}

func (s *Scheduler) finishPick(view registry.InstanceView, decision *Decision, tokens int64, class OutputClass) (registry.InstanceView, *Decision, *Lease, error) {
	if s != nil {
		s.pressureAccepted.Add(1)
	}
	lease := s.newLeaseForClass(view.ID, tokens, class)
	if decision != nil && decision.InputClass == InputClassLong {
		lease.longInput = true
		s.holdLongInput(view.ID)
	}
	return view, decision, lease, nil
}

func (s *Scheduler) holdLongInput(id string) {
	if s == nil || id == "" {
		return
	}
	s.mu.Lock()
	if s.longInputHeld == nil {
		s.longInputHeld = map[string]int64{}
	}
	s.longInputHeld[id]++
	s.mu.Unlock()
}

func (s *Scheduler) releaseLongInput(id string) {
	if s == nil || id == "" {
		return
	}
	s.mu.Lock()
	if s.longInputHeld[id] > 0 {
		s.longInputHeld[id]--
	}
	s.mu.Unlock()
}

// PressurePickCounts reports routing attempts and leases. Request-level
// offered/success counters live on the access path.
func (s *Scheduler) PressurePickCounts() (offered, accepted int64) {
	if s == nil {
		return 0, 0
	}
	return s.pressureOffered.Load(), s.pressureAccepted.Load()
}
