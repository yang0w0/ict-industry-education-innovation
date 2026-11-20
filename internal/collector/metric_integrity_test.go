package collector

import (
	"context"
	"errors"
	"io"
	"math"
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
)

func TestOversizedMetricsDoesNotPublishTruncatedPrefix(t *testing.T) {
	const metric = "vllm:num_requests_running 7\n"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_, _ = io.WriteString(w, metric+strings.Repeat("x", 64))
	}))
	defer server.Close()
	cfg := DefaultConfig()
	cfg.MaxMetricsBytes = int64(len(metric))
	c := New(cfg, nil, registry.BreakerConfig{}, nil)
	inst := &registry.Instance{ID: "node", Model: "model", URL: server.URL}
	inst.UpdateMetrics(registry.BackendMetrics{Running: registry.Some(int64(42))})
	c.scrapeOne(context.Background(), inst.Snapshot(), inst)
	got := inst.Snapshot().Signals
	if got.BackendRunningVal || got.BackendRunning != 42 {
		t.Fatalf("truncated scrape replaced old metric: value=%d valid=%v", got.BackendRunning, got.BackendRunningVal)
	}
}

type failingSidecarTransport struct{}

func (failingSidecarTransport) RoundTrip(*http.Request) (*http.Response, error) {
	return &http.Response{StatusCode: http.StatusOK, Body: failingSidecarBody{}, Header: make(http.Header)}, nil
}

type failingSidecarBody struct{}

func (failingSidecarBody) Read(p []byte) (int, error) {
	return copy(p, "25"), errors.New("injected response read failure")
}
func (failingSidecarBody) Close() error { return nil }

func TestSidecarDoesNotAcceptPrefixAfterReadFailure(t *testing.T) {
	a := NVMLSidecarAdapter{Client: &http.Client{Transport: failingSidecarTransport{}, Timeout: time.Second}}
	if got, err := a.scrapeGPU(context.Background(), "http://example.invalid/metrics"); err == nil {
		t.Fatalf("failed body accepted as GPU sample: %v", got)
	}
}

func TestGPUUsageRejectsNonFiniteValues(t *testing.T) {
	for _, body := range []string{"NaN", "+Inf", `{"gpu_usage":"NaN"}`, "DCGM_FI_DEV_GPU_UTIL NaN\n"} {
		if got, err := ParseGPUUsage(body); err == nil {
			t.Fatalf("non-finite body %q accepted as %v", body, got)
		}
	}
}

func TestVLLMCountSamplesMustFitNonnegativeIntegers(t *testing.T) {
	body := "vllm:gpu_cache_usage_perc 0.5\n" +
		"vllm:num_requests_running 1e100\n" +
		"vllm:num_requests_waiting -1\n" +
		"vllm:num_decoding_tokens 3.5\n"
	out, err := (VLLMAdapter{}).Scrape(context.Background(), testView(), body)
	if err != nil {
		t.Fatal(err)
	}
	if out.Running.Valid || out.Waiting.Valid || out.DecodeQueue.Valid || out.DecodingTokens.Valid {
		t.Fatalf("invalid counts advertised as known: %+v", out)
	}
}

func TestCollectorPublishesVLLMInterTokenLatencyDelta(t *testing.T) {
	// Two archived scrapes from the same vLLM 0.19.1 engine.
	const before = `vllm:inter_token_latency_seconds_count{engine="0",model_name="Qwen3.6-27B-GPTQ-Int4"} 95148.0
vllm:inter_token_latency_seconds_sum{engine="0",model_name="Qwen3.6-27B-GPTQ-Int4"} 5231.266424641013
`
	const after = `vllm:inter_token_latency_seconds_count{engine="0",model_name="Qwen3.6-27B-GPTQ-Int4"} 103810.0
vllm:inter_token_latency_seconds_sum{engine="0",model_name="Qwen3.6-27B-GPTQ-Int4"} 5555.274170499295
`
	var scrapes atomic.Int64
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		body := before
		if scrapes.Add(1) > 1 {
			body = after
		}
		_, _ = io.WriteString(w, body)
	}))
	defer server.Close()

	c := New(DefaultConfig(), nil, registry.BreakerConfig{}, nil)
	inst := &registry.Instance{ID: "gpu0", Model: "model", URL: server.URL}
	c.SetModelName(inst.ID, "Qwen3.6-27B-GPTQ-Int4")
	c.scrapeOne(context.Background(), inst.Snapshot(), inst)
	if inst.Snapshot().Signals.BackendTPOTMSVal {
		t.Fatal("first scrape should establish the TPOT baseline")
	}
	c.scrapeOne(context.Background(), inst.Snapshot(), inst)
	got := inst.Snapshot().Signals
	if !got.BackendTPOTMSVal || math.Abs(got.BackendTPOTMS-37.4056506417) > 1e-8 {
		t.Fatalf("backend TPOT = %v ms (valid=%v), want 37.4056506417 ms", got.BackendTPOTMS, got.BackendTPOTMSVal)
	}
}

