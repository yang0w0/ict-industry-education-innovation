package registry

import (
	"math"
	"sort"
	"time"
)

type OutlierConfig struct {
	WindowSeconds    int
	MinRequests      int
	ErrorRate        float64
	SlowRatio        float64
	MinSlowTTFTMS    float64
	SlowConfirmTicks int
	MaxCooldown      time.Duration
	KeepOne          bool
}

var outlierLatencyBounds = [...]float64{
	10, 20, 40, 60, 85, 120, 170, 240, 340, 480, 680, 800, 960,
	1360, 1920, 2700, 3800, 5400, 7600, 10800, 15200, 21600, 30000, 60000,
}

type outlierBucket struct {
	second   int64
	requests int
	failures int
	latency  [len(outlierLatencyBounds) + 1]int
}

type outlierHistory struct {
	buckets [60]outlierBucket
	fresh   [len(outlierLatencyBounds) + 1]int
	maxTTFT float64
	pending map[*OutlierFirstToken]struct{}
}

// OutlierFirstToken tracks a dispatched short stream until first visible
// content or attempt cleanup. A cohort can reveal a stall before completion.
type OutlierFirstToken struct {
	instance *Instance
	dispatch time.Time
}

func (in *Instance) BeginOutlierFirstToken(cfg BreakerConfig, dispatch time.Time) *OutlierFirstToken {
	if in == nil || cfg.Outlier.WindowSeconds <= 0 {
		return nil
	}
	in.mu.Lock()
	defer in.mu.Unlock()
	if in.breaker != BreakerClosed || in.hasObservedQueueLocked() {
		return nil
	}
	if in.outlier == nil {
		in.outlier = new(outlierHistory)
	}
	if in.outlier.pending == nil {
		in.outlier.pending = make(map[*OutlierFirstToken]struct{})
	}
	t := &OutlierFirstToken{instance: in, dispatch: dispatch}
	in.outlier.pending[t] = struct{}{}
	return t
}

func (t *OutlierFirstToken) Finish() {
	if t == nil {
		return
	}
	in := t.instance
	in.mu.Lock()
	defer in.mu.Unlock()
	if in.outlier != nil {
		delete(in.outlier.pending, t)
	}
}

func (in *Instance) ObserveOutlierSample(cfg BreakerConfig, ttftMS float64, failed bool) {
	in.observeOutlierSample(cfg, time.Now(), ttftMS, failed)
}

func (in *Instance) observeOutlierSample(cfg BreakerConfig, now time.Time, ttftMS float64, failed bool) {
	if cfg.Outlier.WindowSeconds <= 0 {
		return
	}
	second := now.Unix()
	in.mu.Lock()
	defer in.mu.Unlock()
	if in.breaker != BreakerClosed {
		return
	}
	if in.outlier == nil {
		in.outlier = new(outlierHistory)
	}
	buckets := &in.outlier.buckets
	bucket := &buckets[second%int64(len(buckets))]
	if bucket.second != second {
		*bucket = outlierBucket{second: second}
	}
	bucket.requests++
	if failed {
		bucket.failures++
	} else if ttftMS > 0 && !math.IsInf(ttftMS, 0) && !in.hasObservedQueueLocked() {
		i := sort.SearchFloat64s(outlierLatencyBounds[:], ttftMS)
		bucket.latency[i]++
		in.outlier.fresh[i]++
		in.outlier.maxTTFT = max(in.outlier.maxTTFT, ttftMS)
	}
}

type outlierSample struct {
	instance           *Instance
	requests, timed    int
	rate, p95, ewma    float64
	freshP95, freshMax float64
}

func (in *Instance) outlierSample(now time.Time, cfg OutlierConfig) (outlierSample, bool) {
	in.mu.Lock()
	defer in.mu.Unlock()
	if !in.healthy || in.breaker != BreakerClosed {
		in.outlierSlowTicks = 0
		return outlierSample{}, false
	}
	s := outlierSample{instance: in, ewma: in.signals.EWMATTFTMS}
	if in.outlier == nil {
		return s, true
	}
	var counts [len(outlierLatencyBounds) + 1]int
	failures := 0
	for _, b := range in.outlier.buckets {
		if b.second <= now.Unix()-int64(cfg.WindowSeconds) || b.second > now.Unix() {
			continue
		}
		s.requests += b.requests
		failures += b.failures
		for i, count := range b.latency {
			s.timed += count
			counts[i] += count
		}
	}
	if s.requests > 0 {
		s.rate = float64(failures) / float64(s.requests)
	}
	s.p95 = outlierP95(counts, s.timed)
	freshCount := 0
	for _, n := range in.outlier.fresh {
		freshCount += n
	}
	s.freshP95 = outlierP95(in.outlier.fresh, freshCount)
	s.freshMax = in.outlier.maxTTFT
	clear(in.outlier.fresh[:])
	in.outlier.maxTTFT = 0
	return s, true
}

