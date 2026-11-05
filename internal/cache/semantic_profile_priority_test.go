package cache

import (
	"context"
	"reflect"
	"testing"
	"time"
)

func profilePriorityTestCache(t *testing.T) (*semanticCache, *stage1CountingService, *stage1FakeStore) {
	t.Helper()
	service, store := newStage1CountingService(t), newStage1FakeStore()
	t.Cleanup(service.Close)
	o := newStage1TestCache(t, service, store, func(opts *SemanticOptions) {
		disabled := false
		opts.Stage1.Enabled = &disabled
		opts.QueryBudget = 45 * time.Millisecond
		opts.Tuning.MaxConcurrentQueries = 2
	})
	return o.semantic, service, store
}

func startProfilePriorityTestWorker(t *testing.T, cache *semanticCache) (context.CancelFunc, <-chan struct{}) {
	t.Helper()
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() { defer close(done); cache.run(ctx) }()
	t.Cleanup(func() { cancel(); awaitSemanticFlightDone(t, done) })
	return cancel, done
}

func TestSemanticProfilePriorityDefersFullCapacityAndPreservesStoredTasks(t *testing.T) {
	cache, service, store := profilePriorityTestCache(t)
	cache.opts.Tuning.MaxConcurrentQueries = 3
	cache.sem = make(chan struct{}, cache.opts.Tuning.MaxConcurrentQueries)
	release, admitted := cache.admitStage2(context.Background())
	if !admitted {
		t.Fatal("first query was not admitted")
	}
	defer func() {
		if release != nil {
			release()
		}
	}()
	secondRelease, secondAdmitted := cache.admitStage2(context.Background())
	if !secondAdmitted {
		t.Fatal("second query was not admitted")
	}
	defer secondRelease()
	inputs := []SemanticInput{stage1TestInput("tenant-a", "解释L3缓存"), stage1TestInput("tenant-a", "解释L2缓存")}
	answers := [][]byte{[]byte("first answer"), []byte("second answer")}
	for i := range inputs {
		cache.enqueue(inputs[i], answers[i], "application/json")
	}
	_, _ = startProfilePriorityTestWorker(t, cache)
	waitSemanticFlightTest(t, func() bool { return len(cache.queue) == 1 })
	// Retain the active query through several existing-budget polling periods.
	time.Sleep(3 * cache.opts.QueryBudget)
	if embed, _ := service.calls(); embed != 0 || cache.stores.Load() != 0 || cache.dropped.Load() != 0 {
		t.Fatal("queued profile ran or was dropped while a query was active")
	}
	release()
	release = nil
	waitSemanticFlightTest(t, func() bool { return cache.stores.Load() == 2 })
	if embed, _ := service.calls(); embed != 2 || cache.dropped.Load() != 0 {
		t.Fatal("idle worker lost queued tasks")
	}
	store.mu.Lock()
	defer store.mu.Unlock()
	if len(store.items) != 2 {
		t.Fatal("background storage changed entry count")
	}
	for i, input := range inputs {
		base := semanticEntryFrom(input, cache.opts.KnowledgeRevision, cache.opts.ContextWindowTokens)
		entries := semanticProfileEntries(base, cache.opts.ChunkTokens, cache.opts.ChunkOverlapTokens)
		if len(entries) != 1 {
			t.Fatal("unexpected fixture profile chunks")
		}
		entry := entries[0]
		entry.Value, entry.ContentType = answers[i], "application/json"
		entry.ID = semanticID(entry)
		got, ok := store.items[entry.ID]
		if !ok || got.Question != entry.Question || got.Evidence != entry.Evidence || !sameSemanticFence(got, entry) || !reflect.DeepEqual(got.Value, entry.Value) || got.ContentType != entry.ContentType || !reflect.DeepEqual(got.Vector, []float64{1, 0, 0}) {
			t.Fatalf("priority changed profile ID/model input/storage: %+v", got)
		}
	}
}

func waitProfileIdleForTest(cache *semanticCache, ctx context.Context) bool {
	release, ok := cache.acquireProfileWork(ctx)
	if ok {
		release()
	}
	return ok
}

func TestSemanticProfilePriorityShutdownCancelsWaitingImmediately(t *testing.T) {
	cache, service, _ := profilePriorityTestCache(t)
	// A long existing interval proves shutdown does not wait for the timer.
	cache.opts.QueryBudget = time.Hour
	release, admitted := cache.admitStage2(context.Background())
	if !admitted {
		t.Fatal("query was not admitted")
	}
	defer release()
	cache.enqueue(stage1TestInput("tenant-a", "解释L3缓存"), []byte("answer"), "application/json")
	cancel, done := startProfilePriorityTestWorker(t, cache)
	waitSemanticFlightTest(t, func() bool { return len(cache.queue) == 0 })
	cancel()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("shutdown waited for the profile polling interval")
	}
	if embed, _ := service.calls(); embed != 0 || cache.stores.Load() != 0 {
		t.Fatal("shutdown started deferred profile")
	}
}

