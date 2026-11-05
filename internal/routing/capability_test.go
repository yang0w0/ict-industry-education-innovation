// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 后端能力适配层的守卫测试。本轮三条硬要求各有一组测试：
//
//	需求 3/4（缺席 ≠ 0、三态可分）与需求 5（全信号缺席时决策逐位不变）。
//
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 测试不得依赖真实网络；所有"实测值"以**常量原文**内联并注明来源。
// 接口文档: docs/interfaces/routing.md
// ---
package routing

import (
	"fmt"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ------------------------------------------------------------------ 实测原文

// 以下常量全部是本轮**真实 GET 到的原文**，不是构造值。
// 来源：127.0.0.1:9001（M13 Mock）、127.0.0.1:9101（llama.cpp b11201）。
// 把它们内联进测试而不是运行时去连端口：测试不应依赖外部服务在跑，
// 但"被测的字段名"必须与实测原文逐字一致，否则守卫就失去意义。

// measuredMockAdminStatus 是 9001 `/admin/status` 的实测响应体。
const measuredMockAdminStatus = `{"base_latency_ms":120,"completed":0,"decoding_tokens":0,` +
	`"down":false,"error_rate":0,"failed":0,"inflight":0,"kv_cache_usage":0,` +
	`"kv_pool_tokens":65536,"kv_tokens_per_req":512,"max_inflight":200,` +
	`"max_queue_delay_ms":1500,"model_name":"mock","node_id":"mock-a",` +
	`"queue_slope_ms":40,"queue_threshold":16,"rejected":0,"tokens_range":[1024,1024],` +
	`"tpot_batch_slope":0.08,"tpot_batch_threshold":6,"tpot_effective_ms":8,` +
	`"tpot_max_multiple":4,"tpot_ms":8,"waiting":0}`

// measuredMockMetrics 是 9001 `/metrics` 的实测读数（Prometheus 文本逐字转成字段）。
var measuredMockMetrics = map[string]float64{
	"vllm:num_requests_running":       0,
	"vllm:num_requests_waiting":       0,
	"vllm:gpu_cache_usage_perc":       0,
	"vllm:kv_cache_usage_perc":        0,
	"vllm:num_decoding_tokens":        0,
	"vllm:prefix_cache_hits_total":    0,
	"vllm:prefix_cache_queries_total": 0,
	"vllm:gpu_prefix_cache_hit_rate":  0,
}

// measuredLlamaCppProps 是 9101 `/props` 的实测读数（只含本层关心的两个键）。
//
// total_slots = 4 是**加载 1.5B 模型时**的值；0.5B 时实测为 16 ⇒ 随模型变化。
const measuredLlamaCppProps = `{"total_slots":4,"default_generation_settings":{"n_ctx":8192},` +
	`"model_path":"...qwen2.5-1.5b-q4km.gguf","is_sleeping":false}`

// measuredLlamaCppMetrics 是 9101 `/metrics` 的实测 15 个系列（逐字）。
//
// ⚠️ 15 个系列里**零个 KV 量**：没有 kv_cache_usage、没有字节数、没有块表、
// 没有任何专家维度指标。这四个"没有"就是本层存在的理由。
var measuredLlamaCppMetrics = map[string]float64{
	"llamacpp:n_busy_slots_per_decode":               3.9468,
	"llamacpp:n_decode_total":                        26805,
	"llamacpp:n_tokens_max":                          2915,
	"llamacpp:predicted_tokens_seconds":              0,
	"llamacpp:prompt_seconds_total":                  22.6467,
	"llamacpp:prompt_tokens_cached_total":            1.01917e+06,
	"llamacpp:prompt_tokens_seconds":                 0,
	"llamacpp:prompt_tokens_total":                   47109,
	"llamacpp:requests_deferred":                     0,
	"llamacpp:requests_processing":                   0,
	"llamacpp:spec_decode_num_accepted_tokens_total": 0,
	"llamacpp:spec_decode_num_draft_tokens_total":    0,
	"llamacpp:spec_decode_num_drafts_total":          0,
	"llamacpp:tokens_predicted_seconds_total":        1430.29,
	"llamacpp:tokens_predicted_total":                105793,
}

// measuredResponseBody 是 9101 对一条真实请求返回的响应体片段（实测原文）。
//
// 三条由它直接得到的事实见 capability_timings.go 的文件头。
const measuredResponseBody = `{"id":"chatcmpl-x","object":"chat.completion","model":"qwen2.5-1.5b",` +
	`"usage":{"completion_tokens":3,"prompt_tokens":27,"total_tokens":30,` +
	`"prompt_tokens_details":{"cached_tokens":5}},` +
	`"timings":{"cache_n":5,"prompt_n":22,"prompt_ms":58.809,` +
	`"prompt_per_token_ms":2.6731363636363636,"prompt_per_second":374.0924008230033,` +
	`"predicted_n":3,"predicted_ms":69.267,"predicted_per_token_ms":34.6335,` +
	`"predicted_per_second":28.8737782782566}}`

// ------------------------------------------------------------------ 测试辅助

// routingRepoRoot 从当前包目录向上找到含 go.mod 的目录（与 M11 的 repoRoot 同法）。
//
// 不用绝对路径、不依赖调用者的当前目录：`go test` 把工作目录设成包目录，
// 因此向上找 go.mod 是稳定的（铁律 7）。
func routingRepoRoot(t *testing.T) string {
	t.Helper()
	dir, err := os.Getwd()
	if err != nil {
		t.Fatalf("取当前目录失败: %v", err)
	}
	for i := 0; i < 8; i++ {
		if _, err := os.Stat(filepath.Join(dir, "go.mod")); err == nil {
			return dir
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			break
		}
		dir = parent
	}
	t.Fatal("向上找不到含 go.mod 的仓库根目录")
	return ""
}

// stripGoComments 去掉 Go 源码里的行注释与块注释。
//
// **必须去注释**：本仓的注释里大量引用了被禁止的写法本身（本文件与
// capability.go 都写了 `FloatOr(0)` 这个反例），不剥离会让守卫测试
// 被自己的说明文字触发——一个只会导致"把守卫关掉"的假阳性。
func stripGoComments(src string) string {
	var b strings.Builder
	b.Grow(len(src))
	var inLine, inBlock, inStr, inRaw, esc bool
	for i := 0; i < len(src); i++ {
		c := src[i]
		switch {
		case inLine:
			if c == '\n' {
				inLine = false
				b.WriteByte(c)
			}
		case inBlock:
			if c == '*' && i+1 < len(src) && src[i+1] == '/' {
				inBlock = false
				i++
			}
		case inStr:
			b.WriteByte(c)
			switch {
			case esc:
				esc = false
			case c == '\\':
				esc = true
			case c == '"':
				inStr = false
			}
		case inRaw:
			b.WriteByte(c)
			if c == '`' {
				inRaw = false
			}
		default:
			switch {
			case c == '/' && i+1 < len(src) && src[i+1] == '/':
				inLine = true
				i++
			case c == '/' && i+1 < len(src) && src[i+1] == '*':
				inBlock = true
				i++
			case c == '"':
				inStr = true
				b.WriteByte(c)
			case c == '`':
				inRaw = true
				b.WriteByte(c)
			default:
				b.WriteByte(c)
			}
		}
	}
	return b.String()
}

// fakeCapabilityProvider 是一个可按实例下发任意能力集的提供者。
type fakeCapabilityProvider struct {
	mu   sync.Mutex
	sets map[string]*CapabilitySet
}

func newFakeCapabilityProvider() *fakeCapabilityProvider {
	return &fakeCapabilityProvider{sets: map[string]*CapabilitySet{}}
}

func (p *fakeCapabilityProvider) Capabilities(id string) (*CapabilitySet, bool) {
	p.mu.Lock()
	defer p.mu.Unlock()
	cs, ok := p.sets[id]
	return cs, ok
}

func (p *fakeCapabilityProvider) put(id string, cs *CapabilitySet) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.sets[id] = cs
}

// putKV 只下发 KV 压力这一个信号，其余 11 个显式 unavailable。
func (p *fakeCapabilityProvider) putKV(id string, kv SignalValue) {
	cs := NewCapabilitySet(id, BackendKindMock, "test")
	cs.Set(SignalKVPressure, kv)
	for _, sid := range AllSignalIDs {
		if sid == SignalKVPressure {
			continue
		}
		cs.Set(sid, Unavailable("test", "该测试只关心 KV 压力"))
	}
	p.put(id, cs)
}

// allUnavailableSet 构造"每一个信号都不存在"的能力集。
func allUnavailableSet(id string) *CapabilitySet {
	cs := NewCapabilitySet(id, BackendKindUnknown, "all-unavailable")
	for _, sid := range AllSignalIDs {
		cs.Set(sid, Unavailable("all-unavailable", "全信号缺席（需求 5 的对照面）"))
	}
	return cs
}

// allUnavailableProvider 对每个实例都返回"全信号缺席"。
type allUnavailableProvider struct{}

func (allUnavailableProvider) Capabilities(id string) (*CapabilitySet, bool) {
	return allUnavailableSet(id), true
}

// ---------------------------------------------------------------- 需求 4：缺席 ≠ 0

// TestZeroValueSignalIsUnavailable 锁定本层最重要的一条不变式。
//
// `SignalValue` 的**零值**必须是 unavailable。忘赋值、map 未命中、nil 接收者
// 这三条最容易出错的路径全部落在同一个安全答案上。
func TestZeroValueSignalIsUnavailable(t *testing.T) {
	var zero SignalValue
	if zero.State() != SignalUnavailable {
		t.Fatalf("SignalValue 零值状态必须是 unavailable，实际 %s", zero.State())
	}
	if zero.Available() {
		t.Error("SignalValue 零值不得被视为 available")
	}
	if v, ok := zero.Float(); ok || v != 0 {
		t.Errorf("零值 Float() 必须是 (0,false)，实际 (%v,%v)", v, ok)
	}

	var nilSet *CapabilitySet
	for _, id := range AllSignalIDs {
		if nilSet.Get(id).Available() {
			t.Errorf("nil CapabilitySet 上 %s 不得为 available", id)
		}
	}

	empty := &CapabilitySet{}
	for _, id := range AllSignalIDs {
		if empty.Get(id).Available() {
			t.Errorf("空 CapabilitySet 上 %s 不得为 available（未写入 ≠ 有值为 0）", id)
		}
	}
	if a, i, u := empty.Counts(); a != 0 || i != 0 || u != 12 {
		t.Errorf("空能力集的计数应为 (0,0,12)，实际 (%d,%d,%d)", a, i, u)
	}
}

