package cache

import (
	"context"
	"testing"
)

func TestSemanticWorkflowAdmissionSharesCapacityWithoutSharingDecisions(t *testing.T) {
	var admission semanticWorkflowAdmission
	query := semanticEntry{Question: "same", TenantScope: "tenant"}
	first, ok := admission.acquire(context.Background(), query, 2)
	if !ok {
		t.Fatal("first chain rejected")
	}
	shared, ok := admission.acquire(context.Background(), query, 2)
	if !ok {
		t.Fatal("identical waiter consumed another chain")
	}
	other := query
	other.Question = "other"
	second, ok := admission.acquire(context.Background(), other, 2)
	if !ok {
		t.Fatal("spare chain unavailable")
	}
	third := query
	third.Question = "third"
	if _, ok := admission.acquire(context.Background(), third, 2); ok {
		t.Fatal("unfinished chains exceeded configured bound")
	}
	first()
	first()
	if _, ok := admission.acquire(context.Background(), third, 2); ok {
		t.Fatal("shared waiter lost its reservation")
	}
	shared()
	last, ok := admission.acquire(context.Background(), third, 2)
	if !ok {
		t.Fatal("completed chain did not release capacity")
	}
	second()
	last()
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, ok := admission.acquire(ctx, query, 2); ok {
		t.Fatal("canceled query admitted")
	}
	if len(admission.owners) != 0 {
		t.Fatal("chain reservation leaked")
	}
}

func TestSemanticWorkflowAdmissionDoesNotShareAcrossFencesOrInputs(t *testing.T) {
	changes := []func(*semanticEntry){
		func(q *semanticEntry) { q.TenantScope = "other" }, func(q *semanticEntry) { q.ModelScope = "other" },
		func(q *semanticEntry) { q.RevisionScope = "other" }, func(q *semanticEntry) { q.KnowledgeScope = "other" },
		func(q *semanticEntry) { q.ConstraintScope = "other" }, func(q *semanticEntry) { q.ExtraScope = "other" },
		func(q *semanticEntry) { q.PromptScope = "other" }, func(q *semanticEntry) { q.Evidence = "other" }, func(q *semanticEntry) { q.Session = "other" },
	}
	for _, change := range changes {
		var admission semanticWorkflowAdmission
		query := semanticEntry{Question: "same"}
		release, ok := admission.acquire(context.Background(), query, 1)
		if !ok {
			t.Fatal("initial reservation failed")
		}
		other := query
		change(&other)
		if _, ok := admission.acquire(context.Background(), other, 1); ok {
			t.Fatal("different fence or evidence shared admission")
		}
		release()
	}
}
