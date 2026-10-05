package config

import "testing"

// T1 回归：cache.l2 的 Redis 连接池与超时是**新增**键，0 必须保持「未配置」语义。
//
// 三条断言分别对应三件必须成立的事：
//  1. 不写新键的旧配置 → 字段全为 0，装配层据此走 M8 的兜底默认值
//     （64 / 2 / 2000ms / 500ms），行为与改动前逐位一致；
//  2. 显式写值 → 原样解析，不被默认值覆盖；
//  3. 负数 → 加载即失败（允许负数只会把「配错了」变成「静默按默认值跑」）。
func TestL2RedisTuningKeys(t *testing.T) {
	absent, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatalf("不写新键的配置应当能加载: %v", err)
	}
	if absent.Cache.L2.RedisPoolSize != 0 || absent.Cache.L2.RedisMinIdleConns != 0 ||
		absent.Cache.L2.RedisDialTimeoutMS != 0 || absent.Cache.L2.RedisReadTimeoutMS != 0 {
		t.Fatalf("不写新键时应当全为 0（=未配置），实际 pool=%d minIdle=%d dial=%d read=%d",
			absent.Cache.L2.RedisPoolSize, absent.Cache.L2.RedisMinIdleConns,
			absent.Cache.L2.RedisDialTimeoutMS, absent.Cache.L2.RedisReadTimeoutMS)
	}

	configured, err := Load(writeTemp(t, validConfig+`
cache:
  l2:
    driver: redis
    redis_addr: "127.0.0.1:6379"
    redis_pool_size: 16
    redis_min_idle_conns: 8
    redis_dial_timeout_ms: 750
    redis_read_timeout_ms: 1500
`))
	if err != nil {
		t.Fatalf("显式配置新键后应当能加载: %v", err)
	}
	if configured.Cache.L2.RedisPoolSize != 16 || configured.Cache.L2.RedisMinIdleConns != 8 ||
		configured.Cache.L2.RedisDialTimeoutMS != 750 || configured.Cache.L2.RedisReadTimeoutMS != 1500 {
		t.Fatalf("显式配置未原样生效: pool=%d minIdle=%d dial=%d read=%d",
			configured.Cache.L2.RedisPoolSize, configured.Cache.L2.RedisMinIdleConns,
			configured.Cache.L2.RedisDialTimeoutMS, configured.Cache.L2.RedisReadTimeoutMS)
	}

	for _, body := range []string{
		"redis_pool_size: -1",
		"redis_min_idle_conns: -1",
		"redis_dial_timeout_ms: -1",
		"redis_read_timeout_ms: -1",
	} {
		if _, err := Load(writeTemp(t, validConfig+`
cache:
  l2:
    driver: redis
    redis_addr: "127.0.0.1:6379"
    `+body+`
`)); err == nil {
			t.Errorf("%s 为负数时应当在加载阶段失败", body)
		}
	}
}
