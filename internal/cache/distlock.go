package cache

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"time"

	"github.com/redis/go-redis/v9"
)

// distLock 是"跨副本领导者选举"的抽象。
//
// 它存在的理由：进程内的 SingleFlight 只能合并**同一个副本**上的并发请求。
// 多副本部署时，N 个副本同时收到同一个热点请求，各自都会去调一次后端——
// 合并的收益随副本数线性衰减（N 个副本就有 N 次重复推理）。
// 把领导权放到共享存储上，才能让"同一份答案只算一次"这件事跨副本成立。
//
// 语义要求（实现时必须满足，否则不如不加锁）：
//
//  1. **必须失败开放**：拿不到锁（Redis 抖动、超时）时应当照常执行后端调用，
//     而不是让请求失败或无限等待。加锁的目的是省算力，不是引入新的故障点。
//  2. **必须带租约**：持有者崩溃时锁要能自动过期，否则一个死掉的副本
//     会让这个 key 永久无人能算。
//  3. **释放必须是 token 校验的**：持有者超时后锁可能已被他人获得，
//     此时无条件 DEL 会误删别人的锁，导致两个副本同时执行。
type distLock interface {
	// Acquire 尝试获取锁。返回 true 表示本副本成为领导者。
	Acquire(ctx context.Context, key, token string) (bool, error)
	// Release 释放锁（仅当仍由本 token 持有时才真正删除）。
	Release(ctx context.Context, key, token string) error
}

// noopLock 是单机模式下的实现：永远获取成功。
//
// 用它而不是 nil 判断，可以让上层代码保持单一分支。
type noopLock struct{}

func (noopLock) Acquire(context.Context, string, string) (bool, error) { return true, nil }
func (noopLock) Release(context.Context, string, string) error         { return nil }

// redisLock 用 Redis 的 SET NX PX 实现带租约的领导者选举。
type redisLock struct {
	client *redis.Client
	prefix string
	ttl    time.Duration
}

// Redis executes the comparison and deletion atomically. A replacement lock
// token or cache entry is kept if it differs from the value the caller read.
var redisDeleteIfValueMatches = redis.NewScript(`
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
`)

func newRedisLock(client *redis.Client, prefix string, ttl time.Duration) distLock {
	if ttl <= 0 {
		ttl = 60 * time.Second
	}
	return &redisLock{client: client, prefix: prefix, ttl: ttl}
}

func (l *redisLock) redisKey(key string) string { return l.prefix + "lock:" + key }

func (l *redisLock) Acquire(ctx context.Context, key, token string) (bool, error) {
	ok, err := l.client.SetNX(ctx, l.redisKey(key), token, l.ttl).Result()
	if err != nil {
		// 失败开放：Redis 出问题时退化成本地合并，而不是让请求失败。
		return true, err
	}
	return ok, nil
}

func (l *redisLock) Release(ctx context.Context, key, token string) error {
	err := redisDeleteIfValueMatches.Run(ctx, l.client, []string{l.redisKey(key)}, token).Err()
	if err != nil && !errors.Is(err, redis.Nil) {
		return err
	}
	return nil
}

type redisLeaseResult struct {
	acquired bool
	err      error
}

func (o *Orchestrator) acquireReplicaLock(ctx context.Context, key, token string) (bool, error) {
	lockCtx, cancel := context.WithTimeout(ctx, 800*time.Millisecond)
	defer cancel()
	rs, redisBacked := o.l2.(*redisStore)
	if !redisBacked || ctx.Done() == nil {
		return o.lock.Acquire(lockCtx, key, token)
	}
	result, err := runOwnedRedisRequest(lockCtx, rs.requestSlots, func() redisLeaseResult {
		acquired, err := o.lock.Acquire(lockCtx, key, token)
		return redisLeaseResult{acquired: acquired, err: err}
	}, func(result redisLeaseResult) {
		// On error Acquire may also have sent SET NX and lost its reply.
		if result.acquired {
			o.releaseReplicaLock(key, token)
		}
	})
	if err != nil {
		return false, err
	}
	return result.acquired, result.err
}

func (o *Orchestrator) releaseReplicaLock(key, token string) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	o.releaseReplicaLockContext(ctx, key, token)
}

func (o *Orchestrator) releaseReplicaLockContext(ctx context.Context, key, token string) {
	if err := o.lock.Release(ctx, key, token); err != nil {
		o.lockErrors.Add(1)
	}
}

func (o *Orchestrator) releaseCanceledReplicaLock(key, token string) {
	rs, redisBacked := o.l2.(*redisStore)
	if !redisBacked {
		o.releaseReplicaLock(key, token)
		return
	}
	select {
	case rs.cleanupSlots <- struct{}{}:
		go func() {
			defer func() { <-rs.cleanupSlots }()
			ctx, cancel := context.WithTimeout(context.Background(), time.Second)
			defer cancel()
			select {
			case rs.requestSlots <- struct{}{}:
				defer func() { <-rs.requestSlots }()
				o.releaseReplicaLockContext(ctx, key, token)
			case <-ctx.Done():
				o.lockErrors.Add(1)
			}
		}()
	default:
		// If cleanup cannot be queued, the original lease TTL still applies.
		o.lockErrors.Add(1)
	}
}

// rawGetter 是"不计入统计的读取"。
//
// 跨副本等待者需要反复轮询 L2 看结果是否出现。若这些轮询走正常的 Get，
// 每次未命中都会累加 L2 的 miss 计数，把缓存命中率算得远低于真实水平
// ——指标是给人做容量判断用的，被背景轮询污染就失去了意义。
type rawGetter interface {
	getQuiet(key string) (*Entry, bool)
}

// newLockToken 生成一个随机 token，用于标识锁的持有者。
func newLockToken() string {
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		// 退化路径：随机源不可用时用纳秒时间戳，仍能保证同一进程内唯一。
		return hex.EncodeToString([]byte(time.Now().Format(time.RFC3339Nano)))
	}
	return hex.EncodeToString(b[:])
}
