package main

import (
	"bufio"
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"time"
)

type ggufMetadata struct {
	name, architecture string
	fileType           uint32
}

func readGGUFMetadata(path string) (ggufMetadata, error) {
	f, e := os.Open(path)
	if e != nil {
		return ggufMetadata{}, e
	}
	defer f.Close()
	r := bufio.NewReader(io.LimitReader(f, 8<<20))
	var magic [4]byte
	if _, e = io.ReadFull(r, magic[:]); e != nil || string(magic[:]) != "GGUF" {
		return ggufMetadata{}, errors.New("not GGUF")
	}
	var version uint32
	var tensors, count uint64
	if binary.Read(r, binary.LittleEndian, &version) != nil || (version != 2 && version != 3) || binary.Read(r, binary.LittleEndian, &tensors) != nil || binary.Read(r, binary.LittleEndian, &count) != nil || count > 32768 || tensors > 100000 {
		return ggufMetadata{}, errors.New("invalid GGUF header")
	}
	readString := func() (string, error) {
		var n uint64
		if binary.Read(r, binary.LittleEndian, &n) != nil || n > 1<<20 {
			return "", errors.New("invalid GGUF string")
		}
		b := make([]byte, n)
		_, e := io.ReadFull(r, b)
		return string(b), e
	}
	var skip func(uint32) error
	skip = func(kind uint32) error {
		var size int64
		switch kind {
		case 0, 1, 7:
			size = 1
		case 2, 3:
			size = 2
		case 4, 5, 6:
			size = 4
		case 10, 11, 12:
			size = 8
		case 8:
			_, e := readString()
			return e
		case 9:
			var element uint32
			var n uint64
			if binary.Read(r, binary.LittleEndian, &element) != nil || binary.Read(r, binary.LittleEndian, &n) != nil || n > 1000000 || element == 9 {
				return errors.New("invalid GGUF array")
			}
			for i := uint64(0); i < n; i++ {
				if e := skip(element); e != nil {
					return e
				}
			}
			return nil
		default:
			return errors.New("unsupported GGUF value type")
		}
		_, e := io.CopyN(io.Discard, r, size)
		return e
	}
	meta := ggufMetadata{}
	for i := uint64(0); i < count; i++ {
		key, e := readString()
		if e != nil {
			return meta, e
		}
		var kind uint32
		if binary.Read(r, binary.LittleEndian, &kind) != nil {
			return meta, io.ErrUnexpectedEOF
		}
		if (key == "general.name" || key == "general.architecture") && kind == 8 {
			v, e := readString()
			if e != nil {
				return meta, e
			}
			if key == "general.name" {
				meta.name = v
			} else {
				meta.architecture = v
			}
		} else if key == "general.file_type" && kind == 4 {
			if binary.Read(r, binary.LittleEndian, &meta.fileType) != nil {
				return meta, io.ErrUnexpectedEOF
			}
		} else if e := skip(kind); e != nil {
			return meta, e
		}
	}
	if meta.architecture == "" {
		return meta, errors.New("GGUF architecture missing")
	}
	return meta, nil
}

type modelLogLine struct {
	Sequence int64  `json:"sequence"`
	Text     string `json:"text"`
}
type boundedModelLog struct {
	mu        sync.Mutex
	lines     []modelLogLine
	partial   string
	sequence  int64
	truncated bool
	redact    bool
}

