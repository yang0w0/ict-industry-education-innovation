package main

import (
	"encoding/csv"
	"encoding/json"
	"io"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"testing"
	"time"
)

func TestDurationMSPreservesSubMicrosecondIntervals(t *testing.T) {
	d := 750 * time.Nanosecond
	if got := durationMS(d); got != 0.00075 {
		t.Fatalf("durationMS(%s) = %.9f ms, want 0.000750000", d, got)
	}
}

func TestMeasureStreamUsesConservativeBoundForSameClockTick(t *testing.T) {
	start := time.Unix(1, 0)
	clockValues := []time.Time{start, start.Add(2 * time.Millisecond)}
	clockIndex := 0
	body := "data: {\"choices\":[{\"delta\":{\"content\":\"cached\"}}]}\n\n" + "data: [DONE]\n\n"
	sample := Sample{StatusCode: 200}
	measureStreamWithClock(strings.NewReader(body), &sample, start, func() time.Time {
		at := clockValues[clockIndex]
		clockIndex++
		return at
	})
	if sample.FirstVisibleTTFTMS != 2 || !sample.FirstVisibleTTFTUpperBound {
		t.Fatalf("same-tick content should retain total time as a marked upper bound: ttft=%v upper_bound=%v", sample.FirstVisibleTTFTMS, sample.FirstVisibleTTFTUpperBound)
	}
}

func TestMeasureStreamSeparatesFirstFrameVisibleContentAndTPOT(t *testing.T) {
	start := time.Unix(0, 0)
	clockValues := []time.Time{
		start.Add(2 * time.Millisecond),   // role-only frame
		start.Add(5 * time.Millisecond),   // first visible content
		start.Add(9 * time.Millisecond),   // last visible content
		start.Add(100 * time.Millisecond), // finish_reason only
		start.Add(200 * time.Millisecond), // usage only
		start.Add(250 * time.Millisecond), // end of stream
	}
	clockIndex := 0
	now := func() time.Time {
		if clockIndex >= len(clockValues) {
			t.Fatal("measurement requested more clock reads than expected")
		}
		at := clockValues[clockIndex]
		clockIndex++
		return at
	}

	body := strings.Join([]string{
		`data: {"choices":[{"delta":{"role":"assistant"}}]}`,
		`data: {"choices":[{"delta":{"content":"A"}}]}`,
		`data: {"choices":[{"delta":{"content":"B"}}]}`,
		`data: {"choices":[{"delta":{},"finish_reason":"stop"}]}`,
		`data: {"choices":[],"usage":{"prompt_tokens":4,"completion_tokens":3,"total_tokens":7},"mock_diagnostic":{"contract":"mock_decode_v1","generation_complete":true,"decode_wall_ms":18,"output_work_units":3,"output_work_unit":"mock_output_work_unit"}}`,
		`data: [DONE]`,
	}, "\n\n") + "\n\n"
	sample := Sample{StatusCode: 200}
	measureStreamWithClock(strings.NewReader(body), &sample, start, now)

	if sample.TTFTMS != 2 {
		t.Errorf("first-frame ttft=%v ms, want 2", sample.TTFTMS)
	}
	if sample.FirstVisibleTTFTMS != 5 {
		t.Errorf("first-visible-content ttft=%v ms, want 5", sample.FirstVisibleTTFTMS)
	}
	if sample.TPOTMS != 2 {
		t.Errorf("tpot=%v ms; finish/usage frame timestamps must not extend decode interval", sample.TPOTMS)
	}
	if sample.CompletionTokens != 3 || sample.Error != "" {
		t.Errorf("usage/error not parsed correctly: completion=%d error=%q", sample.CompletionTokens, sample.Error)
	}
	if !sample.MockDecodeDiagnostic || sample.MockDecodeTPOTMS != 6 {
		t.Fatalf("actual Mock TPOT=%v diagnostic=%t want 6ms/unit and present", sample.MockDecodeTPOTMS, sample.MockDecodeDiagnostic)
	}
	if clockIndex != len(clockValues) {
		t.Errorf("clock reads=%d, want %d", clockIndex, len(clockValues))
	}
}

