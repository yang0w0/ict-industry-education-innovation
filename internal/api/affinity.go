package api

import (
	"sync"

	"maas-smart-gateway/internal/prefix"
	"maas-smart-gateway/internal/routing"
)

// affinityProvider 把前缀亲和目录适配成调度器需要的接口。
//
// 适配层存在的理由：调度器只需要"给定模型、实例、请求体，返回 0~1 的亲和度"，
// 而目录的实现细节（哈希怎么算、TTL 多长、反向索引怎么维护）不应泄露给调度器。
// 这样 P3 之后若把目录换成 Redis 共享实现，调度器一行都不用改。
type affinityProvider struct {
	dir *prefix.Directory

	// 每个请求计算一次前缀哈希并复用。
	//
	// 为什么需要缓存：调度器会对**每个候选实例**调用一次 Affinity，
	// 也就是每个请求调用 N 次（N = 候选数）。若每次都重新规范化
	// messages 并哈希，在候选多、提示词长时这个开销会明显出现在
	// 关键路径上，直接冲击"未命中网关开销 P50 ≤10ms"的指标。
	mu       sync.Mutex
	hash     string
	hashBody []byte
	computed bool
}

// newAffinityProvider 创建适配器。
func newAffinityProvider(dir *prefix.Directory) *affinityProvider {
	return &affinityProvider{dir: dir}
}

// Affinity 实现 routing.AffinityProvider，返回该实例对当前请求前缀的亲和度。
func (p *affinityProvider) Affinity(model, instanceID string, body []byte) float64 {
	if p == nil || p.dir == nil {
		return 0
	}
	hash := p.prefixHash(body)
	if hash == "" {
		return 0
	}
	return p.dir.Weight(hash, instanceID)
}

// prefixHash 计算并缓存本次请求的前缀哈希。
//
// 缓存键是**请求体本身**，而不是"每个请求只算一次"的假设。
// 这一点很重要：适配器在并发请求间共享，若只用一个"算过没有"的标志，
// 第二个请求会复用第一个请求的哈希，亲和度会完全算错——
// 而且错得隐蔽，表现为"亲和偶尔生效"，极难归因。
// 用请求体作比对键可以让缓存按内容自然失效，不需要显式重置。
//
// 空请求体直接返回空哈希且**不写缓存**：
// 诊断接口（/debug/instances?explain=）会以 nil body 调用打分，
// 若把它算出的"空前缀哈希"写进缓存，紧接着的真实请求就会读到它，
// 导致亲和度全部变成 0——诊断行为本身破坏了被诊断的系统。
func (p *affinityProvider) prefixHash(body []byte) string {
	if len(body) == 0 {
		return ""
	}

	p.mu.Lock()
	defer p.mu.Unlock()

	if p.computed && string(p.hashBody) == string(body) {
		return p.hash
	}

	normalized, err := normalizeMessages(body)
	if err != nil {
		// 无法规范化（messages 结构异常）：本次不做亲和。
		// 不缓存失败结果，避免用一次异常影响后续正常请求。
		return ""
	}

	p.hash = prefix.ExtractPrefix(normalized)
	p.hashBody = append(p.hashBody[:0], body...)
	p.computed = true
	return p.hash
}

// PrefixKey 实现 routing.PrefixKeyProvider（**M7 第 8 项方案的可选扩展**）。
//
// 调度器的"热点前缀份额上限 / 软归属"需要按**前缀**分组统计派发份额，
// 而前缀哈希的定义在 M9（`ExtractPrefix`）、其入参规范化契约在 M8
// （`NormalizeMessages`）。把哈希算在 M7 会与 M9 的定义漂移，因此由本适配器
// ——唯一同时握有 M8 与 M9 的地方——把它暴露出去。
//
// 它**不改变** `Affinity` 的任何行为：同一个 `prefixHash` 缓存被两者共用，
// 因此每个请求仍然只算一次规范化 + 哈希。
func (p *affinityProvider) PrefixKey(body []byte) string {
	if p == nil || p.dir == nil {
		return ""
	}
	return p.prefixHash(body)
}

// Observe 在推理成功后记录亲和。
//
// 必须在**成功后**调用。若在请求发出时就记录，一次失败的推理也会留下
// 亲和记录，把后续请求引向一个其实没有该缓存的实例——那比不做亲和更差，
// 因为请求多绕一次路，却仍然要从零计算整个前缀。
func (p *affinityProvider) Observe(body []byte, instanceID string) {
	if p == nil || p.dir == nil {
		return
	}
	hash := p.prefixHash(body)
	if hash == "" {
		return
	}
	p.dir.Observe(hash, instanceID)
}

// Forget 清除某实例的亲和记录。
func (p *affinityProvider) Forget(instanceID string) int {
	if p == nil || p.dir == nil {
		return 0
	}
	return p.dir.Forget(instanceID)
}

// Prune 清理过期亲和记录。
func (p *affinityProvider) Prune() int {
	if p == nil || p.dir == nil {
		return 0
	}
	return p.dir.Prune()
}

// Clear 清空全部亲和记录。
func (p *affinityProvider) Clear() {
	if p == nil || p.dir == nil {
		return
	}
	p.dir.Clear()
}

// Stats 返回目录统计。
func (p *affinityProvider) Stats() prefix.Stats {
	if p == nil || p.dir == nil {
		return prefix.Stats{}
	}
	return p.dir.Stats()
}

// 编译期断言：适配器必须满足调度器的接口。
var _ routing.AffinityProvider = (*affinityProvider)(nil)

// 编译期断言：适配器必须满足调度器**可选**的前缀标识扩展（第 8 项方案的
// 热点前缀治理依赖它；不实现时该层整体退化为不生效，而不是编译失败）。
var _ routing.PrefixKeyProvider = (*affinityProvider)(nil)
