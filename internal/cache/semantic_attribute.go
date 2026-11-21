package cache

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"regexp"
	"sort"
	"strings"
	"unicode"
	"unicode/utf8"
)

// SemanticAttributeOptions applies only to identified configuration facts.
// All other semantic lookups retain their existing score policy.
type SemanticAttributeOptions struct {
	Enabled                             bool
	EmbeddingFloor, RerankFloor, Margin float64
}

func (o SemanticAttributeOptions) valid() bool {
	return !o.Enabled || (o.EmbeddingFloor >= .75 && o.EmbeddingFloor <= .80 &&
		o.RerankFloor > 0 && o.RerankFloor <= 1 && o.Margin > 0 && o.Margin <= 1)
}

const (
	attributeTTL        = "cache.l2/default_ttl_seconds"
	attributeCapacity   = "cache.l1/max_entries"
	attributeDimensions = "embedding_vector/dimension"
	attributeReranker   = "reranker/max_candidates_per_request"
)

var (
	attributeOpening         = regexp.MustCompile(`^(?:想确认一下|请确认一下|请问一下|请问|(?:说到|对于|围绕|就|针对|关于|按)(?:当前(?:使用|这套服务)?|目前|这里(?:所采用|正在使用)?|这(?:套(?:服务|系统)|项服务))(?:的)?(?:配置值|配置|设置|参数)(?:而言)?)$`)
	attributeOverride        = regexp.MustCompile(`(?i)工单|临时|覆盖|改成|改为|改用|修改|变成|调整|设为|设置为|换成|重置|假设|假定|假如|如果|若是|以.{0,20}为准|生效后|(?:override|set to|suppose|instead of)`)
	attributeOtherAsk        = regexp.MustCompile(`(?i)分别|并且|以及|另外|为什么|怎么改|怎么设置|如何|对吗|是不是|是否|当前还剩|剩余|比较|区别|至少|最少|最小|平均|实际存了|已有|淘汰策略|输出格式|\b(?:minimum|remaining|actual|why)\b`)
	attributeRequest         = regexp.MustCompile(`(?i)多少|多久|多长|多大|什么时候|几(?:个|条|项|秒|维|分钟)|how many|how long`)
	attributeCacheL1         = regexp.MustCompile(`(?i)\bl1\b|一级|第一[层级]|进程内|进程里|进程本地|本进程|本地内存`)
	attributeCacheL2         = regexp.MustCompile(`(?i)\bl2\b|二级|第二[层级]|跨(?:副本|实例)|副本.{0,8}(?:共享|共用|共同使用)|共享.{0,5}缓存`)
	attributeCacheOther      = regexp.MustCompile(`(?i)\bl[34]\b|三级|四级|第三[层级]|第四[层级]|语义缓存|向量缓存|前缀缓存|kv缓存|浏览器缓存|cdn`)
	attributeTTLCue          = regexp.MustCompile(`(?i)有效|生命周期|生存|存活|留存|过期|失效|到期|保留.{0,8}(?:多久|多长|时间|时长)|(?:多久|多长).{0,8}(?:保留|清理|删除)|\bttl\b`)
	attributeTTLDefault      = regexp.MustCompile(`(?i)默认|\bttl\b`)
	attributeOtherTimeUnit   = regexp.MustCompile(`(?i)毫秒|微秒|纳秒|分钟|小时|几天|多少天|几周|多少周|\b(?:ms|minutes|hours|days)\b`)
	attributeDimension       = regexp.MustCompile(`(?i)维数|维度|多少维|几维|坐标(?:分量|个数|值)|多少(?:个)?坐标|几个坐标|向量长度|\b(?:dimensions?|dims)\b`)
	attributeVectorCount     = regexp.MustCompile(`(?i)(?:多少|几个)(?:个|条)?(?:嵌入)?向量[？?\s]*$|向量(?:的)?(?:条数|数量|总数)|(?:记录|条目|键)(?:数|数量|总数)`)
	attributeCandidateOutput = regexp.MustCompile(`(?i)返回|输出|结果|保留|截断|入选|top[ -]?k|最后|最终`)
	attributePerRequest      = regexp.MustCompile(`(?i)单次|一次|每次|单批|一批|每批|打分请求|调用|接口|候选列表|per request|per call`)
	attributeLayerLiteral    = regexp.MustCompile(`(?i)\bl[12]\b`)
)

