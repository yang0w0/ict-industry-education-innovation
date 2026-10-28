package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"
	"unsafe"
)

func TestTraceStreamingHashMatchesArraySerialization(t *testing.T) {
	for _, recs := range [][]TraceRecord{nil, {}, {{I: 1, System: "中文\n<&>"}, {I: 2, Prompt: "quoted \"text\""}}} {
		data, err := json.Marshal(recs)
		if err != nil {
			t.Fatal(err)
		}
		want := sha256.Sum256(data)
		got, err := hashTraceRecords(recs)
		if err != nil || got != hex.EncodeToString(want[:]) {
			t.Fatalf("hash=%s err=%v want=%x", got, err, want)
		}
	}
}

func TestStreamReaderReuseDoesNotCarryInvalidOrPriorContent(t *testing.T) {
	inputs := []string{
		"data: invalid\n\ndata: [DONE]\n\n",
		"data: {\"choices\":[{\"delta\":{\"content\":\"ok\"}}],\"usage\":{\"prompt_tokens\":1,\"completion_tokens\":32,\"total_tokens\":33}}\n\ndata: [DONE]\n\n",
		"",
	}
	for i, input := range inputs {
		sample := Sample{StatusCode: 200}
		var ticks int64
		measureStreamWithClock(strings.NewReader(input), &sample, time.Unix(0, 0), func() time.Time {
			ticks++
			return time.Unix(0, ticks*1000000)
		})
		if sample.ResponseComplete != (i == 1) || sample.FirstContentObserved != (i == 1) {
			t.Fatalf("stream %d carried parser state: %+v", i, sample)
		}
		if i == 1 && (sample.Error != "" || sample.CompletionTokens != 32) {
			t.Fatalf("valid stream changed: %+v", sample)
		}
	}
}

func TestTraceSharesEqualSystemWithoutChangingInput(t *testing.T) {
	system := strings.Repeat("same system 中文 ", 1000)
	recs := []TraceRecord{{I: 1, System: system}, {I: 2, AtMS: 1, System: system}, {I: 3, AtMS: 2, System: system + "different"}}
	path := filepath.Join(t.TempDir(), "trace.jsonl")
	var text strings.Builder
	for _, rec := range recs {
		data, _ := json.Marshal(rec)
		text.Write(data)
		text.WriteByte('\n')
	}
	if err := os.WriteFile(path, []byte(text.String()), 0600); err != nil {
		t.Fatal(err)
	}
	got, err := readTrace(path)
	if err != nil || !reflect.DeepEqual(got, recs) {
		t.Fatalf("trace changed: err=%v", err)
	}
	if unsafe.StringData(got[0].System) != unsafe.StringData(got[1].System) {
		t.Fatal("equal system strings are duplicated")
	}
	if unsafe.StringData(got[0].System) == unsafe.StringData(got[2].System) {
		t.Fatal("different system strings were merged")
	}
}
