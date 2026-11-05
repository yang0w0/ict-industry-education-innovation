package cache

import (
	"fmt"
	"reflect"
	"sort"
	"testing"
	"time"
)

func stage1IntersectionFixture(count int) (*semanticIndex, semanticEntry) {
	opts := DefaultStage1Options()
	opts.LocalBudget = 0
	index := newSemanticIndex(opts)
	entries := make([]semanticEntry, count)
	for i := range entries {
		entries[i] = semanticEntry{ID: fmt.Sprint(i), TenantScope: "tenant", Question: "解释语义缓存", Slots: map[string]string{"negation": "false", "quantity": fmt.Sprint(i)}}
	}
	index.load(entries)
	return index, entries[7]
}

func TestStage1IntersectionsPreservePlansAndIndex(t *testing.T) {
	index, q := stage1IntersectionFixture(100)
	for i := 0; i < 120; i++ {
		entry := q
		entry.ID = fmt.Sprint(i % 100)
		entry.TenantScope = []string{"tenant", "other"}[i%2]
		entry.Slots = map[string]string{"quantity": fmt.Sprint(i % 13)}
		if i%3 != 0 {
			entry.Slots["negation"] = []string{"true", "false", ""}[i%3]
		}
		index.add(entry)
		for _, polarity := range []string{"true", "false", ""} {
			q.Slots = map[string]string{"negation": polarity, "quantity": fmt.Sprint(i % 17)}
			got, want := index.plan(q), index.referenceIntersectionPlan(q)
			got.Elapsed, want.Elapsed = 0, 0
			if !reflect.DeepEqual(got, want) {
				t.Fatalf("plan changed on mutation %d: got %+v want %+v", i, got, want)
			}
			// Repeated lookups must not mutate shared postings or count metadata.
			again := index.plan(q)
			again.Elapsed = 0
			if !reflect.DeepEqual(got, again) {
				t.Fatal("lookup modified the shared index")
			}
		}
	}
}

func BenchmarkStage1FenceIntersections(b *testing.B) {
	index, q := stage1IntersectionFixture(2000)
	for _, legacy := range []bool{true, false} {
		b.Run(fmt.Sprintf("reference=%v", legacy), func(b *testing.B) {
			b.ReportAllocs()
			for i := 0; i < b.N; i++ {
				// Keep freshness independent of benchmark duration.
				index.refreshedAt = time.Now()
				if legacy {
					index.referenceIntersectionPlan(q)
				} else {
					index.plan(q)
				}
			}
		})
	}
}

