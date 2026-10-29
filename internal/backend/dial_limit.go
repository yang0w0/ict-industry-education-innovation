package backend

import (
	"context"
	"net"
)

// Bound simultaneous socket creation across upstreams. Connection reuse does
// not acquire this gate, and canceled queued dials do no network work.
func boundedDialContext(dial func(context.Context, string, string) (net.Conn, error), capacity int) func(context.Context, string, string) (net.Conn, error) {
	if capacity <= 0 {
		return dial
	}
	slots := make(chan struct{}, capacity)
	return func(ctx context.Context, network, address string) (net.Conn, error) {
		select {
		case slots <- struct{}{}:
		case <-ctx.Done():
			return nil, ctx.Err()
		}
		defer func() { <-slots }()
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		return dial(ctx, network, address)
	}
}
