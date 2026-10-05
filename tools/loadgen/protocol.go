package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"net/http/httptrace"
	"net/url"
	"os"
	"runtime/debug"
	"strconv"
	"strings"
	"sync"
	"time"
)

const protocolSchema = "loadgen_m14_v1"

var protocolDialContext = (&net.Dialer{Timeout: 5 * time.Second, KeepAlive: 30 * time.Second}).DialContext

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

func effectiveRequestTimeout(cfg Config) time.Duration {
	if cfg.RequestTimeout > 0 {
		return cfg.RequestTimeout
	}
	return 2 * time.Minute
}

func validateProtocol(cfg Config) error {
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

func cancelledTraceSample(cfg Config, spec reqSpec) Sample {
	return Sample{Index: spec.Index, TraceIndex: spec.TraceIndex, Warmup: spec.Warmup,
		Kind: spec.Kind, ScheduledAt: spec.ScheduledAt, TargetURL: selectTarget(cfg, spec.TraceIndex, spec.Warmup), RunID: cfg.RunID,
		LengthTier: spec.LengthTier, MaxTokens: spec.MaxTokens, IntentID: spec.Pick.IntentID,
		ExpectedL3Hit: spec.Pick.ExpectedL3Hit, ExpectedAnswerID: spec.Pick.ExpectedAnswerID,
		RewriteKind: spec.Pick.RewriteKind, Mutation: spec.Pick.Mutation, ChangedSlots: spec.Pick.ChangedSlots,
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
		"max_idle_conns":       512, "max_idle_conns_per_host": 256, "max_conns_per_host": 0,
		"idle_conn_timeout_ns": int64(90 * time.Second), "compression": "disabled",
		"concurrency": cfg.Concurrency, "trace_timeout_ns": int64(cfg.TraceTimeout),
		"tool_preparation": "implemented_not_run_certified", "observation_perturbation": "undetermined",
		"baseline_qualification": "undetermined", "benefit_space": "undetermined",
		"measurement_clock":              "Go monotonic duration; wall timestamps for audit only",
		"gateway_backend_build_identity": "not captured by M14",
	}
	p["model"], p["tenant_header"] = cfg.Model, cfg.TenantHeader
	p["timing_start"] = "actual execution before body construction and connection acquisition"
	p["client_output_unit"] = "backend usage.completion_tokens; tokenizer qualification not inferred"
	p["generation_output_unit"] = "mock_output_work_unit only"
	traceData, err := json.Marshal(recs)
	if err != nil {
		return err
	}
	traceSemanticHash := sha256.Sum256(traceData)
	p["replayed_records_sha256"] = hex.EncodeToString(traceSemanticHash[:])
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
	b, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:]), nil
}

func attachConnectionTrace(req *http.Request, s *Sample) *http.Request {
	var mu sync.Mutex
	var acquiredAt time.Time
	trace := &httptrace.ClientTrace{
		GetConn: func(string) { mu.Lock(); acquiredAt = time.Now(); mu.Unlock() },
		GotConn: func(httptrace.GotConnInfo) {
			mu.Lock()
			defer mu.Unlock()
			if !acquiredAt.IsZero() {
				s.ConnectionWaitNS += time.Since(acquiredAt).Nanoseconds()
				s.ConnectionWaitObserved = true
			}
		},
	}
	return req.WithContext(httptrace.WithClientTrace(req.Context(), trace))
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
		optional(s.FirstContentObserved && s.ClientTPOTState != "not_applicable", s.LastContentElapsedNS),
		optional(s.ClientAttempts > 0, s.TotalElapsedNS), optional(!s.StartedAt.IsZero() && !s.ScheduledAt.IsZero(), s.DispatchLagNS)}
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