func TestMeasureStreamCacheReplayContentHasVisibleTTFT(t *testing.T) {
	start := time.Unix(1, 0)
	clockValues := []time.Time{start.Add(2 * time.Millisecond), start.Add(3 * time.Millisecond), start.Add(4 * time.Millisecond)}
	clockIndex := 0
	body := "data: {\"choices\":[{\"delta\":{\"content\":\"cached replay\"}}]}\n\n" + "data: [DONE]\n\n"
	sample := Sample{StatusCode: 200}
	measureStreamWithClock(strings.NewReader(body), &sample, start, func() time.Time {
		at := clockValues[clockIndex]
		clockIndex++
		return at
	})
	if sample.FirstVisibleTTFTMS != 2 || sample.AnswerFingerprint == "" {
		t.Fatalf("cache replay with content must have a visible TTFT and content fingerprint: ttft=%v fingerprint=%q", sample.FirstVisibleTTFTMS, sample.AnswerFingerprint)
	}
}

func TestMeasuredDispatchRateUsesOnlyActualMeasuredStarts(t *testing.T) {
	base := time.Unix(100, 0)
	samples := []Sample{
		{Warmup: true, StartedAt: base},
		{TraceIndex: 40, StartedAt: base.Add(1 * time.Second)},
		{TraceIndex: 41, StartedAt: base.Add(2500 * time.Millisecond)},
		{TraceIndex: 42, StartedAt: base.Add(4 * time.Second)},
	}
	if got := measuredDispatchRate(samples); got != 2.0/3.0 {
		t.Fatalf("measured dispatch rate=%v, want 2/3 req/s using measured starts only", got)
	}
	if got := measuredDispatchRate(samples[:2]); got != 0 {
		t.Fatalf("a single measured dispatch has no interval rate, got %v", got)
	}
}

func TestTraceSummaryThroughputExcludesWarmupWallTime(t *testing.T) {
	start := time.Date(2026, 10, 1, 0, 0, 0, 0, time.UTC)
	cfg := Config{TraceMode: true, TargetRPS: 2.0, Duration: 20 * time.Second}
	samples := []Sample{
		{Warmup: true, StartedAt: start, StatusCode: 200, CompletionTokens: 16},
		{Warmup: true, StartedAt: start.Add(500 * time.Millisecond), StatusCode: 200, CompletionTokens: 16},
		{StartedAt: start.Add(time.Second), StatusCode: 200, CompletionTokens: 16},
		{StartedAt: start.Add(2500 * time.Millisecond), StatusCode: 200, CompletionTokens: 16},
		{StartedAt: start.Add(4 * time.Second), StatusCode: 200, CompletionTokens: 16},
	}
	got := summarize(cfg, samples, start.Add(20*time.Second))
	if math.Abs(got.OfferedRate-2.0/3.0) > 1e-9 || math.Abs(got.QPS-2.0/3.0) > 1e-9 {
		t.Fatalf("trace throughput must use measured client start span, excluding warmup/runtime drain: offered=%v qps=%v want=%v", got.OfferedRate, got.QPS, 2.0/3.0)
	}
	if got.WarmupSamples != 2 || got.Total != 3 {
		t.Fatalf("warmup requests must remain auditable but excluded from measured totals: warmup=%d total=%d", got.WarmupSamples, got.Total)
	}
}

func TestMeasureStreamRequiresExactlyOneDelimitedTerminalEvent(t *testing.T) {
	start := time.Unix(1, 0)
	tests := []struct {
		name string
		body string
		want string
	}{
		{name: "complete LF", body: "data: [DONE]\n\n"},
		{name: "complete CRLF", body: "data: [DONE]\r\n\r\n"},
		{name: "missing delimiter", body: "data: [DONE]\n", want: "SSE 终止事件缺少空行分隔符"},
		{name: "duplicate terminal", body: "data: [DONE]\n\ndata: [DONE]\n\n", want: "SSE 终止标记数量错误"},
		{name: "data after terminal", body: "data: [DONE]\n\ndata: {}\n\n", want: "SSE 终止标记后仍有数据事件"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			sample := Sample{StatusCode: 200}
			measureStreamWithClock(strings.NewReader(tt.body), &sample, start, func() time.Time {
				return start.Add(time.Millisecond)
			})
			if sample.Error != tt.want {
				t.Fatalf("error=%q want=%q", sample.Error, tt.want)
			}
		})
	}
}

