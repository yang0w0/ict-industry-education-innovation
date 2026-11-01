package cache

import (
	"context"
	"testing"
)

// Uses the native profile writer rather than hashing a hand-built entry alone.
func TestSemanticProfileExtraScopeWritesCoexist(t *testing.T) {
	o, _ := recordIdentityCache(t)
	first := stage1TestInput("tenant-a", "如何配置日志级别？")
	first.Extra = map[string]string{"model_max_context": "32768"}
	second := first
	second.Extra = map[string]string{"model_max_context": "16384"}
	for _, task := range []semanticTask{
		{in: first, value: []byte("answer for first scope"), contentType: "application/json"},
		{in: second, value: []byte("answer for second scope"), contentType: "application/json"},
	} {
		o.semantic.profile(context.Background(), task)
	}
	entries, err := o.semantic.store.(*stage1FakeStore).Load(context.Background(), 8)
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) != 2 {
		t.Fatalf("two extra scopes must retain two native profiles, got %d: %+v", len(entries), entries)
	}
}
