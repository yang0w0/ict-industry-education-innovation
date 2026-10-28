package cache

import (
	"math/rand"
	"reflect"
	"strings"
	"testing"
)

func TestSemanticTargetPrefilterMatchesOriginalRegexes(t *testing.T) {
	texts := []string{
		"", "网关的 TTFT 阈值是 100ms 吗？", "关键机制是什么，主要区别有哪些？",
		"核心限制是多少？重要组件是哪些？常见错误有多少？",
		"典型机制包括哪些？根本区别包含哪些？直接成本分为哪些？",
		"机制有哪些方面？组件分别是什么？", "主要主要机制是什么是什么", "\xff主要机制\xfe是什么",
	}
	rng := rand.New(rand.NewSource(17))
	parts := []string{"主要", "核心", "关键", "重要", "常见", "典型", "根本", "直接", "机制", "组件", "错误", "区别", "是什么", "有哪些", "是多少", "是哪些", "有多少", "包括哪些", "包含哪些", "分为哪些", "有哪些方面", "分别是什么", "问题", "\n", "？"}
	for range 1000 {
		var text strings.Builder
		for range rng.Intn(12) {
			text.WriteString(parts[rng.Intn(len(parts))])
		}
		texts = append(texts, text.String())
	}
	for _, text := range texts {
		for _, tail := range []bool{false, true} {
			re := slotTargetCueRE
			if tail {
				re = slotTargetTailRE
			}
			want := re.FindAllStringSubmatch(text, -1)
			var got [][]string
			if semanticTargetCuePresent(text, tail) {
				got = re.FindAllStringSubmatch(text, -1)
			}
			if !reflect.DeepEqual(want, got) {
				t.Fatalf("target extraction changed for %q (tail=%v): %v / %v", text, tail, want, got)
			}
		}
	}
}

func BenchmarkSemanticSlotTargetAbsent(b *testing.B) {
	text := "请问网关的三级语义缓存需要比较哪些阈值来判断是否命中？"
	b.ReportAllocs()
	for b.Loop() {
		extractSlots(text)
	}
}
