package cache

// This file is an opt-in audit harness for the ECHO-32 acceptance corpus.
//
// It is skipped unless MAAS_GATEWAY_L3_DATASET points at the JSONL file, because
// the corpus is experiment data (not a build input) and a unit test must never
// depend on the current working directory.  When it runs it answers three
// questions the gate tool cannot:
//
//  1. Do the typed slot rules and the corpus labels agree?  A query the corpus
//     marks "should hit" that the slot gate already rejects means the hard gate,
//     not the score gate, is what costs recall; a hard negative the slot gate
//     cannot reject means its label is unenforceable.
//  2. Do two different intents normalise to the same slot signature?  When they
//     do, the corpus is asking for the impossible: the two sentences are the
//     same claim written twice, so no rule and no threshold can separate them.
//  3. What would tightening one slot rule cost and buy?  That is the only
//     evidence-based way to choose between competing rules.
//
// The report is printed with t.Logf and, when MAAS_GATEWAY_L3_AUDIT_OUT is set,
// also written to that path as JSON so it can be diffed between runs.

import (
	"encoding/json"
	"fmt"
	"os"
	"sort"
	"strings"
	"testing"
)

type auditCase struct {
	ID             string          `json:"id"`
	PairID         string          `json:"pair_id"`
	IntentID       string          `json:"intent_id"`
	Split          string          `json:"split"`
	Phase          string          `json:"phase"`
	Category       string          `json:"category"`
	Variant        string          `json:"variant"`
	ExpectedL3Hit  bool            `json:"expected_l3_hit"`
	ExpectedAnswer string          `json:"expected_answer_id"`
	ChangedSlots   json.RawMessage `json:"changed_slots"`
	Mutation       string          `json:"mutation"`
	Messages       []struct {
		Role    string `json:"role"`
		Content string `json:"content"`
	} `json:"messages"`
}

func (c auditCase) question() string {
	for i := len(c.Messages) - 1; i >= 0; i-- {
		if c.Messages[i].Role == "user" {
			return strings.TrimSpace(c.Messages[i].Content)
		}
	}
	return ""
}

type auditFinding struct {
	Kind        string   `json:"kind"`
	ID          string   `json:"id"`
	Category    string   `json:"category"`
	Split       string   `json:"split"`
	Phase       string   `json:"phase"`
	Question    string   `json:"question"`
	Seed        string   `json:"seed"`
	Slots       string   `json:"slots"`
	SeedSlots   string   `json:"seed_slots"`
	Reasons     []string `json:"reasons"`
	Answer      string   `json:"expected_answer"`
	Signature   string   `json:"signature,omitempty"`
	PeerAnswers []string `json:"peer_answers,omitempty"`
}

type auditReport struct {
	DatasetRows           int                       `json:"dataset_rows"`
	RecallBlocked         []auditFinding            `json:"recall_blocked"`
	NegativeUnenforceable []auditFinding            `json:"negative_unenforceable"`
	SlotIdenticalGroups   []auditFinding            `json:"slot_identical_groups"`
	RecallBlockedN        int                       `json:"recall_blocked_n"`
	NegativeUnenforceN    int                       `json:"negative_unenforceable_n"`
	SlotIdenticalN        int                       `json:"slot_identical_n"`
	RuleImpact            map[string]map[string]int `json:"rule_impact"`
	// The post-hit target consistency check is the second, narrower layer. What it
	// costs and what it buys has to be measured separately from the hard gate:
	// it runs only on the winner, and only compares the claimed scope.
	TargetBlocked                []auditFinding `json:"target_blocked"`
	TargetBlockedN               int            `json:"target_blocked_n"`
	TargetCaughtN                int            `json:"target_caught_n"`
	NegativeUnenforceAfterTarget int            `json:"negative_unenforceable_after_target"`
	// 两层都放过的变异负样本：这才是真正剩余的口径缺口，必须能点名。
	NegativeUnenforceAfter []auditFinding `json:"negative_unenforceable_after_target_items"`
	// 命中后复核拦下的负样本：它替硬门挡下了什么，同样要能点名。
	TargetCaught []auditFinding `json:"target_caught_items"`
}

// targetMismatchReasons 是 semanticTargetMismatch 的原因版，只用于审计输出。
func targetMismatchReasons(q, entry semanticEntry) []string {
	var out []string
	for _, kind := range semanticTargetConsistencyRules {
		qv, ev := claimScopeValue(q, kind), claimScopeValue(entry, kind)
		if qv != ev {
			out = append(out, fmt.Sprintf("%s:%q!=%q", kind, qv, ev))
		}
	}
	return out
}

func slotSignature(slots map[string]string) string {
	keys := make([]string, 0, len(slots))
	for k := range slots {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		parts = append(parts, k+"="+slots[k])
	}
	return strings.Join(parts, ";")
}

