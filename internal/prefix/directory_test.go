package prefix

import (
	"encoding/json"
	"strings"
	"testing"
	"time"
)

// msgs 构造规范化的 messages 字节（字段顺序与 cache 包一致）。
func msgs(t *testing.T, items ...map[string]any) []byte {
	t.Helper()
	out := make([]map[string]any, 0, len(items))
	out = append(out, items...)
	b, err := json.Marshal(out)
	if err != nil {
		t.Fatalf("构造 messages 失败: %v", err)
	}
	return b
}

func sys(content string) map[string]any {
	return map[string]any{"role": "system", "content": content}
}

func user(content string) map[string]any {
	return map[string]any{"role": "user", "content": content}
}

func assistant(content string) map[string]any {
	return map[string]any{"role": "assistant", "content": content}
}

// ---- 前缀提取 ----

// TestExtractPrefixSameSystemPrompt 验证共享 System Prompt 的请求得到相同前缀。
//
// 这是前缀缓存能生效的前提：同一个 System Prompt 配不同问题的请求，
// 必须算出同一个前缀哈希，否则引擎侧的 KV 复用永远不会被命中。
func TestExtractPrefixSameSystemPrompt(t *testing.T) {
	systemPrompt := strings.Repeat("你是一个专业的技术助手，请用简洁准确的语言回答问题。", 10)

	a := ExtractPrefix(msgs(t, sys(systemPrompt), user("什么是多级缓存？")))
	b := ExtractPrefix(msgs(t, sys(systemPrompt), user("什么是缓存命中率？")))
	c := ExtractPrefix(msgs(t, sys(systemPrompt), user("完全不同的第三个问题")))

	if a == "" {
		t.Fatal("应能提取出前缀")
	}
	if a != b || b != c {
		t.Errorf("共享 System Prompt 的请求应得到相同前缀：\n%s\n%s\n%s", a, b, c)
	}
}

// TestExtractPrefixIgnoresLastUserMessage 是本包最关键的一条测试。
//
// 前缀缓存的复用对象是"对话的历史部分"，而不是"当前这个问题"。
// 若把最后一条 user 消息算进前缀，哈希几乎不可能与他人相同，
// 亲和将永远命中不了——表现为"实现了前缀亲和服务但收益为零"。
func TestExtractPrefixIgnoresLastUserMessage(t *testing.T) {
	systemPrompt := strings.Repeat("这是系统提示词。", 20)

	base := msgs(t, sys(systemPrompt), user("问题 A"))
	changed := msgs(t, sys(systemPrompt), user("问题 A 但完全不同的一次提问"))

	if ExtractPrefix(base) != ExtractPrefix(changed) {
		t.Error("最后一条 user 消息不应参与前缀计算")
	}
}

// TestExtractPrefixDifferentSystemPrompt 验证不同 System Prompt 得到不同前缀。
func TestExtractPrefixDifferentSystemPrompt(t *testing.T) {
	a := ExtractPrefix(msgs(t,
		sys(strings.Repeat("系统提示词甲。", 20)), user("同样的问题")))
	b := ExtractPrefix(msgs(t,
		sys(strings.Repeat("系统提示词乙。", 20)), user("同样的问题")))

	if a == b {
		t.Error("不同 System Prompt 应得到不同前缀")
	}
}

// TestExtractPrefixIncludesHistory 验证多轮对话的历史被计入前缀。
func TestExtractPrefixIncludesHistory(t *testing.T) {
	long := strings.Repeat("历史内容。", 20)

	withHistory := ExtractPrefix(msgs(t,
		sys(long), user("第一轮问题"), assistant("第一轮回答"), user("第二轮问题")))
	withoutHistory := ExtractPrefix(msgs(t,
		sys(long), user("第二轮问题")))

	if withHistory == withoutHistory {
		t.Error("多轮对话的历史应计入前缀，否则无法复用已完成的多轮 KV")
	}
}

