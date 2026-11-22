package cache

import (
	"context"
	"crypto/sha256"
	"errors"
)

func (s *semanticCache) endProfileLookup() {
	if s.profileLookups.Add(-1) == 0 {
		select {
		case s.profileLookupIdle <- struct{}{}:
		default:
		}
	}
}

func (s *semanticCache) waitProfileLookupIdle(ctx context.Context) bool {
	for s.profileLookups.Load() > 0 {
		select {
		case <-ctx.Done():
			return false
		case <-s.profileLookupIdle:
		}
	}
	return ctx.Err() == nil
}

// The Redis fence path has its own single background worker. It can park a
// batch without taking any lookup slots. Preserve FIFO publication order.
func (s *semanticCache) runProfileBatch(parent context.Context, first semanticTask, forDrain bool) {
	tasks := make([]semanticTask, 0, s.opts.ProfileEmbeddingBatchSize)
	tasks = append(tasks, first)
collect:
	for len(tasks) < cap(tasks) {
		select {
		case task := <-s.queue:
			tasks = append(tasks, task)
		default:
			break collect
		}
	}
	for _, task := range tasks {
		s.forgetPendingProfile(task)
	}
	s.trackPoppedPending(len(tasks))
	if !s.beginSemanticProfileBatchWork(forDrain, len(tasks)) {
		if !s.isDraining() || !s.beginSemanticProfileBatchWork(true, len(tasks)) {
			return
		}
	}
	defer s.endSemanticWork()

	type batchItem struct {
		profile semanticPreparedProfile
		key     [sha256.Size]byte
	}
	items := make([]batchItem, 0, len(tasks))
	missing := make([][sha256.Size]byte, 0, len(tasks))
	texts := make([]string, 0, len(tasks))
	vectors := make(map[[sha256.Size]byte][]float64, len(tasks))
	for _, task := range tasks {
		prepared, ok := s.prepareProfile(parent, task)
		if !ok {
			continue
		}
		base := prepared.base
		text := s.opts.embeddingQuestion(base)
		key := semanticEmbeddingInputKey(s.opts.Embedding, base, text)
		if _, queued := vectors[key]; !queued {
			vector := s.cachedProfileEmbedding(parent, base, key)
			vectors[key] = vector
			if vector == nil {
				missing = append(missing, key)
				texts = append(texts, text)
			}
		}
		items = append(items, batchItem{profile: prepared, key: key})
	}

	var batchErr error
	if len(missing) > 0 {
		service := s.profileEmbeddingService()
		ctx, cancel := context.WithTimeout(parent, service.Timeout)
		defer cancel()
		if !s.waitProfileLookupIdle(ctx) {
			batchErr = errSemanticProfileEmbeddingDeferred
		} else {
			data, err := embedProfileBatch(ctx, service, texts)
			batchErr = err
			if err == nil {
				for i, key := range missing {
					vectors[key] = data[i]
				}
			}
		}
		cancel()
	}
	for _, item := range items {
		if parent.Err() != nil {
			return
		}
		vector := vectors[item.key]
		if vector == nil {
			s.finishProfile(parent, item.profile, nil, batchErr)
			continue
		}
		// Profile publication may have filled lifecycle capacity earlier in
		// this batch. Recheck the old write admission before the next write.
		if s.lifecycle != nil && s.opts.Eviction.Enabled &&
			!s.profileLifecycleAllows(item.profile.base, item.profile.entries) {
			s.dropped.Add(1)
			continue
		}
		s.finishProfile(parent, item.profile, vector, nil)
	}
}

func embedProfileBatch(ctx context.Context, service SemanticServiceOptions, texts []string) ([][]float64, error) {
	ctx = context.WithValue(ctx, semanticProfileEmbeddingKey{}, true)
	data, err := embedInputWithClient(ctx, service, texts, semanticHTTPClient(service))
	if err != nil {
		return nil, err
	}
	if len(data) != len(texts) {
		return nil, errors.New("embedding batch response count mismatch")
	}
	vectors := make([][]float64, len(texts))
	for _, item := range data {
		if item.Index == nil || *item.Index < 0 || *item.Index >= len(vectors) ||
			vectors[*item.Index] != nil || len(item.Embedding) == 0 {
			return nil, errors.New("invalid embedding batch response")
		}
		vectors[*item.Index] = item.Embedding
	}
	return vectors, nil
}
