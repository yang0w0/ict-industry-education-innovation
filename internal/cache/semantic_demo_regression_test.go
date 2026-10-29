package cache

import (
	"context"
	"testing"
)

func TestSemanticDemoMediumRewrite(t *testing.T) {
	anchor := "高频问答第 22 题：请简要说明「装修报备的审批」的三个要点。"
	query := "第 22 题：「装修报备的审批」的三个要点是什么？"
	a, q := semanticEntry{Question: anchor}, semanticEntry{Question: query}
	if slotConflict(extractSlots(query), extractSlots(anchor)) || semanticTargetMismatch(q, a) {
		t.Fatal("equivalent quantified question was rejected")
	}
	service := newStage1CountingService(t)
	defer service.Close()
	store := newStage1FakeStore()
	orchestrator := newStage1TestCache(t, service, store)
	stage1Seed(t, orchestrator, anchor, "expected answer")
	if result := orchestrator.LookupSemantic(context.Background(), stage1TestInput("tenant-a", query)); !result.Hit {
		t.Fatalf("real retrieval and reranking rejected the rewrite: %+v", result)
	}
	for _, negative := range []string{
		"第 22 题：「装修报备的审批」的五个要点是什么？",
		"第 22 题：「装修报备的审批」的三个风险是什么？",
		"第 22 题：「装修报备的审批」的三个要点不是必须的吗？",
	} {
		if !slotConflict(extractSlots(negative), extractSlots(anchor)) && !semanticTargetMismatch(semanticEntry{Question: negative}, a) {
			t.Fatalf("unsafe rewrite accepted: %s", negative)
		}
		if result := orchestrator.LookupSemantic(context.Background(), stage1TestInput("tenant-a", negative)); result.Hit {
			t.Fatalf("retrieval replayed an unsafe answer: %s", negative)
		}
	}
}
