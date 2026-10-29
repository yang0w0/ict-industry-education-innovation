package api

import (
	"testing"
	"time"
)

func TestMissTailSlowestPercentOmitsUnobservedStages(t *testing.T) {
	tail := newMissTail(8, 10*time.Second, 0.25)
	for i, ttft := range []int64{10, 20, 30, 400} {
		sample := missSample{
			OffsetMS: int64(i) * 1000, InputTokens: 100 * (i + 1), OutputTokens: 32,
			Instance: "node-1", Layer: "L3", Reason: "timeout", TTFTMS: ttft, TTFTKnown: true,
			Stages: map[string]missStage{
				"cache_query": {Observed: true, MS: float64(i), Source: "gateway_lookup"},
			},
		}
		tail.add(sample)
	}
	snap := tail.snapshot()
	if snap["samples"].(int) != 4 || snap["slow_samples"].(int) != 1 {
		t.Fatalf("sample accounting: %+v", snap)
	}
	sources := snap["stage_sources"].(map[string]map[string]int)
	if sources["client_dispatch"]["unobserved"] != 4 || sources["cache_query"]["observed"] != 4 {
		t.Fatalf("stage sources must keep real observations and leave the rest unobserved: %+v", sources)
	}
}

func TestFlowAccountKeepsClientCancelApartFromFailure(t *testing.T) {
	s := &Server{}
	s.observeFlow(map[string]any{"status": 200})
	s.observeFlow(map[string]any{"status": 429})
	s.observeFlow(map[string]any{"status": 503})
	s.observeFlow(map[string]any{"status": statusClientClosedRequest, "terminal": "client_canceled"})
	if s.flow.success.Load() != 1 || s.flow.reject429.Load() != 1 || s.flow.timeout503.Load() != 1 || s.flow.client499.Load() != 1 {
		t.Fatalf("flow counts mixed failure classes")
	}
	if s.flow.otherFail.Load() != 0 {
		t.Fatal("client cancel was counted as a backend failure")
	}
}
