package cache

// Explicit property guards supplement the existing typed values. Equal amounts
// or names do not prove equal claims: a deposit is not a refund limit, and the
// approver is not the on-call person. These rules inspect asserted values, never
// bare topic words, and do not replace embedding, reranking, or their thresholds.
//
// claim:<property> is directional: a query explicitly asserting a property must
// find that property with the same value in the candidate. Missing query claims
// impose no restriction. This deliberately loses recall when a true paraphrase
// asserts a value in a grammar these narrow rules do not recognise on the stored
// side; it does not make low-information questions automatically uncacheable.

import (
	"regexp"
	"strings"
	"unicode"
)

type semanticGuardRule struct {
	property string
	pattern  *regexp.Regexp
}

var semanticGuardRules = []semanticGuardRule{
	{"vector_storage", regexp.MustCompile(`向量(?:数据)?\s*(?:存在|存于|保存在|存放在|存储在|储存在|落在|放在)\s*([A-Za-z][A-Za-z0-9_.-]*)`)},
	{"vector_storage", regexp.MustCompile(`(?:用|使用|采用)\s*([A-Za-z][A-Za-z0-9_.-]*)\s*(?:做|作为|用于)\s*向量(?:存储|库)`)},
	{"vector_storage", regexp.MustCompile(`向量(?:存储|库)(?:后端)?\s*(?:是|为|采用|使用)\s*([A-Za-z][A-Za-z0-9_.-]*)`)},
	{"runtime_mode", regexp.MustCompile(`(?i)(?:当前|现在|目前)(?:正在)?(?:是不是|是否是|是|为|跑在|运行在|处于|采用|使用|配置为|设置为)\s*(shadow|影子|enforce|强制|正式)(?:模式)?`)},
	{"storage_tier", regexp.MustCompile(`(热|温|冷|归档)存储`)},
	{"default_state", regexp.MustCompile(`(?:默认|缺省)(?:为|是|会|处于)?\s*(开启|启用|打开|开着|关闭|禁用|关掉|关着)`)},
	{"plan", regexp.MustCompile(`(?:用的是|订阅的是|买的是|购买的是|采用的是|使用的是|选择的是|套餐是|套餐为|版本是|版本为|是|为|用)\s*([\p{Han}A-Za-z0-9_-]+?版)(?:套餐|服务|订阅)?`)},
	{"risk", regexp.MustCompile(`风险(?:等级|级别)?\s*(?:是|为|[:：])\s*(极高|极低|较高|较低|高|中|低)`)},
	{"risk", regexp.MustCompile(`(极高|极低|较高|较低|高|中|低)风险`)},
	{"environment", regexp.MustCompile(`(预发布|预发|预生产|生产|测试|开发|灰度|线上|线下)环境`)},
	{"owner_team", regexp.MustCompile(`(?:由|归|属于|owner\s*(?:是|为)|负责团队\s*(?:是|为)|责任团队\s*(?:是|为))\s*([\p{Han}A-Za-z0-9_-]+?(?:组|团队))`)},
	{"owner_team", regexp.MustCompile(`(?:owner|负责人|维护团队)\s*(?:是|为)\s*([\p{Han}A-Za-z0-9_-]+?(?:组|团队))`)},
	{"tenant", regexp.MustCompile(`租户\s+([A-Za-z0-9][A-Za-z0-9_.-]*)`)},
	{"tenant", regexp.MustCompile(`([A-Za-z0-9][A-Za-z0-9_.-]*)\s*(?:这个|该)?租户`)},
	{"oncall", regexp.MustCompile(`(?i)(?:值班(?:人|人员|负责人)?|值班的|oncall)\s*(?:是|为|由|[:：])\s*([\p{Han}A-Za-z][\p{Han}A-Za-z ._-]*?)(?:吗|对吗|吧|[?？。，,！!]|$)`)},
	{"approver", regexp.MustCompile(`(?:审批人|批准人|审批者|审核人)\s*(?:是|为|由|[:：])\s*([\p{Han}A-Za-z][\p{Han}A-Za-z ._-]*?)(?:吗|对吗|吧|[?？。，,！!]|$)`)},
	{"approver", regexp.MustCompile(`由\s*([\p{Han}A-Za-z][\p{Han}A-Za-z ._-]*?)\s*(?:审批|批准|审核)`)},
}

var semanticGuardAmountRE = regexp.MustCompile(`(?i)\d+(?:\.\d+)?\s*(?:元|块钱|人民币|美元|美金|欧元|日元|港币|usd|cny|rmb|eur|jpy|hkd|\$|＄|￥)`)

