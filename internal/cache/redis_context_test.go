package cache

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// Use an actual go-redis socket and pool against a small local RESP fixture.
// Fault handlers can stall commands after the client has completed PING.
func redisSocketFixture(t *testing.T, handler func(net.Conn, []string) bool) *redisStore {
	t.Helper()
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan struct{})
	t.Cleanup(func() {
		_ = listener.Close()
		<-done
	})
	go func() {
		defer close(done)
		var workers sync.WaitGroup
		defer workers.Wait()
		for {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			workers.Go(func() {
				defer conn.Close()
				stop := context.AfterFunc(t.Context(), func() { _ = conn.Close() })
				defer stop()
				reader := bufio.NewReader(conn)
				for {
					cmd, err := readRedisFixtureCommand(reader)
					if err != nil {
						return
					}
					switch strings.ToLower(cmd[0]) {
					case "hello", "client":
						_, _ = io.WriteString(conn, "-ERR unknown command\r\n")
					case "ping":
						_, _ = io.WriteString(conn, "+PONG\r\n")
					default:
						if !handler(conn, cmd) {
							return
						}
					}
				}
			})
		}
	}()
	store, err := NewRedisStore(RedisStoreOptions{
		Addr: listener.Addr().String(), DialTimeout: time.Second, ReadTimeout: 500 * time.Millisecond,
		PoolSize: 1, MinIdleConns: 1,
	})
	if err != nil {
		t.Fatal(err)
	}
	rs := store.(*redisStore)
	t.Cleanup(func() { _ = rs.Close() })
	return rs
}

func readRedisFixtureCommand(reader *bufio.Reader) ([]string, error) {
	readLen := func(prefix byte) (int, error) {
		line, err := reader.ReadString('\n')
		if err != nil {
			return 0, err
		}
		if len(line) < 3 || line[0] != prefix {
			return 0, fmt.Errorf("invalid RESP length")
		}
		return strconv.Atoi(strings.TrimSpace(line[1:]))
	}
	n, err := readLen('*')
	if err != nil || n <= 0 || n > 16 {
		return nil, fmt.Errorf("invalid RESP command: %w", err)
	}
	cmd := make([]string, n)
	for i := range cmd {
		length, err := readLen('$')
		if err != nil || length < 0 || length > 4096 {
			return nil, fmt.Errorf("invalid RESP argument: %w", err)
		}
		value := make([]byte, length+2)
		if _, err := io.ReadFull(reader, value); err != nil {
			return nil, err
		}
		cmd[i] = string(value[:length])
	}
	return cmd, nil
}

func awaitRedisTestValue[T any](t *testing.T, values <-chan T, timeout time.Duration) T {
	t.Helper()
	select {
	case value := <-values:
		return value
	case <-time.After(timeout):
		t.Fatal("Redis test operation did not complete")
		var zero T
		return zero
	}
}

func startExactLookup(t *testing.T, ctx context.Context, o *Orchestrator, in KeyInput) <-chan LookupResult {
	t.Helper()
	result := make(chan LookupResult, 1)
	go func() {
		got, err := o.LookupContext(ctx, in, CheckInput{Temperature: in.Parameters.Temperature})
		if err != nil {
			t.Error(err)
		}
		result <- got
	}()
	return result
}

