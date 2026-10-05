// --- 模块边界声明 --- internal/routing/decode_load_exposure.go
// 模块: M7 调度 (internal/routing/)
// 职责: 有界保存解码期间的负载暴露分布。
// 接口文档: docs/interfaces/routing.md
// ---
package routing

import "time"

const decodeExposureBuckets = 33 // 0..31 and 32+

// DecodeLoadExposure is a bounded per-request histogram of observed phase
// exposure. Durations are milliseconds; a missing phase remains invalid.
type DecodeLoadExposure struct {
	AllInflightSource string                        `json:"all_inflight_source"`
	WaitingSource     string                        `json:"waiting_source"`
	PrefillSource     string                        `json:"prefill_source"`
	DecodeSource      string                        `json:"decode_source"`
	Source            string                        `json:"source"`
	Phase             string                        `json:"phase"`
	StartedAt         time.Time                     `json:"started_at"`
	EndedAt           time.Time                     `json:"ended_at"`
	DurationMS        uint64                        `json:"duration_ms"`
	AllValidMS        uint64                        `json:"all_inflight_valid_ms"`
	WaitingValidMS    uint64                        `json:"waiting_valid_ms"`
	PrefillValidMS    uint64                        `json:"prefill_valid_ms"`
	DecodeValidMS     uint64                        `json:"decode_valid_ms"`
	AllInflightMS     [decodeExposureBuckets]uint32 `json:"all_inflight_ms_by_count"`
	WaitingMS         [decodeExposureBuckets]uint32 `json:"waiting_ms_by_count"`
	PrefillMS         [decodeExposureBuckets]uint32 `json:"prefill_ms_by_count"`
	DecodeMS          [decodeExposureBuckets]uint32 `json:"decode_ms_by_count"`
}

func exposureBucket(n int64) int {
	if n < 0 {
		return -1
	}
	if n >= decodeExposureBuckets-1 {
		return decodeExposureBuckets - 1
	}
	return int(n)
}

func addExposureMS(bins *[decodeExposureBuckets]uint32, n int64, ms uint64) {
	i := exposureBucket(n)
	if i < 0 || ms == 0 {
		return
	}
	room := uint64(^uint32(0) - bins[i])
	if ms > room {
		bins[i] = ^uint32(0)
	} else {
		bins[i] += uint32(ms)
	}
}

// AddSegment records one bounded decode-time segment. Values are kept in
// distinct phase histograms; negative or unavailable signals remain invalid.
func (e *DecodeLoadExposure) AddSegment(start, end time.Time, all, waiting, prefill, decode int64, allValid, waitingValid, prefillValid, decodeValid bool) {
	if e == nil || end.Before(start) {
		return
	}
	if e.Source == "" {
		e.Source = "request_stream_exposure"
	}
	if e.Phase == "" {
		e.Phase = "decode"
	}
	if e.AllInflightSource == "" {
		e.AllInflightSource = "registry_inflight"
	}
	if e.WaitingSource == "" {
		e.WaitingSource = "backend_metrics"
	}
	if e.PrefillSource == "" {
		e.PrefillSource = "backend_running-minus-waiting-and-decode"
	}
	if e.DecodeSource == "" {
		e.DecodeSource = "registry_work_ticket"
	}
	if e.StartedAt.IsZero() {
		e.StartedAt = start
	}
	e.EndedAt = end
	ms := uint64(end.Sub(start) / time.Millisecond)
	e.DurationMS += ms
	if allValid {
		addExposureMS(&e.AllInflightMS, all, ms)
		e.AllValidMS += ms
	}
	if waitingValid {
		addExposureMS(&e.WaitingMS, waiting, ms)
		e.WaitingValidMS += ms
	}
	if prefillValid {
		addExposureMS(&e.PrefillMS, prefill, ms)
		e.PrefillValidMS += ms
	}
	if decodeValid {
		addExposureMS(&e.DecodeMS, decode, ms)
		e.DecodeValidMS += ms
	}
}

// DecodeLoadP95 returns the duration-weighted 95th percentile of the reliable
// all-inflight exposure. Overflow is retained as the conservative 32+ bucket.
func (e DecodeLoadExposure) DecodeLoadP95() (int, bool) {
	if e.AllValidMS == 0 || e.DurationMS == 0 || e.AllValidMS*5 < e.DurationMS*4 {
		return 0, false
	}
	target := (e.AllValidMS*95 + 99) / 100
	var seen uint64
	for i, ms := range e.AllInflightMS {
		seen += uint64(ms)
		if seen >= target {
			return i, true
		}
	}
	return 0, false
}
