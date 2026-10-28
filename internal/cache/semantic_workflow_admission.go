package cache

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"sync"
)

// Bound unfinished unique retrieval chains separately from external workers.
// Identical fenced inputs share only admission bookkeeping, never decisions.
type semanticWorkflowAdmission struct {
	mu     sync.Mutex
	owners map[[sha256.Size]byte]int
}

func (a *semanticWorkflowAdmission) acquire(ctx context.Context, q semanticEntry, capacity int) (func(), bool) {
	if ctx.Err() != nil {
		return nil, false
	}
	if capacity <= 0 {
		return func() {}, true
	}
	input, _ := json.Marshal([]string{q.TenantScope, q.ModelScope, q.RevisionScope, q.KnowledgeScope, q.ConstraintScope, q.ExtraScope, q.PromptScope, q.Question, q.Evidence, q.Session})
	key := sha256.Sum256(input)
	a.mu.Lock()
	if a.owners[key] == 0 && len(a.owners) >= capacity {
		a.mu.Unlock()
		return nil, false
	}
	if a.owners == nil {
		a.owners = make(map[[sha256.Size]byte]int)
	}
	a.owners[key]++
	a.mu.Unlock()
	var once sync.Once
	release := func() {
		once.Do(func() {
			a.mu.Lock()
			defer a.mu.Unlock()
			if a.owners[key] <= 1 {
				delete(a.owners, key)
			} else {
				a.owners[key]--
			}
		})
	}
	if ctx.Err() != nil {
		release()
		return nil, false
	}
	return release, true
}