func TestRedisLookupContextSocketDeadline(t *testing.T) {
	for _, mode := range []string{"lookup", "malformed", "semantic recheck"} {
		t.Run(mode, func(t *testing.T) {
			malformed := mode == "malformed"
			stalled := make(chan struct{}, 1)
			disconnected := make(chan error, 1)
			rs := redisSocketFixture(t, func(conn net.Conn, cmd []string) bool {
				switch cmd[0] {
				case "get":
					if malformed {
						_, _ = io.WriteString(conn, "$3\r\n{\x00\xff\r\n")
						return true
					}
				case "evalsha":
					if !malformed || len(cmd) != 5 || cmd[4] != "{\x00\xff" {
						t.Error("script lookup did not receive the same malformed bytes")
						return false
					}
					_, _ = io.WriteString(conn, "-NOSCRIPT No matching script. Please use EVAL.\r\n")
					return true
				case "eval":
					if !malformed || len(cmd) != 5 || cmd[4] != "{\x00\xff" {
						t.Error("cleanup did not receive the same malformed bytes")
						return false
					}
				default:
					t.Errorf("unexpected command %s", cmd[0])
					return false
				}
				stalled <- struct{}{}
				_, err := conn.Read(make([]byte, 1))
				disconnected <- err
				return false
			})
			o, in, key, _ := replayFixture(t, false)
			o.l2 = rs
			ctx, cancel := context.WithTimeout(t.Context(), 120*time.Millisecond)
			defer cancel()
			finished := make(chan struct{})
			go func() {
				defer close(finished)
				if mode == "semantic recheck" {
					o.semantic.opts.CompleteLookup = true
					got := o.LookupSemantic(ctx, SemanticInputFromKeyInput(in), LookupResult{Key: key})
					if got.Hit || got.Promoted {
						t.Errorf("expired Redis recheck returned a semantic hit: %+v", got)
					}
					return
				}
				got, err := o.LookupContext(ctx, in, CheckInput{Temperature: in.Parameters.Temperature})
				if err != nil || got.Hit || !got.Cacheable || got.Key != key {
					t.Errorf("deadline changed the lookup policy: %+v %v", got, err)
				}
			}()
			awaitRedisTestValue(t, stalled, 110*time.Millisecond)
			awaitRedisTestValue(t, finished, 230*time.Millisecond)
			if rs.errs.Load() != 0 {
				t.Fatal("request deadline counted as a Redis dependency error")
			}
			// An async waiter alone would return but leave the socket blocked
			// for 500 ms. The actual Redis socket must use the earlier deadline.
			if err := awaitRedisTestValue(t, disconnected, 230*time.Millisecond); err == nil {
				t.Fatal("stalled Redis connection remained in use")
			}
		})
	}
}

func TestRedisCancelledLookupKeepsWorkerBoundAndSkipsLateCleanup(t *testing.T) {
	var reads atomic.Int32
	firstGET := make(chan struct{})
	unblock := make(chan struct{})
	rs := redisSocketFixture(t, func(conn net.Conn, cmd []string) bool {
		if cmd[0] != "get" {
			t.Errorf("cancelled read issued %s", cmd[0])
			return false
		}
		if reads.Add(1) == 1 {
			close(firstGET)
			select {
			case <-unblock:
				_, _ = io.WriteString(conn, "$1\r\n{\r\n")
			case <-t.Context().Done():
				return false
			}
			return true
		}
		const fresh = `{"v":"ZnJlc2g=","ct":"text/plain","st":123}`
		_, _ = fmt.Fprintf(conn, "$%d\r\n%s\r\n", len(fresh), fresh)
		return true
	})
	o, in, _, _ := replayFixture(t, false)
	o.l2 = rs
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	first := startExactLookup(t, ctx, o, in)
	awaitRedisTestValue(t, firstGET, time.Second)
	cancel()
	if got := awaitRedisTestValue(t, first, 170*time.Millisecond); got.Hit || rs.errs.Load() != 0 {
		t.Fatalf("caller cancellation changed miss semantics: %+v", got)
	}
	if len(rs.requestSlots) != 1 {
		t.Fatal("already issued GET released its owner slot before completion")
	}
	short, stop := context.WithTimeout(t.Context(), 40*time.Millisecond)
	defer stop()
	second := awaitRedisTestValue(t, startExactLookup(t, short, o, in), 170*time.Millisecond)
	if second.Hit || reads.Load() != 1 {
		t.Fatal("another GET issued while the only I/O owner slot was held")
	}
	close(unblock)
	third, err := o.LookupContext(t.Context(), in, CheckInput{Temperature: in.Parameters.Temperature})
	if err != nil || !third.Hit || string(third.Entry.Value) != "fresh" || len(rs.cleanupSlots) != 0 {
		t.Fatalf("cancelled malformed read interfered with the replacement: %+v %v", third, err)
	}
}

