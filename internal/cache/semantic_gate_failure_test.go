package cache

// Regression tests for the failures reported by tools/l3/gate.py --split test.
//
// The gate's JSON rows are the ground truth for *behaviour*; these tests pin
// down the slot-level facts behind them so the same failure cannot come back
// silently.  Every sentence below is copied verbatim from
// data/semantic-cache/echo32-acceptance.jsonl, and the assertions are the ones
// the gate run of 2026-09-24 established.

import (
	"sort"
	"strings"
	"testing"
)

func slotText(text string) string {
	slots := extractSlots(text + "\n")
	keys := make([]string, 0, len(slots))
	for k := range slots {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		parts = append(parts, k+"="+slots[k])
	}
	return strings.Join(parts, " ")
}

// TestSemanticRerankWinsOverSlotConflict ... documents the halfopen pair.
//
// The single content-layer wrong answer of the 2026-09-24 gate run was
// `tst-neg-halfopen-limited-traffic-p2` ("半开阶段不会把流量全放过吧？"): its
// legitimate target was removed by a negation conflict, so the Top-1 fell
// through to an unrelated entry about streaming responses, and both the
// semantic cosine (0.6388) and the reranker sigmoid (0.6243) cleared the
// absolute gate.  `semanticTargetMismatch` is what stops the replay.
func TestSemanticHalfopenWrongAnswerIsBlocked(t *testing.T) {
	q := extractSlots("半开阶段不会把流量全放过吧？\n")
	seed := extractSlots("半开状态下只放行少量探测流量，对吗？\n")
	stream := extractSlots("流式响应不会被完整缓存下来，对吗？\n")

	if slotText("半开阶段不会把流量全放过吧？") != "negation=true" {
		t.Fatalf("语料/提取器变了，先用真值核对：%s", slotText("半开阶段不会把流量全放过吧？"))
	}
	if slotText("半开状态下只放行少量探测流量，对吗？") != "negation=false quantifier=only|some" {
		t.Fatalf("种子槽位变了：%s", slotText("半开状态下只放行少量探测流量，对吗？"))
	}
	if slotText("流式响应不会被完整缓存下来，对吗？") != "negation=true quantifier=complete" {
		t.Fatalf("错答来源条目槽位变了：%s", slotText("流式响应不会被完整缓存下来，对吗？"))
	}

	// 事实一：这条真改写与自己的种子因极性被判冲突——这是它没有命中自己答案的原因。
	if !slotConflict(q, seed) {
		t.Fatalf("极性不同的两条不应通过槽位硬门")
	}
	// 事实二：一条主题完全无关的条目却能通过槽位硬门（极性相同，条目侧的量词是方向性的）。
	if slotConflict(q, stream) {
		t.Fatalf("本条正是被放行的错答路径，若此处变为冲突说明口径已改，请同步更新本用例与 cache.md")
	}
	// 事实三：命中后的目标一致性校验必须拦住它。
	const qText = "半开阶段不会把流量全放过吧？"
	const streamText = "流式响应不会被完整缓存下来，对吗？"
	if !semanticTargetMismatch(semanticEntry{Question: qText}, semanticEntry{Question: streamText}) {
		t.Fatalf("命中后的目标一致性校验必须拒绝主张范围不一致的条目")
	}
	// 事实四：量词两侧一致时不得误拦。
	both := "流式响应会被完整缓存下来，对吗？"
	if semanticTargetMismatch(semanticEntry{Question: both}, semanticEntry{Question: both}) {
		t.Fatalf("两侧主张范围一致不得被判为目标不一致")
	}
	// 事实五：两侧都没有量词时不得误拦（绝大多数真改写属于这一类）。
	bare := "健康检查接口是 /healthz，对吗？"
	if semanticTargetMismatch(semanticEntry{Question: bare}, semanticEntry{Question: bare}) {
		t.Fatalf("两侧都没有量词不得被判为目标不一致")
	}
	// 事实六：条件从句里的量词不是主张范围——种子里的「所有」属于「…时」条件，
	// 不能因此拒绝「降级机制允许回落到轮询吗？」这条真改写。
	seedText := "所有实例都不可用时允许降级到轮询，对吗？"
	if got := claimScopeValue(semanticEntry{Question: seedText}, slotQuantifier); got != "" {
		t.Fatalf("条件从句里的量词不得进入主张范围，实际 %q", got)
	}
	if semanticTargetMismatch(semanticEntry{Question: "降级机制允许回落到轮询吗？"}, semanticEntry{Question: seedText}) {
		t.Fatalf("条件从句量词不得构成目标不一致")
	}
	// 反过来，断言部分的量词必须参与比较。
	if got := claimScopeValue(semanticEntry{Question: "半开状态下只放行少量探测流量，对吗？"}, slotQuantifier); got != "only|some" {
		t.Fatalf("断言部分的量词必须进入主张范围，实际 %q", got)
	}
	if !semanticTargetMismatch(semanticEntry{Question: "熔断半开时会限制试探请求的数量吗？"}, semanticEntry{Question: "半开状态下只放行少量探测流量，对吗？"}) {
		t.Fatalf("条目主张了受限范围而查询没有，必须判为目标不一致（这是刻意接受的保守代价）")
	}
}

