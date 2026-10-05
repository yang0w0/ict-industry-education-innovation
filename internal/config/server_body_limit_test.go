package config

import (
	"strings"
	"testing"
)

// configWithBodyLimit 在最小合法配置上打开 server.max_request_body_bytes。
// 不能往 validConfig 后面再追加一个 `server:` 块——YAML 里重复的映射键会报错。
const configWithBodyLimit = `
server:
  listen: "127.0.0.1:8080"
  max_request_body_bytes: 1048576
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`

// configWithNegativeBodyLimit 用负数验证"负值是配置错误"这一语义。
const configWithNegativeBodyLimit = `
server:
  listen: "127.0.0.1:8080"
  max_request_body_bytes: -1
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`

// TestServerMaxRequestBodyBytesSemantics 锁定 T2 新增键的三种取值语义：
//
//	0   = 未配置（加载成功，由 M11 回落默认 8 MiB）
//	>0  = 生效值
//	<0  = 配置错误（加载即失败，不得被当成"未配置"吞掉）
//
// 前两条一起保证：不写这个键的旧配置装配结果与新增该键之前完全一致。
func TestServerMaxRequestBodyBytesSemantics(t *testing.T) {
	absent, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatalf("未配置该键时应加载成功，实际失败: %v", err)
	}
	if absent.Server.MaxRequestBodyBytes != 0 {
		t.Errorf("未配置时字段应保持零值 0，实际 %d", absent.Server.MaxRequestBodyBytes)
	}

	configured, err := Load(writeTemp(t, configWithBodyLimit))
	if err != nil {
		t.Fatalf("配置该键时应加载成功，实际失败: %v", err)
	}
	if configured.Server.MaxRequestBodyBytes != 1048576 {
		t.Errorf("期望读到 1048576，实际 %d", configured.Server.MaxRequestBodyBytes)
	}

	_, err = Load(writeTemp(t, configWithNegativeBodyLimit))
	if err == nil {
		t.Fatal("负数应被判为配置错误，实际加载成功")
	}
	if !strings.Contains(err.Error(), "max_request_body_bytes") {
		t.Errorf("错误信息应点明出错的键名，实际: %v", err)
	}
}