// TestExtractPrefixNoShareablePrefix 验证无可共享前缀时返回空串。
//
// 场景：只有一轮 user 消息、没有 System Prompt。此时前缀为空——
// 强行生成一个"前缀"只会让亲和退化成随机噪声。
func TestExtractPrefixNoShareablePrefix(t *testing.T) {
	if got := ExtractPrefix(msgs(t, user("只有一个问题"))); got != "" {
		t.Errorf("无 system 且只有一轮对话时应返回空前缀，实际 %q", got)
	}
}

// TestExtractPrefixShortSystemPromptIgnored 验证极短 System Prompt 不建立亲和。
//
// 理由：几乎所有请求都共享同一段短系统提示词，亲和会退化成"总是命中同一个
// 实例"，反而破坏负载均衡，而省下的 prefill 时间几乎为零。
func TestExtractPrefixShortSystemPromptIgnored(t *testing.T) {
	if got := ExtractPrefix(msgs(t, sys("你是助手"), user("问题"))); got != "" {
		t.Errorf("过短的 System Prompt 不应建立亲和，实际 %q", got)
	}
}

// TestExtractPrefixRespectsTokenBudget 验证超长对话不会无限参与前缀计算。
func TestExtractPrefixRespectsTokenBudget(t *testing.T) {
	// 构造远超 MaxPrefixTokens 的历史。
	items := []map[string]any{sys(strings.Repeat("系统提示。", 50))}
	for i := 0; i < 200; i++ {
		items = append(items, user(strings.Repeat("很长的历史内容。", 20)))
		items = append(items, assistant(strings.Repeat("很长的历史回答。", 20)))
	}
	items = append(items, user("当前问题"))

	// 应能正常返回，不 panic、不消耗过多时间。
	got := ExtractPrefix(msgs(t, items...))
	if got == "" {
		t.Error("超长对话仍应能提取出前缀（截断到预算内）")
	}
}

// TestExtractPrefixInvalidInput 验证非法输入返回空串而不是 panic。
func TestExtractPrefixInvalidInput(t *testing.T) {
	cases := [][]byte{
		nil,
		{},
		[]byte("{not-array}"),
		[]byte("[]"),
		[]byte(`[{"role":"user"}]`),
	}
	for _, c := range cases {
		got := ExtractPrefix(c)
		if got != "" {
			t.Errorf("输入 %q 应返回空前缀，实际 %q", c, got)
		}
	}
}

// ---- 目录 ----

func TestDirectoryObserveAndWeight(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute})

	if w := d.Weight("hash1", "inst-a"); w != 0 {
		t.Errorf("未登记时应返回 0，实际 %v", w)
	}

	d.Observe("hash1", "inst-a")

	w := d.Weight("hash1", "inst-a")
	if w <= 0.9 || w > 1.0 {
		t.Errorf("刚登记后权重应接近 1，实际 %v", w)
	}

	// 其他实例不应有亲和。
	if w := d.Weight("hash1", "inst-b"); w != 0 {
		t.Errorf("未登记的实例应返回 0，实际 %v", w)
	}
	// 其他前缀不应有亲和。
	if w := d.Weight("hash2", "inst-a"); w != 0 {
		t.Errorf("未登记的前缀应返回 0，实际 %v", w)
	}
}

// TestDirectoryWeightDecays 验证亲和度随时间线性衰减。
//
// 衰减的意义：KV 缓存被换出是渐进的，记录还在不代表缓存还在。
// 衰减让调度器对"快过期的亲和"少付代价。
func TestDirectoryWeightDecays(t *testing.T) {
	d := NewDirectory(Options{TTL: 200 * time.Millisecond})
	d.Observe("h", "i")

	fresh := d.Weight("h", "i")
	if fresh < 0.9 {
		t.Fatalf("刚登记时权重应接近 1，实际 %v", fresh)
	}

	time.Sleep(100 * time.Millisecond)
	mid := d.Weight("h", "i")
	if mid >= fresh {
		t.Errorf("权重应随时间下降：fresh=%v mid=%v", fresh, mid)
	}
	if mid < 0.2 || mid > 0.8 {
		t.Errorf("半程权重应约为 0.5，实际 %v", mid)
	}

	time.Sleep(150 * time.Millisecond)
	if late := d.Weight("h", "i"); late != 0 {
		t.Errorf("超过 TTL 后权重应为 0，实际 %v", late)
	}
}