func TestRedisRemoteWaitObservesLeaseRelease(t *testing.T) {
	for _, tc := range []struct {
		name        string
		publishAt   int32
		initialHeld bool
		want        JoinStatus
	}{
		{"released without publishing", 0, true, JoinLeader},
		{"published while waiting", 3, true, JoinWaiter},
		{"published between reading data and lease", 3, false, JoinStoredHit},
	} {
		t.Run(tc.name, func(t *testing.T) {
			o, in, key, sample := replayFixture(t, true)
			entry := replayEntry(sample.GoldAnswer)
			wire, err := json.Marshal(storedEntry{
				Value: entry.Value, ContentType: entry.ContentType, StoredAt: entry.StoredAt.UnixMilli(),
			})
			if err != nil {
				t.Fatal(err)
			}
			valueKey := DefaultRedisKeyPrefix + key.String()
			leaseKey := DefaultRedisKeyPrefix + "lock:" + key.String()
			var reads, probes, attempts atomic.Int32
			rs := redisSocketFixture(t, func(conn net.Conn, cmd []string) bool {
				switch {
				case cmd[0] == "set" && cmd[1] == leaseKey:
					attempts.Add(1)
					_, _ = io.WriteString(conn, "$-1\r\n")
				case cmd[0] == "get" && cmd[1] == valueKey:
					if n := reads.Add(1); tc.publishAt != 0 && n >= tc.publishAt {
						_, _ = fmt.Fprintf(conn, "$%d\r\n%s\r\n", len(wire), wire)
					} else {
						_, _ = io.WriteString(conn, "$-1\r\n")
					}
				case cmd[0] == "get" && cmd[1] == leaseKey:
					if probes.Add(1) == 1 && tc.initialHeld {
						_, _ = io.WriteString(conn, "$5\r\nowner\r\n")
					} else {
						_, _ = io.WriteString(conn, "$-1\r\n")
					}
				default:
					t.Errorf("unexpected Redis command %q", cmd[0])
					return false
				}
				return true
			})
			o.l2 = rs
			o.crossReplica = true
			o.flight.cancellableKeys = true
			o.lock = newRedisLock(rs.Client(), rs.prefix, time.Minute)
			ctx, cancel := context.WithTimeout(t.Context(), 500*time.Millisecond)
			defer cancel()
			got, err := o.Join(ctx, key, true, in)
			if got.Handle != nil {
				defer got.Handle.Fail(errors.New("test origin complete"))
			}
			if err != nil || got.Err != nil || got.Status != tc.want {
				t.Fatalf("lease terminal returned %+v, %v; want status %v", got, err, tc.want)
			}
			wantProbes := int32(1)
			if tc.initialHeld {
				wantProbes++
			}
			if probes.Load() != wantProbes || attempts.Load() != 1 || o.crossReplicaTimeouts.Load() != 0 {
				t.Fatalf("unexpected lease polling: probes=%d, SET NX=%d, timeouts=%d",
					probes.Load(), attempts.Load(), o.crossReplicaTimeouts.Load())
			}
			if tc.want == JoinLeader {
				if got.Handle == nil || got.Handle.lockKey != "" || got.Entry != nil || o.hits.Load() != 0 {
					t.Fatalf("released lease did not permit an ordinary local miss: %+v", got)
				}
			} else if got.Entry == nil || string(got.Entry.Value) != string(entry.Value) || o.hits.Load() != 1 {
				t.Fatalf("successful backfill was lost: %+v", got)
			}
		})
	}
}

