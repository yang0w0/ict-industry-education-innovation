package collector

import (
	"bytes"
	"context"
	"strings"
	"testing"

	"maas-smart-gateway/internal/accesslog"
	"maas-smart-gateway/internal/registry"
)

// 本文件锁住"采集侧标签过滤口径"这一条契约，分两件事：
//
//  1. **默认口径必须向后兼容**：未配置时仍然是
//     `model_name = 实例的 backend_model` 精确过滤（多模型同进程时不会串负载）。
//  2. **默认口径可以被配置覆盖**：`collector.metrics_label_filters`
//     （M0）能改掉它，从而不用改代码就能修好"后端标签值对不上"的环境问题。
//
// 为什么这两条必须都有测试：根因实测过一次——本机 Mock 暴露的是
// `model_name="mock"`，而 config/config.dev.yaml 里配的是
// `backend_model=qwen2.5-14b-instruct`，于是**每一条样本都被筛掉**
// （日志里 metrics_scrape_failed 87 次/轮、成功 0 次），
// /metrics 上四个实例 gauge 一个都不出现，路由的 gpu/queue/decode
// 三路信号全部退化成"不确定"（0.5）。只修其中一边都会留下隐患：
// 只改默认口径 = 多模型部署会串负载；只靠改后端标签 = 换环境又要踩一次。

// mockLabeledBody 是本机 Mock 后端改动后暴露的指标样本：标签值是
// `model_name="mock"`（与 `services/mock-backend` 的默认 `-model-name` 一致）。
//
// 数值刻意取互不相同的非零值，用来区分"解析到了这个值"与"解析到了别的字段"。
const mockLabeledBody = `# HELP vllm:num_requests_running Number of requests currently running.
# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{model_name="mock",node="mock-a"} 12
# TYPE vllm:num_requests_waiting gauge
vllm:num_requests_waiting{model_name="mock",node="mock-a"} 5
# TYPE vllm:gpu_cache_usage_perc gauge
vllm:gpu_cache_usage_perc{model_name="mock",node="mock-a"} 0.3750
# TYPE vllm:kv_cache_usage_perc gauge
vllm:kv_cache_usage_perc{model_name="mock",node="mock-a"} 0.0938
# TYPE vllm:num_decoding_tokens gauge
vllm:num_decoding_tokens{model_name="mock",node="mock-a"} 640
`

func labelFilterView() registry.InstanceView {
	return registry.InstanceView{ID: "mock-a", Model: "qwen2.5-14b-instruct", URL: "http://127.0.0.1:9001"}
}

// TestVLLMAdapterDefaultLabelFilterKeepsStrictEquality 锁住默认口径。
//
// 未配置 collector.metrics_label_filters 时，必须仍然是
// "model_name 精确等于 backend_model"，且**不得**在过滤失败后回退到
// 无标签读取——回退会让多模型同进程部署把别的模型的负载算到本实例头上。
func TestVLLMAdapterDefaultLabelFilterKeepsStrictEquality(t *testing.T) {
	// 1) 标签对不上：一个字段都不该采到，且错误信息必须点明生效的过滤口径。
	mismatched := VLLMAdapter{ModelName: func(registry.InstanceView) string { return "qwen2.5-14b-instruct" }}
	out, err := mismatched.Scrape(context.Background(), labelFilterView(), mockLabeledBody)
	if err == nil {
		t.Fatal("默认口径下 model_name 与 backend_model 不一致时应当报错（这正是实测到的根因）")
	}
	if valid, _ := out.ValidFields(); valid != 0 {
		t.Errorf("过滤对不上时不应有任何有效字段，实际 %d", valid)
	}
	if !strings.Contains(err.Error(), "当前标签过滤 model_name=qwen2.5-14b-instruct") {
		t.Errorf("错误信息必须说明生效的过滤口径，否则排查者只会去查后端暴露了什么；实际: %v", err)
	}

	// 2) 标签对上（把 backend_model 配成 mock，或用 -model-name 对齐）：
	//    既有字段与新增 decode 字段都必须照常采到。
	matched := VLLMAdapter{ModelName: func(registry.InstanceView) string { return "mock" }}
	got, err := matched.Scrape(context.Background(), labelFilterView(), mockLabeledBody)
	if err != nil {
		t.Fatalf("标签一致时不应报错: %v", err)
	}
	if !got.Running.Valid || got.Running.Value != 12 {
		t.Errorf("运行数应为 12，实际 %+v", got.Running)
	}
	if !got.Waiting.Valid || got.Waiting.Value != 5 {
		t.Errorf("排队数应为 5，实际 %+v", got.Waiting)
	}
	if !got.GPUUsage.Valid || got.GPUUsage.Value != 0.375 {
		t.Errorf("显存水位应为 0.375，实际 %+v", got.GPUUsage)
	}
	if !got.KVCacheUsage.Valid || got.KVCacheUsage.Value != 0.0938 {
		t.Errorf("KV 使用率应为 0.0938，实际 %+v", got.KVCacheUsage)
	}
	if !got.DecodingTokens.Valid || got.DecodingTokens.Value != 640 {
		t.Errorf("当前生成 Token 数应为 640，实际 %+v", got.DecodingTokens)
	}

	// 3) 未给 ModelName（既不知道 backend_model，也没有配置口径）：
	//    保持历史行为——不加任何标签过滤。
	noModel := VLLMAdapter{}
	unfiltered, err := noModel.Scrape(context.Background(), labelFilterView(), mockLabeledBody)
	if err != nil {
		t.Fatalf("无模型名时不应报错: %v", err)
	}
	if !unfiltered.Running.Valid || unfiltered.Running.Value != 12 {
		t.Errorf("无模型名时应按无过滤读取，实际 %+v", unfiltered.Running)
	}
}

