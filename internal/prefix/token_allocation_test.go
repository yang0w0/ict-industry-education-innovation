//go:build ignore

package prefix

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestMessageTokenEstimatePreservesUnicodeWithoutCopy(t *testing.T) {
	for _, content := range []string{strings.Repeat("a", 16384), strings.Repeat("中文🙂", 4096), "\xffa\xe4\xb8\xad\xc0\x80"} {
		m := message{Content: json.RawMessage(content)}
		cjk, other := 0, 0
		for _, r := range content {
			if r > 0x2E80 {
				cjk++
			} else {
				other++
			}
		}
		want := cjk + other/4 + 4
		if got := estimateMessageTokens(m); got != want {
			t.Fatalf("token geometry changed: got %d want %d", got, want)
		}
		if allocs := testing.AllocsPerRun(20, func() { estimateMessageTokens(m) }); allocs != 0 {
			t.Fatalf("prefix estimate copied the full message: allocations=%v", allocs)
		}
	}
}

var benchmarkMessageTokenSink int

func BenchmarkMessageTokenEstimate(b *testing.B) {
	m := message{Content: json.RawMessage(strings.Repeat("prefix 中文 token ", 512))}
	b.ReportAllocs()
	for b.Loop() {
		benchmarkMessageTokenSink = estimateMessageTokens(m)
	}
}
