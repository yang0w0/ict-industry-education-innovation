package cache

import (
	"context"
	"strings"
	"testing"
	"time"
)

func TestBindSyncBudgetDoesNotExtendCallerDeadline(t *testing.T) {
	parent, cancel := context.WithTimeout(context.Background(), 5*time.Millisecond)
	defer cancel()
	got, stop := bindSyncBudget(parent, 20*time.Millisecond)
	defer stop()
	deadline, ok := got.Deadline()
	parentDeadline, _ := parent.Deadline()
	if !ok || !deadline.Equal(parentDeadline) {
		t.Fatal("existing caller deadline must stay in force")
	}
	fresh, stopFresh := bindSyncBudget(context.Background(), 20*time.Millisecond)
	defer stopFresh()
	if _, ok := fresh.Deadline(); !ok {
		t.Fatal("undeadlined lookup must receive the sync budget")
	}
	untouched, stopUntouched := bindSyncBudget(context.Background(), 0)
	defer stopUntouched()
	if _, ok := untouched.Deadline(); ok {
		t.Fatal("zero sync budget must not add a deadline")
	}
}

func TestMissConversionKeepsFencesAndSkipsUnsafeRows(t *testing.T) {
	corpus := strings.Join([]string{
		`{"messages":[{"role":"user","content":"训练问题一"}],"model":"mock","model_revision":"v1","count":4,"tail":true,"cacheable":true,"fence":"ok","answer":"{\"ok\":1}"}`,
		`{"messages":[{"role":"user","content":"只出现一次"}],"model":"mock","count":1,"tail":true,"fence":"ok","answer":"no"}`,
		`{"messages":[{"role":"user","content":"新问题"}],"model":"mock","count":9,"tail":true,"reason":"new","answer":"no"}`,
		`{"messages":[{"role":"user","content":"还没建索引"}],"model":"mock","count":9,"tail":true,"indexed":false,"answer":"no"}`,
		`{"messages":[{"role":"user","content":"查询忙"}],"model":"mock","count":9,"tail":true,"reason":"busy_skip","answer":"no"}`,
		`{"messages":[{"role":"user","content":"围栏拒绝"}],"model":"mock","count":9,"tail":true,"fence":"slot_conflict","answer":"no"}`,
		`{"messages":[{"role":"user","content":"温度不为零"}],"model":"mock","count":9,"tail":true,"fence":"ok","temperature":0.7,"answer":"no"}`,
	}, "\n")
	plan, err := ConvertMissCorpus([]byte(corpus), MissConversionOptions{MinRepeats: 3, TailOnly: true, Policy: DefaultPolicy()})
	if err != nil {
		t.Fatal(err)
	}
	if plan.Stats.Preheated != 1 || plan.Stats.SkippedRare != 1 || plan.Stats.SkippedNew != 1 ||
		plan.Stats.SkippedUnindexed != 1 || plan.Stats.SkippedBusy != 1 || plan.Stats.SkippedFence != 2 {
		t.Fatalf("classification changed: %+v", plan.Stats)
	}
	if strings.Contains(string(plan.Preheat[0].NormalizedMessages), "api_key") {
		t.Fatal("preheat must not invent credentials")
	}
}
