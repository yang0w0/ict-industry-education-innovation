package cache

import (
	"context"
	"encoding/json"
	"math"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"
)

func TestSemanticCacheEnforceHonorsFenceAndSlots(t *testing.T) {
	service := semanticTestService(t)
	defer service.Close()
	o := newSemanticTestOrchestrator(t, service.URL, "enforce")
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go o.RunSemantic(ctx)

	in := semanticTestInput("tenant-a", "How much is the 2025 plan?")
	o.StoreSemantic(in, []byte(`{"answer":"100"}`), "application/json")
	waitForSemanticStore(t, o)

	got := o.LookupSemantic(context.Background(), in)
	if !got.Hit || got.Entry == nil || string(got.Entry.Value) != `{"answer":"100"}` {
		t.Fatalf("相同语义与围栏应命中 L3: %+v", got)
	}
	if got.Layer != "L3" {
		t.Fatalf("L3 命中层应标为 L3，实际 %q", got.Layer)
	}
	if otherTenant := o.LookupSemantic(context.Background(), semanticTestInput("tenant-b", "How much is the 2025 plan?")); otherTenant.Hit {
		t.Fatal("不同租户绝不能命中 L3 条目")
	}
	if changedSlot := o.LookupSemantic(context.Background(), semanticTestInput("tenant-a", "How much is the 2026 plan?")); changedSlot.Hit {
		t.Fatal("日期关键槽位不同必须回源，不能语义命中")
	}
	if missingSlot := o.LookupSemantic(context.Background(), semanticTestInput("tenant-a", "How much is the plan?")); missingSlot.Hit {
		t.Fatal("缺失关键日期不能被视为与带日期请求兼容")
	}
	withDifferentExtra := semanticTestInput("tenant-a", "How much is the 2025 plan?")
	withDifferentExtra.Extra = map[string]string{"max_ctx": "4096"}
	if got := o.LookupSemantic(context.Background(), withDifferentExtra); got.Hit {
		t.Fatal("L3 必须继承 L1/L2 的额外命名空间围栏")
	}
}

func TestSemanticCacheShadowNeverReturnsEntry(t *testing.T) {
	service := semanticTestService(t)
	defer service.Close()
	o := newSemanticTestOrchestrator(t, service.URL, "shadow")
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go o.RunSemantic(ctx)
	in := semanticTestInput("tenant-a", "Explain route cache")
	o.StoreSemantic(in, []byte(`{"answer":"cached"}`), "application/json")
	waitForSemanticStore(t, o)
	got := o.LookupSemantic(context.Background(), in)
	if got.Hit || !got.Shadow {
		t.Fatalf("shadow 只可记录候选、不得回放答案: %+v", got)
	}
	if o.Stats().Semantic.ShadowCandidates != 1 {
		t.Fatalf("应记录一次 shadow 候选，实际 %+v", o.Stats().Semantic)
	}
}

func TestSemanticCacheFailureOpen(t *testing.T) {
	opts := DefaultOptions()
	opts.Semantic = &SemanticOptions{
		Enabled: true, Mode: "enforce", KnowledgeRevision: "kb-r1", ContextWindowTokens: 128, ChunkTokens: 64, DenseCandidates: 2, SparseCandidates: 2, FusedCandidates: 2, RerankCandidates: 1,
		QueryBudget: 20 * time.Millisecond, ProfileQueueCapacity: 2, MaxEntries: 2, TTL: time.Hour,
		Score:       SemanticScoreOptions{Question: .35, Evidence: .35, Session: .15, Slots: .15, Threshold: .9, Margin: .05},
		Embedding:   SemanticServiceOptions{Endpoint: "http://127.0.0.1:1", Model: "test", Timeout: 10 * time.Millisecond},
		Reranker:    SemanticServiceOptions{Endpoint: "http://127.0.0.1:1", Model: "test", Timeout: 10 * time.Millisecond},
		VectorStore: SemanticVectorStoreOptions{Driver: "qdrant", Address: "http://127.0.0.1:1", Collection: "l3"},
	}
	o, err := New(opts)
	if err != nil {
		t.Fatal(err)
	}
	got := o.LookupSemantic(context.Background(), semanticTestInput("tenant-a", "will fail open"))
	if got.Hit || !got.Failed {
		t.Fatalf("Embedding 依赖异常应 failure-open: %+v", got)
	}
}