func TestRedisJoinCancellationCleansOnlyItsLease(t *testing.T) {
	for _, stopAt := range []string{"acquire", "recheck", "follow", "lease probe"} {
		t.Run(stopAt, func(t *testing.T) {
			following := stopAt == "follow" || stopAt == "lease probe"
			stalled := make(chan struct{})
			unblock := make(chan struct{})
			setToken := make(chan string, 1)
			cleanupToken := make(chan string, 1)
			var reads, probes atomic.Int32
			stall := func() bool {
				close(stalled)
				select {
				case <-unblock:
					return true
				case <-t.Context().Done():
					return false
				}
			}
			rs := redisSocketFixture(t, func(conn net.Conn, cmd []string) bool {
				switch cmd[0] {
				case "get":
					shouldStall := false
					if strings.HasPrefix(cmd[1], DefaultRedisKeyPrefix+"lock:") {
						probes.Add(1)
						shouldStall = stopAt == "lease probe"
					} else {
						shouldStall = reads.Add(1) == 2 && stopAt != "acquire" && stopAt != "lease probe"
					}
					if shouldStall && !stall() {
						return false
					}
					_, _ = io.WriteString(conn, "$-1\r\n")
				case "set":
					setToken <- cmd[2]
					if stopAt == "acquire" && !stall() {
						return false
					}
					if following {
						_, _ = io.WriteString(conn, "$-1\r\n")
					} else {
						_, _ = io.WriteString(conn, "+OK\r\n")
					}
				case "evalsha":
					if following || len(cmd) != 5 || cmd[1] != redisDeleteIfValueMatches.Hash() {
						t.Error("lease cleanup must compare an owned token")
						return false
					}
					cleanupToken <- cmd[4]
					_, _ = io.WriteString(conn, ":0\r\n")
				default:
					t.Errorf("unexpected command %s", cmd[0])
					return false
				}
				return true
			})
			o, in, key, _ := replayFixture(t, false)
			o.l2 = rs
			o.crossReplica = true
			o.flight.cancellableKeys = true
			o.lock = newRedisLock(rs.Client(), rs.prefix, time.Minute)
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			leader := make(chan JoinResult, 1)
			go func() {
				result, err := o.Join(ctx, key, true, in)
				if err != nil {
					t.Error(err)
				}
				leader <- result
			}()
			awaitRedisTestValue(t, stalled, time.Second)
			startedReads := reads.Load()
			waiterCtx, stop := context.WithTimeout(t.Context(), 40*time.Millisecond)
			defer stop()
			waiter, err := o.Join(waiterCtx, key, true, in)
			if err != nil || !errors.Is(waiter.Err, context.DeadlineExceeded) || waiter.Status != JoinNotApplicable || reads.Load() != startedReads {
				t.Fatalf("the same-key wait did not honor cancellation: %+v %v", waiter, err)
			}
			cancel()
			result := awaitRedisTestValue(t, leader, 170*time.Millisecond)
			if result.Status != JoinNotApplicable || !errors.Is(result.Err, context.Canceled) || o.InFlight() != 0 || o.crossReplicaTimeouts.Load() != 0 {
				t.Fatalf("cancelled tentative owner became a leader or timed out the remote lease: %+v", result)
			}
			close(unblock)
			if !following {
				acquired := awaitRedisTestValue(t, setToken, time.Second)
				cleanup := awaitRedisTestValue(t, cleanupToken, time.Second)
				if cleanup == "" || cleanup != acquired {
					t.Fatal("cancellation attempted to release a different lease")
				}
			}
			waitSemanticFlightTest(t, func() bool { return len(rs.requestSlots) == 0 && len(rs.cleanupSlots) == 0 })
			wantProbes := int32(0)
			if following {
				wantProbes = 1 // Already on the socket with the value GET.
			}
			if reads.Load() != startedReads || probes.Load() != wantProbes {
				t.Fatal("cancelled join issued another Redis poll")
			}
		})
	}
}

