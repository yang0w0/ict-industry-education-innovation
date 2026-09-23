package cache

import (
	"context"
	"sort"
	"sync"
	"sync/atomic"
	"time"
)

// Orchestrator 编排多级缓存的查询、合并与回写。
//
// 请求路径中的位置：
//
//	接入/鉴权 → [缓存查询] → 未命中 → 调度选点 → 推理 → [缓存回写] → 返回
//
// 一个刻意的顺序决定：**先查缓存，后选点**。
// 缓存命中时完全不需要调度器介入，也就不会消耗任何后端信号；
// 反之若先选点，缓存命中就白白做了一次无用的调度计算，还会因为
// 在途计数的增减污染调度器看到的负载信号。
type Orchestrator struct {
	store  *MultiStore
	policy Policy
	flight *singleflight

	// l1 与 l2 单独持有，便于分层统计与分层 TTL 控制。
	l1 Store
	l2 Store

	// admission is the bounded frequency estimator used only for L2 → L1
	// promotion. It never participates in cache-key construction or response
	// selection, so an approximate estimate cannot affect correctness.
	admission     *tinyLFU
	admissionOpts L1AdmissionOptions

	// 统计
	lookups        atomic.Int64
	hits           atomic.Int64
	misses         atomic.Int64
	bypassed       atomic.Int64
	stores         atomic.Int64
	storeErrors    atomic.Int64
	singleflightOK atomic.Int64
	layerHits      [2]atomic.Int64 // 0=L1, 1=L2
	l1Admissions   atomic.Int64
	l1Rejected     atomic.Int64

	// activeVersions 是按模型生效的版本围栏。版本切换后，旧请求即使
	// 晚于新版本完成，也只能写它自己的旧命名空间，且会被此围栏拒绝
	// 回填 L1/L2，绝不能污染当前版本。
	activeVersions sync.Map // map[Key.ModelScope]Key.VersionScope
	invalidations  atomic.Int64
	staleStores    atomic.Int64

	// ---- 跨副本协作（仅当 L2 为 Redis 时启用）----
	//
	// lock 负责跨副本的领导者选举；crossReplica 为 false 时走纯本地合并，
	// 逻辑与单机完全一致。
	lock         distLock
	crossReplica bool

	crossReplicaMerged   atomic.Int64
	crossReplicaTimeouts atomic.Int64
	lockErrors           atomic.Int64

	// semantic is the optional L3 ECHO-32 cache.  It is deliberately separate
	// from MultiStore: L1/L2 remain exact-byte caches and cannot accidentally
	// return a semantic candidate.
	semantic *semanticCache
}

// 跨副本等待参数。
//
// remotePollInterval 取 25ms：比一次 Redis GET 的往返（亚毫秒级）大得多，
// 又远小于一次推理（几百毫秒），因此既不会打满 Redis，也不会多等太久。
//
// remoteWaitTimeout 取 30 秒：必须**显著小于**典型推理时长加上租约，
// 否则等待者会在leader明显已经失败的情况下还继续等。超时后自行执行，
// 因此这个值偏大只是浪费一点等待，偏小则会降低合并率——取 30 秒是折中。
const (
	remotePollInterval = 25 * time.Millisecond
	remoteWaitTimeout  = 30 * time.Second
)

// Options 是编排器的构造参数。
type Options struct {
	// L1Capacity 是 L1 条目上限。
	L1Capacity int
	// L1TTL 是 L1 生存时间。
	L1TTL time.Duration
	// L1Admission controls bounded TinyLFU-style L2 → L1 admission.
	L1Admission L1AdmissionOptions
	// L2Driver 取值 memory 或 redis。
	L2Driver string
	// L2Addr 是 Redis 地址（driver=redis 时必填）。
	L2Addr string
	// L2Password 是 Redis 认证密码（可选，生产实例通常需要）。
	L2Password string
	// L2DB 是 Redis 逻辑库编号，默认 0。
	L2DB int
	// L2Capacity 是 L2 条目上限。
	L2Capacity int
	// L2TTL 是 L2 生存时间。
	L2TTL time.Duration
	// LockTTL 是跨副本领导者锁的租约时长（仅 L2=redis 时生效）。
	//
	// 取值的含义：持有者崩溃后，该键最多被阻塞这么久就能被其他副本接手。
	// 太小会让慢推理被误判为崩溃（两个副本同时算，白费算力）；
	// 太大则崩溃后的恢复变慢。60 秒是「远大于典型推理时长」与
	// 「故障后能较快恢复」之间的折中。
	LockTTL time.Duration
	// Policy 是可缓存性门控。
	Policy Policy
	// Semantic configures the optional ECHO-32 L3 semantic cache.
	// nil (the default) leaves the request path identical to L1/L2-only mode.
	Semantic *SemanticOptions
}