func TestCollectorDoesNotFollowBackendRedirects(t *testing.T) {
	var redirected atomic.Int64
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		redirected.Add(1)
		_, _ = io.WriteString(w, "vllm:num_requests_running 1\n")
	}))
	defer target.Close()
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, target.URL, http.StatusFound)
	}))
	defer server.Close()
	c := New(DefaultConfig(), nil, registry.BreakerConfig{}, nil)
	inst := &registry.Instance{ID: "node", Model: "model", URL: server.URL}
	c.scrapeOne(context.Background(), inst.Snapshot(), inst)
	c.probeOne(context.Background(), inst.Snapshot(), inst)
	if got := redirected.Load(); got != 0 {
		t.Fatalf("collector followed %d redirects outside the configured endpoint", got)
	}
}

func TestMetricsUsesItsOwnTimeoutBudget(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		time.Sleep(40 * time.Millisecond)
		_, _ = io.WriteString(w, "vllm:num_requests_running 7\n")
	}))
	defer server.Close()
	cfg := DefaultConfig()
	cfg.HealthTimeout = 10 * time.Millisecond
	cfg.MetricsTimeout = 2 * time.Second
	c := New(cfg, nil, registry.BreakerConfig{}, nil)
	inst := &registry.Instance{ID: "node", Model: "model", URL: server.URL}
	c.scrapeOne(context.Background(), inst.Snapshot(), inst)
	got := inst.Snapshot().Signals
	if !got.BackendRunningVal || got.BackendRunning != 7 {
		t.Fatalf("short health timeout cut off metrics operation: %+v", got)
	}
}

type metricsRoundTripFunc func(*http.Request) (*http.Response, error)

func (f metricsRoundTripFunc) RoundTrip(req *http.Request) (*http.Response, error) {
	return f(req)
}

func TestSidecarSharesMetricsDeadlineAndPreservesPrimaryFields(t *testing.T) {
	const (
		primaryURL = "http://backend.invalid"
		sidecarURL = "http://sidecar.invalid/metrics"
		metrics    = "vllm:num_requests_running 7\n" +
			"vllm:num_requests_waiting 3\n" +
			"vllm:kv_cache_usage_perc 0.25\n"
	)
	cfg := DefaultConfig()
	cfg.MetricsTimeout = 50 * time.Millisecond
	c := New(cfg, nil, registry.BreakerConfig{}, nil)
	inst := &registry.Instance{ID: "node", Model: "model", URL: primaryURL}
	inst.UpdateMetrics(registry.BackendMetrics{GPUUsage: registry.Some(0.75)})
	c.SetMetricsSource(inst.ID, AdapterNVMLSidecar, sidecarURL)

	var primaryDeadline time.Time
	var sidecarCalled bool
	c.client.Transport = metricsRoundTripFunc(func(req *http.Request) (*http.Response, error) {
		deadline, ok := req.Context().Deadline()
		if !ok {
			t.Fatalf("metrics request to %s has no deadline", req.URL)
		}
		switch req.URL.String() {
		case primaryURL + cfg.MetricsPath:
			primaryDeadline = deadline
			return &http.Response{
				StatusCode: http.StatusOK,
				Body:       io.NopCloser(strings.NewReader(metrics)),
			}, nil
		case sidecarURL:
			sidecarCalled = true
			if !deadline.Equal(primaryDeadline) {
				t.Fatalf("sidecar has a different deadline: primary=%v sidecar=%v", primaryDeadline, deadline)
			}
			<-req.Context().Done()
			err := req.Context().Err()
			if !errors.Is(err, context.DeadlineExceeded) {
				t.Fatalf("sidecar context ended with %v", err)
			}
			return nil, err
		default:
			t.Fatalf("unexpected metrics URL %s", req.URL)
			return nil, nil
		}
	})

	c.scrapeOne(context.Background(), inst.Snapshot(), inst)
	got := inst.Snapshot().Signals
	if !sidecarCalled || !got.BackendRunningVal || got.BackendRunning != 7 ||
		!got.QueueDepthVal || got.QueueDepth != 3 || !got.KVCacheUsageVal || got.KVCacheUsage != 0.25 {
		t.Fatalf("sidecar timeout lost primary fields: sidecar called=%t, signals=%+v", sidecarCalled, got)
	}
	if got.GPUValid || got.GPUUsage != 0.75 {
		t.Fatalf("sidecar timeout left a valid GPU sample or replaced the last value: value=%v valid=%t", got.GPUUsage, got.GPUValid)
	}
}

