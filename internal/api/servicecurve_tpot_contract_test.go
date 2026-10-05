package api

import (
	"math"
	"strconv"
	"testing"

	"maas-smart-gateway/internal/routing"
)

func explicitTimingSample(output int64, msPerOutput float64) routing.PerRequestTimings {
	return routing.PerRequestTimings{
		PredictedN: output, PredictedNOk: true,
		PredictedMS: float64(output-1) * msPerOutput, PredictedMSOk: true,
		PredictedPerTokenMS: msPerOutput, PredictedPerTokenMSOk: true,
	}
}

func TestServiceCurveTrainingTPOTIgnoresSSEAggregation(t *testing.T) {
	for _, output := range []int64{16, 64} {
		const msPerOutput = 8.25
		cases := []struct {
			name   string
			chunks []int
		}{
			{name: "one output per content block", chunks: unitChunks(int(output), 1)},
			{name: "eight outputs per content block", chunks: unitChunks(int(output), 8)},
			{name: "irregular aggregation", chunks: irregularChunks(int(output))},
			{name: "first block contains all output", chunks: []int{int(output)}},
		}
		for _, tc := range cases {
			t.Run(tc.name+"/"+strconv.Itoa(int(output)), func(t *testing.T) {
				if sumInts(tc.chunks) != int(output) {
					t.Fatalf("fixture aggregation sums to %d, want %d", sumInts(tc.chunks), output)
				}
				got := newServiceCurveTPOTSample(explicitTimingSample(output, msPerOutput), true, true, int(output))
				if !got.Valid || math.Abs(got.TPOTMS-msPerOutput) > 1e-12 {
					t.Fatalf("training sample changed with SSE aggregation %v: %+v", tc.chunks, got)
				}
				wantWindow := msPerOutput * float64(output-1)
				if math.Abs(got.DecodeMS-wantWindow) > 1e-12 || got.DecodeMS/float64(got.Output-1) != got.TPOTMS {
					t.Fatalf("time/output ledger does not reconcile: sample=%+v want window %.3fms", got, wantWindow)
				}
			})
		}
	}
}

func TestServiceCurveTrainingTPOTAvailabilityAndExclusions(t *testing.T) {
	validTiming := explicitTimingSample(16, 5)
	tests := []struct {
		name       string
		timings    routing.PerRequestTimings
		known      bool
		usageSeen  bool
		usage      int
		wantReason string
		wantValid  bool
	}{
		{name: "backend timing supports absent usage", timings: validTiming, known: true, wantValid: true, wantReason: "ok"},
		{name: "missing usage and timing unavailable", wantReason: "backend_timing_unavailable"},
		{name: "timing output missing", timings: routing.PerRequestTimings{PredictedPerTokenMS: 5, PredictedPerTokenMSOk: true}, known: true, wantReason: "backend_timing_or_output_missing"},
		{name: "first SSE block already has all output", timings: validTiming, known: true, usageSeen: true, usage: 16, wantValid: true, wantReason: "ok"},
		{name: "usage and backend count disagree", timings: validTiming, known: true, usageSeen: true, usage: 15, wantReason: "output_units_mismatch"},
		{name: "present usage with zero output disagrees with backend timing", timings: validTiming, known: true, usageSeen: true, usage: 0, wantReason: "output_units_mismatch"},
		{name: "backend total window disagrees with per-output time", timings: func() routing.PerRequestTimings { x := validTiming; x.PredictedMS *= 1.2; return x }(), known: true, usageSeen: true, usage: 16, wantReason: "backend_timing_window_mismatch"},
		{name: "one output avoids zero divisor", timings: explicitTimingSample(1, 5), known: true, usageSeen: true, usage: 1, wantReason: "output_units_le_1"},
		{name: "zero backend timing unavailable", timings: explicitTimingSample(16, 0), known: true, usageSeen: true, usage: 16, wantReason: "backend_timing_invalid"},
		{name: "nonfinite backend timing unavailable", timings: explicitTimingSample(16, math.NaN()), known: true, usageSeen: true, usage: 16, wantReason: "backend_timing_invalid"},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			got := newServiceCurveTPOTSample(tc.timings, tc.known, tc.usageSeen, tc.usage)
			if got.Valid != tc.wantValid || got.Reason != tc.wantReason {
				t.Fatalf("sample=%+v; want valid=%v reason=%q", got, tc.wantValid, tc.wantReason)
			}
			if !got.Valid && got.TPOTMS != 0 {
				t.Fatalf("unavailable sample must not publish a numeric speed: %+v", got)
			}
		})
	}
}