// DefaultOptions 返回默认参数。
//
// TTL 取值的理由：
//   - L1 30 秒：进程内缓存的价值在于吸收瞬时热点（同一批压测流量内），
//     过长会让多副本之间的数据新鲜度差异变大。
//   - L2 30 分钟：跨副本共享层应当覆盖更长的时间窗，否则缓存收益
//     主要来自 L1，L2 的意义就消失了。
func DefaultOptions() Options {
	return Options{
		L1Capacity:  10000,
		L1TTL:       30 * time.Second,
		L1Admission: DefaultL1AdmissionOptions(),
		L2Driver:    "memory",
		L2Capacity:  50000,
		L2TTL:       30 * time.Minute,
		Policy:      DefaultPolicy(),
	}
}

// New 创建缓存编排器。
func New(opts Options) (*Orchestrator, error) {
	l1 := NewLRUStore(opts.L1Capacity, opts.L1TTL)

	// L2 的构造分两条路：Redis 需要密码/库号等完整参数，
	// 而 NewL2Store 是给"简单工厂"场景（测试、内存驱动）用的便捷入口。
	var (
		l2  Store
		err error
	)
	if opts.L2Driver == "redis" {
		l2, err = NewRedisStore(RedisStoreOptions{
			Addr:     opts.L2Addr,
			Password: opts.L2Password,
			DB:       opts.L2DB,
			TTL:      opts.L2TTL,
		})
	} else {
		l2, err = NewL2Store(opts.L2Driver, opts.L2Addr, opts.L2Capacity, opts.L2TTL)
	}
	if err != nil {
		return nil, err
	}

	admissionOpts := normalizeL1AdmissionOptions(opts.L1Admission)
	o := &Orchestrator{
		store:         NewMultiStore(l1, l2),
		policy:        opts.Policy,
		flight:        newSingleflight(),
		l1:            l1,
		l2:            l2,
		admission:     newTinyLFU(admissionOpts),
		admissionOpts: admissionOpts,
	}
	if opts.Semantic != nil && opts.Semantic.Enabled {
		semantic, serr := newSemanticCache(*opts.Semantic)
		if serr != nil {
			return nil, serr
		}
		o.semantic = semantic
	}

	// 跨副本协作只在 L2 真正共享时才有意义。
	//
	// 内存驱动的 L2 每个副本各存各的，"分布式锁"放上去也不会被别的副本看到，
	// 启用它只会白白增加一次无意义的本地锁操作。因此这里按驱动自动判定，
	// 不额外暴露一个"要不要跨副本"的开关——多一个开关就多一种配错的方式。
	if rs, ok := l2.(*redisStore); ok {
		o.crossReplica = true
		o.lock = newRedisLock(rs.Client(), DefaultRedisKeyPrefix, opts.LockTTL)
	}

	return o, nil
}

// Enabled 返回缓存是否启用。
func (o *Orchestrator) Enabled() bool {
	return o != nil && o.policy.Enabled
}

// Policy 返回当前策略。
func (o *Orchestrator) Policy() Policy { return o.policy }

// Stats 是编排器的对外统计。
type Stats struct {
	Enabled        bool             `json:"enabled"`
	Lookups        int64            `json:"lookups"`
	Hits           int64            `json:"hits"`
	Misses         int64            `json:"misses"`
	Bypassed       int64            `json:"bypassed"`
	Stores         int64            `json:"stores"`
	StoreErrors    int64            `json:"store_errors"`
	SingleflightOK int64            `json:"singleflight_merged"`
	L1Admissions   int64            `json:"l1_admissions"`
	L1Rejected     int64            `json:"l1_rejected"`
	HitRate        float64          `json:"hit_rate"`
	LayerHits      map[string]int64 `json:"layer_hits"`
	L1             StoreStats       `json:"l1"`
	L2             StoreStats       `json:"l2"`
	InFlight       int              `json:"in_flight"`
	Invalidations  int64            `json:"l1_invalidations"`
	StaleStores    int64            `json:"stale_store_rejected"`
	Semantic       SemanticStats    `json:"semantic_l3"`
}

