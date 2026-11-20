package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"sync"
	"testing"
	"time"
)

type lockWriter struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (w *lockWriter) Write(p []byte) (int, error) {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.buf.Write(p)
}

func (w *lockWriter) String() string {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.buf.String()
}

func TestAsyncLogWriterFlushesWholeLines(t *testing.T) {
	dst := &lockWriter{}
	w := newAsyncLogWriter(dst)
	if _, err := w.Write([]byte("one\n")); err != nil {
		t.Fatal(err)
	}
	if _, err := w.Write([]byte("two\n")); err != nil {
		t.Fatal(err)
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	if got := dst.String(); got != "one\ntwo\n" {
		t.Fatalf("got %q", got)
	}
	if _, err := w.Write([]byte("late\n")); err == nil {
		t.Fatal("write after close succeeded")
	}
}

func TestAsyncLogWriterKeepsOrderUnderLoad(t *testing.T) {
	dst := &lockWriter{}
	w := newAsyncLogWriter(dst)
	var wg sync.WaitGroup
	for i := 0; i < 100; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			_, _ = w.Write([]byte("x\n"))
		}()
	}
	wg.Wait()
	time.Sleep(20 * time.Millisecond)
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	if got := dst.String(); len(got) != 200 {
		t.Fatalf("len=%d body=%q", len(got), got)
	}
}

type pausedLogWriter struct {
	lockWriter
	once        sync.Once
	releaseOnce sync.Once
	entered     chan struct{}
	release     chan struct{}
	err         error
	short       bool
}

func (d *pausedLogWriter) Write(p []byte) (int, error) {
	d.once.Do(func() { close(d.entered); <-d.release })
	if d.err != nil {
		return 0, d.err
	}
	if d.short {
		return len(p) - 1, nil
	}
	return d.lockWriter.Write(p)
}

func newPausedLogWriter(t *testing.T) *pausedLogWriter {
	t.Helper()
	d := &pausedLogWriter{entered: make(chan struct{}), release: make(chan struct{})}
	t.Cleanup(d.Release)
	return d
}

func (d *pausedLogWriter) Release() {
	d.releaseOnce.Do(func() { close(d.release) })
}

func awaitLogResult[T any](t *testing.T, ch <-chan T) T {
	t.Helper()
	select {
	case result := <-ch:
		return result
	case <-time.After(time.Second):
		t.Fatal("async log operation did not finish")
		var zero T
		return zero
	}
}