// TestAbsentSignalIsDistinguishableFromZero 是**需求 4 的核心断言**：
// 「缺席」与「真零」必须是两个可分辨的状态，且判别手段不能只是"值等于 0"。
//
// 构造的一对取值在**数值上完全相同**（都是 0），唯一的区别是状态位——
// 这正是"用 0 表示没有信号"会丢掉的那一位。
func TestAbsentSignalIsDistinguishableFromZero(t *testing.T) {
	absent := Unavailable("llamacpp:/metrics", "该引擎无此量")
	realZero := Available(0, "mock:vllm:kv_cache_usage_perc")

	// 数值层面完全相同——所以"看数字"永远分不出这两者。
	if af, _ := absent.Float(); af != 0 {
		t.Fatalf("预设不成立：absent 的数值应为 0，实际 %v", af)
	}
	if zf, _ := realZero.Float(); zf != 0 {
		t.Fatalf("预设不成立：realZero 的数值应为 0，实际 %v", zf)
	}

	// 状态层面必须可分。
	if absent.State() != SignalUnavailable {
		t.Errorf("缺席信号状态应为 unavailable，实际 %s", absent.State())
	}
	if realZero.State() != SignalAvailable {
		t.Errorf("真零信号状态应为 available，实际 %s", realZero.State())
	}
	if absent.Available() == realZero.Available() {
		t.Fatal("缺席与真零的 Available() 必须不同——这是需求 4 的全部要点")
	}

	// 取值层面必须可分：唯一入口返回两值，Go 不允许把两值调用写进表达式，
	// 因此 `absent.Float() < x` 是编译错误，而不是一个静默的 bug。
	av, aok := absent.Float()
	zv, zok := realZero.Float()
	if aok {
		t.Error("缺席信号的 ok 必须为 false")
	}
	if !zok {
		t.Error("真零信号的 ok 必须为 true")
	}
	if av != 0 || zv != 0 {
		t.Errorf("两者数值都应是 0，实际 (%v,%v)", av, zv)
	}

	// 需要默认值的调用点必须显式写出来；缺席时它拿到的是调用方说的那个数，
	// 而不是被静默当成 0。
	if got := absent.FloatOr(-1); got != -1 {
		t.Errorf("缺席时 FloatOr(-1) 应返回 -1，实际 %v", got)
	}
	if got := realZero.FloatOr(-1); got != 0 {
		t.Errorf("真零时 FloatOr(-1) 必须返回真值 0，实际 %v", got)
	}

	// 描述文本必须让"没有"与"是 0"在任何日志里都能一眼分开。
	if !strings.Contains(absent.Describe(SignalKVPressure), "unavailable") {
		t.Errorf("缺席描述应含 unavailable，实际 %q", absent.Describe(SignalKVPressure))
	}
	if !strings.Contains(realZero.Describe(SignalKVPressure), "=0") {
		t.Errorf("真零描述应显示数值 0，实际 %q", realZero.Describe(SignalKVPressure))
	}
}

// TestThreeStatesAreDistinct 验证 available / invalid / unavailable 三态互不相等。
//
// `invalid` 与 `unavailable` 必须分开：前者是"这次没读到"（下次可能就好），
// 后者是"这台引擎上永远没有"（该换后端而不是该重试），处置方式完全不同。
func TestThreeStatesAreDistinct(t *testing.T) {
	seen := map[SignalState]string{}
	for _, sv := range []SignalValue{
		Unavailable("s", ""), Invalid("s", ""), Available(1, "s"),
	} {
		name := sv.State().String()
		if prev, dup := seen[sv.State()]; dup {
			t.Errorf("状态 %s 与 %s 撞在一起", prev, name)
		}
		seen[sv.State()] = name
	}
	if len(seen) != 3 {
		t.Fatalf("三态必须互不相同，实际只有 %d 个", len(seen))
	}
	if SignalUnavailable != 0 {
		t.Fatal("SignalUnavailable 必须是零值——整层的不变式依赖它")
	}
	if Available(1, "s").State().Known() != true || Invalid("s", "").State().Known() != false {
		t.Error("Known() 只应对 available 为真")
	}
}

// TestNoBareFloatOrZeroInProduction 是**机械守卫**：
// 生产代码里禁止出现 `FloatOr(0)`。
//
// 为什么需要它：本层把"必须判有效位"交给编译器之后，唯一剩下的逃生口就是
// `FloatOr(def)`。而 `FloatOr(0)` 恰好把类型层面的保证又抹掉了——缺席重新
// 变成"负载为 0"，也就是本层要消灭的那个动作。允许它存在，
// 这层就只是"多了一种更啰嗦的写法"，而不是一条真正的约束。
func TestNoBareFloatOrZeroInProduction(t *testing.T) {
	root := routingRepoRoot(t)
	dir := filepath.Join(root, "internal", "routing")
	entries, err := os.ReadDir(dir)
	if err != nil {
		t.Fatalf("读取 %s 失败: %v", dir, err)
	}
	banned := []string{"FloatOr(0)", "FloatOr(0.0)", "FloatOr(0.0)", "FloatOr(0.)"}
	var offenders []string
	scanned := 0
	for _, e := range entries {
		name := e.Name()
		if e.IsDir() || !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") {
			continue
		}
		if name == "capability.go" {
			// capability.go 只是**定义** FloatOr，不在生产路径上调用它。
			continue
		}
		b, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			t.Fatalf("读取 %s 失败: %v", name, err)
		}
		scanned++
		body := stripGoComments(string(b))
		for _, bad := range banned {
			if strings.Contains(body, bad) {
				offenders = append(offenders, name+" 出现 "+bad)
			}
		}
	}
	if scanned == 0 {
		t.Fatal("扫描到 0 个生产文件——守卫失效，必须修好它而不是放过它")
	}
	if len(offenders) > 0 {
		t.Errorf("生产代码禁止用 0 当缺席默认值（会把「没有信号」读成「负载为 0」）：\n  %s",
			strings.Join(offenders, "\n  "))
	}
}

// TestSignalValueCompositeLiteralOnlyInCapabilityFile 守卫第二条逃生口：
// 只有 capability.go 可以直接构造 `SignalValue{...}`。
//
// 直接写字面量能绕过三个构造函数里的语义（尤其能把 state 写成 Available
// 而 value 留零值），因此别处一律必须走 Available / Invalid / Unavailable。
func TestSignalValueCompositeLiteralOnlyInCapabilityFile(t *testing.T) {
	root := routingRepoRoot(t)
	dir := filepath.Join(root, "internal", "routing")
	entries, err := os.ReadDir(dir)
	if err != nil {
		t.Fatalf("读取 %s 失败: %v", dir, err)
	}
	var offenders []string
	for _, e := range entries {
		name := e.Name()
		if e.IsDir() || !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") {
			continue
		}
		if name == "capability.go" {
			continue
		}
		b, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			t.Fatalf("读取 %s 失败: %v", name, err)
		}
		if strings.Contains(stripGoComments(string(b)), "SignalValue{") {
			offenders = append(offenders, name)
		}
	}
	if len(offenders) > 0 {
		t.Errorf("只有 capability.go 可以构造 SignalValue 字面量，实际还出现在: %v", offenders)
	}
}

// ---------------------------------------------------------------- 需求 4：真实准入路径

// kvSuppressedOf 读取某实例的 KV 迟滞状态（测试专用，需持锁）。
func kvSuppressedOf(s *Scheduler, id string) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	st, ok := s.capacity[id]
	return ok && st.kvSuppressed
}