// The answer replay can satisfy a request for a concise value. It must not
// reinterpret extra questions or representation instructions as courtesy.
func semanticAttributeCore(question string) (string, bool) {
	text := strings.TrimSpace(semanticCourtesyQuestion(question))
	if text == "" || strings.ContainsAny(text, "\r\n`\"'“”‘’「」『』《》;；{}[]") {
		return text, false
	}
	simple := true
	if index := strings.IndexAny(text, "?？"); index >= 0 {
		_, width := utf8.DecodeRuneInString(text[index:])
		suffix := strings.Trim(text[index+width:], " 。.!！\t")
		switch suffix {
		case "", "请直接给出这个配置值", "请用一句话回答", "请说明对应的数值",
			"只需回答这一项", "请围绕这个问题作答", "请给出简短说明", "我只需要了解这一配置":
		default:
			simple = false
		}
		text = text[:index]
	}
	for {
		i := strings.IndexAny(text, "，,")
		if i < 0 || !attributeOpening.MatchString(strings.TrimSpace(text[:i])) {
			break
		}
		_, width := utf8.DecodeRuneInString(text[i:])
		text = strings.TrimSpace(text[i+width:])
	}
	return strings.TrimSpace(text), simple
}

func semanticAttributeField(core string) string {
	if !attributeRequest.MatchString(core) {
		return ""
	}
	hasCache := semanticGuardCacheObjectRE.MatchString(core) || strings.Contains(core, "缓存")
	hasRerank := semanticFactRerankerRE.MatchString(core)
	hasVector := semanticFactVectorRE.MatchString(core)
	switch {
	case hasRerank && !hasCache && !hasVector && semanticFactCandidateRE.MatchString(core) &&
		semanticFactLimitRE.MatchString(core) && attributePerRequest.MatchString(core) &&
		!attributeCandidateOutput.MatchString(core):
		return attributeReranker
	case hasVector && !hasCache && !hasRerank && attributeDimension.MatchString(core) &&
		!attributeVectorCount.MatchString(core) && !semanticFactOtherVectorRE.MatchString(core):
		return attributeDimensions
	case hasCache && !hasVector && !hasRerank && !attributeCacheOther.MatchString(core):
		l1, l2 := attributeCacheL1.MatchString(core), attributeCacheL2.MatchString(core)
		if l2 && !l1 && attributeTTLCue.MatchString(core) && attributeTTLDefault.MatchString(core) && !attributeOtherTimeUnit.MatchString(core) &&
			!semanticFactLimitRE.MatchString(core) {
			return attributeTTL
		}
		if l1 && !l2 && semanticFactLimitRE.MatchString(core) && semanticFactRowRE.MatchString(core) &&
			!attributeTTLCue.MatchString(core) &&
			!strings.ContainsAny(core, "%％") && !strings.Contains(core, "字节") {
			return attributeCapacity
		}
	}
	return ""
}

func semanticAttributeSafe(question, core string) bool {
	if attributeOverride.MatchString(question) || attributeOtherAsk.MatchString(core) {
		return false
	}
	if strings.ContainsFunc(attributeLayerLiteral.ReplaceAllString(core, ""), unicode.IsNumber) {
		return false
	}
	slots := extractSemanticBaseSlots(core)
	if slots[string(slotNegation)] == "true" {
		return false
	}
	for _, kind := range []semanticSlotKind{slotAmount, slotPercent, slotDuration, slotQuantity,
		slotDate, slotClock, slotVersion, slotEndpoint, slotModel, slotProduct} {
		if slots[string(kind)] != "" {
			return false
		}
	}
	for key := range semanticGuardSlots(core) {
		if strings.HasPrefix(key, "claim:") {
			return false
		}
	}
	return true
}

