package collector

import (
	"context"
	"strings"
	"testing"

	"maas-smart-gateway/internal/registry"
)

// 本文件的指标文本取自**实测抓取**的两个后端，指标名、标签结构、
// HELP/TYPE 注释都与真实响应一致，只把数值换成能区分的非零值
// （真实抓取时两个后端都是空闲状态，全部为 0，无法区分
// "解析到了 0" 与 "根本没解析到"）。
//
//	vLLM 侧：本机 Mock 后端（services/mock-backend，指标名与 vLLM 保持一致）
//	llama.cpp 侧：llama-server b11050（`--metrics`）
//
// 这一条很重要：adapter 的失败模式几乎全是"指标名写错导致字段静默变成未知"，
// 所以测试文本必须来自真实响应，不能凭印象拼。

const vllmBody = `# HELP vllm:num_requests_running Number of requests currently running.
# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{model_name="mock",node="mock-a"} 3
# TYPE vllm:num_requests_waiting gauge
vllm:num_requests_waiting{model_name="mock",node="mock-a"} 7
# TYPE vllm:gpu_cache_usage_perc gauge
vllm:gpu_cache_usage_perc{model_name="mock",node="mock-a"} 0.4200
# TYPE vllm:prefix_cache_hits_total counter
vllm:prefix_cache_hits_total{model_name="mock",node="mock-a"} 1200
# TYPE vllm:prefix_cache_queries_total counter
vllm:prefix_cache_queries_total{model_name="mock",node="mock-a"} 4000
# TYPE vllm:gpu_prefix_cache_hit_rate gauge
vllm:gpu_prefix_cache_hit_rate{model_name="mock",node="mock-a"} 0.3000
# TYPE vllm:time_per_output_token_seconds histogram
vllm:time_per_output_token_seconds_sum{model_name="mock",node="mock-a"} 12.5
vllm:time_per_output_token_seconds_count{model_name="mock",node="mock-a"} 2500
`

const llamaCppBody = `# HELP llamacpp:prompt_tokens_total Number of prompt tokens processed, excluding cached tokens
# TYPE llamacpp:prompt_tokens_total counter
llamacpp:prompt_tokens_total 800
# HELP llamacpp:prompt_tokens_cached_total Number of prompt tokens reused from the cache
# TYPE llamacpp:prompt_tokens_cached_total counter
llamacpp:prompt_tokens_cached_total 640
# HELP llamacpp:tokens_predicted_total Number of generation tokens processed
# TYPE llamacpp:tokens_predicted_total counter
llamacpp:tokens_predicted_total 3000
# HELP llamacpp:tokens_predicted_seconds_total Total time spent generating tokens
# TYPE llamacpp:tokens_predicted_seconds_total counter
llamacpp:tokens_predicted_seconds_total 24
# HELP llamacpp:prompt_tokens_seconds Average prompt throughput in tokens/s
# TYPE llamacpp:prompt_tokens_seconds gauge
llamacpp:prompt_tokens_seconds 512.5
# HELP llamacpp:predicted_tokens_seconds Average generation throughput in tokens/s
# TYPE llamacpp:predicted_tokens_seconds gauge
llamacpp:predicted_tokens_seconds 42.5
# HELP llamacpp:requests_processing Number of requests processing
# TYPE llamacpp:requests_processing gauge
llamacpp:requests_processing 2
# HELP llamacpp:requests_deferred Number of requests deferred
# TYPE llamacpp:requests_deferred gauge
llamacpp:requests_deferred 4
# HELP llamacpp:n_busy_slots_per_decode Average number of busy slots per llama_decode() call
# TYPE llamacpp:n_busy_slots_per_decode gauge
llamacpp:n_busy_slots_per_decode 1.8
`

func instWithModel(id, backendModel string) registry.InstanceView {
	return registry.InstanceView{ID: id, Model: "m1", URL: "http://" + id, MaxCtx: 32768}
}

