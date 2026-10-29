package cache

import "strings"

// Remove only standalone conversational courtesy from model input. Raw
// questions still determine slots, targets, search identity and replay safety.
// Output instructions, quoted content and multiline input remain untouched.
func semanticModelQuestion(question string) string {
	if summary, ok := semanticSummaryRequest(question); ok {
		return summary.question()
	}
	return semanticCourtesyQuestion(question)
}

func semanticCourtesyQuestion(question string) string {
	if strings.ContainsAny(question, "\n\r`") {
		return question
	}
	for _, pair := range [][2]string{{"「", "」"}, {"『", "』"}, {"“", "”"}, {"‘", "’"}, {"《", "》"}, {"«", "»"}} {
		if strings.Count(question, pair[0]) != strings.Count(question, pair[1]) {
			return question
		}
	}
	if strings.Count(question, "\"")%2 != 0 || strings.Count(question, "'")%2 != 0 {
		return question
	}
	query := question
	for _, prefix := range []string{"请问一下，", "请问，", "请问一下,", "请问,"} {
		if strings.HasPrefix(query, prefix) {
			if body := strings.TrimSpace(strings.TrimPrefix(query, prefix)); body != "" {
				query = body
			}
			break
		}
	}
	for {
		changed := false
		for _, suffix := range []string{"谢谢。", "多谢。", "麻烦你了。", "感谢。", "辛苦了。", "拜托了。", "有劳。"} {
			if !strings.HasSuffix(query, suffix) {
				continue
			}
			body := strings.TrimSpace(strings.TrimSuffix(query, suffix))
			if strings.HasSuffix(body, "。") || strings.HasSuffix(body, "？") || strings.HasSuffix(body, "?") || strings.HasSuffix(body, "！") || strings.HasSuffix(body, "!") {
				query, changed = body, true
			}
			break
		}
		if !changed {
			return query
		}
	}
}
