package cache

// L3 记录身份与隔离围栏的针对性测试。
//
// 背景（2026-10-29 的命中率排查）：判定链路一直用**规范身份**（canonical model
// question）做 embedding 的 singleflight 键、rerank 的记忆键、槽位与安全问句，
// 唯独**存储身份**用原文加答案字节。于是同一道题的不同改写被存成多条互不相干
// 的记录；并发到达时它们同时 MISS、同时写入，事后在 top-1 / top-2 的 margin 门
// 上互相竞争，把正确答案判成 low_margin（实测预热组 1251 条重复请求）。
//
// 这些测试锁住三件事：
//  1. 同一道题的改写共享一条记录，不同题（题号 / 主题 / 条数 / 主张范围）不共享；
//  2. MISS 之后写入的记录真的能被下一次请求取到（写入链路可用）；
//  3. 否定、数字、实体、租户、模型版本、生成参数任一变化都不得复用答案。

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

// recordIdentityInput 构造一个受控的 L3 输入。
func recordIdentityInput(tenant, model, revision, question string, params GenerationParams) SemanticInput {
	raw, _ := json.Marshal([]map[string]string{
		{"role": "system", "content": stage1TestPrompt},
		{"role": "user", "content": question},
	})
	return SemanticInput{
		TenantID: tenant, Model: model, ModelRevision: revision,
		NormalizedMessages: raw, Parameters: params,
	}
}

// storeRecord 走真实的 profile 写入路径（与生产一致），把一条答案写进假向量库
// 与本地索引，并返回落库后的记录。
func storeRecord(t *testing.T, o *Orchestrator, in SemanticInput, answer string) semanticEntry {
	t.Helper()
	o.semantic.profile(context.Background(), semanticTask{in: in, value: []byte(answer), contentType: "application/json"})
	store, ok := o.semantic.store.(*stage1FakeStore)
	if !ok {
		t.Fatal("expected the stage1 fake store")
	}
	entries, err := store.Load(context.Background(), o.semantic.opts.Stage1.IndexMaxEntries)
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) == 0 {
		t.Fatal("the profile write did not store anything")
	}
	o.semantic.index.load(entries)
	return entries[len(entries)-1]
}

func recordIdentityCache(t *testing.T, tweak ...func(*SemanticOptions)) (*Orchestrator, *stage1CountingService) {
	t.Helper()
	svc := newStage1CountingService(t)
	t.Cleanup(svc.Close)
	o := newStage1TestCache(t, svc, newStage1FakeStore(), tweak...)
	return o, svc
}

// ---------------------------------------------------------------------------
// 1. 记录身份
// ---------------------------------------------------------------------------

// TestSemanticRecordIdentityCollapsesRewritesOfOneQuestion 是本轮修复的核心断言：
// 同一道题的三种改写必须是**同一条记录**，否则并发写会造出互相竞争的重复记录。
func TestSemanticRecordIdentityCollapsesRewritesOfOneQuestion(t *testing.T) {
	o, _ := recordIdentityCache(t)
	base := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：请简要说明「车险的报案时限」的三个要点。", GenerationParams{})
	light := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：请简要说明「车险的报案时限」的三个要点。谢谢。", GenerationParams{})
	medium := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：「车险的报案时限」的三个要点是什么？", GenerationParams{})
	heavy := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：关于「车险的报案时限」，如果只保留最核心的三条结论，你会怎么概括？", GenerationParams{})

	ids := map[string]string{}
	for name, in := range map[string]SemanticInput{"base": base, "light": light, "medium": medium, "heavy": heavy} {
		e := semanticEntryFrom(in, o.semantic.opts.KnowledgeRevision, o.semantic.opts.ContextWindowTokens)
		ids[name] = semanticID(e)
	}
	for _, name := range []string{"light", "medium", "heavy"} {
		if ids[name] != ids["base"] {
			t.Fatalf("%s must share the record identity of the base question: %s != %s", name, ids[name], ids["base"])
		}
	}
}

// TestSemanticRecordIdentityKeepsDifferentQuestionsApart 锁住「合并」不能越界：
// 题号、主题、条数、主张范围任一不同都必须是不同的记录。
func TestSemanticRecordIdentityKeepsDifferentQuestionsApart(t *testing.T) {
	o, _ := recordIdentityCache(t)
	cases := []struct {
		name  string
		other string
	}{
		{"different ordinal", "第 11 题：请简要说明「车险的报案时限」的三个要点。"},
		{"different topic", "第 10 题：请简要说明「停车位的租赁方式」的三个要点。"},
		{"different count", "第 10 题：请简要说明「车险的报案时限」的五个要点。"},
		{"maximum scope", "第 10 题：「车险的报案时限」有哪些要点？请控制在三条以内并逐条说明。"},
	}
	base := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：请简要说明「车险的报案时限」的三个要点。", GenerationParams{})
	baseID := semanticID(semanticEntryFrom(base, o.semantic.opts.KnowledgeRevision, o.semantic.opts.ContextWindowTokens))
	for _, tc := range cases {
		other := recordIdentityInput("tenant-a", "demo", "r1", tc.other, GenerationParams{})
		got := semanticID(semanticEntryFrom(other, o.semantic.opts.KnowledgeRevision, o.semantic.opts.ContextWindowTokens))
		if got == baseID {
			t.Fatalf("%s must not share the record identity", tc.name)
		}
	}
}

