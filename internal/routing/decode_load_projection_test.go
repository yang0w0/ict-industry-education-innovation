// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 服务曲线 decode 负载单位与受控公式切换的回归测试。
// 允许修改: 本文件、internal/routing/ 下的文件。
// 接口文档: docs/interfaces/routing.md
// ---

package routing

import (
	"math"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

func projectionFixture(t *testing.T, mode string, backlog, activeStreams float64) (registry.InstanceView, ServiceCell, registry.ClusterStats, Config) {
	t.Helper()
	reg := buildRegistry(t, 32768, "node")
	views := reg.Instances("m1")
	if len(views) != 1 {
		t.Fatalf("expected one fixture instance, got %d", len(views))
	}
	cfg := DefaultConfig()
	cfg.ServiceCurve.DecodeLoadMode = mode
	cell := ServiceCell{
		BaselinePureDecodeTPOTMS:       8,
		PurePrefillMSPerToken:          0.1,
		InflightOutputTokens:           backlog,
		ActiveDecodeStreams:            activeStreams,
		KneeConcurrency:                2,
		KneeSource:                     "estimated",
		AmplificationSlope:             0.08,
		legacyInflightOutputTokens:     backlog,
		outputOnlyInflightOutputTokens: backlog,
	}
	return views[0], cell, reg.Stats("m1"), cfg
}

func projectFixture(v registry.InstanceView, cell ServiceCell, stats registry.ClusterStats, cfg Config, prompt, expected, margin int) serviceProjection {
	work := prompt + expected + margin
	return (&Scheduler{}).projectService(v, stats, cell, true, prompt, expected, work, 0, 0, cfg)
}

func TestDecodeLoadOutputOnlyIsUnaffectedByPromptAndSafetyMargin(t *testing.T) {
	view, cell, stats, cfg := projectionFixture(t, DecodeLoadOutputOnly, 0, 0)
	shortPrompt := projectFixture(view, cell, stats, cfg, 100, 16, 128)
	longPrompt := projectFixture(view, cell, stats, cfg, 1000, 16, 512)

	if shortPrompt.ProjectedLoad != 16 || longPrompt.ProjectedLoad != 16 {
		t.Fatalf("output-only decode load must contain only expected output: short=%v long=%v", shortPrompt.ProjectedLoad, longPrompt.ProjectedLoad)
	}
	if shortPrompt.Amplification != longPrompt.Amplification || shortPrompt.PredictedTPOTMS != longPrompt.PredictedTPOTMS {
		t.Fatalf("prompt/safety margin must not directly amplify decode TPOT: short amp/pred=%v/%v long=%v/%v", shortPrompt.Amplification, shortPrompt.PredictedTPOTMS, longPrompt.Amplification, longPrompt.PredictedTPOTMS)
	}
	if longPrompt.PredictedTTFTMS <= shortPrompt.PredictedTTFTMS {
		t.Fatalf("prompt input must remain in prefill/TTFT prediction: short=%v long=%v", shortPrompt.PredictedTTFTMS, longPrompt.PredictedTTFTMS)
	}
}

func TestDecodeLoadShadowComparisonDoesNotChangeScoring(t *testing.T) {
	view, cell, stats, cfg := projectionFixture(t, "", 0, 0)
	legacy := projectFixture(view, cell, stats, cfg, 100, 16, 128)
	cfg.ServiceCurve.DecodeLoadMode = DecodeLoadShadow
	shadow := projectFixture(view, cell, stats, cfg, 100, 16, 128)
	if shadow.DecodeLoadComparison == nil {
		t.Fatal("shadow mode must expose paired diagnostic calculations")
	}
	if legacy.ProjectedLoad != shadow.ProjectedLoad || legacy.Amplification != shadow.Amplification || legacy.PredictedTPOTMS != shadow.PredictedTPOTMS {
		t.Fatalf("shadow calculation changed the selected formula: legacy=%+v shadow=%+v", legacy, shadow)
	}
	if shadow.DecodeLoadComparison.LegacyLoad != 244 || shadow.DecodeLoadComparison.OutputOnlyLoad != 16 {
		t.Fatalf("paired load diagnostics have wrong units: %+v", shadow.DecodeLoadComparison)
	}
	if shadow.DecodeLoadComparison.OutputOnlyAmplification != 1 || shadow.DecodeLoadComparison.LegacyAmplification <= 1 {
		t.Fatalf("paired amplification should isolate prompt/safety pollution: %+v", shadow.DecodeLoadComparison)
	}
}

func TestDecodeLoadModesMatchFrozenHistoricalAndCorrectedWindowViews(t *testing.T) {
	view, cell, stats, cfg := projectionFixture(t, DecodeLoadLegacy, 0, 0)
	// Frozen HEAD formula: completion / (prompt + completion) = 16/116.
	// Corrected WorkTicket formula: min(completion, expected) /
	// (prompt + expected + safety) = 16/292.
	legacyShare, outputShare := serviceObservationLegacyOutputShare(ServiceObservation{
		PromptTokens: 100, CompletionTokens: 16, ExpectedOutput: 64,
	}), serviceObservationOutputShare(ServiceObservation{
		PromptTokens: 100, CompletionTokens: 16, ExpectedOutput: 64,
	}, 128)
	if math.Abs(legacyShare-16.0/116.0) > 1e-12 || math.Abs(outputShare-16.0/292.0) > 1e-12 {
		t.Fatalf("share calculations no longer match frozen and corrected units: legacy=%v output_only=%v", legacyShare, outputShare)
	}
	cell.legacyInflightOutputTokens = 414     // round(3000 * 16/116)
	cell.outputOnlyInflightOutputTokens = 164 // round(3000 * 16/292)
	cell.InflightOutputTokens = cell.legacyInflightOutputTokens
	cell.LegacyOutputShare = 16.0 / 116.0
	cell.OutputOnlyOutputShare = 16.0 / 292.0
	cell.ActiveDecodeStreams = 2
	view.Signals.TokensInflight = 3000

	legacy := projectFixture(view, cell, stats, cfg, 100, 16, 128)
	cfg.ServiceCurve.DecodeLoadMode = DecodeLoadShadow
	shadow := projectFixture(view, cell, stats, cfg, 100, 16, 128)
	cfg.ServiceCurve.DecodeLoadMode = DecodeLoadOutputOnly
	outputOnly := projectFixture(view, cell, stats, cfg, 100, 16, 128)

	if legacy.ProjectedLoad != 658 || shadow.ProjectedLoad != legacy.ProjectedLoad || shadow.PredictedTPOTMS != legacy.PredictedTPOTMS {
		t.Fatalf("legacy/shadow must keep the frozen historical projected load and selected score: legacy=%+v shadow=%+v", legacy, shadow)
	}
	if outputOnly.ProjectedLoad != 180 || outputOnly.BacklogTokens != 164 {
		t.Fatalf("output_only must use the corrected output-reservation history and current output only: %+v", outputOnly)
	}
	comparison := shadow.DecodeLoadComparison
	if comparison == nil || comparison.LegacyLoad != 658 || comparison.OutputOnlyLoad != 180 ||
		comparison.LegacyBacklogOutputUnits != 414 || comparison.OutputOnlyBacklogOutputUnits != 164 ||
		comparison.LegacyTokensPerStream != 207 || comparison.OutputOnlyTokensPerStream != 82 {
		t.Fatalf("shadow must compare both projections from the same single history sample: %+v", comparison)
	}
	if shadow.ProjectedStreams != legacy.ProjectedStreams || shadow.BaseTPOTMS != legacy.BaseTPOTMS ||
		shadow.DecodeLoadComparison.OutputOnlyTPOTMS != outputOnly.PredictedTPOTMS {
		t.Fatalf("shadow must leave all scoring/training inputs intact while matching output_only diagnostic: legacy=%+v shadow=%+v output=%+v", legacy, shadow, outputOnly)
	}
}

func TestDecodeOutputBacklogRetainsAmplificationRule(t *testing.T) {
	view, emptyCell, stats, cfg := projectionFixture(t, DecodeLoadOutputOnly, 0, 0)
	busyCell := emptyCell
	busyCell.InflightOutputTokens = 48
	busyCell.OutputOnlyOutputShare = 0.016
	busyCell.ActiveDecodeStreams = 3
	view.Signals.TokensInflight = 3000
	empty := projectFixture(view, emptyCell, stats, cfg, 100, 16, 128)
	busy := projectFixture(view, busyCell, stats, cfg, 100, 16, 128)
	if empty.Amplification != 1 {
		t.Fatalf("empty output backlog should remain at baseline amp 1, got %v", empty.Amplification)
	}
	if busy.ProjectedLoad != 64 || busy.Amplification <= empty.Amplification {
		t.Fatalf("output backlog must affect output-only amplification: load=%v amp=%v baseline=%v", busy.ProjectedLoad, busy.Amplification, empty.Amplification)
	}
}

func TestProjectionUsesFreshGatewayAndBackendPendingWork(t *testing.T) {
	view, cell, stats, cfg := projectionFixture(t, DecodeLoadOutputOnly, 0, 0)
	view.Signals.Concurrency = 5
	view.Signals.ActiveDecode = 2
	view.Signals.QueueDepth = 4
	view.Signals.QueueDepthVal = true
	view.Signals.MetricsScrapedAt = time.Now()
	view.CapturedAt = time.Now()
	queued := projectFixture(view, cell, stats, cfg, 100, 16, 128)
	view.Signals.QueueDepth = 100 // stale backend data must not affect the estimate.
	view.Signals.MetricsScrapedAt = time.Now().Add(-stalenessFull - time.Second)
	stale := projectFixture(view, cell, stats, cfg, 100, 16, 128)
	if queued.ProjectedStreams != 7 { // active 2 + max(gateway pending 3, fresh backend queue 4) + new request
		t.Fatalf("fresh backend queue must cover requests not yet in decode: got streams=%v", queued.ProjectedStreams)
	}
	if stale.ProjectedStreams != 6 { // active 2 + live gateway pending 3 + new request
		t.Fatalf("stale backend queue must be ignored in favor of the gateway ledger: got streams=%v", stale.ProjectedStreams)
	}
}

func TestLegacyTTFTQueueProjectionIncludesPendingWithoutChangingDecodeProjection(t *testing.T) {
	view, cell, stats, cfg := projectionFixture(t, DecodeLoadLegacy, 0, 0)
	view.Signals.Concurrency = 2
	view.Signals.ActiveDecode = 2
	withoutPending := projectFixture(view, cell, stats, cfg, 100, 16, 128)

	view.Signals.Concurrency = 5
	view.Signals.QueueDepth = 4
	view.Signals.QueueDepthVal = true
	view.Signals.MetricsScrapedAt = time.Now()
	view.CapturedAt = time.Now()
	withPending := projectFixture(view, cell, stats, cfg, 100, 16, 128)

	if withPending.ProjectedStreams != withoutPending.ProjectedStreams {
		t.Fatalf("the legacy decode projection must remain unchanged: without=%v with=%v", withoutPending.ProjectedStreams, withPending.ProjectedStreams)
	}
	if withPending.ProjectedLoad != withoutPending.ProjectedLoad || withPending.PredictedTPOTMS != withoutPending.PredictedTPOTMS {
		t.Fatalf("pending TTFT signal must not change legacy decode load or TPOT: load %v→%v TPOT %v→%v", withoutPending.ProjectedLoad, withPending.ProjectedLoad, withoutPending.PredictedTPOTMS, withPending.PredictedTPOTMS)
	}
	if withPending.PrefillQueueWaitMS <= withoutPending.PrefillQueueWaitMS {
		t.Fatalf("fresh pending requests must increase only the TTFT queue estimate: without=%v with=%v", withoutPending.PrefillQueueWaitMS, withPending.PrefillQueueWaitMS)
	}
}

func TestInflightOutputBacklogShareUsesReservationUnits(t *testing.T) {
	s, reg := serviceSched(t, func(cfg *Config) {
		cfg.ContextSafetyMarginTokens = 128
		cfg.ServiceCurve.DecodeLoadMode = DecodeLoadOutputOnly
	})
	reserved := reg.Get("fast").BeginWork(100 + 64 + 128)
	reserved.StartDecode()
	defer reserved.Finish()

	s.ObserveDecode(ServiceObservation{
		InstanceID:       "fast",
		Class:            OutputClassShort,
		PromptTokens:     100,
		ExpectedOutput:   64,
		CompletionTokens: 32,
		DecodeMS:         256,
		TPOTPureMS:       8,
		TPOTValid:        true,
	})
	cell, ok := s.ServiceCellFor("fast", OutputClassShort)
	if !ok {
		t.Fatal("expected a service cell")
	}
	if math.Abs(cell.InflightOutputTokens-32) > 1e-9 {
		t.Fatalf("output backlog estimate must allocate only completed-output share of the same prompt+output+safety reservation; got %v want 32", cell.InflightOutputTokens)
	}
}

func TestServiceWindowStoresBothSharesOnceAndModeSwitchDoesNotRetrain(t *testing.T) {
	for _, tc := range []struct {
		name       string
		class      OutputClass
		expected   int
		completion int
	}{
		{name: "16-output-short", class: OutputClassShort, expected: 16, completion: 16},
		{name: "64-output-medium", class: OutputClassMedium, expected: 64, completion: 32},
	} {
		t.Run(tc.name, func(t *testing.T) {
			s, reg := serviceSched(t, func(cfg *Config) { cfg.ContextSafetyMarginTokens = 128 })
			reserved := reg.Get("fast").BeginWork(int64(100 + tc.expected + 128))
			reserved.StartDecode()
			defer reserved.Finish()
			s.ObserveDecode(ServiceObservation{
				InstanceID: "fast", Class: tc.class, PromptTokens: 100,
				ExpectedOutput: tc.expected, CompletionTokens: int64(tc.completion), TTFTMS: 120,
				TPOTPureMS: 8, TPOTValid: true,
			})
			legacyCell, ok := s.ServiceCellFor("fast", tc.class)
			if !ok || legacyCell.Samples != 1 || legacyCell.TPOTSamples != 1 {
				t.Fatalf("expected exactly one historical observation: %+v, ok=%v", legacyCell, ok)
			}
			wantLegacy := float64(100+tc.expected+128) * (float64(tc.completion) / float64(100+tc.completion))
			if math.Abs(legacyCell.InflightOutputTokens-wantLegacy) > 1e-9 {
				t.Fatalf("default legacy view must match frozen completion/(prompt+completion) for output tier: got %v want %v", legacyCell.InflightOutputTokens, wantLegacy)
			}
			s.mu.Lock()
			s.cfg.ServiceCurve.DecodeLoadMode = DecodeLoadShadow
			s.mu.Unlock()
			shadowCell, _ := s.ServiceCellFor("fast", tc.class)
			s.mu.Lock()
			s.cfg.ServiceCurve.DecodeLoadMode = DecodeLoadOutputOnly
			s.mu.Unlock()
			outputCell, _ := s.ServiceCellFor("fast", tc.class)
			if shadowCell.Samples != 1 || shadowCell.TPOTSamples != 1 || outputCell.Samples != 1 || outputCell.TPOTSamples != 1 {
				t.Fatalf("reading and switching formulas must not add/retrain observations: shadow=%+v output=%+v", shadowCell, outputCell)
			}
			if math.Abs(outputCell.InflightOutputTokens-float64(tc.completion)) > 1e-9 {
				t.Fatalf("output_only must expose corrected prompt+expected+safety share: got %v want %d", outputCell.InflightOutputTokens, tc.completion)
			}
		})
	}
}

func TestDecodeLoadMissingTelemetryAndBoundaryInputsStayFinite(t *testing.T) {
	view, cell, stats, cfg := projectionFixture(t, DecodeLoadOutputOnly, 0, 0)
	cell.InflightOutputTokens = math.NaN()
	cell.ActiveDecodeStreams = 0
	cell.KneeConcurrency = math.Inf(1)
	cell.AmplificationSlope = math.NaN()
	for _, tc := range []struct {
		name                     string
		prompt, expected, margin int
	}{
		{name: "negative", prompt: -1, expected: -1, margin: -1},
		{name: "zero", prompt: 0, expected: 0, margin: 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			got := projectFixture(view, cell, stats, cfg, tc.prompt, tc.expected, tc.margin)
			for name, value := range map[string]float64{
				"load": got.ProjectedLoad, "amplification": got.Amplification,
				"base": got.BaseTPOTMS, "prediction": got.PredictedTPOTMS,
				"ttft": got.PredictedTTFTMS,
			} {
				if math.IsNaN(value) || math.IsInf(value, 0) || value < 0 {
					t.Errorf("%s must remain finite and non-negative, got %v", name, value)
				}
			}
		})
	}

	missing := (&Scheduler{}).projectService(view, stats, ServiceCell{}, false, 0, 0, 0, 0, 0, cfg)
	if missing.PredictionValid || missing.PredictedTPOTMS != 0 || math.IsNaN(missing.PredictedTPOTMS) {
		t.Fatalf("missing TPOT telemetry must stay invalid without NaN: %+v", missing)
	}
}

func TestOutputOnlyKeepsPromptContextCapacityFilter(t *testing.T) {
	reg := buildRegistry(t, 32768, "node")
	s := newSchedWith(t, reg, 30000, func(cfg *Config) {
		cfg.Strategy = StrategyServiceCurve
		cfg.ServiceCurve.DecodeLoadMode = DecodeLoadOutputOnly
		cfg.ContextHardRatio = 0.90
	})
	_, dec, _, err := s.Pick("m1", nil)
	if err == nil || dec == nil {
		t.Fatalf("prompt plus context safety must still fail capacity admission; decision=%+v err=%v", dec, err)
	}
	found := false
	for _, rejected := range dec.Rejected {
		if rejected.Reason == ReasonContextFull {
			found = true
		}
	}
	if !found {
		t.Fatalf("output-only decode scoring must preserve context-capacity rejection: %+v", dec.Rejected)
	}
}