// TestAbsentKVSignalDoesNotClearHysteresisAsZeroLoad 在 **M7 真实的 KV 准入门**上
// 验证"0 不得作为低负载进入准入"。
//
// 纪律先说清楚：既有契约规定"无信号时整条判定**跳过**"——既不当成满足（那会让
// 本项在任何环境下恒为剔除），也不当成 0。因此**缺席本身不会让实例被挡住**，
// 本测试也不要求它被挡住。缺席真正必须做到的是另一件事：
// **不得污染迟滞状态**。因为一旦把缺席读成 0：
//
//	0 < 恢复阈值(0.80) ⇒ 立刻解除抑制 ⇒ 一个仍然饱和的实例被放回候选集
//
// 而抑制一旦丢掉，下一轮读数落在**迟滞带**（0.80 ≤ x < 0.90）时就再也挡不住了
// ——迟滞机制的全部意义就在这里。四段设计就是为了把这条差异逼出来：
//
//	① KV = 0.95（≥ 进入阈值）→ 剔除，并置抑制
//	② KV **缺席**            → 判定跳过（不剔除），但抑制必须**保留**
//	③ KV = 0.85（迟滞带内）  → 正确实现仍剔除；被 0 污染的实现在这里放行
//	④ KV = 0.70（< 恢复阈值）→ 真回落，抑制解除
func TestAbsentKVSignalDoesNotClearHysteresisAsZeroLoad(t *testing.T) {
	newScenario := func() (*registry.Registry, *Scheduler, *fakeCapabilityProvider) {
		reg := buildRegistry(t, 32768, "hot", "cold")
		// hot 的吞吐是 cold 的两倍 ⇒ 它本来会被评分优先选中。
		// 因此"它被挡住"这件事只能由 KV 门解释，不可能由评分解释。
		seedThroughput(reg, "hot", 4)
		seedThroughput(reg, "cold", 8)
		reg.Get("hot").SetTokensInflightForTest(4000)
		reg.Get("cold").SetTokensInflightForTest(4000)
		sc := capacityCfg(func(c *Config) {
			c.Capacity.KVPressureThreshold = 0.90
			c.Capacity.KVPressureExitThreshold = 0.80
		})
		s := newSchedulerFromConfig(t, sc, reg, 100)
		p := newFakeCapabilityProvider()
		s.SetCapabilityProvider(p)
		return reg, s, p
	}

	_, s, p := newScenario()

	// ① 真实高压力：硬过滤剔除，并推进迟滞状态。
	p.putKV("hot", Available(0.95, "test:vllm:kv_cache_usage_perc"))
	view, dec, _, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("KV 过阈值时应能选中 cold: %v", err)
	}
	if view.ID != "cold" {
		t.Fatalf("① KV 0.95 时 hot 必须被剔除，实际选中 %s", view.ID)
	}
	if len(dec.Rejected) != 1 || dec.Rejected[0].Reason != ReasonKVPressure {
		t.Fatalf("① 剔除原因应为 KV 压力，实际 %+v", dec.Rejected)
	}
	if !kvSuppressedOf(s, "hot") {
		t.Fatal("① 越过进入阈值后必须置上迟滞抑制")
	}

	// ② 信号变为**缺席**：判定整条跳过（因此不剔除），但抑制状态必须原样保留。
	//
	// 这一段是本测试的全部要点。如果实现里写成 `usage := sv.FloatOr(0)`，
	// 那么 usage = 0 < 0.80，抑制会在这一步被清掉 —— 断言立刻失败。
	p.putKV("hot", Unavailable("llamacpp:/metrics", "该引擎无 KV 量（实测）"))
	_, dec2, _, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("② 信号缺席时选点失败: %v", err)
	}
	if !kvSuppressedOf(s, "hot") {
		t.Fatal("② 信号缺席**不得**被读成 0：一旦当成真零就会清掉迟滞抑制，" +
			"而抑制丢掉后下一轮落在迟滞带内的读数将再也挡不住（见 ③）")
	}
	// 跳过 = 不新增剔除：这一轮的 KV 门不得产生任何 ReasonKVPressure。
	for _, r := range dec2.Rejected {
		if r.Reason == ReasonKVPressure {
			t.Errorf("② 缺席时判定应整条跳过，不应产生 KV 剔除记录，实际 %+v", r)
		}
	}

	// ③ 信号回到**迟滞带内**（0.80 ≤ 0.85 < 0.90）：仍必须被剔除。
	//
	// 这是 ② 那句断言的**行为学后果**，也是本测试真正要证明的东西：
	// 状态位上的差异会在下一次读数上变成一个可见的准入差异。
	p.putKV("hot", Available(0.85, "test:回落到迟滞带内"))
	view, dec3, _, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("③ 迟滞带内选点失败: %v", err)
	}
	if view.ID != "cold" {
		t.Fatalf("③ 0.85 仍在迟滞带内（尚未回落到 0.80 以下），hot 必须继续被剔除；"+
			"实际选中 %s（剔除：%+v）——若在 ② 处把缺席当成 0，就会走到这一步", view.ID, dec3.Rejected)
	}
	if len(dec3.Rejected) != 1 || dec3.Rejected[0].Reason != ReasonKVPressure {
		t.Fatalf("③ 剔除原因应为 KV 压力，实际 %+v", dec3.Rejected)
	}

	// ④ 真正回落到恢复阈值以下：抑制解除，吞吐更优的 hot 重新参选。
	p.putKV("hot", Available(0.70, "test:真回落"))
	view, dec4, _, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("④ 回落时选点失败: %v", err)
	}
	if view.ID != "hot" {
		t.Fatalf("④ 真回落到 0.80 以下后抑制应解除，实际选中 %s（剔除：%+v）", view.ID, dec4.Rejected)
	}
	if len(dec4.Rejected) != 0 {
		t.Errorf("④ 解除后应无任何剔除，实际 %+v", dec4.Rejected)
	}
}

// TestNaiveFloatOrZeroWouldHaveBrokenHysteresis 是上一条测试的**反证**。
//
// 它把"如果允许 `FloatOr(0)`"会发生的事写成一段可直接对照的推演：同一个迟滞
// 状态下，把缺席替换成数值 0，抑制被清掉，于是迟滞带内的下一次读数被放行。
// 两条测试一起说明上一条的通过不是偶然，而是状态位真的在起作用。
func TestNaiveFloatOrZeroWouldHaveBrokenHysteresis(t *testing.T) {
	absent := Unavailable("llamacpp:/metrics", "该引擎无 KV 量")

	const enter, exit = 0.90, 0.80
	// 推演里把迟滞规则写成一个纯函数：给定 (是否已抑制, 本轮读数) 返回 (是否抑制, 是否剔除)。
	step := func(suppressed bool, usage float64) (bool, bool) {
		switch {
		case !suppressed && usage >= enter:
			suppressed = true
		case suppressed && usage < exit:
			suppressed = false
		}
		return suppressed, suppressed
	}

	// ---- 正确实现：缺席 ⇒ 整条跳过（不动状态）----
	correctSuppressed := true // ① 0.95 之后
	// ② 缺席：跳过，状态保持 true。
	// ③ 迟滞带内 0.85。
	correctSuppressed, correctDrops := step(correctSuppressed, 0.85)

	// ---- 被 0 污染的实现：缺席被读成 0 ⇒ 0 < exit ⇒ 抑制被清掉 ----
	naiveSuppressed := true
	naiveSuppressed, _ = step(naiveSuppressed, absent.FloatOr(0)) // ②
	naiveSuppressed, naiveDrops := step(naiveSuppressed, 0.85)    // ③

	if !correctDrops {
		t.Fatal("正确实现在迟滞带内应当继续剔除——前提不成立")
	}
	if naiveDrops {
		t.Fatal("反证不成立：FloatOr(0) 应当会破坏迟滞并在 0.85 放行——否则这条测试没有证明力")
	}
	if correctDrops == naiveDrops {
		t.Fatal("两种实现在迟滞带内必须给出不同结果，否则「缺席 ≠ 0」没有可观测后果")
	}
	if correctSuppressed == naiveSuppressed {
		t.Fatal("两种实现在 ③ 之后的抑制状态必须不同")
	}
}

// TestProjectRegistrySignalsNeverFabricatesZero 验证 M4 投影**不发明数值**。
//
// 输入是一个只有 `Concurrency` 有效、其余全部无效位的 `Signals`——真实冷启动
// 就是这个样子。投影出来的四个"结构上没有"的信号必须是 unavailable，
// 且任何 M4 无效位的字段都不得变成 available 0。
func TestProjectRegistrySignalsNeverFabricatesZero(t *testing.T) {
	sig := registry.Signals{} // 全部零值：等同于"什么都还没采到"
	sig.Concurrency = 3       // 网关侧权威值，始终有效
	sig.ActiveDecode = 0      // 网关侧权威值，0 是真零
	sig.TokensInflight = 0    // 同上

	cs := ProjectRegistrySignals("e1", sig)

	// 四个结构上不存在：必须是 unavailable 而不是 0。
	for _, id := range []SignalID{
		SignalKVBytes, SignalKVBlocks, SignalInflightPromptTokens, SignalExpertPressure,
	} {
		if cs.State(id) != SignalUnavailable {
			t.Errorf("%s 在 M4 投影里必须是 unavailable，实际 %s", id, cs.State(id))
		}
	}
	// M4 无效位的字段同理。
	for _, id := range []SignalID{SignalPrefillRate, SignalDecodeRate, SignalPureTPOT, SignalKVPressure, SignalPrefixHitTokens, SignalWaitingRequests} {
		if cs.Available(id) {
			v, _ := cs.Get(id).Float()
			t.Errorf("%s 的 M4 有效位为 false，投影不得给出 available（值 %v）", id, v)
		}
	}
	// 网关侧权威值是可以为 0 的真值，必须 available 且注明来源是网关。
	for _, id := range []SignalID{SignalActiveDecodeStreams, SignalInflightOutputTokens} {
		sv := cs.Get(id)
		if !sv.Available() {
			t.Fatalf("%s 是网关侧权威值，应为 available，实际 %s", id, sv.State())
		}
		if v, _ := sv.Float(); v != 0 {
			t.Errorf("%s 应为真零，实际 %v", id, v)
		}
		if !strings.Contains(sv.Source(), "gateway") {
			t.Errorf("%s 的来源必须标明是网关侧而不是后端自报，实际 %q", id, sv.Source())
		}
	}
}

// ---------------------------------------------------------------- Mock 适配器

// TestMockAdapterPublishesOnlyMeasuredSignals 是**需求 1 的守卫**：
// Mock 适配器只允许使用它**真的发布**的信号。
//
// 期望的可达集合由实测清单决定（7 个），另外 5 个必须是 unavailable。
// 特别是 `prefill_rate`：Mock 的 `/admin/status` 有 `base_latency_ms` 与
// `tokens_range`，但它们都是**静态配置参数**，不是 prefill 吞吐读数——
// 据其派生出速率就是给后端安一个它没有的信号。
func TestMockAdapterPublishesOnlyMeasuredSignals(t *testing.T) {
	col := NewCapabilityCollector(NewMockCapabilityAdapter())
	cs, err := col.Collect("mock-a", RawBackendReport{
		Kind:   BackendKindMock,
		Text:   measuredMockAdminStatus,
		Fields: measuredMockMetrics,
		At:     time.Unix(1_700_000_000, 0),
	})
	if err != nil {
		t.Fatalf("Mock 适配失败: %v", err)
	}

	wantAvailable := map[SignalID]bool{
		SignalDecodeRate:           true,
		SignalPureTPOT:             true,
		SignalKVPressure:           true,
		SignalPrefixHitTokens:      true,
		SignalActiveDecodeStreams:  true,
		SignalInflightOutputTokens: true,
		SignalWaitingRequests:      true,
	}
	for _, id := range AllSignalIDs {
		got := cs.Available(id)
		if got != wantAvailable[id] {
			t.Errorf("Mock 上 %s 的可用性应为 %v，实际 %v（来源 %q，说明 %q）",
				id, wantAvailable[id], got, cs.Get(id).Source(), cs.Get(id).Note())
		}
	}

	// **真零必须被保留**：Mock 未跑请求时 kv_cache_usage_perc 就是 0.0000。
	kv := cs.Get(SignalKVPressure)
	if !kv.Available() {
		t.Fatalf("Mock 的 kv_pressure 是真实发布量，必须 available，实际 %s", kv.State())
	}
	if v, ok := kv.Float(); !ok || v != 0 {
		t.Errorf("Mock 的 kv_pressure 应为真零且 ok=true，实际 (%v,%v)", v, ok)
	}
	if !strings.Contains(kv.Source(), "vllm:kv_cache_usage_perc") {
		t.Errorf("kv_pressure 来源应写明实测字段名，实际 %q", kv.Source())
	}

	// 五个"没有"的必须带**在哪里找过**的说明，否则"没有"与"忘了接"无法区分。
	for _, id := range []SignalID{
		SignalPrefillRate, SignalKVBytes, SignalKVBlocks,
		SignalInflightPromptTokens, SignalExpertPressure,
	} {
		sv := cs.Get(id)
		if sv.State() != SignalUnavailable {
			t.Errorf("%s 应为 unavailable，实际 %s", id, sv.State())
		}
		if sv.Source() == "" {
			t.Errorf("%s 必须写明在哪里找过（source 为空）", id)
		}
	}

	// 声明与读数必须一致：声明里没有的信号也不可能在读数里 available。
	prof := col.Profile()
	if !prof.Verified {
		t.Error("Mock 的能力声明来自本轮实测，Verified 必须为 true")
	}
	for _, id := range AllSignalIDs {
		if cs.Available(id) && !prof.Declares(id) {
			t.Errorf("%s 读数可用但未在声明里登记——声明与读数已经漂移", id)
		}
		if !prof.Declares(id) && cs.State(id) != SignalUnavailable {
			t.Errorf("%s 未声明却不是 unavailable（状态 %s）", id, cs.State(id))
		}
	}
}

