package api

import (
	"crypto/sha256"
	"strings"
	"sync"
	"testing"
	"time"

	"maas-smart-gateway/internal/prefix"
)

func TestAffinityFromKeyMatchesBodyLookup(t *testing.T) {
	dir := prefix.NewDirectory(prefix.Options{TTL: time.Minute, MaxInstancesPerPrefix: 16})
	p := newAffinityProvider(dir)
	body := []byte(`{"messages":[{"role":"system","content":"你是教学网关的系统提示，这段前缀足够长，用来覆盖短系统提示被放弃的规则。"},{"role":"user","content":"hello"}]}`)
	key := p.PrefixKey(body)
	if key == "" {
		t.Fatal("prefix key empty")
	}
	normMemo.Lock()
	memoized, ok := normMemo.prefixes[sha256.Sum256(body)]
	normMemo.Unlock()
	if !ok || memoized != key {
		t.Fatal("active request did not retain its prefix key")
	}
	dir.Observe(key, "mock-01")
	if got, want := p.AffinityFromKey("m", "mock-01", key), p.Affinity("m", "mock-01", body); got != want || got <= 0 {
		t.Fatalf("from-key=%v body=%v", got, want)
	}
	if p.AffinityFromKey("m", "missing", key) != 0 {
		t.Fatal("unknown instance must be 0")
	}
	forgetNormalizedMessages(body)
	normMemo.Lock()
	_, retained := normMemo.prefixes[sha256.Sum256(body)]
	normMemo.Unlock()
	if retained || p.PrefixKey(body) != key {
		t.Fatal("release must drop the key while allowing identical recomputation")
	}
	forgetNormalizedMessages(body)
}

func TestPrefixHashStaysParallelForDistinctBodies(t *testing.T) {
	dir := prefix.NewDirectory(prefix.Options{TTL: time.Minute, MaxInstancesPerPrefix: 8})
	p := newAffinityProvider(dir)
	bodies := [][]byte{
		[]byte(`{"messages":[{"role":"system","content":"alpha 系统提示需要足够长才能形成可共享前缀，否则哈希会是空串。"},{"role":"user","content":"q"}]}`),
		[]byte(`{"messages":[{"role":"system","content":"beta 系统提示需要足够长才能形成可共享前缀，否则哈希会是空串。"},{"role":"user","content":"q"}]}`),
		[]byte(`{"messages":[{"role":"system","content":"gamma 系统提示需要足够长才能形成可共享前缀，否则哈希会是空串。"},{"role":"user","content":"q"}]}`),
		[]byte(`{"messages":[{"role":"system","content":"delta 系统提示需要足够长才能形成可共享前缀，否则哈希会是空串。"},{"role":"user","content":"q"}]}`),
	}
	var wg sync.WaitGroup
	want := make([]string, len(bodies))
	for i, body := range bodies {
		want[i] = p.PrefixKey(body)
	}
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			body := bodies[i%len(bodies)]
			for range 20 {
				if p.PrefixKey(body) != want[i%len(bodies)] || p.Affinity("m", "mock-01", body) != 0 {
					t.Error("distinct bodies corrupted the prefix hash")
				}
				forgetNormalizedMessages(body)
			}
		}(i)
	}
	wg.Wait()
}

func BenchmarkPrefixKeySameRequest(b *testing.B) {
	body := []byte(`{"messages":[{"role":"system","content":"` + strings.Repeat("保持固定的系统前缀", 320) + `"},{"role":"user","content":"question"}]}`)
	p := newAffinityProvider(prefix.NewDirectory(prefix.Options{}))
	b.Cleanup(func() { forgetNormalizedMessages(body) })
	if p.PrefixKey(body) == "" {
		b.Fatal("expected shareable prefix")
	}
	b.Run("recompute", func(b *testing.B) {
		b.ReportAllocs()
		for b.Loop() {
			normalized, _ := normalizeMessages(body)
			prefix.ExtractPrefix(normalized)
		}
	})
	b.Run("reuse", func(b *testing.B) {
		b.ReportAllocs()
		for b.Loop() {
			p.PrefixKey(body)
		}
	})
}
