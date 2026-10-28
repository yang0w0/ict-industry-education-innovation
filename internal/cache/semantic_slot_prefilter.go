package cache

import "strings"

// Every target regex match requires one of these exact literals. The original
// regex still extracts all matches when a literal is present, preserving its
// ordering, overlap and capture semantics.
func semanticTargetCuePresent(text string, tail bool) bool {
	if tail {
		return strings.Contains(text, "是什么") || strings.Contains(text, "有哪些") ||
			strings.Contains(text, "是多少") || strings.Contains(text, "是哪些") ||
			strings.Contains(text, "有多少") || strings.Contains(text, "包括哪些") ||
			strings.Contains(text, "包含哪些") || strings.Contains(text, "分为哪些") ||
			strings.Contains(text, "分别是什么")
	}
	return strings.Contains(text, "主要") || strings.Contains(text, "核心") ||
		strings.Contains(text, "关键") || strings.Contains(text, "重要") ||
		strings.Contains(text, "常见") || strings.Contains(text, "典型") ||
		strings.Contains(text, "根本") || strings.Contains(text, "直接")
}