func outlierP95(counts [len(outlierLatencyBounds) + 1]int, samples int) float64 {
	if samples > 0 {
		rank := samples - samples/20
		for i, count := range counts {
			rank -= count
			if rank <= 0 {
				return outlierLatencyBounds[min(i, len(outlierLatencyBounds)-1)]
			}
		}
	}
	return 0
}

func outlierMedian(sorted []float64) float64 {
	n := len(sorted)
	if n == 0 {
		return 0
	}
	return (sorted[(n-1)/2] + sorted[n/2]) / 2
}

// A majority of the active short cohort must be stalled well past the
// absolute floor before outstanding requests can provide a slow vote.
func (in *Instance) outlierStalledLocked(now time.Time, cfg BreakerConfig, slowLimit float64) bool {
	if in.outlier == nil {
		return false
	}
	pending := in.outlier.pending
	minPending := max(2, cfg.Outlier.MinRequests/4)
	if len(pending) < minPending {
		return false
	}
	stallMS := max(slowLimit, 2*cfg.Outlier.MinSlowTTFTMS)
	overdue := 0
	for t := range pending {
		if float64(now.Sub(t.dispatch))/float64(time.Millisecond) > stallMS {
			overdue++
		}
	}
	return overdue >= minPending && overdue > len(pending)/2
}

// EvaluateOutliers is called by the collector. Passive isolation keeps one
// probe-healthy instance eligible if configured for availability.
func (r *Registry) EvaluateOutliers(cfg BreakerConfig) {
	r.evaluateOutliers(cfg, time.Now())
}

func (r *Registry) evaluateOutliers(cfg BreakerConfig, now time.Time) {
	if cfg.Outlier.WindowSeconds <= 0 {
		return
	}
	for _, model := range r.Models() {
		var nodes []outlierSample
		var isolated []*Instance
		var latencies []float64
		for _, view := range r.Instances(model) {
			inst := r.Get(view.ID)
			if inst == nil {
				continue
			}
			if view.ProbeOnly && view.Breaker != BreakerClosed {
				isolated = append(isolated, inst)
				continue
			}
			if sample, ok := inst.outlierSample(now, cfg.Outlier); ok {
				nodes = append(nodes, sample)
				if sample.timed >= cfg.Outlier.MinRequests {
					latencies = append(latencies, sample.p95)
				}
			}
		}
		sort.Float64s(latencies)
		limit := max(cfg.Outlier.MinSlowTTFTMS, cfg.Outlier.SlowRatio*outlierMedian(latencies))
		if len(latencies) > 0 && limit > 0 {
			for _, inst := range isolated {
				inst.mu.Lock()
				if inst.probeOnly && inst.breaker != BreakerClosed {
					inst.outlierTTFTLimit = limit
				}
				inst.mu.Unlock()
			}
		}
		sort.SliceStable(nodes, func(i, j int) bool { return nodes[i].ewma > nodes[j].ewma })
		for _, node := range nodes {
			inst := node.instance
			inst.mu.Lock()
			if inst.breaker == BreakerClosed && inst.healthy {
				freshSlow := node.timed >= cfg.Outlier.MinRequests && node.p95 > limit &&
					node.freshP95 > limit && node.freshMax > cfg.Outlier.MinSlowTTFTMS
				slow := len(latencies) > 1 && limit > 0 && !inst.hasObservedQueueLocked() &&
					(freshSlow || inst.outlierStalledLocked(now, cfg, limit))
				if slow {
					inst.outlierSlowTicks++
				} else {
					inst.outlierSlowTicks = 0
				}
				errorOutlier := node.requests >= cfg.Outlier.MinRequests && node.rate > cfg.Outlier.ErrorRate
				reason := ""
				if errorOutlier {
					reason = "error_rate_outlier"
				} else if inst.outlierSlowTicks >= max(2, cfg.Outlier.SlowConfirmTicks) {
					reason = "slow_outlier"
				}
				if reason != "" && inst.openBreakerLocked(cfg, now, reason, true) {
					inst.outlierTTFTLimit = limit
				}
			}
			inst.mu.Unlock()
		}
	}
}

