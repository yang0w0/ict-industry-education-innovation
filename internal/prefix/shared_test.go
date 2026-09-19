package prefix

import (
	"context"
	"fmt"
	"os"
	"testing"
	"time"
)

// 这些测试需要一个**真实 Redis**：跨副本共享的价值恰恰在于"两个进程能看到同一份
// 数据"，用假实现只能证明接口调对了，证明不了与真实 Redis 的互操作
// （哈希字段、TTL、SCAN 游标）。没有 Redis 时跳过而不是失败——
// 否则会把"必须装 Redis"这个环境依赖带进交付物。

func testShared(t *testing.T) SharedStore {
	t.Helper()
	addr := os.Getenv("ROUTECACHE_TEST_REDIS")
	if addr == "" {
		addr = "127.0.0.1:6379"
	}
	s, err := NewRedisShared(RedisSharedOptions{
		Addr:      addr,
		KeyPrefix: "routecache:test:affinity:",
		TTL:       time.Minute,
	})
	if err != nil {
		t.Skipf("跳过：连不上 Redis（%s）：%v", addr, err)
	}
	t.Cleanup(func() {
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = clearShared(ctx, s)
		if c, ok := s.(*redisShared); ok {
			_ = c.Close()
		}
	})
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = clearShared(ctx, s)
	return s
}

// TestSharedAffinityVisibleAcrossReplicas 是本项能力的核心验证。
//
// 场景：副本 A 观察到"前缀 P 由实例 e1 服务过"，副本 B 此前完全不知道 P。
// 期望 B 同步之后也能看到这条记录——这正是"亲和路由的命中率不随副本数下降"
// 的前提。若做不到，4 个副本各记 1/4 流量，亲和的价值会被副本数抵消掉。
func TestSharedAffinityVisibleAcrossReplicas(t *testing.T) {
	shared := testShared(t)
	ctx := context.Background()

	// 两个独立的目录实例，模拟两个网关副本。
	a := NewDirectory(Options{TTL: time.Minute, Shared: shared})
	b := NewDirectory(Options{TTL: time.Minute, Shared: shared})

	if !a.SharedEnabled() || !b.SharedEnabled() {
		t.Fatal("应已启用跨副本共享")
	}

	const ph = "prefix-hash-1"
	const inst = "e1"

	// 副本 B 一开始对 P 一无所知。
	if got := b.Weight(ph, inst); got != 0 {
		t.Fatalf("前置条件不成立：B 本来不该知道这个前缀，实际权重 %v", got)
	}

	// 副本 A 观察到一次。
	a.Observe(ph, inst)
	// Observe 是异步发布的，等它落地。
	time.Sleep(300 * time.Millisecond)

	// 副本 B 同步。
	merged, err := b.SyncFromShared(ctx)
	if err != nil {
		t.Fatalf("同步失败: %v", err)
	}
	if merged == 0 {
		t.Fatal("B 应当从共享存储合并到至少 1 条记录——" +
			"否则跨副本亲和没有生效，亲和命中率会随副本数下降")
	}

	if got := b.Weight(ph, inst); got <= 0 {
		t.Errorf("同步后 B 应当知道该前缀属于 %s，实际权重 %v", inst, got)
	}
}

// TestSharedMergesNewerTimestamp 验证合并取"更新的时间"而不是盲目覆盖。
//
// 为什么这条重要：亲和权重按时间衰减（越久没出现权重越低）。
// 若合并时用了旧时间，一个刚被服务过的实例会显示成"很久没出现"，
// 权重被算低，进而被排到后面——正好与亲和的目的相反。
//
// 断言方式说明（这里踩过一次坑）：不能简单地比较"合并前后的权重大小"。
// 权重本身随时间单调衰减，两个不同时刻测到的权重天然不可比——
// 第一版测试就是这样误报的（合并后的 0.995 < 合并前的 1.0，
// 但那只是 300ms 的正常衰减，与合并逻辑无关）。
//
// 正确做法是设置一个**对照目录**：它只保留 B 的旧记录、不参与同步。
// 若合并真的取了较新的时间，B 的权重必然高于对照目录的权重。
func TestSharedMergesNewerTimestamp(t *testing.T) {
	shared := testShared(t)
	ctx := context.Background()

	a := NewDirectory(Options{TTL: time.Minute, Shared: shared})
	b := NewDirectory(Options{TTL: time.Minute, Shared: shared})
	// 对照组：只记录 B 的旧观察，之后不再更新。
	control := NewDirectory(Options{TTL: time.Minute})

	const ph = "prefix-hash-2"
	const inst = "e1"

	// B 与对照组同时记录一条旧观察。
	b.Observe(ph, inst)
	control.Observe(ph, inst)

	// 等足够长的时间，让"新旧时间戳"的差别明显大于测量噪声。
	time.Sleep(600 * time.Millisecond)

	// A 记录一条更新鲜的观察。
	a.Observe(ph, inst)
	time.Sleep(300 * time.Millisecond)

	if _, err := b.SyncFromShared(ctx); err != nil {
		t.Fatalf("同步失败: %v", err)
	}

	got := b.Weight(ph, inst)
	ref := control.Weight(ph, inst)
	if got <= ref {
		t.Errorf("合并后 B 的权重（%.4f）应高于只保留旧记录的对照目录（%.4f）——"+
			"说明合并时用了更旧的时间戳，会把刚服务过的实例判低", got, ref)
	}
	t.Logf("合并后权重=%.4f，仅旧记录的对照=%.4f", got, ref)
}

