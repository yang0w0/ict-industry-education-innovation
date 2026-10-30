package main

import (
	"errors"
	"net/http"
	"net/http/httptest"
	"net/http/httptrace"
	"reflect"
	"sync"
	"testing"
	"time"
)

func TestClientTraceFailedWritesAndLateCallbacks(t *testing.T) {
	s := Sample{StartedAt: time.Now()}
	req := httptest.NewRequest(http.MethodGet, "http://example.invalid", nil)
	req = attachConnectionTrace(req, &s)
	trace := httptrace.ContextClientTrace(req.Context())
	trace.WroteRequest(httptrace.WroteRequestInfo{Err: errors.New("failed write")})
	s.finishClientTrace()
	if s.WroteRequestObserved || s.WroteRequestEvents != 1 {
		t.Fatalf("failed write cannot be a completed request write: %+v", s)
	}
	snapshot := s
	var workers sync.WaitGroup
	for i := 0; i < 20; i++ {
		workers.Add(1)
		go func() {
			defer workers.Done()
			trace.WroteRequest(httptrace.WroteRequestInfo{})
			trace.GotFirstResponseByte()
		}()
	}
	workers.Wait()
	if !reflect.DeepEqual(snapshot, s) {
		t.Fatal("late callbacks changed an already published sample")
	}
}

func TestProtocolTimingCSVPreservesZeroAndLegacyPrefix(t *testing.T) {
	s := Sample{ClientAttempts: 1, WroteRequestObserved: true, WroteRequestEvents: 1}
	row := protocolCSVRow(s)
	if len(row) != len(protocolCSVHeader) {
		t.Fatal("CSV header/row width mismatch")
	}
	values := map[string]string{}
	for i, key := range protocolCSVHeader {
		values[key] = row[i]
	}
	if values["request_written_elapsed_ns"] != "0" || values["request_written_observed"] != "true" ||
		values["first_response_byte_elapsed_ns"] != "" || values["first_response_byte_observed"] != "false" {
		t.Fatalf("zero and missing events were conflated: %v", values)
	}
	legacy := []string{"tool_schema", "run_id", "target_url", "scheduled_at", "client_attempts", "backend_attempts_known", "backend_attempts",
		"request_state", "first_frame_observed", "first_content_observed", "usage_observed", "output_units_valid", "response_complete",
		"first_frame_elapsed_ns", "first_content_elapsed_ns", "connection_wait_observed", "connection_wait_ns",
		"client_tpot_state", "generation_state", "client_tpot_valid_ms", "mock_decode_valid_ms_per_work_unit",
		"last_content_elapsed_ns", "total_elapsed_ns", "dispatch_lag_ns"}
	if !reflect.DeepEqual(protocolCSVHeader[:len(legacy)], legacy) {
		t.Fatal("existing CSV columns were reordered")
	}
}

func TestClientTraceRecordsRequestWriteAndFirstByte(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		w.(http.Flusher).Flush()
		_, _ = w.Write([]byte("body"))
	}))
	defer server.Close()
	s := Sample{StartedAt: time.Now()}
	req, _ := http.NewRequest(http.MethodGet, server.URL, nil)
	response, err := server.Client().Do(attachConnectionTrace(req, &s))
	if err != nil {
		t.Fatal(err)
	}
	response.Body.Close()
	s.finishClientTrace()
	if !s.WroteRequestObserved || !s.FirstResponseHeaderObserved || s.WroteRequestEvents != 1 || s.FirstResponseHeaderEvents != 1 {
		t.Fatalf("missing real HTTP trace events: %+v", s)
	}
	if s.WroteRequestNS < 0 || s.FirstResponseHeaderNS < 0 {
		t.Fatal("negative local elapsed time")
	}
}
