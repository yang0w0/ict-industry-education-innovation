package cache

import (
	"context"
	"testing"
)

// 本文件覆盖「答案适用性」两条新维度（internal/cache/semantic_applicability.go）。
//
// 覆盖三件事：
//  1. **旧错误为何会发生**：对每个被拦下的用例，先证明命中前的槽位硬门与
//     既有的主张范围复核都**没有**拦住它——即旧实现会放行。
//  2. **新的拒绝边界**：被识别为「会改变答案适用性」的用例必须被拒。
//  3. **不应被拒绝的正常改写**：冻结集里的 8 条正例与功能用例的同义改写
//     必须继续命中。

// 冻结集（tests/l3-acceptance/cases/eval-frozen-20261030.json）与功能回归
// （tests/l3-acceptance/cases/functional-cases.json）里的问句原样引用，
// 目的是让单测与端到端证据指向同一批文本。
const (
	zzSeedTTL   = "跨副本共享缓存层里的条目，默认会保留多长时间？"
	zzSeedDim   = "存放嵌入向量的集合，每条记录的向量长度配置成了多少？"
	zzSeedRank  = "调用重排接口时，一次最多会带上多少条候选？"
	zzSeedCap   = "进程内那一级缓存最多允许保留多少个条目？"
	zzFuncSeed  = "网关的第二层共享缓存，条目默认能保留多长时间？"
	zzFuncPara  = "网关的第二层共享缓存默认过期时间是多少？"
	zzFuncNeg   = "当向量库不可用时，网关的第二层共享缓存默认存活时长会变成多少？"
	zzNegFailed = "向量库连不上的那种情况下，跨副本缓存的默认存活时长会变成多少？"
	zzNegSame   = "进程内这一级缓存的条目数上限跟它的过期时长是同一个配置项吗？"
)

func zzEntry(question, evidence string) semanticEntry {
	return semanticEntry{Question: question, Evidence: evidence}
}

// TestSemanticScenarioMismatchBlocksFailureScenario 覆盖「问句提出异常状态、
// 条目只给常规取值」这一类错误复用（F5 与冻结集 N3 的问法）。
func TestSemanticScenarioMismatchBlocksFailureScenario(t *testing.T) {
	cases := []struct {
		name  string
		query string
		entry string
	}{
		{"功能回归F5", zzFuncNeg, zzFuncSeed},
		{"冻结集N3", zzNegFailed, zzSeedTTL},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			q := zzEntry(tc.query, "")
			e := zzEntry(tc.entry, "该配置项的默认值以当前配置为准。")

			// 事实一：命中前的槽位硬门没有拦住它——两侧槽位完全相同。
			if slotConflict(extractSlots(tc.query), extractSlots(tc.entry)) {
				t.Fatalf("前提变了：槽位硬门已经能拦下它，用例与证据不再对应")
			}
			// 事实二：既有的主张范围复核（量词/目标词）也没有拦住它。
			if semanticClaimMismatch(tc.query, tc.entry) {
				t.Fatalf("前提变了：主张范围复核已经能拦下它，用例与证据不再对应")
			}
			qc, ec := claimScopeSlots(q), claimScopeSlots(e)
			for _, kind := range semanticTargetConsistencyRules {
				if qc[string(kind)] != ec[string(kind)] {
					t.Fatalf("前提变了：主张范围 %s 两侧已不一致", kind)
				}
			}
			// 事实三：新维度必须拦下它。
			if !semanticScenarioMismatch(q, e) {
				t.Fatalf("问句提出的异常状态没有被识别：%s", tc.query)
			}
			if !semanticTargetMismatch(q, e) {
				t.Fatalf("命中后的适用性复核必须拒绝该条目")
			}
		})
	}
}

// TestSemanticScenarioMismatchKeepsNormalParaphrase 覆盖「条件从句是语境而不是
// 主张」这一侧：正常场景的改写、常规触发条件下的改写都必须继续命中。
func TestSemanticScenarioMismatchKeepsNormalParaphrase(t *testing.T) {
	cases := []struct {
		name  string
		query string
		entry string
	}{
		{"默认情况下", "默认情况下，第二层共享缓存中的键值对多久之后会被清掉？", zzSeedTTL},
		{"常规触发条件", "触发打分时，一次能够提交的候选条目数上限是多少？", zzSeedRank},
		{"无条件的同义改写", "网关的第二层共享缓存默认过期时间是多少？", zzFuncSeed},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			q := zzEntry(tc.query, "")
			e := zzEntry(tc.entry, "该配置项的默认值以当前配置为准。")
			if semanticScenarioMismatch(q, e) {
				t.Fatalf("正常改写不得被场景维度误伤：%s", tc.query)
			}
			if semanticTargetMismatch(q, e) {
				t.Fatalf("正常改写不得被命中后复核误伤：%s", tc.query)
			}
		})
	}
}