func (x *semanticIndex) referenceIntersectionPlan(q semanticEntry) stage1Plan {
	start := time.Now()
	if x == nil || !x.opts.stage1Enabled() {
		return stage1Plan{Verdict: stage1Escalate, Reason: "stage1_disabled"}
	}
	x.mu.RLock()
	defer x.mu.RUnlock()
	if !x.ready || time.Since(x.refreshedAt) > x.opts.IndexRefresh {
		return stage1Plan{Verdict: stage1Escalate, Reason: "index_cold", Elapsed: time.Since(start)}
	}

	bucket := x.byFence[semanticFenceKey(q)]
	if len(bucket) == 0 {
		return stage1Plan{Verdict: stage1DefiniteMiss, Reason: "no_fence_entries", ReasonCode: semanticReasonNoFenceEntries, Elapsed: time.Since(start)}
	}

	// 槽位交集（需求 4 的零网络硬拒绝）。
	//
	// 查询侧一旦出现某个 oneSided / oneSidedQuery 槽位的取值 V，存活条目就**必须**
	// 也断言 V（证明见 semanticSlotMismatch 的三种口径）。因此「没有任何条目断言 V」
	// 就等于「所有条目都会被硬门拒掉」——这是一个可以在本地、在毫秒内、
	// 不碰网络地得到证明的结论。数字、日期、金额、单位、版本、实体、否定与
	// 缓存层级这几类硬拒绝全部走这条路径。
	restricted := bucket
	for _, kind := range stage1RestrictKindOrder {
		value, ok := q.Slots[kind]
		if !ok {
			continue
		}
		ids := x.bySlot[stage1SlotFingerprint(kind, value)]
		if len(ids) == 0 {
			code := x.emptySlotReason(restricted, q, kind, start)
			return stage1Plan{Verdict: stage1DefiniteMiss, Reason: semanticReasonNames[code], ReasonCode: code, Elapsed: time.Since(start)}
		}
		next := make(map[string]struct{}, len(ids))
		for id := range ids {
			if _, ok := restricted[id]; ok {
				next[id] = struct{}{}
			}
		}
		if len(next) == 0 {
			code := x.emptySlotReason(restricted, q, kind, start)
			return stage1Plan{Verdict: stage1DefiniteMiss, Reason: semanticReasonNames[code], ReasonCode: code, Elapsed: time.Since(start)}
		}
		restricted = next
		if x.opts.LocalBudget > 0 && time.Since(start) > x.opts.LocalBudget {
			return stage1Plan{Verdict: stage1Escalate, Reason: "local_budget", Elapsed: time.Since(start)}
		}
	}

	hits := make(map[string]struct{})
	for key := range stage1IndexKeys(q.Question + "\n" + q.Evidence) {
		ids := x.byKey[key]
		if len(ids) == 0 {
			continue
		}
		for id := range ids {
			if _, ok := restricted[id]; ok {
				hits[id] = struct{}{}
			}
		}
		if x.opts.LocalBudget > 0 && time.Since(start) > x.opts.LocalBudget {
			return stage1Plan{Verdict: stage1Escalate, Reason: "local_budget", Elapsed: time.Since(start)}
		}
	}
	if len(hits) == 0 {
		return stage1Plan{Verdict: stage1DefiniteMiss, Reason: "no_key_overlap", ReasonCode: semanticReasonNoKeyOverlap, Elapsed: time.Since(start)}
	}
	if x.opts.PostingFanout > 0 && len(hits) > x.opts.PostingFanout {
		return stage1Plan{Verdict: stage1Escalate, Reason: "too_broad", Elapsed: time.Since(start)}
	}

	keep := make([]string, 0, len(hits))
	var tally [semanticReasonCount]int
	for id := range hits {
		entry, ok := x.entries[id]
		if !ok {
			continue
		}
		switch semanticSlotMismatch(q.Slots, entry.slots) {
		case semanticSlotValueConflict:
			tally[semanticReasonSlotConflict]++
		case semanticSlotMissing:
			tally[semanticReasonMissingSlot]++
		case semanticSlotNegationConflict:
			tally[semanticReasonNegationConflict]++
		default:
			keep = append(keep, id)
		}
	}
	if len(keep) == 0 {
		code := dominantRejectReason(tally)
		return stage1Plan{Verdict: stage1DefiniteMiss, Reason: semanticReasonNames[code], ReasonCode: code, Elapsed: time.Since(start)}
	}
	// 候选顺序必须确定：map 迭代顺序随机，会污染可复现的对比实验。
	sort.Strings(keep)
	plan := stage1Plan{Verdict: stage1Candidates, CandidateIDs: keep}
	if len(keep) == 1 {
		entry := x.entries[keep[0]]
		plan.RerankDocument = &semanticEntry{ID: entry.id, Question: entry.question, Evidence: entry.evidence, TenantScope: q.TenantScope, ModelScope: q.ModelScope, RevisionScope: q.RevisionScope, KnowledgeScope: q.KnowledgeScope, ConstraintScope: q.ConstraintScope, ExtraScope: q.ExtraScope, PromptScope: q.PromptScope}
	}
	if x.opts.LocalBudget > 0 && time.Since(start) > x.opts.LocalBudget {
		return stage1Plan{Verdict: stage1Escalate, Reason: "local_budget", Elapsed: time.Since(start)}
	}
	plan.Elapsed = time.Since(start)
	return plan
}
