package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptrace"
	"net/url"
	"os"
	"runtime/debug"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

// protocolSchema 是压测 CSV 与 manifest 的协议版本。
//
// v2（2026-10-30）：新增 `connection_established_observed` /
// `connection_established_unix_ns` 两列——记录**客户端 Dial 成功返回后**
// 的墙钟取样时刻，用于和服务端的 Accept 返回时刻配对。
// 该差值只是**跨进程墙钟差的辅助代理量**，不是内核 accept 队列驻留时间
// 的直接测量，也不保证非负。
// 旧列顺序与语义逐字未变，只是尾部追加。
const protocolSchema = "loadgen_m14_v2"

var (
	connWriteN    atomic.Int64
	connWriteSlow atomic.Int64
	connWriteSum  atomic.Int64
	connWriteMax  atomic.Int64
)

type writeStatConn struct{ net.Conn }

// establishedConn 记录**客户端 Dial 成功返回后**的墙钟取样时刻。
//
// 用途：与服务端记录的 Accept 返回时刻配对，得到
// 「客户端 Dial 返回后取样时刻 → 服务端 Accept 返回取样时刻」的
// **跨进程墙钟差**。
//
// 这个量**只是辅助代理量**，不能当成：
//   - 内核 accept 队列驻留时间的直接测量；
//   - 内核排队的直接测量；
//   - 严格非负的时长。
//
// 原因：取样点是 DialContext 成功返回**之后**，此时服务端可能早已
// Accept 完这条连接，差值因此可以为负；而且两侧取样分处两个进程，
// 墙钟不具备同进程单调时间间隔的保证。
//
// 为什么把时刻挂在连接对象上而不是挂在 httptrace 的 DialConn 回调里：
// 连接可能被复用，一次拨号也可能服务于另一个请求。
// 只有「这条连接自己携带的建连时刻」才能与 GotConn 拿到的那条连接严格对应。
type establishedConn struct {
	net.Conn
	establishedUnixNS int64
}

func (c writeStatConn) Write(p []byte) (int, error) {
	start := time.Now()
	n, err := c.Conn.Write(p)
	us := time.Since(start).Microseconds()
	connWriteN.Add(1)
	connWriteSum.Add(us)
	if us >= 50_000 {
		connWriteSlow.Add(1)
	}
	for {
		old := connWriteMax.Load()
		if us <= old || connWriteMax.CompareAndSwap(old, us) {
			break
		}
	}
	return n, err
}

var protocolDialContext = func(ctx context.Context, network, addr string) (net.Conn, error) {
	c, err := (&net.Dialer{Timeout: 5 * time.Second, KeepAlive: 30 * time.Second}).DialContext(ctx, network, addr)
	if err != nil {
		return nil, err
	}
	// 取样点：DialContext 成功返回**之后**。
	// 因此它是「客户端 Dial 成功返回后的时间戳」，
	// 不能当成服务端连接进入 accept 队列的精确时刻——
	// 服务端可能在该时间戳被记录之前就已经 Accept 完这条连接。
	return establishedConn{Conn: writeStatConn{c}, establishedUnixNS: time.Now().UnixNano()}, nil
}

func parseDirectTargets(value string) []string {
	if strings.TrimSpace(value) == "" {
		return nil
	}
	out := strings.Split(value, ",")
	for i := range out {
		out[i] = strings.TrimRight(strings.TrimSpace(out[i]), "/")
	}
	return out
}

