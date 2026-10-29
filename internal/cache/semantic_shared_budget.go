package cache

import (
	"context"
	"errors"
	"fmt"
	"time"
)

// Later waiters can outlive the shared worker's query budget. Keep that local
// timeout distinct from a failed dependency, without losing deadline identity.
var errSemanticSharedBudget = fmt.Errorf("semantic shared query budget: %w", context.DeadlineExceeded)

func semanticSharedBudgetError(ctx context.Context, err error, budget, serviceTimeout time.Duration) error {
	ctxErr := ctx.Err()
	if ctxErr == nil {
		if deadline, ok := ctx.Deadline(); ok && !time.Now().Before(deadline) {
			ctxErr = context.DeadlineExceeded
		}
	}
	if ctxErr == nil {
		return err
	}
	if errors.Is(ctxErr, context.DeadlineExceeded) && budget > 0 && (serviceTimeout <= 0 || budget <= serviceTimeout) {
		return errSemanticSharedBudget
	}
	return ctxErr
}
