package cache

import "testing"

func TestSemanticGuardDefaultStateIsSeparateFromFieldRename(t *testing.T) {
	query := "这个参数在 v3 中默认开启，对吗？"
	if !semanticClaimMismatch(query, "v3 里这个字段换名字了吗？") {
		t.Fatal("field rename cannot answer a default-state claim")
	}
	for _, state := range []string{"开启", "启用", "打开", "开着"} {
		if semanticClaimMismatch(query, "v3 这个参数默认"+state+"吗？") {
			t.Fatalf("equivalent enabled default %s was rejected", state)
		}
	}
	for _, state := range []string{"关闭", "禁用", "关掉", "关着"} {
		if !semanticClaimMismatch(query, "v3 这个参数默认"+state+"吗？") {
			t.Fatalf("opposite default %s was accepted", state)
		}
	}
	if got := semanticGuardSlots("v3 中这个参数默认是什么状态？")["claim:default_state"]; got != "" {
		t.Fatal("open default-state question asserted a value")
	}
}

func TestSemanticGuardStorageTierSeparatesArchiveFromHot(t *testing.T) {
	for _, tier := range []string{"温", "冷", "归档"} {
		if !semanticClaimMismatch("这些数据放在"+tier+"存储里，对吗？", "这些数据放在热存储里，对吗？") {
			t.Fatalf("different storage tier %s was accepted", tier)
		}
	}
	if semanticClaimMismatch("这些数据采用热存储吗？", "这些数据放在热存储里，对吗？") {
		t.Fatal("equal storage tiers were rejected")
	}
	if got := semanticGuardSlots("这些数据使用哪种存储？")["claim:storage_tier"]; got != "" {
		t.Fatal("open storage question asserted a tier")
	}
}

func TestSemanticClaimGuardMissStatusDoesNotMaskPredicatePolarity(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"未命中的请求不会被写进知识库，对吗？", "未命中的请求会被写进知识库，对吗？"},
		{"没有命中的响应不能被记录吗？", "没有命中的响应可以被记录。"},
		{"不命中的条目不会持久化吗？", "不命中的条目会持久化。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("negative subject masked opposite predicate: %q vs %q", tc.query, tc.entry)
		}
	}
	for _, tc := range []struct{ query, entry string }{
		{"未命中的请求会不会被写进知识库？", "未命中的请求会被写进知识库。"},
		{"未命中的请求是否会写入？", "未命中的请求会写入。"},
		{"没有命中的响应不会被记录吗？", "没有命中的响应不会被记录。"},
	} {
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("equivalent predicate or interrogative rejected: %q vs %q", tc.query, tc.entry)
		}
	}
}

func TestSemanticGuardChineseTiersUseExistingVocabulary(t *testing.T) {
	for _, value := range []string{"金牌", "银牌", "铜牌"} {
		if got := semanticGuardSlots("售后等级是" + value + "吗？")[string(slotTier)]; got != semanticTierNames[value] {
			t.Errorf("tier %s = %q", value, got)
		}
	}
	if !semanticClaimMismatch("售后等级是银牌吗？", "这个客户享受金牌支持。") {
		t.Fatal("different existing Chinese tiers must veto a hit")
	}
}

func TestSemanticClaimGuardRejectsDifferentValuesAndProperties(t *testing.T) {
	cases := []struct{ name, query, entry string }{
		{"amount roles", "退款金额上限是200元吗？", "企业账号要缴200元押金。"},
		{"new amount", "退费最多800美元吗？", "保证金是800美元。"},
		{"tier values", "该账号订阅的是专业版吗？", "这个租户用的是企业版套餐。"},
		{"new plans", "当前套餐是创业版吗？", "当前套餐是旗舰版。"},
		{"missing plan", "该账号订阅的是专业版吗？", "该客户享受金牌支持。"},
		{"risk values", "风险等级为低吗？", "该变更被判定为高风险。"},
		{"missing risk", "风险级别是中吗？", "改动发布到生产环境。"},
		{"environment values", "改动部署在测试环境吗？", "改动发布到线上环境。"},
		{"owner values", "这个模块由缓存组负责吗？", "这个模块由调度组负责。"},
		{"new teams", "维护团队为数据平台团队吗？", "这个模块由模型运行团队维护。"},
		{"tenant values", "orbit-27这个租户占用这份配额吗？", "配额属于租户 nova-42。"},
		{"tenant missing", "配额属于租户 orbit-27吗？", "该客户享受金牌支持。"},
		{"person values", "值班人是赵敏吗？", "值班人是王强。"},
		{"person roles", "今天的值班人是赵敏吗？", "这个发布单由赵敏审批。"},
		{"new people", "值班负责人为何雨晴吗？", "审批人为何雨晴。"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if !semanticClaimMismatch(tc.query, tc.entry) {
				t.Fatalf("unsafe claim accepted: %q vs %q; query=%v entry=%v", tc.query, tc.entry, semanticGuardSlots(tc.query), semanticGuardSlots(tc.entry))
			}
		})
	}
}

