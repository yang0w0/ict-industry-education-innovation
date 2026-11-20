package main

import (
	"errors"
	"io"
	"sync"
	"time"
)

var errAsyncLogTooLarge = errors.New("async log write exceeds buffer capacity")

type asyncLogOptions struct {
	capacity      int
	flushInterval time.Duration
}

type asyncLogStats struct {
	backpressuredWrites uint64
	rejectedWrites      uint64
	lostBytes           uint64
}

func defaultAsyncLogOptions() asyncLogOptions {
	return asyncLogOptions{capacity: 8 << 20, flushInterval: 2 * time.Millisecond}
}

// A single worker delivers accepted bytes in order. Capacity includes the batch
// being written; a stalled destination applies backpressure instead of dropping.
type asyncLogWriter struct {
	dst     io.Writer
	opts    asyncLogOptions
	mu      sync.Mutex
	ready   *sync.Cond
	buf     []byte
	used    int
	wake    chan struct{}
	stop    chan struct{}
	stopped chan struct{}
	closed  bool
	err     error
	stats   asyncLogStats
}

func newAsyncLogWriter(dst io.Writer) *asyncLogWriter {
	return newAsyncLogWriterWithOptions(dst, defaultAsyncLogOptions())
}

func newAsyncLogWriterWithOptions(dst io.Writer, opts asyncLogOptions) *asyncLogWriter {
	w := &asyncLogWriter{
		dst: dst, opts: opts, wake: make(chan struct{}, 1),
		stop: make(chan struct{}), stopped: make(chan struct{}),
	}
	w.ready = sync.NewCond(&w.mu)
	go w.loop()
	return w
}

func (w *asyncLogWriter) loop() {
	defer close(w.stopped)
	ticker := time.NewTicker(w.opts.flushInterval)
	defer ticker.Stop()
	for {
		select {
		case <-w.stop:
			w.flush()
			return
		case <-ticker.C:
		case <-w.wake:
		}
		if !w.flush() {
			return
		}
	}
}

func (w *asyncLogWriter) Write(p []byte) (int, error) {
	w.mu.Lock()
	defer w.mu.Unlock()
	waited := false
	for {
		if w.err != nil {
			w.stats.rejectedWrites++
			return 0, w.err
		}
		if w.closed {
			w.stats.rejectedWrites++
			return 0, io.ErrClosedPipe
		}
		if len(p) > w.opts.capacity {
			w.stats.rejectedWrites++
			return 0, errAsyncLogTooLarge
		}
		if len(p) <= w.opts.capacity-w.used {
			// Clamp growth so pending/in-flight backing buffers each stay bounded.
			if need := len(w.buf) + len(p); need > cap(w.buf) {
				capacity := max(need, min(w.opts.capacity, max(32<<10, 2*cap(w.buf))))
				buf := make([]byte, len(w.buf), capacity)
				copy(buf, w.buf)
				w.buf = buf
			}
			w.buf = append(w.buf, p...)
			w.used += len(p)
			return len(p), nil
		}
		if !waited {
			w.stats.backpressuredWrites++
			waited = true
		}
		select {
		case w.wake <- struct{}{}:
		default:
		}
		w.ready.Wait()
	}
}

func (w *asyncLogWriter) flush() bool {
	w.mu.Lock()
	buf := w.buf
	if len(buf) == 0 {
		w.mu.Unlock()
		return true
	}
	w.buf = nil
	w.mu.Unlock()
	n, err := w.dst.Write(buf)
	if err == nil && n != len(buf) {
		err = io.ErrShortWrite
	}
	w.mu.Lock()
	w.used -= len(buf)
	if err != nil {
		w.stats.lostBytes += uint64(w.used + len(buf) - max(0, min(n, len(buf))))
		w.err = err
		w.buf = nil
		w.used = 0
	} else if w.buf == nil {
		w.buf = buf[:0]
	}
	w.ready.Broadcast()
	w.mu.Unlock()
	return err == nil
}

func (w *asyncLogWriter) snapshotStats() asyncLogStats {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.stats
}

func (w *asyncLogWriter) Close() error {
	w.mu.Lock()
	if !w.closed {
		w.closed = true
		close(w.stop)
		w.ready.Broadcast()
	}
	w.mu.Unlock()
	// Every caller waits, including when another Close or a flush is active.
	<-w.stopped
	w.mu.Lock()
	err := w.err
	w.mu.Unlock()
	return err
}
