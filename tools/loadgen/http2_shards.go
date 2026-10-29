package main

import (
	"net/http"
	"sync/atomic"
)

type shardedTransport struct {
	transports []*http.Transport
	next       atomic.Uint64
}

func newShardedTransport(base *http.Transport, shards int) *shardedTransport {
	pool := &shardedTransport{transports: make([]*http.Transport, shards)}
	share := func(total, index int) int {
		if total == 0 {
			return 0
		}
		value := total / shards
		if index < total%shards {
			value++
		}
		return value
	}
	for index := range pool.transports {
		transport := base.Clone()
		// Clone preserves the same dial semaphore closure across all pools.
		transport.MaxIdleConns = share(base.MaxIdleConns, index)
		transport.MaxIdleConnsPerHost = share(base.MaxIdleConnsPerHost, index)
		transport.MaxConnsPerHost = share(base.MaxConnsPerHost, index)
		pool.transports[index] = transport
	}
	return pool
}

func (p *shardedTransport) RoundTrip(request *http.Request) (*http.Response, error) {
	index := (p.next.Add(1) - 1) % uint64(len(p.transports))
	return p.transports[index].RoundTrip(request)
}

func (p *shardedTransport) CloseIdleConnections() {
	for _, transport := range p.transports {
		transport.CloseIdleConnections()
	}
}