var semanticGuardCachedResponseRE = regexp.MustCompile(`直接回放|回放给(?:用户|客户端)|复用缓存(?:答案|结果|响应)|(?:返回|回放|复用)缓存(?:的)?(?:答案|结果|响应)`)
var semanticGuardCacheAnswerRE = regexp.MustCompile(`缓存(?:的)?(?:答案|结果|响应)`)
var semanticGuardOriginResponseRE = regexp.MustCompile(`(?:回源|上游)(?:的)?(?:答案|结果|响应)|(?:用户|客户端)(?:拿到|收到)(?:的)?(?:还是|是)?(?:原来|原始)(?:的)?答案|(?:返回|回送)(?:给(?:用户|客户端))?(?:的)?(?:原来|原始)(?:的)?答案`)
var semanticGuardAPIVersionRE = regexp.MustCompile(`(?i)\bv\s*\d+(?:\.\d+)*\b`)
var semanticGuardMissSubjectRE = regexp.MustCompile(`(?:未命中|没有命中|不命中)(?:的)?(?:请求|响应|结果|条目|记录|查询)`)
var semanticGuardRestartRE = regexp.MustCompile(`(?i)重启|重新启动|restart`)
var semanticGuardCacheObjectRE = regexp.MustCompile(`(?i)缓存|\bcache\b|\bl[1-4]\b`)
var semanticGuardCacheLossRE = regexp.MustCompile(`清空|清除|丢失|丢弃|丢|不见|消失|失效`)
var semanticGuardCacheMissEventRE = regexp.MustCompile(`(?i)(?:未命中|没有命中|不命中|没命中)(?:时|后|的(?:请求|查询|响应|结果)|也会|会)|\b(?:cache\s+)?miss\b`)
var semanticGuardCacheWriteRE = regexp.MustCompile(`(?i)(?:写入|写进|写到|存入|存进|保存到)\s*(?:缓存|知识库|l[1-4]\b)|(?:请求|查询|响应|结果|答案).*?(?:存起来|缓存起来)`)

// Only an explicit positive delivery claim establishes a response source.
// Negating cached delivery does not prove origin delivery. Existing negation
// parsing keeps “会不会/是否/是不是” interrogatives from becoming negatives.
// Mentioning both sources positively is ambiguous and adds no source guard.
func semanticGuardResponseSource(text string) string {
	cached, origin := false, false
	for _, clause := range strings.FieldsFunc(text, func(r rune) bool { return strings.ContainsRune("，,。；;！？!?\n", r) }) {
		if negationValue(strings.ToLower(clause)) == "true" || strings.Contains(clause, "禁止") {
			continue
		}
		cached = cached || semanticGuardCachedResponseRE.MatchString(clause)
		if strings.Contains(clause, "拿到") || strings.Contains(clause, "收到") {
			cached = cached || semanticGuardCacheAnswerRE.MatchString(clause)
		}
		origin = origin || semanticGuardOriginResponseRE.MatchString(clause)
	}
	if cached == origin {
		return ""
	}
	if cached {
		return "cache"
	}
	return "origin"
}

