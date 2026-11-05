package main

import (
	"bufio"
	"encoding/json"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"
)

func TestLiveSamplesAreCompletePrivateAndDoNotInventTPOT(t *testing.T) {
	path := filepath.Join(t.TempDir(), "live.jsonl")
	w, err := newLiveSampleWriter(path)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := newLiveSampleWriter(path); err == nil {
		t.Fatal("overwrote existing evidence")
	}
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			w.write(Sample{TraceIndex: i + 1, StartedAt: time.Now(), StatusCode: 200, ResponseComplete: true, CacheState: "HIT", CacheLayer: "L3", FirstContentObserved: true, FirstContentElapsedNS: 1000000, TotalElapsedNS: 2000000, CompletionTokens: 32, ClientTPOTState: "not_applicable"})
		}(i)
	}
	wg.Wait()
	if err := w.failure(); err != nil {
		t.Fatal(err)
	}
	w.close()
	f, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	seen := map[int]bool{}
	scanner := bufio.NewScanner(f)
	for scanner.Scan() {
		var row map[string]any
		if err := json.Unmarshal(scanner.Bytes(), &row); err != nil {
			t.Fatal(err)
		}
		index := int(row["trace_index"].(float64))
		if seen[index] {
			t.Fatal("duplicate completion")
		}
		seen[index] = true
		if row["tpot_ms"] != nil || row["decode_tpot_ms"] != nil || row["ttft_ms"] != float64(1) || row["failed"] != false {
			t.Fatal("measurement states lost")
		}
		for _, key := range []string{"prompt", "system", "api_key", "authorization", "error"} {
			if _, ok := row[key]; ok {
				t.Fatal("private field exported")
			}
		}
	}
	if scanner.Err() != nil || len(seen) != 64 {
		t.Fatal("lost complete JSON lines")
	}
	var absent *liveSampleWriter
	absent.write(Sample{})
	if absent.failure() != nil {
		t.Fatal("disabled observer failed")
	}
	absent.close()
}

func TestLiveSamplesReportWriteFailure(t *testing.T) {
	w, err := newLiveSampleWriter(filepath.Join(t.TempDir(), "live.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	w.close()
	w.write(Sample{})
	if w.failure() == nil {
		t.Fatal("ignored observation failure")
	}
}

func TestLiveSamplesReportBufferedFlushFailure(t *testing.T) {
	w, err := newLiveSampleWriter(filepath.Join(t.TempDir(), "live.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(w.close)
	if err := w.file.Close(); err != nil {
		t.Fatal(err)
	}
	w.write(Sample{TraceIndex: 1})
	if w.failure() == nil {
		t.Fatal("buffered write failure was hidden")
	}
}

func TestLiveSamplesBecomeVisibleBeforeClose(t *testing.T) {
	path := filepath.Join(t.TempDir(), "live.jsonl")
	w, err := newLiveSampleWriter(path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(w.close)
	w.write(Sample{TraceIndex: 17})
	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		var row map[string]any
		if len(data) > 0 && json.Unmarshal(data, &row) == nil && row["trace_index"] == float64(17) {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal("a low-rate completion never became visible while running")
}

func TestLiveTPOTUsesCanonicalSampleValue(t *testing.T) {
	path := filepath.Join(t.TempDir(), "live.jsonl")
	w, err := newLiveSampleWriter(path)
	if err != nil {
		t.Fatal(err)
	}
	w.write(Sample{ClientTPOTState: "valid", CompletionTokens: 32, TPOTMS: 1.23456789})
	w.close()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var row map[string]any
	if err := json.Unmarshal(data, &row); err != nil {
		t.Fatal(err)
	}
	if row["tpot_ms"] != float64(1.23456789) {
		t.Fatal("observer recomputed the canonical TPOT")
	}
}