// TestVLLMAdapterParsesDecodeSignals 验证 vLLM adapter 解析 decode 负载信号。
//
// 三路：decode 队列（num_requests_waiting）、KV Cache 使用率
// （gpu_cache_usage_perc，vLLM 里它就是 KV 占用率）、
// 后端 TPOT（time_per_output_token_seconds 的成对 _sum/_count）。
func TestVLLMAdapterParsesDecodeSignals(t *testing.T) {
	a := VLLMAdapter{ModelName: func(registry.InstanceView) string { return "mock" }}
	out, err := a.Scrape(context.Background(), instWithModel("mock-a", "mock"), vllmBody)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}

	if !out.DecodeQueue.Valid || out.DecodeQueue.Value != 7 {
		t.Errorf("decode 队列应为 7，实际 %+v", out.DecodeQueue)
	}
	if !out.KVCacheUsage.Valid || out.KVCacheUsage.Value != 0.42 {
		t.Errorf("KV Cache 使用率应为 0.42，实际 %+v", out.KVCacheUsage)
	}
	if !out.TPOTSecondsSum.Valid || out.TPOTSecondsSum.Value != 12.5 {
		t.Errorf("TPOT 累计耗时应为 12.5 秒，实际 %+v", out.TPOTSecondsSum)
	}
	if !out.TPOTSampleCount.Valid || out.TPOTSampleCount.Value != 2500 {
		t.Errorf("TPOT 样本数应为 2500，实际 %+v", out.TPOTSampleCount)
	}

	// decode 队列与既有 QueueDepth 同源（vLLM 的 waiting 队列就是它）：
	// 两者都必须被写入，因为语义上分别服务 prefill 排队与 decode 负载两个项。
	if !out.Waiting.Valid || out.Waiting.Value != 7 {
		t.Errorf("Waiting 应与 decode 队列同源写入，实际 %+v", out.Waiting)
	}

	// decode 字段不得污染核心有效率口径。
	if v, total := out.ValidFields(); total != registry.BackendMetricsFieldCount {
		t.Errorf("核心字段总数不应被 decode 字段改变，实际 %d", total)
	} else if v == 0 {
		t.Error("应至少解析出核心字段")
	}
}

// TestVLLMAdapterTpotRequiresPairedCounters 验证后端 TPOT 只接受成对读数。
//
// 只有 _sum 没有 _count（或反之）时无法换算成"每 Token 耗时"，
// 此时该字段必须保持未知——而不是用 0 或半份数据凑一个值出来。
func TestVLLMAdapterTpotRequiresPairedCounters(t *testing.T) {
	body := `# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{model_name="mock"} 1
vllm:time_per_output_token_seconds_sum{model_name="mock"} 9.0
`
	a := VLLMAdapter{ModelName: func(registry.InstanceView) string { return "mock" }}
	out, err := a.Scrape(context.Background(), instWithModel("mock-a", "mock"), body)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}
	if out.TPOTSecondsSum.Valid || out.TPOTSampleCount.Valid {
		t.Errorf("只有 _sum 时不得产生 TPOT 读数，实际 %+v %+v", out.TPOTSecondsSum, out.TPOTSampleCount)
	}
}

