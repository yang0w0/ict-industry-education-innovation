package prefix

import (
	"context"
	"errors"
	"fmt"
	"strconv"
	"strings"
	"time"

	"github.com/redis/go-redis/v9"
)

// SharedStore 是前缀亲和目录的跨副本共享后端。
//
// 为什么需要它：亲和目录原本是纯进程内的。多副本部署时，每个副本只知道自己
// 见过哪些前缀，于是同一个前缀在副本 A 上"属于实例 1"、在副本 B 上"没记录"。
// 结果是**亲和路由的命中率随副本数下降**——4 个副本各记 1/4 的流量，
// 每个副本都倾向于把请求送回"自己见过的那次"，而那次可能不是 KV 真正还在的实例。
// 这正好把前缀亲和最核心的价值（让引擎的 KV 复用真正命中）抵消掉。
//
// 设计：**写透 + 周期性拉取合并**，而不是每次读都查共享存储。
//
//	为什么读路径不能走共享存储：Weight() 在调度热路径上被逐个候选实例调用
//	（每次请求 N 个候选就是 N 次调用）。若每次都做一次 Redis 往返，
//	亲和就从"几乎免费的成本修正项"变成请求延迟的主要来源之一——
//	为了一个软提示去付硬延迟，方向是反的。
//
//	为什么"最终一致"够用：亲和是**软提示**而非正确性约束。
//	用错实例只会少复用一次 KV（多算一次 prefill），不会返回错误答案。
//	因此几秒的收敛延迟完全可以接受，换来的是读路径零额外开销。
type SharedStore interface {
	// Publish 记录"该前缀在某实例上出现过"，并刷新其过期时间。
	Publish(ctx context.Context, prefixHash, instanceID string, at time.Time) error
	// Snapshot 拉取共享亲和记录。ErrSharedScanIncomplete 可同时携带已读记录。
	Snapshot(ctx context.Context) (map[string]map[string]time.Time, error)
	// Forget 清除某实例的共享记录。ErrSharedScanIncomplete 表示只清除了已扫描部分。
	Forget(ctx context.Context, instanceID string) error
}

// DefaultSharedKeyPrefix 是共享亲和记录的键前缀。
//
// 与缓存键分开命名空间：两者的生命周期与清空策略完全不同
// （清缓存不应顺手清掉亲和，反之亦然），共用一个前缀会让
// "只清某一类"变得无法表达。
const DefaultSharedKeyPrefix = "routecache:affinity:"

const sharedScanLimit = 200

// ErrSharedScanIncomplete indicates the Redis cursor had not reached the end
// when the scan budget was exhausted. Work on already visited keys succeeded.
var ErrSharedScanIncomplete = errors.New("共享亲和扫描达到上限，覆盖不完整")

// RedisSharedOptions 是共享后端的连接参数。
type RedisSharedOptions struct {
	Addr      string
	Password  string
	DB        int
	KeyPrefix string
	// TTL 是每条亲和记录的生存时间，应与目录的 TTL 一致。
	TTL time.Duration
}

// redisShared 用 Redis 哈希实现共享亲和目录。
//
// 每个前缀一个 hash：field = 实例 ID，value = 最后出现时间的 Unix 毫秒。
// 选择"一个前缀一个键"而不是"一个大 hash"：
//
//	TTL 是键级别的。若把所有前缀塞进一个 hash，就无法让不同前缀各自过期——
//	只能整体刷新或整体失效，两种都不对（前者永不过期，后者会误删活跃记录）。
type redisShared struct {
	client    *redis.Client
	keyPrefix string
	ttl       time.Duration
}

// NewRedisShared 创建共享亲和目录后端。
func NewRedisShared(opts RedisSharedOptions) (SharedStore, error) {
	if strings.TrimSpace(opts.Addr) == "" {
		return nil, errors.New("共享亲和目录需要配置 Redis 地址")
	}
	kp := opts.KeyPrefix
	if kp == "" {
		kp = DefaultSharedKeyPrefix
	}
	ttl := opts.TTL
	if ttl <= 0 {
		ttl = 5 * time.Minute
	}
	client := redis.NewClient(&redis.Options{
		Addr:         opts.Addr,
		Password:     opts.Password,
		DB:           opts.DB,
		DialTimeout:  2 * time.Second,
		ReadTimeout:  500 * time.Millisecond,
		WriteTimeout: 500 * time.Millisecond,
		PoolSize:     16,
	})

	// 启动时校验连通性：与 L2 同样的理由——配置写了要共享，
	// 连不上却静默退化成本地目录，会让"跨副本亲和"这个前提无声失效。
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
	defer cancel()
	if err := client.Ping(ctx).Err(); err != nil {
		_ = client.Close()
		return nil, fmt.Errorf("无法连接共享亲和目录的 Redis（addr=%s）: %w", opts.Addr, err)
	}
	return &redisShared{client: client, keyPrefix: kp, ttl: ttl}, nil
}