func TestRerankSendsCohereAndTEICompatibleDocumentLists(t *testing.T) {
	var got struct {
		Documents []string `json:"documents"`
		Texts     []string `json:"texts"`
	}
	service := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if err := json.NewDecoder(r.Body).Decode(&got); err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		_, _ = w.Write([]byte(`{"results":[{"index":0,"relevance_score":0.99}]}`))
	}))
	defer service.Close()

	candidates := []semanticCandidate{{entry: semanticEntry{Question: "What is semantic caching?", Evidence: "It reuses verified answers."}, score: .84}}
	err := rerank(context.Background(), SemanticServiceOptions{Endpoint: service.URL, Model: "test-reranker", Timeout: time.Second}, "Explain semantic caching", candidates)
	if err != nil {
		t.Fatalf("rerank: %v", err)
	}
	if len(got.Documents) != 1 || len(got.Texts) != 1 || got.Documents[0] != got.Texts[0] {
		t.Fatalf("rerank request must carry equivalent documents and texts: %+v", got)
	}
	if candidates[0].score != .84 || candidates[0].rerank != .99 {
		t.Fatalf("重排只能排序，不能覆盖四项证据总分: %+v", candidates[0])
	}
}

func TestRerankOrdersCandidatesWithoutChangingTrustScore(t *testing.T) {
	service := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`[{"index":0,"score":0.1},{"index":1,"score":0.9}]`))
	}))
	defer service.Close()
	candidates := []semanticCandidate{
		{entry: semanticEntry{Question: "first"}, score: .91},
		{entry: semanticEntry{Question: "second"}, score: .83},
	}
	if err := rerank(context.Background(), SemanticServiceOptions{Endpoint: service.URL, Timeout: time.Second}, "query", candidates); err != nil {
		t.Fatal(err)
	}
	if candidates[0].entry.Question != "second" || candidates[0].score != .83 || candidates[1].score != .91 {
		t.Fatalf("重排应只改变候选顺序，不能篡改信任总分: %+v", candidates)
	}
}

func TestSemanticSlotsRejectDifferentCacheLayersAndNegatedIntent(t *testing.T) {
	if !slotConflict(extractSlots("What is the L1 cache TTL?"), extractSlots("What is the Layer 2 cache TTL?")) {
		t.Fatal("不同缓存层是答案语义的一部分，必须拒绝 L3 回放")
	}
	if !slotConflict(extractSlots("Should affinity ignore busy instances?"), extractSlots("Why is affinity load-gated?")) {
		t.Fatal("否定/绕过负载保护的意图必须拒绝 L3 回放")
	}
	if !slotConflict(extractSlots("What changed in version 2?"), extractSlots("What changed?")) {
		t.Fatal("显式版本与无版本请求必须拒绝 L3 回放")
	}
}

func TestSemanticAnchorsKeepParaphrasesButRejectDifferentSubjects(t *testing.T) {
	if !semanticAnchorCompatible("失败的请求最多重试 2 次，对吗？", "重试次数上限是 2 次吗？") {
		t.Fatal("同一重试意图的改写必须保留为候选")
	}
	if !semanticAnchorCompatible("这个字段在 v3 中被改名了，对吗？", "从 v3 开始字段名就不一样了吗？") {
		t.Fatal("同一字段改名意图的中文改写必须保留为候选")
	}
	if semanticAnchorCompatible("失败的请求最多重试 3 次，对吗？", "熔断器连续失败 3 次后就会打开，对吗？") {
		t.Fatal("不同业务对象不能只因向量和数字相近就共享语义答案")
	}
	if semanticAnchorCompatible("开通企业账号要缴 200 元押金，对吗？", "退款金额上限是 100 元，对吗？") {
		t.Fatal("不同金额业务对象必须拒绝回放")
	}
	if semanticAnchorOverlap("缓存穿透和缓存雪崩有什么区别？", "L2 缓存的 TTL 是多少？") >= 2 {
		t.Fatal("泛化缓存主题不能以一个词面重合通过主题身份围栏")
	}
}