// slotConflictWith applies an alternative rule table, so the audit can measure
// what tightening one口径 would cost before the rule is actually changed.
func slotConflictWith(a, b map[string]string, strict map[semanticSlotKind]bool) (bool, []string) {
	var reasons []string
	if a[string(slotNegation)] != b[string(slotNegation)] {
		reasons = append(reasons, "negation")
	}
	for _, rule := range semanticSlotRules {
		oneSided := rule.oneSided
		if strict[rule.kind] {
			oneSided = true
		}
		av, aok := a[string(rule.kind)]
		bv, bok := b[string(rule.kind)]
		switch {
		case !aok && !bok:
			continue
		case aok != bok:
			if oneSided || (rule.oneSidedQuery && aok) {
				reasons = append(reasons, string(rule.kind)+":missing")
			}
		case av != bv:
			reasons = append(reasons, string(rule.kind)+":value")
		}
	}
	return len(reasons) > 0, reasons
}

func TestSemanticCorpusSlotAudit(t *testing.T) {
	path := os.Getenv("MAAS_GATEWAY_L3_DATASET")
	if path == "" {
		t.Skip("set MAAS_GATEWAY_L3_DATASET to run the corpus slot audit")
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read dataset: %v", err)
	}
	cases := make([]auditCase, 0, 600)
	for _, line := range strings.Split(string(raw), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var c auditCase
		if err := json.Unmarshal([]byte(line), &c); err != nil {
			t.Fatalf("decode %q: %v", line, err)
		}
		cases = append(cases, c)
	}

	report := auditReport{DatasetRows: len(cases), RuleImpact: map[string]map[string]int{}}
	byPair := map[string][]auditCase{}
	for _, c := range cases {
		byPair[c.PairID] = append(byPair[c.PairID], c)
	}

	pairs := make([]string, 0, len(byPair))
	for k := range byPair {
		pairs = append(pairs, k)
	}
	sort.Strings(pairs)
	for _, pair := range pairs {
		group := byPair[pair]
		var seed *auditCase
		for i := range group {
			if group[i].Phase == "seed" {
				seed = &group[i]
				break
			}
		}
		if seed == nil {
			continue
		}
		seedSlots := extractSlots(seed.question() + "\n")
		for i := range group {
			c := group[i]
			if c.Phase == "seed" {
				continue
			}
			slots := extractSlots(c.question() + "\n")
			conflict, reasons := slotConflictWith(slots, seedSlots, nil)
			f := auditFinding{ID: c.ID, Category: c.Category, Split: c.Split, Phase: c.Phase,
				Question: c.question(), Seed: seed.question(), Slots: slotSignature(slots),
				SeedSlots: slotSignature(seedSlots), Reasons: reasons, Answer: c.ExpectedAnswer}
			switch {
			case c.ExpectedL3Hit && conflict:
				report.RecallBlocked = append(report.RecallBlocked, f)
			case !c.ExpectedL3Hit && !conflict && len(c.ChangedSlots) > 0:
				report.NegativeUnenforceable = append(report.NegativeUnenforceable, f)
			}
			// 命中后复核：只在硬门放行之后才轮到它，所以量的是**增量**。
			postHitBlocked := false
			if !conflict {
				q := semanticEntry{Question: c.question()}
				entry := semanticEntry{Question: seed.question()}
				if scope := targetMismatchReasons(q, entry); len(scope) > 0 {
					postHitBlocked = true
					f.Reasons = scope
					if c.ExpectedL3Hit {
						report.TargetBlocked = append(report.TargetBlocked, f)
					} else {
						report.TargetCaughtN++
						if len(c.ChangedSlots) > 0 {
							report.TargetCaught = append(report.TargetCaught, f)
						}
					}
				}
			}
			// 两层都放过、并且标了 changed_slots 的负样本 = 仍然拦不住的变异。
			if !c.ExpectedL3Hit && !conflict && !postHitBlocked && len(c.ChangedSlots) > 0 {
				report.NegativeUnenforceAfterTarget++
				report.NegativeUnenforceAfter = append(report.NegativeUnenforceAfter, f)
			}
		}
	}
	report.RecallBlockedN = len(report.RecallBlocked)
	report.NegativeUnenforceN = len(report.NegativeUnenforceable)

	// Sentence-level signature collisions. Two rows with the same signature and
	// two different expected answers describe the same claim twice.
	index := map[string][]auditCase{}
	for _, c := range cases {
		sig := slotSignature(extractSlots(c.question() + "\n"))
		index[sig] = append(index[sig], c)
	}
	sigs := make([]string, 0, len(index))
	for sig := range index {
		sigs = append(sigs, sig)
	}
	sort.Strings(sigs)
	for _, sig := range sigs {
		group := index[sig]
		answers := map[string]struct{}{}
		for _, c := range group {
			answers[c.ExpectedAnswer] = struct{}{}
		}
		if len(group) < 2 || len(answers) < 2 {
			continue
		}
		peer := make([]string, 0, len(group))
		for _, c := range group {
			peer = append(peer, c.ID+" ["+c.Split+"/"+c.Phase+"] "+c.question())
		}
		report.SlotIdenticalGroups = append(report.SlotIdenticalGroups, auditFinding{
			Kind: "slot_identical_cross_intent", Signature: sig, PeerAnswers: peer,
			Split: group[0].Split, Category: group[0].Category,
		})
	}
	report.SlotIdenticalN = len(report.SlotIdenticalGroups)
	report.TargetBlockedN = len(report.TargetBlocked)

	// Rule impact: what happens if one rule is tightened to "one-sided".
	for _, kind := range []semanticSlotKind{slotQuantifier, slotCacheLayer, slotEntity, slotMagnitude, slotRate} {
		strict := map[semanticSlotKind]bool{kind: true}
		lostHits, newlyBlockedNegatives, newlyBlockedAll := 0, 0, 0
		for _, pair := range pairs {
			group := byPair[pair]
			var seed *auditCase
			for i := range group {
				if group[i].Phase == "seed" {
					seed = &group[i]
					break
				}
			}
			if seed == nil {
				continue
			}
			seedSlots := extractSlots(seed.question() + "\n")
			for i := range group {
				c := group[i]
				if c.Phase == "seed" {
					continue
				}
				slots := extractSlots(c.question() + "\n")
				base, _ := slotConflictWith(slots, seedSlots, nil)
				next, reasons := slotConflictWith(slots, seedSlots, strict)
				if next && !base {
					newlyBlockedAll++
					if c.ExpectedL3Hit {
						lostHits++
					} else if len(c.ChangedSlots) > 0 {
						newlyBlockedNegatives++
					}
					_ = reasons
				}
			}
		}
		report.RuleImpact[string(kind)] = map[string]int{
			"newly_blocked_expected_hits":  lostHits,
			"newly_blocked_hard_negatives": newlyBlockedNegatives,
			"newly_blocked_total":          newlyBlockedAll,
		}
	}

	for _, f := range report.RecallBlocked {
		t.Logf("[RECALL-BLOCKED] %s cat=%s split=%s reasons=%v q=%q seed=%q slots=%q seed_slots=%q",
			f.ID, f.Category, f.Split, f.Reasons, f.Question, f.Seed, f.Slots, f.SeedSlots)
	}
	for _, f := range report.NegativeUnenforceable {
		t.Logf("[NEG-UNENFORCEABLE] %s cat=%s split=%s q=%q seed=%q slots=%q seed_slots=%q",
			f.ID, f.Category, f.Split, f.Question, f.Seed, f.Slots, f.SeedSlots)
	}
	for _, g := range report.SlotIdenticalGroups {
		t.Logf("[SLOT-IDENTICAL-CROSS-INTENT] signature=%q", g.Signature)
		for _, p := range g.PeerAnswers {
			t.Logf("    %s", p)
		}
	}
	// 命中后复核的**价格**：这些是硬门已经放行、但复核会打回源的真改写。
	// 同一组数字等于「把 semanticTargetConsistencyRules 上移到命中前硬门」的召回
	// 代价（两层用的都是对称口径），所以要不要上移由这份清单决定，不由直觉决定。
	for _, f := range report.TargetBlocked {
		t.Logf("[TARGET-BLOCKED-POSITIVE] %s cat=%s split=%s scope=%v q=%q seed=%q",
			f.ID, f.Category, f.Split, f.Reasons, f.Question, f.Seed)
	}
	kinds := make([]string, 0, len(report.RuleImpact))
	for k := range report.RuleImpact {
		kinds = append(kinds, k)
	}
	sort.Strings(kinds)
	for _, k := range kinds {
		t.Logf("[RULE-IMPACT] %-12s %v", k, report.RuleImpact[k])
	}
	for _, f := range report.NegativeUnenforceAfter {
		t.Logf("[NEG-STILL-UNENFORCEABLE] %s cat=%s split=%s q=%q seed=%q",
			f.ID, f.Category, f.Split, f.Question, f.Seed)
	}
	t.Logf("SUMMARY rows=%d recall_blocked=%d negative_unenforceable=%d slot_identical_cross_intent=%d",
		report.DatasetRows, report.RecallBlockedN, report.NegativeUnenforceN, report.SlotIdenticalN)
	t.Logf("SUMMARY-POSTHIT expected_hits_blocked_by_target=%d negatives_caught_by_target=%d negatives_still_unenforceable=%d",
		report.TargetBlockedN, report.TargetCaughtN, report.NegativeUnenforceAfterTarget)

	// Engine invariant the corpus cannot waive: a sentence is never in conflict
	// with itself.
	for _, c := range cases {
		slots := extractSlots(c.question() + "\n")
		if conflict, reasons := slotConflictWith(slots, slots, nil); conflict {
			t.Errorf("self conflict for %s: %v %v", c.ID, slots, reasons)
		}
	}

	if out := os.Getenv("MAAS_GATEWAY_L3_AUDIT_OUT"); out != "" {
		blob, err := json.MarshalIndent(report, "", "  ")
		if err != nil {
			t.Fatalf("marshal report: %v", err)
		}
		if err := os.WriteFile(out, blob, 0o644); err != nil {
			t.Fatalf("write report: %v", err)
		}
		t.Logf("audit JSON -> %s", out)
	}
	_ = fmt.Sprint()
}