// TestMockPrefillRateIsNotDerivedFromConfigParameters 单独锁住最容易犯的那一个错。
//
// `base_latency_ms` 与 `tokens_range` 确实在 Mock 的自描述里，但它们描述的是
// **仿真参数**而不是**观测值**。把它们换算成 prefill 吞吐会得到一个漂亮的、
// 完全来自配置的数字——这正是"给后端安一个它没有的信号"。
func TestMockPrefillRateIsNotDerivedFromConfigParameters(t *testing.T) {
	// 把两个配置参数塞到很显眼的位置，并造出一个"看起来像速率"的组合。
	raw := RawBackendReport{
		Kind: BackendKindMock,
		Text: measuredMockAdminStatus,
		Fields: map[string]float64{
			"base_latency_ms": 120,
			"tokens_min":      1024,
			"tokens_max":      1024,
		},
		At: time.Unix(1_700_000_000, 0),
	}
	cs, err := NewCapabilityCollector(NewMockCapabilityAdapter()).Collect("mock-a", raw)
	if err != nil {
		t.Fatalf("Mock 适配失败: %v", err)
	}
	if sv := cs.Get(SignalPrefillRate); sv.State() != SignalUnavailable {
		v, _ := sv.Float()
		t.Errorf("Mock 上 prefill_rate 必须 unavailable（不得由 base_latency_ms/tokens_range 派生），"+
			"实际 %s 值 %v", sv.State(), v)
	}
}

// ---------------------------------------------------------------- llama.cpp 适配器

// TestLlamaCppStructuralAbsencesAreUnavailable 是需求 4 在**真机后端**上的守卫。
//
// 同一份读数里同时出现"真零"与"没有"，两者的数值都是 0：
//
//	waiting_requests = 0  available    （llamacpp:requests_deferred 真的报了 0）
//	kv_pressure      = —  unavailable  （15 个系列里根本没有 KV 量）
//
// 如果实现把后者写成 0，两行会变得一模一样，而这正是本层要防的事。
func TestLlamaCppStructuralAbsencesAreUnavailable(t *testing.T) {
	col := NewCapabilityCollector(NewLlamaCppCapabilityAdapter())
	at := time.Unix(1_700_000_000, 0)

	// 第一轮：只建立计数器基线，速率类信号应当 unavailable（不是 0）。
	first, err := col.Collect("9101", RawBackendReport{
		Kind: BackendKindLlamaCpp, Text: measuredLlamaCppProps,
		Fields: measuredLlamaCppMetrics, At: at,
	})
	if err != nil {
		t.Fatalf("llama.cpp 首轮适配失败: %v", err)
	}
	for _, id := range []SignalID{SignalPrefillRate, SignalDecodeRate, SignalPureTPOT} {
		if first.State(id) != SignalUnavailable {
			v, _ := first.Get(id).Float()
			t.Errorf("首轮 %s 应 unavailable（仅建立基线），实际 %s 值 %v", id, first.State(id), v)
		}
	}

	// 第二轮：计数器有增量，速率类信号变为 available。
	next := map[string]float64{}
	for k, v := range measuredLlamaCppMetrics {
		next[k] = v
	}
	next["llamacpp:prompt_tokens_total"] = 50000
	next["llamacpp:prompt_seconds_total"] = 24.0
	next["llamacpp:tokens_predicted_total"] = 110000
	next["llamacpp:tokens_predicted_seconds_total"] = 1470.0
	second, err := col.Collect("9101", RawBackendReport{
		Kind: BackendKindLlamaCpp, Text: measuredLlamaCppProps,
		Fields: next, At: at.Add(10 * time.Second),
	})
	if err != nil {
		t.Fatalf("llama.cpp 次轮适配失败: %v", err)
	}

	// ---- 结构性缺席：四个 KV/专家信号 + 两个在途 token 信号 ----
	wantUnavailable := []SignalID{
		SignalKVPressure, SignalKVBytes, SignalKVBlocks,
		SignalExpertPressure, SignalInflightPromptTokens, SignalInflightOutputTokens,
	}
	for _, id := range wantUnavailable {
		sv := second.Get(id)
		if sv.State() != SignalUnavailable {
			v, _ := sv.Float()
			t.Errorf("llama.cpp 上 %s 必须 unavailable（实测无此量），实际 %s 值 %v（来源 %q）",
				id, sv.State(), v, sv.Source())
		}
		if sv.Source() == "" || sv.Note() == "" {
			t.Errorf("%s 必须写明在哪里找过以及为什么没有（source=%q note=%q）", id, sv.Source(), sv.Note())
		}
	}

	// ---- 真零：同一份读数里，这两个 0 是**真的读到了 0** ----
	wait := second.Get(SignalWaitingRequests)
	if !wait.Available() {
		t.Fatalf("waiting_requests 必须 available（requests_deferred 确实报了 0），实际 %s", wait.State())
	}
	if v, ok := wait.Float(); !ok || v != 0 {
		t.Errorf("waiting_requests 应为真零且 ok=true，实际 (%v,%v)", v, ok)
	}
	act := second.Get(SignalActiveDecodeStreams)
	if !act.Available() {
		t.Fatalf("active_decode_streams 必须 available（requests_processing 报了 0），实际 %s", act.State())
	}
	if v, _ := act.Float(); v != 0 {
		t.Errorf("本例中 active_decode_streams 应为 0，实际 %v", v)
	}

	// ---- 前缀命中：累计计数器，实测 1.01917e6 ----
	hit := second.Get(SignalPrefixHitTokens)
	if !hit.Available() {
		t.Fatalf("prefix_hit_tokens 必须 available，实际 %s", hit.State())
	}
	if v, _ := hit.Float(); v != 1.01917e6 {
		t.Errorf("prefix_hit_tokens 应为实测值 1.01917e6，实际 %v", v)
	}
	if !strings.Contains(hit.Note(), "累计") {
		t.Errorf("prefix_hit_tokens 的口径说明必须点明它是累计计数器，实际 %q", hit.Note())
	}

	// 声明与读数一致。
	prof := col.Profile()
	if !prof.Verified {
		t.Error("llama.cpp 的声明来自本轮实测，Verified 必须为 true")
	}
	for _, id := range wantUnavailable {
		if prof.Declares(id) {
			t.Errorf("%s 不应在 llama.cpp 的声明里（实测该引擎没有这个量）", id)
		}
	}
}

// TestLlamaCppRatesAreDeltasNotLifetimeAverages 验证"累计计数器必须取增量"。
//
// 实测的生命周期均值与区间增量**不相等**，因此这条测试能真正区分两种实现：
//
//	生命周期均值 pure TPOT = 1430.29 / 105793 × 1000 = 13.520 ms
//	区间增量     pure TPOT = 39.71 / 4207 × 1000   =  9.439 ms
func TestLlamaCppRatesAreDeltasNotLifetimeAverages(t *testing.T) {
	col := NewCapabilityCollector(NewLlamaCppCapabilityAdapter())
	at := time.Unix(1_700_000_000, 0)
	if _, err := col.Collect("9101", RawBackendReport{
		Kind: BackendKindLlamaCpp, Fields: measuredLlamaCppMetrics, At: at,
	}); err != nil {
		t.Fatalf("首轮失败: %v", err)
	}
	next := map[string]float64{}
	for k, v := range measuredLlamaCppMetrics {
		next[k] = v
	}
	next["llamacpp:prompt_tokens_total"] = 50000
	next["llamacpp:prompt_seconds_total"] = 24.0
	next["llamacpp:tokens_predicted_total"] = 110000
	next["llamacpp:tokens_predicted_seconds_total"] = 1470.0
	cs, err := col.Collect("9101", RawBackendReport{
		Kind: BackendKindLlamaCpp, Fields: next, At: at.Add(10 * time.Second),
	})
	if err != nil {
		t.Fatalf("次轮失败: %v", err)
	}

	tpot, ok := cs.Get(SignalPureTPOT).Float()
	if !ok {
		t.Fatalf("次轮 pure_tpot 应 available，实际 %s", cs.Get(SignalPureTPOT).State())
	}
	wantDelta := (1470.0 - 1430.29) / (110000.0 - 105793.0) * 1000.0
	wantLifetime := 1430.29 / 105793.0 * 1000.0
	if math.Abs(tpot-wantDelta) > 1e-6 {
		t.Errorf("pure_tpot 应为区间增量值 %.6f，实际 %.6f", wantDelta, tpot)
	}
	if math.Abs(tpot-wantLifetime) < 1e-3 {
		t.Errorf("pure_tpot 落到了生命周期均值 %.6f 上——说明没有取增量", wantLifetime)
	}

	// 三个速率类信号的来源必须写明是"由累计量推导"，否则读者会以为它是直接读数。
	for _, id := range []SignalID{SignalPrefillRate, SignalDecodeRate, SignalPureTPOT} {
		src := cs.Get(id).Source()
		if !strings.Contains(src, "derived") {
			t.Errorf("%s 的来源必须标出 derived，实际 %q", id, src)
		}
	}
}

