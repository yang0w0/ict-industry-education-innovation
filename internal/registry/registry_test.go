package registry

import (
	"testing"
	"time"

	"maas-smart-gateway/internal/config"
)

func testRegistry() *Registry {
	cfg := &config.Config{
		Models: []config.ModelConfig{{
			Name:         "m1",
			BackendModel: "b1",
			MaxContext:   32768,
			Endpoints: []config.EndpointConfig{
				{ID: "e1", URL: "http://127.0.0.1:9001", Weight: 1},
				{ID: "e2", URL: "http://127.0.0.1:9002", Weight: 1},
			},
		}},
	}
	return New(cfg, Options{EWMAAlpha: 0.5})
}

func fastBreaker() BreakerConfig {
	return BreakerConfig{FailureThreshold: 3, SuccessThreshold: 2, Cooldown: 50 * time.Millisecond}
}

// TestBreakerStateMachine 覆盖 Closed → Open → HalfOpen → Closed 的完整迁移。
// 这是熔断逻辑的核心，任何一步错误都会导致节点要么被永久摘除、要么该摘不摘。
func TestBreakerStateMachine(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")
	bc := fastBreaker()

	if got := inst.Snapshot().Breaker; got != BreakerClosed {
		t.Fatalf("初始状态应为 closed，实际 %s", got)
	}

	// 连续失败到阈值即打开。
	for i := 0; i < bc.FailureThreshold; i++ {
		inst.MarkProbeFailure(bc, "探测失败")
	}
	if got := inst.Snapshot().Breaker; got != BreakerOpen {
		t.Fatalf("连续失败 %d 次后应为 open，实际 %s", bc.FailureThreshold, got)
	}
	if inst.Snapshot().Healthy {
		t.Error("熔断打开后实例应标记为不健康")
	}

	// 冷却期内不应转入半开。
	if inst.TryHalfOpen(bc) {
		t.Error("冷却期内不应转入半开")
	}

	// 冷却期结束后转入半开。
	time.Sleep(bc.Cooldown + 5*time.Millisecond)
	if !inst.TryHalfOpen(bc) {
		t.Fatal("冷却期结束后应转入半开")
	}

	// 半开状态下连续成功到阈值才完全关闭。
	inst.MarkProbeSuccess(bc)
	if got := inst.Snapshot().Breaker; got != BreakerHalfOpen {
		t.Errorf("半开状态下成功 1 次不应关闭，实际 %s", got)
	}
	inst.MarkProbeSuccess(bc)
	if got := inst.Snapshot().Breaker; got != BreakerClosed {
		t.Errorf("半开状态下成功 %d 次后应关闭，实际 %s", bc.SuccessThreshold, got)
	}
}

// TestHalfOpenFailureReopens 验证半开探测失败会重新打开熔断。
// 若实现遗漏这条路径，一个仍在故障的节点会被反复放行探测流量。
func TestHalfOpenFailureReopens(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")
	bc := fastBreaker()

	for i := 0; i < bc.FailureThreshold; i++ {
		inst.MarkProbeFailure(bc, "x")
	}
	time.Sleep(bc.Cooldown + 5*time.Millisecond)
	if !inst.TryHalfOpen(bc) {
		t.Fatal("应转入半开")
	}

	inst.MarkProbeFailure(bc, "仍然失败")
	if got := inst.Snapshot().Breaker; got != BreakerOpen {
		t.Errorf("半开探测失败后应回到 open，实际 %s", got)
	}
}