// TestSemanticTTLCorpusContradiction documents the hard-negative false hit that
// M8 deliberately does not "fix" in code.
//
// `tst-cl-l2-ttl-n-l1` asks whether L1's TTL is 1800 seconds; the entry it hit
// asks whether L1's TTL is 30 minutes. 1800 seconds *is* 30 minutes, both are
// about L1, and `canonicalDuration` folds them into the same value — so the two
// normalise to a byte-identical slot signature and no hard gate can separate
// them.  The corpus labels them as two different intents with two different
// answers, which makes the pair unenforceable rather than the judgment wrong.
// Removing it needs a dataset change, not a code special case (see cache.md).
func TestSemanticTTLCorpusContradiction(t *testing.T) {
	query := extractSlots("L1 缓存 TTL 是 1800 秒，对吗？\n")
	entry := extractSlots("L1 的 TTL 是 30 分钟，对吗？\n")
	if slotText("L1 缓存 TTL 是 1800 秒，对吗？") != slotText("L1 的 TTL 是 30 分钟，对吗？") {
		t.Fatalf("两条的归一化槽位不再相同（%q vs %q）：语料可能已修正，请重跑门禁并更新本用例",
			slotText("L1 缓存 TTL 是 1800 秒，对吗？"), slotText("L1 的 TTL 是 30 分钟，对吗？"))
	}
	if slotConflict(query, entry) {
		t.Fatalf("槽位逐字相同的两条不可能被判冲突")
	}
	if !semanticTargetMismatch(semanticEntry{Slots: query, Question: "L1 缓存 TTL 是 1800 秒，对吗？"},
		semanticEntry{Slots: entry, Question: "L1 的 TTL 是 30 分钟，对吗？"}) == false {
		t.Fatalf("两条都没有量词，目标一致性校验按设计也不拦——这正是它必须在语料侧修的原因")
	}
}

// TestSemanticNegationQuestionWordIsNotANegation pins the fixed dead entry in
// slotNegationCNSkip: "是否" was listed in the table but the scan matched the
// "否" and only looked at negator+next, so the entry could never fire.
// `tst-api-healthz-p2` ("检查网关是否健康用 /healthz 吗？") is an expected-hit
// paraphrase that was being turned into a false negation conflict by it.
func TestSemanticNegationQuestionWordIsNotANegation(t *testing.T) {
	cases := []struct {
		text string
		want string
	}{
		{"检查网关是否健康用 /healthz 吗？", "false"},
		{"流式响应不会被完整缓存下来，对吗？", "true"},
		{"半开阶段不会把流量全放过吧？", "true"},
		{"所有实例都不可用时允许降级到轮询，对吗？", "false"},
		{"所有实例都不可用时不允许降级到轮询，对吗？", "true"},
		// 「排除」不含否定字，只有「不可以」才算——用来确认否定识别没有放宽。
		{"命中敏感规则的请求会被排除在缓存之外吗？", "false"},
		{"敏感内容不可以被缓存，对吗？", "true"},
	}
	for _, c := range cases {
		slots := extractSlots(c.text + "\n")
		if got := slots["negation"]; got != c.want {
			t.Errorf("negation(%q) = %q, want %q (slots=%s)", c.text, got, c.want, slotText(c.text))
		}
	}
}