func TestSemanticClaimGuardPreservesExplicitEquivalentParaphrases(t *testing.T) {
	cases := []struct{ name, query, entry string }{
		{"amount aliases", "退费最多800美元吗？", "退款金额上限是800美元。"},
		{"deposit aliases", "开企业账号得先交200元保证金吗？", "开通企业账号要缴200元押金。"},
		{"plan aliases", "它买的是企业版吗？", "这个租户用的是企业版套餐。"},
		{"new plan", "该账号订阅的是旗舰版吗？", "当前套餐为旗舰版。"},
		{"risk aliases", "该变更被判定为高风险吗？", "这个变更的风险等级是高。"},
		{"environment aliases", "改动发布到线上环境了吗？", "这次变更上的是生产环境。"},
		{"owner aliases", "这个模块的owner是调度组吗？", "这个模块由调度组负责。"},
		{"new team", "维护团队为数据平台团队吗？", "模块由数据平台团队维护。"},
		{"tenant aliases", "该额度是给acme这个租户的吗？", "这个配额属于租户 acme。"},
		{"new tenant", "orbit-27租户占用这份配额吗？", "配额属于租户 orbit-27。"},
		{"oncall aliases", "当前oncall是王强吗？", "今天的值班人是王强。"},
		{"oncall grammar", "今晚值班的是王强吗？", "今天的值班人是王强。"},
		{"new person", "当前oncall为何雨晴吗？", "值班负责人是何雨晴。"},
		{"approval aliases", "上线单的批准人是赵敏吗？", "这个发布单由赵敏审批。"},
		{"new approver", "审批人为林景然吗？", "发布单由林景然批准。"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if semanticClaimMismatch(tc.query, tc.entry) {
				t.Fatalf("equivalent claim vetoed: %q vs %q; query=%v entry=%v", tc.query, tc.entry, semanticGuardSlots(tc.query), semanticGuardSlots(tc.entry))
			}
			if len(semanticGuardSlots(tc.query)) == 0 {
				t.Fatalf("paraphrase test must exercise an explicit guard: %q", tc.query)
			}
		})
	}
}

func TestSemanticClaimGuardDoesNotTreatTopicsAsValues(t *testing.T) {
	for _, query := range []string{
		"退款机制有哪些步骤？", "怎样缴纳押金？", "如何更换套餐？",
		"谁负责审批？", "值班流程如何安排？", "风险有哪些？",
		"怎样分配租户配额？", "现在加载的是第二版配置结构吗？", "访问向量库用的是第一版接口吗？",
	} {
		if len(semanticGuardSlots(query)) != 0 || semanticClaimMismatch(query, "值班人是林景然。") {
			t.Errorf("topic-only query acquired a claim: %q %v", query, semanticGuardSlots(query))
		}
	}
}

func TestSemanticClaimGuardDirectionIsConservative(t *testing.T) {
	if !semanticClaimMismatch("套餐为旗舰版吗？", "此账号已经开通。") {
		t.Fatal("an explicit unknown plan cannot reuse an entry without that property")
	}
	if semanticClaimMismatch("此账号已经开通吗？", "套餐为旗舰版。") {
		t.Fatal("an unrecognised query must not be forced to miss by extra entry claims")
	}
}

func TestSemanticClaimGuardInterrogativesAreNotAssertedValues(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"审批人是谁？", "审批人是林景然。"},
		{"值班人是哪位？", "值班人是何雨晴。"},
		{"套餐是什么版本？", "套餐为旗舰版。"},
	} {
		if slots := semanticGuardSlots(tc.query); len(slots) != 0 {
			t.Errorf("interrogative acquired asserted value: %q %v", tc.query, slots)
		}
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("interrogative forced a property miss: %q", tc.query)
		}
	}
}

