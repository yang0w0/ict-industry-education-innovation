package cache

import (
	"container/list"
	"context"
	"crypto/sha256"
	"errors"
	"math"
	"sync"
	"time"
)

// semanticEmbeddingFlights shares exact model inputs and keeps bounded completed
// vectors. It never retains question text or answers; lookup still searches the
// current vector store and applies all acceptance gates.
type semanticEmbeddingFlights struct {
	mu         sync.Mutex
	generation uint64
	flights    map[[sha256.Size]byte]*semanticEmbeddingFlight
	entries    map[[sha256.Size]byte]*list.Element
	order      *list.List
}

type semanticEmbeddingMemoEntry struct {
	key       [sha256.Size]byte
	vector    []float64
	expiresAt time.Time
}

type semanticEmbeddingWaiter struct{ ctx context.Context }

type semanticEmbeddingFlight struct {
	done    chan struct{}
	cancel  context.CancelFunc
	waiters map[*semanticEmbeddingWaiter]struct{}
	vector  []float64
	err     error
}

func (f *semanticEmbeddingFlights) epoch() uint64 {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.generation
}

func (f *semanticEmbeddingFlights) cached(opts SemanticOptions, query semanticEntry) bool {
	if opts.TTL <= 0 || opts.ProfileQueueCapacity <= 0 {
		return false
	}
	key := semanticEmbeddingFlightKey(opts.Embedding, query)
	f.mu.Lock()
	defer f.mu.Unlock()
	element := f.entries[key]
	return element != nil && time.Now().Before(element.Value.(semanticEmbeddingMemoEntry).expiresAt)
}

func (f *semanticEmbeddingFlights) remember(ctx context.Context, opts SemanticOptions, query semanticEntry, vector []float64, generation uint64) {
	if ctx.Err() != nil || opts.TTL <= 0 || opts.ProfileQueueCapacity <= 0 || !validSemanticEmbeddingVector(vector) {
		return
	}
	key := semanticEmbeddingFlightKey(opts.Embedding, query)
	f.mu.Lock()
	defer f.mu.Unlock()
	if ctx.Err() == nil && generation == f.generation {
		f.storeLocked(key, vector, opts)
	}
}

func (f *semanticEmbeddingFlights) run(ctx context.Context, opts SemanticOptions, query semanticEntry, admission ...semanticDependencyAdmission) ([]float64, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	query.Question = semanticModelQuestion(query.Question)
	budget := opts.QueryBudget
	if opts.Embedding.Timeout > 0 && (budget <= 0 || opts.Embedding.Timeout < budget) {
		budget = opts.Embedding.Timeout
	}
	if opts.ProfileQueueCapacity <= 0 || budget <= 0 {
		return directSemanticEmbedding(ctx, opts.Embedding, query.Question, admission...)
	}
	key := semanticEmbeddingFlightKey(opts.Embedding, query)
	f.mu.Lock()
	if opts.TTL > 0 {
		if element := f.entries[key]; element != nil {
			entry := element.Value.(semanticEmbeddingMemoEntry)
			if time.Now().Before(entry.expiresAt) {
				f.order.MoveToFront(element)
				vector := append([]float64(nil), entry.vector...)
				f.mu.Unlock()
				if err := ctx.Err(); err != nil {
					return nil, err
				}
				return vector, nil
			}
			f.order.Remove(element)
			delete(f.entries, key)
		}
	}
	call := f.flights[key]
	if call == nil && len(f.flights) >= opts.ProfileQueueCapacity {
		f.mu.Unlock()
		return directSemanticEmbedding(ctx, opts.Embedding, query.Question, admission...)
	}
	var workCtx context.Context
	generation := f.generation
	if call == nil {
		var cancel context.CancelFunc
		workCtx, cancel = context.WithTimeout(context.WithoutCancel(ctx), budget)
		call = &semanticEmbeddingFlight{done: make(chan struct{}), cancel: cancel, waiters: make(map[*semanticEmbeddingWaiter]struct{})}
		if f.flights == nil {
			f.flights = make(map[[sha256.Size]byte]*semanticEmbeddingFlight)
		}
		f.flights[key] = call
	}
	waiter := &semanticEmbeddingWaiter{ctx: ctx}
	call.waiters[waiter] = struct{}{}
	f.mu.Unlock()
	if workCtx != nil {
		go f.work(workCtx, opts, query.Question, key, generation, call, admission...)
	}
	defer f.leave(key, call, waiter)
	select {
	case <-ctx.Done():
		return nil, ctx.Err()
	case <-call.done:
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		if call.err != nil {
			return nil, call.err
		}
		return append([]float64(nil), call.vector...), nil
	}
}