// The fingerprint frames complete normalized context messages in order,
// including roles, tool IDs and the position of the sole user turn. It is
// computed before evidence clipping and before profile chunking.
func semanticAttributeDocument(messages []byte) string {
	var input []json.RawMessage
	if json.Unmarshal(messages, &input) != nil {
		return ""
	}
	framed := make([]json.RawMessage, 0, len(input))
	users := 0
	for _, message := range input {
		var parts map[string]json.RawMessage
		if json.Unmarshal(message, &parts) != nil {
			return ""
		}
		var role string
		if json.Unmarshal(parts["role"], &role) != nil {
			return ""
		}
		switch role {
		case "system", "developer", "tool", "function":
			framed = append(framed, message)
		case "user":
			var content string
			if len(parts) != 2 || json.Unmarshal(parts["content"], &content) != nil || content == "" {
				return ""
			}
			users++
			framed = append(framed, json.RawMessage(`null`))
		default:
			return ""
		}
	}
	if users != 1 || len(framed) <= 1 {
		return ""
	}
	doc, _ := json.Marshal(framed)
	digest := sha256.Sum256(doc)
	return hex.EncodeToString(digest[:])
}

func prepareSemanticAttribute(e *semanticEntry, in SemanticInput) bool {
	core, simple := semanticAttributeCore(e.Question)
	key := semanticAttributeField(core)
	if key == "" {
		// Recognizable value overrides and extra formatting must not fall
		// through to the older decision path for an attribute question.
		return !(attributeOverride.MatchString(e.Question) && (semanticFactRerankerRE.MatchString(e.Question) ||
			semanticFactVectorRE.MatchString(e.Question) || semanticGuardCacheObjectRE.MatchString(e.Question)))
	}
	if !simple || !semanticAttributeSafe(e.Question, core) {
		return false
	}
	if document := semanticAttributeDocument(in.NormalizedMessages); document != "" {
		e.AttributeKey, e.DocumentScope, e.AttributeQuestion = key, document, core
		return true
	}
	return false
}

func semanticAttributeMatches(query, entry semanticEntry) bool {
	return query.AttributeKey == "" || (query.AttributeKey == entry.AttributeKey &&
		query.DocumentScope != "" && query.DocumentScope == entry.DocumentScope)
}

func semanticAttributeAnswerHash(value []byte) string {
	var response struct {
		Choices []struct {
			Message struct {
				Content      string          `json:"content"`
				ToolCalls    json.RawMessage `json:"tool_calls"`
				FunctionCall json.RawMessage `json:"function_call"`
			} `json:"message"`
			Finish string `json:"finish_reason"`
		} `json:"choices"`
	}
	if json.Unmarshal(value, &response) == nil && len(response.Choices) == 1 {
		choice := response.Choices[0]
		if choice.Finish == "stop" && choice.Message.Content != "" &&
			len(choice.Message.ToolCalls) == 0 && len(choice.Message.FunctionCall) == 0 {
			return semanticEvidenceHash([]byte(strings.TrimSpace(choice.Message.Content)))
		}
	}
	return semanticEvidenceHash(value)
}

func (s *semanticCache) planSemanticLookup(q semanticEntry) stage1Plan {
	if q.AttributeKey != "" {
		// The attribute and document postings narrow the vector lookup.
		// The legacy planner's wording/slot gates are for untyped questions.
		return stage1Plan{Verdict: stage1Escalate, Reason: "attribute_lookup"}
	}
	return s.index.plan(q)
}

func semanticAttributeCandidates(q semanticEntry, vector []float64, items []semanticEntry, floor float64) []semanticCandidate {
	out := make([]semanticCandidate, 0, len(items))
	for _, entry := range items {
		if !sameSemanticFence(q, entry) || !semanticAttributeMatches(q, entry) {
			continue
		}
		if dense := semanticDenseScore(vector, entry); dense >= floor {
			out = append(out, semanticCandidate{entry: entry, semantic: dense})
		}
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].semantic == out[j].semantic {
			return out[i].entry.ID < out[j].entry.ID
		}
		return out[i].semantic > out[j].semantic
	})
	return out
}

func finalizeAttributeCandidates(candidates []semanticCandidate) {
	for i := range candidates {
		candidates[i].score = candidates[i].rerank
	}
	sort.SliceStable(candidates, func(i, j int) bool { return candidates[i].score > candidates[j].score })
}