func (s *redisShared) key(prefixHash string) string { return s.keyPrefix + prefixHash }

func (s *redisShared) scanKeys(ctx context.Context, visit func([]string) error) error {
	var cursor uint64
	for range sharedScanLimit {
		keys, next, err := s.client.Scan(ctx, cursor, s.keyPrefix+"*", 200).Result()
		if err != nil {
			return fmt.Errorf("扫描共享亲和记录失败: %w", err)
		}
		if len(keys) > 0 {
			if err := visit(keys); err != nil {
				return err
			}
		}
		if next == 0 {
			return nil
		}
		cursor = next
	}
	return ErrSharedScanIncomplete
}

// Publish 写入一条亲和记录并刷新 TTL。
func (s *redisShared) Publish(ctx context.Context, prefixHash, instanceID string, at time.Time) error {
	if prefixHash == "" || instanceID == "" {
		return nil
	}
	key := s.key(prefixHash)
	// 用 Pipeline 把 HSET 与 EXPIRE 合并成一次往返：观察发生在请求成功返回之后，
	// 但仍是热路径的一部分，没必要为它付两次 RTT。
	pipe := s.client.Pipeline()
	pipe.HSet(ctx, key, instanceID, strconv.FormatInt(at.UnixMilli(), 10))
	pipe.Expire(ctx, key, s.ttl)
	if _, err := pipe.Exec(ctx); err != nil {
		return fmt.Errorf("写入共享亲和记录失败: %w", err)
	}
	return nil
}

// Snapshot 拉取共享亲和记录，达到扫描上限时返回已读记录和不完整状态。
//
// 用 SCAN 而不是 KEYS：KEYS 在大 keyspace 上会阻塞 Redis，
// 而这条路每几秒就要走一遍（见 Directory.SyncFromShared 的调用周期）。
//
// 已知的规模限制：这是"全量拉取"，适合前缀数量在数千以内的场景；
// 前缀规模再上一个量级时，应改成"按需拉取单个前缀"（在 Weight 未命中时查一次）。
// 由于所有访问都走 SharedStore 接口，这个替换不需要改动目录本身。
func (s *redisShared) Snapshot(ctx context.Context) (map[string]map[string]time.Time, error) {
	out := make(map[string]map[string]time.Time)
	err := s.scanKeys(ctx, func(keys []string) error {
		pipe := s.client.Pipeline()
		cmds := make([]*redis.MapStringStringCmd, len(keys))
		for i, k := range keys {
			cmds[i] = pipe.HGetAll(ctx, k)
		}
		if _, err := pipe.Exec(ctx); err != nil && !errors.Is(err, redis.Nil) {
			return fmt.Errorf("读取共享亲和记录失败: %w", err)
		}
		for i, cmd := range cmds {
			fields, err := cmd.Result()
			if err != nil || len(fields) == 0 {
				continue
			}
			// 键名去掉前缀就是前缀哈希。
			ph := strings.TrimPrefix(keys[i], s.keyPrefix)
			insts := make(map[string]time.Time, len(fields))
			for inst, raw := range fields {
				ms, perr := strconv.ParseInt(raw, 10, 64)
				if perr != nil {
					continue
				}
				insts[inst] = time.UnixMilli(ms)
			}
			if len(insts) > 0 {
				out[ph] = insts
			}
		}
		return nil
	})
	if err != nil && !errors.Is(err, ErrSharedScanIncomplete) {
		return nil, err
	}
	return out, err
}

// Forget 清除某实例的共享记录，达到扫描上限时报告覆盖不完整。
//
// 实例下线时必须调用：否则别的副本仍会从共享存储里读到
// "这个前缀属于那个已经下线的实例"，把流量持续引向不存在的节点。
func (s *redisShared) Forget(ctx context.Context, instanceID string) error {
	return s.scanKeys(ctx, func(keys []string) error {
		for _, k := range keys {
			// HDEL 对不存在的 field 是空操作，不需要先判断。
			if err := s.client.HDel(ctx, k, instanceID).Err(); err != nil && !errors.Is(err, redis.Nil) {
				return fmt.Errorf("删除共享亲和记录失败: %w", err)
			}
		}
		return nil
	})
}

// Close 释放连接池。
func (s *redisShared) Close() error { return s.client.Close() }