func hashTraceRecords(recs []TraceRecord) (string, error) {
	h := sha256.New()
	if recs == nil {
		h.Write([]byte("null"))
	} else {
		h.Write([]byte("["))
		for i, rec := range recs {
			if i > 0 {
				h.Write([]byte(","))
			}
			data, err := json.Marshal(rec)
			if err != nil {
				return "", err
			}
			h.Write(data)
		}
		h.Write([]byte("]"))
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func effectiveRequestTimeout(cfg Config) time.Duration {
	if cfg.RequestTimeout > 0 {
		return cfg.RequestTimeout
	}
	return 2 * time.Minute
}

func validateProtocol(cfg Config) error {
	if cfg.HTTP2Shards < 0 || cfg.HTTP2Shards > 32 {
		return fmt.Errorf("http2-shards must be in [0,32]")
	}
	if cfg.HTTP2Shards > 1 && !cfg.HTTP2 {
		return fmt.Errorf("http2-shards requires -http2")
	}
	if cfg.ConnectionWarm < 0 || cfg.ConnectionWarm > 4096 || (cfg.ConnectionWarm > 0 && (cfg.TracePath == "" || len(cfg.DirectTargets) > 0)) {
		return fmt.Errorf("connection-warm requires gateway trace replay and a count in 0..4096")
	}
	if cfg.DialConcurrency < 0 || cfg.DialConcurrency > 4096 {
		return fmt.Errorf("dial-concurrency must be in 0..4096")
	}
	if cfg.RequestTimeout < 0 {
		return fmt.Errorf("request-timeout must be positive")
	}
	if len(cfg.DirectTargets) > 0 && cfg.TracePath == "" {
		return fmt.Errorf("direct-targets requires fixed trace replay")
	}
	for _, target := range append([]string{cfg.BaseURL}, cfg.DirectTargets...) {
		u, err := url.Parse(target)
		if err != nil || u.Host == "" || (u.Scheme != "http" && u.Scheme != "https") || u.User != nil || u.RawQuery != "" || u.Fragment != "" {
			return fmt.Errorf("invalid target URL: %q", target)
		}
	}
	if n := len(cfg.DirectTargets); n > 0 && (cfg.DirectPhase < 0 || cfg.DirectPhase >= n || cfg.DirectWarmupPhase < 0 || cfg.DirectWarmupPhase >= n) {
		return fmt.Errorf("direct phases must be in [0, target_count)")
	}
	return nil
}

// I is the original one-based global trace identity, never a dispatch counter.
func selectTarget(cfg Config, i int, warmup bool) string {
	if len(cfg.DirectTargets) == 0 {
		return cfg.BaseURL
	}
	phase := cfg.DirectPhase
	if warmup {
		phase = cfg.DirectWarmupPhase
	}
	return cfg.DirectTargets[((i-1)%len(cfg.DirectTargets)+phase)%len(cfg.DirectTargets)]
}

func validateTraceIdentity(recs []TraceRecord) error {
	seen := make(map[int]bool, len(recs))
	var lastAt int64
	for j, rec := range recs {
		if rec.I <= 0 || seen[rec.I] {
			return fmt.Errorf("trace identity must be positive and unique: row %d, i=%d", j+1, rec.I)
		}
		if rec.AtMS < 0 || (j > 0 && rec.AtMS < lastAt) || rec.AtMS > int64((1<<63-1)/int64(time.Millisecond)) {
			return fmt.Errorf("invalid trace schedule at row %d", j+1)
		}
		seen[rec.I], lastAt = true, rec.AtMS
	}
	return nil
}

func outsideSendWindowSample(cfg Config, spec reqSpec) Sample {
	sample := cancelledTraceSample(cfg, spec)
	sample.RequestState = "outside_send_window"
	sample.TerminalClass = "not_dispatched"
	sample.Error = ""
	sample.InFlight = false
	return sample
}

func cancelledTraceSample(cfg Config, spec reqSpec) Sample {
	return Sample{Index: spec.Index, TraceIndex: spec.TraceIndex, Warmup: spec.Warmup,
		Kind: spec.Kind, ScheduledAt: spec.ScheduledAt, TargetURL: selectTarget(cfg, spec.TraceIndex, spec.Warmup), RunID: cfg.RunID,
		LengthTier: spec.LengthTier, MaxTokens: spec.MaxTokens, IntentID: spec.Pick.IntentID,
		ExpectedL3Hit: spec.Pick.ExpectedL3Hit, ExpectedAnswerID: spec.Pick.ExpectedAnswerID,
		RewriteKind: spec.Pick.RewriteKind, Mutation: spec.Pick.Mutation, ChangedSlots: spec.Pick.ChangedSlots,
		WorkerIndex:  spec.WorkerIndex,
		RequestState: "not_dispatched_cancelled", Error: "run cancelled before dispatch", InFlight: true,
		ClientTPOTState: "missing", GenerationState: "missing"}
}

func prepareProtocol(cfg *Config, recs []TraceRecord) error {
	if err := validateProtocol(*cfg); err != nil {
		return err
	}
	if err := validateTraceIdentity(recs); err != nil {
		return err
	}
	if cfg.CSVPath != "" {
		for _, path := range []string{cfg.CSVPath, strings.TrimSuffix(cfg.CSVPath, ".csv") + "_summary.json"} {
			if _, err := os.Stat(path); err == nil {
				return fmt.Errorf("refusing to overwrite existing run artifact: %s", path)
			} else if !os.IsNotExist(err) {
				return err
			}
		}
	}
	var nonce [16]byte
	if _, err := rand.Read(nonce[:]); err != nil {
		return err
	}
	cfg.RunID = hex.EncodeToString(nonce[:])
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	exeHash, err := hashProtocolFile(exe)
	if err != nil {
		return err
	}
	mode := "single_target_unclassified"
	if len(cfg.DirectTargets) > 0 {
		mode = "direct_static_round_robin"
	}
	p := map[string]any{
		"schema": protocolSchema, "run_id": cfg.RunID, "tool_version": version,
		"executable_sha256": exeHash, "access_mode": mode, "base_url": cfg.BaseURL,
		"direct_targets": cfg.DirectTargets, "measured_phase": cfg.DirectPhase,
		"warmup_phase": cfg.DirectWarmupPhase, "mapping": "target[((global_trace_i-1)%n+phase)%n]; no segment reset",
		"request_timeout_ns": int64(effectiveRequestTimeout(*cfg)), "dial_timeout_ns": int64(5 * time.Second),
		"application_retries": 0, "redirects": "disabled", "backend_attempts": "unknown",
		"client_attempt_scope": "http.Client.Do invocations; transport wire retries not counted",
		"max_idle_conns":       8192, "max_idle_conns_per_host": 4096, "max_conns_per_host": maxHTTPConnectionsPerHost,
		"idle_conn_timeout_ns": int64(90 * time.Second), "compression": "disabled",
		"concurrency": cfg.Concurrency, "trace_timeout_ns": int64(cfg.TraceTimeout),
		"tool_preparation": "implemented_not_run_certified", "observation_perturbation": "undetermined",
		"baseline_qualification": "undetermined", "benefit_space": "undetermined",
		"measurement_clock":              "Go monotonic duration; wall timestamps for audit only",
		"gateway_backend_build_identity": "not captured by M14",
	}
	p["model"], p["tenant_header"] = cfg.Model, cfg.TenantHeader
	p["connection_warm_requested"] = cfg.ConnectionWarm
	p["http_max_concurrent_dials"] = cfg.DialConcurrency
	p["unencrypted_http2"] = cfg.HTTP2
	p["http2_shards"] = max(1, cfg.HTTP2Shards)
	if cfg.DialConcurrency == 0 {
		p["http_max_concurrent_dials"] = defaultDialConcurrency
	}
	p["timing_start"] = "actual execution before body construction and connection acquisition"
	p["client_output_unit"] = "backend usage.completion_tokens; tokenizer qualification not inferred"
	p["generation_output_unit"] = "mock_output_work_unit only"
	if cfg.TokenObservationProfile == verifiedTokenProfile {
		p["token_observation_profile"] = cfg.TokenObservationProfile
		p["logprobs_request_enabled"] = true
		p["token_timing_basis"] = "content_event_receive_estimate"
	}
	traceSemanticHash, err := hashTraceRecords(recs)
	if err != nil {
		return err
	}
	p["replayed_records_sha256"] = traceSemanticHash
	if info, ok := debug.ReadBuildInfo(); ok {
		p["build_info"] = info.String()
	}
	if cfg.TracePath != "" {
		h, err := hashProtocolFile(cfg.TracePath)
		if err != nil {
			return err
		}
		p["trace_sha256"], p["trace_path"] = h, cfg.TracePath
	}
	var warmupIDs, measuredIDs []int
	for _, rec := range recs {
		if rec.Warmup {
			warmupIDs = append(warmupIDs, rec.I)
		} else {
			measuredIDs = append(measuredIDs, rec.I)
		}
	}
	p["warmup_trace_ids"], p["measured_trace_ids"] = warmupIDs, measuredIDs
	cfg.Protocol = p
	if cfg.CSVPath != "" {
		data, err := json.MarshalIndent(p, "", "  ")
		if err != nil {
			return err
		}
		f, err := os.OpenFile(cfg.CSVPath+".manifest.json", os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			return err
		}
		_, writeErr := f.Write(append(data, '\n'))
		closeErr := f.Close()
		if writeErr != nil {
			return writeErr
		}
		return closeErr
	}
	return nil
}

func hashProtocolFile(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

// Callbacks write private state only. A completed sample is an immutable snapshot,
// even when net/http delivers a late write callback after an early response.
type clientTraceState struct {
	mu                               sync.Mutex
	finished                         bool
	start, acquiredAt                time.Time
	connectionWaitNS                 int64
	connectionObserved               bool
	establishedNS                    int64
	establishedObserved              bool
	wroteNS, firstByteNS             int64
	wroteObserved, firstByteObserved bool
	wroteEvents, firstByteEvents     int
}

func attachConnectionTrace(req *http.Request, s *Sample) *http.Request {
	state := &clientTraceState{start: s.StartedAt}
	s.clientTrace = state
	trace := &httptrace.ClientTrace{
		GetConn: func(string) {
			state.mu.Lock()
			defer state.mu.Unlock()
			if !state.finished {
				state.acquiredAt = time.Now()
			}
		},
		GotConn: func(info httptrace.GotConnInfo) {
			state.mu.Lock()
			defer state.mu.Unlock()
			if state.finished {
				return
			}
			// 建连完成时刻随连接对象带过来，与「本次实际使用的那条连接」严格对应。
			if ec, ok := info.Conn.(establishedConn); ok {
				state.establishedNS = ec.establishedUnixNS
				state.establishedObserved = true
			}
			if !state.acquiredAt.IsZero() {
				state.connectionWaitNS += time.Since(state.acquiredAt).Nanoseconds()
				state.connectionObserved = true
				state.acquiredAt = time.Time{}
			}
		},
		WroteRequest: func(info httptrace.WroteRequestInfo) {
			state.mu.Lock()
			defer state.mu.Unlock()
			if state.finished {
				return
			}
			state.wroteEvents++
			if info.Err == nil && !state.start.IsZero() && !state.wroteObserved {
				state.wroteNS = time.Since(state.start).Nanoseconds()
				state.wroteObserved = true
			}
			// 实时诊断旁路：请求写完后登记长等待候选。
			// 默认关闭时 s.diag 为 nil，这里只是一次 nil 判断。
			if info.Err == nil && s.diag != nil {
				s.diag.onWrote(state.wroteNS)
			}
		},
		GotFirstResponseByte: func() {
			state.mu.Lock()
			defer state.mu.Unlock()
			if state.finished {
				return
			}
			state.firstByteEvents++
			if !state.start.IsZero() && !state.firstByteObserved {
				state.firstByteNS = time.Since(state.start).Nanoseconds()
				state.firstByteObserved = true
			}
			// 收到首字节即注销长等待候选登记。
			if s.diag != nil {
				s.diag.onFirstByte()
			}
		},
	}
	return req.WithContext(httptrace.WithClientTrace(req.Context(), trace))
}

func (s *Sample) finishClientTrace() {
	state := s.clientTrace
	if state == nil {
		return
	}
	state.mu.Lock()
	defer state.mu.Unlock()
	state.finished = true
	s.ConnectionWaitNS, s.ConnectionWaitObserved = state.connectionWaitNS, state.connectionObserved
	s.ConnectionEstablishedUnixNS, s.ConnectionEstablishedObserved = state.establishedNS, state.establishedObserved
	s.WroteRequestNS, s.WroteRequestObserved = state.wroteNS, state.wroteObserved
	s.FirstResponseHeaderNS, s.FirstResponseHeaderObserved = state.firstByteNS, state.firstByteObserved
	s.WroteRequestEvents, s.FirstResponseHeaderEvents = state.wroteEvents, state.firstByteEvents
	s.clientTrace = nil
}

func observeUsage(data []byte, s *Sample) {
	var doc struct {
		Usage json.RawMessage `json:"usage"`
	}
	if json.Unmarshal(data, &doc) == nil && len(doc.Usage) > 0 && string(doc.Usage) != "null" {
		s.UsageObserved = true
		_, _, valid := extractUsage(data)
		s.OutputUnitsValid = valid
	}
}

func finishRequestAudit(s *Sample, parent, request context.Context, stream bool) {
	s.finishClientTrace()
	s.RequestState = "completed"
	if s.Error != "" {
		s.RequestState = "failed"
	}
	if parent.Err() != nil && !s.ResponseComplete {
		s.RequestState = "run_cancelled"
		s.InFlight = true
		s.Error = parent.Err().Error()
	} else if request.Err() != nil && !s.ResponseComplete {
		s.RequestState = "request_timeout"
		s.Error = request.Err().Error()
		s.InFlight = false
	}
	s.ClientTPOTState = "missing"
	if !stream || s.CacheState == "HIT" || s.CacheState == "MERGED" {
		s.ClientTPOTState = "not_applicable"
	} else if s.ResponseComplete && s.FirstContentObserved && s.OutputUnitsValid {
		if s.CompletionTokens <= 1 {
			s.ClientTPOTState = "not_applicable"
		} else {
			s.ClientTPOTState = "valid"
		}
	}
	s.GenerationState = "missing"
	if s.CacheState == "HIT" || s.CacheState == "MERGED" {
		s.GenerationState = "not_applicable"
	} else if s.MockDecodeDiagnostic && s.ResponseComplete {
		s.GenerationState = "valid"
	}
}

var protocolCSVHeader = []string{
	"tool_schema", "run_id", "target_url", "scheduled_at", "client_attempts", "backend_attempts_known", "backend_attempts",
	"request_state", "first_frame_observed", "first_content_observed", "usage_observed", "output_units_valid", "response_complete",
	"first_frame_elapsed_ns", "first_content_elapsed_ns", "connection_wait_observed", "connection_wait_ns",
	"client_tpot_state", "generation_state", "client_tpot_valid_ms", "mock_decode_valid_ms_per_work_unit",
	"last_content_elapsed_ns", "total_elapsed_ns", "dispatch_lag_ns",
	"request_prep_observed", "request_prep_elapsed_ns",
	"request_written_observed", "request_written_elapsed_ns", "request_write_events",
	"first_response_byte_observed", "first_response_byte_elapsed_ns", "first_response_byte_events",
	"response_headers_available_observed", "response_headers_available_elapsed_ns",
	"connection_established_observed", "connection_established_unix_ns",
}

func protocolCSVRow(s Sample) []string {
	flag := strconv.FormatBool
	optional := func(valid bool, value int64) string {
		if !valid {
			return ""
		}
		return strconv.FormatInt(value, 10)
	}
	timestamp := ""
	if !s.ScheduledAt.IsZero() {
		timestamp = s.ScheduledAt.Format(time.RFC3339Nano)
	}
	t, g := "", ""
	if s.ClientTPOTState == "valid" {
		t = strconv.FormatFloat(s.TPOTMS, 'g', -1, 64)
	}
	if s.GenerationState == "valid" {
		g = strconv.FormatFloat(s.MockDecodeTPOTMS, 'g', -1, 64)
	}
	return []string{protocolSchema, s.RunID, s.TargetURL, timestamp, strconv.Itoa(s.ClientAttempts), "false", "",
		s.RequestState, flag(s.FirstFrameObserved), flag(s.FirstContentObserved), flag(s.UsageObserved), flag(s.OutputUnitsValid), flag(s.ResponseComplete),
		optional(s.FirstFrameObserved, s.FirstFrameElapsedNS), optional(s.FirstContentObserved, s.FirstContentElapsedNS),
		flag(s.ConnectionWaitObserved), optional(s.ConnectionWaitObserved, s.ConnectionWaitNS), s.ClientTPOTState, s.GenerationState, t, g,
		optional(s.FirstContentObserved, s.LastContentElapsedNS),
		optional(s.ClientAttempts > 0, s.TotalElapsedNS), optional(!s.StartedAt.IsZero() && !s.ScheduledAt.IsZero(), s.DispatchLagNS),
		flag(s.ClientAttempts > 0), optional(s.ClientAttempts > 0, s.PrepNS),
		flag(s.WroteRequestObserved), optional(s.WroteRequestObserved, s.WroteRequestNS), strconv.Itoa(s.WroteRequestEvents),
		flag(s.FirstResponseHeaderObserved), optional(s.FirstResponseHeaderObserved, s.FirstResponseHeaderNS), strconv.Itoa(s.FirstResponseHeaderEvents),
		flag(s.ResponseHeadersAvailableObserved), optional(s.ResponseHeadersAvailableObserved, s.ResponseHeadersAvailableNS),
		flag(s.ConnectionEstablishedObserved), optional(s.ConnectionEstablishedObserved, s.ConnectionEstablishedUnixNS)}
}

func formatStartedAt(at time.Time) string {
	if at.IsZero() {
		return ""
	}
	return at.Format(time.RFC3339Nano)
}

func hasVisibleMeasurement(s Sample) bool {
	// Older in-memory samples have no run identity or observation flags.
	return s.FirstContentObserved || (s.RunID == "" && s.FirstVisibleTTFTMS > 0)
}

// Audited denominators include failures, cancellation and undispatched tasks.
// They must not be inferred from the legacy successful latency population.
func protocolAuditJSON(samples []Sample) map[string]any {
	count := func(measuredOnly bool) map[string]any {
		rows, started, attempts, complete, missingContent, missingUnits := 0, 0, 0, 0, 0, 0
		states := map[string]int{}
		for _, s := range samples {
			if measuredOnly && s.Warmup {
				continue
			}
			rows++
			states[s.RequestState]++
			attempts += s.ClientAttempts
			if !s.StartedAt.IsZero() {
				started++
			}
			if s.ResponseComplete {
				complete++
			}
			if !s.FirstContentObserved {
				missingContent++
			}
			if !s.OutputUnitsValid {
				missingUnits++
			}
		}
		return map[string]any{"logical_request_rows": rows, "actually_started": started, "client_do_invocations": attempts,
			"response_complete": complete, "missing_content_events": missingContent, "invalid_or_missing_output_units": missingUnits,
			"request_states": states, "backend_attempts_known": false, "backend_attempts": nil}
	}
	return map[string]any{"all": count(false), "measured": count(true), "qualification": "requires external preregistered gates; not automatically certified"}
}
