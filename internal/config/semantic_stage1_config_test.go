package config

import (
	"strings"
	"testing"
)

// stage1CfgBase 是一份**以 `cache:` 的 l3 段结尾**的最小合法 L3 配置。
//
// 单独定义而不是复用 validConfig：本组用例都要在 l3 段里追加几行，
// 每份用例只关心自己追加的那几项，其余部分必须逐字相同。
const stage1CfgBase = `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
cache:
  enabled: true
  l3:
    enabled: true
    mode: "shadow"
    knowledge_revision: "kb-r1"
    context_window_tokens: 32768
    chunk_tokens: 2048
    chunk_overlap_tokens: 256
    dense_candidates: 20
    sparse_candidates: 20
    fused_candidates: 10
    rerank_candidates: 2
    query_budget_ms: 45
    profile_queue_capacity: 1024
    max_entries: 10000
    ttl_seconds: 86400
    shadow_sample_ratio: 1
    score:
      question: 0.35
      evidence: 0.35
      session: 0.15
      slots: 0.15
      threshold: 0.92
      margin: 0.08
    embedding:
      endpoint: "http://127.0.0.1:8100"
      model: "bge-m3"
      timeout_ms: 15
    vector_store:
      driver: "memory"
    reranker:
      endpoint: "http://127.0.0.1:8101"
      model: "bge-reranker-v2-m3"
      timeout_ms: 25
`

// TestSemanticStage1AbsentKeepsZeroValues 锁定「不写新键 = 零值 = 未配置」。
//
// 这是「新增键不改变既有配置行为」这条承诺在 M0 层的证据：既有的
// config/*.yaml（全部没有这些键）必须仍然逐字节按原来的语义加载。
// 唯一例外是 stage1.enabled —— 它是指针，缺失必须是 nil 而不是 false。
func TestSemanticStage1AbsentKeepsZeroValues(t *testing.T) {
	cfg, err := Load(writeTemp(t, stage1CfgBase))
	if err != nil {
		t.Fatalf("加载配置失败: %v", err)
	}
	l3 := cfg.Cache.L3
	if l3 == nil {
		t.Fatal("l3 段必须存在")
	}
	if l3.Stage1.Enabled != nil {
		t.Fatalf("不写 cache.l3.stage1.enabled 必须是 nil（未表态，由 M8 默认策略接管），实际 %v", *l3.Stage1.Enabled)
	}
	if l3.Stage1.LocalBudgetUS != 0 || l3.Stage1.IndexRefreshMS != 0 || l3.Stage1.IndexMaxEntries != 0 ||
		l3.Stage1.PostingFanout != 0 || l3.Stage1.RepeatMissTTLMS != 0 || l3.Stage1.RepeatMissCapacity != 0 {
		t.Errorf("不写 cache.l3.stage1.* 时必须保持零值，实际 %+v", l3.Stage1)
	}
	// `min_stage2_budget_ms` 用**指针**表达三态（0 是合法运营取值：关闭预算门），
	// 因此"不写"的判据是 nil，而不是 0。
	if l3.MaxConcurrentQueries != 0 || l3.AcquireTimeoutMS != 0 || l3.MinStage2BudgetMS != nil || l3.FPSampleCapacity != 0 {
		t.Errorf("不写 cache.l3 的准入键时必须保持零值（min_stage2_budget_ms 为 nil），实际 %+v", l3)
	}
	if l3.Breaker.FailureThreshold != 0 || l3.Breaker.OpenMS != 0 {
		t.Errorf("不写 cache.l3.breaker.* 时必须保持零值，实际 %+v", l3.Breaker)
	}
}

