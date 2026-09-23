package cache

import (
	"fmt"
	"testing"
	"time"
)

// TestL2PromotionPolicyExperiment is a deterministic, in-memory experiment.
// It compares unconditional backfill with a simplified two-hit model and a
// no-promotion control under a deliberately scan-heavy workload. Production
// uses the bounded Count-Min Sketch and LRU-victim comparison in admission.go;
// this model intentionally isolates only the frequency threshold.
func TestL2PromotionPolicyExperiment(t *testing.T) {
	trace := scanHeavyTrace()
	results := []promotionExperimentResult{
		runPromotionExperiment(trace, promoteImmediately),
		runPromotionExperiment(trace, promoteOnSecondHit),
		runPromotionExperiment(trace, neverPromote),
	}

	for _, r := range results {
		t.Logf(
			"policy=%s l1_hits=%d l1_misses=%d l1_evictions=%d l2_hits=%d elapsed=%s",
			r.policy, r.l1.Hits, r.l1.Misses, r.l1.Evictions, r.l2.Hits, r.elapsed,
		)
	}

	immediate, second, never := results[0], results[1], results[2]
	if immediate.l1.Evictions == 0 {
		t.Fatal("扫描型轨迹应使立即回填策略发生 L1 淘汰")
	}
	if second.l1.Evictions >= immediate.l1.Evictions {
		t.Fatalf("二次命中准入应减少 L1 淘汰：immediate=%d second=%d", immediate.l1.Evictions, second.l1.Evictions)
	}
	if second.l2.Hits >= immediate.l2.Hits {
		t.Fatalf("预热后的二次命中准入应减少 L2 读取：immediate=%d second=%d", immediate.l2.Hits, second.l2.Hits)
	}
	if never.l1.Hits != 0 {
		t.Fatalf("不回填策略不应有 L1 命中，实际=%d", never.l1.Hits)
	}
}

var benchmarkPromotionResult promotionExperimentResult

// BenchmarkL2PromotionPolicies measures only local cache work. Redis RTT and
// serialization are deliberately absent, so this is useful for comparing the
// admission bookkeeping overhead, not for predicting end-to-end latency.
func BenchmarkL2PromotionPolicies(b *testing.B) {
	trace := scanHeavyTrace()
	for _, policy := range []promotionPolicy{promoteImmediately, promoteOnSecondHit, neverPromote} {
		b.Run(string(policy), func(b *testing.B) {
			b.ReportAllocs()
			b.ResetTimer()
			for i := 0; i < b.N; i++ {
				benchmarkPromotionResult = runPromotionExperiment(trace, policy)
			}
		})
	}
}

type promotionPolicy string

const (
	promoteImmediately promotionPolicy = "immediate_backfill"
	promoteOnSecondHit promotionPolicy = "two_hit_model"
	neverPromote       promotionPolicy = "no_backfill"
)

type promotionExperimentResult struct {
	policy  promotionPolicy
	l1      StoreStats
	l2      StoreStats
	elapsed time.Duration
}

func runPromotionExperiment(trace []string, policy promotionPolicy) promotionExperimentResult {
	const l1Capacity = 64
	l1 := NewLRUStore(l1Capacity, time.Hour)
	l2 := NewMemoryStore(len(trace)+1, time.Hour)

	seen := make(map[string]uint8)
	now := time.Now()
	for _, key := range uniqueKeys(trace) {
		if err := l2.Set(key, &Entry{Value: []byte(key), StoredAt: now}); err != nil {
			panic(fmt.Sprintf("预置 L2 失败: %v", err))
		}
	}

	start := time.Now()
	for _, key := range trace {
		if _, ok := l1.Get(key); ok {
			continue
		}

		entry, ok := l2.Get(key)
		if !ok {
			panic("实验轨迹中的 key 必须预置在 L2: " + key)
		}

		switch policy {
		case promoteImmediately:
			promoteToL1(l1, key, entry)
		case promoteOnSecondHit:
			seen[key]++
			if seen[key] >= 2 {
				promoteToL1(l1, key, entry)
			}
		case neverPromote:
			// 对照组：L2 命中后直接返回，不写本地层。
		default:
			panic("未知实验策略: " + string(policy))
		}
	}

	return promotionExperimentResult{
		policy:  policy,
		l1:      l1.Stats(),
		l2:      l2.Stats(),
		elapsed: time.Since(start),
	}
}

func promoteToL1(l1 Store, key string, entry *Entry) {
	// 与 Orchestrator.Lookup 的 L2 回填语义一致：L1 必须按自己的 TTL 计时。
	cp := *entry
	cp.ExpiresAt = time.Time{}
	if err := l1.Set(key, &cp); err != nil {
		panic(fmt.Sprintf("回填 L1 失败: %v", err))
	}
}

func scanHeavyTrace() []string {
	keys := make([]string, 0, 64+10*(256+32))
	// 先让热点各出现两次，使二次命中策略也完成预热。
	for round := 0; round < 2; round++ {
		for i := 0; i < 32; i++ {
			keys = append(keys, fmt.Sprintf("hot-%02d", i))
		}
	}

	// 每轮扫过大量只访问一次的键，再访问一遍热点。
	// 这模拟 L2 含大量跨副本冷数据、当前副本只需要保留稳定热点的情形。
	for round := 0; round < 10; round++ {
		for i := 0; i < 256; i++ {
			keys = append(keys, fmt.Sprintf("scan-%02d-%03d", round, i))
		}
		for i := 0; i < 32; i++ {
			keys = append(keys, fmt.Sprintf("hot-%02d", i))
		}
	}
	return keys
}

func uniqueKeys(keys []string) []string {
	seen := make(map[string]struct{}, len(keys))
	unique := make([]string, 0, len(keys))
	for _, key := range keys {
		if _, ok := seen[key]; ok {
			continue
		}
		seen[key] = struct{}{}
		unique = append(unique, key)
	}
	return unique
}