func (l *boundedModelLog) Write(b []byte) (int, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	original := len(b)
	if l.redact {
		l.sequence++
		l.lines = append(l.lines, modelLogLine{l.sequence, "engine output observed; raw content hidden to protect private prompts"})
		if len(l.lines) > 200 {
			l.lines = l.lines[len(l.lines)-200:]
			l.truncated = true
		}
		return original, nil
	}
	// Bound both unterminated lines and retained entries. Engine log output is not
	// used as a metric or a replacement for captured response content.
	for len(b) > 0 {
		n := len(b)
		if n > 4096 {
			n = 4096
		}
		piece := l.partial + string(b[:n])
		b = b[n:]
		parts := strings.Split(piece, "\n")
		l.partial = parts[len(parts)-1]
		if len(l.partial) > 4096 {
			l.partial = l.partial[:4096]
			l.truncated = true
		}
		for _, line := range parts[:len(parts)-1] {
			if len(line) > 2048 {
				line = line[:2048]
				l.truncated = true
			}
			l.sequence++
			l.lines = append(l.lines, modelLogLine{l.sequence, line})
			if len(l.lines) > 200 {
				l.lines = l.lines[len(l.lines)-200:]
				l.truncated = true
			}
		}
	}
	return original, nil
}
func (m *Manager) localModelLogs(w http.ResponseWriter, r *http.Request, id string) {
	cursor, _ := strconv.ParseInt(r.URL.Query().Get("cursor"), 10, 64)
	l := m.localModels
	l.mu.Lock()
	p := l.processes[id]
	l.mu.Unlock()
	if p == nil {
		reply(w, 200, map[string]any{"lines": []modelLogLine{}, "next_cursor": cursor, "truncated": false, "message": "没有本应用当前所属进程日志；不会读取未知进程日志"})
		return
	}
	p.log.mu.Lock()
	defer p.log.mu.Unlock()
	lines := []modelLogLine{}
	for _, v := range p.log.lines {
		if v.Sequence > cursor {
			lines = append(lines, v)
		}
	}
	reply(w, 200, map[string]any{"lines": lines, "next_cursor": p.log.sequence, "truncated": p.log.truncated})
}
func queryLocalGPU() ([]map[string]any, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	command := exec.CommandContext(ctx, "nvidia-smi", "--query-gpu=index,name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits")
	var output boundedModelLog
	command.Stdout = &output
	command.Stderr = io.Discard
	if e := command.Run(); e != nil {
		return nil, e
	}
	output.mu.Lock()
	defer output.mu.Unlock()
	rows := []map[string]any{}
	for _, line := range output.lines {
		fields := strings.Split(line.Text, ",")
		if len(fields) != 5 {
			continue
		}
		index, _ := strconv.Atoi(strings.TrimSpace(fields[0]))
		total, _ := strconv.ParseInt(strings.TrimSpace(fields[2]), 10, 64)
		free, _ := strconv.ParseInt(strings.TrimSpace(fields[3]), 10, 64)
		rows = append(rows, map[string]any{"index": index, "name": strings.TrimSpace(fields[1]), "memory_total_mb": total, "memory_free_mb": free, "driver_version": strings.TrimSpace(fields[4])})
	}
	return rows, nil
}
func (m *Manager) localUpdate(id, state, code, message string) {
	l := m.localModels
	l.mu.Lock()
	defer l.mu.Unlock()
	if v := l.models[id]; v != nil {
		v.State = state
		v.ErrorCode = code
		v.ErrorMessage = message
		v.Progress = message
		v.UpdatedAt = time.Now().UTC()
		if state == "error" {
			v.GatewayVerified = false
		}
		if writeJSON(l.path, l.models) != nil {
			v.State = "error"
			v.ErrorCode = "storage_error"
			v.GatewayVerified = false
		}
	}
}
func hashLocalModel(ctx context.Context, path string) (string, error) {
	f, e := os.Open(path)
	if e != nil {
		return "", e
	}
	defer f.Close()
	h := sha256.New()
	buffer := make([]byte, 1<<20)
	for {
		if e = ctx.Err(); e != nil {
			return "", e
		}
		n, re := f.Read(buffer)
		if n > 0 {
			h.Write(buffer[:n])
		}
		if re == io.EOF {
			break
		}
		if re != nil {
			return "", re
		}
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
func (m *Manager) startLocalModel(w http.ResponseWriter, r *http.Request, id string) {
	l := m.localModels
	l.mu.Lock()
	v := l.models[id]
	if v == nil {
		l.mu.Unlock()
		fail(w, 404, "not_found", "模型登记不存在")
		return
	}
	if l.processes[id] != nil || v.State == "loading" {
		copy := *v
		l.mu.Unlock()
		reply(w, 200, copy)
		return
	}
	if v.State == "interrupted" {
		l.mu.Unlock()
		fail(w, 409, "unknown_process_ownership", "旧模型进程归属未知；必须由服务器管理员确认原进程已结束后移除并重新登记，不自动占用端口或杀进程")
		return
	}
	if l.engineError != "" {
		message := l.engineError
		l.mu.Unlock()
		fail(w, 409, "engine_unavailable", message)
		return
	}
	if v.Device != "cpu" {
		l.mu.Unlock()
		fail(w, 409, "unsupported_device", "本资源包仅含经过验证的CPU引擎；不会静默换设备或安装GPU驱动")
		return
	}
	if v.Format != "gguf" {
		l.mu.Unlock()
		fail(w, 409, "unsupported_engine", "此Hugging Face模型没有经过验证的独立vLLM运行环境")
		return
	}
	for otherID, p := range l.processes {
		if otherID != id && p != nil {
			l.mu.Unlock()
			fail(w, 409, "model_resource_busy", "当前CPU推理设备已有本应用加载实例；先停止原实例，避免重复占用内存")
			return
		}
	}
	for _, other := range l.models {
		if other.State == "interrupted" {
			l.mu.Unlock()
			fail(w, 409, "unknown_process_ownership", "存在尚未核清的旧模型实例；不会重复加载占用内存，请由服务器管理员先确认旧实例及登记状态")
			return
		}
	}
	l.mu.Unlock()
	lease, e := m.probeLease()
	if e != nil {
		fail(w, 409, "resource_busy", e.Error())
		return
	}
	l.mu.Lock()
	v = l.models[id]
	if v == nil {
		l.mu.Unlock()
		m.releaseProbe(lease)
		fail(w, 404, "not_found", "模型登记不存在")
		return
	}
	if l.processes[id] != nil || v.State == "loading" {
		copy := *v
		l.mu.Unlock()
		m.releaseProbe(lease)
		reply(w, 200, copy)
		return
	}
	v.State = "loading"
	v.ErrorCode = ""
	v.ErrorMessage = ""
	v.Progress = "校验模型与推理引擎指纹"
	v.UpdatedAt = time.Now().UTC()
	copy := *v
	e = writeJSON(l.path, l.models)
	l.mu.Unlock()
	if e != nil {
		m.releaseProbe(lease)
		fail(w, 500, "storage_error", "加载状态未持久化，未启动进程")
		return
	}
	go func() { defer m.releaseProbe(lease); m.loadLocalModel(id) }()
	reply(w, 202, copy)
}
func (m *Manager) loadLocalModel(id string) {
	l := m.localModels
	l.mu.Lock()
	record := *l.models[id]
	l.mu.Unlock()
	ctx, cancel := context.WithTimeout(context.Background(), 180*time.Second)
	defer cancel()
	p, e := l.safePath(record.Path)
	if e != nil {
		m.localUpdate(id, "error", "model_path_changed", e.Error())
		return
	}
	enginePath := filepath.Join(l.engineRoot, filepath.FromSlash(l.engine.Engine.Path))
	resolved, e := filepath.EvalSymlinks(enginePath)
	if e != nil || !contained(l.engineRoot, resolved) || hashFile(resolved) != l.engine.Engine.SHA256 {
		m.localUpdate(id, "error", "engine_hash_mismatch", "固定版本推理引擎文件缺失、越界或SHA256不符，未启动")
		return
	}
	if l.engine.Engine.Platform != "linux-x64" || runtime.GOOS != "linux" || runtime.GOARCH != "amd64" {
		m.localUpdate(id, "error", "unsupported_platform", "CPU引擎仅支持Linux x64")
		return
	}
	info, e := os.Stat(p)
	if e != nil {
		m.localUpdate(id, "error", "weights_unavailable", "模型权重不可读取")
		return
	}
	hardware := m.localHardware()
	memory := hardware["memory"].(map[string]int64)
	required := info.Size()*2 + int64(record.ContextLength)*512*1024
	if memory["available_bytes"] > 0 && required > memory["available_bytes"] {
		m.localUpdate(id, "error", "insufficient_memory", fmt.Sprintf("可用内存%d MiB，保守加载预算%d MiB；未启动，不自动换模型", memory["available_bytes"]>>20, required>>20))
		return
	}
	digest, e := hashLocalModel(ctx, p)
	if e != nil {
		m.localUpdate(id, "error", "model_hash_failed", "模型读取或完整SHA256计算未完成")
		return
	}
	after, e := os.Stat(p)
	candidate, inspectErr := l.inspect(p)
	if e != nil || after.Size() != info.Size() || after.ModTime() != info.ModTime() || inspectErr != nil || candidate.Format != record.Format || candidate.Architecture != record.Architecture || !candidate.Supported {
		m.localUpdate(id, "error", "model_changed", "权重或元数据在登记/校验后发生变化；请重新扫描登记")
		return
	}
	if record.Purpose != "generation" {
		valid := false
		for _, candidate := range l.engine.Models {
			candidatePath, _ := filepath.EvalSymlinks(filepath.Join(l.engineRoot, filepath.FromSlash(candidate.Path)))
			valid = valid || (candidatePath == p && candidate.SHA256 == digest && candidate.Purpose == record.Purpose)
		}
		if !valid {
			m.localUpdate(id, "error", "purpose_not_verified", "独立资源清单没有对应模型指纹及用途，未加载")
			return
		}
	}
	port := 0
	for value := m.c.LocalPortStart; value <= m.c.LocalPortEnd; value++ {
		listener, err := net.Listen("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(value)))
		if err == nil {
			port = value
			listener.Close()
			break
		}
	}
	if port == 0 {
		m.localUpdate(id, "error", "model_port_busy", "本应用独立推理端口范围已被占用，未终止其他服务")
		return
	}
	args := []string{"--model", p, "--alias", record.ModelID, "--host", "127.0.0.1", "--port", strconv.Itoa(port), "--ctx-size", strconv.Itoa(record.ContextLength), "--threads", "2", "--parallel", "1", "--n-gpu-layers", "0", "--no-webui"}
	if record.Purpose == "embedding" {
		args = append(args, "--embedding", "--pooling", "cls")
	} else if record.Purpose == "rerank" {
		args = append(args, "--reranking")
	}
	cmd := exec.Command(resolved, args...)
	cmd.Dir = l.engineRoot
	runtimePath, runtimeErr := filepath.EvalSymlinks(filepath.Join(l.engineRoot, filepath.FromSlash(l.engine.Engine.RuntimeSearchPath)))
	if runtimeErr != nil || !contained(l.engineRoot, runtimePath) {
		m.localUpdate(id, "error", "engine_runtime_invalid", "引擎动态库目录缺失或超出独立资源包")
		return
	}
	cmd.Env = append(os.Environ(), "LD_LIBRARY_PATH="+runtimePath)
	log := &boundedModelLog{redact: true}
	cmd.Stdout = log
	cmd.Stderr = log
	if e = cmd.Start(); e != nil {
		m.localUpdate(id, "error", "engine_start_failed", "所属推理进程启动失败；检查Linux架构、运行依赖和固定引擎资源包")
		return
	}
	owned := &ownedLocalProcess{cmd: cmd, done: make(chan struct{}), log: log}
	loaded := false
	defer func() {
		if !loaded {
			m.terminateLocalProcess(id)
		}
	}()
	l.mu.Lock()
	v := l.models[id]
	v.ModelSHA256 = digest
	v.EngineVersion = l.engine.Engine.Version
	v.PID = cmd.Process.Pid
	v.Port = port
	v.ProcessStarted = true
	v.State = "process_started"
	v.Progress = "所属进程已启动，等待健康检查"
	l.processes[id] = owned
	_ = writeJSON(l.path, l.models)
	l.mu.Unlock()
	go func() {
		defer close(owned.done)
		_ = cmd.Wait()
		l.mu.Lock()
		if l.processes[id] == owned {
			delete(l.processes, id)
			if v := l.models[id]; v != nil {
				v.ProcessStarted = false
				v.Healthy = false
				v.GatewayVerified = false
				v.PID = 0
				if v.State != "stopped" && v.State != "error" && v.State != "interrupted" {
					v.State = "error"
					v.ErrorCode = "engine_exited"
					v.ErrorMessage = "本应用所属推理进程已退出，请查看有界启动日志"
				}
				_ = writeJSON(l.path, l.models)
			}
		}
		l.mu.Unlock()
		m.mu.Lock()
		if c, ok := m.models[record.ModelID]; ok {
			c.Status = "stopped"
			m.models[record.ModelID] = c
			_ = writeJSON(filepath.Join(m.c.DataDir, "models.json"), m.models)
		}
		m.mu.Unlock()
	}()
	base := "http://127.0.0.1:" + strconv.Itoa(port)
	client := &http.Client{Timeout: 2 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	healthy := false
	for ctx.Err() == nil {
		select {
		case <-owned.done:
			m.localUpdate(id, "error", "engine_exited", "推理进程在就绪前退出")
			return
		default:
		}
		response, err := client.Get(base + "/health")
		if err == nil {
			io.Copy(io.Discard, io.LimitReader(response.Body, 4096))
			response.Body.Close()
			if response.StatusCode == 200 {
				healthy = true
				break
			}
		}
		time.Sleep(250 * time.Millisecond)
	}
	if !healthy {
		m.terminateLocalProcess(id)
		m.localUpdate(id, "error", "model_loading_timeout", "模型180秒内未就绪；已结束本应用所属进程，不无限重试")
		return
	}
	l.mu.Lock()
	v = l.models[id]
	v.Healthy = true
	v.State = "healthy"
	v.Progress = "健康检查通过，正在经网关验证"
	_ = writeJSON(l.path, l.models)
	l.mu.Unlock()
	if record.Purpose != "generation" {
		m.localUpdate(id, "healthy", "", "依赖进程健康；尚未由L3功能校验确认语义复用能力")
		loaded = true
		return
	}
	c := modelConnection{ID: id, ModelID: record.ModelID, BaseURL: base, Mode: "real", Status: "pending_verification", TokenObservationProfile: tokenObservationProfileVerified}
	m.mu.Lock()
	m.models[record.ModelID] = c
	_ = writeJSON(filepath.Join(m.c.DataDir, "models.json"), m.models)
	m.mu.Unlock()
	registration := gatewayModelRegistration{Name: record.ModelID, BackendModel: record.ModelID, CacheRevision: "local-" + digest + "-" + newID(), Endpoints: []gatewayEndpointRegistration{{ID: "managed-" + c.ID, URL: strings.TrimRight(m.c.ConnectorURL, "/") + "/connectors/" + c.ID}}}
	response, e := httpJSON(ctx, "POST", strings.TrimRight(m.c.GatewayURL, "/")+"/admin/models", m.adminKey, registration)
	status := 0
	if e == nil {
		status = response.StatusCode
		io.Copy(io.Discard, io.LimitReader(response.Body, 16384))
		response.Body.Close()
	}
	if e != nil || status < 200 || status >= 300 || !m.registrationMatches(ctx, registration) || !m.waitEndpoint(ctx, record.ModelID, "managed-"+c.ID) {
		m.localUpdate(id, "error", "gateway_registration_failed", fmt.Sprintf("本地进程健康，但网关注册或实际模型/endpoint/cache revision回读失败，HTTP=%d；未标记可用", status))
		return
	}
	m.localUpdate(id, "gateway_verifying", "", "通过自有网关发起一次明确的就绪探测；不计为性能验收")
	probe := map[string]any{"model": record.ModelID, "messages": []any{map[string]string{"role": "user", "content": "Say hello in one short sentence."}}, "max_tokens": 16, "stream": true, "stream_options": map[string]bool{"include_usage": true}}
	response, e = httpJSON(ctx, "POST", modelURL(m.c.GatewayURL, "chat/completions"), m.gatewayKey, probe)
	valid := false
	status = 0
	if e == nil {
		status = response.StatusCode
		valid = status == 200 && strings.HasPrefix(strings.ToLower(response.Header.Get("Content-Type")), "text/event-stream") && validStream(response.Body)
		response.Body.Close()
	}
	if !valid {
		m.localUpdate(id, "error", "gateway_stream_invalid", fmt.Sprintf("未经网关收到有效内容及正常结束，HTTP=%d；未标记模型可用", status))
		return
	}
	l.mu.Lock()
	v = l.models[id]
	if l.processes[id] != owned || !v.ProcessStarted {
		l.mu.Unlock()
		m.localUpdate(id, "error", "engine_exited", "网关验证完成前所属进程已退出")
		return
	}
	m.mu.Lock()
	c.Status = "ready"
	m.models[record.ModelID] = c
	e = writeJSON(filepath.Join(m.c.DataDir, "models.json"), m.models)
	m.mu.Unlock()
	if e != nil {
		l.mu.Unlock()
		m.localUpdate(id, "error", "storage_error", "经网关验证成功但状态保存失败，未宣称就绪")
		return
	}
	v.GatewayVerified = true
	v.State = "ready"
	v.Progress = "本地权重→所属推理进程→自有网关流式验证完成"
	v.UpdatedAt = time.Now().UTC()
	e = writeJSON(l.path, l.models)
	l.mu.Unlock()
	if e != nil {
		m.localUpdate(id, "error", "storage_error", "就绪状态未持久化；结束所属进程")
		return
	}
	loaded = true
}
func (m *Manager) terminateLocalProcess(id string) bool {
	l := m.localModels
	l.mu.Lock()
	p := l.processes[id]
	l.mu.Unlock()
	if p == nil {
		return true
	}
	_ = p.cmd.Process.Signal(os.Interrupt)
	select {
	case <-p.done:
		return true
	case <-time.After(3 * time.Second):
		_ = p.cmd.Process.Kill()
		select {
		case <-p.done:
			return true
		case <-time.After(3 * time.Second):
		}
	}
	m.mu.Lock()
	m.blocked = true
	m.mu.Unlock()
	m.localUpdate(id, "interrupted", "owned_process_exit_unknown", "所属进程未在有限期限退出；保留资源标记待核对")
	return false
}
func (m *Manager) stopLocalModel(w http.ResponseWriter, r *http.Request, id string) {
	m.mu.Lock()
	busy := m.probeActive
	for taskID := range m.jobs {
		if task := m.tasks[taskID]; task != nil && task.Model == "local-"+id {
			busy = true
		}
	}
	m.mu.Unlock()
	if busy {
		fail(w, 409, "model_in_use", "模型加载/验证或活动任务尚未结束；先停止发送并排空，不能直接卸载")
		return
	}
	lease, leaseError := m.probeLease()
	if leaseError != nil {
		fail(w, 409, "resource_busy", leaseError.Error())
		return
	}
	defer m.releaseProbe(lease)
	l := m.localModels
	l.mu.Lock()
	v := l.models[id]
	if v == nil {
		l.mu.Unlock()
		fail(w, 404, "not_found", "模型登记不存在")
		return
	}
	if v.State == "interrupted" {
		l.mu.Unlock()
		fail(w, 409, "unknown_process_ownership", "不自动终止旧PID或未明确接管的实例")
		return
	}
	v.State = "stopped"
	v.GatewayVerified = false
	l.mu.Unlock()
	if !m.terminateLocalProcess(id) {
		fail(w, 409, "owned_process_exit_unknown", "所属进程退出未确认，不能宣称已卸载")
		return
	}
	if !m.removeLocalGatewayModel(r.Context(), "local-"+id) {
		m.localUpdate(id, "error", "gateway_unregister_failed", "所属进程已结束，但网关摘除未确认；权重保留")
		fail(w, 502, "gateway_unregister_failed", "所属进程已结束，但网关登记未确认摘除")
		return
	}
	l.mu.Lock()
	v = l.models[id]
	v.ProcessStarted = false
	v.Healthy = false
	v.PID = 0
	v.Progress = "已停止本应用所属进程；原始模型权重保留"
	v.UpdatedAt = time.Now().UTC()
	copy := *v
	e := writeJSON(l.path, l.models)
	l.mu.Unlock()
	if e != nil {
		fail(w, 500, "storage_error", "停止状态保存失败")
		return
	}
	reply(w, 200, copy)
}

// This only removes a model created by this manager; it never edits installation
// configuration or unregisters another model whose name happens to be supplied.
func (m *Manager) removeLocalGatewayModel(ctx context.Context, modelID string) bool {
	m.mu.Lock()
	connection, exists := m.models[modelID]
	if exists && (!strings.HasPrefix(modelID, "local-") || connection.ID != strings.TrimPrefix(modelID, "local-")) {
		m.mu.Unlock()
		return false
	}
	m.mu.Unlock()
	if !exists {
		return true
	}
	response, e := httpJSON(ctx, "DELETE", strings.TrimRight(m.c.GatewayURL, "/")+"/admin/models?name="+url.QueryEscape(modelID), m.adminKey, nil)
	if e != nil {
		return false
	}
	io.Copy(io.Discard, io.LimitReader(response.Body, 16384))
	response.Body.Close()
	if response.StatusCode < 200 || response.StatusCode > 299 {
		return false
	}
	response, e = httpJSON(ctx, "GET", strings.TrimRight(m.c.GatewayURL, "/")+"/admin/models", m.adminKey, nil)
	if e != nil {
		return false
	}
	var topology struct {
		OK     bool `json:"ok"`
		Models []struct {
			Name string `json:"name"`
		} `json:"models"`
	}
	decodeErr := json.NewDecoder(io.LimitReader(response.Body, 1<<20)).Decode(&topology)
	response.Body.Close()
	if decodeErr != nil || response.StatusCode != 200 || !topology.OK {
		return false
	}
	for _, model := range topology.Models {
		if model.Name == modelID {
			return false
		}
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	delete(m.models, modelID)
	if writeJSON(filepath.Join(m.c.DataDir, "models.json"), m.models) != nil {
		connection.Status = "stopped"
		m.models[modelID] = connection
		m.blocked = true
		return false
	}
	return true
}
func (m *Manager) stopOwnedLocalModels() {
	if m.localModels == nil {
		return
	}
	l := m.localModels
	l.mu.Lock()
	ids := []string{}
	for id := range l.processes {
		ids = append(ids, id)
	}
	l.mu.Unlock()
	for _, id := range ids {
		m.terminateLocalProcess(id)
	}
}