// TestSemanticConcurrentVariantsCollapseToOneRecord 模拟并发放写：同一道题的三个
// 改写同时 MISS 并写入后，向量库里只应留下一条记录。
func TestSemanticConcurrentVariantsCollapseToOneRecord(t *testing.T) {
	o, _ := recordIdentityCache(t)
	answers := []string{"answer-a", "answer-b", "answer-c"}
	for i, answer := range answers {
		question := []string{
			"第 10 题：请简要说明「车险的报案时限」的三个要点。",
			"第 10 题：请简要说明「车险的报案时限」的三个要点。谢谢。",
			"第 10 题：「车险的报案时限」的三个要点是什么？",
		}[i]
		in := recordIdentityInput("tenant-a", "demo", "r1", question, GenerationParams{})
		storeRecord(t, o, in, answer)
	}
	store := o.semantic.store.(*stage1FakeStore)
	store.mu.Lock()
	count := len(store.items)
	store.mu.Unlock()
	if count != 1 {
		t.Fatalf("the same question must collapse into one record, got %d", count)
	}
}

// ---------------------------------------------------------------------------
// 2. 写入链路：MISS 之后真的能命中
// ---------------------------------------------------------------------------

// TestSemanticMissWriteThenSameRequestHits 覆盖「MISS 成功后是否真正写入可检索
// 记录，以及下一次重复请求能否复用」。
func TestSemanticMissWriteThenSameRequestHits(t *testing.T) {
	o, _ := recordIdentityCache(t)
	in := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：请简要说明「车险的报案时限」的三个要点。", GenerationParams{})

	first := o.semantic.lookup(context.Background(), in)
	if first.Hit {
		t.Fatal("an empty cache must not hit")
	}
	storeRecord(t, o, in, "the answer")

	second := o.semantic.lookup(context.Background(), in)
	if !second.Hit {
		t.Fatalf("the request must hit after the write: %+v", second)
	}
	if string(second.Entry.Value) != "the answer" {
		t.Fatalf("the replayed answer must be the stored one: %q", second.Entry.Value)
	}
}

// TestSemanticRewriteReusesStoredAnswer 覆盖「语义改写、且答案确实可复用的重复」。
func TestSemanticRewriteReusesStoredAnswer(t *testing.T) {
	o, _ := recordIdentityCache(t)
	anchor := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：请简要说明「车险的报案时限」的三个要点。", GenerationParams{})
	rewrite := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：关于「车险的报案时限」，如果只保留最核心的三条结论，你会怎么概括？", GenerationParams{})

	storeRecord(t, o, anchor, "the answer")
	result := o.semantic.lookup(context.Background(), rewrite)
	if !result.Hit {
		t.Fatalf("a rewrite of the same question must reuse the answer: %+v", result)
	}
	if string(result.Entry.Value) != "the answer" {
		t.Fatalf("the replayed answer must be the stored one: %q", result.Entry.Value)
	}
}

// ---------------------------------------------------------------------------
// 3. 不得复用的变化
// ---------------------------------------------------------------------------

// TestSemanticNumberChangeIsNotReused 数字变化必须回源。
func TestSemanticNumberChangeIsNotReused(t *testing.T) {
	o, _ := recordIdentityCache(t)
	stored := recordIdentityInput("tenant-a", "demo", "r1", "退款金额上限是 100 元吗？", GenerationParams{})
	other := recordIdentityInput("tenant-a", "demo", "r1", "退款金额上限是 200 元吗？", GenerationParams{})
	storeRecord(t, o, stored, "100")
	result := o.semantic.lookup(context.Background(), other)
	if result.Hit {
		t.Fatalf("a changed amount must not reuse the cached answer: %+v", result)
	}
}

// TestSemanticEntityChangeIsNotReused 实体变化必须回源。
func TestSemanticEntityChangeIsNotReused(t *testing.T) {
	o, _ := recordIdentityCache(t)
	stored := recordIdentityInput("tenant-a", "demo", "r1", "集合名是 Qdrant 吗？", GenerationParams{})
	other := recordIdentityInput("tenant-a", "demo", "r1", "集合名是 Redis 吗？", GenerationParams{})
	storeRecord(t, o, stored, "qdrant")
	result := o.semantic.lookup(context.Background(), other)
	if result.Hit {
		t.Fatalf("a changed entity must not reuse the cached answer: %+v", result)
	}
}

