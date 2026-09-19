package cache

import (
	"context"
	"fmt"
	"testing"
	"time"
)

// zeroTemp 是一个指向 0 的指针，代表「确定性的、可缓存的」请求。
//
// temperature 用指针而不是值，是为了区分「没传」与「传了 0」：
// 前者按调用方默认（不可缓存），后者是明确的确定性请求（可缓存）。
var zeroTemp = 0.0

// TestPurgeAllClearsManyKeysAcrossScanPages 验证大量键时也能**一次**清干净。
//
// 为什么需要"大量"：Redis 的 SCAN 是游标分页的，键数少于一页时
// 根本走不到分页逻辑。实测正是键少的时候出现过"清一次还有残留、
// 再清一次才归零"的现象——单页测试永远发现不了这类问题。
// 1200 个键足以跨多页（COUNT 提示 500），从而真正覆盖游标循环。
func TestPurgeAllClearsManyKeysAcrossScanPages(t *testing.T) {
	addr := testRedisAddr(t)
	s, err := NewRedisStore(RedisStoreOptions{
		Addr: addr, KeyPrefix: "routecache:test:many:", TTL: time.Minute,
	})
	if err != nil {
		t.Fatalf("创建失败: %v", err)
	}
	rs := s.(*redisStore)
	defer rs.Close()
	defer rs.PurgeAll()

	const n = 1200
	for i := 0; i < n; i++ {
		if err := s.Set(fmt.Sprintf("k%04d", i), &Entry{Value: []byte("v"), StoredAt: time.Now()}); err != nil {
			t.Fatalf("写入第 %d 个键失败: %v", i, err)
		}
	}

	// 用管理员视角数一遍键，绕开 Stats() 的 5 秒缓存。
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	countKeys := func() int {
		var cursor uint64
		total := 0
		for {
			keys, next, err := rs.client.Scan(ctx, cursor, rs.prefix+"*", 500).Result()
			if err != nil {
				t.Fatalf("SCAN 失败: %v", err)
			}
			total += len(keys)
			cursor = next
			if cursor == 0 {
				return total
			}
		}
	}

	if before := countKeys(); before < n {
		t.Fatalf("前置条件不成立：期望写入 %d 个键，实际只有 %d", n, before)
	}

	// **只调用一次** PurgeAll，就应当清干净。
	if deleted := rs.PurgeAll(); deleted < n {
		t.Errorf("PurgeAll 报告删除 %d 个，少于写入的 %d 个", deleted, n)
	}
	if after := countKeys(); after != 0 {
		t.Errorf("PurgeAll 之后仍有 %d 个键残留（写入 %d 个）——"+
			"调用方无法知道要清几次才干净，对照实验的起点就不一致了", after, n)
	}
}

// TestResetPurgesAllLayersIncludingRedis 验证编排器的 Reset 会真正清空 **Redis L2**。
//
// 为什么必须补这条测试：已有的 Redis 测试都是直接调 redisStore.PurgeAll，
// 绕过了 MultiStore 与 Orchestrator。而真实的清空路径是
//
//	/debug/cache?action=reset → Orchestrator.Reset → MultiStore.PurgeAll → 各层.PurgeAll
//
// 这条链上任何一环漏掉，Redis 里的旧条目都会留下来。后果不是"缓存没清干净"
// 这么轻：对照实验每一轮都依赖 Reset 把两个面拉回同一起点，
// 清不掉就会让下一轮命中率虚高、两轮不再可比——实测中正是这样发现的。
func TestResetPurgesAllLayersIncludingRedis(t *testing.T) {
	addr := testRedisAddr(t)

	o, err := New(Options{
		L1Capacity: 100,
		L1TTL:      time.Minute,
		L2Driver:   "redis",
		L2Addr:     addr,
		L2TTL:      30 * time.Minute,
		LockTTL:    30 * time.Second,
		Policy:     DefaultPolicy(),
	})
	if err != nil {
		t.Fatalf("创建编排器失败: %v", err)
	}
	defer o.Reset()

	in := baseKeyInput()
	lookup, err := o.Lookup(in, CheckInput{Temperature: &zeroTemp})
	if err != nil {
		t.Fatalf("查询失败: %v", err)
	}
	if err := o.Store(lookup.Key, []byte(`{"a":1}`), "application/json", false); err != nil {
		t.Fatalf("写入失败: %v", err)
	}

	// 前置条件：L2 里确实有东西。
	if got := o.l2.Stats().Entries; got == 0 {
		t.Fatal("前置条件不成立：写入后 L2 应有条目（说明根本没写进 Redis）")
	}

	o.Reset()

	if got := o.l2.(*redisStore).Stats().Entries; got != 0 {
		t.Errorf("Reset 后 Redis L2 应被清空，实际仍有 %d 个条目——"+
			"对照实验每一轮都依赖 Reset 把状态拉回起点，清不掉会让两轮不可比", got)
	}
	if got := o.l1.Stats().Entries; got != 0 {
		t.Errorf("Reset 后 L1 应被清空，实际仍有 %d 个条目", got)
	}
}

