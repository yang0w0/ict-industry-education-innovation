package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func pointSequence(first, last uint64) []Point {
	points := make([]Point, 0, last-first+1)
	for n := first; n <= last; n++ {
		points = append(points, Point{Sequence: n, Elapsed: float64(n)})
	}
	return points
}
func sequenceCursor(v uint64) *uint64 { return &v }

func TestPointRecoveryRetainedRangeAndLimitGaps(t *testing.T) {
	points := pointSequence(1, 5)
	limited, e := pointWindow("task", points, 5, true, 2, nil)
	if e != nil || len(limited.Items) != 2 || limited.Items[0].Sequence != 4 || limited.OldestSequence == nil || *limited.OldestSequence != 1 || *limited.NewestSequence != 5 || !limited.HistoryTruncated || !limited.GapBeforeFirst {
		t.Fatalf("limited range: %+v %v", limited, e)
	}
	recovered, e := pointWindow("task", points, 5, true, 2, sequenceCursor(3))
	if e != nil || len(recovered.Items) != 2 || recovered.GapBeforeFirst || recovered.HistoryTruncated {
		t.Fatalf("contiguous recovery incorrectly gapped: %+v %v", recovered, e)
	}
	retained := pointSequence(5, 8)
	lost, e := pointWindow("task", retained, 8, true, 3600, sequenceCursor(2))
	if e != nil || !lost.GapBeforeFirst || !lost.HistoryTruncated || *lost.OldestSequence != 5 {
		t.Fatal("lost retention range was hidden")
	}
	known, e := pointWindow("task", retained, 8, true, 3600, sequenceCursor(6))
	if e != nil || known.GapBeforeFirst || !known.HistoryTruncated || known.Items[0].Sequence != 7 {
		t.Fatal("earlier retention loss was confused with this reconnect's gap")
	}
}

func TestPointRecoveryLegacyAndMissingHistoryDoNotInventSequences(t *testing.T) {
	legacy := []Point{{Elapsed: 1}, {Elapsed: 2}}
	window, e := pointWindow("legacy", legacy, 8, true, 3600, sequenceCursor(4))
	if e != nil || window.SequenceAvailable || window.OldestSequence != nil || window.NewestSequence != nil || !window.GapBeforeFirst || len(window.Items) != 2 || window.Items[0].Sequence != 0 {
		t.Fatal("legacy points acquired invented sequence identities")
	}
	missing, e := pointWindow("missing", nil, 8, false, 3600, sequenceCursor(4))
	if e != nil || missing.HistoryAvailable || missing.SequenceAvailable || !missing.GapBeforeFirst || len(missing.Items) != 0 {
		t.Fatal("unavailable historical interval presented as restored")
	}
}

func TestPointRecoveryRejectsCorruptOrderAndMarksInternalGaps(t *testing.T) {
	for _, points := range [][]Point{{{Sequence: 2, Elapsed: 2}, {Sequence: 1, Elapsed: 3}}, {{Sequence: 1, Elapsed: 3}, {Sequence: 2, Elapsed: 2}}, pointSequence(1, 2)} {
		snapshot := uint64(2)
		if len(points) > 0 && points[0].Sequence == 1 && points[0].Elapsed == 1 {
			snapshot = 1
		}
		if _, e := pointWindow("corrupt", points, snapshot, true, 3600, nil); e == nil {
			t.Fatal("corrupt point order or snapshot range accepted")
		}
	}
	points := []Point{{Sequence: 1, Elapsed: 1}, {Sequence: 3, Elapsed: 2}, {Sequence: 4, Elapsed: 6}}
	window, e := pointWindow("gap", points, 4, true, 3600, nil)
	if e != nil || !window.Items[1].GapBefore || !window.Items[2].GapBefore || points[1].GapBefore {
		t.Fatal("internal missing observations connected or source mutated")
	}
}

func TestPointHistoryFileLimitsAndTrailingData(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "points.json")
	for _, body := range []string{strings.Repeat(" ", pointHistoryBytes+1), "[" + strings.Repeat("{},", pointHistoryLimit) + "{}]", "[]{}", "{\"items\":[]}"} {
		if e := os.WriteFile(path, []byte(body), 0600); e != nil {
			t.Fatal(e)
		}
		if _, _, e := readPointHistory(path); e == nil {
			t.Fatal("oversized or malformed history accepted")
		}
	}
	if e := writeJSON(path, pointSequence(1, pointHistoryLimit)); e != nil {
		t.Fatal(e)
	}
	points, available, e := readPointHistory(path)
	if e != nil || !available || len(points) != pointHistoryLimit {
		t.Fatalf("bounded complete history rejected: %d %v", len(points), e)
	}
}

func TestPointEndpointBoundsAndCursorValidation(t *testing.T) {
	m := testManager(t)
	id := strings.Repeat("c", 32)
	m.tasks[id] = &Task{ID: id, State: "finalized", Mode: "mock"}
	if e := os.Mkdir(m.taskPath(id, ""), 0700); e != nil {
		t.Fatal(e)
	}
	points := pointSequence(6, 3605)
	if e := writeJSON(m.taskPath(id, "points.json"), points); e != nil {
		t.Fatal(e)
	}
	if e := writeJSON(m.taskPath(id, "snapshot.json"), Snapshot{TaskID: id, Sequence: 3605}); e != nil {
		t.Fatal(e)
	}
	w := call(t, m, "GET", "/tasks/"+id+"/points?limit=999999&after_sequence=2", "", nil)
	var restored PointHistory
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &restored) != nil || len(restored.Items) != pointHistoryLimit || !restored.GapBeforeFirst || *restored.OldestSequence != 6 || restored.SnapshotSequence != 3605 {
		t.Fatalf("history endpoint unbounded or missing gap: %d", w.Code)
	}
	for _, query := range []string{"after_sequence=-1", "after_sequence=", "after_sequence=abc", "after_sequence=1&after_sequence=2"} {
		if w := call(t, m, "GET", "/tasks/"+id+"/points?"+query, "", nil); w.Code != 400 {
			t.Fatalf("bad cursor accepted: %s", query)
		}
	}
	if w := call(t, m, "GET", "/tasks/"+id+"/points?after_sequence=3606", "", nil); w.Code != 409 {
		t.Fatal("future cursor did not require reset")
	}
}

func TestAggregateSequencesTrackSnapshotsAndObservedGaps(t *testing.T) {
	m := testManager(t)
	q := taskRequest()
	w := call(t, m, "POST", "/tasks", "chart-sequence-01", q)
	var task Task
	if w.Code != 201 || json.Unmarshal(w.Body.Bytes(), &task) != nil {
		t.Fatal("create failed")
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	j := m.jobs[task.ID]
	j.started = time.Now().UTC()
	m.aggregate(j, j.started)
	m.aggregate(j, j.started.Add(time.Second))
	m.aggregate(j, j.started.Add(5*time.Second))
	if len(j.points) != 3 || j.points[2].Sequence != j.snapshot.Sequence || !j.points[2].GapBefore || j.points[1].GapBefore {
		t.Fatal("snapshot point identity or sampling gap lost")
	}
}