// TestLoadSemanticStage1Config 逐字段断言 13 个新键能被解析。
//
// 逐字段而不是只断言「没报错」：KnownFields(true) 只保证「不认识就报错」，
// 而一个拼错的键在结构体里会被当成「未配置」静默丢掉——那正是
// 「配置看起来生效、实际被吃掉」这一类缺陷。
func TestLoadSemanticStage1Config(t *testing.T) {
	cfg, err := Load(writeTemp(t, stage1CfgBase+`
    stage1:
      enabled: false
      local_budget_us: 1500
      index_refresh_ms: 30000
      index_max_entries: 5000
      posting_fanout: 48
      repeat_miss_ttl_ms: 250
      repeat_miss_capacity: 1024
    max_concurrent_queries: 8
    acquire_timeout_ms: 2
    min_stage2_budget_ms: 20
    fp_sample_capacity: 32
    breaker:
      failure_threshold: 7
      open_ms: 1500
`))
	if err != nil {
		t.Fatalf("加载两阶段准入配置失败: %v", err)
	}
	s := cfg.Cache.L3.Stage1
	if s.Enabled == nil {
		t.Fatal("显式写 enabled: false 必须得到非 nil 指针")
	}
	if *s.Enabled {
		t.Error("显式写 enabled: false 必须解析为 false（单阶段消融基线）")
	}
	if s.LocalBudgetUS != 1500 || s.IndexRefreshMS != 30000 || s.IndexMaxEntries != 5000 ||
		s.PostingFanout != 48 || s.RepeatMissTTLMS != 250 || s.RepeatMissCapacity != 1024 {
		t.Errorf("cache.l3.stage1.* 未按预期解析: %+v", s)
	}
	l3 := cfg.Cache.L3
	if l3.MaxConcurrentQueries != 8 || l3.AcquireTimeoutMS != 2 ||
		l3.MinStage2BudgetMS == nil || *l3.MinStage2BudgetMS != 20 || l3.FPSampleCapacity != 32 {
		t.Errorf("cache.l3 准入键未按预期解析: %+v", l3)
	}
	if l3.Breaker.FailureThreshold != 7 || l3.Breaker.OpenMS != 1500 {
		t.Errorf("cache.l3.breaker.* 未按预期解析: %+v", l3.Breaker)
	}
}

// TestSemanticStage1EnabledPointerSemantics 锁住指针语义的两端。
//
// 「没表态」与「显式关闭」的正确行为恰好相反：前者要开启第一阶段，
// 后者要退化成单阶段消融基线。用普通 bool 无法区分，曾经导致
// 第一阶段在写了裸 bool 配置时静默失效。
func TestSemanticStage1EnabledPointerSemantics(t *testing.T) {
	absent, err := Load(writeTemp(t, stage1CfgBase))
	if err != nil {
		t.Fatalf("加载配置失败: %v", err)
	}
	if absent.Cache.L3.Stage1.Enabled != nil {
		t.Error("缺失 enabled 必须是 nil")
	}
	on, err := Load(writeTemp(t, stage1CfgBase+"    stage1:\n      enabled: true\n"))
	if err != nil {
		t.Fatalf("加载 enabled: true 失败: %v", err)
	}
	if on.Cache.L3.Stage1.Enabled == nil || !*on.Cache.L3.Stage1.Enabled {
		t.Error("enabled: true 必须解析为非 nil 且为 true")
	}
}

// TestRejectsNegativeSemanticStage1Config 验证 12 个数值键的负数被拒绝。
//
// 允许负数只会把「配错了」变成「静默按 M8 默认值跑」，而默认值恰好是
// 可用值——故障会在压测报告里表现为「这个开关好像没效果」。
func TestRejectsNegativeSemanticStage1Config(t *testing.T) {
	cases := []struct {
		name string
		body string
		want string
	}{
		{"local_budget_us", "    stage1:\n      local_budget_us: -1\n", "cache.l3.stage1.local_budget_us"},
		{"index_refresh_ms", "    stage1:\n      index_refresh_ms: -1\n", "cache.l3.stage1.index_refresh_ms"},
		{"index_max_entries", "    stage1:\n      index_max_entries: -1\n", "cache.l3.stage1.index_max_entries"},
		{"posting_fanout", "    stage1:\n      posting_fanout: -1\n", "cache.l3.stage1.posting_fanout"},
		{"repeat_miss_ttl_ms", "    stage1:\n      repeat_miss_ttl_ms: -1\n", "cache.l3.stage1.repeat_miss_ttl_ms"},
		{"repeat_miss_capacity", "    stage1:\n      repeat_miss_capacity: -1\n", "cache.l3.stage1.repeat_miss_capacity"},
		{"max_concurrent_queries", "    max_concurrent_queries: -1\n", "cache.l3.max_concurrent_queries"},
		{"acquire_timeout_ms", "    acquire_timeout_ms: -1\n", "cache.l3.acquire_timeout_ms"},
		{"min_stage2_budget_ms", "    min_stage2_budget_ms: -1\n", "cache.l3.min_stage2_budget_ms"},
		{"fp_sample_capacity", "    fp_sample_capacity: -1\n", "cache.l3.fp_sample_capacity"},
		{"breaker.failure_threshold", "    breaker:\n      failure_threshold: -1\n", "cache.l3.breaker.failure_threshold"},
		{"breaker.open_ms", "    breaker:\n      open_ms: -1\n", "cache.l3.breaker.open_ms"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, stage1CfgBase+c.body))
			if err == nil {
				t.Fatalf("负数必须被拒绝，实际加载成功")
			}
			if !strings.Contains(err.Error(), c.want) {
				t.Fatalf("错误信息必须点出 %s，实际: %v", c.want, err)
			}
		})
	}
}

