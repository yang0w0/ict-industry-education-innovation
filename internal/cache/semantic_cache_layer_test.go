package cache

import (
	"context"
	"fmt"
	"reflect"
	"testing"
)

func TestSemanticCacheLayerOrdinalAliases(t *testing.T) {
	for i, numeral := range []string{"一", "二", "三", "四"} {
		t.Run(numeral, func(t *testing.T) {
			want := map[string]string{"cache_layer": fmt.Sprintf("l%d", i+1), "negation": "false"}
			for _, text := range []string{"第" + numeral + "层缓存", "第" + numeral + "级缓存", fmt.Sprintf("L%d 缓存", i+1)} {
				if got := extractSlots(text); !reflect.DeepEqual(got, want) {
					t.Fatalf("%q: got %+v, want %+v without an ordinal quantity/unit", text, got, want)
				}
			}
		})
	}
}

func TestSemanticCacheLayerOrdinalConflicts(t *testing.T) {
	for _, query := range []string{"第一层缓存", "第二层缓存", "第三层缓存", "第四层缓存"} {
		for _, profile := range []string{"第一级缓存", "第二级缓存", "第三级缓存", "第四级缓存"} {
			q, p := extractSlots(query), extractSlots(profile)
			want := semanticSlotMatch
			if q["cache_layer"] != p["cache_layer"] {
				want = semanticSlotValueConflict
			}
			if got := semanticSlotMismatch(q, p); got != want {
				t.Errorf("query=%q profile=%q: mismatch=%d, want %d", query, profile, got, want)
			}
		}
	}
	for _, tc := range []struct {
		name, query, profile string
		want                 int
	}{
		{"query_requires_layer", "第二层缓存", "缓存", semanticSlotMissing},
		{"query_can_omit_layer", "缓存", "第二层缓存", semanticSlotMatch},
		{"neither_specifies_layer", "缓存", "缓存", semanticSlotMatch},
		{"shared_alias", "第二层共享缓存", "跨副本缓存", semanticSlotMatch},
		{"local_alias", "第一层缓存", "进程内缓存", semanticSlotMatch},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := semanticSlotMismatch(extractSlots(tc.query), extractSlots(tc.profile)); got != tc.want {
				t.Fatalf("mismatch=%d, want %d", got, tc.want)
			}
		})
	}
}

func TestSemanticCacheLayerOrdinalKeepsTierAndOrder(t *testing.T) {
	for _, text := range []string{"二级审批", "两道审批"} {
		got := extractSlots(text)
		if got["tier"] != "二级" || got["cache_layer"] != "" || got["quantity"] != "" {
			t.Fatalf("approval tier must remain separate: %q -> %+v", text, got)
		}
	}
	query := extractSlots("先第一层缓存再第二层缓存")
	alias := extractSlots("先第一级缓存再第二级缓存")
	reverse := extractSlots("先第二层缓存再第一层缓存")
	if query["layer_order"] != "l1>l2" || reverse["layer_order"] != "l2>l1" {
		t.Fatalf("layer order was lost: query=%+v reverse=%+v", query, reverse)
	}
	if semanticSlotMismatch(query, alias) != semanticSlotMatch || semanticSlotMismatch(query, reverse) != semanticSlotValueConflict {
		t.Fatalf("ordinal aliases must preserve order conflicts: query=%+v alias=%+v reverse=%+v", query, alias, reverse)
	}
}

func TestSemanticLookupRejectsOrdinalCacheLayerWrongReuse(t *testing.T) {
	// Keep the actual failed pair: shared-cache lifetime cannot reuse a local-cache capacity answer.
	query := "想请教一下，就配置本身而言，默认情况下，第二层共享缓存中的键值对多久之后会被清掉？烦请解释一下。辛苦解答一下。"
	profile := "想请教一下，说到这个配置项，进程内的本地缓存最多能装下多少条记录？烦请解释一下。辛苦解答一下。"
	svc := newStage1CountingService(t)
	defer svc.Close()
	store := newStage1FakeStore()
	o := newStage1TestCache(t, svc, store)
	stage1Seed(t, o, profile, "local-cache-capacity-answer")
	result := o.LookupSemantic(context.Background(), stage1TestInput("tenant-a", query))
	if result.Hit {
		t.Fatalf("shared-cache lifetime reused local-cache capacity: %+v", result)
	}
	stats := o.Stats().Semantic
	if stats.Rejections["slot_conflict"] != 1 || stats.Stage.Stage1DefiniteMiss != 1 || stats.Stage.Stage2Runs != 0 {
		t.Fatalf("must reject the layer conflict in stage1: %+v", stats)
	}
	if embed, rerank := svc.calls(); embed != 0 || rerank != 0 {
		t.Fatalf("layer rejection must precede network work: embed=%d rerank=%d", embed, rerank)
	}
	if search, narrow, _ := store.counts(); search != 0 || narrow != 0 {
		t.Fatalf("layer rejection must precede vector search: search=%d narrow=%d", search, narrow)
	}
}

func TestSemanticLookupAcceptsOrdinalCacheLayerAliases(t *testing.T) {
	for _, numeral := range []string{"一", "二", "三", "四"} {
		t.Run(numeral, func(t *testing.T) {
			svc := newStage1CountingService(t)
			defer svc.Close()
			store := newStage1FakeStore()
			o := newStage1TestCache(t, svc, store)
			stage1Seed(t, o, "第"+numeral+"级缓存的有效期是多少？", "cache-lifetime-answer")
			result := o.LookupSemantic(context.Background(), stage1TestInput("tenant-a", "第"+numeral+"层缓存的有效期是多少？"))
			if !result.Hit || result.Entry == nil || string(result.Entry.Value) != "cache-lifetime-answer" {
				t.Fatalf("equivalent ordinal aliases must still hit: %+v", result)
			}
		})
	}
}