// TestSemanticNegationChangeIsNotReused 否定变化必须回源。
func TestSemanticNegationChangeIsNotReused(t *testing.T) {
	o, _ := recordIdentityCache(t)
	stored := recordIdentityInput("tenant-a", "demo", "r1", "半开阶段会限制试探请求的数量吗？", GenerationParams{})
	other := recordIdentityInput("tenant-a", "demo", "r1", "半开阶段不会限制试探请求的数量吗？", GenerationParams{})
	storeRecord(t, o, stored, "yes")
	result := o.semantic.lookup(context.Background(), other)
	if result.Hit {
		t.Fatalf("a flipped negation must not reuse the cached answer: %+v", result)
	}
}

// ---------------------------------------------------------------------------
// 4. 隔离围栏
// ---------------------------------------------------------------------------

// TestSemanticTenantIsolationHolds 跨租户不得复用。
func TestSemanticTenantIsolationHolds(t *testing.T) {
	o, _ := recordIdentityCache(t)
	question := "第 10 题：请简要说明「车险的报案时限」的三个要点。"
	storeRecord(t, o, recordIdentityInput("tenant-a", "demo", "r1", question, GenerationParams{}), "tenant a answer")
	result := o.semantic.lookup(context.Background(), recordIdentityInput("tenant-b", "demo", "r1", question, GenerationParams{}))
	if result.Hit {
		t.Fatalf("another tenant must not reuse the answer: %+v", result)
	}
}

// TestSemanticRevisionIsolationHolds 不同模型版本不得复用。
func TestSemanticRevisionIsolationHolds(t *testing.T) {
	o, _ := recordIdentityCache(t)
	question := "第 10 题：请简要说明「车险的报案时限」的三个要点。"
	storeRecord(t, o, recordIdentityInput("tenant-a", "demo", "r1", question, GenerationParams{}), "revision one answer")
	result := o.semantic.lookup(context.Background(), recordIdentityInput("tenant-a", "demo", "r2", question, GenerationParams{}))
	if result.Hit {
		t.Fatalf("another model revision must not reuse the answer: %+v", result)
	}
}

// TestSemanticParameterIsolationHolds 不同生成参数不得复用。
func TestSemanticParameterIsolationHolds(t *testing.T) {
	o, _ := recordIdentityCache(t)
	question := "第 10 题：请简要说明「车险的报案时限」的三个要点。"
	cold := 0.0
	hot := 0.7
	storeRecord(t, o, recordIdentityInput("tenant-a", "demo", "r1", question, GenerationParams{Temperature: &cold}), "cold answer")
	result := o.semantic.lookup(context.Background(), recordIdentityInput("tenant-a", "demo", "r1", question, GenerationParams{Temperature: &hot}))
	if result.Hit {
		t.Fatalf("another generation parameter set must not reuse the answer: %+v", result)
	}
}

// TestSemanticMaximumScopeIsNotReplayedForPlainQuestion 「控制在三条以内」是更窄的
// 主张，不能拿来回放给「要三个要点」的请求。
func TestSemanticMaximumScopeIsNotReplayedForPlainQuestion(t *testing.T) {
	o, _ := recordIdentityCache(t)
	maximum := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：「车险的报案时限」有哪些要点？请控制在三条以内并逐条说明。", GenerationParams{})
	plain := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：请简要说明「车险的报案时限」的三个要点。", GenerationParams{})
	storeRecord(t, o, maximum, "at most three")
	result := o.semantic.lookup(context.Background(), plain)
	if result.Hit {
		t.Fatalf("a narrower claim must not be replayed for a plain question: %+v", result)
	}
}

// ---------------------------------------------------------------------------
// 5. 预算与超时旁路
// ---------------------------------------------------------------------------

// TestSemanticTimeoutBypassesToOrigin 依赖超时时必须**回源**而不是报错，也不得
// 把这次失败记成命中或写进缓存。
func TestSemanticTimeoutBypassesToOrigin(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		time.Sleep(300 * time.Millisecond)
		_, _ = w.Write([]byte(`{"data":[{"embedding":[1,0,0]}]}`))
	}))
	defer server.Close()
	svc := &stage1CountingService{Server: server}
	o := newStage1TestCache(t, svc, newStage1FakeStore(), func(opts *SemanticOptions) {
		opts.QueryBudget = 20 * time.Millisecond
		opts.Embedding.Timeout = 20 * time.Millisecond
		opts.Tuning.MaxConcurrentQueries = 1
	})
	in := recordIdentityInput("tenant-a", "demo", "r1", "第 10 题：请简要说明「车险的报案时限」的三个要点。", GenerationParams{})
	result := o.semantic.lookup(context.Background(), in)
	if result.Hit {
		t.Fatalf("a timed out lookup must not report a hit: %+v", result)
	}
	if result.Failed && result.Reason == "" {
		t.Fatalf("a failed lookup must name its reason: %+v", result)
	}
	if o.semantic.hits.Load() != 0 {
		t.Fatalf("a timed out lookup must not count as a hit: %d", o.semantic.hits.Load())
	}
}
