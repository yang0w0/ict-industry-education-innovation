package cache

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestSemanticMessageTextKeepsDialogueBoundaries(t *testing.T) {
	raw := []byte(`[
		{"role":" SYSTEM ","content":" sys \n"},
		{"role":"developer","content":[{"type":"text","text":"d1"},{"type":"image_url","text":"hidden"},{"type":"text","text":"d2"}]},
		{"role":"user","content":" old question "},
		{"role":"assistant","content":" prior answer "},
		{"role":"tool","content":[{"type":"text","text":"tool1"},{"type":"text","text":"tool2"}]},
		{"role":"function","content":" function facts "},
		{"role":"user","content":" new \"Q\"🙂 "},
		{"role":"assistant","content":"not prior history"},
		{"role":"user","content":null}
	]`)
	want := semanticDialogue{Question: `new "Q"🙂`, Prompt: "sys\nd1d2",
		Evidence: "tool1tool2\nfunction facts", Session: "user:old question\nassistant:prior answer"}
	if got := semanticTexts(raw); got != want {
		t.Fatalf("question, scope, evidence or history changed: %+v", got)
	}
	// The dialogue must remain valid after the caller reuses the JSON buffer.
	got := semanticTexts(raw)
	for i := range raw {
		raw[i] = 'x'
	}
	if got != want {
		t.Fatal("decoded dialogue retained mutable input bytes")
	}
}

func TestSemanticMessageTextRejectsUnsupportedContent(t *testing.T) {
	for _, content := range []string{`null`, `42`, `{}`, `[]`,
		`[{"type":"image_url","text":"must not become question"}]`,
		`[{"type":"text","text":"partial"},"unsupported part"]`} {
		raw := []byte(`[{"role":"user","content":` + content + `}]`)
		if got := semanticTexts(raw); got != (semanticDialogue{}) {
			t.Fatalf("unsupported content %s became a retrieval question: %+v", content, got)
		}
	}
	for _, raw := range []string{`[{"role":"user","content":"broken"}`, `[{"role":4,"content":"invalid role"}]`,
		`[{"role":"system","content":"no user turn"}]`} {
		if got := semanticTexts([]byte(raw)); got != (semanticDialogue{}) {
			t.Fatalf("invalid dialogue produced retrieval text: %s %+v", raw, got)
		}
	}
}

func BenchmarkSemanticDialogueLongPrompt(b *testing.B) {
	raw, err := json.Marshal([]map[string]string{
		{"role": "system", "content": strings.Repeat("系统范围、版本与事实必须保留。", 1024)},
		{"role": "user", "content": "如何优化语义缓存？"},
	})
	if err != nil {
		b.Fatal(err)
	}
	b.ReportAllocs()
	b.SetBytes(int64(len(raw)))
	for b.Loop() {
		if got := semanticTexts(raw); got.Question != "如何优化语义缓存？" || got.Prompt == "" {
			b.Fatal("invalid dialogue")
		}
	}
}