func TestVLLMAdapterTpotMetricFamilies(t *testing.T) {
	const (
		modelName = "Qwen3.6-27B-GPTQ-Int4"
		modern    = "vllm:inter_token_latency_seconds"
		legacy    = "vllm:time_per_output_token_seconds"
		labels    = `{engine="0",model_name="Qwen3.6-27B-GPTQ-Int4"}`
		engineOne = `{engine="1",model_name="Qwen3.6-27B-GPTQ-Int4"}`
		other     = `{engine="0",model_name="other"}`
	)

	// The 0.19.1 four-replica /metrics archive reports count before sum.
	modernCount := modern + "_count" + labels + " 103810.0\n"
	modernSum := modern + "_sum" + labels + " 5555.274170499295\n"
	legacyCount := legacy + "_count" + labels + " 2500\n"
	legacySum := legacy + "_sum" + labels + " 12.5\n"
	otherEngine := modern + "_count" + engineOne + " 90\n" + modern + "_sum" + engineOne + " 9\n"
	otherModel := modern + "_count" + other + " 80\n" + modern + "_sum" + other + " 8\n"

	for _, tc := range []struct {
		name, metrics, family string
		filters               map[string]string
		sum                   float64
		count                 int64
	}{
		{name: "archived_vllm", metrics: modernCount + modernSum, family: modern, sum: 5555.274170499295, count: 103810},
		{name: "both_families", metrics: legacySum + legacyCount + modernCount + modernSum, family: modern, sum: 5555.274170499295, count: 103810},
		{name: "partial_modern_falls_back", metrics: modernCount + legacySum + legacyCount, family: legacy, sum: 12.5, count: 2500},
		{name: "malformed_modern_falls_back", metrics: modernSum + modern + "_count" + labels + " x\n" + legacySum + legacyCount, family: legacy, sum: 12.5, count: 2500},
		{name: "split_families", metrics: modernSum + legacyCount},
		{name: "split_engines", metrics: modernSum + modern + "_count" + engineOne + " 90\n"},
		{name: "split_models", metrics: modernSum + modern + "_count" + other + " 80\n"},
		{name: "ambiguous_engines", metrics: modernCount + modernSum + otherEngine},
		{name: "explicit_engine", metrics: otherEngine + modernCount + modernSum, filters: map[string]string{"model_name": modelName, "engine": "0"}, family: modern, sum: 5555.274170499295, count: 103810},
		{name: "default_model_filter", metrics: otherModel + modernCount + modernSum, family: modern, sum: 5555.274170499295, count: 103810},
		{name: "fractional_count", metrics: modernSum + modern + "_count" + labels + " 1.5\n"},
		{name: "overflowing_count", metrics: modernSum + modern + "_count" + labels + " 9223372036854775808\n"},
		{name: "negative_sum", metrics: modernCount + modern + "_sum" + labels + " -1\n"},
		{name: "nonfinite_sum", metrics: modernCount + modern + "_sum" + labels + " +Inf\n"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			adapter := VLLMAdapter{ModelName: func(registry.InstanceView) string { return modelName }, LabelFilters: tc.filters}
			body := "vllm:num_requests_running" + labels + " 2\n" + tc.metrics
			got, err := adapter.Scrape(context.Background(), instWithModel("gpu0", modelName), body)
			if err != nil || got.Running != registry.Some(int64(2)) {
				t.Fatalf("running metric should survive partial TPOT: running=%+v err=%v", got.Running, err)
			}
			wantSum := registry.None[float64]()
			wantCount := registry.None[int64]()
			if tc.family != "" {
				wantSum = registry.Some(tc.sum)
				wantCount = registry.Some(tc.count)
			}
			if got.TPOTCounterFamily != tc.family || got.TPOTSecondsSum != wantSum || got.TPOTSampleCount != wantCount {
				t.Errorf("TPOT pair = %q (%+v, %+v), want %q (%+v, %+v)", got.TPOTCounterFamily, got.TPOTSecondsSum, got.TPOTSampleCount, tc.family, wantSum, wantCount)
			}
		})
	}
}

// TestLlamaCppAdapterParsesDecodeSignals 验证 llama.cpp adapter 的 decode 信号。
//
// 实测（llama-server b11050）确认：该版本**没有** KV Cache 使用率、
// 也没有"当前生成 Token 总数"的指标。因此这两个字段必须保持未知，
// 而不是拿别的量冒充——这是引擎能力问题，应当在报告里单列。
func TestLlamaCppAdapterParsesDecodeSignals(t *testing.T) {
	a := LlamaCppAdapter{}
	out, err := a.Scrape(context.Background(), instWithModel("llm", "x"), llamaCppBody)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}

	if !out.DecodeQueue.Valid || out.DecodeQueue.Value != 4 {
		t.Errorf("decode 队列应取 requests_deferred=4，实际 %+v", out.DecodeQueue)
	}
	if !out.Waiting.Valid || out.Waiting.Value != 4 {
		t.Errorf("Waiting 应与 decode 队列同源，实际 %+v", out.Waiting)
	}
	// TPOT 由"累计生成耗时 / 累计生成 Token 数"的区间增量得到：
	// 24 秒 / 3000 = 0.008 秒/token。
	if !out.TPOTSecondsSum.Valid || out.TPOTSecondsSum.Value != 24 {
		t.Errorf("累计生成耗时应为 24 秒，实际 %+v", out.TPOTSecondsSum)
	}
	if !out.TPOTSampleCount.Valid || out.TPOTSampleCount.Value != 3000 {
		t.Errorf("累计生成 Token 数应为 3000，实际 %+v", out.TPOTSampleCount)
	}

	// 引擎不暴露的信号必须保持无效。
	if out.KVCacheUsage.Valid {
		t.Error("llama.cpp b11050 不暴露 KV Cache 使用率，该字段必须保持未知")
	}
	if out.DecodingTokens.Valid {
		t.Error("llama.cpp b11050 不暴露当前生成 Token 数，该字段必须保持未知")
	}
	if out.GPUUsage.Valid {
		t.Error("llama.cpp 不暴露 GPU 利用率（既有语义），该字段必须保持未知")
	}
}