// TestCounterBaselineSemantics 锁定累计计数器换算的四条语义。
func TestCounterBaselineSemantics(t *testing.T) {
	b := NewCounterBaseline()
	t0 := time.Unix(1_700_000_000, 0)

	// ① 首次只建立基线。
	if v, st, note := b.Rate(100, t0); st != SignalUnavailable || v != 0 || note == "" {
		t.Errorf("首次读取应 unavailable 且带说明，实际 (%v,%s,%q)", v, st, note)
	}
	// ② 正常增量。
	v, st, _ := b.Rate(160, t0.Add(10*time.Second))
	if st != SignalAvailable || math.Abs(v-6.0) > 1e-9 {
		t.Errorf("Δ60/10s 应为 6，实际 (%v,%s)", v, st)
	}
	// ③ 时间窗为零 ⇒ invalid（不是 0，也不是沿用上次）。
	if v, st, note := b.Rate(200, t0.Add(10*time.Second)); st != SignalInvalid || v != 0 || note == "" {
		t.Errorf("零时间窗应 invalid，实际 (%v,%s,%q)", v, st, note)
	}
	// ④ 计数器回退 ⇒ invalid 并重建基线（绝不产生负速率）。
	if v, st, note := b.Rate(5, t0.Add(20*time.Second)); st != SignalInvalid || v != 0 || note == "" {
		t.Errorf("计数器回退应 invalid，实际 (%v,%s,%q)", v, st, note)
	}
	if v, st, _ := b.Rate(25, t0.Add(30*time.Second)); st != SignalAvailable || math.Abs(v-2.0) > 1e-9 {
		t.Errorf("重建基线后 Δ20/10s 应为 2，实际 (%v,%s)", v, st)
	}
}

// ---------------------------------------------------------------- 逐请求计时

// TestPerRequestTimingsFromMeasuredBody 用**实测响应体原文**验证逐请求口径。
func TestPerRequestTimingsFromMeasuredBody(t *testing.T) {
	tt, err := ParsePerRequestTimings([]byte(measuredResponseBody))
	if err != nil {
		t.Fatalf("解析实测响应体失败: %v", err)
	}
	if !tt.CacheNOk || tt.CacheN != 5 {
		t.Errorf("cache_n 应为 5（实测），实际 (%v,%v)", tt.CacheN, tt.CacheNOk)
	}
	if !tt.PromptNOk || tt.PromptN != 22 {
		t.Errorf("prompt_n 应为 22（实测，27−5=22 自洽），实际 (%v,%v)", tt.PromptN, tt.PromptNOk)
	}
	if !tt.PredictedPerTokenMSOk || math.Abs(tt.PredictedPerTokenMS-34.6335) > 1e-9 {
		t.Errorf("predicted_per_token_ms 应为 34.6335（实测），实际 (%v,%v)",
			tt.PredictedPerTokenMS, tt.PredictedPerTokenMSOk)
	}
	// 后端用的分母是 n−1：69.267 / (3−1) = 34.6335，与项目定义一致。
	if got := tt.PredictedMS / float64(tt.PredictedN-1); math.Abs(got-tt.PredictedPerTokenMS) > 1e-9 {
		t.Errorf("predicted_ms/(n−1)=%v 应与后端自报的 %v 一致——不一致说明后端换了分母口径", got, tt.PredictedPerTokenMS)
	}

	// saved_prefill_ms = cache_n × prompt_per_token_ms（实测 5 × 2.67313636… = 13.3657）
	pol := DefaultTimingPolicy()
	saved, ok := tt.SavedPrefillMS(pol)
	if !ok {
		t.Fatal("saved_prefill_ms 应可算（prompt_n=22 ≥ 下限 16，两个输入都在）")
	}
	want := 5 * 2.6731363636363636
	if math.Abs(saved-want) > 1e-9 {
		t.Errorf("saved_prefill_ms 应为 %.6f，实际 %.6f", want, saved)
	}

	// 逐请求单价可以回退到 prompt_ms/prompt_n（58.809/22 与 per_token 字段一致）。
	if u, ok := tt.PromptMSPerTokenWith(pol); !ok || math.Abs(u-2.6731363636363636) > 1e-9 {
		t.Errorf("prefill 单价应为 2.67313636…，实际 (%v,%v)", u, ok)
	}

	// 能力信号：命中量来自**响应体**，来源必须与 /metrics 分列。
	cs := tt.CapabilitySet("9101", time.Unix(1_700_000_000, 0))
	hit := cs.Get(SignalPrefixHitTokens)
	if !hit.Available() {
		t.Fatalf("逐请求 prefix_hit_tokens 应 available，实际 %s", hit.State())
	}
	if v, _ := hit.Float(); v != 5 {
		t.Errorf("逐请求 prefix_hit_tokens 应为 5，实际 %v", v)
	}
	if !strings.Contains(hit.Source(), "response.") {
		t.Errorf("逐请求来源必须标明 response.*（与 /metrics 累计量分列），实际 %q", hit.Source())
	}
	if !strings.Contains(hit.Note(), "累计") {
		t.Errorf("逐请求口径的说明里必须点出它与 /metrics 累计量的区别，实际 %q", hit.Note())
	}
	// KV 类信号在响应体口径下必须 unavailable。
	for _, id := range []SignalID{SignalKVPressure, SignalKVBytes, SignalKVBlocks, SignalExpertPressure, SignalWaitingRequests} {
		if cs.State(id) != SignalUnavailable {
			t.Errorf("响应体不携带 %s，必须 unavailable，实际 %s", id, cs.State(id))
		}
	}
}

// TestPerRequestTimingsMissingIsNotZero 是需求 3/4 在逐请求链路上的守卫：
// 不返回 `timings` 的后端/流式路径必须产出 unavailable，不能是 0。
func TestPerRequestTimingsMissingIsNotZero(t *testing.T) {
	// 只有 usage 块（部分后端/流式路径就是这样）：命中量可用，计时不可用。
	partial := `{"usage":{"prompt_tokens":27,"prompt_tokens_details":{"cached_tokens":5}}}`
	tt, err := ParsePerRequestTimings([]byte(partial))
	if err != nil {
		t.Fatalf("只有 usage 块时不应报错: %v", err)
	}
	if !tt.CacheNOk || tt.CacheN != 5 {
		t.Errorf("usage 口径的命中量应可用，实际 (%v,%v)", tt.CacheN, tt.CacheNOk)
	}
	if tt.PredictedPerTokenMSOk || tt.PredictedPerSecondOk || tt.PromptPerSecondOk {
		t.Error("没有 timings 块时，三个计时字段的有效位必须全为 false")
	}
	if _, ok := tt.SavedPrefillMS(DefaultTimingPolicy()); ok {
		t.Error("没有 prefill 单价时 saved_prefill_ms 必须不可算，而不是 0")
	}
	cs := tt.CapabilitySet("x", time.Time{})
	if cs.State(SignalPureTPOT) != SignalUnavailable {
		t.Errorf("缺 timings 时 pure_tpot 必须 unavailable，实际 %s", cs.State(SignalPureTPOT))
	}
	if v, ok := cs.Get(SignalPureTPOT).Float(); ok || v != 0 {
		t.Errorf("缺 timings 时 pure_tpot 的取值必须是 (0,false)，实际 (%v,%v)", v, ok)
	}

	// 两个块都没有 ⇒ 解析失败（"成功解析出零个字段"与"解析失败"必须一致）。
	if _, err := ParsePerRequestTimings([]byte(`{"choices":[{"index":0}]}`)); err == nil {
		t.Error("既无 timings 也无 usage.prompt_tokens_details 时必须返回错误")
	}
	if _, err := ParsePerRequestTimings([]byte(`not json`)); err == nil {
		t.Error("畸形 JSON 必须返回错误")
	}

	// 零值 PerRequestTimings：12 个信号全部 unavailable。
	var zero PerRequestTimings
	sigs := zero.Signals(time.Time{})
	if len(sigs) != len(AllSignalIDs) {
		t.Fatalf("Signals() 应覆盖全部 %d 个信号，实际 %d", len(AllSignalIDs), len(sigs))
	}
	for id, sv := range sigs {
		if sv.State() != SignalUnavailable {
			t.Errorf("零值逐请求计时的 %s 必须 unavailable，实际 %s", id, sv.State())
		}
	}
}

// measuredHighHitBody 是**真机冻结轨迹首条**（kind=repeat tier=short）的实测响应计时。
//
// 这一行的要害：`prompt_n = 1`，而 `cache_n = 1889`。
// 该轨迹只有 4 个不同的 ~1890-token system 提示词，被 `--cache-ram` 常驻，
// 实测前缀命中率 99.95%（1889/1890）⇒ **`prompt_n = 1` 是常态而不是边角**。
//
// 该请求整个 wall time 只有 251 ms。
const measuredHighHitBody = `{"usage":{"completion_tokens":12,"prompt_tokens":1890,` +
	`"prompt_tokens_details":{"cached_tokens":1889}},` +
	`"timings":{"cache_n":1889,"prompt_n":1,"prompt_ms":30.048,` +
	`"prompt_per_token_ms":30.048,"prompt_per_second":33.280,` +
	`"predicted_n":12,"predicted_ms":200.0,"predicted_per_token_ms":18.18,` +
	`"predicted_per_second":55.0}}`

