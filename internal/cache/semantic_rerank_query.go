package cache

import (
	"strings"
	"unicode/utf8"
)

// semanticRerankQuery removes only an explicitly delimited question preamble.
// Retrieval, slot checks and answer validation continue to use the raw question.
// Output instructions, quoted material and the question body stay intact.
func semanticRerankQuery(question string) string {
	question = semanticModelQuestion(question)
	if strings.ContainsAny(question, "\n\r`\"'“”‘’「」『』《》«»") {
		return question
	}
	query := question
	for {
		separator := strings.IndexAny(query, "：:")
		if separator < 0 {
			return query
		}
		_, width := utf8.DecodeRuneInString(query[separator:])
		prefix, body := query[:separator], query[separator+width:]
		if strings.TrimSpace(body) == "" {
			return query
		}
		switch strings.TrimSpace(prefix) {
		case "请问", "请问一下", "我想了解", "我想了解一下", "想了解", "想了解一下",
			"我想请教", "想向你请教", "我想向你请教", "有个问题想请教", "我有个问题想请教",
			"请帮我确认", "帮我确认", "我需要确认一件事", "请看下面的问题", "关于这个问题", "麻烦核实":
			query = strings.TrimSpace(body)
		default:
			return query
		}
	}
}
