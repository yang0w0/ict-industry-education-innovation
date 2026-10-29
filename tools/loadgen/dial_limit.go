package main

import (
	"context"
	"net"
)

const defaultDialConcurrency = 128

func limitConcurrentDials(dial func(context.Context, string, string) (net.Conn, error), capacity int) func(context.Context, string, string) (net.Conn, error) {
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