// TestEWMAConvergence 验证 EWMA 从零样本开始时的初值处理与收敛。
//
// 初值处理是关键：若第一个样本不直接作为初值，EWMA 需要很多样本才能
// 从 0 爬到真实水平，这段时间里调度器会严重误判该节点的速度。
func TestEWMAConvergence(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	if got := inst.Snapshot().Signals.EWMASamples; got != 0 {
		t.Fatalf("初始样本数应为 0，实际 %d", got)
	}

	// 第一个样本直接作为初值。
	inst.OnRequestEnd(0.5, 400, false)
	s := inst.Snapshot().Signals
	if s.EWMATTFTMS != 400 {
		t.Errorf("首个样本应直接作为初值 400，实际 %v", s.EWMATTFTMS)
	}
	if s.EWMASamples != 1 {
		t.Errorf("样本数应为 1，实际 %d", s.EWMASamples)
	}

	// 后续样本按 alpha 平滑。
	inst.OnRequestEnd(0.5, 200, false)
	// 期望 0.5*200 + 0.5*400 = 300
	if got := inst.Snapshot().Signals.EWMATTFTMS; got != 300 {
		t.Errorf("EWMA 期望 300，实际 %v", got)
	}
}

// TestConcurrencyTracking 验证在途计数随请求开始/结束正确增减。
func TestConcurrencyTracking(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	for i := 0; i < 5; i++ {
		inst.OnRequestStart()
	}
	if got := inst.Snapshot().Signals.Concurrency; got != 5 {
		t.Fatalf("在途应为 5，实际 %d", got)
	}

	inst.OnRequestEnd(0.5, 100, false)
	inst.OnRequestEnd(0.5, 100, true)
	if got := inst.Snapshot().Signals.Concurrency; got != 3 {
		t.Errorf("在途应为 3，实际 %d", got)
	}
}

// TestConcurrencyNeverNegative 验证结束多于开始时不会出现负数。
// 负数会污染归一化计算，让节点看起来"比别人空闲"从而被灌流量。
func TestConcurrencyNeverNegative(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.OnRequestEnd(0.5, 100, false)
	inst.OnRequestEnd(0.5, 100, false)
	if got := inst.Snapshot().Signals.Concurrency; got < 0 {
		t.Errorf("在途计数不应为负，实际 %d", got)
	}
}

// TestMarkMetricsStaleKeepsLastValue 验证采集失败时保留最近有效值。
//
// 这是防雪崩的关键：如果采集失败把 GPU 水位清零，一个满载节点会看起来
// 完全空闲，被灌入大量流量后彻底压垮。
func TestMarkMetricsStaleKeepsLastValue(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.UpdateMetrics(BackendMetrics{
		GPUUsage: Some(0.85),
		Running:  Some(int64(12)),
		Waiting:  Some(int64(3)),
	})
	inst.MarkMetricsStale("test: 模拟采集失败")

	s := inst.Snapshot().Signals
	if s.GPUUsage != 0.85 {
		t.Errorf("过期后应保留最近值 0.85，实际 %v", s.GPUUsage)
	}
	if s.GPUValid {
		t.Error("过期后 GPU 信号应标记为无效")
	}
	if s.BackendRunningVal || s.QueueDepthVal {
		t.Error("过期后队列信号也应标记为无效")
	}
}

// TestStatsColdStartUsesMedian 验证没有样本时不参与中位数计算。
func TestStatsColdStartUsesMedian(t *testing.T) {
	reg := testRegistry()

	// e1 有历史样本，e2 是全新的。
	inst1 := reg.Get("e1")
	inst1.OnRequestEnd(0.5, 1000, false)

	stats := reg.Stats("m1")
	if stats.MedianTTFTMS != 1000 {
		t.Errorf("中位数应为 1000，实际 %v", stats.MedianTTFTMS)
	}
	if stats.InstanceCount != 2 {
		t.Errorf("实例数应为 2，实际 %d", stats.InstanceCount)
	}
	if stats.HealthyCount != 2 {
		t.Errorf("健康实例数应为 2，实际 %d", stats.HealthyCount)
	}
}

func TestStatsMedianOfEvenCount(t *testing.T) {
	reg := testRegistry()
	reg.Get("e1").OnRequestEnd(0.5, 100, false)
	reg.Get("e2").OnRequestEnd(0.5, 300, false)

	if got := reg.Stats("m1").MedianTTFTMS; got != 200 {
		t.Errorf("偶数个样本的中位数应为 200，实际 %v", got)
	}
}