func TestSemanticSlotsUseTypedValuesForECHO32HardNegatives(t *testing.T) {
	cases := []struct {
		name, seed, negative string
	}{
		{"amount", "退款最多能退 100 元吗？", "退款金额上限是 100 美元，对吗？"},
		{"amount-context", "企业账号押金是 200 元吗？", "SLA 违约每天赔 200 元吗？"},
		{"date", "v1 的停用时间是 2026 年 3 月 31 日吗？", "v1 接口在 2026 年 6 月 30 日下线，对吗？"},
		{"unit", "一次请求的 token 上限是 1000 吗？", "单次请求最多 1000 个字符，对吗？"},
		{"endpoint", "缓存状态接口是 /debug/cache 吗？", "缓存管理接口是 /debug/l3，对吗？"},
		{"model", "该节点的 GPU 是 A100 吗？", "这个实例用的是 H100 显卡，对吗？"},
		{"tier", "该客户的售后等级是金牌吗？", "这个租户享受银牌支持，对吗？"},
		{"entity", "该模块的归属团队是调度组吗？", "这个模块由缓存组负责，对吗？"},
		{"product", "产品名是 RouteCache Gateway 吗？", "产品名是 SmartRoute Gateway，对吗？"},
		{"duration-unit", "L2 缓存容量上限是 512 兆字节，对吗？", "L2 缓存容量上限是 512 吉字节，对吗？"},
		{"named-model", "重排用的是 bge-reranker-base，对吗？", "重排用的是 bge-reranker-large，对吗？"},
		{"named-entity", "这个网关的上游是 vllm-server，对吗？", "这个网关的上游是 mock-backend，对吗？"},
		{"rate-window", "网关吞吐上限是 200 请求每秒，对吗？", "网关吞吐上限是 200 请求每分钟，对吗？"},
		{"billing-denominator", "计费单价是 0.5 元每百万 token，对吗？", "计费单价是 0.5 元每千 token，对吗？"},
		{"bare-version", "这个缺陷在 2.1.4 修复了吗？", "这个缺陷在 2.1.5 修复了吗？"},
		{"field", "这个字段在 v3 中被改名了吗？", "这个接口在 v3 中被改名了吗？"},
		{"header", "响应头 X-Cache-Layer 会返回缓存层吗？", "响应头 X-Cache-Status 会返回缓存层吗？"},
		{"cache-order", "缓存读取顺序是先 L1 再 L2 吗？", "缓存读取顺序是先 L2 再 L3 吗？"},
		{"storage-model", "这个实例使用 NVMe 存储吗？", "这个实例使用 SATA 存储吗？"},
		{"priority", "该请求优先级是 P0 吗？", "该请求优先级是 P1 吗？"},
		{"vendor", "向量数据存储在 Qdrant 吗？", "向量数据存储在 Redis 吗？"},
		{"namespace", "Prometheus 指标前缀是 routecache_ 吗？", "Prometheus 指标前缀是 maas_ 吗？"},
		{"env-prefix", "环境变量前缀是 MAAS_GATEWAY_ 吗？", "环境变量前缀是 GATEWAY_ 吗？"},
		{"method", "模型管理接口用 POST 方法，对吗？", "模型管理接口用 PUT 方法，对吗？"},
		{"miss-is-not-polarity", "未命中的请求会被写进知识库，对吗？", "未命中的请求不会被写进知识库，对吗？"},
		{"reply-scope", "shadow 模式不会改变返回给用户的结果吗？", "shadow 模式不会改变后端的队列深度吗？"},
		{"reply-action", "shadow 模式会改变返回给用户的结果吗？", "shadow 模式会直接回放给用户吗？"},
		{"quantifier", "重试只对幂等请求生效，对吗？", "重试不只对幂等请求生效，对吗？"},
		{"dashboard-name", "Grafana 看板名是 routecache-dashboard，对吗？", "Grafana 看板名是 routecache-detail，对吗？"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if !slotConflict(extractSlots(tc.seed), extractSlots(tc.negative)) {
				t.Fatalf("ECHO-32 hard negative must be rejected: seed=%#v negative=%#v", extractSlots(tc.seed), extractSlots(tc.negative))
			}
		})
	}
	if got := extractSlots("检查网关是否健康用 /healthz 吗？")["negation"]; got != "false" {
		t.Fatalf("question word 是否 must not become a negation: %q", got)
	}
	if got := extractSlots("影子模式只记录、不影响真实响应吗？")["negation"]; got != "true" {
		t.Fatalf("不影响必须表达否定断言: %q", got)
	}
	if got := extractSlots("在 shadow 下用户拿到的还是原来的答案吧？")["negation"]; got != "true" {
		t.Fatalf("还是原来的答案必须表达不改变的否定断言: %q", got)
	}
}