// SemanticStats contains only counters and never prompts, answers, tenant
// identifiers, API keys, or external service URLs.
type SemanticStats struct {
	Enabled          bool  `json:"enabled"`
	Shadow           bool  `json:"shadow"`
	Lookups          int64 `json:"lookups"`
	Hits             int64 `json:"hits"`
	ShadowCandidates int64 `json:"shadow_candidates"`
	Stores           int64 `json:"stores"`
	DroppedProfiles  int64 `json:"dropped_profiles"`
	Failures         int64 `json:"failures"`
	Timeouts         int64 `json:"timeouts"`
	QueryP95MS       int64 `json:"query_p95_ms"`
}

// Stats 返回运行统计。
func (o *Orchestrator) Stats() Stats {
	if o == nil {
		return Stats{Enabled: false}
	}
	lookups := o.lookups.Load()
	hits := o.hits.Load()
	rate := 0.0
	if lookups > 0 {
		rate = float64(hits) / float64(lookups)
	}
	return Stats{
		Enabled:        o.policy.Enabled,
		Lookups:        lookups,
		Hits:           hits,
		Misses:         o.misses.Load(),
		Bypassed:       o.bypassed.Load(),
		Stores:         o.stores.Load(),
		StoreErrors:    o.storeErrors.Load(),
		SingleflightOK: o.singleflightOK.Load(),
		L1Admissions:   o.l1Admissions.Load(),
		L1Rejected:     o.l1Rejected.Load(),
		HitRate:        rate,
		LayerHits: map[string]int64{
			"L1": o.layerHits[0].Load(),
			"L2": o.layerHits[1].Load(),
		},
		L1:            o.l1.Stats(),
		L2:            o.l2.Stats(),
		InFlight:      o.flight.inFlight(),
		Invalidations: o.invalidations.Load(),
		StaleStores:   o.staleStores.Load(),
		Semantic:      o.semanticStats(),
	}
}

func (o *Orchestrator) semanticStats() SemanticStats {
	if o == nil || o.semantic == nil {
		return SemanticStats{}
	}
	s := o.semantic
	return SemanticStats{Enabled: true, Shadow: s.opts.Mode == "shadow", Lookups: s.lookups.Load(), Hits: s.hits.Load(), ShadowCandidates: s.shadows.Load(), Stores: s.stores.Load(), DroppedProfiles: s.dropped.Load(), Failures: s.failures.Load(), Timeouts: s.timeouts.Load(), QueryP95MS: s.latencyP95MS()}
}

// LookupResult 是一次缓存查询的结果。
type LookupResult struct {
	// Hit 表示命中。
	Hit bool
	// Entry 是命中的条目。
	Entry *Entry
	// Layer 是命中所在层，未命中时为空。
	Layer string
	// Key 是本次使用的缓存键。
	Key Key
	// Cacheable 表示该请求是否允许写入缓存。
	Cacheable bool
	// Decision 是门控判定详情，写入日志用。
	Decision Decision
	// Input is retained for the optional L3 lookup/profile path. It is not
	// serialized or logged and keeps callers from re-parsing request messages.
	Input KeyInput
}

// Lookup 查询缓存。
//
// 无论命中与否都会返回 Key、Cacheable 与 Decision，
// 让调用方在未命中路径上能直接复用这些信息去写缓存与记日志，
// 避免重复计算键与重复做门控判定。
func (o *Orchestrator) Lookup(in KeyInput, check CheckInput) (LookupResult, error) {
	if o == nil || !o.policy.Enabled {
		return LookupResult{Cacheable: false, Decision: Decision{Reason: "缓存未启用"}, Input: in}, nil
	}

	key, err := BuildKey(in)
	if err != nil {
		return LookupResult{}, err
	}

	decision := o.policy.Check(check)

	o.lookups.Add(1)
	if !o.isCurrentVersion(key) {
		o.bypassed.Add(1)
		return LookupResult{
			Key:       key,
			Cacheable: false,
			Decision:  Decision{Reason: "缓存版本已失效"}, Input: in,
		}, nil
	}

	if !decision.Allowed {
		o.bypassed.Add(1)
		return LookupResult{
			Hit:       false,
			Key:       key,
			Cacheable: false,
			Decision:  decision, Input: in,
		}, nil
	}

	// 逐层查找，记录命中层。
	storeKey := key.String()
	if o.admission != nil {
		o.admission.Increment(storeKey)
	}
	for i, layer := range []Store{o.l1, o.l2} {
		if e, ok := layer.Get(storeKey); ok {
			if i > 0 {
				// L2 命中不会无条件回填。一次性扫描流量也会命中 L2，
				// 若立刻把它挤进 L1，会淘汰真正的本机热点。准入器要求
				// 候选已达到最低频率，且不低于当前 LRU 尾部候选。
				_ = o.admitL1(key, e)
			}
			o.hits.Add(1)
			o.layerHits[i].Add(1)
			return LookupResult{
				Hit:       true,
				Entry:     e,
				Layer:     layer.Name(),
				Key:       key,
				Cacheable: true,
				Decision:  decision, Input: in,
			}, nil
		}
	}

	o.misses.Add(1)
	return LookupResult{
		Hit:       false,
		Key:       key,
		Cacheable: true,
		Decision:  decision, Input: in,
	}, nil
}

