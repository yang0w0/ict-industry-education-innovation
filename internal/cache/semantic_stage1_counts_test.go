package cache

import (
	"fmt"
	"testing"
	"time"
)

func stage1FirstSlotEntry(id, fence, negation string, present bool) semanticEntry {
	slots := map[string]string{string(slotNegation): negation, string(slotUnit): "different-unit"}
	if present {
		slots[string(semanticSlotRules[0].kind)] = "other-value"
	}
	return semanticEntry{ID: id, TenantScope: fence, Question: "同一问题", Slots: slots}
}

func TestStage1FirstSlotCountsExactReasons(t *testing.T) {
	for _, test := range []struct {
		name             string
		present, missing int
	}{
		{"value_majority", 3, 1}, {"missing_majority", 1, 3}, {"tie", 2, 2}, {"all_missing", 0, 3}, {"all_values", 3, 0},
	} {
		t.Run(test.name, func(t *testing.T) {
			opts := DefaultStage1Options()
			opts.LocalBudget = 0
			x := newSemanticIndex(opts)
			for i := 0; i < test.present+test.missing; i++ {
				x.add(stage1FirstSlotEntry(fmt.Sprint(i), "tenant", "false", i < test.present))
			}
			// Neither another fence nor another polarity belongs to the tally.
			x.add(stage1FirstSlotEntry("other-fence", "other", "false", false))
			x.add(stage1FirstSlotEntry("other-polarity", "tenant", "true", false))
			q := stage1FirstSlotEntry("query", "tenant", "false", true)
			q.Slots[string(semanticSlotRules[0].kind)] = "query-value"
			x.ready, x.refreshedAt = true, time.Now()
			set := make(map[string]struct{})
			for id, entry := range x.entries {
				if entry.fence == semanticFenceKey(q) && entry.slots[string(slotNegation)] == "false" {
					set[id] = struct{}{}
				}
			}
			want := x.dominantSlotReason(set, q, time.Now())
			got := x.plan(q)
			if got.Verdict != stage1DefiniteMiss || got.ReasonCode != want {
				t.Fatalf("aggregate plan=%+v, exhaustive reason=%s", got, semanticReasonNames[want])
			}
		})
	}
}

func TestStage1FirstSlotCountsFollowIndexMutations(t *testing.T) {
	opts := DefaultStage1Options()
	opts.IndexMaxEntries = 2
	opts.LocalBudget = 0
	x := newSemanticIndex(opts)
	a := stage1FirstSlotEntry("a", "tenant", "false", true)
	b := stage1FirstSlotEntry("b", "tenant", "false", false)
	group := stage1FirstSlotGroup{semanticFenceKey(a), "false"}
	assertCounts := func(total, present int) {
		t.Helper()
		if got := x.firstSlots[group]; got != (stage1FirstSlotCounts{total, present}) {
			t.Fatalf("counts=%+v want total=%d present=%d", got, total, present)
		}
	}
	x.add(a)
	x.add(b)
	assertCounts(2, 1)
	// Replace the same ID without retaining its old presence count.
	a.Slots = map[string]string{string(slotNegation): "false"}
	x.add(a)
	assertCounts(2, 0)
	x.add(stage1FirstSlotEntry("c", "tenant", "false", true))
	assertCounts(2, 1)
	x.removeLocked("a")
	assertCounts(1, 1)
	x.load([]semanticEntry{b})
	assertCounts(1, 0)
	x.reset()
	assertCounts(0, 0)
	if len(x.firstSlots) != 0 {
		t.Fatal("reset retained count groups")
	}
}

func TestStage1FirstSlotCountsFallbackPreservesFullScan(t *testing.T) {
	opts := DefaultStage1Options()
	opts.LocalBudget = 0
	x := newSemanticIndex(opts)
	entry := stage1FirstSlotEntry("one", "tenant", "false", true)
	x.add(entry)
	q := stage1FirstSlotEntry("query", "tenant", "false", true)
	q.Slots[string(semanticSlotRules[0].kind)] = "query-value"
	set := map[string]struct{}{"one": {}}
	for _, kind := range []string{string(slotQuantity), string(slotNegation)} {
		if got, want := x.emptySlotReason(set, q, kind, time.Now()), x.dominantSlotReason(set, q, time.Now()); got != want {
			t.Fatalf("later restriction changed reason: got%d want%d", got, want)
		}
	}
	delete(q.Slots, string(slotNegation))
	if got, want := x.emptySlotReason(set, q, string(semanticSlotRules[0].kind), time.Now()), x.dominantSlotReason(set, q, time.Now()); got != want {
		t.Fatalf("missing negation changed reason: got%d want%d", got, want)
	}
}

func TestStage1FirstSlotCountsOwnImmutableSlots(t *testing.T) {
	x := newSemanticIndex(DefaultStage1Options())
	entry := stage1FirstSlotEntry("one", "tenant", "false", true)
	x.add(entry)
	delete(entry.Slots, string(semanticSlotRules[0].kind))
	entry.Slots[string(slotNegation)] = "true"
	stored := x.entries["one"]
	if stored.slots[string(slotNegation)] != "false" {
		t.Fatal("index retained mutable caller slots")
	}
	if _, present := stored.slots[string(semanticSlotRules[0].kind)]; !present {
		t.Fatal("indexed presence changed without an index update")
	}
	group := stage1FirstSlotGroup{stored.fence, "false"}
	if x.firstSlots[group] != (stage1FirstSlotCounts{1, 1}) {
		t.Fatal("count and owned slot snapshot disagree")
	}
}

func BenchmarkStage1EmptyFirstSlotReason(b *testing.B) {
	opts := DefaultStage1Options()
	opts.LocalBudget = 0
	x := newSemanticIndex(opts)
	for i := 0; i < 1500; i++ {
		x.add(stage1FirstSlotEntry(fmt.Sprint(i), "tenant", "false", true))
	}
	q := stage1FirstSlotEntry("query", "tenant", "false", true)
	q.Slots[string(semanticSlotRules[0].kind)] = "query-value"
	set := x.byFence[semanticFenceKey(q)]
	b.Run("aggregate", func(b *testing.B) {
		for b.Loop() {
			x.emptySlotReason(set, q, string(semanticSlotRules[0].kind), time.Now())
		}
	})
	b.Run("exhaustive", func(b *testing.B) {
		for b.Loop() {
			x.dominantSlotReason(set, q, time.Now())
		}
	})
}
