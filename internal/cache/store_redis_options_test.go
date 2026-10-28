package cache

import (
	"testing"
	"time"
)

// 本文件只验证 L2 Redis 的「配置 → 生效值」换算，不连真实 Redis。
//
// 为什么单独测 resolveRedisOptions 而不是 TestRedisStoreXXX 那样连一遍：
// NewRedisStore 启动时必须 PING（连不上就快速失败），
// 于是「不写新键时到底取到什么值」这件事在没有 Redis 的机器上根本测不到。
// 把换算抽成无副作用的函数后，兜底口径可以在任何环境下离线守住。

// TestResolveRedisOptionsDefaults 守住「不写新键的旧配置行为与改动前一致」。
//
// 改动前 store_redis.go 里是三个硬编码兜底（2s / 500ms / 30min）加两个硬编码
// 连接池参数（64 / 2）。现在它们由 RedisStoreOptions 传入，零值必须仍然落到
// 同一组值上——否则所有既有 YAML（都没写这几个新键）的行为会被悄悄改变。
func TestResolveRedisOptionsDefaults(t *testing.T) {
	dial, read, ttl, pool, minIdle := resolveRedisOptions(RedisStoreOptions{Addr: "127.0.0.1:6379"})
	if dial != 2*time.Second {
		t.Errorf("DialTimeout 兜底 = %v，期望 2s", dial)
	}
	if read != 500*time.Millisecond {
		t.Errorf("ReadTimeout 兜底 = %v，期望 500ms", read)
	}
	if ttl != 30*time.Minute {
		t.Errorf("TTL 兜底 = %v，期望 30min", ttl)
	}
	if pool != DefaultRedisPoolSize {
		t.Errorf("PoolSize 兜底 = %d，期望 %d", pool, DefaultRedisPoolSize)
	}
	if pool != 64 {
		t.Errorf("PoolSize 兜底 = %d，期望 64（改动前是硬编码 64）", pool)
	}
	if minIdle != DefaultRedisMinIdleConns {
		t.Errorf("MinIdleConns 兜底 = %d，期望 %d", minIdle, DefaultRedisMinIdleConns)
	}
	if minIdle != 2 {
		t.Errorf("MinIdleConns 兜底 = %d，期望 2（改动前是硬编码 2）", minIdle)
	}
}

// TestResolveRedisOptionsConfigured 验证显式配置的值原样生效，不被兜底覆盖。
func TestResolveRedisOptionsConfigured(t *testing.T) {
	dial, read, ttl, pool, minIdle := resolveRedisOptions(RedisStoreOptions{
		Addr:         "127.0.0.1:6379",
		DialTimeout:  750 * time.Millisecond,
		ReadTimeout:  1500 * time.Millisecond,
		TTL:          7 * time.Minute,
		PoolSize:     16,
		MinIdleConns: 8,
	})
	if dial != 750*time.Millisecond {
		t.Errorf("DialTimeout = %v，期望 750ms", dial)
	}
	if read != 1500*time.Millisecond {
		t.Errorf("ReadTimeout = %v，期望 1.5s", read)
	}
	if ttl != 7*time.Minute {
		t.Errorf("TTL = %v，期望 7min", ttl)
	}
	if pool != 16 {
		t.Errorf("PoolSize = %d，期望 16", pool)
	}
	if minIdle != 8 {
		t.Errorf("MinIdleConns = %d，期望 8", minIdle)
	}
}

// TestResolveRedisOptionsNegativeFallsBack 验证「0 与负数都按未配置处理」。
//
// 负值在 M0（internal/config）加载阶段就被拒（加载即失败）；这里再兜一层，
// 是为了让直接构造 RedisStoreOptions 的调用方也不会拿到一个负的超时或负的池大小。
func TestResolveRedisOptionsNegativeFallsBack(t *testing.T) {
	dial, read, ttl, pool, minIdle := resolveRedisOptions(RedisStoreOptions{
		Addr:         "127.0.0.1:6379",
		DialTimeout:  -1,
		ReadTimeout:  -1,
		TTL:          -1,
		PoolSize:     -1,
		MinIdleConns: -1,
	})
	if dial != 2*time.Second || read != 500*time.Millisecond || ttl != 30*time.Minute {
		t.Errorf("负值未回落到兜底: dial=%v read=%v ttl=%v", dial, read, ttl)
	}
	if pool != 64 || minIdle != 2 {
		t.Errorf("负值未回落到兜底: pool=%d minIdle=%d", pool, minIdle)
	}
}