// LookupSemantic checks L3 after an exact miss. Dependency errors and budget
// exhaustion are represented in the result and must be treated as a miss.
func (o *Orchestrator) LookupSemantic(ctx context.Context, in SemanticInput) SemanticLookupResult {
	if o == nil || o.semantic == nil {
		return SemanticLookupResult{}
	}
	return o.semantic.lookup(ctx, in)
}

// StoreSemantic queues Context Profile construction after a successful origin
// response. Queue saturation is intentionally non-blocking: L3 must never add
// backpressure to a model response.
func (o *Orchestrator) StoreSemantic(in SemanticInput, value []byte, contentType string) {
	if o == nil || o.semantic == nil {
		return
	}
	o.semantic.enqueue(in, value, contentType)
}

// RunSemantic runs L3's bounded profile worker and exits with ctx.
func (o *Orchestrator) RunSemantic(ctx context.Context) {
	if o != nil && o.semantic != nil {
		o.semantic.run(ctx)
	}
}

// ProbeSemantic verifies that the configured L3 embedding, vector-store and
// reranker contracts are reachable before this gateway starts serving traffic.
// It performs no cache write and does not include tenant data or user prompts.
func (o *Orchestrator) ProbeSemantic(ctx context.Context) error {
	if o == nil || o.semantic == nil {
		return nil
	}
	return o.semantic.probe(ctx)
}

// Store 把一次推理的结果写入缓存。
//
// bypassOnly 为 true 时只跳过写入（用于时效性内容：可以读旧缓存，
// 但不把新结果固化下来）。
func (o *Orchestrator) Store(key Key, value []byte, contentType string, bypassOnly bool) error {
	if o == nil || !o.policy.Enabled || bypassOnly || len(value) == 0 {
		return nil
	}
	if !o.isCurrentVersion(key) {
		o.staleStores.Add(1)
		return nil
	}

	now := time.Now()
	entry := &Entry{
		Value:       value,
		ContentType: contentType,
		StoredAt:    now,
	}

	// L2 是共享结果层，任何首次推理成功的结果都先写这里。L1 只接收
	// 通过 TinyLFU 准入的热点；这样首次或一次性请求不会污染本机热缓存。
	l2Entry := *entry
	if err := o.l2.Set(key.String(), &l2Entry); err != nil {
		o.storeErrors.Add(1)
		return err
	}
	if err := o.admitL1(key, entry); err != nil {
		o.storeErrors.Add(1)
		return err
	}
	o.stores.Add(1)
	return nil
}

// admitL1 conditionally copies an entry into the local hot cache. The caller
// already owns the response bytes; this method only makes an admission choice
// and deliberately returns no cache hit/miss information.
func (o *Orchestrator) admitL1(key Key, entry *Entry) error {
	if o == nil || entry == nil {
		return nil
	}
	storeKey := key.String()
	if o.admission == nil {
		// Disabled is the explicit ablation baseline: retain the former
		// write-through behaviour for an apples-to-apples experiment.
		cp := *entry
		cp.ExpiresAt = time.Time{}
		cp.modelScope = key.ModelScope
		cp.versionScope = key.VersionScope
		return o.l1.Set(storeKey, &cp)
	}

	candidateFreq := o.admission.Estimate(storeKey)
	if candidateFreq < o.admissionOpts.MinFrequency {
		o.l1Rejected.Add(1)
		return nil
	}
	if lru, ok := o.l1.(*lruStore); ok {
		if victimKey, full := lru.admissionVictim(); full && candidateFreq < o.admission.Estimate(victimKey) {
			o.l1Rejected.Add(1)
			return nil
		}
	}

	// L1 must use its own short TTL. Never carry the L2 expiry into this copy.
	cp := *entry
	cp.ExpiresAt = time.Time{}
	cp.modelScope = key.ModelScope
	cp.versionScope = key.VersionScope
	if err := o.l1.Set(storeKey, &cp); err != nil {
		return err
	}
	o.l1Admissions.Add(1)
	return nil
}