func TestMatchingSpecificSlotsContributesOnlyTypedEvidence(t *testing.T) {
	if !matchingSpecificSlots(extractSlots("v3 的字段名变了吗？"), extractSlots("字段在 v3 被重命名了吗？")) {
		t.Fatal("一致的版本/字段槽位必须成为正向证据")
	}
	if matchingSpecificSlots(extractSlots("失败后重试 3 次吗？"), extractSlots("熔断器失败 3 次打开吗？")) {
		t.Fatal("裸数量不能作为跨主题语义回放的正向证据")
	}
}

func TestSemanticPromptScopeAndSignalSeparation(t *testing.T) {
	makeInput := func(prompt string) SemanticInput {
		raw, _ := json.Marshal([]map[string]string{
			{"role": "system", "content": prompt},
			{"role": "user", "content": "Explain the RouteCache plan."},
		})
		return SemanticInput{TenantID: "tenant-a", Model: "demo", ModelRevision: "r1", NormalizedMessages: raw}
	}
	a := semanticEntryFrom(makeInput("Use approved knowledge base."), "kb-r1", 128)
	b := semanticEntryFrom(makeInput("Answer only in JSON."), "kb-r1", 128)
	if sameSemanticFence(a, b) {
		t.Fatal("different system/developer prompts must not share L3 entries")
	}
	if a.Evidence != "" || a.Session != "" || a.Question == "" {
		t.Fatalf("system prompt must be scope only, not evidence/session: %+v", a)
	}
}

func TestSemanticHTTPClientIsReusedPerEndpointAndTimeout(t *testing.T) {
	service := SemanticServiceOptions{Endpoint: "http://semantic-client-test", Timeout: time.Second}
	first := semanticHTTPClient(service)
	if second := semanticHTTPClient(service); second != first {
		t.Fatal("the same L3 dependency must reuse its keep-alive HTTP client")
	}
	service.Timeout = 2 * time.Second
	if changed := semanticHTTPClient(service); changed == first {
		t.Fatal("a different timeout must not inherit another dependency budget")
	}
}

func TestSemanticDecisionFastPathRequiresScoreMarginAndCompatibleSlots(t *testing.T) {
	q := semanticEntry{Slots: extractSlots("What is the L2 TTL?")}
	opts := SemanticOptions{Score: SemanticScoreOptions{Threshold: .8, Margin: .05}}
	best, margin, ok := semanticDecision(q, []semanticCandidate{{entry: semanticEntry{Slots: extractSlots("What is the Layer 2 TTL?")}, score: .9}, {entry: semanticEntry{Slots: extractSlots("What is the Layer 2 TTL?")}, score: .7}}, opts)
	if !ok || best.score != .9 || math.Abs(margin-.2) > 1e-9 {
		t.Fatalf("满足四项证据与间隔的候选应走快速安全路径: best=%+v margin=%v ok=%v", best, margin, ok)
	}
	_, _, ok = semanticDecision(q, []semanticCandidate{{entry: semanticEntry{Slots: extractSlots("What is the L1 TTL?")}, score: .99}}, opts)
	if ok {
		t.Fatal("关键槽位冲突时不得走快速路径")
	}
}

func TestSemanticEnforceSkipsRerankForBelowThresholdCandidate(t *testing.T) {
	service := semanticTestService(t)
	defer service.Close()
	o := newSemanticTestOrchestrator(t, service.URL, "enforce")
	o.semantic.opts.Score.Threshold = .999999
	o.semantic.opts.Score.Margin = 0
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go o.RunSemantic(ctx)

	in := semanticTestInput("tenant-a", "Explain RouteCache Gateway.")
	o.StoreSemantic(in, []byte(`{"answer":"cached"}`), "application/json")
	waitForSemanticStore(t, o)
	got := o.LookupSemantic(context.Background(), semanticTestInput("tenant-a", "What is RouteCache Gateway?"))
	if got.Hit {
		t.Fatalf("below-threshold candidate must not be replayed: %+v", got)
	}
	if got.Failed || got.TimedOut {
		t.Fatalf("weak candidate should short-circuit without a dependency failure: %+v", got)
	}
}

