package registry

import (
	"testing"
	"time"
)

// TestUpdateMetricsTreatsMissingFieldAsUnknown 是本轮修复的核心回归测试。
//
// 修复前的缺陷：UpdateMetrics 无条件把 BackendRunningVal 与 QueueDepthVal
// 置为 true，即使这两个指标一个都没解析出来。也就是说"未知"被当成了
// "0 且有效"。真机上的后果很具体——llama.cpp 未开 --metrics 时 /metrics
// 返回 501，采集器一路走到 MarkMetricsStale 之前，如果后端返回的是
// HTTP 200 但指标名不匹配（换了引擎、指标名变了），运行数就会被写成 0，
// 调度器于是认为这个忙碌节点完全空闲，把流量灌进去。
//
// 本测试锁定三条语义：
//  1. 只在本次真的采到的字段上覆盖值与有效位；
//  2. 没采到的字段保持原值和原有效位（不清零）；
//  3. 一个字段都没采到时不算"采集成功"，置信度不回升。
func TestUpdateMetricsTreatsMissingFieldAsUnknown(t *testing.T) {
	inst := &Instance{ID: "e1", Model: "m1", URL: "http://x", MaxCtx: 4096}

	// 第一次采集：三路都有值。
	inst.UpdateMetrics(BackendMetrics{
		GPUUsage: Some(0.42),
		Running:  Some(int64(7)),
		Waiting:  Some(int64(3)),
	})
	s := inst.Snapshot().Signals
	if !s.GPUValid || !s.BackendRunningVal || !s.QueueDepthVal {
		t.Fatalf("三路齐全时应全部有效: %+v", s)
	}
	if s.BackendRunning != 7 || s.QueueDepth != 3 || s.GPUUsage != 0.42 {
		t.Fatalf("值写入错误: %+v", s)
	}
	firstScrapeAt := s.MetricsScrapedAt
	if firstScrapeAt.IsZero() {
		t.Fatal("successful backend metrics update must record a scrape timestamp")
	}

	// 第二次采集：只有 GPU 解析出来（模拟指标名变了 / 部分端点异常）。
	inst.UpdateMetrics(BackendMetrics{GPUUsage: Some(0.51)})
	s = inst.Snapshot().Signals

	if !s.GPUValid || s.GPUUsage != 0.51 {
		t.Fatalf("GPU 应被更新为 0.51: %+v", s)
	}
	// 这是本次修复的关键断言：没采到的字段必须保持"无效"...
	if s.BackendRunningVal || s.QueueDepthVal {
		t.Errorf("未采集到的字段必须保持无效，否则等于把未知当成 0 且有效: runningVal=%v queueVal=%v",
			s.BackendRunningVal, s.QueueDepthVal)
	}
	// ...而且旧值不能被清零（清零会让忙碌节点看起来空闲）。
	if s.BackendRunning != 7 || s.QueueDepth != 3 {
		t.Errorf("未采集到的字段应保留旧值，实际 running=%d queue=%d", s.BackendRunning, s.QueueDepth)
	}
	if s.MetricsScrapedAt.Before(firstScrapeAt) || s.MetricsScrapedAt.IsZero() {
		t.Errorf("successful partial scrape should advance backend scrape timestamp: first=%s next=%s", firstScrapeAt, s.MetricsScrapedAt)
	}
}

// TestUpdateMetricsPartialFieldsDoNotRaiseConfidenceWhenEmpty 验证
// "HTTP 200 但一个字段都没解析到"不会被记成一次成功采集。
func TestUpdateMetricsPartialFieldsDoNotRaiseConfidenceWhenEmpty(t *testing.T) {
	inst := &Instance{ID: "e1", Model: "m1", URL: "http://x", MaxCtx: 4096}

	inst.UpdateMetrics(BackendMetrics{Running: Some(int64(1))})
	before := inst.Snapshot().Signals.MetricsConfidence
	if before <= 0 {
		t.Fatalf("一次有效采集后置信度应大于 0，实际 %v", before)
	}

	// 空结果：置信度不回升，也不应被当作成功。
	inst.UpdateMetrics(BackendMetrics{Source: "llamacpp"})
	after := inst.Snapshot().Signals.MetricsConfidence
	if after > before {
		t.Errorf("空采集不应提升置信度：before=%v after=%v", before, after)
	}
	if got := inst.Snapshot().Signals.MetricsScrapedAt; got.IsZero() {
		t.Error("an empty parse must not fabricate a successful scrape timestamp")
	}
}

// TestMarkMetricsStaleKeepsValuesLowersConfidence 验证采集失败时的
// "保留旧值 + 降低置信度"语义。
//
// 为什么不能清零：清零会让一个健康的忙碌节点看起来完全空闲，
// 从而被灌入大量流量——典型的"监控断链导致雪崩"。
func TestMarkMetricsStaleKeepsValuesLowersConfidence(t *testing.T) {
	inst := &Instance{ID: "e1", Model: "m1", URL: "http://x", MaxCtx: 4096}

	// 连续成功采集把置信度升到 1。
	for i := 0; i < 8; i++ {
		inst.UpdateMetrics(BackendMetrics{
			GPUUsage: Some(0.9), Running: Some(int64(11)), Waiting: Some(int64(4)),
		})
	}
	s := inst.Snapshot().Signals
	if s.MetricsConfidence != 1 {
		t.Fatalf("连续成功后置信度应到 1，实际 %v", s.MetricsConfidence)
	}

	inst.MarkMetricsStale("指标采集失败: connection refused")
	s = inst.Snapshot().Signals

	if s.GPUValid || s.BackendRunningVal || s.QueueDepthVal {
		t.Errorf("采集失败后三路有效位都应转 false: %+v", s)
	}
	if s.GPUUsage != 0.9 || s.BackendRunning != 11 || s.QueueDepth != 4 {
		t.Errorf("采集失败不得清零：值必须保留，实际 gpu=%v running=%d queue=%d",
			s.GPUUsage, s.BackendRunning, s.QueueDepth)
	}
	if s.MetricsConfidence != 0.5 {
		t.Errorf("置信度应减半到 0.5，实际 %v", s.MetricsConfidence)
	}
	if s.MetricsStaleReason == "" {
		t.Error("应记录失败原因，供诊断接口展示")
	}

	// 连续失败应快速衰减到接近 0，而不是停在 0.5。
	for i := 0; i < 6; i++ {
		inst.MarkMetricsStale("still down")
	}
	if c := inst.Snapshot().Signals.MetricsConfidence; c > 0.05 {
		t.Errorf("连续失败后置信度应衰减到接近 0，实际 %v", c)
	}
}