func TestSemanticProfilePriorityIdleIsImmediateAndCanceledIsRejected(t *testing.T) {
	cache := &semanticCache{opts: SemanticOptions{QueryBudget: time.Hour}, sem: make(chan struct{}, 1)}
	if !waitProfileIdleForTest(cache, context.Background()) {
		t.Fatal("idle worker was rejected")
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if waitProfileIdleForTest(cache, ctx) {
		t.Fatal("canceled idle worker started profiling")
	}
}

func TestSemanticProfilePriorityQuietWindowRestartsAndDrainsWithoutPerTaskDelay(t *testing.T) {
	cache, _, _ := profilePriorityTestCache(t)
	release, admitted := cache.admitStage2(context.Background())
	if !admitted {
		t.Fatal("query was not admitted")
	}
	if cache.stage2LastActivity.Load() == 0 {
		t.Fatal("admission did not record query activity")
	}
	release()
	first := cache.stage2LastActivity.Load()
	if delay := cache.profileIdleDelay(); delay <= 0 || delay > cache.opts.QueryBudget {
		t.Fatalf("completed query did not start a bounded quiet window: %v", delay)
	}
	time.Sleep(cache.opts.QueryBudget / 2)
	secondRelease, admitted := cache.admitStage2(context.Background())
	if !admitted {
		t.Fatal("profile quiet window blocked query admission")
	}
	secondRelease()
	if cache.stage2LastActivity.Load() <= first {
		t.Fatal("later query did not restart quiet window")
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	if !waitProfileIdleForTest(cache, ctx) || cache.profileIdleDelay() > 0 {
		t.Fatal("worker did not wait through continuous quiet window")
	}
	last := cache.stage2LastActivity.Load()
	for range 10 {
		if cache.profileIdleDelay() > 0 || !waitProfileIdleForTest(cache, ctx) {
			t.Fatal("already quiet worker imposed a delay for each queued task")
		}
	}
	if cache.stage2LastActivity.Load() != last {
		t.Fatal("background profile affected query activity")
	}
	cache.reset()
	if cache.stage2LastActivity.Load() != 0 || cache.profileIdleDelay() != 0 {
		t.Fatal("reset retained query quiet-window state")
	}
}

func TestSemanticProfilePriorityShutdownCancelsQuietWindow(t *testing.T) {
	cache, _, _ := profilePriorityTestCache(t)
	cache.opts.QueryBudget = time.Hour
	release, admitted := cache.admitStage2(context.Background())
	if !admitted {
		t.Fatal("query was not admitted")
	}
	release()
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan bool, 1)
	go func() { done <- waitProfileIdleForTest(cache, ctx) }()
	cancel()
	select {
	case allowed := <-done:
		if allowed {
			t.Fatal("canceled quiet window allowed profiling")
		}
	case <-time.After(time.Second):
		t.Fatal("quiet-window cancellation waited for timer")
	}
}

func TestSemanticProfilePriorityRefreshContinuesWhileTaskWaits(t *testing.T) {
	service, store := newStage1CountingService(t), newStage1FakeStore()
	t.Cleanup(service.Close)
	cache := newStage1TestCache(t, service, store, func(opts *SemanticOptions) {
		opts.QueryBudget = time.Hour
		opts.Stage1.IndexRefresh = 20 * time.Millisecond
	}).semantic
	release, admitted := cache.admitStage2(context.Background())
	if !admitted {
		t.Fatal("query admission rejected")
	}
	defer release()
	cancel, done := startProfilePriorityTestWorker(t, cache)
	cache.queue <- semanticTask{in: stage1TestInput("tenant-a", "刷新时保留后台画像任务"), value: []byte("answer")}
	deadline := time.Now().Add(time.Second)
	for {
		_, _, loaded := store.counts()
		if loaded >= 2 {
			break
		}
		if time.Now().After(deadline) {
			t.Fatal("profile wait blocked scheduled index refresh")
		}
		time.Sleep(time.Millisecond)
	}
	if embedded, _ := service.calls(); embedded != 0 {
		t.Fatal("active query allowed background embedding")
	}
	cancel()
	awaitSemanticFlightDone(t, done)
}
