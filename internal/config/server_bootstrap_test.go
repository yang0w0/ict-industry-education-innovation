package config

import (
	"strings"
	"testing"
)

func TestEmptyModelBootstrapIsExplicit(t *testing.T) {
	const emptyTopology = `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
  admin_api_keys: ["sk-test-admin"]
models: []
`
	if _, err := Load(writeTemp(t, emptyTopology)); err == nil || !strings.Contains(err.Error(), "至少需要配置一个模型") {
		t.Fatalf("empty topology without opt-in: %v", err)
	}
	bootstrap := strings.Replace(emptyTopology, "server:\n", "server:\n  allow_empty_models: true\n", 1)
	cfg, err := Load(writeTemp(t, bootstrap))
	if err != nil {
		t.Fatal(err)
	}
	if !cfg.Server.AllowEmptyModels || len(cfg.Models) != 0 {
		t.Fatal("bootstrap must load with an empty model list")
	}
	invalid := strings.Replace(bootstrap, "models: []", `
models:
  - name: example
    endpoints:
      - id: origin
        url: "http://127.0.0.1:0"
`, 1)
	if _, err := Load(writeTemp(t, invalid)); err == nil {
		t.Fatal("bootstrap opt-in accepted an invalid configured endpoint")
	}
}
