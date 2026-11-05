package cache

import (
	"context"
	"time"
)

// bindSyncBudget applies the shorter of the caller deadline and the configured
// budget. Shared workers remain separately owned by their waiter lifecycle.
func bindSyncBudget(parent context.Context, budget time.Duration) (context.Context, context.CancelFunc) {
	if parent == nil {
		parent = context.Background()
	}
	if budget <= 0 {
		return parent, func() {}
	}
	return context.WithTimeout(parent, budget)
}
