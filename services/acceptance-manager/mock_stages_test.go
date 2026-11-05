package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMockStagesRetainActualRequestIdentity(t *testing.T) {
	path := filepath.Join(t.TempDir(), "mock-stages.jsonl")
	data := "startup log\n" +
		`{"event":"mock_request_stages","request_id":"other","prefill_wall_ms":1}` + "\n" +
		`{"event":"mock_request_stages","request_id":"req_cold_2","prefill_wall_ms":180,"node_id":"acceptance-mock-task"}` + "\n"
	if e := os.WriteFile(path, []byte(data), 0600); e != nil {
		t.Fatal(e)
	}
	rows, e := matchingEvents(path, 0, "req_cold_2", 4, 64<<10)
	if e != nil || len(rows) != 1 || !strings.Contains(string(rows[0]), `"prefill_wall_ms":180`) {
		t.Fatalf("actual cold request stage missing: %s %v", rows, e)
	}
	if rows, e := matchingEvents(path, 0, "unknown", 4, 64<<10); e != nil || len(rows) != 0 {
		t.Fatal("unobserved request acquired another request's stages")
	}
}