// TestSharedDisabledIsNoop 验证未启用共享时目录行为与之前完全一致。
//
// 单副本部署不该因为"加了共享能力"而多出任何开销或行为变化。
func TestSharedDisabledIsNoop(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute})
	if d.SharedEnabled() {
		t.Fatal("未传 Shared 时不应报告共享已启用")
	}
	// 同步应当是空操作而不是报错（否则定时同步循环会刷错误日志）。
	merged, err := d.SyncFromShared(context.Background())
	if err != nil || merged != 0 {
		t.Errorf("未启用共享时同步应为空操作，实际 merged=%d err=%v", merged, err)
	}
	// 本地行为不受影响。
	d.Observe("ph", "e1")
	if got := d.Weight("ph", "e1"); got <= 0 {
		t.Errorf("本地记录应当正常工作，实际权重 %v", got)
	}
}

// TestSharedForgetRemovesAcrossReplicas 验证实例下线时共享记录也被清除。
func TestSharedForgetRemovesAcrossReplicas(t *testing.T) {
	shared := testShared(t)
	ctx := context.Background()

	a := NewDirectory(Options{TTL: time.Minute, Shared: shared})
	b := NewDirectory(Options{TTL: time.Minute, Shared: shared})

	const ph = "prefix-hash-3"
	const inst = "e-down"

	a.Observe(ph, inst)
	time.Sleep(300 * time.Millisecond)

	// 实例下线：A 调用 Forget。
	a.Forget(inst)
	time.Sleep(400 * time.Millisecond)

	// B 同步后不应再看到这个已下线的实例。
	if _, err := b.SyncFromShared(ctx); err != nil {
		t.Fatalf("同步失败: %v", err)
	}
	if got := b.Weight(ph, inst); got > 0 {
		t.Errorf("已下线实例的共享记录应被清除，实际 B 仍看到权重 %v——"+
			"这会把流量持续引向一个不存在的节点", got)
	}
}

// TestSharedClearRemovesSharedState 验证 Clear 会连共享层一起清。
//
// 对照实验每一轮都调 Clear 把状态拉回起点。若只清本地，
// 下一次同步会把记录原样拉回来，表现为"reset 之后亲和立刻又有了"。
func TestSharedClearRemovesSharedState(t *testing.T) {
	shared := testShared(t)
	ctx := context.Background()

	a := NewDirectory(Options{TTL: time.Minute, Shared: shared})
	b := NewDirectory(Options{TTL: time.Minute, Shared: shared})

	const ph = "prefix-hash-4"
	a.Observe(ph, "e1")
	time.Sleep(300 * time.Millisecond)

	a.Clear()
	// Clear 里的共享清理是异步的，给它一点时间。
	time.Sleep(500 * time.Millisecond)

	if _, err := b.SyncFromShared(ctx); err != nil {
		t.Fatalf("同步失败: %v", err)
	}
	if got := b.Weight(ph, "e1"); got > 0 {
		t.Errorf("Clear 之后共享层应已清空，实际 B 仍合并到权重 %v——"+
			"对照实验的起点会因此不干净", got)
	}
}

// TestSharedPublishFailureDoesNotBreakLocal 验证共享层故障不影响本地亲和。
//
// 共享是**增强**而不是单点：Redis 抖动时，本副本的亲和必须照常工作。
// 若把共享做成必需依赖，就等于给一个纯优化项引入了新的故障点。
func TestSharedPublishFailureDoesNotBreakLocal(t *testing.T) {
	// 指向一个必然连不上的地址，但绕过构造时的连通性检查，
	// 直接构造一个"连不上"的后端来模拟运行期故障。
	broken := &brokenShared{}
	d := NewDirectory(Options{TTL: time.Minute, Shared: broken})

	d.Observe("ph", "e1")
	if got := d.Weight("ph", "e1"); got <= 0 {
		t.Error("共享层故障时本地记录仍必须生效——" +
			"否则一个纯优化项会把网关的核心能力拖垮")
	}
	// 同步失败应返回错误而不是 panic，且计数被记录。
	if _, err := d.SyncFromShared(context.Background()); err == nil {
		t.Error("同步失败时应返回错误，便于上层观测")
	}
	if d.Stats().SharedErrors == 0 {
		t.Error("共享错误应被计数，否则故障是隐形的")
	}
}

// brokenShared 模拟一个持续故障的共享后端。
type brokenShared struct{}

func (brokenShared) Publish(context.Context, string, string, time.Time) error {
	return fmt.Errorf("模拟共享存储故障")
}
func (brokenShared) Snapshot(context.Context) (map[string]map[string]time.Time, error) {
	return nil, fmt.Errorf("模拟共享存储故障")
}
func (brokenShared) Forget(context.Context, string) error {
	return fmt.Errorf("模拟共享存储故障")
}
