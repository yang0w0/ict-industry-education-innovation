package collector

import (
	"context"
	"testing"

	"maas-smart-gateway/internal/registry"
)

// llamaMetricsBody 是 llama-server --metrics 的真实输出样本。
//
// 刻意逐字保留真实指标名：本 adapter 出过的错都是"名字写错"这一类
// ——写错不会报错，只会让字段静默变成"未知"。用真实样本锁定名字，
// 才能在指标名随版本变动时立刻失败。
const llamaMetricsBody = `# HELP llamacpp:prompt_tokens_total Number of prompt tokens processed, excluding cached tokens
# TYPE llamacpp:prompt_tokens_total counter
llamacpp:prompt_tokens_total 1234
# HELP llamacpp:prompt_tokens_cached_total Number of prompt tokens reused from the cache
# TYPE llamacpp:prompt_tokens_cached_total counter
llamacpp:prompt_tokens_cached_total 4096
# HELP llamacpp:prompt_tokens_seconds Average prompt throughput in tokens/s
# TYPE llamacpp:prompt_tokens_seconds gauge
llamacpp:prompt_tokens_seconds 812.5
# HELP llamacpp:predicted_tokens_seconds Average generation throughput in tokens/s
# TYPE llamacpp:predicted_tokens_seconds gauge
llamacpp:predicted_tokens_seconds 33.5
# HELP llamacpp:requests_processing Number of requests processing
# TYPE llamacpp:requests_processing gauge
llamacpp:requests_processing 3
# HELP llamacpp:requests_deferred Number of requests deferred
# TYPE llamacpp:requests_deferred gauge
llamacpp:requests_deferred 5
`

const vllmMetricsBody = `# HELP vllm:num_requests_running Number of requests currently running
# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{model_name="b2"} 99
vllm:num_requests_running{model_name="b1"} 7
# HELP vllm:num_requests_waiting Number of requests waiting
# TYPE vllm:num_requests_waiting gauge
vllm:num_requests_waiting{model_name="b2"} 88
vllm:num_requests_waiting{model_name="b1"} 2
# HELP vllm:gpu_cache_usage_perc GPU cache usage
# TYPE vllm:gpu_cache_usage_perc gauge
vllm:gpu_cache_usage_perc{model_name="b2"} 0.99
vllm:gpu_cache_usage_perc{model_name="b1"} 0.66
# HELP vllm:prefix_cache_hits Number of prefix cache hits in cached tokens
# TYPE vllm:prefix_cache_hits counter
vllm:prefix_cache_hits{model_name="b2"} 9999
vllm:prefix_cache_hits{model_name="b1"} 400
# HELP vllm:prefix_cache_queries Number of prefix cache queries in tokens
# TYPE vllm:prefix_cache_queries counter
vllm:prefix_cache_queries{model_name="b2"} 10000
vllm:prefix_cache_queries{model_name="b1"} 500
`

func testView() registry.InstanceView {
	return registry.InstanceView{ID: "llama-gpu", Model: "m", URL: "http://127.0.0.1:8000"}
}

// TestLlamaCppAdapterParsesRealBody 验证 llama.cpp 指标能被正确解析。
func TestLlamaCppAdapterParsesRealBody(t *testing.T) {
	var a LlamaCppAdapter
	m, err := a.Scrape(context.Background(), testView(), llamaMetricsBody)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}

	if !m.Running.Valid || m.Running.Value != 3 {
		t.Errorf("运行数解析错误: %+v", m.Running)
	}
	if !m.Waiting.Valid || m.Waiting.Value != 5 {
		t.Errorf("排队数解析错误: %+v", m.Waiting)
	}
	if !m.PromptTokensPS.Valid || m.PromptTokensPS.Value != 812.5 {
		t.Errorf("prefill 吞吐解析错误: %+v", m.PromptTokensPS)
	}
	if !m.DecodeTokensPS.Valid || m.DecodeTokensPS.Value != 33.5 {
		t.Errorf("decode 吞吐解析错误: %+v", m.DecodeTokensPS)
	}
	if !m.PrefixCachedTokens.Valid || m.PrefixCachedTokens.Value != 4096 {
		t.Errorf("前缀缓存命中计数解析错误: %+v", m.PrefixCachedTokens)
	}

	// 关键：llama.cpp 不暴露 GPU 利用率，必须保持"未知"而不是 0。
	// 用 0 冒充会让调度器认为这块卡完全空闲，把流量全灌进来。
	if m.GPUUsage.Valid {
		t.Errorf("llama.cpp 没有 GPU 指标，GPUUsage 必须保持未知，实际 %+v", m.GPUUsage)
	}

	if m.Source != "llamacpp" {
		t.Errorf("Source 应标注来源，实际 %q", m.Source)
	}
	valid, total := m.ValidFields()
	if valid != 5 || total != 7 {
		t.Errorf("有效字段数应为 5/7（GPU 与前缀查询计数未知），实际 %d/%d", valid, total)
	}
}

// TestLlamaCppAdapterReportsActionableError 验证"一个字段都没解析到"时
// 返回的原因能直接指向修法（--metrics），而不是一句笼统的采集失败。
func TestLlamaCppAdapterReportsActionableError(t *testing.T) {
	var a LlamaCppAdapter
	m, err := a.Scrape(context.Background(), testView(), "not a metrics body")
	if err == nil {
		t.Fatal("无法解析时应返回错误，以便采集器记录原因并降置信度")
	}
	if valid, _ := m.ValidFields(); valid != 0 {
		t.Errorf("解析失败时不应有有效字段，实际 %d", valid)
	}
	if !contains(err.Error(), "--metrics") {
		t.Errorf("错误信息应指出修法（llama-server 需 --metrics 启动），实际: %v", err)
	}
}

