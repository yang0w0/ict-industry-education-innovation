package api

import (
	"bytes"
	"encoding/json"
	"math/rand"
	"testing"
)

func referenceSSEVisible(data []byte) bool {
	var payload struct {
		Choices []struct {
			Delta struct {
				Content json.RawMessage `json:"content"`
			} `json:"delta"`
		} `json:"choices"`
	}
	if json.Unmarshal(data, &payload) != nil {
		return false
	}
	for _, choice := range payload.Choices {
		c := bytes.TrimSpace(choice.Delta.Content)
		if len(c) > 2 && (c[0] == '"' || (c[0] == '[' && len(bytes.TrimSpace(c[1:len(c)-1])) > 0)) {
			return true
		}
	}
	return false
}

func TestSSEJSONVisibleMatchesDecoder(t *testing.T) {
	cases := []string{
		`null`, `[]`, `{}`, `{"choices":null}`, `{"choices":{}}`,
		`{"choices":[null,{"delta":{"content":"text"}}]}`,
		`{"choices":[{"delta":{"content":"text"}},false]}`,
		`{"choices":[{"delta":{"content":"text"}},{"delta":[]}]}`,
		`{"choices":[{"delta":{"content":"text"}},{"delta":{"content":false}}]}`,
		`{"Choices":[{"DELTA":{"CONTENT":"text"}}]}`,
		`{"choiceſ":[{"delta":{"content":"text"}}]}`,
		`{"cho\u0069ces":[{"delta":{"content":"text"}}]}`,
		`{"choices":[{"delta":{"content":"text"},"delta":null}]}`,
		`{"choices":[{"delta":{"content":"text"},"delta":{"role":"assistant"}}]}`,
		`{"choices":[{"delta":{"content":"text","content":""}}]}`,
		`{"choices":[{"delta":{"content":"text"}}],"choices":null}`,
		`{"choices":[{"delta":{"content":"text"}}],"Choices":[]}`,
		`{"choices":[{"delta":{"content":"\ud800"}}]}`,
		`{"choices":[{"delta":{"content":"text"}}],"ignored":{"bad":}}`,
	}
	rng := rand.New(rand.NewSource(42))
	values := []any{nil, "", "text", "中文", "\x00", 3, false, []any{}, []any{nil}, map[string]any{"text": "ignored"}}
	for i := 0; i < 2000; i++ {
		choices := make([]any, rng.Intn(5))
		for j := range choices {
			if rng.Intn(4) == 0 {
				choices[j] = values[rng.Intn(len(values))]
			} else {
				delta := values[rng.Intn(len(values))]
				if rng.Intn(2) == 0 {
					delta = map[string]any{"content": delta, "role": "assistant"}
				}
				choices[j] = map[string]any{"delta": delta, "index": j}
			}
		}
		data, err := json.Marshal(map[string]any{"choices": choices, "id": "chunk", "metadata": values[rng.Intn(len(values))]})
		if err != nil {
			t.Fatal(err)
		}
		cases = append(cases, string(data))
	}
	for _, data := range cases {
		frame := []byte("data: " + data + "\n\n")
		if got, want := sseFrameHasVisibleContent(frame), referenceSSEVisible([]byte(data)); got != want {
			t.Fatalf("visible=%v want=%v for %s", got, want, data)
		}
	}
}

func BenchmarkSSEJSONDecode(b *testing.B) {
	data := []byte(`{"id":"chunk","choices":[{"index":0,"delta":{"content":"中文输出"}}],"model":"model","created":1}`)
	for _, tc := range []struct {
		name string
		fn   func([]byte) bool
	}{
		{"reference", referenceSSEVisible},
		{"fast", func(data []byte) bool {
			if !json.Valid(data) {
				return false
			}
			visible, handled := sseJSONVisibleContent(data)
			if !handled {
				return referenceSSEVisible(data)
			}
			return visible
		}},
	} {
		b.Run(tc.name, func(b *testing.B) {
			b.ReportAllocs()
			for b.Loop() {
				tc.fn(data)
			}
		})
	}
}
