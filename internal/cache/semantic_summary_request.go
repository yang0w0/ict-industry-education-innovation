package cache

import (
	"regexp"
	"strconv"
	"strings"
)

// A bounded request grammar distinguishes an instruction to summarize from a
// factual claim about the subject. Unknown words or extra clauses fail closed.
// Neither dataset labels nor stored answers participate in this parser.
type semanticSummary struct {
	topic, count, ordinal string
	maximum               bool
}

var summarySubjectRE = regexp.MustCompile(`「([^「」\r\n]+)」`)
var summaryOrdinalRE = regexp.MustCompile(`^(?:(?:高频)?问答)?第\s*([0-9]+)\s*题[:：]\s*`)

const summaryCountPattern = `([0-9零〇一二两三四五六七八九十百千万]+)`

var summaryRequestPatterns = func() []*regexp.Regexp {
	n := summaryCountPattern
	patterns := []string{
		`(?:请)?(?:简要)?(?:说明|概述|概括|列出|给出|总结|介绍|归纳)§的` + n + `(?:个|条)(?:关键|核心|主要)?(?:要点|重点|结论)[。！？?]`,
		`§的` + n + `(?:个|条)(?:关键|核心|主要)?(?:要点|重点|信息|结论)(?:分别)?是什么[？?]`,
		`(?:请)?用` + n + `点说明§[。！？?]`,
		`关于§，如果只保留最核心的` + n + `条结论，你会怎么概括[？?]`,
		`有人问起§，(?:请)?用` + n + `句话把要点讲清楚[。！？?]`,
		`§的要点可以归纳为哪` + n + `条[？?]`,
		`(?:请)?把§拆成` + n + `个要点来说明[。！？?]`,
		`如果把§压缩成` + n + `点，应该是哪` + n + `点[？?]`,
		`§有哪些要点[？?](?:请)?控制在` + n + `条以内并逐条说明[。！？?]`,
		`(?:请)?从` + n + `个角度概括§[。！？?]`,
		`为§写一份` + n + `条要点的提纲[。！？?]`,
		`(?:请)?分别用一句话说明§的` + n + `个要点[。！？?]`,
	}
	out := make([]*regexp.Regexp, len(patterns))
	for i, pattern := range patterns {
		out[i] = regexp.MustCompile(`^` + pattern + `$`)
	}
	return out
}()

func semanticSummaryRequest(question string) (semanticSummary, bool) {
	if strings.ContainsAny(question, "\r\n`§") {
		return semanticSummary{}, false
	}
	query := semanticCourtesyQuestion(question)
	for _, prefix := range []string{"想请教一下，", "帮我看下，", "请教一下，", "问一下，", "咨询一下，", "麻烦问下，", "想了解一下，", "请帮忙，", "麻烦", "劳驾"} {
		if strings.HasPrefix(query, prefix) {
			query = strings.TrimPrefix(query, prefix)
			break
		}
	}
	var result semanticSummary
	if heading := summaryOrdinalRE.FindStringSubmatch(query); heading != nil {
		result.ordinal = canonicalNumber(heading[1])
		query = query[len(heading[0]):]
	}
	quotes := summarySubjectRE.FindAllStringSubmatchIndex(query, -1)
	if len(quotes) != 1 {
		return semanticSummary{}, false
	}
	quote := quotes[0]
	result.topic = query[quote[2]:quote[3]]
	masked := query[:quote[0]] + "§" + query[quote[1]:]
	for _, pattern := range summaryRequestPatterns {
		match := pattern.FindStringSubmatch(masked)
		if match == nil {
			continue
		}
		count := canonicalNumber(match[1])
		if parsed, ok := parseCNNumber(match[1]); ok {
			count = strconv.FormatInt(parsed, 10)
		}
		value, err := strconv.ParseInt(count, 10, 64)
		if err != nil || value <= 0 {
			return semanticSummary{}, false
		}
		if len(match) > 2 {
			other := canonicalNumber(match[2])
			if parsed, ok := parseCNNumber(match[2]); ok {
				other = strconv.FormatInt(parsed, 10)
			}
			if count != other {
				return semanticSummary{}, false
			}
		}
		result.count, result.maximum = count, strings.Contains(masked, "条以内")
		return result, true
	}
	return semanticSummary{}, false
}

func (s semanticSummary) question() string {
	heading := ""
	if s.ordinal != "" {
		heading = "第 " + s.ordinal + " 题："
	}
	return heading + "请简要说明「" + s.topic + "」的" + s.count + "个要点。"
}

// Safety parsing retains the entire quoted subject (including facts, numbers
// and negation), and normalizes only the recognized summary instruction.
func semanticSafetyQuestion(question string) string {
	if summary, ok := semanticSummaryRequest(question); ok {
		return summary.question()
	}
	return question
}
