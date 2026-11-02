package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"sync"
	"time"
)

type standardRun struct {
	ID                   string    `json:"id"`
	ApprovalID           string    `json:"approval_id"`
	State                string    `json:"state"`
	Created              time.Time `json:"created_at"`
	Updated              time.Time `json:"updated_at"`
	MaterialVerified     bool      `json:"material_verified"`
	DeploymentAuthorized bool      `json:"deployment_authorized"`
	AccountingSealed     bool      `json:"accounting_sealed"`
	Validity             *bool     `json:"validity"`
	Verdict              string    `json:"verdict"`
	Message              string    `json:"message"`
	CurrentWindow        int       `json:"current_window"`
	CompletedWindows     int       `json:"completed_windows"`
	TotalWindows         int       `json:"total_windows"`
	ResultAvailable      bool      `json:"result_available"`
	IdempotencyKey       string    `json:"-"`
	ResultSHA256         string    `json:"-"`
}
type storedStandardRun struct {
	Run          standardRun `json:"run"`
	Key          string      `json:"idempotency_key"`
	ResultSHA256 string      `json:"result_sha256,omitempty"`
}
type standardProcess struct {
	stop             chan struct{}
	once             sync.Once
	lease            *os.File
	stopGraceSeconds int
}

func (p *standardProcess) requestStop() { p.once.Do(func() { close(p.stop) }) }
func standardActive(state string) bool {
	return state == "queued" || state == "running" || state == "stopping"
}
func (m *Manager) standardRunPath(id, name string) string {
	return filepath.Join(m.standard.root, "runs", id, name)
}
func (m *Manager) persistStandardRun(run *standardRun) error {
	return writeJSON(m.standardRunPath(run.ID, "run.json"), storedStandardRun{Run: *run, Key: run.IdempotencyKey, ResultSHA256: run.ResultSHA256})
}
func (m *Manager) stopStandardRunsLocked() {
	if m.standard != nil {
		for _, process := range m.standard.active {
			process.requestStop()
		}
	}
}

func (m *Manager) executeStandard(w http.ResponseWriter, r *http.Request, approvalID string) {
	var q struct{}
	if !decode(w, r, &q) {
		return
	}
	key := r.Header.Get("Idempotency-Key")
	if len(key) < 8 || len(key) > 128 {
		fail(w, 400, "invalid_idempotency_key", "Idempotency-Key 长度须为 8–128")
		return
	}
	m.mu.Lock()
	if id := m.standard.keys[key]; id != "" {
		run := *m.standard.runs[id]
		m.mu.Unlock()
		if run.ApprovalID != approvalID {
			fail(w, 409, "idempotency_conflict", "相同幂等键对应不同批准材料")
		} else {
			reply(w, 200, run)
		}
		return
	}
	full := len(m.standard.runs) >= 1000
	m.mu.Unlock()
	if full {
		fail(w, 409, "history_capacity", "标准运行历史已满；原证据保留")
		return
	}
	approval, payload, bundle, files, e := m.readStandardApproval(approvalID)
	if e != nil || !approval.ExecutionAdmitted {
		fail(w, 409, "standard_not_admitted", "批准签名、有效期、资源或已安装冻结协议 runner 未通过准入")
		return
	}
	runner, e := m.standardRunner()
	if e != nil {
		fail(w, 409, "standard_not_admitted", e.Error())
		return
	}
	lease, e := m.probeLease()
	if e != nil {
		fail(w, 409, "resource_busy", e.Error())
		return
	}
	id := newID()
	now := time.Now().UTC()
	run := &standardRun{ID: id, ApprovalID: approvalID, State: "queued", Created: now, Updated: now, MaterialVerified: true, DeploymentAuthorized: true, Message: "signed materials persisted; waiting for owned frozen-protocol runner", TotalWindows: len(payload.Windows), IdempotencyKey: key}
	m.mu.Lock()
	if existing := m.standard.keys[key]; existing != "" {
		copy := *m.standard.runs[existing]
		m.mu.Unlock()
		m.releaseProbe(lease)
		if copy.ApprovalID != approvalID {
			fail(w, 409, "idempotency_conflict", "相同幂等键对应不同批准材料")
		} else {
			reply(w, 200, copy)
		}
		return
	}
	// No subprocess starts until its immutable private inputs, identity and lease
	// marker are durable. A partial write preserves the marker for reconciliation.
	e = os.Mkdir(m.standardRunPath(id, ""), 0700)
	if e == nil {
		e = os.Mkdir(m.standardRunPath(id, "assets"), 0700)
	}
	if e == nil {
		e = os.Mkdir(m.standardRunPath(id, "output"), 0700)
	}
	if e == nil {
		e = writeJSON(m.standardRunPath(id, "bundle.json"), bundle)
	}
	if e == nil {
		for name, data := range files {
			e = os.WriteFile(filepath.Join(m.standardRunPath(id, "assets"), name), data, 0600)
			if e != nil {
				break
			}
		}
	}
	if e == nil {
		e = m.persistStandardRun(run)
	}
	if e == nil {
		e = writeJSON(m.resource.LeasePath+".json", map[string]any{"schema": "acceptance-standard-resource-lease-v1", "run_id": id, "approval_sha256": approvalID, "resource_id": m.resource.ResourceID, "manager_pid": os.Getpid(), "created_at": now})
	}
	if e != nil {
		m.blocked = true
		m.mu.Unlock()
		m.releaseProbe(lease)
		fail(w, 500, "storage_error", "标准运行身份/材料未完整持久化；资源保留待核对")
		return
	}
	process := &standardProcess{lease: lease, stop: make(chan struct{}), stopGraceSeconds: runner.StopGraceSeconds}
	m.standard.runs[id] = run
	m.standard.keys[key] = id
	m.standard.active[id] = process
	copy := *run
	m.mu.Unlock()
	go m.runStandard(id, process, runner, payload)
	reply(w, 201, copy)
}