func TestMetricsSourceFollowsReloadAndManualOverrides(t *testing.T) {
	const (
		primary = "http://backend.invalid"
		first   = "http://first.invalid/metrics"
		second  = "http://second.invalid/metrics"
	)
	model := config.ModelConfig{Name: "model", BackendModel: "backend", MaxContext: 4096}
	r := registry.New(&config.Config{}, registry.Options{})
	c := New(DefaultConfig(), r, registry.BreakerConfig{}, nil)
	var sidecars []string
	c.client.Transport = metricsRoundTripFunc(func(req *http.Request) (*http.Response, error) {
		var body string
		switch req.URL.String() {
		case primary + "/metrics":
			body = "vllm:num_requests_running{model_name=\"backend\"} 3\nllamacpp:requests_processing 7\n"
		case first:
			sidecars = append(sidecars, first)
			body = "31"
		case second:
			sidecars = append(sidecars, second)
			body = "62"
		default:
			t.Fatalf("unexpected URL %s", req.URL)
		}
		return &http.Response{StatusCode: http.StatusOK, Body: io.NopCloser(strings.NewReader(body))}, nil
	})

	scrape := func(adapter, url string, running int64, gpu float64, calls ...string) {
		t.Helper()
		model.Endpoints = []config.EndpointConfig{{ID: "node", URL: primary, MetricsAdapter: adapter, MetricsSidecarURL: url}}
		r.ApplyTopology([]config.ModelConfig{model})
		inst := r.Get("node")
		sidecars = nil
		c.scrapeOne(context.Background(), inst.Snapshot(), inst)
		got := inst.Snapshot().Signals
		if !slices.Equal(sidecars, calls) || !got.BackendRunningVal || got.BackendRunning != running ||
			got.GPUValid != (gpu > 0) || (gpu > 0 && got.GPUUsage != gpu) {
			t.Fatalf("adapter=%s sidecar=%s: got sidecar calls=%v, signals=%+v", adapter, url, sidecars, got)
		}
	}
	scrape(AdapterVLLM, "", 3, 0)
	scrape(AdapterNVMLSidecar, first, 3, 0.31, first)
	scrape(AdapterNVMLSidecar, second, 3, 0.62, second)
	scrape(AdapterLlamaCpp, "", 7, 0)
	c.SetMetricsSource("node", AdapterNVMLSidecar, first)
	scrape(AdapterLlamaCpp, "", 3, 0.31, first)
}