// TestSavedPrefillRefusesUnestimableUnitRate 是**负向用例**，锁住一个真实缺陷。
//
// 缺陷原状：`PromptMSPerToken()` 只挡住除零（`PromptN > 0`），于是
// `prompt_n = 1` 照样通过，`prompt_per_token_ms = 30.048` 被当成"每 token 的
// 边际 prefill 成本"，`saved_prefill_ms = 1889 × 30.048 = 56,761 ms`。
// 而该请求整个 wall time 只有 251 ms ⇒ **56.8 秒的"省下的 prefill"**。
//
// 它是要与毫秒级 `extra_decode_pressure_ms` 相减的，因此第一项会把
// `prefix_benefit` 完全支配——**量纲错误，不是精度问题**。
//
// 断言：`prompt_n` 低于下限时**不再产出 5.7e4 量级**，而是 unavailable；
// 有聚合边际单价兜底时给出一个合理量级（千毫秒级，与 1889 token 的真实
// prefill 量级一致），而不是被 11 倍固定开销放大后的那个数。
func TestSavedPrefillRefusesUnestimableUnitRate(t *testing.T) {
	tt, err := ParsePerRequestTimings([]byte(measuredHighHitBody))
	if err != nil {
		t.Fatalf("解析实测高命中响应体失败: %v", err)
	}
	if tt.PromptN != 1 || tt.CacheN != 1889 {
		t.Fatalf("预设不成立：实测应为 prompt_n=1 / cache_n=1889，实际 %d / %d", tt.PromptN, tt.CacheN)
	}

	// ① 只靠逐请求单价 ⇒ 必须 unavailable，**不得**是 56,761 ms。
	pol := DefaultTimingPolicy()
	got, ok := tt.SavedPrefillMS(pol)
	if ok {
		if got > 1e4 {
			t.Fatalf("prompt_n=1 时不得产出量纲错误的大数：期望 unavailable，"+
				"实际 %.1f ms（旧实现的 1889×30.048 = %.1f ms）", got, 1889*30.048)
		}
		t.Fatalf("prompt_n=1 时逐请求单价不可估计，saved_prefill_ms 必须 unavailable，实际 %.1f ms", got)
	}
	if got != 0 {
		t.Errorf("不可估计时取值必须是 0（配合 ok=false），实际 %v", got)
	}

	// 原因必须可读——否则排查者只会看到"prefix 收益一直是空的"。
	reason := tt.UnitRateUnavailableReason(pol)
	if !strings.Contains(reason, "prompt_n=1") || !strings.Contains(reason, "16") {
		t.Errorf("不可估计的原因必须点出 prompt_n 与下限，实际 %q", reason)
	}

	// 下限可显式放宽到 1（模拟"我就是要逐请求单价"）：此时会退回到旧行为，
	// 断言这正是**显式选择**的结果，而不是默认行为。
	if v, ok := tt.SavedPrefillMS(TimingPolicy{MinPromptTokensForUnitRate: 1}); !ok || math.Abs(v-1889*30.048) > 1e-6 {
		t.Errorf("显式把下限设为 1 时应复现逐请求口径（%.1f），实际 (%v,%v)", 1889*30.048, v, ok)
	}

	// ② 有聚合边际单价兜底（大样本、单价 2.6731 ms/token）⇒ 给出合理量级。
	//    1889 × 2.6731 = 5049 ms，与"1890 token 真做 prefill 的量级"一致，
	//    而不是被固定开销放大 11 倍后的 56,761 ms。
	agg := TimingPolicy{MinPromptTokensForUnitRate: 16, AggregateUnitMS: 2.6731363636363636, AggregateSamples: 500}
	v, ok := tt.SavedPrefillMS(agg)
	if !ok {
		t.Fatal("有聚合单价样本时应能估算")
	}
	wantAgg := 1889 * 2.6731363636363636
	if math.Abs(v-wantAgg) > 1e-6 {
		t.Errorf("聚合口径应为 %.1f ms，实际 %.1f", wantAgg, v)
	}
	if v >= 1889*30.048 {
		t.Errorf("聚合口径必须显著小于被固定开销放大的旧值 %.1f，实际 %.1f", 1889*30.048, v)
	}

	// ③ "配了单价但没样本"不得被当成可用——与"没有"是两回事。
	if _, ok := tt.SavedPrefillMS(TimingPolicy{AggregateUnitMS: 2.6731, AggregateSamples: 0}); ok {
		t.Error("聚合样本数为 0 时不得使用聚合单价")
	}
}

// TestPromptNZeroNeverDivides 守住最基础的一格：prompt_n = 0 时不得除零，
// 且即便下限被设为 0（归一化后仍回落默认值）也不会走除法。
func TestPromptNZeroNeverDivides(t *testing.T) {
	body := `{"usage":{"prompt_tokens_details":{"cached_tokens":10}},` +
		`"timings":{"cache_n":10,"prompt_n":0,"prompt_ms":12.5,"prompt_per_second":0}}`
	tt, err := ParsePerRequestTimings([]byte(body))
	if err != nil {
		t.Fatalf("解析失败: %v", err)
	}
	if tt.PromptN != 0 || !tt.PromptNOk {
		t.Fatalf("prompt_n 应为已发布且为 0，实际 (%d,%v)", tt.PromptN, tt.PromptNOk)
	}
	if _, ok := tt.PromptMSPerTokenWith(DefaultTimingPolicy()); ok {
		t.Error("prompt_n=0 时单价必须不可估计（不得由 prompt_ms/0 得到 +Inf）")
	}
	// 下限传 0 / 负数时必须回落到默认值，而不是"下限为 0 于是允许除 0"。
	for _, pol := range []TimingPolicy{
		{MinPromptTokensForUnitRate: 0},
		{MinPromptTokensForUnitRate: -5},
	} {
		if _, ok := tt.PromptMSPerTokenWith(pol); ok {
			t.Errorf("下限 %d 应归一化到默认值，prompt_n=0 仍不可估计", pol.MinPromptTokensForUnitRate)
		}
		if pol.minPromptTokens() != DefaultMinPromptTokensForUnitRate {
			t.Errorf("下限归一化应为 %d，实际 %d", DefaultMinPromptTokensForUnitRate, pol.minPromptTokens())
		}
	}
}

// TestPureTPOTCrossCheck 验证"后端自报值 vs 网关观测"的一致性核对。
//
// 它只报告偏差，**不产生第二个真相来源**：任何一侧缺失都只能是"不知道"。
func TestPureTPOTCrossCheck(t *testing.T) {
	// 完全一致。
	if ratio, ok, known := PureTPOTCrossCheck(34.6335, 34.6335, 0); !known || !ok || math.Abs(ratio-1) > 1e-12 {
		t.Errorf("同值应为一致，实际 (%v,%v,%v)", ratio, ok, known)
	}
	// 3% 偏差：默认 5% 容差内。
	if _, ok, known := PureTPOTCrossCheck(103, 100, 0); !known || !ok {
		t.Errorf("3%% 偏差应在默认容差内，实际 (%v,%v)", ok, known)
	}
	// 20% 偏差：超出容差 ⇒ 不一致（这正是要抓的"网关解码窗口测量有偏差"）。
	if _, ok, known := PureTPOTCrossCheck(120, 100, 0); !known || ok {
		t.Errorf("20%% 偏差应判为不一致，实际 (%v,%v)", ok, known)
	}
	// 任一侧缺失/非正 ⇒ 不知道，**不得**当成"一致"。
	for _, tc := range [][2]float64{{0, 100}, {100, 0}, {-1, 100}, {100, -1}} {
		if _, ok, known := PureTPOTCrossCheck(tc[0], tc[1], 0); known || ok {
			t.Errorf("输入 %v 时应为「不知道」，实际 (%v,%v)", tc, ok, known)
		}
	}
}

// ---------------------------------------------------------------- 缝与声明

// TestDeclaredAdaptersDoNotFabricateSignals 验证"只声明未实现"的适配器
// 会明确报错，而不是返回一个空能力集。
//
// 返回空集会让"这个引擎还没接"与"这个引擎什么信号都没有"看起来一样，
// 而两者的处置完全不同：前者要写适配器，后者要换引擎。
func TestDeclaredAdaptersDoNotFabricateSignals(t *testing.T) {
	for _, kind := range []BackendKind{BackendKindVLLM, BackendKindSGLang, BackendKindDeepSeek} {
		a, ok := CapabilityAdapterFor(kind)
		if !ok {
			t.Fatalf("%s 的适配器应已登记（只有声明也算登记）", kind)
		}
		if a.Kind() != kind {
			t.Errorf("%s 的适配器 Kind 不匹配: %s", kind, a.Kind())
		}
		cs, err := a.Adapt("x", RawBackendReport{Kind: kind})
		if err == nil {
			t.Errorf("%s 的 Adapt 尚未实现，必须返回错误而不是空能力集（实际 %v）", kind, cs)
		}
		if cs != nil {
			t.Errorf("%s 的 Adapt 未实现时不得返回能力集，实际 %v", kind, cs)
		}
		prof := a.Profile()
		if prof.Verified {
			t.Errorf("%s 的声明本轮没有真端点可验，Verified 必须为 false（assumed）", kind)
		}
		if !strings.Contains(prof.Descriptor(), "assumed") {
			t.Errorf("%s 的声明描述必须标出 assumed，实际 %q", kind, prof.Descriptor())
		}
	}

	// 实测过的两种必须有真实现。
	for _, kind := range []BackendKind{BackendKindMock, BackendKindLlamaCpp} {
		a, ok := CapabilityAdapterFor(kind)
		if !ok {
			t.Fatalf("%s 的适配器应已登记", kind)
		}
		if _, err := a.Adapt("x", RawBackendReport{Kind: kind}); err != nil {
			t.Errorf("%s 是本轮实测过的引擎，Adapt 不应报错: %v", kind, err)
		}
		if !a.Profile().Verified {
			t.Errorf("%s 的声明来自实测，Verified 应为 true", kind)
		}
	}

	// 未知引擎不返回适配器（不返回一个"什么都不做"的替身）。
	if _, ok := CapabilityAdapterFor(BackendKind("nope")); ok {
		t.Error("未知引擎不应有适配器")
	}
}

// TestSignalSpecsCoverAllTwelve 锁定 12 个信号都有规格、且未知名不被静默接受。
func TestSignalSpecsCoverAllTwelve(t *testing.T) {
	if len(AllSignalIDs) != 12 {
		t.Fatalf("信号数应为 12，实际 %d", len(AllSignalIDs))
	}
	seen := map[SignalID]bool{}
	for _, id := range AllSignalIDs {
		if seen[id] {
			t.Errorf("信号 %s 在 AllSignalIDs 里重复", id)
		}
		seen[id] = true
		sp, ok := SignalSpecOf(id)
		if !ok {
			t.Errorf("%s 缺少 SignalSpec", id)
			continue
		}
		if sp.Unit == "" || sp.Kind == "" || sp.Note == "" {
			t.Errorf("%s 的规格不完整: %+v", id, sp)
		}
		if sp.ID != id {
			t.Errorf("%s 的规格 ID 不匹配: %s", id, sp.ID)
		}
	}
	if _, ok := ParseSignalID("kv_pressure"); !ok {
		t.Error("合法信号名应能解析")
	}
	if _, ok := ParseSignalID("KV_PRESSURE"); !ok {
		t.Error("信号名解析应大小写不敏感")
	}
	if _, ok := ParseSignalID("kv_pressur"); ok {
		t.Error("拼错的信号名不得被静默接受（会变成一条永不生效的规则）")
	}
	if ParseBackendKind("") != BackendKindUnknown || ParseBackendKind("LLamaCPP") != BackendKindLlamaCpp {
		t.Error("后端种类解析行为不符")
	}
}

