// --- 模块边界声明 ---
// M17 独立验收管理层，只编排 M14 loadgen，不重定义网关或引擎指标。
// 契约: docs/interfaces/acceptance-manager.md
package main

import (
	"context"
	"crypto/subtle"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

const version = "0.2.0"

type Config struct {
	Listen                  string   `json:"listen"`
	DataDir                 string   `json:"data_dir"`
	ManagementTokenFile     string   `json:"management_token_file"`
	GatewayURL              string   `json:"gateway_url"`
	GatewayKeyFile          string   `json:"gateway_key_file"`
	GatewayAdminKeyFile     string   `json:"gateway_admin_key_file"`
	LoadgenPath             string   `json:"loadgen_path"`
	ServerMode              string   `json:"server_mode"`
	ResourceManifest        string   `json:"resource_manifest"`
	ConnectorURL            string   `json:"connector_url"`
	MaxRequests             int      `json:"max_requests"`
	MaxTraceBytes           int64    `json:"max_trace_bytes"`
	MaxHistory              int      `json:"max_history"`
	MaxSubscribers          int      `json:"max_subscribers"`
	RequestTimeoutSeconds   int      `json:"request_timeout_seconds"`
	DrainSeconds            int      `json:"drain_seconds"`
	MaxTaskBytes            int64    `json:"max_task_bytes"`
	MaxConcurrency          int      `json:"max_concurrency"`
	LocalModelRoots         []string `json:"local_model_roots"`
	LocalEngineManifest     string   `json:"local_engine_manifest"`
	LocalPortStart          int      `json:"local_port_start"`
	LocalPortEnd            int      `json:"local_port_end"`
	StandardTrustedKeysFile string   `json:"standard_trusted_keys_file"`
	StandardRunnerManifest  string   `json:"standard_runner_manifest"`
}

type resourceManifest struct {
	Schema     string `json:"schema"`
	ResourceID string `json:"resource_id"`
	GatewayURL string `json:"gateway_url"`
	Mode       string `json:"mode"`
	LeasePath  string `json:"lease_path"`
	MockPath   string `json:"mock_path"`
	MockURL    string `json:"mock_url"`
	MockModel  string `json:"mock_model"`
}

func readSecret(path string) (string, error) {
	if !filepath.IsAbs(path) {
		return "", errors.New("secret file path must be absolute")
	}
	b, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	s := strings.TrimSpace(string(b))
	if len(s) < 24 {
		return "", errors.New("secret must contain at least 24 characters")
	}
	return s, nil
}

func validURL(raw string, loopback bool) error {
	u, e := url.Parse(raw)
	if e != nil || u.Host == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || (u.Scheme != "http" && u.Scheme != "https") {
		return errors.New("invalid HTTP base URL")
	}
	ip := net.ParseIP(u.Hostname())
	local := ip != nil && ip.IsLoopback() || strings.EqualFold(u.Hostname(), "localhost")
	if loopback && !local {
		return errors.New("dedicated gateway must be installed on loopback")
	}
	if !local && u.Scheme != "https" {
		return errors.New("HTTPS required outside loopback")
	}
	return nil
}

func main() {
	path := flag.String("config", "", "absolute manager configuration JSON path")
	flag.Parse()
	if !filepath.IsAbs(*path) {
		fmt.Fprintln(os.Stderr, "absolute -config required")
		os.Exit(2)
	}
	b, err := os.ReadFile(*path)
	if err != nil {
		fatal("configuration unavailable")
	}
	var c Config
	if json.Unmarshal(b, &c) != nil {
		fatal("invalid configuration JSON")
	}
	if c.Listen == "" {
		c.Listen = "127.0.0.1:49210"
	}
	if c.ServerMode == "" {
		c.ServerMode = "shared"
	}
	if !filepath.IsAbs(c.DataDir) {
		fatal("data_dir must be absolute")
	}
	if c.MaxRequests == 0 {
		c.MaxRequests = 10000
	}
	if c.MaxTraceBytes == 0 {
		c.MaxTraceBytes = 64 << 20
	}
	if c.MaxHistory == 0 {
		c.MaxHistory = 1000
	}
	if c.MaxSubscribers == 0 {
		c.MaxSubscribers = 32
	}
	if c.RequestTimeoutSeconds == 0 {
		c.RequestTimeoutSeconds = 60
	}
	if c.DrainSeconds == 0 {
		c.DrainSeconds = 30
	}
	if c.MaxTaskBytes == 0 {
		c.MaxTaskBytes = 512 << 20
	}
	if c.MaxConcurrency == 0 {
		c.MaxConcurrency = 200
	}
	if c.MaxConcurrency < 1 || c.MaxConcurrency > 300 {
		fatal("max_concurrency must be 1..300")
	}
	if c.LocalPortStart == 0 {
		c.LocalPortStart = 19500
	}
	if c.LocalPortEnd == 0 {
		c.LocalPortEnd = 19599
	}
	if c.LocalPortStart < 1024 || c.LocalPortEnd > 65535 || c.LocalPortEnd < c.LocalPortStart {
		fatal("invalid local model port range")
	}
	if c.MaxTaskBytes < 64<<20 || c.MaxTaskBytes > 4<<30 {
		fatal("max_task_bytes must be between 64 MiB and 4 GiB")
	}
	if c.MaxRequests < 1 || c.MaxRequests > 100000 || c.MaxTraceBytes < 1 || c.MaxTraceBytes > 256<<20 || c.MaxHistory < 1 || c.MaxHistory > 10000 || c.MaxSubscribers < 1 || c.MaxSubscribers > 100 || c.DrainSeconds < 1 || c.DrainSeconds > 300 || c.RequestTimeoutSeconds < 1 || c.RequestTimeoutSeconds > 300 {
		fatal("configuration limits invalid")
	}
	if err = os.MkdirAll(c.DataDir, 0700); err != nil {
		fatal("data directory unavailable")
	}
	lock, err := exclusiveLock(filepath.Join(c.DataDir, "manager.lock"))
	if err != nil {
		fatal("another manager owns this data directory")
	}
	defer lock.Close()
	token, err := readSecret(c.ManagementTokenFile)
	if err != nil {
		fatal("management token unavailable or too short")
	}
	m, err := newManager(c, token)
	if err != nil {
		fatal("manager initialization failed: " + err.Error())
	}
	server := &http.Server{Addr: c.Listen, Handler: m, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 15 * time.Second, IdleTimeout: 45 * time.Second, MaxHeaderBytes: 16 << 10}
	// TLS termination is an installation responsibility; direct listeners stay loopback.
	h, _, err := net.SplitHostPort(c.Listen)
	if err != nil || net.ParseIP(h) == nil || !net.ParseIP(h).IsLoopback() {
		fatal("manager listen must use a numeric loopback address; expose only through HTTPS ingress")
	}
	fmt.Fprintln(os.Stderr, "RouteCache acceptance manager "+version+" ready")
	signals := make(chan os.Signal, 1)
	signal.Notify(signals, os.Interrupt, syscall.SIGTERM)
	defer signal.Stop(signals)
	go func() {
		<-signals
		m.mu.Lock()
		m.stopping = true
		for _, j := range m.jobs {
			j.requestStop()
		}
		m.stopStandardRunsLocked()
		shutdownSeconds := c.RequestTimeoutSeconds + c.DrainSeconds + 30
		for _, process := range m.standard.active {
			if process.stopGraceSeconds+10 > shutdownSeconds {
				shutdownSeconds = process.stopGraceSeconds + 10
			}
		}
		m.mu.Unlock()
		deadline := time.Now().Add(time.Duration(shutdownSeconds) * time.Second)
		for time.Now().Before(deadline) {
			m.mu.Lock()
			done := len(m.jobs) == 0 && !m.probeActive
			m.mu.Unlock()
			if done {
				m.stopOwnedLocalModels()
				break
			}
			time.Sleep(100 * time.Millisecond)
		}
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = server.Shutdown(ctx)
		_ = server.Close()
	}()
	if err = server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		fatal("listener failed")
	}
}

func fatal(message string) { fmt.Fprintln(os.Stderr, message); os.Exit(1) }
func bearer(r *http.Request, key string) bool {
	return len(key) > 0 && subtle.ConstantTimeCompare([]byte(r.Header.Get("Authorization")), []byte("Bearer "+key)) == 1
}
