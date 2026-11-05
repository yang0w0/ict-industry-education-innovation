package registry

import "time"

// DecodeLoadSnapshot contains only the authoritative counters and optional
// backend phase metrics consumed by per-chunk decode exposure observation.
// It has no mutable maps or observation windows.
type DecodeLoadSnapshot struct {
	Concurrency, ActiveDecode        int64
	QueueDepth, BackendRunning       int64
	QueueDepthVal, BackendRunningVal bool
	MetricsScrapedAt                 time.Time
	MetricsStaleReason               string
}

func (in *Instance) DecodeLoadSnapshot() DecodeLoadSnapshot {
	in.mu.RLock()
	defer in.mu.RUnlock()
	s := &in.signals
	return DecodeLoadSnapshot{
		Concurrency: s.Concurrency, ActiveDecode: s.ActiveDecode,
		QueueDepth: s.QueueDepth, BackendRunning: s.BackendRunning,
		QueueDepthVal: s.QueueDepthVal, BackendRunningVal: s.BackendRunningVal,
		MetricsScrapedAt: s.MetricsScrapedAt, MetricsStaleReason: s.MetricsStaleReason,
	}
}
