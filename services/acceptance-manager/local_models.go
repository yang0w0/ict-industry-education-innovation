package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Server paths never refer to the observing Windows client's filesystem.
type localCandidate struct {
	ID           string   `json:"id"`
	Path         string   `json:"path"`
	Name         string   `json:"name"`
	Format       string   `json:"format"`
	Architecture string   `json:"architecture"`
	Quantization string   `json:"quantization"`
	Purposes     []string `json:"purposes"`
	Supported    bool     `json:"supported"`
	Reason       string   `json:"reason"`
	State        string   `json:"state"`
	Bytes        int64    `json:"bytes"`
}
type localModelRecord struct {
	ID              string    `json:"id"`
	ModelID         string    `json:"model_id"`
	DisplayName     string    `json:"display_name"`
	Path            string    `json:"path"`
	Purpose         string    `json:"purpose"`
	Format          string    `json:"format"`
	Architecture    string    `json:"architecture"`
	Quantization    string    `json:"quantization"`
	State           string    `json:"state"`
	ErrorCode       string    `json:"error_code"`
	ErrorMessage    string    `json:"error_message"`
	ModelSHA256     string    `json:"model_sha256"`
	EngineID        string    `json:"engine_id"`
	EngineVersion   string    `json:"engine_version"`
	Device          string    `json:"device"`
	ContextLength   int       `json:"context_length"`
	PID             int       `json:"pid"`
	Registered      bool      `json:"registered"`
	ProcessStarted  bool      `json:"process_started"`
	Healthy         bool      `json:"healthy"`
	GatewayVerified bool      `json:"gateway_verified"`
	Port            int       `json:"internal_port"`
	Progress        string    `json:"progress"`
	UpdatedAt       time.Time `json:"updated_at"`
}
type localEngineManifest struct {
	Schema string `json:"schema"`
	Engine struct {
		Name              string   `json:"name"`
		Version           string   `json:"version"`
		Platform          string   `json:"platform"`
		Path              string   `json:"path"`
		SHA256            string   `json:"sha256"`
		RuntimeSearchPath string   `json:"runtime_search_path"`
		Formats           []string `json:"formats"`
		Purposes          []string `json:"purposes"`
		GPUIncluded       bool     `json:"gpu_included"`
	} `json:"engine"`
	Models []struct {
		Path         string `json:"path"`
		SHA256       string `json:"sha256"`
		Purpose      string `json:"purpose"`
		Architecture string `json:"architecture"`
		Name         string `json:"name"`
	} `json:"models"`
}
type ownedLocalProcess struct {
	cmd  *exec.Cmd
	done chan struct{}
	log  *boundedModelLog
}
type localModelManager struct {
	mu          sync.Mutex
	models      map[string]*localModelRecord
	processes   map[string]*ownedLocalProcess
	roots       []string
	engine      localEngineManifest
	engineRoot  string
	engineError string
	path        string
}