// isCurrentVersion 判断 key 是否仍属于该模型当前激活的版本。未激活模型
// 保持兼容语义：缓存可独立用于单元测试或离线预热；网关启动时会显式激活。
func (o *Orchestrator) isCurrentVersion(key Key) bool {
	if o == nil || key.ModelScope == "" || key.VersionScope == "" {
		return true
	}
	active, ok := o.activeVersions.Load(key.ModelScope)
	return !ok || active == key.VersionScope
}

// JoinStatus 表示一次合并加入的结果。
type JoinStatus int

// 合并加入的结果类型。
const (
	// JoinLeader 表示本请求成为 leader，需要自己执行后端调用，
	// 并在完成后调用 JoinHandle 的 Complete/Fail 通知等待者。
	JoinLeader JoinStatus = iota
	// JoinWaiter 表示本请求加入了已有调用，result 中已带结果。
	JoinWaiter
	// JoinNotApplicable 表示该请求不参与合并（不可缓存或缓存已命中），
	// 调用方应按普通的未命中路径自行处理。
	JoinNotApplicable
)

// JoinResult 是一次合并加入的结果。
type JoinResult struct {
	Status JoinStatus
	// Entry 仅在 JoinWaiter 时有值。
	Entry *Entry
	// Handle 仅在 JoinLeader 时非 nil。
	Handle *JoinHandle
	// Err 在合并过程中出错时非 nil。
	Err error
}

// JoinHandle 是 leader 用于通知等待者的句柄。
type JoinHandle struct {
	orchestrator *Orchestrator
	key          Key
	storeKey     string
	done         chan struct{}

	// finished 用原子操作读写，保证 Complete 与 Fail 只有一个能生效。
	//
	// 为什么必须是原子的：原实现是普通 bool 的"检查后置位"，两个调用方
	// （例如流式回放协程里的 Complete，与请求路径上的兜底 Fail）可能
	// 同时通过检查，然后**都去 close 同一个 channel**——Go 会直接 panic
	// （close of closed channel），整个网关进程退出。
	// 这不是理论问题：一旦给请求路径加上兜底 Fail，正常的 Complete
	// 与兜底 Fail 就会天然地并发出现。
	finished atomic.Bool

	// lockKey / lockToken 用于跨副本模式：leader 结束时必须释放分布式锁。
	//
	// 不释放的后果很具体：该 key 在租约到期前（默认 60 秒）无人能再成为
	// leader，如果 leader 是在 Complete 之后忘记释放，那么**同一个键在
	// 整整一个租约期内都无法被重新计算**——缓存淘汰后重新计算会被卡住。
	lockKey   string
	lockToken string
}

// claimFinish 原子地声明"本次调用负责收尾"。
//
// 返回 true 表示调用方赢得了收尾权，必须完成 notification；false 表示
// 已经有人收尾过了，本次调用应当直接返回。
func (h *JoinHandle) claimFinish() bool {
	return h.finished.CompareAndSwap(false, true)
}