// TestVLLMAdapterParsesLabeledBody 验证带 model_name 标签的 vLLM 指标。
func TestVLLMAdapterParsesLabeledBody(t *testing.T) {
	a := VLLMAdapter{ModelName: func(registry.InstanceView) string { return "b1" }}
	m, err := a.Scrape(context.Background(), testView(), vllmMetricsBody)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}
	if !m.Running.Valid || m.Running.Value != 7 {
		t.Errorf("运行数解析错误: %+v", m.Running)
	}
	if !m.Waiting.Valid || m.Waiting.Value != 2 {
		t.Errorf("排队数解析错误: %+v", m.Waiting)
	}
	if !m.GPUUsage.Valid || m.GPUUsage.Value != 0.66 {
		t.Errorf("GPU 解析错误: %+v", m.GPUUsage)
	}
	if !m.PrefixCachedTokens.Valid || m.PrefixCachedTokens.Value != 400 {
		t.Errorf("前缀命中计数解析错误: %+v", m.PrefixCachedTokens)
	}
	if !m.PrefixCacheQueries.Valid || m.PrefixCacheQueries.Value != 500 {
		t.Errorf("前缀查询计数解析错误: %+v", m.PrefixCacheQueries)
	}
}

func TestVLLMAdapterUsesConfiguredLabelOverride(t *testing.T) {
	a := VLLMAdapter{
		ModelName:    func(registry.InstanceView) string { return "b1" },
		LabelFilters: map[string]string{"model_name": "b2"},
	}
	m, err := a.Scrape(context.Background(), testView(), vllmMetricsBody)
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}
	if !m.Running.Valid || m.Running.Value != 99 {
		t.Fatalf("显式标签覆盖未生效: %+v", m.Running)
	}
}

func TestCollectorLabelFilterConfiguration(t *testing.T) {
	c := New(Config{MetricsLabelFilters: []string{" model_name = mock "}}, nil, registry.BreakerConfig{}, nil)
	filters, configured := c.LabelFilters()
	if !configured || filters["model_name"] != "mock" {
		t.Fatalf("标签过滤配置未正确解析: configured=%v filters=%v", configured, filters)
	}

	c = New(Config{MetricsLabelFilters: []string{LabelFilterAll}}, nil, registry.BreakerConfig{}, nil)
	filters, configured = c.LabelFilters()
	if !configured || len(filters) != 0 {
		t.Fatalf("* 应显式关闭标签过滤: configured=%v filters=%v", configured, filters)
	}
}

// TestDetectAdapterName 验证自动识别。
func TestDetectAdapterName(t *testing.T) {
	cases := []struct {
		name string
		body string
		want string
	}{
		{"llamacpp", llamaMetricsBody, AdapterLlamaCpp},
		{"vllm", vllmMetricsBody, AdapterVLLM},
		{"未知格式", "<html>404 not found</html>", ""},
		{"空", "", ""},
	}
	for _, c := range cases {
		if got := DetectAdapterName(c.body); got != c.want {
			t.Errorf("%s: 识别结果 %q，期望 %q", c.name, got, c.want)
		}
	}
}

// TestParseGPUUsage 覆盖 sidecar 响应的三种常见格式。
//
// 量纲是这里最容易出错的地方：DCGM 用 0~100，nvidia-smi 文本用 0~100，
// 而 ratio 型指标用 0~1。把 25 读成 25 会让"25% 占用"被当成 2500%。
func TestParseGPUUsage(t *testing.T) {
	cases := []struct {
		name string
		body string
		want float64
		bad  bool
	}{
		{"DCGM prometheus (0~100)", "DCGM_FI_DEV_GPU_UTIL 25\n", 0.25, false},
		{"nvidia_gpu_utilization", "nvidia_gpu_utilization 80\n", 0.8, false},
		{"ratio 型 (0~1)", "nvidia_smi_utilization_gpu_ratio 0.42\n", 0.42, false},
		{"JSON 小数", `{"gpu_usage": 0.31}`, 0.31, false},
		{"JSON 百分数", `{"utilization_gpu": 65}`, 0.65, false},
		{"JSON 字符串", `{"gpu_util": "40 %"}`, 0.4, false},
		{"nvidia-smi 文本", "25 %\n", 0.25, false},
		{"纯数字", "100", 1.0, false},
		{"空响应", "   ", 0, true},
		{"无法解析", "<html>", 0, true},
	}
	for _, c := range cases {
		got, err := ParseGPUUsage(c.body)
		if c.bad {
			if err == nil {
				t.Errorf("%s: 期望报错，实际得到 %v", c.name, got)
			}
			continue
		}
		if err != nil {
			t.Errorf("%s: 意外错误 %v", c.name, err)
			continue
		}
		if diff := got - c.want; diff > 1e-9 || diff < -1e-9 {
			t.Errorf("%s: 得到 %v，期望 %v", c.name, got, c.want)
		}
	}
}

// TestNormalizeGPUClampsOutOfRange 验证越界值被夹住。
func TestNormalizeGPUClampsOutOfRange(t *testing.T) {
	if got := normalizeGPU(-5); got != 0 {
		t.Errorf("负值应夹到 0，实际 %v", got)
	}
	if got := normalizeGPU(250); got != 1 {
		t.Errorf("超过 100%% 应夹到 1，实际 %v", got)
	}
}

func contains(s, sub string) bool {
	return len(s) >= len(sub) && (func() bool {
		for i := 0; i+len(sub) <= len(s); i++ {
			if s[i:i+len(sub)] == sub {
				return true
			}
		}
		return false
	})()
}
