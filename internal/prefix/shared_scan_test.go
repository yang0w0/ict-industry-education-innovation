package prefix

import (
	"context"
	"errors"
	"fmt"
	"net"
	"strconv"
	"testing"
	"time"

	"github.com/redis/go-redis/v9"
)

// scanFixture returns one early record and otherwise empty scan pages until
// the terminal page. Redis may return empty pages with a nonzero cursor.
type scanFixture struct {
	lastPage   int
	failOnPage int
	scanned    int
	deleted    int
	at         time.Time
}

var errFixtureScan = errors.New("test Redis scan failed")

func (f *scanFixture) DialHook(redis.DialHook) redis.DialHook {
	return func(context.Context, string, string) (net.Conn, error) {
		return nil, errors.New("test Redis must not dial")
	}
}

func (f *scanFixture) ProcessHook(redis.ProcessHook) redis.ProcessHook {
	return func(_ context.Context, cmd redis.Cmder) error {
		switch c := cmd.(type) {
		case *redis.ScanCmd:
			if c.Args()[1] != uint64(f.scanned) {
				return fmt.Errorf("SCAN did not advance to cursor %d", f.scanned)
			}
			f.scanned++
			if f.scanned == f.failOnPage {
				return errFixtureScan
			}
			next := uint64(f.scanned)
			var keys []string
			if f.scanned == 1 {
				keys = []string{"aff:seen"}
			}
			if f.scanned == f.lastPage {
				keys = []string{"aff:tail"}
				next = 0
			}
			c.SetVal(keys, next)
		case *redis.IntCmd:
			f.deleted++
			c.SetVal(1)
		default:
			return fmt.Errorf("unexpected Redis command %s", cmd.Name())
		}
		return nil
	}
}

func (f *scanFixture) ProcessPipelineHook(redis.ProcessPipelineHook) redis.ProcessPipelineHook {
	return func(_ context.Context, cmds []redis.Cmder) error {
		for _, cmd := range cmds {
			c, ok := cmd.(*redis.MapStringStringCmd)
			if !ok {
				return fmt.Errorf("unexpected Redis pipeline command %s", cmd.Name())
			}
			c.SetVal(map[string]string{"node": strconv.FormatInt(f.at.UnixMilli(), 10)})
		}
		return nil
	}
}

func scanStore(t *testing.T, lastPage int) (*redisShared, *scanFixture) {
	t.Helper()
	fixture := &scanFixture{lastPage: lastPage, at: time.Now()}
	client := redis.NewClient(&redis.Options{Addr: "unused"})
	client.AddHook(fixture)
	t.Cleanup(func() { _ = client.Close() })
	return &redisShared{client: client, keyPrefix: "aff:"}, fixture
}

func TestRedisSharedScanBoundary(t *testing.T) {
	for _, operation := range []string{"snapshot", "forget", "clear"} {
		for _, lastPage := range []int{200, 201} {
			t.Run(fmt.Sprintf("%s/last-page-%d", operation, lastPage), func(t *testing.T) {
				store, calls := scanStore(t, lastPage)
				var err error
				complete := lastPage == 200
				visited := 1
				if complete {
					visited++
				}
				switch operation {
				case "snapshot":
					var rows map[string]map[string]time.Time
					rows, err = store.Snapshot(t.Context())
					if len(rows) != visited || rows["seen"]["node"].IsZero() {
						t.Fatalf("snapshot changed the observed hints: %+v", rows)
					}
				case "forget":
					err = store.Forget(t.Context(), "node")
				case "clear":
					err = clearShared(t.Context(), store)
				}
				if complete && err != nil || !complete && !errors.Is(err, ErrSharedScanIncomplete) {
					t.Fatalf("got %v for a scan with terminal page %d", err, lastPage)
				}
				if calls.scanned != 200 || operation != "snapshot" && calls.deleted != visited {
					t.Fatalf("scanned %d pages and made %d deletions", calls.scanned, calls.deleted)
				}
			})
		}
	}
}

func TestSyncFromSharedMergesPartialPositiveHints(t *testing.T) {
	store, _ := scanStore(t, 201)
	directory := NewDirectory(Options{TTL: time.Minute})
	directory.Observe("local", "other")
	directory.shared = store
	merged, err := directory.SyncFromShared(t.Context())
	if merged != 1 || !errors.Is(err, ErrSharedScanIncomplete) {
		t.Fatalf("partial sync merged %d records and returned %v", merged, err)
	}
	if directory.Weight("seen", "node") <= 0 || directory.Weight("local", "other") <= 0 {
		t.Fatal("incomplete scan lost a positive remote or local hint")
	}
	stats := directory.Stats()
	if stats.SharedErrors != 1 || stats.SharedMerged != 1 || stats.Records != 2 {
		t.Fatalf("partial scan diagnostics: %+v", stats)
	}
}

func TestSyncFromSharedDoesNotMergeAfterRedisFailure(t *testing.T) {
	store, fixture := scanStore(t, 201)
	fixture.failOnPage = 2
	directory := NewDirectory(Options{Shared: store})
	if merged, err := directory.SyncFromShared(t.Context()); merged != 0 || !errors.Is(err, errFixtureScan) {
		t.Fatalf("failed sync merged %d records and returned %v", merged, err)
	}
	stats := directory.Stats()
	if stats.SharedErrors != 1 || stats.SharedMerged != 0 || stats.Records != 0 {
		t.Fatalf("failed sync changed local hints: %+v", stats)
	}
}