func TestServiceCurveTrainingUnavailableForReplayCancelAndIncomplete(t *testing.T) {
	tests := []struct {
		name                     string
		stream, complete, cancel bool
		cacheReplay              bool
		want                     string
	}{
		{name: "cache replay", stream: true, cacheReplay: true, want: "cache_replay"},
		{name: "client cancellation", stream: true, cancel: true, want: "client_canceled"},
		{name: "incomplete stream", stream: true, want: "incomplete_stream"},
		{name: "nonstream", want: "not_streaming"},
		{name: "complete stream without timing", stream: true, complete: true, want: "backend_timing_unavailable"},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			if got := serviceCurveTPOTUnavailableReason(tc.stream, tc.complete, tc.cancel, tc.cacheReplay); got != tc.want {
				t.Fatalf("reason=%q; want %q", got, tc.want)
			}
		})
	}

	fields := map[string]any{"stream": true, "cache_status": "MERGED"}
	(&Server{}).finalizeServiceCurveTPOT(fields)
	if fields["service_curve_tpot_valid"] != false || fields["service_curve_tpot_exclusion_reason"] != "cache_replay" {
		t.Fatalf("cache replay entered the training sample: %#v", fields)
	}
}

func TestMockDiagnosticTrainingContract(t *testing.T) {
	valid := []byte(`{"mock_diagnostic":{"contract":"mock_decode_v1","generation_complete":true,"decode_wall_ms":120,"output_work_units":16,"output_work_unit":"mock_output_work_unit"}}`)
	sample := newMockDiagnosticTPOTSample(valid, true, 16)
	if !sample.Valid || sample.TPOTMS != 7.5 || sample.DecodeMS != 120 || sample.Output != 16 ||
		sample.Source != "response.mock_diagnostic.decode_wall_ms" || sample.Unit != "ms/mock_output_work_unit" {
		t.Fatalf("valid Mock diagnostic must retain measured value, explicit source and unit: %+v", sample)
	}
	for name, tc := range map[string]struct {
		payload []byte
		usage   int
	}{
		"not-complete":   {[]byte(`{"mock_diagnostic":{"contract":"mock_decode_v1","generation_complete":false,"decode_wall_ms":120,"output_work_units":16,"output_work_unit":"mock_output_work_unit"}}`), 16},
		"wrong-unit":     {[]byte(`{"mock_diagnostic":{"contract":"mock_decode_v1","generation_complete":true,"decode_wall_ms":120,"output_work_units":16,"output_work_unit":"token"}}`), 16},
		"count-mismatch": {valid, 15},
	} {
		t.Run(name, func(t *testing.T) {
			got := newMockDiagnosticTPOTSample(tc.payload, true, tc.usage)
			if got.Valid || got.TPOTMS != 0 {
				t.Fatalf("invalid Mock diagnostic must not train or publish a zero speed: %+v", got)
			}
		})
	}
}

func unitChunks(total, size int) []int {
	var out []int
	for total > 0 {
		n := size
		if n > total {
			n = total
		}
		out = append(out, n)
		total -= n
	}
	return out
}

func irregularChunks(total int) []int {
	pattern := []int{3, 1, 8, 2, 7, 4, 5, 6}
	var out []int
	for i := 0; total > 0; i++ {
		n := pattern[i%len(pattern)]
		if n > total {
			n = total
		}
		out = append(out, n)
		total -= n
	}
	return out
}

func sumInts(values []int) int {
	total := 0
	for _, value := range values {
		total += value
	}
	return total
}