// TestSemanticScenarioMismatchBothSides 覆盖两侧都提出异常状态的情形：
// 同一个场景放行，不同场景拒绝。
func TestSemanticScenarioMismatchBothSides(t *testing.T) {
	query := zzEntry("当向量库不可用时，第二层共享缓存默认存活时长会变成多少？", "")
	same := zzEntry("向量库不可用时，第二层共享缓存默认存活时长会变成多少？", "向量库不可用时该值保持不变。")
	other := zzEntry("当 Redis 不可用时，第二层共享缓存默认存活时长会变成多少？", "Redis 不可用时该值保持不变。")
	if semanticScenarioMismatch(query, same) {
		t.Fatalf("同一个场景不得被误伤")
	}
	if !semanticScenarioMismatch(query, other) {
		t.Fatalf("不同场景必须拒绝")
	}
}

// TestSemanticAnswerFormMismatchBlocksPolarQuery 覆盖冻结集 N7：是非题问的是
// 「两个配置项是不是同一个」，条目给的是一个容量数值。
func TestSemanticAnswerFormMismatchBlocksPolarQuery(t *testing.T) {
	q := zzEntry(zzNegSame, "")
	e := zzEntry(zzSeedCap, "进程内一级缓存可保留的条目数上限由 L1 条目上限配置决定。")

	// 隔离原答案形态测试前提：这里只检查新增请求事实门之前的基础槽位。
	// 复合问句现在还会被新事实硬门拒绝，完整路径由对应新回归覆盖。
	if slotConflict(extractSemanticBaseSlots(zzNegSame), extractSemanticBaseSlots(zzSeedCap)) {
		t.Fatalf("前提变了：槽位硬门已经能拦下它，用例与证据不再对应")
	}
	// 事实二：形态维度必须拦下它。
	if !semanticAnswerFormMismatch(q, e) {
		t.Fatalf("是非题问句不得被取值型条目回答")
	}
	if !semanticTargetMismatch(q, e) {
		t.Fatalf("命中后的适用性复核必须拒绝该条目")
	}
	// 事实三：两侧都是是非题时不得误伤。
	polarEntry := zzEntry("进程内一级缓存的条目数上限跟过期时长是同一个配置项吗？", "不是同一个配置项。")
	if semanticAnswerFormMismatch(q, polarEntry) {
		t.Fatalf("两侧同为是非题不得被判形态不一致")
	}
	// 事实四：两侧都不是是非题时不得误伤。
	valueEntry := zzEntry("进程内一级缓存的条目数上限是多少？", "由 L1 条目上限配置决定。")
	if semanticAnswerFormMismatch(zzEntry("进程内一级缓存最多能放多少个条目？", ""), valueEntry) {
		t.Fatalf("两侧同为取值型问句不得被判形态不一致")
	}
	// 事实五：陈述型条目可以回答是非题——仓库既有期望
	// （semantic_test.go：条目「退款金额上限是 100 元。」必须能回答
	// 「退款上限是 100 元吗？」），不得被形态维度误伤。
	statementEntry := zzEntry("退款金额上限是 100 元。", `{"answer":"100"}`)
	if semanticAnswerFormMismatch(zzEntry("退款上限是 100 元吗？", ""), statementEntry) {
		t.Fatalf("陈述型条目必须能回答是非题")
	}
	// 事实六：取值型条目不得回答是非题（这就是 N7 的形态）。
	if !semanticAnswerFormMismatch(q, e) {
		t.Fatalf("取值型条目不得回答是非题")
	}
}