func (in *Instance) openBreakerLocked(cfg BreakerConfig, now time.Time, reason string, healthy bool) bool {
	if !in.setServingStateLocked(servingState{healthy, BreakerOpen, cfg.Outlier.WindowSeconds > 0},
		reason, healthy && cfg.Outlier.KeepOne) {
		return false
	}
	in.openedAt = now
	in.breakerOpens = min(16, in.breakerOpens+1)
	in.consecutiveSuccesses = 0
	in.invalidateInferenceProbeLocked()
	in.outlier = nil
	in.outlierSlowTicks = 0
	return true
}

func (in *Instance) hasObservedQueueLocked() bool {
	return in.signals.QueueDepthVal && in.signals.QueueDepth > 0
}

func (in *Instance) breakerCooldown(cfg BreakerConfig) time.Duration {
	if cfg.Outlier.MaxCooldown <= 0 {
		return cfg.Cooldown
	}
	delay := cfg.Cooldown
	for i := 1; i < in.breakerOpens && delay < cfg.Outlier.MaxCooldown; i++ {
		delay = min(2*delay, cfg.Outlier.MaxCooldown)
	}
	return delay
}

// InferenceProbe owns the single in-flight trial for one half-open interval.
// An old trial cannot change the state after a health failure or a reset.
type InferenceProbe struct {
	instance    *Instance
	invalidated bool // Protected by instance.mu; the slot is held until settlement.
}

func (in *Instance) invalidateInferenceProbeLocked() {
	if in.inferenceProbe != nil {
		in.inferenceProbe.invalidated = true
	}
}

// AdmitInference rechecks health and breaker state at scheduler reservation.
// An ordinary dispatch has no trial. Only a qualifying request can own a trial.
func (in *Instance) AdmitInference(shortStream bool) (*InferenceProbe, bool) {
	in.mu.Lock()
	defer in.mu.Unlock()
	if !in.healthy || in.breaker == BreakerOpen {
		return nil, false
	}
	if in.breaker != BreakerHalfOpen || !in.probeOnly {
		return nil, true
	}
	if !shortStream || in.inferenceProbe != nil || in.hasObservedQueueLocked() {
		return nil, false
	}
	probe := &InferenceProbe{instance: in}
	in.inferenceProbe = probe
	return probe, true
}

// ObserveTTFT reopens as soon as a trial is measurably slow.
func (p *InferenceProbe) ObserveTTFT(cfg BreakerConfig, ttftMS float64) {
	if p == nil {
		return
	}
	in := p.instance
	in.mu.Lock()
	defer in.mu.Unlock()
	if in.inferenceProbe == p && !p.invalidated && !in.hasObservedQueueLocked() && in.slowProbeLocked(cfg, ttftMS) {
		in.openBreakerLocked(cfg, time.Now(), "slow_outlier", in.healthy)
	}
}

// Finish counts only a completed inference with observed, acceptable TTFT.
func (p *InferenceProbe) Finish(cfg BreakerConfig, ttftMS float64, failed bool) {
	if p == nil {
		return
	}
	in := p.instance
	in.mu.Lock()
	defer in.mu.Unlock()
	if in.inferenceProbe != p {
		return
	}
	in.inferenceProbe = nil
	if p.invalidated {
		return
	}
	if failed {
		in.openBreakerLocked(cfg, time.Now(), "consecutive_failures", in.healthy)
		return
	}
	if in.slowProbeLocked(cfg, ttftMS) {
		if !in.hasObservedQueueLocked() {
			in.openBreakerLocked(cfg, time.Now(), "slow_outlier", in.healthy)
		}
		return
	}
	if !(ttftMS > 0) || math.IsInf(ttftMS, 0) {
		return
	}
	in.consecutiveSuccesses++
	if in.consecutiveSuccesses >= cfg.SuccessThreshold {
		in.setServingStateLocked(servingState{healthy: in.healthy, breaker: BreakerClosed}, "inference_success", false)
		in.consecutiveSuccesses = 0
		in.consecutiveFailures = 0
		in.breakerOpens = 0
		in.outlierTTFTLimit = 0
	}
}

func (in *Instance) slowProbeLocked(cfg BreakerConfig, ttftMS float64) bool {
	limit := in.outlierTTFTLimit
	if fallback := float64(cfg.ProbeTTFTLimit) / float64(time.Millisecond); fallback > 0 && (limit <= 0 || fallback < limit) {
		limit = fallback
	}
	return limit > 0 && ttftMS > limit
}

// Cancel releases an unused or canceled trial without a health vote.
func (p *InferenceProbe) Cancel() {
	if p == nil {
		return
	}
	in := p.instance
	in.mu.Lock()
	defer in.mu.Unlock()
	if in.inferenceProbe == p {
		in.inferenceProbe = nil
	}
}
