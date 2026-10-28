package cache

import (
	"context"
	"testing"
)

func TestSemanticSummaryEquivalentRequests(t *testing.T) {
	anchor := "请简要说明「防火墙维护与日志审计」的七个要点。"
	want := "请简要说明「防火墙维护与日志审计」的7个要点。"
	queries := []string{
		anchor,
		"「防火墙维护与日志审计」的七个要点是什么？",
		"请概括「防火墙维护与日志审计」的七个关键要点。",
		"请用七点说明「防火墙维护与日志审计」。",
		"关于「防火墙维护与日志审计」，如果只保留最核心的七条结论，你会怎么概括？",
		"有人问起「防火墙维护与日志审计」，请用七句话把要点讲清楚。",
		"「防火墙维护与日志审计」的要点可以归纳为哪七条？",
		"请把「防火墙维护与日志审计」拆成七个要点来说明。",
		"如果把「防火墙维护与日志审计」压缩成七点，应该是哪七点？",
		"「防火墙维护与日志审计」有哪些要点？请控制在七条以内并逐条说明。",
		"请从七个角度概括「防火墙维护与日志审计」。",
		"为「防火墙维护与日志审计」写一份七条要点的提纲。",
		"「防火墙维护与日志审计」的七条关键信息是什么？",
		"请分别用一句话说明「防火墙维护与日志审计」的七个要点。",
	}
	service := newStage1CountingService(t)
	defer service.Close()
	o := newStage1TestCache(t, service, newStage1FakeStore())
	stage1Seed(t, o, anchor, "verified summary")
	for _, query := range queries {
		if got := semanticModelQuestion(query); got != want {
			t.Errorf("%q -> %q", query, got)
		}
		if semanticTargetMismatch(semanticEntry{Question: query}, semanticEntry{Question: anchor}) {
			t.Errorf("equivalent summary target rejected: %q", query)
		}
		if result := o.LookupSemantic(context.Background(), stage1TestInput("tenant-a", query)); !result.Hit || string(result.Entry.Value) != "verified summary" {
			t.Errorf("summary retrieval failed for %q: %+v", query, result)
		}
	}
}

func TestSemanticSummaryPreservesFactsAndUnknownConstraints(t *testing.T) {
	for _, query := range []string{
		"请简要说明「网络访问」的三个风险。",
		"请简要说明「网络访问」的三个要点。请输出 JSON。",
		"请简要说明「网络访问」的三个要点，不得提到日志。",
		"请不要说明「网络访问」的三个要点。",
		"如果把「网络访问」压缩成三点，应该是哪五点？",
		"请简要说明「网络访问」与「权限审核」的三个要点。",
		"请简要说明「网络访问\n仅限租户 a」的三个要点。",
		"日志原文：请简要说明「网络访问」的三个要点。",
		"请简要说明「网络访问」的零个要点。",
	} {
		if _, ok := semanticSummaryRequest(query); ok {
			t.Errorf("unknown or different request normalized: %q", query)
		}
	}
	seed := semanticEntry{Question: "请简要说明「退款上限是100元」的三个要点。"}
	if !semanticTargetMismatch(semanticEntry{Question: seed.Question + "请输出 JSON。"}, seed) {
		t.Fatal("an unknown added instruction reused the recognized summary")
	}
	for _, query := range []string{
		"关于「退款上限是200元」，如果只保留最核心的三条结论，你会怎么概括？",
		"关于「退款上限不是100元」，如果只保留最核心的三条结论，你会怎么概括？",
		"关于「退款上限是100元」，如果只保留最核心的五条结论，你会怎么概括？",
	} {
		if !semanticTargetMismatch(semanticEntry{Question: query}, seed) {
			t.Errorf("changed fact/count accepted: %q", query)
		}
	}
	maximum := semanticEntry{Question: "「退款上限是100元」有哪些要点？请控制在三条以内并逐条说明。"}
	if !semanticTargetMismatch(seed, maximum) {
		t.Fatal("at-most instruction does not guarantee an exact output count")
	}
	if semanticTargetMismatch(maximum, seed) {
		t.Fatal("an exact three-item summary satisfies an at-most-three request")
	}
}

func TestSemanticSummaryRetainsNumberedRequestScope(t *testing.T) {
	anchor := "高频问答第 42 题：请简要说明「边界网关的隔离策略」的六个要点。"
	query := "咨询一下，第 42 题：关于「边界网关的隔离策略」，如果只保留最核心的六条结论，你会怎么概括？谢谢。"
	if semanticModelQuestion(anchor) != semanticModelQuestion(query) {
		t.Fatal("equivalent numbered summary did not share model input")
	}
	if !semanticTargetMismatch(semanticEntry{Question: query}, semanticEntry{Question: "第 43 题：请简要说明「边界网关的隔离策略」的六个要点。"}) {
		t.Fatal("request ordinal was discarded")
	}
}