type standardRunnerEvent struct {
	Event        string `json:"event"`
	Window       int    `json:"window_index"`
	PairID       string `json:"pair_id"`
	Arm          string `json:"arm"`
	ResultSHA256 string `json:"result_sha256"`
}
type standardEventSink struct {
	mu                         sync.Mutex
	pending                    []byte
	windows                    []standardWindow
	started, completed         int
	active, finalized, invalid bool
	resultHash                 string
	progress                   func(int, int)
}

func (s *standardEventSink) Write(b []byte) (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	original := len(b)
	for len(b) > 0 {
		i := bytes.IndexByte(b, '\n')
		n := len(b)
		if i >= 0 {
			n = i
		}
		if len(s.pending)+n > 64<<10 {
			s.invalid = true
			s.pending = nil
			return original, nil
		}
		s.pending = append(s.pending, b[:n]...)
		b = b[n:]
		if i < 0 {
			break
		}
		b = b[1:]
		line := bytes.TrimSpace(s.pending)
		s.pending = nil
		if len(line) == 0 {
			continue
		}
		var event standardRunnerEvent
		if s.finalized || strictStandardJSON(line, &event) != nil {
			s.invalid = true
			continue
		}
		switch event.Event {
		case "window_started":
			if s.active || event.Window != s.completed+1 || event.Window > len(s.windows) || event.Window < 1 {
				s.invalid = true
				continue
			}
			window := s.windows[event.Window-1]
			if window.PairID != event.PairID || window.Arm != event.Arm {
				s.invalid = true
				continue
			}
			s.active = true
			s.started = event.Window
		case "window_finished":
			if !s.active || event.Window != s.started || event.Window < 1 || event.Window > len(s.windows) {
				s.invalid = true
				continue
			}
			window := s.windows[event.Window-1]
			if window.PairID != event.PairID || window.Arm != event.Arm {
				s.invalid = true
				continue
			}
			s.active = false
			s.completed++
		case "FINALIZED":
			if s.active || !validStandardHash(event.ResultSHA256) {
				s.invalid = true
				continue
			}
			s.finalized = true
			s.resultHash = event.ResultSHA256
		default:
			s.invalid = true
		}
		if s.progress != nil {
			s.progress(s.started, s.completed)
		}
	}
	return original, nil
}

type standardRunnerResult struct {
	Schema             string          `json:"schema"`
	ApprovalSHA256     string          `json:"approval_sha256"`
	ResourceID         string          `json:"resource_id"`
	ProtocolSHA256     string          `json:"protocol_sha256"`
	AccountingComplete bool            `json:"accounting_complete"`
	OutputsClosed      bool            `json:"outputs_closed"`
	ResourceReleased   bool            `json:"resource_released"`
	Validity           *bool           `json:"validity"`
	Verdict            string          `json:"verdict"`
	Report             json.RawMessage `json:"report"`
}