// TestDirectoryMultipleInstances 验证同一前缀可在多实例上有记录。
//
// 场景：滚动发布或请求被分散发送时，同一前缀会在多个实例上都出现。
// 此时任选一个健康实例都是对的，因此必须记住全部候选而不是只记最后一个。
func TestDirectoryMultipleInstances(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute})
	d.Observe("h", "i1")
	d.Observe("h", "i2")
	d.Observe("h", "i3")

	for _, id := range []string{"i1", "i2", "i3"} {
		if w := d.Weight("h", id); w <= 0 {
			t.Errorf("实例 %s 应有亲和记录", id)
		}
	}
}

// TestDirectoryForget 验证实例下线时清除其全部记录。
//
// 若不清除，亲和记录会把流量持续引向一个已经不可用的节点，
// 直到 TTL 自然过期——这段时间里所有依赖亲和的路由决策都是错的。
func TestDirectoryForget(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute})
	d.Observe("h1", "i1")
	d.Observe("h2", "i1")
	d.Observe("h1", "i2")

	removed := d.Forget("i1")
	if removed != 2 {
		t.Errorf("应清除 2 条记录，实际 %d", removed)
	}

	if w := d.Weight("h1", "i1"); w != 0 {
		t.Errorf("被清除的实例不应再有亲和，实际 %v", w)
	}
	if w := d.Weight("h1", "i2"); w <= 0 {
		t.Errorf("其他实例的记录不应受影响，实际 %v", w)
	}
}

func TestDirectoryForgetUnknownInstance(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute})
	if removed := d.Forget("never-seen"); removed != 0 {
		t.Errorf("清除未知实例应返回 0，实际 %d", removed)
	}
}

// TestDirectoryPrune 验证过期记录被清理。
func TestDirectoryPrune(t *testing.T) {
	d := NewDirectory(Options{TTL: 50 * time.Millisecond})
	for i := 0; i < 10; i++ {
		d.Observe("h"+string(rune('a'+i)), "i1")
	}

	time.Sleep(80 * time.Millisecond)

	removed := d.Prune()
	if removed != 10 {
		t.Errorf("应清理 10 条，实际 %d", removed)
	}
	if st := d.Stats(); st.Prefixes != 0 {
		t.Errorf("清理后前缀数应为 0，实际 %d", st.Prefixes)
	}
}

// TestDirectoryMaxInstancesPerPrefix 验证单前缀的实例记录数受限。
//
// 目的：防止某个被极高频访问的前缀把目录撑大。保留最近出现过的实例
// 就足够——刚服务过的实例最可能仍有 KV 缓存。
func TestDirectoryMaxInstancesPerPrefix(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute, MaxInstancesPerPrefix: 3})

	for i := 0; i < 10; i++ {
		d.Observe("h", "i"+string(rune('0'+i)))
		time.Sleep(2 * time.Millisecond) // 保证时间顺序明确
	}

	st := d.Stats()
	if st.Records > 3 {
		t.Errorf("单前缀记录数应不超过 3，实际 %d", st.Records)
	}

	// 最新登记的应仍在。
	if w := d.Weight("h", "i9"); w <= 0 {
		t.Error("最新登记的实例应仍保留")
	}
	// 最旧的应已被淘汰。
	if w := d.Weight("h", "i0"); w != 0 {
		t.Error("最旧的实例记录应已被淘汰")
	}
}

