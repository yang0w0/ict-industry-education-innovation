package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net/http"
	"os"
	"strconv"
)

const pointHistoryLimit = 3600
const pointHistoryBytes = 4 << 20

type PointHistory struct {
	TaskID            string   `json:"task_id"`
	Items             []Point  `json:"items"`
	SnapshotSequence  uint64   `json:"snapshot_sequence"`
	OldestSequence    *uint64  `json:"oldest_retained_sequence"`
	NewestSequence    *uint64  `json:"newest_retained_sequence"`
	OldestElapsed     *float64 `json:"oldest_retained_elapsed_seconds"`
	NewestElapsed     *float64 `json:"newest_retained_elapsed_seconds"`
	SequenceAvailable bool     `json:"sequence_available"`
	HistoryAvailable  bool     `json:"history_available"`
	HistoryTruncated  bool     `json:"history_truncated"`
	GapBeforeFirst    bool     `json:"gap_before_first"`
}

func readPointHistory(path string) ([]Point, bool, error) {
	f, e := os.Open(path)
	if os.IsNotExist(e) {
		return nil, false, nil
	}
	if e != nil {
		return nil, false, e
	}
	defer f.Close()
	b, e := io.ReadAll(io.LimitReader(f, pointHistoryBytes+1))
	if e != nil {
		return nil, true, e
	}
	if len(b) > pointHistoryBytes {
		return nil, true, errors.New("point history exceeds byte capacity")
	}
	d := json.NewDecoder(bytes.NewReader(b))
	token, e := d.Token()
	if e != nil {
		return nil, true, errors.New("point history invalid")
	}
	if token == nil {
		if d.Decode(&struct{}{}) != io.EOF {
			return nil, true, errors.New("point history trailing data")
		}
		return nil, true, nil
	}
	if token != json.Delim('[') {
		return nil, true, errors.New("point history must be an array")
	}
	points := make([]Point, 0, pointHistoryLimit)
	for d.More() {
		if len(points) >= pointHistoryLimit {
			return nil, true, errors.New("point history exceeds point capacity")
		}
		var p Point
		if d.Decode(&p) != nil {
			return nil, true, errors.New("point history invalid")
		}
		points = append(points, p)
	}
	if token, e = d.Token(); e != nil || token != json.Delim(']') || d.Decode(&struct{}{}) != io.EOF {
		return nil, true, errors.New("point history trailing or invalid data")
	}
	return points, true, nil
}

// The retained range is calculated before applying a caller's cursor and limit.
// Old files without a sequence remain readable but never gain invented sequence IDs.
func pointWindow(id string, points []Point, snapshotSequence uint64, available bool, limit int, after *uint64) (PointHistory, error) {
	out := PointHistory{TaskID: id, Items: []Point{}, SnapshotSequence: snapshotSequence, HistoryAvailable: available, SequenceAvailable: true}
	if len(points) > pointHistoryLimit {
		return out, errors.New("point capacity exceeded")
	}
	for i, p := range points {
		if math.IsNaN(p.Elapsed) || math.IsInf(p.Elapsed, 0) || p.Elapsed < 0 || i > 0 && p.Elapsed < points[i-1].Elapsed {
			return out, errors.New("point time order invalid")
		}
		if p.Sequence == 0 {
			out.SequenceAvailable = false
		} else if i > 0 && points[i-1].Sequence > 0 && p.Sequence <= points[i-1].Sequence {
			return out, errors.New("point sequence order invalid")
		}
	}
	if len(points) > 0 {
		first, last := points[0], points[len(points)-1]
		out.OldestElapsed = &first.Elapsed
		out.NewestElapsed = &last.Elapsed
		if out.SequenceAvailable {
			if last.Sequence > snapshotSequence {
				return out, errors.New("point range exceeds snapshot sequence")
			}
			out.OldestSequence = &first.Sequence
			out.NewestSequence = &last.Sequence
			out.HistoryTruncated = first.Sequence > 1
		}
	} else if snapshotSequence > 0 {
		out.SequenceAvailable = false
	}
	if !available || !out.SequenceAvailable {
		out.GapBeforeFirst = snapshotSequence > 0 || len(points) > 0
	}
	if after != nil && out.SequenceAvailable && *after > snapshotSequence {
		return out, errors.New("point cursor ahead of snapshot")
	}
	selected := points
	if after != nil && out.SequenceAvailable {
		start := 0
		for start < len(selected) && selected[start].Sequence <= *after {
			start++
		}
		selected = selected[start:]
	}
	if len(selected) > limit {
		selected = selected[len(selected)-limit:]
		out.HistoryTruncated = true
	}
	if len(selected) > 0 {
		if out.SequenceAvailable {
			expected := uint64(1)
			if after != nil {
				expected = *after + 1
			}
			out.GapBeforeFirst = selected[0].Sequence > expected
		}
		if selected[0].GapBefore {
			out.GapBeforeFirst = true
		}
		out.Items = append(out.Items, selected...)
		for i := 1; i < len(out.Items); i++ {
			if out.Items[i].Elapsed-out.Items[i-1].Elapsed > 2.5 || out.SequenceAvailable && out.Items[i].Sequence > out.Items[i-1].Sequence+1 {
				out.Items[i].GapBefore = true
			}
		}
	}
	return out, nil
}

func (m *Manager) taskPoints(w http.ResponseWriter, r *http.Request, id string) {
	var after *uint64
	if raw, ok := r.URL.Query()["after_sequence"]; ok {
		if len(raw) != 1 || raw[0] == "" {
			fail(w, 400, "invalid_point_cursor", "图点序列游标无效")
			return
		}
		v, e := strconv.ParseUint(raw[0], 10, 64)
		if e != nil {
			fail(w, 400, "invalid_point_cursor", "图点序列游标必须为非负整数")
			return
		}
		after = &v
	}
	var points []Point
	var sequence uint64
	available := false
	m.mu.Lock()
	j := m.jobs[id]
	if j != nil {
		points = append([]Point{}, j.points...)
		sequence = j.snapshot.Sequence
		available = true
	}
	m.mu.Unlock()
	if j == nil {
		var e error
		points, available, e = readPointHistory(m.taskPath(id, "points.json"))
		if e != nil {
			fail(w, 500, "point_history_invalid", "历史图点损坏或超过容量，未截断为有效历史")
			return
		}
		var snapshot Snapshot
		if e = readJSONFile(m.taskPath(id, "snapshot.json"), &snapshot); e == nil {
			sequence = snapshot.Sequence
		} else if len(points) > 0 {
			fail(w, 500, "point_history_invalid", "缺少匹配快照，无法确认历史序列范围")
			return
		}
	}
	window, e := pointWindow(id, points, sequence, available, boundedLimit(r, pointHistoryLimit, pointHistoryLimit), after)
	if e != nil {
		if after != nil && window.SequenceAvailable && *after > sequence {
			fail(w, 409, "point_cursor_ahead", "客户端序列超出当前任务快照，请重新加载该任务历史")
			return
		}
		fail(w, 500, "point_history_invalid", "图点顺序或序列范围无效，未伪造恢复数据")
		return
	}
	reply(w, 200, window)
}