func TestSemanticClaimGuardCouponAmountRolesGeneralize(t *testing.T) {
	query := "礼券最高能抵扣375元吗？"
	for _, alias := range []string{"优惠券", "代金券", "抵用券", "礼券"} {
		entry := alias + "的抵扣上限是375元。"
		if got := semanticGuardSlots(entry)["claim:amount_role"]; got != "coupon" {
			t.Errorf("coupon alias %q role=%q", alias, got)
		}
		if semanticClaimMismatch(query, entry) || slotConflict(extractSlots(query), extractSlots(entry)) {
			t.Errorf("same-valued coupon alias rejected: %q", entry)
		}
	}
	if !semanticClaimMismatch(query, "退款金额上限是375元。") {
		t.Fatal("same amount with a different monetary role must be rejected")
	}
	if !slotConflict(extractSlots(query), extractSlots("代金券最高能抵扣640元。")) {
		t.Fatal("a different coupon amount must still fail the existing amount gate")
	}
	if got := semanticGuardSlots("优惠券有哪些使用规则？"); len(got) != 0 {
		t.Fatalf("coupon topic without an amount is not an asserted monetary role: %v", got)
	}
}

func TestSemanticClaimGuardResponseSourceDistinguishesDelivery(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"shadow模式下命中会直接回放给用户，对吗？", "在shadow下用户拿到的还是原来的答案吧？"},
		{"离线模式会返回缓存答案吗？", "用户收到的是上游响应。"},
		{"会复用缓存结果吗？", "只记录命中统计。"},
		{"用户拿到原来的答案吗？", "命中后直接回放给客户端。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("different or missing explicit delivery source accepted: %q vs %q", tc.query, tc.entry)
		}
	}
}

func TestSemanticClaimGuardResponseSourcePreservesParaphrasesAndQuestions(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"enforce模式会回放给用户吗？", "enforce模式会复用缓存答案。"},
		{"用户拿到的还是原来的答案吗？", "用户收到回源答案。"},
		{"是否复用缓存结果？", "命中后直接回放。"},
		{"会不会直接回放给用户？", "命中时返回缓存响应。"},
		{"是不是返回缓存答案？", "结果会回放给客户端。"},
		{"用户收到上游答案吗？", "用户收到回源答案，不复用缓存答案。"},
	} {
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("equivalent explicit delivery source rejected: %q vs %q", tc.query, tc.entry)
		}
		if got := semanticGuardResponseSource(tc.query); got == "" {
			t.Errorf("question must exercise response source extraction: %q", tc.query)
		}
	}
}

func TestSemanticClaimGuardResponseSourceDoesNotInferNegatedOrAmbiguousDelivery(t *testing.T) {
	for _, text := range []string{
		"不会直接回放给用户。", "禁止复用缓存答案。", "用户拿到的不是原来的答案。",
		"原来的答案有什么字段？", "用户会收到回源答案还是缓存答案？", "shadow模式的作用是什么？",
	} {
		if got := semanticGuardResponseSource(text); got != "" {
			t.Errorf("negated/ambiguous/topic-only text acquired affirmative source %q: %q", got, text)
		}
	}
}

func TestSemanticClaimGuardAPIVersionsBindTheSameProperty(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"这个集合使用的是Qdrant v3接口，对吗？", "这个字段在v3中被改名了。"},
		{"请求使用v17接口吗？", "这个字段在v17中改名了。"},
		{"调用的是API v17吗？", "调用的是v21接口。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("different/missing API version property accepted: %q vs %q", tc.query, tc.entry)
		}
	}
	for _, tc := range []struct{ query, entry string }{
		{"请求使用v17接口吗？", "请求调用的是API v17。"},
		{"调用的是API v21吗？", "请求使用v21接口。"},
		{"schema使用v17吗？", "结构采用v17。"},
		{"字段在v21改名了吗？", "这个字段在v21中更新了。"},
	} {
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("equivalent or non-API version acquired a mismatch: %q vs %q", tc.query, tc.entry)
		}
	}
	if slots := semanticGuardSlots("接口如何调用？"); len(slots) != 0 {
		t.Fatalf("API topic without an explicit version must not add a claim: %v", slots)
	}
	if got := semanticGuardSlots("调用v17接口，schema使用v21。")["claim:api_version"]; got != "v17" {
		t.Fatalf("an unrelated clause polluted the API version: %q", got)
	}
}