func (f *semanticEmbeddingFlights) work(ctx context.Context, opts SemanticOptions, question string, key [sha256.Size]byte, generation uint64, call *semanticEmbeddingFlight, admission ...semanticDependencyAdmission) {
	defer call.cancel()
	vector, err := directSemanticEmbedding(ctx, opts.Embedding, question, admission...)
	f.mu.Lock()
	err = semanticSharedBudgetError(ctx, err, opts.QueryBudget, opts.Embedding.Timeout)
	if generation != f.generation {
		err = context.Canceled
	}
	if f.flights[key] == call {
		delete(f.flights, key)
		live := false
		for waiter := range call.waiters {
			live = live || waiter.ctx.Err() == nil
		}
		if live && err == nil && ctx.Err() == nil && opts.TTL > 0 {
			f.storeLocked(key, vector, opts)
		}
	}
	if err == nil {
		call.vector = vector
	}
	call.err = err
	close(call.done)
	f.mu.Unlock()
}

func (f *semanticEmbeddingFlights) storeLocked(key [sha256.Size]byte, vector []float64, opts SemanticOptions) {
	if f.entries == nil {
		f.entries = make(map[[sha256.Size]byte]*list.Element)
		f.order = list.New()
	}
	entry := semanticEmbeddingMemoEntry{key: key, vector: append([]float64(nil), vector...), expiresAt: time.Now().Add(opts.TTL)}
	if element := f.entries[key]; element != nil {
		element.Value = entry
		f.order.MoveToFront(element)
	} else {
		f.entries[key] = f.order.PushFront(entry)
	}
	for len(f.entries) > opts.ProfileQueueCapacity {
		oldest := f.order.Back()
		delete(f.entries, oldest.Value.(semanticEmbeddingMemoEntry).key)
		f.order.Remove(oldest)
	}
}

func (f *semanticEmbeddingFlights) leave(key [sha256.Size]byte, call *semanticEmbeddingFlight, waiter *semanticEmbeddingWaiter) {
	f.mu.Lock()
	defer f.mu.Unlock()
	delete(call.waiters, waiter)
	if len(call.waiters) == 0 {
		if f.flights[key] == call {
			delete(f.flights, key)
		}
		call.cancel()
	}
}

func (f *semanticEmbeddingFlights) clear() {
	f.mu.Lock()
	f.generation++
	for _, call := range f.flights {
		call.cancel()
	}
	f.flights = nil
	f.entries, f.order = nil, nil
	f.mu.Unlock()
}

func directSemanticEmbedding(ctx context.Context, service SemanticServiceOptions, question string, admission ...semanticDependencyAdmission) ([]float64, error) {
	release, err := acquireSemanticDependency(ctx, admission)
	if err != nil {
		return nil, err
	}
	defer release()
	vector, err := embed(ctx, service, question)
	if err != nil {
		return nil, err
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if !validSemanticEmbeddingVector(vector) {
		return nil, errors.New("embedding 响应缺少有限向量")
	}
	return vector, nil
}

func validSemanticEmbeddingVector(vector []float64) bool {
	if len(vector) == 0 {
		return false
	}
	for _, value := range vector {
		if math.IsNaN(value) || math.IsInf(value, 0) {
			return false
		}
	}
	return true
}

func semanticEmbeddingFlightKey(service SemanticServiceOptions, query semanticEntry) [sha256.Size]byte {
	digest := sha256.New()
	writeSemanticRerankKey(digest, service.Endpoint)
	writeSemanticRerankKey(digest, service.Model)
	identity := sha256.Sum256([]byte(service.APIKey))
	_, _ = digest.Write(identity[:])
	writeSemanticRerankKey(digest, semanticModelQuestion(query.Question))
	for _, scope := range []string{query.TenantScope, query.ModelScope, query.RevisionScope, query.KnowledgeScope, query.ConstraintScope, query.ExtraScope, query.PromptScope} {
		writeSemanticRerankKey(digest, scope)
	}
	var key [sha256.Size]byte
	copy(key[:], digest.Sum(nil))
	return key
}