// semanticGuardSlots extracts transient claims from original question text.
// Nothing is persisted: old profiles are checked with the same rules as new
// ones, and the candidate/margin computation is left unchanged.
func semanticGuardSlots(text string) map[string]string {
	sets := make(map[string]map[string]struct{})
	add := func(key, value string) {
		value = strings.TrimSpace(value)
		if value == "" {
			return
		}
		if sets[key] == nil {
			sets[key] = make(map[string]struct{})
		}
		sets[key][value] = struct{}{}
	}
	// Chinese entries in semanticTierNames cannot reach classifyLatinToken.
	// Scan the already-defined Chinese values directly; do not add new tiers.
	for term, canonical := range semanticTierNames {
		if strings.IndexFunc(term, func(r rune) bool { return unicode.Is(unicode.Han, r) }) >= 0 && strings.Contains(text, term) {
			add(string(slotTier), canonical)
		}
	}
	for _, rule := range semanticGuardRules {
		if rule.property == "runtime_mode" && !semanticGuardCacheObjectRE.MatchString(text) {
			continue
		}
		if rule.property == "plan" && !strings.Contains(text, "套餐") && !strings.Contains(text, "订阅") && !strings.Contains(text, "账号") && !strings.Contains(text, "租户") && !strings.Contains(text, "买") {
			// “第二版配置结构” is a schema version, not a subscription plan.
			continue
		}
		for _, match := range rule.pattern.FindAllStringSubmatch(text, -1) {
			value := strings.TrimSpace(match[1])
			// An interrogative asks for a value; it does not assert one. Keep
			// open questions out of guards without excluding real names such as
			// 何雨晴 merely because they begin with 何.
			if value == "谁" || value == "何人" || strings.HasPrefix(value, "什么") || strings.HasPrefix(value, "哪") {
				continue
			}
			if rule.property == "environment" && value == "线上" {
				value = "生产"
			}
			if rule.property == "vector_storage" {
				// A vector's storage backend is not the cache's process scope.
				// Bind explicit storage relations, without a backend name list.
				value = strings.ToLower(value)
			}
			if rule.property == "runtime_mode" {
				// Selecting the active mode and describing behaviour under a mode
				// are different claims; conditional mentions add no active mode.
				if strings.EqualFold(value, "shadow") || value == "影子" {
					value = "shadow"
				} else {
					value = "enforce"
				}
			}
			if rule.property == "default_state" {
				switch value {
				case "开启", "启用", "打开", "开着":
					value = "on"
				default:
					value = "off"
				}
			}
			add("claim:"+rule.property, value)
		}
	}
	add("claim:response_source", semanticGuardResponseSource(text))
	// Bind amounts only inside a clause that actually states a monetary value.
	// Topic-only text such as “退款机制有哪些” creates no monetary claim.
	for _, clause := range strings.FieldsFunc(text, func(r rune) bool { return strings.ContainsRune("，,。；;！？!?\n", r) }) {
		// Writing an unanswered request after a miss is a different policy from
		// excluding sensitive requests. Require an event and a concrete write
		// relation in this clause; anonymous request wording needs no cache noun.
		if semanticGuardCacheMissEventRE.MatchString(clause) && semanticGuardCacheWriteRE.MatchString(clause) {
			add("claim:cache_write_trigger", "miss")
		}
		// Cache locality does not answer a question about its restart lifecycle.
		// Require the object, event and an explicit loss/invalidation effect in
		// the same clause; a bare cache/restart topic creates no extra claim.
		if semanticGuardCacheObjectRE.MatchString(clause) && semanticGuardRestartRE.MatchString(clause) && semanticGuardCacheLossRE.MatchString(clause) {
			add("claim:cache_lifecycle", "restart")
		}
		// A model/field/schema release and an API release can share the same
		// bare version. Bind it to API only when this clause names an API.
		if strings.Contains(clause, "接口") || containsSemanticTerm(strings.ToLower(clause), "api") {
			for _, version := range semanticGuardAPIVersionRE.FindAllString(clause, -1) {
				add("claim:api_version", canonicalVersion(version))
			}
		}
		if containsSemanticTerm(strings.ToLower(clause), "schema") || strings.Contains(clause, "结构") || strings.Contains(clause, "格式") || (strings.Contains(clause, "配置") && strings.Contains(clause, "版本")) {
			for _, version := range semanticGuardAPIVersionRE.FindAllString(clause, -1) {
				add("claim:schema_version", canonicalVersion(version))
			}
		}
		if !semanticGuardAmountRE.MatchString(clause) {
			continue
		}
		for _, role := range []struct {
			name  string
			words []string
		}{
			{"refund", []string{"退款", "退费", "退还"}},
			{"deposit", []string{"押金", "保证金"}},
			{"coupon", []string{"优惠券", "代金券", "抵用券", "礼券"}},
			{"invoice_fee", []string{"发票", "纸票", "工本费"}},
			{"penalty", []string{"违约", "赔偿", "赔付", "赔"}},
			{"overage_price", []string{"超额", "超量"}},
		} {
			for _, cue := range role.words {
				if strings.Contains(clause, cue) {
					add("claim:amount_role", role.name)
					break
				}
			}
		}
	}
	out := make(map[string]string, len(sets))
	for key, values := range sets {
		out[key] = joinSortedSet(values)
	}
	return out
}

// semanticClaimMismatch is a post-hit veto only. It neither drops competing
// candidates nor changes scores/margins, and never accepts a rejected hit.
func semanticClaimMismatch(queryText, entryText string) bool {
	// A negative status modifying a subject is not a negative predicate:
	// “未命中的请求会写入” and “未命中的请求不会写入” assert opposites.
	// Recheck transiently so profiles written with the old slots remain safe.
	qAssertion := semanticGuardMissSubjectRE.ReplaceAllString(queryText, "状态主体")
	eAssertion := semanticGuardMissSubjectRE.ReplaceAllString(entryText, "状态主体")
	if (qAssertion != queryText || eAssertion != entryText) && negationValue(strings.ToLower(qAssertion)) != negationValue(strings.ToLower(eAssertion)) {
		return true
	}
	query, entry := semanticGuardSlots(queryText), semanticGuardSlots(entryText)
	for key, value := range query {
		if !strings.HasPrefix(key, "claim:") && key != string(slotTier) {
			continue
		}
		other, found := entry[key]
		if !found || value != other {
			return true
		}
	}
	return false
}
