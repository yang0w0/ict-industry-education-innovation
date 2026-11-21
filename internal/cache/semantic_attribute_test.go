package cache

import (
	"encoding/json"
	"testing"
)

func TestSemanticAttributeFieldBoundaries(t *testing.T) {
	cases := []struct{ question, key string }{
		{"重排器单次请求允许的候选数量上限是多少？", attributeReranker},
		{"跨实例共享缓存里的数据默认多久到期？", attributeTTL},
		{"L1 缓存最多可以保留几条记录？", attributeCapacity},
		{"集合里嵌入向量的坐标个数配置为多少？", attributeDimensions},
		{"跨实例共享缓存的条目默认几分钟到期？", ""},
		{"重排接口一次最多返回多少条候选结果？", ""},
		{"本工单把 L2 缓存默认 TTL 临时改为 4000 秒，现在是多久？", ""},
		{"开发环境的跨副本共享缓存里条目默认多久到期？", ""},
		{"跨副本共享缓存默认多久到期？同时列出条目容量。", ""},
		{"跨副本共享缓存默认多久到期？请输出 JSON。", ""},
	}
	for _, tc := range cases {
		t.Run(tc.question, func(t *testing.T) {
			raw, _ := json.Marshal([]map[string]string{{"role": "system", "content": "default config"}, {"role": "user", "content": tc.question}})
			normalized, err := NormalizeMessages(raw)
			if err != nil {
				t.Fatal(err)
			}
			input := SemanticInput{NormalizedMessages: normalized}
			entry := semanticEntryFrom(input, "attribute-cpu", 32768)
			prepareSemanticAttribute(&entry, input)
			if entry.AttributeKey != tc.key {
				t.Fatalf("field=%q want %q", entry.AttributeKey, tc.key)
			}
		})
	}
}

func TestSemanticAttributeFingerprintsAndAnswers(t *testing.T) {
	message := func(tool, question, id string) []byte {
		raw, _ := json.Marshal([]map[string]string{
			{"role": "system", "content": "same instruction"},
			{"role": "tool", "content": tool, "tool_call_id": id},
			{"role": "user", "content": question},
		})
		normalized, err := NormalizeMessages(raw)
		if err != nil {
			t.Fatal(err)
		}
		return normalized
	}
	base := semanticAttributeDocument(message("ttl=100", "first phrasing", "config"))
	if base == "" || base != semanticAttributeDocument(message("ttl=100", "second phrasing", "config")) ||
		base == semanticAttributeDocument(message("ttl=200", "first phrasing", "config")) ||
		base == semanticAttributeDocument(message("ttl=100", "first phrasing", "other tool")) {
		t.Fatal("document fingerprint must isolate tool content and identity")
	}
	answerA := semanticAttributeAnswerHash([]byte(`{"id":"a","choices":[{"message":{"content":"100秒"},"finish_reason":"stop"}]}`))
	answerB := semanticAttributeAnswerHash([]byte(`{"id":"b","choices":[{"message":{"content":"100秒"},"finish_reason":"stop"}]}`))
	answerC := semanticAttributeAnswerHash([]byte(`{"id":"b","choices":[{"message":{"content":"200秒"},"finish_reason":"stop"}]}`))
	if answerA != answerB || answerA == answerC {
		t.Fatal("attribute answer identity must ignore completion IDs and retain value changes")
	}
}
