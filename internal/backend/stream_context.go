package backend

import (
	"context"
	"sync"
)

// Client cancellation owns generation until the SSE terminal marker. After
// that marker, the response's bounded drain owns the remaining HTTP trailer.
type streamContext struct {
	mu       sync.Mutex
	parent   context.Context
	complete bool
	cancel   context.CancelCauseFunc
	stop     func() bool
}

func newStreamContext(parent context.Context) (context.Context, *streamContext) {
	ctx, cancel := context.WithCancelCause(context.WithoutCancel(parent))
	s := &streamContext{parent: parent, cancel: cancel}
	s.stop = context.AfterFunc(parent, func() {
		s.mu.Lock()
		defer s.mu.Unlock()
		if !s.complete {
			s.cancel(context.Cause(parent))
		}
	})
	if parent.Err() != nil {
		cancel(context.Cause(parent))
	}
	return ctx, s
}

func (s *streamContext) markComplete() {
	if s == nil {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.parent.Err() != nil {
		s.cancel(context.Cause(s.parent))
		return
	}
	s.complete = true
	s.stop()
}

func (s *streamContext) close() {
	if s != nil {
		s.stop()
		s.cancel(context.Canceled)
	}
}