func (m *Manager) runStandard(id string, process *standardProcess, manifest standardRunnerManifest, payload standardPayload) {
	// A queued response is not permission to reuse a key or runner which expired,
	// was revoked or changed on disk before the owned process actually starts.
	m.mu.Lock()
	approvalID := m.standard.runs[id].ApprovalID
	m.mu.Unlock()
	approval, _, admittedBundle, _, validationErr := m.readStandardApproval(approvalID)
	if validationErr != nil || !approval.ExecutionAdmitted || hashFile(manifest.RunnerPath) != manifest.RunnerSHA256 {
		m.finishStandard(id, process, nil, false, "standard admission changed before process launch", true)
		return
	}
	select {
	case <-process.stop:
		m.finishStandard(id, process, nil, false, "stop requested before runner launch; no workload dispatched", true)
		return
	default:
	}
	cmd := exec.Command(manifest.RunnerPath, "--acceptance-bundle", m.standardRunPath(id, "bundle.json"), "--asset-dir", m.standardRunPath(id, "assets"), "--output-dir", m.standardRunPath(id, "output"), "--resource-manifest", m.c.ResourceManifest, "--control-stdin")
	cmd.Dir = m.standardRunPath(id, "")
	cmd.Env = append(os.Environ(), "ROUTECACHE_STANDARD_GATEWAY_KEY="+m.gatewayKey)
	cmd.Stderr = io.Discard
	cmd.WaitDelay = 5 * time.Second
	sink := &standardEventSink{windows: payload.Windows, progress: func(started, completed int) {
		m.mu.Lock()
		defer m.mu.Unlock()
		run := m.standard.runs[id]
		run.CurrentWindow = started
		run.CompletedWindows = completed
		run.Updated = time.Now().UTC()
		if m.persistStandardRun(run) != nil {
			process.requestStop()
		}
	}}
	cmd.Stdout = sink
	stdin, e := cmd.StdinPipe()
	if e != nil {
		m.finishStandard(id, process, nil, false, "runner control pipe unavailable", true)
		return
	}
	m.mu.Lock()
	run := m.standard.runs[id]
	if run.State != "stopping" {
		run.State = "running"
	}
	run.Updated = time.Now().UTC()
	run.Message = "owned frozen-protocol runner executing signed D/O windows serially"
	e = m.persistStandardRun(run)
	m.mu.Unlock()
	if e != nil {
		stdin.Close()
		m.finishStandard(id, process, nil, false, "runner state persistence failed", true)
		return
	}
	if e = cmd.Start(); e != nil {
		stdin.Close()
		m.finishStandard(id, process, nil, false, "installed frozen-protocol runner could not start", true)
		return
	}
	if writeJSON(m.standardRunPath(id, "process.json"), map[string]any{"pid": cmd.Process.Pid, "runner_sha256": manifest.RunnerSHA256, "approval_sha256": approval.ID, "started_at": time.Now().UTC()}) != nil {
		process.requestStop()
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	allowedDuration := time.Duration(manifest.MaxRunSeconds) * time.Second
	if untilExpiry := time.Until(payload.ExpiresAt); untilExpiry < allowedDuration {
		allowedDuration = untilExpiry
	}
	deadlineAt := time.Now().Add(allowedDuration)
	deadline := time.NewTimer(allowedDuration)
	defer deadline.Stop()
	ticker := time.NewTicker(time.Second)
	defer ticker.Stop()
	var grace *time.Timer
	var graceC <-chan time.Time
	stop := process.stop
	stopped, forced, storageFailed, timedOut := false, false, false, false
	var waitErr error
	for {
		select {
		case <-stop:
			stopped = true
			stop = nil
			grace = time.NewTimer(time.Duration(manifest.StopGraceSeconds) * time.Second)
			graceC = grace.C
			go func() {
				_ = json.NewEncoder(stdin).Encode(map[string]string{"op": "stop", "reason": "manager_stop_or_shutdown"})
			}()
		case <-deadline.C:
			timedOut = true
			process.requestStop()
		case <-ticker.C:
			if keys, e := m.standardTrust(time.Now().UTC()); e != nil || keys[admittedBundle.KeyID] == nil {
				process.requestStop()
			}
			if size, e := directoryBytes(m.standardRunPath(id, ""), m.c.MaxTaskBytes); e != nil || size >= m.c.MaxTaskBytes {
				storageFailed = true
				process.requestStop()
			}
		case <-graceC:
			forced = true
			_ = cmd.Process.Kill()
			graceC = nil
			select {
			case waitErr = <-done:
			case <-time.After(6 * time.Second):
				waitErr = errors.New("owned runner exit unknown")
			}
			goto exited
		case waitErr = <-done:
			goto exited
		}
	}
exited:
	timedOut = timedOut || !time.Now().Before(deadlineAt)
	if grace != nil {
		grace.Stop()
	}
	stdin.Close()
	select {
	case <-process.stop:
		stopped = true
	default:
	}
	sink.mu.Lock()
	finalized, invalid, completed, resultHash := sink.finalized, sink.invalid || len(bytes.TrimSpace(sink.pending)) > 0, sink.completed, sink.resultHash
	sink.mu.Unlock()
	data, readErr := readStandardFile(m.standardRunPath(id, filepath.Join("output", "result.json")), 2<<20)
	var result standardRunnerResult
	valid := !timedOut && !forced && !storageFailed && knownChildExit(waitErr) && finalized && !invalid && readErr == nil && standardHash(data) == resultHash && strictStandardJSON(data, &result) == nil && result.Schema == "routecache-standard-runner-result-v1" && result.ApprovalSHA256 == approval.ID && result.ResourceID == payload.ResourceID && result.ProtocolSHA256 == payload.ProtocolSHA256 && result.AccountingComplete && result.OutputsClosed && result.ResourceReleased && len(result.Report) > 0 && len(result.Verdict) <= 64
	if result.Validity != nil && *result.Validity && (stopped || completed != len(payload.Windows)) {
		valid = false
	}
	if result.Verdict == "PASS" && (result.Validity == nil || !*result.Validity) {
		valid = false
	}
	if !valid {
		message := "runner final result, signed window sequence, output closure or resource accounting could not be verified"
		if timedOut {
			message = "runner exceeded admitted deadline; original outputs retained and resource reconciliation required"
		}
		m.finishStandard(id, process, nil, false, message, false)
		return
	}
	m.mu.Lock()
	m.standard.runs[id].ResultSHA256 = resultHash
	m.mu.Unlock()
	m.finishStandard(id, process, &result, true, "runner result retained unchanged; no manager-generated performance verdict", true)
}
func (m *Manager) finishStandard(id string, process *standardProcess, result *standardRunnerResult, sealed bool, message string, clearLease bool) {
	m.mu.Lock()
	run := m.standard.runs[id]
	run.State = "failed"
	run.Updated = time.Now().UTC()
	run.Message = message
	run.AccountingSealed = sealed
	if sealed && result != nil {
		run.State = "completed"
		run.Validity = result.Validity
		run.Verdict = result.Verdict
		run.ResultAvailable = true
	}
	if m.persistStandardRun(run) != nil {
		run.State = "failed"
		run.Validity = nil
		run.ResultAvailable = false
		clearLease = false
	}
	if !clearLease {
		m.blocked = true
	}
	delete(m.standard.active, id)
	m.mu.Unlock()
	m.releaseProbe(process.lease)
}
func (m *Manager) standardRunRoute(w http.ResponseWriter, r *http.Request, parts []string) {
	m.mu.Lock()
	if len(parts) == 0 && r.Method == "GET" {
		items := []standardRun{}
		for _, run := range m.standard.runs {
			items = append(items, *run)
		}
		sort.Slice(items, func(i, j int) bool { return items[i].Created.After(items[j].Created) })
		m.mu.Unlock()
		reply(w, 200, map[string]any{"items": items, "next_cursor": ""})
		return
	}
	if len(parts) == 0 || !validID(parts[0]) || m.standard.runs[parts[0]] == nil {
		m.mu.Unlock()
		fail(w, 404, "not_found", "标准运行不存在")
		return
	}
	run := m.standard.runs[parts[0]]
	if len(parts) == 1 && r.Method == "GET" {
		copy := *run
		m.mu.Unlock()
		reply(w, 200, copy)
		return
	}
	if len(parts) == 2 && parts[1] == "stop" && r.Method == "POST" {
		if process := m.standard.active[run.ID]; process != nil {
			run.State = "stopping"
			run.Updated = time.Now().UTC()
			run.Message = "stop requested; waiting for runner to drain and close original evidence"
			if m.persistStandardRun(run) != nil {
				m.blocked = true
			}
			process.requestStop()
		}
		copy := *run
		m.mu.Unlock()
		reply(w, 200, copy)
		return
	}
	if len(parts) == 2 && parts[1] == "result" && r.Method == "GET" {
		id, available, expectedHash := run.ID, run.ResultAvailable, run.ResultSHA256
		m.mu.Unlock()
		if !available {
			fail(w, 409, "result_not_closed", "标准 runner 结果尚未可靠关闭")
			return
		}
		b, e := readStandardFile(m.standardRunPath(id, filepath.Join("output", "result.json")), 2<<20)
		if e != nil || !validStandardHash(expectedHash) || standardHash(b) != expectedHash {
			fail(w, 500, "result_unavailable", "原始 runner 结果不可读")
			return
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_, _ = w.Write(b)
		return
	}
	m.mu.Unlock()
	fail(w, 405, "method_not_allowed", "标准运行操作无效")
}