func TestMeasureWholeUsesVisibleContentAndActualMockDecode(t *testing.T) {
	body := `{"choices":[{"message":{"role":"assistant","content":"answer"}}],"usage":{"prompt_tokens":2,"completion_tokens":4},"mock_diagnostic":{"contract":"mock_decode_v1","generation_complete":true,"decode_wall_ms":20,"output_work_units":4,"output_work_unit":"mock_output_work_unit"}}`
	sample := Sample{StatusCode: 200}
	measureWhole(strings.NewReader(body), &sample, time.Now().Add(-time.Millisecond))
	if sample.FirstVisibleTTFTMS <= 0 {
		t.Fatalf("non-streaming visible body must have an observable TTFT upper bound, got %v", sample.FirstVisibleTTFTMS)
	}
	if sample.MockDecodeTPOTMS != 5 || !sample.MockDecodeDiagnostic {
		t.Fatalf("Mock decode TPOT=%v diagnostic=%t, want 5 and true", sample.MockDecodeTPOTMS, sample.MockDecodeDiagnostic)
	}
}

func TestIncompleteStreamDoesNotAcceptMockDecodeDiagnostic(t *testing.T) {
	body := "data: {\"choices\":[],\"usage\":{\"completion_tokens\":2},\"mock_diagnostic\":{\"contract\":\"mock_decode_v1\",\"generation_complete\":true,\"decode_wall_ms\":10,\"output_work_units\":2,\"output_work_unit\":\"mock_output_work_unit\"}}\n\n"
	sample := Sample{StatusCode: 200}
	measureStream(strings.NewReader(body), &sample, time.Now().Add(-time.Millisecond))
	if sample.Error == "" || sample.MockDecodeDiagnostic || sample.MockDecodeTPOTMS != 0 {
		t.Fatalf("incomplete stream entered decode TPOT or passed delivery validation: %+v", sample)
	}
}

func TestControlledSummaryAllowsOutsideWindowUndispatched(t *testing.T) {
	control := newRunControl(time.Second, io.Discard)
	control.report.AccountingComplete = true
	control.report.Granted = 1
	control.report.NotDispatched = 1
	control.report.Terminals = map[string]int{"success": 1}
	res := &Result{Samples: []Sample{}, Control: control}
	path := filepath.Join(t.TempDir(), "summary.json")
	if err := writeSummary(res, path); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var doc map[string]any
	if err := json.Unmarshal(raw, &doc); err != nil {
		t.Fatal(err)
	}
	if doc["performance_valid"] != true {
		t.Fatalf("controlled send-window summary should be performance-valid: %v", doc["performance_valid"])
	}
	control.report.Terminals = map[string]int{"success": 0, "http_error": 1}
	if err := writeSummary(res, path); err != nil {
		t.Fatal(err)
	}
	raw, _ = os.ReadFile(path)
	if err := json.Unmarshal(raw, &doc); err != nil {
		t.Fatal(err)
	}
	if doc["performance_valid"] != false {
		t.Fatalf("a failed granted request must invalidate the summary")
	}
}

