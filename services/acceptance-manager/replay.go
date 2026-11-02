package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"os"
	"reflect"
	"time"
)

type replaySource struct {
	ID        string
	Start     time.Time
	End       time.Time
	Samples   map[int]liveSample
	Intervals map[int]interval
	Original  Task
}

// Replay only consumes actual private captured records. It never contacts a gateway,
// starts Mock/loadgen, invents points, or upgrades the source's acceptance status.
// prepareReplay is called while the manager state mutex is held.
func (m *Manager) prepareReplay(j *job, t *Task, q TaskRequest) (*job, error) {
	if e := m.validateCreateBudget(q); e != nil {
		return nil, errors.New(e.Message)
	}
	if !validID(q.ReplayID) {
		return nil, errors.New("请指定已采集历史任务 replay_id")
	}
	source := m.tasks[q.ReplayID]
	if source == nil || !terminalState(source.State) || source.Mode == "replay" {
		return nil, errors.New("回放源必须为已经关闭的真实采集任务")
	}
	j.tokenProfile = normalizedTokenProfile(source.TokenObservationProfile)
	t.TokenObservationProfile = j.tokenProfile
	var original TaskRequest
	b, e := os.ReadFile(m.taskPath(q.ReplayID, "request.json"))
	if e != nil || json.Unmarshal(b, &original) != nil {
		return nil, errors.New("回放源配置无法读取")
	}
	if q.Model != original.Model || q.Concurrency != original.Concurrency || q.Duration != original.Duration || q.SystemPrompt != original.SystemPrompt || !reflect.DeepEqual(q.Inputs, original.Inputs) {
		return nil, errors.New("回放必须复用源任务配置；修改输入应建立新自定义测试")
	}
	s := &replaySource{ID: q.ReplayID, Samples: map[int]liveSample{}, Intervals: map[int]interval{}, Original: *source}
	f, e := os.Open(m.taskPath(q.ReplayID, "samples.jsonl"))
	if e != nil {
		return nil, errors.New("回放源无已采集请求")
	}
	scan := bufio.NewScanner(f)
	scan.Buffer(make([]byte, 4096), 1<<20)
	for scan.Scan() {
		var v liveSample
		if json.Unmarshal(scan.Bytes(), &v) != nil || v.Index < 1 || v.Index > m.c.MaxRequests || len(s.Samples) >= m.c.MaxRequests {
			f.Close()
			return nil, errors.New("回放源样本无效或超限")
		}
		sanitizeTokenMetric(&v, j.tokenProfile)
		s.Samples[v.Index] = v
		if v.Started != nil && (s.Start.IsZero() || v.Started.Before(s.Start)) {
			s.Start = *v.Started
		}
		if v.Terminal != nil && v.Terminal.After(s.End) {
			s.End = *v.Terminal
		}
	}
	e = scan.Err()
	f.Close()
	if e != nil || len(s.Samples) == 0 || s.Start.IsZero() || s.End.IsZero() {
		return nil, errors.New("回放源没有完整时间范围")
	}
	_, e = matchingEvents(m.taskPath(q.ReplayID, "lifecycle.jsonl"), 1, "", 4, 64<<10)
	if e != nil {
		return nil, errors.New("回放源生命周期无效")
	}
	f, e = os.Open(m.taskPath(q.ReplayID, "lifecycle.jsonl"))
	if e != nil {
		return nil, errors.New("回放源生命周期缺失")
	}
	scan = bufio.NewScanner(f)
	scan.Buffer(make([]byte, 4096), 1<<20)
	for scan.Scan() {
		var v lifecycle
		if json.Unmarshal(scan.Bytes(), &v) != nil || v.Index < 1 || v.Index > 100000 || v.Schema != "loadgen_http_lifecycle_v1" {
			f.Close()
			return nil, errors.New("回放源生命周期格式错误")
		}
		entry := s.Intervals[v.Index]
		entry.RunID = v.RunID
		switch v.Event {
		case "http_start":
			entry.Start = time.Unix(0, v.AtNS).UTC()
		case "http_terminal":
			entry.Terminal = time.Unix(0, v.AtNS).UTC()
		default:
			f.Close()
			return nil, errors.New("回放源生命周期事件无效")
		}
		s.Intervals[v.Index] = entry
	}
	e = scan.Err()
	f.Close()
	if e != nil {
		return nil, e
	}
	j.replay = s
	j.planned = len(s.Samples)
	t.Mock = original.Mock
	var snapshot Snapshot
	if b, e := os.ReadFile(m.taskPath(q.ReplayID, "snapshot.json")); e == nil && json.Unmarshal(b, &snapshot) == nil {
		j.snapshot.PlannedRepeatRatio = snapshot.PlannedRepeatRatio
	}
	return j, nil
}