// Join 尝试把一个缓存未命中的请求并入已有调用。
//
// 这是防击穿（FR-09）在真实请求路径上的接入点。它与 GetOrCompute 的区别：
// GetOrCompute 要求 compute 是一个纯函数并自己完成写缓存；而真实请求路径上，
// "计算"意味着走完整个调度 + 转发 + 流式回放流程，无法塞进一个闭包。
// 因此这里把合并拆成两步：Join 决定角色，leader 事后通过句柄提交结果。
//
// 调用方（leader）必须保证 Complete 或 Fail 恰好被调用一次，
// 否则等待者会一直阻塞。Stop 兜底可以在业务路径遗漏时释放等待者。
func (o *Orchestrator) Join(
	ctx context.Context,
	key Key,
	cacheable bool,
) (JoinResult, error) {
	if o == nil || !o.policy.Enabled || !cacheable {
		return JoinResult{Status: JoinNotApplicable}, nil
	}

	storeKey := key.String()

	o.flight.mu.Lock()
	if c, ok := o.flight.calls[storeKey]; ok {
		c.waiters++
		o.flight.mu.Unlock()

		select {
		case <-c.done:
			if c.err != nil {
				// leader 失败：本请求不跟随它的错误，交由上层自行处理，
				// 避免"一个请求失败拖垮一整批等待者"。
				return JoinResult{Status: JoinNotApplicable, Err: c.err}, nil
			}
			if c.result != nil {
				o.hits.Add(1)
				o.layerHits[1].Add(1) // 计入"合并命中"
				o.singleflightOK.Add(1)
				return JoinResult{Status: JoinWaiter, Entry: c.result}, nil
			}
			return JoinResult{Status: JoinNotApplicable}, nil
		case <-ctx.Done():
			o.flight.mu.Lock()
			c.waiters--
			o.flight.mu.Unlock()
			return JoinResult{Status: JoinNotApplicable, Err: ctx.Err()}, nil
		}
	}
	// **必须先解锁再去做跨副本操作。**
	//
	// 这里踩过一个严重的坑：跨副等待最长 30 秒，而它一度是在持有
	// o.flight.mu 的情况下执行的——于是任何一个键的等待都会把整个
	// flight 表锁住，所有其它请求的 Join 全部阻塞。测试里表现为
	// 整个测试挂死，生产上则是网关整体停摆。
	// 锁的粒度必须只覆盖"读写 flight 表"这一小段。
	o.flight.mu.Unlock()

	// 本地没有进行中的调用。先尝试获取**跨副本**的领导权。
	//
	// 为什么需要这一步：进程内合并只能管住本副本。N 个副本同时收到同一个
	// 热点请求时，各自都会推理一次，合并收益随副本数线性衰减。
	// 把领导权放到共享存储上，"同一份答案只算一次"才能跨副本成立。
	//
	// 拿不到领导权时**不是失败，而是等待**：另一个副本正在算，等它把结果
	// 写进 L2 即可，这比自己再算一遍便宜得多。
	if o.lock != nil && o.crossReplica {
		token := newLockToken()
		lockCtx, cancelLock := context.WithTimeout(context.Background(), 800*time.Millisecond)
		acquired, lerr := o.lock.Acquire(lockCtx, storeKey, token)
		cancelLock()
		if lerr != nil {
			// 失败开放：锁服务有问题时退化成本地合并，绝不让加锁本身成为故障点。
			o.lockErrors.Add(1)
		}
		if !acquired {
			// 别的副本在算 —— 等它把结果写进 L2。
			if e, ok := o.waitForRemote(ctx, storeKey); ok {
				o.hits.Add(1)
				o.layerHits[1].Add(1)
				o.singleflightOK.Add(1)
				o.crossReplicaMerged.Add(1)
				return JoinResult{Status: JoinWaiter, Entry: e}, nil
			}
			// 等待超时：可能对方失败或崩了（租约会自动过期）。
			// 此时按"无锁"继续，自己算一遍——宁可重复一次算力，
			// 也不能让请求因为别人出事而失败。
			o.crossReplicaTimeouts.Add(1)
		}

		// 成为 leader。释放锁的责任交给 JoinHandle。
		o.flight.mu.Lock()
		if _, exists := o.flight.calls[storeKey]; exists {
			// 极小概率的本地竞态：等待期间本副本已有同 key 的 leader。
			o.flight.mu.Unlock()
			_ = o.lock.Release(context.Background(), storeKey, token)
			return JoinResult{Status: JoinNotApplicable}, nil
		}
		c := &call{done: make(chan struct{}), startedAt: time.Now()}
		o.flight.calls[storeKey] = c
		o.flight.mu.Unlock()

		return JoinResult{
			Status: JoinLeader,
			Handle: &JoinHandle{
				orchestrator: o,
				key:          key,
				storeKey:     storeKey,
				done:         c.done,
				lockKey:      storeKey,
				lockToken:    token,
			},
		}, nil
	}

	// 成为 leader（单机模式，或跨副本协作未启用）。
	// leader 的推理使用独立的 context：结果要能被复用，就不该由调用方的
	// 超时来决定它是否继续。详见 singleflight 的说明。
	//
	// 注意这里要**重新加锁**：进入本函数时拿的锁已经在上面为了做跨副本
	// 判断而释放了。曾经漏掉这一步，直接 Unlock 一个未持有的互斥量，
	// 触发 "sync: unlock of unlocked mutex" 致命错误——这类错误会直接
	// 终止进程，而不是返回一个可以处理的 error。
	o.flight.mu.Lock()
	c := &call{done: make(chan struct{}), startedAt: time.Now()}
	o.flight.calls[storeKey] = c
	o.flight.mu.Unlock()

	return JoinResult{
		Status: JoinLeader,
		Handle: &JoinHandle{
			orchestrator: o,
			key:          key,
			storeKey:     storeKey,
			done:         c.done,
		},
	}, nil
}

