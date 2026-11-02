package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"math"
	"testing"
	"time"
)

func verifiedMetricSample() liveSample {
	status, n := 200, 2
	first, last := int64(100_000_000), int64(130_000_000)
	v := 30.
	sum := sha256.Sum256([]byte("ab"))
	digest := hex.EncodeToString(sum[:])
	return liveSample{Index: 1, Granted: true, Complete: true, Status: &status, Class: "success", OutputUnits: 2, UsageObserved: true, OutputUnitsValid: true, FirstContentObserved: true, FirstContentNS: &first, LastContentNS: &last, TokenObservation: &tokenObservation{Profile: tokenObservationProfileVerified, State: "valid", TokenCountSource: "upstream_usage_verified_visible_logprobs", UsageCompletionTokens: &n, VisibleLogprobTokens: 2, ContentBytes: 2, TokenBytes: 2, ContentSHA256: digest, TokenBytesSHA256: digest, ContentEvents: 2, FirstContentEventTokens: 1, TimingBasis: "content_event_receive_estimate", TPOTMS: &v}}
}

func TestRealTPOTRequiresRegisteredProfileAndCompleteByteProof(t *testing.T) {
	s := verifiedMetricSample()
	if v, why := qualifiedTPOT(s, tokenObservationProfileVerified); v == nil || *v != 30 || why != "" {
		t.Fatal("valid request proof rejected")
	}
	for name, mutate := range map[string]func(*liveSample){"no_profile": func(s *liveSample) { s.TokenObservation.Profile = "off" }, "mock": func(s *liveSample) { s.MockWorkUnits = true }, "missing_usage": func(s *liveSample) { s.UsageObserved = false }, "wrong_count": func(s *liveSample) { s.OutputUnits = 3 }, "wrong_hash": func(s *liveSample) { s.TokenObservation.TokenBytesSHA256 = "bad" }, "incomplete": func(s *liveSample) { s.Complete = false }, "one_chunk": func(s *liveSample) { s.TokenObservation.ContentEvents = 1 }, "wrong_clock": func(s *liveSample) { v := 5.; s.TokenObservation.TPOTMS = &v }, "reasoning": func(s *liveSample) {
		s.TokenObservation.State = "unavailable"
		s.TokenObservation.Reason = "reasoning_tokens_present"
	}} {
		t.Run(name, func(t *testing.T) {
			s := verifiedMetricSample()
			mutate(&s)
			if v, why := qualifiedTPOT(s, tokenObservationProfileVerified); v != nil || why == "" {
				t.Fatal("unqualified token metric promoted")
			}
		})
	}
	if v, _ := qualifiedTPOT(verifiedMetricSample(), "off"); v != nil {
		t.Fatal("unknown model enabled real TPOT")
	}
	s = verifiedMetricSample()
	s.TokenObservation.FirstContentEventTokens = 2
	if v, reason := qualifiedTPOT(s, tokenObservationProfileVerified); v != nil || reason != "ambiguous_content_event_tokens" {
		t.Fatal("multiple first-event tokens acquired an earlier unobserved token clock")
	}
}

func TestQualifiedTPOTQuantilesAndObservedCacheLayers(t *testing.T) {
	start := time.Now().UTC()
	terminal := start.Add(time.Second)
	s := verifiedMetricSample()
	s.Terminal = &terminal
	s.Cache = "HIT"
	s.CacheLayer = "L3"
	j := &job{planned: 3, tokenProfile: tokenObservationProfileVerified, control: controlReport{Granted: 3}, samples: map[int]liveSample{}, intervals: map[int]interval{}}
	for i := 1; i <= 3; i++ {
		copy := verifiedMetricSample()
		copy.Index = i
		copy.Terminal = &terminal
		j.samples[i] = copy
	}
	j.samples[2] = s
	unknown := s
	unknown.Index = 3
	unknown.CacheLayer = ""
	j.samples[3] = unknown
	x := metrics(j, start, start.Add(2*time.Second))
	if x.TPOT.Samples != 1 || x.TPOT.P99 == nil || math.Abs(*x.TPOT.P99-30) > 1e-9 || x.TPOTUnavailableReasons["cache_replay"] != 2 || x.CacheHitsByLayer["L3"] != 1 || x.UnknownLayerHits != 1 {
		t.Fatalf("mixed token/cache evidence aggregated incorrectly: %+v", x)
	}
	j.tokenProfile = "off"
	if y := metrics(j, start, start.Add(2*time.Second)); y.TPOT.P99 != nil {
		t.Fatal("profile-off metrics used raw TPOT")
	}
}

func TestManagerConcurrency300UsesNegotiatedCapWithoutChangingBackend(t *testing.T) {
	m := testManager(t)
	q := taskRequest()
	q.Concurrency = 300
	if w := call(t, m, "POST", "/tasks", "legacy-cap-300", q); w.Code != 400 {
		t.Fatal("old 200-cap installation admitted 300")
	}
	m.c.MaxConcurrency = 300
	w := call(t, m, "POST", "/tasks", "new-cap-300", q)
	if w.Code != 201 {
		t.Fatalf("dedicated 300 cap rejected: %s", w.Body.String())
	}
	var task Task
	_ = json.Unmarshal(w.Body.Bytes(), &task)
	if task.Concurrency != 300 || m.c.MaxConcurrency != 300 || q.Mock.MaxInflight != 200 {
		t.Fatal("configured concurrency changed backend capacity")
	}
	q.Concurrency = 301
	if w := call(t, m, "POST", "/tasks", "over-cap-301", q); w.Code != 400 {
		t.Fatal("301 exceeded capability without rejection")
	}
	health := call(t, m, "GET", "/health", "", nil)
	var h struct {
		Max int `json:"max_concurrency"`
	}
	_ = json.Unmarshal(health.Body.Bytes(), &h)
	if h.Max != 300 {
		t.Fatal("capability not advertised")
	}
}

func TestHybridResourceAllowsOnlyDedicatedRegisteredModes(t *testing.T) {
	m := testManager(t)
	m.resource.Mode = "hybrid"
	if !m.resourceAllows("real") || !m.resourceAllows("mock") || m.resourceAllows("replay") {
		t.Fatal("hybrid mode capability wrong")
	}
	m.resource = nil
	if m.resourceAllows("real") || m.resourceAllows("mock") {
		t.Fatal("shared resource bypassed")
	}
}