func TestRerankAcceptsTEIBareArrayResponse(t *testing.T) {
	service := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`[{"index":0,"score":0.99}]`))
	}))
	defer service.Close()

	candidates := []semanticCandidate{{entry: semanticEntry{Question: "What is semantic caching?", Evidence: "It reuses verified answers."}}}
	if err := rerank(context.Background(), SemanticServiceOptions{Endpoint: service.URL, Model: "test-reranker", Timeout: time.Second}, "Explain semantic caching", candidates); err != nil {
		t.Fatalf("rerank must accept TEI response: %v", err)
	}
}

func TestSemanticCacheRejectsUnsafeDirectOptions(t *testing.T) {
	opts := DefaultOptions()
	opts.Semantic = &SemanticOptions{
		Enabled: true, Mode: "enforce", KnowledgeRevision: "kb-r1", ContextWindowTokens: 128, ChunkTokens: 64, DenseCandidates: 2, SparseCandidates: 2, FusedCandidates: 2, RerankCandidates: 1,
		QueryBudget: time.Second, ProfileQueueCapacity: 2, MaxEntries: 2, TTL: time.Hour,
		Score:       SemanticScoreOptions{Question: .35, Evidence: .35, Session: .15, Slots: .15, Threshold: .9, Margin: .05},
		Embedding:   SemanticServiceOptions{Endpoint: "http://127.0.0.1:8100/embed", Model: "test", Timeout: time.Second},
		Reranker:    SemanticServiceOptions{Endpoint: "http://127.0.0.1:8101/rerank", Model: "test", Timeout: time.Second},
		VectorStore: SemanticVectorStoreOptions{Driver: "memory"},
	}
	if _, err := New(opts); err == nil {
		t.Fatal("M8 直接构造 enforce + memory 必须失败，不能只依赖 M0 校验")
	}
	opts.Semantic.Mode = "shadow"
	opts.Semantic.Score.Question = .5
	if _, err := New(opts); err == nil {
		t.Fatal("M8 直接构造时非法评分权重必须失败")
	}
}

func TestSemanticProfileEntriesUseConfiguredChunks(t *testing.T) {
	base := semanticEntry{Question: "question", Evidence: "abcdefghijklmnop"}
	entries := semanticProfileEntries(base, 2, 1) // 8 runes per chunk, 4 runes overlap.
	if len(entries) != 3 {
		t.Fatalf("分块数错误：want 3, got %d", len(entries))
	}
	if entries[0].Evidence != "abcdefgh" || entries[1].Evidence != "efghijkl" || entries[2].Evidence != "ijklmnop" {
		t.Fatalf("分块或重叠没有按配置生效: %#v", entries)
	}
}

// TestSemanticCacheABComparison is a deterministic small-scale A/B probe. It
// uses two byte-distinct paraphrases: L1/L2 must call origin twice, whereas an
// enabled enforce L3 may replay the first answer for the second request.
func TestSemanticCacheABComparison(t *testing.T) {
	service := semanticTestService(t)
	defer service.Close()
	first := semanticTestInput("tenant-a", "What is the route cache plan?")
	paraphrase := semanticTestInput("tenant-a", "Explain the plan for route cache.")

	baselineCalls, baselineElapsed := runSemanticABCase(t, nil, first, paraphrase)
	l3 := newSemanticTestOrchestrator(t, service.URL, "enforce")
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go l3.RunSemantic(ctx)
	l3Calls, l3Elapsed := runSemanticABCase(t, l3, first, paraphrase)

	if baselineCalls != 2 {
		t.Fatalf("L1/L2 基线的不同字节请求应两次回源，实际 %d", baselineCalls)
	}
	if l3Calls != 1 {
		t.Fatalf("L3 enforce 应让语义复述少一次回源，实际 %d", l3Calls)
	}
	t.Logf("A/B（两条语义复述请求）：L1/L2 回源=%d，用时=%s；L3 enforce 回源=%d，用时=%s", baselineCalls, baselineElapsed.Round(time.Millisecond), l3Calls, l3Elapsed.Round(time.Millisecond))
}