// TestAdapterAbsentDecodeSignalsStayInvalid 验证"缺失即未知"这条通用语义。
//
// 两个 adapter 都要满足：指标文本里没有的信号必须是 Valid=false，
// **不能是 0 且 Valid=true**。真机后果很具体——把缺失的 decode 队列
// 写成 0，会让一个忙碌节点在调度器眼里变成"decode 最空闲"并吸走全部流量。
func TestAdapterAbsentDecodeSignalsStayInvalid(t *testing.T) {
	cases := []struct {
		name    string
		adapter MetricsAdapter
		body    string
	}{
		{
			name:    "vllm-only-running",
			adapter: VLLMAdapter{},
			body:    "# TYPE vllm:num_requests_running gauge\nvllm:num_requests_running 5\n",
		},
		{
			name:    "llamacpp-only-processing",
			adapter: LlamaCppAdapter{},
			body: "# TYPE llamacpp:requests_processing gauge\nllamacpp:requests_processing 5\n" +
				"# TYPE llamacpp:predicted_tokens_seconds gauge\nllamacpp:predicted_tokens_seconds 30\n",
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			out, err := tc.adapter.Scrape(context.Background(), instWithModel("x", "x"), tc.body)
			if err != nil {
				t.Fatalf("解析失败: %v", err)
			}
			if out.DecodeQueue.Valid || out.DecodingTokens.Valid || out.KVCacheUsage.Valid {
				t.Errorf("文本里没有的 decode 信号必须保持未知: %+v", out)
			}
			if out.TPOTSecondsSum.Valid || out.TPOTSampleCount.Valid {
				t.Errorf("文本里没有的 TPOT 累计量必须保持未知: %+v", out)
			}
		})
	}
}

// TestDetectAdapterNameStillRecognizesBothEngines 守住自动识别。
//
// 新增 decode 解析不能影响 auto 探测：识别不出来时 M5 会走
// "无法识别的指标格式"分支并把所有信号标记为未知。
func TestDetectAdapterNameStillRecognizesBothEngines(t *testing.T) {
	if got := DetectAdapterName(vllmBody); got != AdapterVLLM {
		t.Errorf("应识别为 vllm，实际 %q", got)
	}
	if got := DetectAdapterName(llamaCppBody); got != AdapterLlamaCpp {
		t.Errorf("应识别为 llamacpp，实际 %q", got)
	}
	if got := DetectAdapterName("nothing here"); got != "" {
		t.Errorf("无法识别时应返回空串，实际 %q", got)
	}
}

// TestModelNameFilterStillAppliedToDecodeSignals 守住标签过滤不被绕过。
//
// 已知后端模型名时，decode 信号也必须带 model_name 过滤：
// 一台机器承载多个模型时，不过滤会把别的模型的 decode 负载算到当前实例头上，
// 而 decode 负载是直接参与打分的因子，错算会立刻变成错误的流量分配。
func TestModelNameFilterStillAppliedToDecodeSignals(t *testing.T) {
	body := `vllm:num_requests_waiting{model_name="other-model"} 99
vllm:gpu_cache_usage_perc{model_name="other-model"} 0.95
vllm:num_requests_running{model_name="wanted"} 1
`
	a := VLLMAdapter{ModelName: func(registry.InstanceView) string { return "wanted" }}
	out, err := a.Scrape(context.Background(), instWithModel("x", "wanted"), body)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}
	if out.DecodeQueue.Valid {
		t.Error("别的模型的 waiting 不得被当成本实例的 decode 队列")
	}
	if out.KVCacheUsage.Valid {
		t.Error("别的模型的 KV 占用不得被当成本实例的读数")
	}
	if !out.Running.Valid || out.Running.Value != 1 {
		t.Errorf("本模型字段应正常解析，实际 %+v", out.Running)
	}
}

// TestVLLMAdapterMarksSource 守住 Source 字段（诊断"为什么这个实例没有信号"）。
func TestVLLMAdapterMarksSource(t *testing.T) {
	a := VLLMAdapter{}
	out, err := a.Scrape(context.Background(), instWithModel("x", "x"), vllmBody)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}
	if !strings.Contains(out.Source, "vllm") {
		t.Errorf("Source 应标明 adapter，实际 %q", out.Source)
	}
}