func (m *Manager) initLocalModels() error {
	l := &localModelManager{models: map[string]*localModelRecord{}, processes: map[string]*ownedLocalProcess{}, path: filepath.Join(m.c.DataDir, "local-models.json")}
	m.localModels = l
	if len(m.c.LocalModelRoots) > 16 {
		return errors.New("at most sixteen specific model roots are supported")
	}
	for _, root := range m.c.LocalModelRoots {
		resolved, e := filepath.EvalSymlinks(root)
		if e != nil || !filepath.IsAbs(resolved) || filepath.Dir(resolved) == resolved {
			return errors.New("local_model_roots must name existing specific server directories, never a disk root")
		}
		info, e := os.Stat(resolved)
		if e != nil || !info.IsDir() {
			return errors.New("local model root is not a directory")
		}
		l.roots = append(l.roots, filepath.Clean(resolved))
	}
	if b, e := os.ReadFile(l.path); e == nil {
		if len(b) > 2<<20 || json.Unmarshal(b, &l.models) != nil {
			return errors.New("local model registry invalid")
		}
		for _, v := range l.models {
			if v == nil {
				return errors.New("local model registry contains null")
			}
			if v.ProcessStarted || v.State == "loading" || v.GatewayVerified {
				v.State = "interrupted"
				v.ErrorCode = "ownership_not_recovered"
				v.ErrorMessage = "管理服务已重启；旧 PID 不自动接管或终止，请确认原实例已结束后重新加载"
			}
			v.ProcessStarted = false
			v.Healthy = false
			v.GatewayVerified = false
			v.PID = 0
		}
	} else if !os.IsNotExist(e) {
		return e
	}
	if m.c.LocalEngineManifest != "" {
		if !filepath.IsAbs(m.c.LocalEngineManifest) {
			l.engineError = "推理引擎清单必须为服务器绝对路径"
			return nil
		}
		b, e := os.ReadFile(m.c.LocalEngineManifest)
		if e != nil || len(b) > 1<<20 || json.Unmarshal(b, &l.engine) != nil || l.engine.Schema != "routecache_inference_engine_v1" {
			l.engineError = "独立推理引擎清单缺失或无效"
		} else {
			l.engineRoot = filepath.Dir(m.c.LocalEngineManifest)
			if l.engine.Engine.Name != "llama.cpp" || l.engine.Engine.Version != "b7626" || l.engine.Engine.Platform != "linux-x64" || len(l.engine.Engine.SHA256) != 64 {
				l.engineError = "推理引擎版本或平台不在支持矩阵"
			}
		}
	} else {
		l.engineError = "未安装固定版本 llama.cpp CPU 推理引擎资源包"
	}
	return nil
}
func contained(root, path string) bool {
	rel, e := filepath.Rel(root, path)
	return e == nil && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator)) && !filepath.IsAbs(rel)
}
func (l *localModelManager) safePath(raw string) (string, error) {
	if !filepath.IsAbs(raw) || len(raw) > 4096 {
		return "", errors.New("请填写服务器上的绝对模型路径")
	}
	p, e := filepath.EvalSymlinks(raw)
	if e != nil {
		return "", errors.New("服务器路径不存在或不可读取")
	}
	for _, root := range l.roots {
		if contained(root, p) {
			return p, nil
		}
	}
	return "", errors.New("路径不在安装时批准的模型根目录内；不会扫描整盘")
}
func boundedJSON(path string, value any) error {
	f, e := os.Open(path)
	if e != nil {
		return e
	}
	defer f.Close()
	b, e := io.ReadAll(io.LimitReader(f, (256<<10)+1))
	if e != nil || len(b) > 256<<10 {
		return errors.New("model config exceeds 256 KiB")
	}
	return json.Unmarshal(b, value)
}
func candidateID(path string, info os.FileInfo) string {
	v := sha256.Sum256([]byte(fmt.Sprintf("%s\x00%d\x00%d", path, info.Size(), info.ModTime().UnixNano())))
	return hex.EncodeToString(v[:16])
}
func (l *localModelManager) inspect(path string) (localCandidate, error) {
	info, e := os.Stat(path)
	if e != nil {
		return localCandidate{}, e
	}
	c := localCandidate{ID: candidateID(path, info), Path: path, Name: filepath.Base(path), State: "weights_only", Bytes: info.Size(), Purposes: []string{}}
	if info.IsDir() {
		var config struct {
			ModelType     string          `json:"model_type"`
			Architectures []string        `json:"architectures"`
			Quantization  json.RawMessage `json:"quantization_config"`
			AutoMap       json.RawMessage `json:"auto_map"`
		}
		if e = boundedJSON(filepath.Join(path, "config.json"), &config); e != nil {
			return c, e
		}
		c.Format = "huggingface"
		c.Purposes = []string{"generation"}
		c.Architecture = config.ModelType
		if len(config.Architectures) > 0 {
			c.Architecture += " / " + strings.Join(config.Architectures, ",")
		}
		c.Quantization = string(config.Quantization)
		c.Reason = "已发现配置和权重目录；本版本未安装经过验证的 vLLM 独立环境，禁止自动执行模型代码"
		return c, nil
	}
	meta, e := readGGUFMetadata(path)
	if e != nil {
		return c, e
	}
	c.Format = "gguf"
	c.Architecture = meta.architecture
	c.Quantization = fmt.Sprintf("GGUF file_type=%d", meta.fileType)
	if meta.name != "" {
		c.Name = meta.name
	}
	if c.Architecture == "llama" || c.Architecture == "qwen2" || c.Architecture == "gemma" || c.Architecture == "phi3" {
		c.Purposes = []string{"generation"}
		c.Supported = true
	} else {
		c.Reason = "架构尚未经过当前引擎支持矩阵确认"
	}
	for _, v := range l.engine.Models {
		registered := filepath.Join(l.engineRoot, filepath.FromSlash(v.Path))
		if abs, e := filepath.EvalSymlinks(registered); e == nil && abs == path && v.Architecture == c.Architecture {
			c.Purposes = []string{v.Purpose}
			c.Supported = v.Purpose == "embedding" || v.Purpose == "rerank"
			c.Reason = ""
			break
		}
	}
	if c.Supported && l.engineError != "" {
		c.Reason = l.engineError + "；仅登记文件，未加载"
	}
	return c, nil
}
func (m *Manager) handleLocalModels(w http.ResponseWriter, r *http.Request) {
	l := m.localModels
	if l == nil {
		fail(w, 503, "local_models_unavailable", "本地模型管理未初始化")
		return
	}
	path := strings.Trim(strings.TrimPrefix(r.URL.Path, "/api/v1/local-models"), "/")
	if path == "hardware" && r.Method == "GET" {
		reply(w, 200, m.localHardware())
		return
	}
	if path == "scan" && r.Method == "POST" {
		m.scanLocalModels(w, r)
		return
	}
	if path == "register" && r.Method == "POST" {
		m.registerLocalModel(w, r)
		return
	}
	if path == "" && r.Method == "GET" {
		l.mu.Lock()
		items := []localModelRecord{}
		for _, v := range l.models {
			items = append(items, *v)
		}
		l.mu.Unlock()
		sort.Slice(items, func(i, j int) bool { return items[i].ID < items[j].ID })
		reply(w, 200, map[string]any{"items": items, "model_roots": l.roots, "engines": m.localEngines()})
		return
	}
	parts := strings.Split(path, "/")
	if len(parts) > 2 || len(parts[0]) != 32 {
		fail(w, 404, "not_found", "模型登记不存在")
		return
	}
	id := parts[0]
	l.mu.Lock()
	v := l.models[id]
	if v == nil {
		l.mu.Unlock()
		fail(w, 404, "not_found", "模型登记不存在")
		return
	}
	copy := *v
	l.mu.Unlock()
	if len(parts) == 1 && r.Method == "GET" {
		reply(w, 200, copy)
		return
	}
	if len(parts) == 2 && parts[1] == "logs" && r.Method == "GET" {
		m.localModelLogs(w, r, id)
		return
	}
	if len(parts) == 2 && parts[1] == "start" && r.Method == "POST" {
		m.startLocalModel(w, r, id)
		return
	}
	if len(parts) == 2 && parts[1] == "stop" && r.Method == "POST" {
		m.stopLocalModel(w, r, id)
		return
	}
	if len(parts) == 1 && r.Method == "DELETE" {
		lease, e := m.probeLease()
		if e != nil {
			fail(w, 409, "resource_busy", e.Error())
			return
		}
		defer m.releaseProbe(lease)
		l.mu.Lock()
		v := l.models[id]
		if v == nil {
			l.mu.Unlock()
			fail(w, 404, "not_found", "模型登记不存在")
			return
		}
		if l.processes[id] != nil || v.State == "loading" || v.State == "interrupted" {
			l.mu.Unlock()
			fail(w, 409, "model_in_use", "请先停止本应用所属推理进程，再移除登记")
			return
		}
		copy := *v
		l.mu.Unlock()
		if !m.removeLocalGatewayModel(r.Context(), copy.ModelID) {
			fail(w, 502, "gateway_unregister_failed", "未能确认网关登记已移除；模型权重及本地登记保留")
			return
		}
		l.mu.Lock()
		delete(l.models, id)
		e = writeJSON(l.path, l.models)
		if e != nil {
			l.models[id] = &copy
		}
		l.mu.Unlock()
		if e != nil {
			fail(w, 500, "storage_error", "登记移除未持久化")
			return
		}
		w.WriteHeader(204)
		return
	}
	fail(w, 405, "method_not_allowed", "不支持该模型操作")
}
func (m *Manager) scanLocalModels(w http.ResponseWriter, r *http.Request) {
	var q struct {
		Root     string `json:"root"`
		Limit    int    `json:"limit"`
		MaxDepth int    `json:"max_depth"`
	}
	if !decode(w, r, &q) {
		return
	}
	if q.Limit == 0 {
		q.Limit = 64
	}
	if q.MaxDepth == 0 {
		q.MaxDepth = 3
	}
	if q.Limit < 1 || q.Limit > 64 || q.MaxDepth < 1 || q.MaxDepth > 3 {
		fail(w, 400, "scan_limits", "最多64模型、3层目录、2048目录项")
		return
	}
	l := m.localModels
	root, e := l.safePath(q.Root)
	if e != nil {
		fail(w, 400, "model_root_unavailable", e.Error())
		return
	}
	info, e := os.Stat(root)
	if e != nil || !info.IsDir() {
		fail(w, 400, "model_root_unavailable", "扫描根路径必须为服务器目录")
		return
	}
	type directory struct {
		path  string
		depth int
	}
	queue := []directory{{root, 0}}
	items := []localCandidate{}
	issues := []map[string]string{}
	seen := map[string]bool{}
	scanned := 0
	truncated := false
	for len(queue) > 0 && len(items) < q.Limit && scanned < 2048 {
		current := queue[0]
		queue = queue[1:]
		if c, e := l.inspect(current.path); e == nil && c.Format == "huggingface" && !seen[c.ID] {
			items = append(items, c)
			seen[c.ID] = true
			if len(items) >= q.Limit {
				truncated = true
				break
			}
		}
		f, e := os.Open(current.path)
		if e != nil {
			issues = append(issues, map[string]string{"path": current.path, "code": "unreadable_directory", "message": "目录不可读取"})
			continue
		}
		for scanned < 2048 && len(items) < q.Limit {
			entries, re := f.Readdir(64)
			for _, entry := range entries {
				scanned++
				if scanned > 2048 {
					truncated = true
					break
				}
				if entry.Mode()&os.ModeSymlink != 0 {
					continue
				}
				p := filepath.Join(current.path, entry.Name())
				if entry.IsDir() {
					if current.depth < q.MaxDepth {
						queue = append(queue, directory{p, current.depth + 1})
					}
					continue
				}
				if !strings.EqualFold(filepath.Ext(p), ".gguf") {
					continue
				}
				c, e := l.inspect(p)
				if e != nil {
					issues = append(issues, map[string]string{"path": p, "code": "invalid_model_metadata", "message": "GGUF 头或元数据不合法/超出8MiB安全读取预算"})
				} else if !seen[c.ID] {
					items = append(items, c)
					seen[c.ID] = true
				}
				if len(items) >= q.Limit {
					truncated = true
					break
				}
			}
			if re != nil {
				break
			}
		}
		f.Close()
	}
	truncated = truncated || len(queue) > 0 || scanned >= 2048
	reply(w, 200, map[string]any{"items": items, "errors": issues, "truncated": truncated, "scanned_entries": scanned, "message": "扫描仅登记候选文件，不代表已加载、健康或经网关可用"})
}
func (m *Manager) registerLocalModel(w http.ResponseWriter, r *http.Request) {
	var q struct {
		CandidateID   string `json:"candidate_id"`
		Path          string `json:"path"`
		DisplayName   string `json:"display_name"`
		Purpose       string `json:"purpose"`
		Device        string `json:"device"`
		ContextLength int    `json:"context_length"`
		EngineID      string `json:"engine_id"`
	}
	if !decode(w, r, &q) {
		return
	}
	l := m.localModels
	p, e := l.safePath(q.Path)
	if e != nil {
		fail(w, 400, "model_path_unavailable", e.Error())
		return
	}
	c, e := l.inspect(p)
	if e != nil {
		fail(w, 400, "invalid_model_metadata", "模型元数据无法验证")
		return
	}
	if q.CandidateID != "" && q.CandidateID != c.ID {
		fail(w, 409, "model_changed", "扫描后模型文件发生变化，请重新扫描")
		return
	}
	if q.Purpose == "" {
		q.Purpose = "generation"
	}
	allowed := false
	for _, purpose := range c.Purposes {
		allowed = allowed || purpose == q.Purpose
	}
	if !allowed {
		fail(w, 400, "unsupported_model_purpose", "模型格式/架构未证明适用于该用途；普通生成模型不能冒充embedding或reranker")
		return
	}
	if q.Device == "" {
		q.Device = "cpu"
	}
	if q.Device != "cpu" && !strings.HasPrefix(q.Device, "cuda:") {
		fail(w, 400, "invalid_device", "设备必须为cpu或明确cuda编号")
		return
	}
	if q.ContextLength == 0 {
		q.ContextLength = 2048
	}
	if q.ContextLength < 128 || q.ContextLength > 32768 || len(q.DisplayName) > 128 {
		fail(w, 400, "invalid_model_configuration", "上下文支持128–32768，名称最多128字节")
		return
	}
	if q.EngineID != "" && q.EngineID != "llama-cpu" {
		fail(w, 400, "unsupported_engine", "仅固定版本 llama.cpp CPU 引擎已经纳入当前运行支持矩阵")
		return
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	for _, v := range l.models {
		if v.Path == p && v.Purpose == q.Purpose {
			reply(w, 200, *v)
			return
		}
	}
	if len(l.models) >= 32 {
		fail(w, 409, "model_capacity", "最多登记32个本地模型")
		return
	}
	id := newID()
	name := q.DisplayName
	if name == "" {
		name = c.Name
	}
	v := &localModelRecord{ID: id, ModelID: "local-" + id, DisplayName: name, Path: p, Purpose: q.Purpose, Format: c.Format, Architecture: c.Architecture, Quantization: c.Quantization, State: "registered", Device: q.Device, ContextLength: q.ContextLength, EngineID: "llama-cpu", Registered: true, UpdatedAt: time.Now().UTC(), Progress: "仅登记；尚未启动本地推理"}
	l.models[id] = v
	if writeJSON(l.path, l.models) != nil {
		delete(l.models, id)
		fail(w, 500, "storage_error", "模型登记保存失败")
		return
	}
	reply(w, 201, *v)
}
func (m *Manager) localEngines() []map[string]any {
	l := m.localModels
	available := l.engineError == "" && runtime.GOOS == "linux" && runtime.GOARCH == "amd64"
	return []map[string]any{{"id": "llama-cpu", "version": "b7626", "available": available, "purposes": []string{"generation", "embedding", "rerank"}, "formats": []string{"gguf"}, "gpu_supported": false, "reason": l.engineError}, {"id": "vllm", "version": "not-installed", "available": false, "purposes": []string{"generation"}, "formats": []string{"huggingface"}, "gpu_supported": false, "reason": "未安装经过验证的隔离vLLM环境，不会覆盖系统Python、CUDA或执行trust_remote_code"}, {"id": "custom-script", "available": false, "reason": "未配置经过审核的受控脚本适配器；不接受远程任意命令"}}
}
func (m *Manager) localHardware() map[string]any {
	total, available := int64(0), int64(0)
	if b, e := os.ReadFile("/proc/meminfo"); e == nil && len(b) < 65536 {
		for _, line := range strings.Split(string(b), "\n") {
			fields := strings.Fields(line)
			if len(fields) >= 2 {
				n, _ := strconv.ParseInt(fields[1], 10, 64)
				if fields[0] == "MemTotal:" {
					total = n * 1024
				}
				if fields[0] == "MemAvailable:" {
					available = n * 1024
				}
			}
		}
	}
	gpus := []map[string]any{}
	gpuState := map[string]any{"available": false, "error_code": "not_detected", "message": "未发现可用GPU；CPU为明确设备选项，不会自动切换"}
	if runtime.GOOS == "linux" && len(m.localModels.roots) > 0 {
		if rows, e := queryLocalGPU(); e == nil {
			gpus = rows
			gpuState = map[string]any{"available": len(rows) > 0, "error_code": "", "message": "只读nvidia-smi检测；没有更改驱动或分配设备"}
		}
	}
	return map[string]any{"os": runtime.GOOS, "architecture": runtime.GOARCH, "cpu": map[string]int{"logical_cores": runtime.NumCPU()}, "memory": map[string]int64{"total_bytes": total, "available_bytes": available}, "gpus": gpus, "gpu_detection": gpuState, "supported_engines": m.localEngines(), "model_roots": m.localModels.roots, "notes": []string{"目录、模型和计算均在服务器；扫描不会复制/下载权重", "本版本已固定CPU引擎，GPU及任意脚本加载不自动启用", "只有经网关取得有效内容并正常结束才显示可用"}}
}
