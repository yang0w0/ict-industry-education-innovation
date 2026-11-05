package main

import (
	"bufio"
	"encoding/json"
	"os"
	"sync"
	"time"
)

// Optional observation runs after the request's measurement has completed.
// A single writer preserves complete JSON lines; CSV remains authoritative.
type liveSampleWriter struct {
	mu      sync.Mutex
	file    *os.File
	err     error
	buffer  *bufio.Writer
	encoder *json.Encoder
	closed  bool
	stop    chan struct{}
	done    chan struct{}
}

func newLiveSampleWriter(path string) (*liveSampleWriter, error) {
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return nil, err
	}
	buffer := bufio.NewWriterSize(f, 64*1024)
	w := &liveSampleWriter{file: f, buffer: buffer, encoder: json.NewEncoder(buffer), stop: make(chan struct{}), done: make(chan struct{})}
	go func() {
		defer close(w.done)
		ticker := time.NewTicker(time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-w.stop:
				return
			case <-ticker.C:
				w.mu.Lock()
				if !w.closed && w.err == nil {
					w.err = w.buffer.Flush()
				}
				w.mu.Unlock()
			}
		}
	}()
	return w, nil
}

func (w *liveSampleWriter) write(s Sample) {
	if w == nil {
		return
	}
	var ttft, tpot, decode, generation *float64
	if s.FirstContentObserved {
		v := float64(s.FirstContentElapsedNS) / 1e6
		ttft = &v
	}
	if s.ClientTPOTState == "valid" && s.CompletionTokens > 1 {
		v := s.TPOTMS
		tpot = &v
	}
	if s.GenerationState == "valid" && s.MockDecodeDiagnostic {
		v := s.MockDecodeTPOTMS
		decode = &v
	}
	if s.FirstContentObserved && s.LastContentElapsedNS >= s.FirstContentElapsedNS {
		v := float64(s.LastContentElapsedNS-s.FirstContentElapsedNS) / 1e6
		generation = &v
	}
	row := map[string]any{
		"trace_index": s.TraceIndex, "kind": s.Kind, "warmup": s.Warmup,
		"started_at": s.StartedAt, "scheduled_at": s.ScheduledAt, "finished_at": s.StartedAt.Add(time.Duration(s.TotalElapsedNS)),
		"status": s.StatusCode, "failed": s.Error != "" || !s.ResponseComplete || s.StatusCode != 200,
		"complete": s.ResponseComplete, "cache_status": s.CacheState, "cache_layer": s.CacheLayer,
		"backend_id": s.BackendID, "request_id": s.RequestID, "ttft_ms": ttft, "tpot_ms": tpot, "decode_tpot_ms": decode,
		"dispatch_lag_ms": s.DispatchLagMS, "total_ms": s.TotalMS,
		"output_units": s.CompletionTokens, "output_valid": s.OutputUnitsValid,
		"generation_ms": generation, "client_tpot_state": s.ClientTPOTState,
		"generation_state": s.GenerationState, "usage_observed": s.UsageObserved,
		"output_units_valid": s.OutputUnitsValid, "mock_work_units": s.MockDecodeDiagnostic,
		"first_content_observed":   s.FirstContentObserved,
		"first_content_elapsed_ns": s.FirstContentElapsedNS, "last_content_elapsed_ns": s.LastContentElapsedNS,
		// run_id 让实时流能与正式 CSV / 诊断事件流按本地身份对齐
		//（它是每次运行随机生成的非敏感标识，不在脱敏禁列内）。
		//
		// ⚠️ 错误文本**不**进这条流：实时样本流是脱敏的对外观测面，
		// 它的字段禁列由 live_test.go 钉住（含 error）。传输错误的原文
		// 由独立的诊断事件通道（-diagnostic-events）承载。
		"run_id": s.RunID,
	}
	if s.TerminalClass != "" {
		row["dispatch_granted"] = s.DispatchGranted
		row["dispatch_granted_at"] = s.DispatchGrantedAt
		row["dispatch_granted_elapsed_ns"] = s.DispatchGrantedNS
		row["http_started_at"] = s.HTTPStartedAt
		row["terminal_at"] = s.TerminalAt
		row["terminal_elapsed_ns"] = s.TerminalNS
		row["terminal_class"] = s.TerminalClass
		row["transport_error_class"] = s.TransportErrorClass
		row["control_cause"] = s.ControlCause
		if !s.DispatchGranted {
			for _, key := range []string{"dispatch_granted_at", "dispatch_granted_elapsed_ns", "http_started_at", "terminal_at", "terminal_elapsed_ns", "started_at", "finished_at"} {
				row[key] = nil
			}
			row["failed"] = false
		}
		if s.ClientAttempts == 0 {
			row["status"] = nil
			row["http_started_at"] = nil
		}
	}
	if s.TokenObservation != nil {
		row["token_observation"] = s.TokenObservation
		row["tpot_ms"] = s.TokenObservation.TPOTMS
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.closed && w.err == nil {
		w.err = os.ErrClosed
	}
	if w.err == nil {
		w.err = w.encoder.Encode(row)
	}
}

func (w *liveSampleWriter) failure() error {
	if w == nil {
		return nil
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	if !w.closed && w.err == nil {
		w.err = w.buffer.Flush()
	}
	return w.err
}

func (w *liveSampleWriter) close() {
	if w == nil {
		return
	}
	w.mu.Lock()
	if !w.closed {
		w.closed = true
		close(w.stop)
		if w.err == nil {
			w.err = w.buffer.Flush()
		}
		if err := w.file.Close(); w.err == nil {
			w.err = err
		}
	}
	w.mu.Unlock()
	<-w.done
}
