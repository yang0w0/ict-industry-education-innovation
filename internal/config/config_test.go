package config

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// writeTemp 在临时目录写入配置文件并返回路径。
func writeTemp(t *testing.T, content string) string {
	t.Helper()
	dir := t.TempDir()
	path := filepath.Join(dir, "config.yaml")
	if err := os.WriteFile(path, []byte(content), 0o600); err != nil {
		t.Fatalf("写入临时配置失败: %v", err)
	}
	return path
}

const validConfig = `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`

func TestLoadValid(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	if len(cfg.Models) != 1 {
		t.Fatalf("期望 1 个模型，实际 %d", len(cfg.Models))
	}
	// backend_model 未显式配置时应沿用对外模型名，保证业务无感。
	if cfg.Models[0].BackendModel != "m1" {
		t.Errorf("backend_model 应默认为 m1，实际 %q", cfg.Models[0].BackendModel)
	}
	// 实例权重缺省应为 1。
	if cfg.Models[0].Endpoints[0].Weight != 1 {
		t.Errorf("权重应默认为 1，实际 %d", cfg.Models[0].Endpoints[0].Weight)
	}
}

// TestUnknownFieldRejected 保证拼错的配置项会立即报错。
// 静默忽略拼写错误是运维事故的常见来源：配置看起来改了，实际没生效。
func TestUnknownFieldRejected(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  allow_anonymous: true
models:
  - name: "m1"
    typo_field: "x"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因未知字段而失败，实际成功了")
	}
	if !strings.Contains(err.Error(), "typo_field") {
		t.Errorf("错误信息应指出字段名，实际: %v", err)
	}
}

func TestRejectsInvalidEndpointURL(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  allow_anonymous: true
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因非法 URL 失败，实际成功了")
	}
	if !strings.Contains(err.Error(), "http") {
		t.Errorf("错误信息应说明 URL 格式要求，实际: %v", err)
	}
}

func TestRejectsDuplicateEndpointID(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  allow_anonymous: true
models:
  - name: "m1"
    endpoints:
      - id: "same"
        url: "http://127.0.0.1:9001"
      - id: "same"
        url: "http://127.0.0.1:9002"
`))
	if err == nil {
		t.Fatal("期望因实例 ID 重复失败，实际成功了")
	}
}

// TestRequiresAuthConfiguration 保证"既没配密钥又没显式允许匿名"不会静默放行。
// 这是安全底线：配置遗漏不应导致网关变成无鉴权的公开代理。
func TestRequiresAuthConfiguration(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因缺少鉴权配置失败，实际成功了")
	}
}

func TestEnvExpansion(t *testing.T) {
	t.Setenv("ROUTECACHE_TEST_KEY", "sk-from-env")
	cfg, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["${ROUTECACHE_TEST_KEY}"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err != nil {
		t.Fatalf("加载失败: %v", err)
	}
	if got := cfg.Auth.APIKeys[0]; got != "sk-from-env" {
		t.Errorf("环境变量应被展开为 sk-from-env，实际 %q", got)
	}
}

func TestEnvExpansionDefault(t *testing.T) {
	os.Unsetenv("ROUTECACHE_ABSENT_KEY")
	cfg, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["${ROUTECACHE_ABSENT_KEY:-sk-fallback}"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err != nil {
		t.Fatalf("加载失败: %v", err)
	}
	if got := cfg.Auth.APIKeys[0]; got != "sk-fallback" {
		t.Errorf("应使用默认值 sk-fallback，实际 %q", got)
	}
}

// TestMissingEnvWithoutDefaultFails 保证未设置的占位符不会被当成字面量密钥。
// 否则网关会以 "${SECRET}" 这个字符串作为有效密钥启动，安全上完全失效。
func TestMissingEnvWithoutDefaultFails(t *testing.T) {
	os.Unsetenv("ROUTECACHE_ABSENT_KEY")
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["${ROUTECACHE_ABSENT_KEY}"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因未设置的环境变量失败，实际成功了")
	}
}

func TestAPIKeySet(t *testing.T) {
	cfg := &Config{Auth: AuthConfig{APIKeys: []string{"a", "", "b"}}}
	set := cfg.APIKeySet()
	if len(set) != 2 {
		t.Fatalf("期望 2 个非空密钥，实际 %d", len(set))
	}
	if _, ok := set["a"]; !ok {
		t.Error("缺少密钥 a")
	}
}