// waitForRemote 轮询 L2，等待另一个副本把结果写进来。
//
// 轮询而不是订阅（Pub/Sub）的理由：
//
//	Pub/Sub 需要额外的连接与订阅管理，且在"结果其实已经写好、只是通知丢了"
//	的情况下会白白多等一个超时。而 L2 本身就是结果的权威位置——
//	直接轮询它，语义最简单、不会漏、也不会重复。
//	代价是几次 Redis GET，相对于一次几百毫秒的推理可以忽略。
//
// 用 getQuiet 读取：轮询未命中不是"缓存没命中"这个业务事实，
// 把它计入 miss 会系统性拉低命中率指标。
func (o *Orchestrator) waitForRemote(ctx context.Context, storeKey string) (*Entry, bool) {
	deadline := time.Now().Add(remoteWaitTimeout)
	// 首次立即查一次：另一个副本可能已经写完了，不必白等一个间隔。
	ticker := time.NewTicker(remotePollInterval)
	defer ticker.Stop()

	lookup := func() (*Entry, bool) {
		if q, ok := o.l2.(rawGetter); ok {
			return q.getQuiet(storeKey)
		}
		return o.l2.Get(storeKey)
	}

	for {
		if e, ok := lookup(); ok {
			return e, true
		}
		select {
		case <-ticker.C:
			if time.Now().After(deadline) {
				return nil, false
			}
		case <-ctx.Done():
			return nil, false
		}
	}
}

// Complete 由 leader 在成功拿到完整结果后调用：写入缓存并唤醒等待者。
//
// 与 Fail 幂等互斥：两者只有一个生效（见 claimFinish）。这一点是必需的——
// 请求路径上会同时存在"正常完成"与"提前返回兜底"两条收尾路径。
func (h *JoinHandle) Complete(value []byte, contentType string, bypassOnly bool) {
	if h == nil || !h.claimFinish() {
		return
	}

	o := h.orchestrator

	// 写入缓存。写失败不影响等待者拿到结果。
	if !bypassOnly && len(value) > 0 {
		if err := o.Store(h.key, value, contentType, false); err != nil {
			o.storeErrors.Add(1)
		}
	}

	now := time.Now()
	entry := &Entry{
		Value:       value,
		ContentType: contentType,
		StoredAt:    now,
	}

	o.flight.mu.Lock()
	if c, ok := o.flight.calls[h.storeKey]; ok {
		c.result = entry
		delete(o.flight.calls, h.storeKey)
		close(c.done)
	}
	o.flight.mu.Unlock()

	h.releaseLock()
}

// Fail 由 leader 在失败时调用：不写缓存，但必须唤醒等待者。
//
// 关键：失败结果**不**广播给等待者。若广播，一个偶发失败会让所有
// 合并进来的请求一起失败，放大故障影响面。等待者收到失败后走
// JoinNotApplicable 路径自行重试。
func (h *JoinHandle) Fail(err error) {
	if h == nil || !h.claimFinish() {
		return
	}

	o := h.orchestrator
	o.flight.mu.Lock()
	if c, ok := o.flight.calls[h.storeKey]; ok {
		c.err = err
		delete(o.flight.calls, h.storeKey)
		close(c.done)
	}
	o.flight.mu.Unlock()

	if err != nil {
		tracef("join: leader 失败 key=%s err=%v", h.storeKey, err)
	}
	h.releaseLock()
}

// releaseLock 释放跨副本领导权。
//
// 无论成功还是失败都必须释放：失败时若不释放，其他副本只能等租约自然过期，
// 这段时间里同一个键会被**反复重复计算**（每个副本都等不到结果又拿不到锁）。
func (h *JoinHandle) releaseLock() {
	if h == nil || h.lockKey == "" || h.orchestrator == nil || h.orchestrator.lock == nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 1*time.Second)
	defer cancel()
	if err := h.orchestrator.lock.Release(ctx, h.lockKey, h.lockToken); err != nil {
		h.orchestrator.lockErrors.Add(1)
	}
}

// InFlight 返回当前进行中的合并调用数，供调试接口使用。
func (o *Orchestrator) InFlight() int {
	if o == nil {
		return 0
	}
	return o.flight.inFlight()
}