// TestMedianHelper 直接覆盖中位数计算的边界情况。
func TestMedianHelper(t *testing.T) {
	cases := []struct {
		in   []float64
		want float64
	}{
		{nil, 0},
		{[]float64{5}, 5},
		{[]float64{3, 1, 2}, 2},
		{[]float64{1, 2, 3, 4}, 2.5},
		{[]float64{10, 10, 1}, 10},
	}
	for _, c := range cases {
		if got := median(c.in); got != c.want {
			t.Errorf("median(%v) = %v，期望 %v", c.in, got, c.want)
		}
	}
}

// TestMedianDoesNotMutateInput 验证中位数计算不修改入参顺序。
// 若原地排序，调用方拿到的切片顺序会被改变，产生难以定位的副作用。
func TestMedianDoesNotMutateInput(t *testing.T) {
	in := []float64{3, 1, 2}
	_ = median(in)
	if in[0] != 3 || in[1] != 1 || in[2] != 2 {
		t.Errorf("入参被修改: %v", in)
	}
}

// TestParsePrometheusMetric 覆盖指标解析的各种格式。
func TestParsePrometheusMetric(t *testing.T) {
	body := `
# HELP vllm:num_requests_running Running requests
# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{model_name="qwen",node="a"} 7.0
vllm:num_requests_waiting{model_name="qwen",node="a"} 3.0
vllm:gpu_cache_usage_perc 0.42
plain_metric 123
`
	cases := []struct {
		name   string
		metric string
		labels map[string]string
		want   float64
		wantOK bool
	}{
		{"带标签精确匹配", "vllm:num_requests_running", map[string]string{"model_name": "qwen"}, 7, true},
		{"带标签但值不匹配", "vllm:num_requests_running", map[string]string{"model_name": "other"}, 0, false},
		{"无标签形式", "vllm:gpu_cache_usage_perc", nil, 0.42, true},
		{"无标签纯数字", "plain_metric", nil, 123, true},
		{"不存在的指标", "not_there", nil, 0, false},
		{"注释行不应被匹配", "HELP", nil, 0, false},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			got, ok := ParsePrometheusMetric(body, c.metric, c.labels)
			if ok != c.wantOK {
				t.Fatalf("ok 期望 %v，实际 %v", c.wantOK, ok)
			}
			if ok && got != c.want {
				t.Errorf("值期望 %v，实际 %v", c.want, got)
			}
		})
	}
}

// TestParsePrometheusMetricLabelWithComma 验证标签值内含逗号时解析正确。
// 朴素地按逗号切分会把这种标签切坏，导致指标永远解析不到。
func TestParsePrometheusMetricLabelWithComma(t *testing.T) {
	body := `metric_with_comma{desc="a,b,c",model_name="qwen"} 42`
	got, ok := ParsePrometheusMetric(body, "metric_with_comma", map[string]string{"model_name": "qwen"})
	if !ok {
		t.Fatal("应能解析到指标")
	}
	if got != 42 {
		t.Errorf("期望 42，实际 %v", got)
	}
}

// TestForceOpenAndHealthy 覆盖管理接口的手动摘除与恢复。
func TestForceOpenAndHealthy(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.ForceOpen()
	s := inst.Snapshot()
	if s.Breaker != BreakerOpen || s.Healthy {
		t.Errorf("手动摘除后应为 open 且不健康，实际 %s/%v", s.Breaker, s.Healthy)
	}

	inst.ForceHealthy()
	s = inst.Snapshot()
	if s.Breaker != BreakerClosed || !s.Healthy {
		t.Errorf("手动恢复后应为 closed 且健康，实际 %s/%v", s.Breaker, s.Healthy)
	}
}

// TestInstancesIsolation 验证多实例状态互不影响。
func TestInstancesIsolation(t *testing.T) {
	reg := testRegistry()
	reg.Get("e1").ForceOpen()

	if got := reg.Get("e1").Snapshot().Breaker; got != BreakerOpen {
		t.Errorf("e1 应为 open，实际 %s", got)
	}
	if got := reg.Get("e2").Snapshot().Breaker; got != BreakerClosed {
		t.Errorf("e2 应保持 closed，实际 %s", got)
	}
}