// TestVLLMAdapterConfiguredLabelFiltersOverrideDefault 验证配置口径生效。
//
// 场景就是本地联调：实例的 backend_model 是 qwen2.5-14b-instruct，
// 而 Mock 暴露的标签是 mock。配置 collector.metrics_label_filters 之后，
// **ModelName 必须被忽略**，按配置里的标签采到全部字段。
func TestVLLMAdapterConfiguredLabelFiltersOverrideDefault(t *testing.T) {
	a := VLLMAdapter{
		ModelName:    func(registry.InstanceView) string { return "qwen2.5-14b-instruct" },
		LabelFilters: map[string]string{"model_name": "mock"},
	}
	out, err := a.Scrape(context.Background(), labelFilterView(), mockLabeledBody)
	if err != nil {
		t.Fatalf("配置口径命中时不应报错: %v", err)
	}
	if !out.Running.Valid || out.Running.Value != 12 {
		t.Errorf("运行数应为 12，实际 %+v", out.Running)
	}
	if !out.DecodeQueue.Valid || out.DecodeQueue.Value != 5 {
		t.Errorf("decode 队列应为 5，实际 %+v", out.DecodeQueue)
	}
	if !out.KVCacheUsage.Valid || out.KVCacheUsage.Value != 0.0938 {
		t.Errorf("KV 使用率应为 0.0938，实际 %+v", out.KVCacheUsage)
	}
	if !out.DecodingTokens.Valid || out.DecodingTokens.Value != 640 {
		t.Errorf("当前生成 Token 数应为 640，实际 %+v", out.DecodingTokens)
	}

	// 多标签口径：node 也参与过滤时，对不上的实例采样必须为空。
	strict := VLLMAdapter{LabelFilters: map[string]string{"model_name": "mock", "node": "mock-b"}}
	empty, err := strict.Scrape(context.Background(), labelFilterView(), mockLabeledBody)
	if err == nil {
		t.Fatal("node 标签对不上时应当报错")
	}
	if valid, _ := empty.ValidFields(); valid != 0 {
		t.Errorf("node 标签对不上时不应有有效字段，实际 %d", valid)
	}
}

// TestVLLMAdapterEmptyLabelFiltersDisablesFiltering 验证 `*` 的语义：
// 显式不加任何标签过滤（接受后端暴露的全部模型）。
func TestVLLMAdapterEmptyLabelFiltersDisablesFiltering(t *testing.T) {
	a := VLLMAdapter{
		ModelName:    func(registry.InstanceView) string { return "qwen2.5-14b-instruct" },
		LabelFilters: map[string]string{},
	}
	out, err := a.Scrape(context.Background(), labelFilterView(), mockLabeledBody)
	if err != nil {
		t.Fatalf("显式关闭过滤后不应报错: %v", err)
	}
	if !out.Running.Valid || out.Running.Value != 12 {
		t.Errorf("关闭过滤后应能读到样本，实际 %+v", out.Running)
	}
}

// TestParseLabelFilterSpecs 覆盖配置字符串的解析口径。
//
// "未配置"与"配置为不过滤"必须是两件事：默认口径是安全口径，
// 不能被一次空配置或手误条目悄悄关掉。
func TestParseLabelFilterSpecs(t *testing.T) {
	cases := []struct {
		name     string
		specs    []string
		wantNil  bool
		wantLen  int
		wantPair [2]string
	}{
		{name: "未配置", specs: nil, wantNil: true},
		{name: "空列表", specs: []string{}, wantNil: true},
		{name: "单个键值", specs: []string{"model_name=mock"}, wantLen: 1, wantPair: [2]string{"model_name", "mock"}},
		{name: "多个键值", specs: []string{"model_name=mock", "node=mock-a"}, wantLen: 2},
		{name: "带空白", specs: []string{"  model_name = mock  "}, wantLen: 1, wantPair: [2]string{"model_name", "mock"}},
		{name: "星号表示不过滤", specs: []string{"*"}, wantLen: 0},
		{name: "只有空白条目", specs: []string{"  "}, wantNil: true},
		{name: "非法条目回落到默认口径", specs: []string{"model_namemock"}, wantNil: true},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got := parseLabelFilterSpecs(tc.specs)
			if tc.wantNil {
				if got != nil {
					t.Fatalf("应返回 nil（表示沿用默认口径），实际 %v", got)
				}
				return
			}
			if got == nil {
				t.Fatal("应返回非 nil（表示已显式配置口径）")
			}
			if len(got) != tc.wantLen {
				t.Fatalf("条目数应为 %d，实际 %v", tc.wantLen, got)
			}
			if tc.wantPair[0] != "" && got[tc.wantPair[0]] != tc.wantPair[1] {
				t.Errorf("%s 应为 %q，实际 %q", tc.wantPair[0], tc.wantPair[1], got[tc.wantPair[0]])
			}
		})
	}
}