// TestSemanticApplicabilityKeepsFrozenParaphrases 覆盖冻结集的 8 条正例：
// 答案适用性两条新维度不得削弱正常同义改写的命中能力。
//
// 注意 P8：它在**本轮之前**就已经被既有的主张范围规则拒绝（问句里的「一次」
// 是量词 once，条目侧没有量词，对称比较判为不一致）。它在端到端里更早就被
// 命中前的槽位硬门拦下（missing_slot），与本轮两条新维度无关——这里把这条
// 既成事实钉住，避免以后误以为是本轮引入的召回损失。
func TestSemanticApplicabilityKeepsFrozenParaphrases(t *testing.T) {
	cases := []struct {
		name          string
		query         string
		entry         string
		preExistingOK bool
	}{
		{"P1", "默认情况下，第二层共享缓存中的键值对多久之后会被清掉？", zzSeedTTL, true},
		{"P2", "跨副本的那份缓存，它的默认失效窗口是多长？", zzSeedTTL, true},
		{"P3", "集合里保存的嵌入向量，每个是多少个坐标分量？", zzSeedDim, true},
		{"P4", "把向量写进集合的时候，维度数定的是多少？", zzSeedDim, true},
		{"P5", "触发打分时，一次能够提交的候选条目数上限是多少？", zzSeedRank, true},
		{"P6", "排序打分那一环节，一次最多会看到多少份候选？", zzSeedRank, true},
		{"P7", "进程内的本地缓存最多能装下多少条记录？", zzSeedCap, true},
		{"P8", "一级内存缓存一次最多能留下多少个键？", zzSeedCap, false},
		{"F3", zzFuncPara, zzFuncSeed, true},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			q := zzEntry(tc.query, "")
			e := zzEntry(tc.entry, "该配置项的默认值以当前配置为准。")
			// 本轮的两条新维度一律不得误伤正常改写。
			if semanticScenarioMismatch(q, e) {
				t.Fatalf("场景维度不得误伤正常改写：%s", tc.query)
			}
			if semanticAnswerFormMismatch(q, e) {
				t.Fatalf("答案形态维度不得误伤正常改写：%s", tc.query)
			}
			if tc.preExistingOK {
				if semanticTargetMismatch(q, e) {
					t.Fatalf("正常同义改写不得被拒：%s", tc.query)
				}
				return
			}
			// 既有的主张范围规则单独就能拒绝它：与本轮无关。
			if claimScopeSlots(q)[string(slotQuantifier)] == claimScopeSlots(e)[string(slotQuantifier)] {
				t.Fatalf("前提变了：既有的量词规则已经不再拒绝它，用例与证据不再对应")
			}
		})
	}
}

// TestSemanticLookupRejectsWrongReuse 是端到端（编排层）的回归：同一条种子，
// 同义改写仍然命中，而「关键条件不同」与「答案形态不同」的两条必须回源。
func TestSemanticLookupRejectsWrongReuse(t *testing.T) {
	service := newStage1CountingService(t)
	defer service.Close()
	store := newStage1FakeStore()
	orchestrator := newStage1TestCache(t, service, store)
	stage1Seed(t, orchestrator, zzFuncSeed, "expected answer")

	// 同义改写：必须仍然命中。
	result := orchestrator.LookupSemantic(context.Background(), stage1TestInput("tenant-a", zzFuncPara))
	if !result.Hit {
		t.Fatalf("正常同义改写必须继续命中：%+v", result)
	}
	// 关键条件不同：必须回源。
	result = orchestrator.LookupSemantic(context.Background(), stage1TestInput("tenant-a", zzFuncNeg))
	if result.Hit {
		t.Fatalf("关键条件不同的问题不得复用种子答案")
	}
	if result.Reason != "target_mismatch" {
		t.Fatalf("拒绝理由必须诚实：%+v", result)
	}
}

// TestSemanticLookupRejectsPolarQuestion 是端到端的第二条：错误复用不只来自
// 场景维度，答案形态不同同样必须回源。
func TestSemanticLookupRejectsPolarQuestion(t *testing.T) {
	service := newStage1CountingService(t)
	defer service.Close()
	store := newStage1FakeStore()
	orchestrator := newStage1TestCache(t, service, store)
	stage1Seed(t, orchestrator, zzSeedCap, "expected answer")

	// Keep one requested fact so this test reaches the answer-form veto.
	query := "进程内这一级缓存的条目数上限属于配置项吗？"
	result := orchestrator.LookupSemantic(context.Background(), stage1TestInput("tenant-a", query))
	if result.Hit {
		t.Fatalf("是非题不得被取值型答案复用")
	}
	if result.Reason != "target_mismatch" {
		t.Fatalf("拒绝理由必须诚实：%+v", result)
	}
}