func shiftTime(p *time.Time, delta time.Duration) *time.Time {
	if p == nil {
		return nil
	}
	v := p.Add(delta)
	return &v
}
func (m *Manager) runReplay(j *job, q TaskRequest) {
	m.mu.Lock()
	t := m.tasks[j.id]
	t.State = "running"
	t.Message = "正在回放已采集记录；没有新请求发往网关，源任务的失败状态不会升级"
	t.Updated = time.Now().UTC()
	j.started = t.Updated
	delta := j.started.Sub(j.replay.Start)
	if m.persist(t) != nil {
		m.mu.Unlock()
		m.finishFailure(j, "回放状态持久化失败", true)
		return
	}
	m.mu.Unlock()
	span := j.replay.End.Sub(j.replay.Start)
	tick := time.NewTicker(time.Second)
	defer tick.Stop()
	stopped := false
	for {
		now := time.Now().UTC()
		elapsed := now.Sub(j.started)
		capturedAt := j.replay.Start.Add(elapsed)
		m.mu.Lock()
		for id, v := range j.replay.Intervals {
			entry := interval{RunID: v.RunID}
			if !v.Start.IsZero() && !v.Start.After(capturedAt) {
				entry.Start = v.Start.Add(delta)
			}
			if !v.Terminal.IsZero() && !v.Terminal.After(capturedAt) {
				entry.Terminal = v.Terminal.Add(delta)
			}
			if !entry.Start.IsZero() {
				j.intervals[id] = entry
			}
		}
		j.control.Granted = len(j.intervals)
		for id, v := range j.replay.Samples {
			if v.Terminal == nil || v.Terminal.After(capturedAt) {
				continue
			}
			v.Started = shiftTime(v.Started, delta)
			v.HTTPStarted = shiftTime(v.HTTPStarted, delta)
			v.Terminal = shiftTime(v.Terminal, delta)
			v.Finished = shiftTime(v.Finished, delta)
			j.samples[id] = v
		}
		m.aggregate(j, now)
		snap := j.snapshot
		points := append([]Point{}, j.points...)
		m.mu.Unlock()
		if writeJSON(m.taskPath(j.id, "snapshot.json"), snap) != nil || writeJSON(m.taskPath(j.id, "points.json"), points) != nil {
			m.finishFailure(j, "回放快照持久化失败", true)
			return
		}
		if elapsed >= span || stopped {
			break
		}
		select {
		case <-j.stop:
			stopped = true
		case <-tick.C:
		}
	}
	m.mu.Lock()
	t = m.tasks[j.id]
	t.State = "finalized"
	t.ReportAvailable = true
	t.Message = "回放已关闭；所有数值来自原采集证据，无新增负载或正式验收结论"
	t.Updated = time.Now().UTC()
	m.aggregate(j, t.Updated)
	report := map[string]any{"schema": "routecache-acceptance-replay-report-v1", "version": version, "task": *t, "snapshot": j.snapshot, "source_task_id": j.replay.ID, "source_state": j.replay.Original.State, "source_report_available": j.replay.Original.ReportAvailable, "formal_acceptance": false, "generated_load": false, "stopped_early": stopped}
	e := writeJSON(m.taskPath(j.id, "report.json"), report)
	if e == nil {
		e = writeJSON(m.taskPath(j.id, "snapshot.json"), j.snapshot)
	}
	if e == nil {
		e = m.persist(t)
	}
	if e != nil {
		t.State = "failed"
		t.ReportAvailable = false
		t.Message = "回放封存失败"
		_ = m.persist(t)
	}
	delete(m.jobs, j.id)
	m.mu.Unlock()
}