// TestDirectoryStats 验证统计口径。
func TestDirectoryStats(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute})
	d.Observe("h1", "i1")
	d.Observe("h2", "i1")

	_, _ = d.Weight("h1", "i1"), 0 // 命中
	_, _ = d.Weight("h1", "i2"), 0 // 未命中

	st := d.Stats()
	if st.Prefixes != 2 {
		t.Errorf("前缀数应为 2，实际 %d", st.Prefixes)
	}
	if st.Instances != 1 {
		t.Errorf("实例数应为 1，实际 %d", st.Instances)
	}
	if st.Lookups != 2 {
		t.Errorf("查询数应为 2，实际 %d", st.Lookups)
	}
	if st.Hits != 1 {
		t.Errorf("命中数应为 1，实际 %d", st.Hits)
	}
	if st.HitRate < 0.49 || st.HitRate > 0.51 {
		t.Errorf("命中率应约为 0.5，实际 %v", st.HitRate)
	}
}

// TestDirectoryNilSafe 验证 nil 目录不会 panic。
func TestDirectoryNilSafe(t *testing.T) {
	var d *Directory
	d.Observe("h", "i")
	if w := d.Weight("h", "i"); w != 0 {
		t.Errorf("nil 目录应返回 0，实际 %v", w)
	}
	if d.Forget("i") != 0 {
		t.Error("nil 目录 Forget 应返回 0")
	}
	if d.Prune() != 0 {
		t.Error("nil 目录 Prune 应返回 0")
	}
	if st := d.Stats(); st.Prefixes != 0 {
		t.Error("nil 目录 Stats 应为零值")
	}
}

// TestDirectoryReobserveUpdatesTime 验证重复登记会刷新时间戳。
//
// 重要性：一个前缀被持续使用时，它的亲和不应因为首次登记时间久远而衰减掉。
// 每次成功推理都重新登记，等价于"持续确认这个缓存还在"。
func TestDirectoryReobserveUpdatesTime(t *testing.T) {
	d := NewDirectory(Options{TTL: 150 * time.Millisecond})
	d.Observe("h", "i")

	time.Sleep(80 * time.Millisecond)
	// 再次登记：说明该前缀刚被使用过。
	d.Observe("h", "i")

	w := d.Weight("h", "i")
	if w < 0.9 {
		t.Errorf("重新登记后权重应恢复到接近 1，实际 %v", w)
	}

	// 记录数不应因为重复登记而增加。
	if st := d.Stats(); st.Records != 1 {
		t.Errorf("重复登记不应增加记录数，实际 %d", st.Records)
	}
}

// TestDirectoryConcurrentAccess 验证并发读写不产生竞态（配合 -race 使用）。
func TestDirectoryConcurrentAccess(t *testing.T) {
	d := NewDirectory(Options{TTL: time.Minute})
	done := make(chan struct{})

	for w := 0; w < 8; w++ {
		go func(worker int) {
			defer func() { done <- struct{}{} }()
			for i := 0; i < 500; i++ {
				h := "h" + string(rune('a'+i%8))
				id := "i" + string(rune('0'+worker))
				d.Observe(h, id)
				_ = d.Weight(h, id)
				if i%100 == 0 {
					d.Prune()
				}
			}
		}(w)
	}
	for i := 0; i < 8; i++ {
		<-done
	}

	if st := d.Stats(); st.Records < 0 {
		t.Errorf("记录数不应为负，实际 %d", st.Records)
	}
}

// TestPrefixTokens 验证前缀长度估算。
func TestPrefixTokens(t *testing.T) {
	// 只有 user 消息：前缀 token 为 0。
	if n := PrefixTokens(msgs(t, user("问题"))); n != 0 {
		t.Errorf("无 system 时前缀 token 应为 0，实际 %d", n)
	}
	// 有 system：应大于 0。
	if n := PrefixTokens(msgs(t, sys(strings.Repeat("提示词。", 20)), user("问题"))); n <= 0 {
		t.Errorf("有 system 时前缀 token 应大于 0，实际 %d", n)
	}
}