func TestSemanticCacheRecordsActualLookupLatency(t *testing.T) {
	service := semanticTestService(t)
	defer service.Close()
	o := newSemanticTestOrchestrator(t, service.URL, "shadow")
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go o.RunSemantic(ctx)
	in := semanticTestInput("tenant-a", "Explain route cache latency")
	o.StoreSemantic(in, []byte(`{"answer":"cached"}`), "application/json")
	waitForSemanticStore(t, o)

	start := time.Now()
	_ = o.LookupSemantic(context.Background(), in)
	if elapsed := time.Since(start); elapsed < 20*time.Millisecond {
		t.Fatalf("测试服务应注入可观测延迟，实际 %s", elapsed)
	}
	if got := o.Stats().Semantic.QueryP95MS; got < 20 {
		t.Fatalf("L3 QueryP95MS 必须记录完整查询耗时，实际 %dms", got)
	}
}

func TestSemanticProbeVerifiesAllEnforceDependencies(t *testing.T) {
	service := semanticTestService(t)
	defer service.Close()
	o := newSemanticTestOrchestrator(t, service.URL, "enforce")
	if err := o.ProbeSemantic(context.Background()); err != nil {
		t.Fatalf("完整的 L3 测试依赖应通过就绪检查: %v", err)
	}
}

func TestSemanticProbeRejectsQdrantDimensionMismatch(t *testing.T) {
	service := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodGet && r.URL.Path == "/collections/l3" {
			_, _ = w.Write([]byte(`{"result":{"config":{"params":{"vectors":{"size":2}}}}}`))
			return
		}
		http.NotFound(w, r)
	}))
	defer service.Close()
	store := newQdrantSemanticStore(SemanticVectorStoreOptions{Address: service.URL, Collection: "l3"}, time.Second)
	if err := store.Probe(context.Background(), []float64{1, 0, 0}); err == nil {
		t.Fatal("Qdrant 向量维度与 Embedding 不一致必须拒绝启动")
	}
}

func TestResetClearsSemanticProfilesAndStats(t *testing.T) {
	service := semanticTestService(t)
	defer service.Close()
	o := newSemanticTestOrchestrator(t, service.URL, "enforce")
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go o.RunSemantic(ctx)
	in := semanticTestInput("tenant-a", "Explain reset behavior")
	o.StoreSemantic(in, []byte(`{"answer":"cached"}`), "application/json")
	waitForSemanticStore(t, o)
	if got := o.LookupSemantic(context.Background(), in); !got.Hit {
		t.Fatalf("重置前应命中 L3: %+v", got)
	}
	o.Reset()
	if stats := o.Stats().Semantic; stats.Lookups != 0 || stats.Hits != 0 || stats.Stores != 0 || stats.QueryP95MS != 0 {
		t.Fatalf("重置必须清空 L3 统计: %+v", stats)
	}
	if got := o.LookupSemantic(context.Background(), in); got.Hit {
		t.Fatalf("重置后不得保留 L3 profile: %+v", got)
	}
}

func runSemanticABCase(t *testing.T, semantic *Orchestrator, first, paraphrase SemanticInput) (int, time.Duration) {
	t.Helper()
	start := time.Now()
	calls := 0
	answer := []byte(`{"answer":"RouteCache is a gateway cache."}`)
	for _, in := range []SemanticInput{first, paraphrase} {
		if semantic != nil {
			if hit := semantic.LookupSemantic(context.Background(), in); hit.Hit {
				continue
			}
		}
		calls++
		time.Sleep(25 * time.Millisecond) // deterministic stand-in for one origin inference.
		if semantic != nil {
			semantic.StoreSemantic(in, answer, "application/json")
			if calls == 1 {
				waitForSemanticStore(t, semantic)
			}
		}
	}
	return calls, time.Since(start)
}