// TestProviderTakesOverKVSignalCompletely 验证提供者一旦接管，
// "没有信号"就由提供者说了算，不再回落到 M4 的旧值。
//
// 若回落到 M4，就会出现"提供者说没有、M4 里却还留着上一次的旧值"这种
// 两个来源打架的状态——而那正是 `MarkMetricsStale` 保留旧值的语义试图避免的混淆。
func TestProviderTakesOverKVSignalCompletely(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newTestScheduler(t, reg, 100)

	// M4 里有一个**陈旧但保留**的高 KV 值。
	setKVUsage(reg, "e1", 0.99, true)

	// 提供者明确说"这个实例没有 KV 信号"。
	p := newFakeCapabilityProvider()
	p.putKV("e1", Unavailable("llamacpp:/metrics", "该引擎无 KV 量"))
	s.SetCapabilityProvider(p)

	if _, ok := s.kvUsageFor(reg.Get("e1").Snapshot()); ok {
		t.Error("提供者已接管且报 unavailable 时，不得回落到 M4 的旧值")
	}

	// 未注入提供者时，逐字返回 M4 的值（与改动前的表达式一致）。
	s2 := newTestScheduler(t, reg, 100)
	usage, ok := s2.kvUsageFor(reg.Get("e1").Snapshot())
	if !ok || math.Abs(usage-0.99) > 1e-12 {
		t.Errorf("未注入提供者时应逐字返回 M4 的值 (0.99,true)，实际 (%v,%v)", usage, ok)
	}
}

// TestProjectRegistrySignalsMatchesM4Fields 验证投影与 M4 的字段一一对应
// （改名 + 单位标注，不做任何推导）。
func TestProjectRegistrySignalsMatchesM4Fields(t *testing.T) {
	sig := registry.Signals{}
	sig.BackendPromptTokensPS, sig.BackendPromptTokensPSVal = 2080, true
	sig.BackendDecodeTokensPS, sig.BackendDecodeTokensPSVal = 73.97, true
	sig.BackendTPOTMS, sig.BackendTPOTMSVal = 13.52, true
	sig.KVCacheUsage, sig.KVCacheUsageVal = 0, true // 真零
	sig.BackendPrefixCachedTokens, sig.BackendPrefixCachedTokensVal = 1_019_170, true
	sig.QueueDepth, sig.QueueDepthVal = 7, true

	cs := ProjectRegistrySignals("e9", sig)
	for _, tc := range []struct {
		id   SignalID
		want float64
	}{
		{SignalPrefillRate, 2080},
		{SignalDecodeRate, 73.97},
		{SignalPureTPOT, 13.52},
		{SignalKVPressure, 0},
		{SignalPrefixHitTokens, 1_019_170},
		{SignalWaitingRequests, 7},
	} {
		sv := cs.Get(tc.id)
		if !sv.Available() {
			t.Errorf("%s 应 available，实际 %s", tc.id, sv.State())
			continue
		}
		if v, _ := sv.Float(); math.Abs(v-tc.want) > 1e-9 {
			t.Errorf("%s 应为 %v，实际 %v", tc.id, tc.want, v)
		}
	}
	// KV 的真零在投影里同样是 available 0。
	if v, ok := cs.Get(SignalKVPressure).Float(); !ok || v != 0 {
		t.Errorf("M4 的 KV 真零应投影为 available 0，实际 (%v,%v)", v, ok)
	}
}

// TestCapabilitySetDescriptorListsAllTwelve 验证诊断描述列出全部 12 个信号
// （缺的那几个必须在文本里可见，而不是被省略）。
func TestCapabilitySetDescriptorListsAllTwelve(t *testing.T) {
	cs := NewCapabilitySet("e1", BackendKindLlamaCpp, "llamacpp")
	d := cs.Descriptor()
	for _, id := range AllSignalIDs {
		if !strings.Contains(d, string(id)) {
			t.Errorf("诊断描述应包含 %s，实际 %q", id, d)
		}
	}
	if !strings.Contains(d, "kv_pressure=unavailable") {
		t.Errorf("空能力集里 kv_pressure 应显示为 unavailable，实际 %q", d)
	}
	if got := len(cs.Missing()); got != 12 {
		t.Errorf("空能力集的缺失数应为 12，实际 %d", got)
	}
	if ids := cs.IDs(); len(ids) != 12 || ids[0] != AllSignalIDs[0] {
		t.Errorf("IDs() 应返回固定顺序的全集，实际 %v", ids)
	}
	// counts 三态相加必须等于 12。
	if a, i, u := cs.Counts(); a+i+u != 12 {
		t.Errorf("三态计数之和应为 12，实际 %d+%d+%d", a, i, u)
	}
}

// TestRegisteredAdaptersAreSortedAndStable 验证注册表诊断口是确定性的。
func TestRegisteredAdaptersAreSortedAndStable(t *testing.T) {
	got := RegisteredCapabilityAdapters()
	if !sort.SliceIsSorted(got, func(i, j int) bool { return got[i] < got[j] }) {
		t.Errorf("注册表顺序应稳定排序，实际 %v", got)
	}
	want := map[BackendKind]bool{
		BackendKindMock: true, BackendKindLlamaCpp: true,
		BackendKindVLLM: true, BackendKindSGLang: true, BackendKindDeepSeek: true,
	}
	for _, k := range got {
		if !want[k] {
			t.Errorf("出现未预期的适配器 %s", k)
		}
		delete(want, k)
	}
	if len(want) != 0 {
		t.Errorf("缺少适配器: %v", want)
	}
}

// TestRepeatedRegisterPanics 验证重复注册会 panic（静默覆盖会让"到底是哪个
// 适配器在跑"变成不可知）。
func TestRepeatedRegisterPanics(t *testing.T) {
	defer func() {
		if recover() == nil {
			t.Error("重复注册同一 Kind 必须 panic")
		}
	}()
	RegisterCapabilityAdapter(NewMockCapabilityAdapter())
}

// TestNewCapabilityCollectorWithoutAdapterGivesAllUnavailable 验证"没有适配器"
// 是一条**安全的降级路径**：12 个信号全 unavailable，不是全 0。
func TestNewCapabilityCollectorWithoutAdapterGivesAllUnavailable(t *testing.T) {
	col := NewCapabilityCollector(nil)
	if col.Adapter() != nil {
		t.Error("nil 适配器的收集器不应有适配器")
	}
	cs, err := col.Collect("e1", RawBackendReport{})
	if err != nil {
		t.Fatalf("无适配器不应报错: %v", err)
	}
	if a, i, u := cs.Counts(); a != 0 || i != 0 || u != 12 {
		t.Errorf("无适配器时应为 (0,0,12)，实际 (%d,%d,%d)", a, i, u)
	}
	if p := col.Profile(); p.Kind != BackendKindUnknown || !p.Verified {
		t.Errorf("无适配器时的声明应为 unknown 且明确标注，实际 %+v", p)
	}
}

// TestRateDeriverMissingCounterIsUnavailable 验证缺一个计数器时
// 该速率信号是 unavailable（而不是用 0 顶替）。
func TestRateDeriverMissingCounterIsUnavailable(t *testing.T) {
	d := NewRateDeriver([]RateSpec{{
		Signal: SignalPrefillRate, Numerator: "a_total", Denominator: "a_seconds", Scale: 1,
	}})
	at := time.Unix(1_700_000_000, 0)
	out := d.Derive(RawBackendReport{Fields: map[string]float64{"a_total": 10}, At: at}, at)
	sv := out[SignalPrefillRate]
	if sv.State() != SignalUnavailable {
		t.Fatalf("缺分母时应 unavailable，实际 %s", sv.State())
	}
	if !strings.Contains(sv.Note(), "a_seconds") {
		t.Errorf("说明里必须点出缺的是哪个字段，实际 %q", sv.Note())
	}
	// 两个都在：首轮仍只建立基线。
	out = d.Derive(RawBackendReport{
		Fields: map[string]float64{"a_total": 10, "a_seconds": 1}, At: at,
	}, at)
	if out[SignalPrefillRate].State() != SignalUnavailable {
		t.Errorf("首轮应 unavailable，实际 %s", out[SignalPrefillRate].State())
	}
	// 次轮有增量。
	out = d.Derive(RawBackendReport{
		Fields: map[string]float64{"a_total": 40, "a_seconds": 3}, At: at.Add(2 * time.Second),
	}, at.Add(2*time.Second))
	sv = out[SignalPrefillRate]
	if !sv.Available() {
		t.Fatalf("次轮应 available，实际 %s", sv.State())
	}
	if v, _ := sv.Float(); math.Abs(v-15) > 1e-9 {
		t.Errorf("Δ30/Δ2s 应为 15，实际 %v", v)
	}
}

// ---------------------------------------------------------------- 需求 5：逐位不变

// capabilityScenario 构造一个"所有可调项都打开"的调度场景。
//
// 之所以把过载门 / 长短路分池 / 准入 / 容量感知全打开：只有在**最复杂**的
// 决策路径上比指纹，"全信号缺席 ⇒ 逐位不变"才是一条有内容的断言。
// 一个只走 weighted_cost 的对比会漏掉 KV 门、过载门这些真正会读信号的环节。
func capabilityScenario(t *testing.T) (*registry.Registry, *Scheduler) {
	t.Helper()
	reg := buildRegistry(t, 32768, "e1", "e2")
	seedThroughput(reg, "e1", 8)
	seedThroughput(reg, "e2", 14)
	reg.Get("e1").SetTokensInflightForTest(1200)
	reg.Get("e2").SetTokensInflightForTest(900)
	// M4 侧刻意**不给**任何 KV / 队列信号：这就是"新信号全缺席"的真实形态。
	sc := capacityCfg(func(c *Config) {
		c.MaxConcurrencyPerInstance = 100
		c.Capacity.KVPressureThreshold = 0.90
		c.Capacity.KVPressureExitThreshold = 0.80
		c.Admission.Enabled = true
		c.Admission.Default = AdmissionBudget{
			MaxWaitingRequests: 16, MaxInflightTokens: 8192, MaxDecodeStreams: 8,
		}
		c.OutputPools.Enabled = true
		c.Overload.Enabled = true
	})
	return reg, newSchedulerFromConfig(t, sc, reg, 100)
}

