package cache

import (
	"context"
	"time"
)

// bindSyncBudget caps an undeadlined lookup. A caller that already set a
// deadline keeps that deadline, so a short caller cannot be extended and a
// shared worker started with WithoutCancel is not tied to this context.
func bindSyncBudget(parent context.Context, budget time.Duration) (context.Context, context.CancelFunc) {
	if parent == nil {
		parent = context.Background()
	}
	if budget <= 0 {
		return parent, func() {}
	}
	if _, ok := parent.Deadline(); ok {
		return parent, func() {}
	}
	return context.WithTimeout(parent, budget)
}