// TestUpdateMetricsRecoversConfidence 验证恢复采集后置信度回升。
func TestUpdateMetricsRecoversConfidence(t *testing.T) {
	inst := &Instance{ID: "e1", Model: "m1", URL: "http://x", MaxCtx: 4096}
	inst.UpdateMetrics(BackendMetrics{Running: Some(int64(1))})
	inst.MarkMetricsStale("down")
	inst.MarkMetricsStale("down")

	if c := inst.Snapshot().Signals.MetricsConfidence; c >= 0.5 {
		t.Fatalf("两次失败后应低于 0.5，实际 %v", c)
	}

	inst.UpdateMetrics(BackendMetrics{Running: Some(int64(2))})
	s := inst.Snapshot().Signals
	if s.MetricsConfidence <= 0.25 {
		t.Errorf("恢复采集后置信度应回升，实际 %v", s.MetricsConfidence)
	}
	if s.MetricsStaleReason != "" {
		t.Errorf("成功采集后应清除失败原因，实际 %q", s.MetricsStaleReason)
	}
}

// TestUpdateMetricsBackendThroughput 验证吞吐与前缀缓存计数字段。
//
// 这两组字段不是展示用的：吞吐用来校准"预计等待时间"，
// 前缀缓存命中数用来把前缀亲和从"推测"变成"可验证"。
func TestUpdateMetricsBackendThroughput(t *testing.T) {
	inst := &Instance{ID: "e1", Model: "m1", URL: "http://x", MaxCtx: 4096}
	before := time.Now()

	inst.UpdateMetrics(BackendMetrics{
		PromptTokensPS:     Some(812.5),
		DecodeTokensPS:     Some(33.5),
		PrefixCachedTokens: Some(int64(4096)),
	})
	s := inst.Snapshot().Signals

	if !s.BackendPromptTokensPSVal || s.BackendPromptTokensPS != 812.5 {
		t.Errorf("prefill 吞吐未写入: %+v", s)
	}
	if !s.BackendDecodeTokensPSVal || s.BackendDecodeTokensPS != 33.5 {
		t.Errorf("decode 吞吐未写入: %+v", s)
	}
	if !s.BackendPrefixCachedTokensVal || s.BackendPrefixCachedTokens != 4096 {
		t.Errorf("前缀缓存命中计数未写入: %+v", s)
	}
	if s.BackendPrefixCachedAt.Before(before) {
		t.Error("前缀缓存计数应记录读取时刻（累计量需要时间维度才能换算成速率）")
	}

	// 未采到时保持未知。
	inst.UpdateMetrics(BackendMetrics{Running: Some(int64(1))})
	s = inst.Snapshot().Signals
	if s.BackendPromptTokensPSVal {
		t.Error("未采集到的吞吐字段必须保持无效")
	}
}

func TestUpdateMetricsPrefixCacheRateHandlesCounterReset(t *testing.T) {
	inst := &Instance{}
	inst.UpdateMetrics(BackendMetrics{
		PrefixCachedTokens: Some(int64(100)),
		PrefixCacheQueries: Some(int64(200)),
	})
	if got := inst.Snapshot().Signals; got.BackendPrefixCacheHitRateVal {
		t.Fatalf("首次采样只应建立基线，实际命中率有效: %+v", got)
	}

	inst.UpdateMetrics(BackendMetrics{
		PrefixCachedTokens: Some(int64(140)),
		PrefixCacheQueries: Some(int64(250)),
	})
	if got := inst.Snapshot().Signals; !got.BackendPrefixCacheHitRateVal || got.BackendPrefixCacheHitRate != 0.8 {
		t.Fatalf("增量命中率应为 0.8，实际 %+v", got)
	}

	// 引擎重启后 Prometheus counter 从零重新开始；本轮不得计算负增量。
	inst.UpdateMetrics(BackendMetrics{
		PrefixCachedTokens: Some(int64(4)),
		PrefixCacheQueries: Some(int64(10)),
	})
	if got := inst.Snapshot().Signals; got.BackendPrefixCacheHitRateVal {
		t.Fatalf("计数器重置轮必须无效，实际 %+v", got)
	}

	inst.UpdateMetrics(BackendMetrics{
		PrefixCachedTokens: Some(int64(12)),
		PrefixCacheQueries: Some(int64(20)),
	})
	if got := inst.Snapshot().Signals; !got.BackendPrefixCacheHitRateVal || got.BackendPrefixCacheHitRate != 0.8 {
		t.Fatalf("重置后的下一轮应恢复为 0.8，实际 %+v", got)
	}
}
