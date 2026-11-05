package api

import (
	"net/http"
	"sync/atomic"
	"time"
)

// flowAccount counts request fate. Client cancellation stays separate from backend failure.
type flowAccount struct {
	offered    atomic.Int64
	completed  atomic.Int64
	accepted   atomic.Int64
	success    atomic.Int64
	reject429  atomic.Int64
	timeout503 atomic.Int64
	client499  atomic.Int64
	otherFail  atomic.Int64
}

func (s *Server) observeFlow(fields map[string]any) {
	if s == nil {
		return
	}
	s.flow.completed.Add(1)
	status, _ := fields["status"].(int)
	terminal, _ := fields["terminal"].(string)
	switch {
	case status == statusClientClosedRequest || terminal == "client_canceled":
		s.flow.accepted.Add(1)
		s.flow.client499.Add(1)
	case status == http.StatusTooManyRequests:
		s.flow.reject429.Add(1)
	case status == http.StatusServiceUnavailable:
		s.flow.timeout503.Add(1)
	case status >= 200 && status < 300:
		s.flow.accepted.Add(1)
		if terminal == "client_canceled" || fields["error"] != nil {
			s.flow.otherFail.Add(1)
		} else {
			s.flow.success.Add(1)
		}
	case status == http.StatusBadGateway || status == http.StatusGatewayTimeout:
		s.flow.accepted.Add(1)
		s.flow.otherFail.Add(1)
	case status >= 400:
		s.flow.otherFail.Add(1)
	default:
		s.flow.accepted.Add(1)
		s.flow.success.Add(1)
	}
}

func (s *Server) handlePressure(w http.ResponseWriter, r *http.Request) {
	if err := s.authorize(r); err != nil {
		WriteError(w, err)
		return
	}
	offered := s.flow.offered.Load()
	elapsed := time.Since(s.started).Seconds()
	if elapsed <= 0 {
		elapsed = 1
	}
	rate := func(n int64) float64 { return float64(n) / elapsed }
	var pickOffered, pickAccepted int64
	if s.sched != nil {
		pickOffered, pickAccepted = s.sched.PressurePickCounts()
	}
	rejectRate := 0.0
	timeoutRate := 0.0
	if offered > 0 {
		rejectRate = float64(s.flow.reject429.Load()) / float64(offered)
		timeoutRate = float64(s.flow.timeout503.Load()) / float64(offered)
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	writeJSON(w, map[string]any{
		"offered": offered, "accepted": s.flow.accepted.Load(), "success": s.flow.success.Load(),
		"completed": s.flow.completed.Load(), "in_flight": offered - s.flow.completed.Load(),
		"reject_429": s.flow.reject429.Load(), "timeout_503": s.flow.timeout503.Load(),
		"client_499": s.flow.client499.Load(), "other_fail": s.flow.otherFail.Load(),
		"offered_per_s": rate(offered), "accepted_per_s": rate(s.flow.accepted.Load()),
		"success_per_s": rate(s.flow.success.Load()),
		"reject_rate":   rejectRate, "timeout_rate": timeoutRate,
		"routing_pick_offered": pickOffered, "routing_pick_accepted": pickAccepted,
		"note": "成功样本时延不能脱离失败率、429 和 503 使用；499 不是后端故障",
	})
}