// TestSemanticTargetConsistencyRulesAreClaimScopeOnly keeps the post-hit check
// narrow on purpose.  cache_layer / entity / magnitude / rate stay directional
// because real paraphrases drop them ("跨副本那一层…" omits L2 by design);
// widening this list costs measured recall and buys nothing.
//
// 2026-09-25：加入 slotTarget（名词性目标词）后，断言从「只有 quantifier 一项」
// 改成「两项都在、且不得再有别的」。守的还是同一件事——**语境修饰永远不许进对称
// 口径**——只是不能再写成「长度为 1」。加 slotTarget 的依据是实测，不是直觉：
// 40 条「只差一个名词性目标词」的硬负样本在命中前硬门里没有冲突（有效泄漏 95.2%），
// 而 96 条留出集真改写里「主要」出现 0 次，新增回源 0 条（见 cache.md 变更记录）。
func TestSemanticTargetConsistencyRulesAreClaimScopeOnly(t *testing.T) {
	allowed := map[semanticSlotKind]bool{slotQuantifier: true, slotTarget: true}
	for _, kind := range semanticTargetConsistencyRules {
		if !allowed[kind] {
			t.Fatalf("目标一致性校验只应覆盖主张范围（quantifier / target），实际 %v", semanticTargetConsistencyRules)
		}
	}
	has := func(kind semanticSlotKind) bool {
		for _, k := range semanticTargetConsistencyRules {
			if k == kind {
				return true
			}
		}
		return false
	}
	if !has(slotQuantifier) || !has(slotTarget) {
		t.Fatalf("两条主张范围口径都必须在列（quantifier 管量词强度、target 管名词性目标词），实际 %v",
			semanticTargetConsistencyRules)
	}
	// target 只走命中后复核：它必须**不在**命中前的硬门口径表里。
	for _, rule := range semanticSlotRules {
		if rule.kind == slotTarget {
			t.Fatalf("slotTarget 不得进入 semanticSlotRules：普通名词在真改写里经常只出现在一侧")
		}
	}
	// 层级差异仍然由命中前的方向性硬门负责：查询写明 L2、条目没写 → 冲突。
	if !slotConflict(map[string]string{"negation": "false", "cache_layer": "l2"}, map[string]string{"negation": "false"}) {
		t.Fatalf("查询侧写明的层级在条目侧缺失必须冲突")
	}
	// 反向仍然放行（真改写会省略层级）。
	if slotConflict(map[string]string{"negation": "false"}, map[string]string{"negation": "false", "cache_layer": "l2"}) {
		t.Fatalf("条目侧的层级不得单独构成冲突，否则真改写会被打光")
	}
}

// TestSemanticSlotMismatchReasonsKeepsTheThreeCausesApart guards the diagnostic
// split: 取值不同 / 一侧缺失 / 极性相反 must be counted separately, otherwise
// the rejection breakdown cannot tell a recall problem from a safety problem.
func TestSemanticSlotMismatchReasonsKeepsTheThreeCausesApart(t *testing.T) {
	cases := []struct {
		name string
		a, b map[string]string
		want int
	}{
		{"same", map[string]string{"negation": "false"}, map[string]string{"negation": "false"}, semanticSlotMatch},
		{"negation", map[string]string{"negation": "true"}, map[string]string{"negation": "false"}, semanticSlotNegationConflict},
		{"value", map[string]string{"negation": "false", "quantity": "100"}, map[string]string{"negation": "false", "quantity": "200"}, semanticSlotValueConflict},
		{"missing", map[string]string{"negation": "false", "quantity": "100"}, map[string]string{"negation": "false"}, semanticSlotMissing},
	}
	for _, c := range cases {
		if got := semanticSlotMismatch(c.a, c.b); got != c.want {
			t.Errorf("%s: got %d want %d", c.name, got, c.want)
		}
	}
}