func TestMetricsResponseFromPreviousSidecarIsNotPublishedAfterReload(t *testing.T) {
	const (
		primary = "http://backend.invalid"
		oldURL  = "http://old.invalid/metrics"
		newURL  = "http://new.invalid/metrics"
	)
	model := config.ModelConfig{Name: "model", BackendModel: "backend", MaxContext: 4096,
		Endpoints: []config.EndpointConfig{{ID: "node", URL: primary, MetricsAdapter: AdapterNVMLSidecar, MetricsSidecarURL: oldURL}}}
	r := registry.New(&config.Config{Models: []config.ModelConfig{model}}, registry.Options{CapacityObserverEnabled: true})
	c := New(DefaultConfig(), r, registry.BreakerConfig{}, nil)
	inst := r.Get("node")
	initial := inst.Snapshot().BeginCapacityScrape()
	initial.Received()
	inst.UpdateMetricsObserved(registry.BackendMetrics{
		Running: registry.Some(int64(9)), Waiting: registry.Some(int64(1)), GPUUsage: registry.Some(0.21),
	}, initial)
	before := inst.Snapshot()
	c.client.Transport = metricsRoundTripFunc(func(req *http.Request) (*http.Response, error) {
		var body string
		switch req.URL.String() {
		case primary + "/metrics":
			body = "vllm:num_requests_running{model_name=\"backend\"} 3\n"
		case oldURL:
			reloaded := model
			reloaded.Endpoints = slices.Clone(model.Endpoints)
			reloaded.Endpoints[0].MetricsSidecarURL = newURL
			r.ApplyTopology([]config.ModelConfig{reloaded})
			body = "31"
		case newURL:
			body = "62"
		default:
			t.Fatalf("unexpected URL %s", req.URL)
		}
		return &http.Response{StatusCode: http.StatusOK, Body: io.NopCloser(strings.NewReader(body))}, nil
	})

	c.scrapeOne(context.Background(), before, inst)
	after := inst.Snapshot()
	got := after.Signals
	if !got.BackendRunningVal || got.BackendRunning != 9 || !got.GPUValid || got.GPUUsage != 0.21 {
		t.Fatalf("superseded scrape changed current signals: %+v", got)
	}
	if after.IdentityGeneration != before.IdentityGeneration || after.Capacity.Sample != before.Capacity.Sample {
		t.Fatalf("sidecar-only change retired the identity or published detached capacity evidence: before=%+v after=%+v", before.Capacity.Sample, after.Capacity.Sample)
	}
	inst = r.Get("node")
	c.scrapeOne(context.Background(), inst.Snapshot(), inst)
	got = inst.Snapshot().Signals
	if !got.BackendRunningVal || got.BackendRunning != 3 || !got.GPUValid || got.GPUUsage != 0.62 {
		t.Fatalf("new source was not sampled: %+v", got)
	}
}

func TestMetricsFailureFromRetiredTargetDoesNotInvalidateReplacement(t *testing.T) {
	for _, tc := range []struct {
		name    string
		replace bool
	}{
		{"same-instance-new-generation", false},
		{"reused-id-new-instance", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			model := config.ModelConfig{Name: "model", BackendModel: "backend", MaxContext: 4096,
				Endpoints: []config.EndpointConfig{{ID: "node", URL: "http://old.invalid", MetricsAdapter: AdapterVLLM}}}
			r := registry.New(&config.Config{Models: []config.ModelConfig{model}}, registry.Options{})
			c := New(DefaultConfig(), r, registry.BreakerConfig{}, nil)
			inst := r.Get("node")
			view := inst.Snapshot()

			c.client.Transport = metricsRoundTripFunc(func(*http.Request) (*http.Response, error) {
				if tc.replace {
					r.ApplyTopology(nil)
				}
				reloaded := model
				reloaded.Endpoints = slices.Clone(model.Endpoints)
				reloaded.Endpoints[0].URL = "http://new.invalid"
				r.ApplyTopology([]config.ModelConfig{reloaded})
				r.Get("node").UpdateMetrics(registry.BackendMetrics{Running: registry.Some(int64(11))})
				return &http.Response{StatusCode: http.StatusServiceUnavailable, Body: io.NopCloser(strings.NewReader(""))}, nil
			})

			c.scrapeOne(context.Background(), view, inst)
			current := r.Get("node")
			after := current.Snapshot()
			if (current != inst) != tc.replace || after.IdentityGeneration == view.IdentityGeneration {
				t.Fatal("fixture did not publish the replacement generation")
			}
			if got := after.Signals; !got.BackendRunningVal || got.BackendRunning != 11 || got.MetricsStaleReason != "" {
				t.Fatalf("retired endpoint failure polluted replacement metrics: %+v", got)
			}
		})
	}
}