// TestLayerTTLsAreIndependent 验证 L1 与 L2 各自按自己的 TTL 过期。
//
// 复现并锁住一个实测缺陷：Entry 是指针，各层在 Set 时按自己的 TTL 填充
// ExpiresAt。若把同一个指针传给所有层，**先写入的那层就替所有层定了过期时间**。
// 由于写入顺序是 L1 → L2，L1 的短 TTL 会覆盖 L2 的长 TTL——
// 实测在 Redis 里看到的 TTL 是 29 秒而不是配置的 1800 秒。
//
// 后果很严重但不是"少缓存一会儿"这么轻：L2 是跨副本共享层，
// 它与 L1 同时过期意味着多副本部署时"一份数据被所有副本共用"
// 这个核心价值完全丧失，而所有指标看起来仍然正常。
func TestLayerTTLsAreIndependent(t *testing.T) {
	addr := testRedisAddr(t)

	o, err := New(Options{
		L1Capacity: 100,
		// L1 故意配成极短，L2 配长：两者必须互不影响。
		L1TTL:    300 * time.Millisecond,
		L2Driver: "redis",
		L2Addr:   addr,
		L2TTL:    10 * time.Minute,
		LockTTL:  30 * time.Second,
		Policy:   DefaultPolicy(),
	})
	if err != nil {
		t.Fatalf("创建编排器失败: %v", err)
	}
	defer o.Reset()

	in := baseKeyInput()
	lookup, err := o.Lookup(in, CheckInput{Temperature: &zeroTemp})
	if err != nil {
		t.Fatalf("查询失败: %v", err)
	}
	if err := o.Store(lookup.Key, []byte(`{"a":1}`), "application/json", false); err != nil {
		t.Fatalf("写入失败: %v", err)
	}

	// 直接问 Redis 这条键还剩多久。
	rs := o.l2.(*redisStore)
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	ttl, err := rs.client.TTL(ctx, rs.redisKey(lookup.Key.String())).Result()
	if err != nil {
		t.Fatalf("查询 Redis TTL 失败: %v", err)
	}

	// L1 的 TTL 是 300ms，L2 是 10 分钟。若这里看到的是 0.3 秒左右，
	// 说明 L1 的短 TTL 泄漏到了 L2。
	if ttl < 5*time.Minute {
		t.Errorf("Redis 中该键的 TTL 只有 %v，而 L2 配置是 10 分钟——"+
			"说明 L1 的短 TTL 覆盖了 L2 的长 TTL（各层必须用各自的 Entry 副本）", ttl)
	}

	// 反向确认：L1 应当**很快**过期，说明它确实按自己的短 TTL 工作。
	time.Sleep(600 * time.Millisecond)
	if _, ok := o.l1.Get(lookup.Key.String()); ok {
		t.Error("L1 超过自己的 TTL 后仍命中，说明 L1 用了 L2 的长 TTL")
	}

	// 而 L2 仍然有效——这正是"L1 短、L2 长"该有的形态。
	if _, ok := o.l2.Get(lookup.Key.String()); !ok {
		t.Error("L2 在自己的 TTL 内不应失效")
	}
}