func TestWriteCSVAddsFirstVisibleContentTTFTAtEnd(t *testing.T) {
	path := filepath.Join(t.TempDir(), "requests.csv")
	res := &Result{Label: "test", Samples: []Sample{{Index: 1, TTFTMS: 2, FirstVisibleTTFTMS: 5, CacheOutcome: "MERGE_WAITER", CacheJoinEnterUnixNS: 10, CacheJoinWakeUnixNS: 20, CacheLeaderCompleteUnixNS: 19}}}
	if err := writeCSV(res, path); err != nil {
		t.Fatal(err)
	}
	f, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	rows, err := csv.NewReader(f).ReadAll()
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) != 2 {
		t.Fatalf("CSV rows=%d, want header + one sample", len(rows))
	}
	last := len(rows[0]) - len(protocolCSVHeader) - 1
	wantTail := []string{"first_visible_content_ttft_ms", "cache_outcome", "cache_join_enter_unix_ns", "cache_join_wake_unix_ns", "cache_leader_complete_unix_ns", "mock_decode_tpot_ms", "mock_decode_diagnostic_present", "first_visible_ttft_upper_bound"}
	for i, name := range wantTail {
		col := last - len(wantTail) + i
		if rows[0][col] != name {
			t.Errorf("appended column %d=%q want %q", col, rows[0][col], name)
		}
	}
	if rows[0][len(rows[0])-1] != "worker_index" {
		t.Errorf("worker_index must be the final append-only column: %q", rows[0][len(rows[0])-1])
	}
	tail := last - len(wantTail)
	if rows[1][tail] != "5.000000" || rows[1][tail+1] != "MERGE_WAITER" || rows[1][tail+2] != "10" || rows[1][tail+3] != "20" || rows[1][tail+4] != "19" || rows[1][tail+5] != "0.000" || rows[1][tail+6] != "false" || rows[1][tail+7] != "false" {
		t.Errorf("new cache observability columns not persisted: %v", rows[1][tail:])
	}
	if rows[0][0] != "label" || rows[0][17] != "dispatch_lag_ms" {
		t.Errorf("historical first 18 CSV columns changed: %v", rows[0][:18])
	}
}

func TestCacheDeliveryReportsStoredAndMergeSeparately(t *testing.T) {
	delivery := cacheDeliveryJSON([]Sample{
		{StatusCode: 200, CacheOutcome: "STORED_HIT", FirstVisibleTTFTMS: 2},
		{StatusCode: 200, CacheOutcome: "MERGE_WAITER", FirstVisibleTTFTMS: 12, CacheJoinEnterUnixNS: 1_000_000, CacheJoinWakeUnixNS: 9_000_000},
		{StatusCode: 200, CacheOutcome: "MISS", FirstVisibleTTFTMS: 50},
	})
	hit := delivery["STORED_HIT"].(map[string]any)
	merge := delivery["MERGE_WAITER"].(map[string]any)
	if hit["delivered_n"] != 1 || merge["delivered_n"] != 1 || merge["singleflight_wait_n"] != 1 {
		t.Fatalf("cache delivery buckets mixed or missing: %+v", delivery)
	}
	wait := merge["singleflight_wait_ms"].(map[string]any)
	if wait["p50"] != float64(8) {
		t.Fatalf("SingleFlight delivery wait=%v ms, want 8ms", wait["p50"])
	}
}

func TestSummarizeExcludesReplayAndMergeWaiterFromTPOT(t *testing.T) {
	started := time.Now()
	cfg := Config{Label: "self-check", Duration: time.Second}
	samples := []Sample{
		{StatusCode: 200, CacheState: "MISS", CacheOutcome: "MISS", TTFTMS: 12, TPOTMS: 700, MockDecodeTPOTMS: 7, MockDecodeDiagnostic: true, CompletionTokens: 11},
		{StatusCode: 200, CacheState: "HIT", CacheOutcome: "STORED_HIT", TTFTMS: 1, TPOTMS: 1, MockDecodeTPOTMS: 1, MockDecodeDiagnostic: true, CompletionTokens: 90},
		{StatusCode: 200, CacheState: "MERGED", CacheOutcome: "MERGE_WAITER", TTFTMS: 2, TPOTMS: 2, MockDecodeTPOTMS: 2, MockDecodeDiagnostic: true, CompletionTokens: 80},
		{StatusCode: 200, CacheState: "DISABLED", CacheOutcome: "DISABLED", TTFTMS: 11, TPOTMS: 9, MockDecodeTPOTMS: 9, MockDecodeDiagnostic: true, CompletionTokens: 5},
		{StatusCode: 200, CacheState: "BYPASS", CacheOutcome: "BYPASS", TTFTMS: 13, TPOTMS: 5, MockDecodeTPOTMS: 5, MockDecodeDiagnostic: true, CompletionTokens: 7},
		{StatusCode: 200, CacheState: "", CacheOutcome: "", TTFTMS: 14, TPOTMS: 3, MockDecodeTPOTMS: 3, MockDecodeDiagnostic: true, CompletionTokens: 4},
	}
	got := summarize(cfg, samples, started.Add(time.Second))
	if got.Success != 6 || got.TPOTMean != 6 || got.TPOTCount != 4 {
		t.Fatalf("overall accounting success=%d Mock TPOT mean/count=%v/%d; want 6 and 6/4 over generated work only", got.Success, got.TPOTMean, got.TPOTCount)
	}
	if got.BackendGenerations != 4 || got.BackendOutputTokens != 27 {
		t.Fatalf("backend work generations=%d output tokens=%d; want 4 and 27", got.BackendGenerations, got.BackendOutputTokens)
	}
	if got.ByCache["HIT"].TPOTCount != 0 || got.ByCache["MERGED"].TPOTCount != 0 {
		t.Fatalf("replay TPOT entered cache buckets: HIT=%+v MERGED=%+v", got.ByCache["HIT"], got.ByCache["MERGED"])
	}
	if got.ByCache["MISS"].TPOTCount != 1 || got.ByCache["DISABLED"].TPOTCount != 1 || got.ByCache["BYPASS"].TPOTCount != 1 || got.ByCache["NONE"].TPOTCount != 1 {
		t.Fatalf("backend-work TPOT denominators: MISS=%+v DISABLED=%+v BYPASS=%+v NONE=%+v", got.ByCache["MISS"], got.ByCache["DISABLED"], got.ByCache["BYPASS"], got.ByCache["NONE"])
	}
	if hasModelDecode(Sample{CacheOutcome: "FUTURE_UNKNOWN", TPOTMS: 9}) {
		t.Fatal("unknown outcome must not be inferred to have model decode work")
	}
}