func TestRedisJoinedTerminalCancellationCleansWithoutWaiting(t *testing.T) {
	cases := []struct {
		name   string
		live   bool
		active bool
		finish func(*JoinHandle)
		async  bool
	}{
		{"failed request", false, false, func(h *JoinHandle) { h.Fail(context.Canceled) }, true},
		{"uncacheable request", false, false, func(h *JoinHandle) { h.CompleteUncacheable(nil) }, true},
		{"cancelled producer", true, false, func(h *JoinHandle) { h.Fail(context.Canceled) }, true},
		{"active detached producer", true, true, func(h *JoinHandle) { h.CompleteUncacheable(nil) }, false},
		{"successful result", false, false, func(h *JoinHandle) { h.Complete([]byte("ok"), "text/plain", true) }, false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			cleanupStarted := make(chan string, 1)
			leaseToken := make(chan string, 1)
			unblock := make(chan struct{})
			rs := redisSocketFixture(t, func(conn net.Conn, cmd []string) bool {
				switch cmd[0] {
				case "get":
					_, _ = io.WriteString(conn, "$-1\r\n")
				case "set":
					leaseToken <- cmd[2]
					_, _ = io.WriteString(conn, "+OK\r\n")
				case "evalsha":
					if len(cmd) != 5 || cmd[1] != redisDeleteIfValueMatches.Hash() {
						t.Error("cleanup must compare the owned token")
						return false
					}
					cleanupStarted <- cmd[4]
					select {
					case <-unblock:
						_, _ = io.WriteString(conn, ":1\r\n")
					case <-t.Context().Done():
						return false
					}
				default:
					t.Errorf("unexpected command %s", cmd[0])
					return false
				}
				return true
			})
			o, in, key, _ := replayFixture(t, false)
			o.l2 = rs
			o.crossReplica = true
			o.flight.cancellableKeys = true
			o.lock = newRedisLock(rs.Client(), rs.prefix, time.Minute)
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			var leader JoinResult
			var err error
			opts := FanoutOptions{MaxJournalBytes: 1024, MaxSubscribers: 2, MaxSubscriberQueueBytes: 1024, MaxTotalQueueBytes: 2048}
			if tc.live {
				leader, err = o.JoinLive(ctx, key, true, opts, in)
			} else {
				leader, err = o.Join(ctx, key, true, in)
			}
			if err != nil || leader.Status != JoinLeader || leader.Handle == nil || leader.Handle.lockKey == "" {
				t.Fatalf("lease was not handed off: %+v %v", leader, err)
			}
			if tc.active {
				peer, err := o.JoinLive(t.Context(), key, true, opts, in)
				if err != nil || peer.Status != JoinWaiter || peer.Subscription == nil {
					t.Fatalf("live peer did not subscribe: %+v %v", peer, err)
				}
				defer peer.Subscription.Close()
			}
			waiter := make(chan JoinResult, 1)
			go func() {
				result, err := o.Join(t.Context(), key, true, in)
				if err != nil {
					t.Error(err)
				}
				waiter <- result
			}()
			wantWaiters := 1
			if tc.active {
				wantWaiters = 2
			}
			waitSemanticFlightTest(t, func() bool {
				o.flight.mu.Lock()
				defer o.flight.mu.Unlock()
				c := o.flight.calls[key.String()]
				return c != nil && c.waiters == wantWaiters
			})
			cancel()
			if tc.live {
				leader.Subscription.Close()
				if (leader.Handle.Context().Err() == nil) != tc.active {
					t.Fatal("leader cancellation changed live producer ownership")
				}
			}

			finished := make(chan struct{})
			go func() {
				tc.finish(leader.Handle)
				close(finished)
			}()
			claimed := awaitRedisTestValue(t, leaseToken, time.Second)
			released := awaitRedisTestValue(t, cleanupStarted, time.Second)
			if released == "" || released != claimed {
				t.Fatal("terminal cleanup used another lease token")
			}
			awaitRedisTestValue(t, waiter, 170*time.Millisecond)
			if tc.async {
				awaitRedisTestValue(t, finished, 170*time.Millisecond)
			} else {
				select {
				case <-finished:
					t.Fatal("active or successful terminal path skipped synchronous release")
				case <-time.After(30 * time.Millisecond):
				}
			}
			close(unblock)
			awaitRedisTestValue(t, finished, time.Second)
			waitSemanticFlightTest(t, func() bool { return len(rs.requestSlots) == 0 && len(rs.cleanupSlots) == 0 })
		})
	}
}