func TestAsyncLogWriterBackpressurePreservesAcceptedOrder(t *testing.T) {
	d := newPausedLogWriter(t)
	w := newAsyncLogWriterWithOptions(d, asyncLogOptions{capacity: 16, flushInterval: time.Millisecond})
	p := []byte("first\n")
	if n, err := w.Write(p); n != len(p) || err != nil {
		t.Fatalf("first: %d %v", n, err)
	}
	awaitLogResult(t, d.entered)
	p[0] = 'X'
	if n, err := w.Write([]byte("123456789\n")); n != 10 || err != nil {
		t.Fatalf("second: %d %v", n, err)
	}
	written := make(chan error, 1)
	go func() { _, err := w.Write([]byte("last\n")); written <- err }()
	select {
	case err := <-written:
		t.Fatalf("full capacity did not backpressure: %v", err)
	case <-time.After(20 * time.Millisecond):
	}
	w.mu.Lock()
	used := w.used
	w.mu.Unlock()
	if used != 16 {
		t.Fatalf("in-flight bytes not counted: %d", used)
	}
	deadline := time.Now().Add(time.Second)
	for w.snapshotStats().backpressuredWrites == 0 && time.Now().Before(deadline) {
		time.Sleep(time.Millisecond)
	}
	if got := w.snapshotStats(); got != (asyncLogStats{backpressuredWrites: 1}) {
		t.Fatalf("unexpected backpressure counters: %+v", got)
	}
	// Cleanup safely releases even when an earlier assertion fails.
	d.Release()
	if err := awaitLogResult(t, written); err != nil {
		t.Fatal(err)
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	if got := d.String(); got != "first\n123456789\nlast\n" {
		t.Fatalf("accepted order/copy lost: %q", got)
	}
}

func TestAsyncLogWriterConcurrentCloseWaitsForInflightAndQueued(t *testing.T) {
	d := newPausedLogWriter(t)
	w := newAsyncLogWriter(d)
	_, _ = w.Write([]byte("first\n"))
	awaitLogResult(t, d.entered)
	_, _ = w.Write([]byte("queued\n"))
	closed := make(chan error, 12)
	for i := 0; i < cap(closed); i++ {
		go func() { closed <- w.Close() }()
	}
	select {
	case err := <-closed:
		t.Fatalf("Close returned before in-flight write: %v", err)
	case <-time.After(20 * time.Millisecond):
	}
	d.Release()
	for i := 0; i < cap(closed); i++ {
		if err := awaitLogResult(t, closed); err != nil {
			t.Fatal(err)
		}
	}
	if got := d.String(); got != "first\nqueued\n" {
		t.Fatalf("Close did not flush pending bytes: %q", got)
	}
}

func TestAsyncLogWriterPropagatesDestinationFailures(t *testing.T) {
	for _, short := range []bool{false, true} {
		t.Run(fmt.Sprint("short=", short), func(t *testing.T) {
			d := newPausedLogWriter(t)
			d.short = short
			want := io.ErrShortWrite
			if !short {
				want = errors.New("destination unavailable")
				d.err = want
			}
			w := newAsyncLogWriterWithOptions(d, asyncLogOptions{capacity: 4, flushInterval: time.Millisecond})
			_, _ = w.Write([]byte("1234"))
			awaitLogResult(t, d.entered)
			waiting := make(chan error, 1)
			go func() { _, err := w.Write([]byte("next")); waiting <- err }()
			d.Release()
			if err := awaitLogResult(t, waiting); !errors.Is(err, want) {
				t.Fatalf("waiting writer: %v", err)
			}
			for i := 0; i < 2; i++ {
				if err := w.Close(); !errors.Is(err, want) {
					t.Fatalf("Close: %v", err)
				}
			}
			if n, err := w.Write([]byte("late")); n != 0 || !errors.Is(err, want) {
				t.Fatalf("latched error: %d %v", n, err)
			}
			wantLost := uint64(4)
			if short {
				wantLost = 1
			}
			if stats := w.snapshotStats(); stats.rejectedWrites != 2 || stats.lostBytes != wantLost {
				t.Fatalf("unexpected failed delivery counters: %+v", stats)
			}
		})
	}
}

func TestAsyncLogWriterCloseUnblocksCapacityWaiters(t *testing.T) {
	d := newPausedLogWriter(t)
	w := newAsyncLogWriterWithOptions(d, asyncLogOptions{capacity: 4, flushInterval: time.Millisecond})
	_, _ = w.Write([]byte("full"))
	awaitLogResult(t, d.entered)
	waiting := make(chan error, 1)
	go func() { _, err := w.Write([]byte("next")); waiting <- err }()
	closed := make(chan error, 1)
	go func() { closed <- w.Close() }()
	if err := awaitLogResult(t, waiting); !errors.Is(err, io.ErrClosedPipe) {
		t.Fatalf("capacity waiter after Close: %v", err)
	}
	d.Release()
	if err := awaitLogResult(t, closed); err != nil {
		t.Fatal(err)
	}
	if got := d.String(); got != "full" {
		t.Fatalf("accepted data lost: %q", got)
	}
}

func TestAsyncLogWriterRejectsOversizedWriteWithoutPartialAcceptance(t *testing.T) {
	d := &lockWriter{}
	w := newAsyncLogWriterWithOptions(d, asyncLogOptions{capacity: 4, flushInterval: time.Millisecond})
	if n, err := w.Write([]byte("12345")); n != 0 || !errors.Is(err, errAsyncLogTooLarge) {
		t.Fatalf("oversized: %d %v", n, err)
	}
	_, _ = w.Write([]byte("okay"))
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	if got := d.String(); got != "okay" {
		t.Fatalf("partial oversized write accepted: %q", got)
	}
}

type benchmarkLogDestination struct {
	bytes int
	calls int
	slow  bool
}

func (d *benchmarkLogDestination) Write(p []byte) (int, error) {
	if d.slow {
		time.Sleep(50 * time.Microsecond)
	}
	d.bytes += len(p)
	d.calls++
	return len(p), nil
}

func BenchmarkAsyncLogWriter(b *testing.B) {
	for _, slow := range []bool{false, true} {
		for _, async := range []bool{false, true} {
			b.Run(fmt.Sprintf("slow=%t/async=%t", slow, async), func(b *testing.B) {
				p := bytes.Repeat([]byte("x"), 512)
				d := &benchmarkLogDestination{slow: slow}
				b.ReportAllocs()
				b.SetBytes(int64(len(p)))
				b.ResetTimer()
				if async {
					w := newAsyncLogWriter(d)
					for i := 0; i < b.N; i++ {
						if _, err := w.Write(p); err != nil {
							b.Fatal(err)
						}
					}
					if err := w.Close(); err != nil {
						b.Fatal(err)
					}
				} else {
					for i := 0; i < b.N; i++ {
						_, _ = d.Write(p)
					}
				}
				b.StopTimer()
				if d.bytes != len(p)*b.N {
					b.Fatalf("accepted logs lost: %d", d.bytes)
				}
				b.ReportMetric(float64(d.calls)/float64(b.N), "dst-writes/op")
			})
		}
	}
}