func TestSummaryRetainsMissingMockDiagnosticCount(t *testing.T) {
	started := time.Now()
	res := summarize(Config{Label: "missing-diagnostic", Duration: time.Second}, []Sample{
		{StatusCode: 200, CacheState: "MISS", CacheOutcome: "MISS", FirstVisibleTTFTMS: 7, CompletionTokens: 4},
	}, started.Add(time.Second))
	if res.ExpectedMockDecode != 1 || res.ObservedMockDecode != 0 {
		t.Fatalf("missing diagnostic silently dropped: expected=%d observed=%d", res.ExpectedMockDecode, res.ObservedMockDecode)
	}
	path := filepath.Join(t.TempDir(), "summary.json")
	if err := writeSummary(res, path); err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var summary struct {
		Audit struct {
			Missing int `json:"mock_diagnostics_missing"`
		} `json:"request_audit"`
		TPOT struct {
			N   int `json:"n"`
			P99 any `json:"p99"`
		} `json:"tpot_ms"`
	}
	if err := json.Unmarshal(b, &summary); err != nil {
		t.Fatal(err)
	}
	if summary.Audit.Missing != 1 || summary.TPOT.N != 0 || summary.TPOT.P99 != nil {
		t.Fatalf("summary must expose missing diagnostics and null TPOT: %+v", summary)
	}
}

func TestSemanticNewPromptsStayCacheable(t *testing.T) {
	card := regexp.MustCompile(`\d{16,19}`)
	ds := buildDataset(Config{DatasetSize: 4, RepeatMode: "semantic"})
	rnd := rand.New(rand.NewSource(1))
	cfg := Config{RepeatMode: "semantic", RepeatRatio: 0, DatasetSize: 4, NegativeShare: -1}
	for i := 0; i < 32; i++ {
		pick := pickPrompt(cfg, ds, rnd)
		if pick.Kind != "new" || pick.RewriteKind != rewriteKindDist {
			t.Fatalf("pick %d = kind %s rewrite %s", i, pick.Kind, pick.RewriteKind)
		}
		if card.MatchString(pick.Prompt) {
			t.Fatalf("semantic new prompt matches the card rule: %s", pick.Prompt)
		}
	}
	exactDS := buildDataset(Config{DatasetSize: 4, RepeatMode: "exact"})
	exact := pickPrompt(Config{RepeatMode: "exact", RepeatRatio: 0, DatasetSize: 4}, exactDS, rand.New(rand.NewSource(1)))
	if exact.Kind != "new" || !card.MatchString(exact.Prompt) {
		t.Fatalf("exact new prompt should keep the legacy numeric suffix: %s", exact.Prompt)
	}
}
