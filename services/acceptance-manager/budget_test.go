package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func assertNoBudgetSideEffects(t *testing.T, m *Manager, expectedDirectories int, launches *atomic.Int64) {
	t.Helper()
	entries, e := os.ReadDir(m.taskPath("", ""))
	if e != nil {
		t.Fatal(e)
	}
	if len(entries) != expectedDirectories || len(m.jobs) != 0 || len(m.keys) != 0 || launches.Load() != 0 {
		t.Fatalf("rejected request changed state: directories=%d jobs=%d keys=%d launches=%d", len(entries), len(m.jobs), len(m.keys), launches.Load())
	}
	for _, path := range []string{m.resource.LeasePath, m.resource.LeasePath + ".json"} {
		if _, e = os.Stat(path); !os.IsNotExist(e) {
			t.Fatalf("rejected request touched resource path %s: %v", path, e)
		}
	}
}

func TestRequestBudgetTenRejectsElevenInputsWithoutSideEffects(t *testing.T) {
	for _, mode := range []string{"mock", "real", "replay"} {
		t.Run(mode, func(t *testing.T) {
			m := testManager(t)
			m.c.MaxRequests = 10
			var launches atomic.Int64
			m.launch = func(*job, TaskRequest) { launches.Add(1) }
			q := taskRequest()
			q.Mode = mode
			if mode != "mock" {
				q.Mock = nil
			}
			q.Inputs = make([]string, 11)
			for i := range q.Inputs {
				q.Inputs[i] = fmt.Sprintf("input-%d", i+1)
			}
			w := call(t, m, "POST", "/tasks", "budget-overflow-01", q)
			if w.Code != 400 {
				t.Fatalf("expected HTTP 400, got %d: %s", w.Code, w.Body.String())
			}
			var failure apiError
			if json.Unmarshal(w.Body.Bytes(), &failure) != nil || failure.Code != "request_budget_exceeded" || failure.Field != "inputs" || failure.Line != 11 {
				t.Fatalf("missing precise budget error: %s", w.Body.String())
			}
			if len(m.tasks) != 0 {
				t.Fatal("rejected request became a task")
			}
			assertNoBudgetSideEffects(t, m, 0, &launches)
		})
	}
}

func TestPrepareCannotIncreaseBudgetOrCreateTrace(t *testing.T) {
	m := testManager(t)
	m.c.MaxRequests = 10
	q := taskRequest()
	q.Inputs = make([]string, 11)
	for i := range q.Inputs {
		q.Inputs[i] = "keep-every-record"
	}
	task := &Task{ID: strings.Repeat("b", 32), Created: time.Now().UTC()}
	if j, e := m.prepare(task, q); e == nil || j != nil {
		t.Fatal("prepare silently enlarged the request budget")
	}
	var launches atomic.Int64
	assertNoBudgetSideEffects(t, m, 0, &launches)
}

func TestBudgetBoundaryPreservesAllTenRecords(t *testing.T) {
	m := testManager(t)
	m.c.MaxRequests = 10
	q := taskRequest()
	q.Inputs = make([]string, 10)
	for i := range q.Inputs {
		q.Inputs[i] = fmt.Sprintf("exact-input-%d", i+1)
	}
	w := call(t, m, "POST", "/tasks", "budget-boundary-01", q)
	if w.Code != 201 {
		t.Fatal(w.Body.String())
	}
	var task Task
	if json.Unmarshal(w.Body.Bytes(), &task) != nil {
		t.Fatal("invalid task")
	}
	j := m.jobs[task.ID]
	if j.planned != 10 {
		t.Fatalf("planned count changed: %d", j.planned)
	}
	f, e := os.Open(m.taskPath(task.ID, "trace.jsonl"))
	if e != nil {
		t.Fatal(e)
	}
	defer f.Close()
	scan := bufio.NewScanner(f)
	count := 0
	for scan.Scan() {
		var row struct {
			Index  int    `json:"i"`
			Prompt string `json:"prompt"`
		}
		if json.Unmarshal(scan.Bytes(), &row) != nil || count >= len(q.Inputs) || row.Index != count+1 || row.Prompt != q.Inputs[count] {
			t.Fatal("accepted trace truncated, reordered or changed input")
		}
		count++
	}
	if scan.Err() != nil || count != 10 {
		t.Fatalf("trace count %d: %v", count, scan.Err())
	}
}

func TestReplayRejectsSourcePlanAboveNewBudgetAndPreservesSource(t *testing.T) {
	m := testManager(t)
	m.c.MaxRequests = 10
	var launches atomic.Int64
	m.launch = func(*job, TaskRequest) { launches.Add(1) }
	id := strings.Repeat("a", 32)
	q := taskRequest()
	m.tasks[id] = &Task{ID: id, State: "finalized", Mode: "mock", Kind: "custom", Model: q.Model, Concurrency: q.Concurrency, Duration: q.Duration}
	if e := os.Mkdir(m.taskPath(id, ""), 0700); e != nil {
		t.Fatal(e)
	}
	if e := writeJSON(m.taskPath(id, "plan.json"), map[string]any{"planned": 11}); e != nil {
		t.Fatal(e)
	}
	if e := writeJSON(m.taskPath(id, "request.json"), q); e != nil {
		t.Fatal(e)
	}
	planBefore := hashFile(m.taskPath(id, "plan.json"))
	requestBefore := hashFile(m.taskPath(id, "request.json"))
	q.Mode = "replay"
	q.Mock = nil
	q.ReplayID = id
	w := call(t, m, "POST", "/tasks", "replay-new-budget-01", q)
	var failure apiError
	if w.Code != 400 || json.Unmarshal(w.Body.Bytes(), &failure) != nil || failure.Code != "request_budget_exceeded" || failure.Field != "replay_id" {
		t.Fatalf("oversized source replay admitted: %d %s", w.Code, w.Body.String())
	}
	if len(m.tasks) != 1 || m.tasks[id].State != "finalized" || hashFile(m.taskPath(id, "plan.json")) != planBefore || hashFile(m.taskPath(id, "request.json")) != requestBefore {
		t.Fatal("source replay evidence was modified")
	}
	assertNoBudgetSideEffects(t, m, 1, &launches)
}

func TestBudgetChangeDoesNotRelaunchAnExistingIdempotentTask(t *testing.T) {
	m := testManager(t)
	q := taskRequest()
	q.Inputs = []string{"one", "two", "three", "four"}
	w := call(t, m, "POST", "/tasks", "budget-existing-01", q)
	if w.Code != 201 {
		t.Fatal(w.Body.String())
	}
	var first Task
	_ = json.Unmarshal(w.Body.Bytes(), &first)
	m.c.MaxRequests = 3
	w = call(t, m, "POST", "/tasks", "budget-existing-01", q)
	var retry Task
	_ = json.Unmarshal(w.Body.Bytes(), &retry)
	if w.Code != 200 || retry.ID != first.ID || len(m.tasks) != 1 || len(m.jobs) != 1 {
		t.Fatal("budget change broke lookup-only idempotent retry")
	}
	w = call(t, m, "POST", "/tasks", "budget-new-key-01", q)
	if w.Code != 400 {
		t.Fatal("new task bypassed reduced budget")
	}
}