// TestRejectsStage2AdmissionThatNeverRuns 验证三条「配错就一次都不执行」的
// 跨字段约束。这三条不是风格问题：
//
//   - min_stage2_budget_ms >= query_budget_ms ⇒ 第二阶段永远被预算门跳过；
//   - acquire_timeout_ms   >= query_budget_ms ⇒ 等槽位的时间超过整个查询预算；
//   - index_refresh_ms     >= ttl_seconds*1000 ⇒ 用可能已过期的索引判「确定无候选」。
//
// 三种情况的共同症状都是「L3 执行了但没有任何命中」，与「判定为不命中」
// 在统计上无法区分——必须在启动时失败。
func TestRejectsStage2AdmissionThatNeverRuns(t *testing.T) {
	cases := []struct {
		name string
		body string
		want string
	}{
		{"min_stage2_budget_equal", "    min_stage2_budget_ms: 45\n", "min_stage2_budget_ms"},
		{"min_stage2_budget_greater", "    min_stage2_budget_ms: 60\n", "min_stage2_budget_ms"},
		{"acquire_timeout_equal", "    acquire_timeout_ms: 45\n", "acquire_timeout_ms"},
		{"index_refresh_equal_ttl", "    stage1:\n      index_refresh_ms: 86400000\n", "index_refresh_ms"},
		{"index_refresh_greater_ttl", "    stage1:\n      index_refresh_ms: 90000000\n", "index_refresh_ms"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, stage1CfgBase+c.body))
			if err == nil {
				t.Fatalf("该组合必须被拒绝（否则机制静默失效），实际加载成功")
			}
			if !strings.Contains(err.Error(), c.want) {
				t.Fatalf("错误信息必须点出 %s，实际: %v", c.want, err)
			}
		})
	}
}

// TestSemanticStage1BoundaryValuesAccepted 锁定跨字段约束的**边界**是合法的：
// 约束是严格的「小于」，取到边界之前一格必须仍能加载。否则 M0 会把
// 推荐的默认组合（45 / 20 / 2、ttl 86400s 对 30000ms）之外的合理取值误杀。
func TestSemanticStage1BoundaryValuesAccepted(t *testing.T) {
	cfg, err := Load(writeTemp(t, stage1CfgBase+`
    min_stage2_budget_ms: 44
    acquire_timeout_ms: 44
    stage1:
      index_refresh_ms: 86399999
`))
	if err != nil {
		t.Fatalf("边界内取值必须被接受，实际: %v", err)
	}
	if cfg.Cache.L3.MinStage2BudgetMS == nil || *cfg.Cache.L3.MinStage2BudgetMS != 44 ||
		cfg.Cache.L3.Stage1.IndexRefreshMS != 86399999 {
		t.Fatalf("边界取值未按预期解析: %+v", cfg.Cache.L3)
	}
}

// TestSemanticMinStage2BudgetExplicitZeroIsLegal 是缺陷 C-1 在 **M0 侧**的判据。
//
// `min_stage2_budget_ms: 0` 必须在**加载阶段**被接受（它不是"未配置"，而是
// "关闭预算门"），并且必须以"配了"的形态到达调用方（指针非 nil、值为 0）。
// 两条断言缺一不可：只断言"加载不报错"会漏掉"值被当成未配置丢掉"。
func TestSemanticMinStage2BudgetExplicitZeroIsLegal(t *testing.T) {
	cfg, err := Load(writeTemp(t, stage1CfgBase+`
    min_stage2_budget_ms: 0
`))
	if err != nil {
		t.Fatalf("显式 0 必须合法（0 = 关闭预算门），实际: %v", err)
	}
	if cfg.Cache.L3.MinStage2BudgetMS == nil {
		t.Fatal("显式写 0 时指针不得为 nil —— nil 是「没写」的编码，" +
			"两者混同就是缺陷 C-1（0 被静默吞掉、门关不掉）")
	}
	if *cfg.Cache.L3.MinStage2BudgetMS != 0 {
		t.Fatalf("显式 0 必须原样保留，实际 %d", *cfg.Cache.L3.MinStage2BudgetMS)
	}
	// 反向：不写时必须是 nil（M12 据此补 M8 默认值）。
	base, err := Load(writeTemp(t, stage1CfgBase))
	if err != nil {
		t.Fatalf("基线配置必须能加载，实际: %v", err)
	}
	if base.Cache.L3.MinStage2BudgetMS != nil {
		t.Fatal("不写该键时指针必须是 nil，否则「未配置」无法与「显式 0」区分")
	}
	// 负数仍然非法。
	if _, err := Load(writeTemp(t, stage1CfgBase+`
    min_stage2_budget_ms: -1
`)); err == nil {
		t.Fatal("负数必须被拒绝")
	}
}