// TestScrapeFailureAlertDedupedUntilRealSuccess 守住告警去重的边界。
//
// 采集失败的告警必须"同一实例同一原因只打一次"，否则 5 秒一轮 × N 实例
// 会把日志刷满（实测：标签口径对不上时每轮都刷一条）。
// 关键在于**什么算成功**：HTTP 200 但一个字段都没解析出来仍然是失败，
// 此时若清除去重状态，logOnce 就形同虚设。
func TestScrapeFailureAlertDedupedUntilRealSuccess(t *testing.T) {
	var buf bytes.Buffer
	logger := accesslog.New(&buf, accesslog.LevelDebug)
	c := New(DefaultConfig(), nil, registry.BreakerConfig{}, logger)

	c.logOnce("mock-a", "同一原因")
	c.logOnce("mock-a", "同一原因")
	if got := strings.Count(buf.String(), "metrics_scrape_failed"); got != 1 {
		t.Fatalf("同一实例同一原因只应告警一次，实际 %d 次", got)
	}

	// 解析失败（HTTP 200 但没字段）不得清除去重状态：再打一次仍应被去重。
	c.logOnce("mock-a", "同一原因")
	if got := strings.Count(buf.String(), "metrics_scrape_failed"); got != 1 {
		t.Fatalf("去重状态被误清除，实际 %d 次", got)
	}

	// 真正采集成功之后才允许重新告警。
	c.clearScrapeError("mock-a")
	c.logOnce("mock-a", "同一原因")
	if got := strings.Count(buf.String(), "metrics_scrape_failed"); got != 2 {
		t.Fatalf("采集成功后应允许重新告警，实际 %d 次", got)
	}
}

// TestCollectorInjectsLabelFiltersIntoAdapters 验证配置真的被送进 adapter。
//
// 只测 parseLabelFilterSpecs 不够：M0 → M5 Config → buildAdapter 这一段
// 断了的话，配置写对了也照样采不到任何东西，而表现与"没配"完全一样。
func TestCollectorInjectsLabelFiltersIntoAdapters(t *testing.T) {
	cfg := DefaultConfig()
	cfg.MetricsLabelFilters = []string{"model_name=mock"}
	c := New(cfg, nil, registry.BreakerConfig{}, nil)

	vllm, ok := c.buildAdapter(AdapterVLLM, labelFilterView()).(VLLMAdapter)
	if !ok {
		t.Fatal("vllm adapter 类型不符")
	}
	if vllm.LabelFilters == nil || vllm.LabelFilters["model_name"] != "mock" {
		t.Errorf("配置口径未注入 vllm adapter: %v", vllm.LabelFilters)
	}

	sidecar, ok := c.buildAdapter(AdapterNVMLSidecar, labelFilterView()).(NVMLSidecarAdapter)
	if !ok {
		t.Fatal("nvml-sidecar adapter 类型不符")
	}
	base, ok := sidecar.Base.(VLLMAdapter)
	if !ok {
		t.Fatal("sidecar 的基础 adapter 应为 vllm")
	}
	if base.LabelFilters == nil || base.LabelFilters["model_name"] != "mock" {
		t.Errorf("配置口径未注入 sidecar 的基础 adapter: %v", base.LabelFilters)
	}

	// 默认（未配置）时必须保持 nil，否则"默认行为不变"这条承诺就破了。
	plain := New(DefaultConfig(), nil, registry.BreakerConfig{}, nil)
	def, ok := plain.buildAdapter(AdapterVLLM, labelFilterView()).(VLLMAdapter)
	if !ok {
		t.Fatal("vllm adapter 类型不符")
	}
	if def.LabelFilters != nil {
		t.Errorf("未配置时不得注入过滤口径（会改变默认行为），实际 %v", def.LabelFilters)
	}
	filters, configured := plain.LabelFilters()
	if configured || filters != nil {
		t.Errorf("未配置时 LabelFilters() 应返回 (nil,false)，实际 (%v,%v)", filters, configured)
	}
	filters, configured = c.LabelFilters()
	if !configured || filters["model_name"] != "mock" {
		t.Errorf("配置后 LabelFilters() 应返回配置值，实际 (%v,%v)", filters, configured)
	}
}
