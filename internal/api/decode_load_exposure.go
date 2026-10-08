package api

import (
	"time"

	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

const decodeExposureMetricsMaxAge = 5 * time.Second

type decodeExposurePoint struct {
	at                            time.Time
	all, waiting, prefill, decode int64
	waitingValid, prefillValid    bool
}

type decodeExposureCollector struct {
	last  *decodeExposurePoint
	value routing.DecodeLoadExposure
}

func (c *decodeExposureCollector) Observe(inst *registry.Instance, at time.Time) {
	if c == nil || inst == nil {
		return
	}
	if c.last != nil {
		p := *c.last
		c.value.AddSegment(p.at, at, p.all, p.waiting, p.prefill, p.decode, true, p.waitingValid, p.prefillValid, true)
	}
	v := inst.Snapshot()
	sig := v.Signals
	p := decodeExposurePoint{at: at, all: inst.InFlight(), decode: inst.ActiveDecode()}
	if !sig.MetricsScrapedAt.IsZero() && at.Sub(sig.MetricsScrapedAt) <= decodeExposureMetricsMaxAge && sig.MetricsStaleReason == "" {
		p.waiting = sig.QueueDepth
		p.waitingValid = sig.QueueDepthVal && sig.QueueDepth >= 0
		if sig.BackendRunningVal && sig.BackendRunning >= 0 && p.waitingValid {
			p.prefill = sig.BackendRunning - sig.QueueDepth - p.decode
			p.prefillValid = p.prefill >= 0
		}
	}
	c.last = &p
}

func (c *decodeExposureCollector) Finish(at time.Time) routing.DecodeLoadExposure {
	if c == nil {
		return routing.DecodeLoadExposure{}
	}
	if c.last != nil {
		p := *c.last
		c.value.AddSegment(p.at, at, p.all, p.waiting, p.prefill, p.decode, true, p.waitingValid, p.prefillValid, true)
		c.last = nil
	}
	return c.value
}