// TestAllSignalsAbsentKeepsDecisionsBitIdentical 是**需求 5 的真实测试**：
// 每一个新信号都缺席时，决策与"能力层从未参与"逐位相同。
//
// 做法不是在代码里断言"没读到"，而是把两次**真正跑出来的决策**压成
// 逐位指纹（`math.Float64bits`，不是浮点格式化）再比较：
//
//	A 面：从未注入提供者（能力层完全不参与）
//	B 面：注入一个对每个实例都返回"12 个信号全 unavailable"的提供者
//
// B 面会真的走到 `kvUsageFor` → `capabilityProviderOf` → 提供者这条链路上，
// 因此这条测试不是空转：如果实现里把"提供者说没有"回落成 0，或者把
// unavailable 当成 available 0 掺进评分与准入，指纹立刻分叉。
//
// 三组请求覆盖三种输出档位（short / long / xlong），让分池与
// decode 相关因子都被真正走到。
func TestAllSignalsAbsentKeepsDecisionsBitIdentical(t *testing.T) {
	reqs := [][]byte{
		[]byte(`{"max_tokens":32}`),   // short 档
		[]byte(`{"max_tokens":256}`),  // long 档
		[]byte(`{"max_tokens":2048}`), // xlong 档
		[]byte(`{}`),                  // 未给 max_tokens，走默认输出长度
	}

	_, a := capabilityScenario(t)
	_, b := capabilityScenario(t)
	// NewScheduler deliberately seeds tie-breaking from wall-clock time. These
	// fixtures are compared for signal-path equivalence, so align their random
	// streams; otherwise a valid weighted tie can select different endpoints,
	// and the ignored leases then make subsequent candidate loads diverge.
	a.rnd = rand.New(rand.NewSource(20260929))
	b.rnd = rand.New(rand.NewSource(20260929))
	// B 面用"空提供者"，模拟"能力信号全部缺席但通道已经接通"。
	b.SetCapabilityProvider(allUnavailableProvider{})

	for i, body := range reqs {
		// 同一个调度器上连续两次 Pick 会推进迟滞/预留状态，因此两面必须
		// 走**同样的调用序列**：一面一次，然后比指纹。
		_, da, _, errA := a.Pick("m1", body)
		_, db, _, errB := b.Pick("m1", body)
		if (errA == nil) != (errB == nil) {
			t.Fatalf("第 %d 次请求的错误面不一致: A=%v B=%v", i, errA, errB)
		}
		fa, fb := decisionFingerprint(da), decisionFingerprint(db)
		if fa != fb {
			t.Errorf("第 %d 次请求（body=%s）的决策指纹分叉——全信号缺席时行为必须逐位不变\n--- A ---\n%s\n--- B ---\n%s",
				i, body, fa, fb)
		}
	}

	// 诊断面（Explain）同样必须逐位一致：它是运维看的那一面，
	// 两条路径读出不同的成本分会让"决策日志解释不了选点"。
	for i, body := range reqs {
		ea, _, _, errA := a.Explain("m1", body)
		eb, _, _, errB := b.Explain("m1", body)
		if (errA == nil) != (errB == nil) {
			t.Fatalf("Explain 第 %d 次的错误面不一致: A=%v B=%v", i, errA, errB)
		}
		if len(ea) != len(eb) {
			t.Fatalf("Explain 第 %d 次候选数不一致: A=%d B=%d", i, len(ea), len(eb))
		}
		sa := breakdownFingerprint(ea)
		sb := breakdownFingerprint(eb)
		if sa != sb {
			t.Errorf("Explain 第 %d 次（body=%s）指纹分叉\n--- A ---\n%s\n--- B ---\n%s", i, body, sa, sb)
		}
	}
}

// TestCapabilityProviderMatchingM4KeepsDecisionsBitIdentical 是需求 5 的加强版：
// 即使提供者**真的报了一个值**，只要那个值与 M4 的读数一致，决策也必须不变。
//
// 它排除了"因为提供者通道存在就产生差异"这一种可能的伪回归，
// 同时证明提供者路径与直读 M4 路径**同口径**。
func TestCapabilityProviderMatchingM4KeepsDecisionsBitIdentical(t *testing.T) {
	body := []byte(`{"max_tokens":256}`)

	regA, a := capabilityScenario(t)
	a.rnd = rand.New(rand.NewSource(20260930))
	setKVUsage(regA, "e1", 0.50, true)
	setKVUsage(regA, "e2", 0.20, true)
	_, da, _, errA := a.Pick("m1", body)
	if errA != nil {
		t.Fatalf("A 面选点失败: %v", errA)
	}

	regB, b := capabilityScenario(t)
	b.rnd = rand.New(rand.NewSource(20260930))
	setKVUsage(regB, "e1", 0.50, true)
	setKVUsage(regB, "e2", 0.20, true)
	p := newFakeCapabilityProvider()
	p.putKV("e1", Available(0.50, "test:同 M4 口径"))
	p.putKV("e2", Available(0.20, "test:同 M4 口径"))
	b.SetCapabilityProvider(p)
	_, db, _, errB := b.Pick("m1", body)
	if errB != nil {
		t.Fatalf("B 面选点失败: %v", errB)
	}

	if fa, fb := decisionFingerprint(da), decisionFingerprint(db); fa != fb {
		t.Errorf("提供者报出与 M4 相同的 KV 值时，决策必须逐位不变\n--- A（直读 M4）---\n%s\n--- B（经提供者）---\n%s",
			fa, fb)
	}
}

// breakdownFingerprint 把一组 ScoreBreakdown 压成逐位可比的字符串。
func breakdownFingerprint(bs []ScoreBreakdown) string {
	sorted := make([]ScoreBreakdown, len(bs))
	copy(sorted, bs)
	sort.Slice(sorted, func(i, j int) bool { return sorted[i].InstanceID < sorted[j].InstanceID })
	var b strings.Builder
	for _, c := range sorted {
		fmt.Fprintf(&b, "%s cost=%d kvpen=%d kvvalid=%v work=%d eff=%d efftok=%d\n",
			c.InstanceID, math.Float64bits(c.Cost),
			math.Float64bits(c.KVPressurePenalty), c.KVPressureValid,
			math.Float64bits(c.CapacityWork), c.EffectiveInflight, c.EffectiveTokensInflight)
	}
	return b.String()
}

// TestCapabilityFingerprintSanity 是一次自检：指纹函数对同一决策必须稳定，
// 对不同决策必须不同。需求 5 的"逐位一致"断言完全依赖它，因此它自己也要被测。
func TestCapabilityFingerprintSanity(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1", "e2")
	s := newTestScheduler(t, reg, 100)
	_, d1, _, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("选点失败: %v", err)
	}
	fp := decisionFingerprint(d1)
	if fp == "" {
		t.Fatal("指纹不应为空")
	}
	// 复制一份并改一个数值：指纹必须变化。
	d2 := *d1
	d2.Cost = d1.Cost + 1e-12
	if decisionFingerprint(&d2) == fp {
		t.Error("成本变化 1e-12 时指纹必须变化（说明用的是 Float64bits 而不是格式化字符串）")
	}
	// 同一个决策再算一次必须完全一致。
	if decisionFingerprint(d1) != fp {
		t.Error("同一决策的指纹必须稳定")
	}
}

// decisionFingerprint 把一个决策压成**逐位可比**的字符串。
//
// 用 `math.Float64bits` 而不是 `%v`：需求 5 要证的是"逐位一致"，
// 而浮点格式化会把 1e-17 级差异抹平——那正好会放过真实的回归。
// 覆盖的字段按"决策结果 + 每个候选的全部评分因子 + 剔除列表"选取，
// 并对 map 类字段按 key 排序，保证确定性。
func decisionFingerprint(d *Decision) string {
	if d == nil {
		return "<nil>"
	}
	var b strings.Builder
	fmt.Fprintf(&b, "chosen=%s|cost=%d|unit=%s|strategy=%s|class=%s|fallback=%v|gated=%d\n",
		d.Chosen, math.Float64bits(d.Cost), d.CostUnit, d.Strategy, d.OutputClass,
		d.FallbackBypassedGates, d.FallbackGatedInstances)
	cands := make([]ScoreBreakdown, len(d.Candidates))
	copy(cands, d.Candidates)
	sort.Slice(cands, func(i, j int) bool { return cands[i].InstanceID < cands[j].InstanceID })
	for _, c := range cands {
		fmt.Fprintf(&b, "cand=%s cost=%d gpu=%d conc=%d ttft=%d queue=%d ctx=%d aff=%d\n",
			c.InstanceID, math.Float64bits(c.Cost),
			math.Float64bits(c.GPUNorm), math.Float64bits(c.ConcurrencyNorm),
			math.Float64bits(c.TTFTNorm), math.Float64bits(c.QueueNorm),
			math.Float64bits(c.ContextNorm), math.Float64bits(c.AffinityNorm))
		fmt.Fprintf(&b, "  eff=%d efftok=%d kvpen=%d kvratio=%d kvvalid=%v work=%d\n",
			c.EffectiveInflight, c.EffectiveTokensInflight,
			math.Float64bits(c.KVPressurePenalty), math.Float64bits(c.KVPressureRatio),
			c.KVPressureValid, math.Float64bits(c.CapacityWork))
		keys := make([]string, 0, len(c.Contribution))
		for k := range c.Contribution {
			keys = append(keys, k)
		}
		sort.Strings(keys)
		for _, k := range keys {
			fmt.Fprintf(&b, "  contrib=%s:%d\n", k, math.Float64bits(c.Contribution[k]))
		}
	}
	rej := make([]string, 0, len(d.Rejected))
	for _, r := range d.Rejected {
		rej = append(rej, fmt.Sprintf("%s/%s/%s/%s", r.InstanceID, r.Reason, r.Stage, r.Dimension))
	}
	sort.Strings(rej)
	fmt.Fprintf(&b, "rejected=%s\n", strings.Join(rej, ","))
	return b.String()
}