func newSemanticTestOrchestrator(t *testing.T, baseURL, mode string) *Orchestrator {
	t.Helper()
	opts := DefaultOptions()
	opts.Semantic = &SemanticOptions{
		Enabled: true, Mode: mode, KnowledgeRevision: "kb-r1", ContextWindowTokens: 128, ChunkTokens: 64, DenseCandidates: 4, SparseCandidates: 4, FusedCandidates: 4, RerankCandidates: 3,
		QueryBudget: time.Second, ProfileQueueCapacity: 4, MaxEntries: 4, TTL: time.Hour, ShadowSampleRatio: 1,
		Score:       SemanticScoreOptions{Question: .35, Evidence: .35, Session: .15, Slots: .15, Threshold: .9, Margin: .05},
		Embedding:   SemanticServiceOptions{Endpoint: baseURL + "/embed", Model: "test-embed", Timeout: time.Second},
		Reranker:    SemanticServiceOptions{Endpoint: baseURL + "/rerank", Model: "test-rerank", Timeout: time.Second},
		VectorStore: SemanticVectorStoreOptions{Driver: "qdrant", Address: baseURL, Collection: "l3"},
	}
	o, err := New(opts)
	if err != nil {
		t.Fatal(err)
	}
	return o
}

func semanticTestInput(tenant, question string) SemanticInput {
	raw, _ := json.Marshal([]map[string]string{{"role": "system", "content": "Use the approved knowledge base."}, {"role": "user", "content": question}})
	return SemanticInput{TenantID: tenant, Model: "demo", ModelRevision: "r1", NormalizedMessages: raw}
}

func semanticTestService(t *testing.T) *httptest.Server {
	t.Helper()
	var mu sync.Mutex
	payloads := make([]map[string]any, 0)
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/embed":
			time.Sleep(25 * time.Millisecond)
			_, _ = w.Write([]byte(`{"data":[{"embedding":[1,0,0]}]}`))
		case "/rerank":
			_, _ = w.Write([]byte(`{"results":[{"index":0,"relevance_score":0.99}]}`))
		case "/collections/l3":
			if r.Method != http.MethodGet {
				http.NotFound(w, r)
				return
			}
			_, _ = w.Write([]byte(`{"result":{"config":{"params":{"vectors":{"size":3}}}},"status":"green"}`))
		case "/collections/l3/points":
			if r.Method != http.MethodPut {
				http.NotFound(w, r)
				return
			}
			var body struct {
				Points []struct {
					Payload map[string]any `json:"payload"`
				} `json:"points"`
			}
			if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
				http.Error(w, err.Error(), http.StatusBadRequest)
				return
			}
			mu.Lock()
			for _, point := range body.Points {
				payloads = append(payloads, point.Payload)
			}
			mu.Unlock()
			_, _ = w.Write([]byte(`{"result":{"status":"completed"},"status":"ok"}`))
		case "/collections/l3/points/query":
			mu.Lock()
			points := make([]map[string]any, len(payloads))
			copy(points, payloads)
			mu.Unlock()
			out := struct {
				Result struct {
					Points []struct {
						Payload map[string]any `json:"payload"`
						Score   float64        `json:"score"`
					} `json:"points"`
				} `json:"result"`
			}{}
			for _, payload := range points {
				out.Result.Points = append(out.Result.Points, struct {
					Payload map[string]any `json:"payload"`
					Score   float64        `json:"score"`
				}{Payload: payload, Score: 0.99})
			}
			_ = json.NewEncoder(w).Encode(out)
		case "/collections/l3/points/delete":
			if r.Method != http.MethodPost {
				http.NotFound(w, r)
				return
			}
			mu.Lock()
			payloads = nil
			mu.Unlock()
			_, _ = w.Write([]byte(`{"result":{"status":"completed"},"status":"ok"}`))
		default:
			http.NotFound(w, r)
		}
	}))
}

func waitForSemanticStore(t *testing.T, o *Orchestrator) {
	t.Helper()
	deadline := time.Now().Add(time.Second)
	for time.Now().Before(deadline) {
		if o.Stats().Semantic.Stores == 1 {
			return
		}
		time.Sleep(5 * time.Millisecond)
	}
	t.Fatalf("语义 profile 未在限定时间内入库: %+v", o.Stats().Semantic)
}