// GetOrCompute 是缓存查询 + 合并计算的组合入口。
//
// compute 只在缓存未命中时被调用，且同一 key 的并发未命中会被合并为一次。
// 适用于"计算是一个纯函数"的场景（例如单元测试与离线预热）。
// 真实请求路径请使用 Join，因为那里的"计算"横跨调度与流式转发。
//
// ctx 只控制"本次调用愿意等多久"：它到期时本次调用立即返回错误，
// 但已经开始的推理会继续跑完并把结果写入缓存，供后续请求复用。
func (o *Orchestrator) GetOrCompute(
	ctx context.Context,
	in KeyInput,
	check CheckInput,
	compute func(ctx context.Context) ([]byte, string, error),
) (result LookupResult, shared bool, err error) {
	lookup, err := o.Lookup(in, check)
	if err != nil {
		return LookupResult{}, false, err
	}
	if lookup.Hit || !lookup.Cacheable {
		return lookup, false, nil
	}

	joined, jerr := o.Join(ctx, lookup.Key, lookup.Cacheable)
	if jerr != nil {
		return lookup, false, jerr
	}
	switch joined.Status {
	case JoinWaiter:
		lookup.Hit = true
		lookup.Entry = joined.Entry
		lookup.Layer = "merged"
		return lookup, true, nil
	case JoinNotApplicable:
		// 并入失败（例如 leader 出错）：本次自行计算。
		value, contentType, cerr := compute(ctx)
		if cerr != nil {
			return lookup, false, cerr
		}
		_ = o.Store(lookup.Key, value, contentType, lookup.Decision.BypassOnly)
		now := time.Now()
		lookup.Hit = true
		lookup.Entry = &Entry{Value: value, ContentType: contentType, StoredAt: now}
		lookup.Layer = "computed"
		return lookup, false, nil
	}

	// leader：执行计算并公布结果。
	value, contentType, cerr := compute(context.Background())
	if cerr != nil {
		joined.Handle.Fail(cerr)
		return lookup, false, cerr
	}
	joined.Handle.Complete(value, contentType, lookup.Decision.BypassOnly)

	now := time.Now()
	lookup.Hit = true
	lookup.Entry = &Entry{Value: value, ContentType: contentType, StoredAt: now}
	lookup.Layer = "computed"
	return lookup, false, nil
}

// PurgeExpired 清理过期条目，返回清理总数。
func (o *Orchestrator) PurgeExpired() int {
	if o == nil {
		return 0
	}
	return o.store.PurgeExpired()
}

// Reset 清空所有层的缓存内容，并重置统计。
//
// 为什么需要这个能力：对照实验要求每一轮从同一状态开始。
// 若第一轮的 Gateway 命中了第二轮遗留的条目，两轮就不可比。
// 仅靠等待自然过期是不够的——L2 的 TTL 是 30 分钟，等不起。
//
// 它同时是演示时的实用功能："清空缓存后重新压测"能让评委直观看到
// 冷启动与热缓存的差异。
func (o *Orchestrator) Reset() {
	if o == nil {
		return
	}
	o.store.PurgeAll()
	o.lookups.Store(0)
	o.hits.Store(0)
	o.misses.Store(0)
	o.bypassed.Store(0)
	o.stores.Store(0)
	o.storeErrors.Store(0)
	o.singleflightOK.Store(0)
	o.l1Admissions.Store(0)
	o.l1Rejected.Store(0)
	o.invalidations.Store(0)
	o.staleStores.Store(0)
	if o.admission != nil {
		o.admission.Reset()
	}
	if o.semantic != nil {
		o.semantic.reset()
	}
	for i := range o.layerHits {
		o.layerHits[i].Store(0)
	}
}

// RunJanitor 定期清理过期条目，直到 ctx 结束。
//
// 为什么需要它：L1/L2 都采用惰性删除，过期条目在被访问前一直占着容量。
// 未命中率高的场景下，过期条目会挤占有效条目的空间，实际可用容量缩水。
func (o *Orchestrator) RunJanitor(ctx context.Context, interval time.Duration) {
	if o == nil {
		return
	}
	if interval <= 0 {
		interval = time.Minute
	}
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			o.PurgeExpired()
		}
	}
}

// WarmupKeys 返回当前缓存中命中最多的若干键，供预热与调试使用。
//
// 实现放在 L1 上：L1 是本进程的热点视图，预热也应当针对本进程。
func (o *Orchestrator) WarmupKeys(limit int) []string {
	if o == nil {
		return nil
	}
	lru, ok := o.l1.(*lruStore)
	if !ok {
		return nil
	}

	lru.mu.Lock()
	type pair struct {
		key  string
		hits int64
	}
	all := make([]pair, 0, len(lru.items))
	for _, el := range lru.items {
		item := el.Value.(*listItem)
		all = append(all, pair{key: item.key, hits: item.entry.Hits})
	}
	lru.mu.Unlock()

	sort.Slice(all, func(i, j int) bool { return all[i].hits > all[j].hits })
	if limit > len(all) {
		limit = len(all)
	}
	out := make([]string, 0, limit)
	for i := 0; i < limit; i++ {
		out = append(out, all[i].key)
	}
	return out
}