func TestSemanticClaimGuardSchemaVersionDoesNotMeanFieldRename(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"当前配置schema是v3，对吗？", "这个字段在v3中被改名了。"},
		{"配置格式使用v17吗？", "v17修改了字段名。"},
		{"schema采用v21吗？", "配置结构采用v17。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("schema version reused a different version property: %q vs %q", tc.query, tc.entry)
		}
	}
	if semanticClaimMismatch("当前配置schema是v17吗？", "配置结构使用v17。") {
		t.Fatal("equivalent schema versions rejected")
	}
}

func TestSemanticClaimGuardPreReleaseEnvironment(t *testing.T) {
	for _, environment := range []string{"预发", "预发布", "预生产"} {
		query := "模型部署到了" + environment + "环境吗？"
		if !semanticClaimMismatch(query, "模型已经发布到生产环境。") {
			t.Errorf("%s must not reuse the production environment claim", environment)
		}
		if semanticClaimMismatch(query, "模型发布到"+environment+"环境。") {
			t.Errorf("identical %s environment rejected", environment)
		}
	}
}

func TestSemanticClaimGuardCacheLifecycleIsDifferentFromLocality(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"想向你请教：进程重启之后第一级缓存会丢吗？", "L1是进程内缓存，对吗？"},
		{"服务重新启动之后缓存会消失吗？", "缓存仅由单个服务进程使用。"},
		{"重启应用会清空L2吗？", "L2的作用域是整个集群。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("locality answered an explicit lifecycle question: %q vs %q", tc.query, tc.entry)
		}
	}
}

func TestSemanticClaimGuardCacheLifecyclePreservesEventParaphrases(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"进程重启之后第一级缓存会丢吗？", "重启网关会清空L1。"},
		{"服务重新启动之后缓存会消失吗？", "重启服务后缓存会丢失。"},
		{"重启应用会清空L2吗？", "L2在应用重新启动后会失效。"},
		{"restart之后cache会清除吗？", "重新启动后缓存会丢弃。"},
	} {
		if got := semanticGuardSlots(tc.query)["claim:cache_lifecycle"]; got != "restart" {
			t.Errorf("explicit lifecycle not captured: %q %q", tc.query, got)
		}
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("equivalent lifecycle question rejected: %q vs %q", tc.query, tc.entry)
		}
	}
	for _, text := range []string{"缓存的作用域是什么？", "重启服务有哪些步骤？", "重启后如何查询缓存？", "服务重启会丢失连接吗？"} {
		if got := semanticGuardSlots(text)["claim:cache_lifecycle"]; got != "" {
			t.Errorf("topic-only text acquired a lifecycle claim: %q %q", text, got)
		}
	}
}

func TestSemanticClaimGuardActiveModeIsDifferentFromConditionalBehaviour(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"希望得到明确回答：语义缓存当前是影子模式吗？", "希望得到明确回答：在shadow下用户拿到的还是原来的答案吧？请简洁作答。"},
		{"语义缓存目前采用强制模式吗？", "enforce模式会直接回放给用户。"},
		{"L3现在运行在shadow模式吗？", "L3现在运行在enforce模式。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("conditional behaviour or another mode answered the active-mode question: %q vs %q", tc.query, tc.entry)
		}
	}
}

func TestSemanticClaimGuardActiveModePreservesExplicitAliases(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"语义缓存当前是影子模式吗？", "L3现在跑在shadow模式。"},
		{"语义缓存目前采用强制模式吗？", "L3现在运行在enforce模式。"},
		{"cache当前是不是SHADOW模式？", "缓存目前使用影子模式。"},
	} {
		if got := semanticGuardSlots(tc.query)["claim:runtime_mode"]; got == "" {
			t.Errorf("explicit active mode was not captured: %q", tc.query)
		}
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("equivalent active mode rejected: %q vs %q", tc.query, tc.entry)
		}
	}
	for _, text := range []string{"shadow模式下用户响应来源是什么？", "enforce模式会直接回放给用户。", "语义缓存有哪些运行模式？", "这个字段目前是shadow模式。"} {
		if got := semanticGuardSlots(text)["claim:runtime_mode"]; got != "" {
			t.Errorf("conditional/topic/non-cache text acquired an active cache-mode claim: %q %q", text, got)
		}
	}
}

func TestSemanticClaimGuardVectorStorageIsDifferentFromCacheScope(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"L1 的向量存在 Qdrant 里，对吗？", "L1 是进程内缓存，对吗？"},
		{"第二级缓存的向量保存在 Milvus 吗？", "第二级缓存由整个集群共享。"},
		{"缓存使用 Redis 做向量存储吗？", "Redis 返回向量检索结果。"},
		{"缓存的向量库后端是 VectorLake-v7 吗？", "缓存的向量存在 Milvus 中。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("another property or backend answered the vector storage question: %q vs %q", tc.query, tc.entry)
		}
	}
}

func TestSemanticClaimGuardVectorStoragePreservesExplicitParaphrases(t *testing.T) {
	for _, tc := range []struct{ query, entry, backend string }{
		{"第三级缓存的向量落在 Qdrant 吗？", "L3 是用 Qdrant 做向量存储的吗？", "qdrant"},
		{"缓存的向量保存在 Milvus 吗？", "缓存采用 MILVUS 作为向量库。", "milvus"},
		{"缓存的向量库后端是 Redis 吗？", "缓存的向量存储在 REDIS 中。", "redis"},
		{"缓存的向量存在 VectorLake-v7 中吗？", "使用 VectorLake-v7 用于向量存储。", "vectorlake-v7"},
	} {
		if got := semanticGuardSlots(tc.query)["claim:vector_storage"]; got != tc.backend {
			t.Errorf("explicit vector backend not captured: %q got %q", tc.query, got)
		}
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("equivalent vector storage relation rejected: %q vs %q", tc.query, tc.entry)
		}
	}
	for _, text := range []string{"缓存的向量存在什么地方？", "向量存储有哪些策略？", "Qdrant 的向量检索速度如何？", "缓存进程内的向量是什么？"} {
		if got := semanticGuardSlots(text)["claim:vector_storage"]; got != "" {
			t.Errorf("an open question or topic acquired a backend claim: %q got %q", text, got)
		}
	}
}

func TestSemanticClaimGuardMissWriteIsDifferentFromSensitiveExclusion(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"没有命中时也会把这次请求存起来吗？", "命中敏感规则的请求会被排除在缓存之外吗？"},
		{"查询未命中后会存入缓存吗？", "敏感查询会绕过缓存。"},
		{"cache miss时会把响应缓存起来吗？", "命中后会把响应缓存起来。"},
		{"未命中的请求不会被写进知识库吗？", "未命中的请求会被写进知识库。"},
	} {
		if !semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("another write policy answered an explicit miss-trigger question: %q vs %q", tc.query, tc.entry)
		}
	}
}

func TestSemanticClaimGuardMissWritePreservesExplicitParaphrases(t *testing.T) {
	for _, tc := range []struct{ query, entry string }{
		{"没有命中时也会把这次请求存起来吗？", "未命中的请求会被写进知识库。"},
		{"查询没命中后会存入缓存吗？", "查询未命中时会保存到缓存。"},
		{"cache miss时会把响应缓存起来吗？", "未命中时会把响应存起来。"},
		{"未命中的请求会不会被写进知识库？", "没有命中时也会把这次请求存起来。"},
	} {
		if got := semanticGuardSlots(tc.query)["claim:cache_write_trigger"]; got != "miss" {
			t.Errorf("explicit miss/write relation not captured: %q got %q", tc.query, got)
		}
		if semanticClaimMismatch(tc.query, tc.entry) {
			t.Errorf("equivalent miss/write relation rejected: %q vs %q", tc.query, tc.entry)
		}
	}
}

func TestSemanticClaimGuardMissWriteRequiresOneConcreteClause(t *testing.T) {
	for _, text := range []string{
		"未命中率如何写入监控？",
		"未命中时会把日志存起来吗？",
		"搜索没有命中时会把文章写入索引吗？",
		"请求未命中时应该怎么办？",
		"没有命中时要怎么办？这次请求会存起来吗？",
		"命中敏感规则的请求会被排除在缓存之外吗？",
	} {
		if got := semanticGuardSlots(text)["claim:cache_write_trigger"]; got != "" {
			t.Errorf("topic, unrelated storage or separate clauses acquired a miss/write claim: %q got %q", text, got)
		}
	}
}
