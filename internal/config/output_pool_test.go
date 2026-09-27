package config

import (
	"strings"
	"testing"
)

// 长短请求分池的配置契约测试。
//
// 这里冻结的是**加载期**的语义：字段怎么解析、非法值会不会被拦下。
// 运行期的调度行为（档位分类、各档权重、池与配额）由 M7 的
// `internal/routing/output_pool_test.go` 覆盖。

// poolBase 是一份带 output_pools 段的最小配置骨架。
func poolBase(pool string) string {
	return `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
` + pool
}

// TestOutputPoolsAbsentKeepsDisabled 锁定默认值：不写 output_pools 时是关闭的。
//
// 这是"分池默认关闭 ⇒ 路由行为与改动前逐位一致"这条承诺的配置层证据。
func TestOutputPoolsAbsentKeepsDisabled(t *testing.T) {
	cfg, err := Load(writeTemp(t, poolBase("")))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	if cfg.Routing.OutputPools.Enabled {
		t.Error("未配置 routing.output_pools 时必须是关闭的")
	}
	if cfg.Routing.OutputPools.ShortMaxTokens != 0 {
		t.Errorf("未配置时阈值应保持 0（表示由 M7 的默认值接管），实际 %d",
			cfg.Routing.OutputPools.ShortMaxTokens)
	}
}

// TestOutputPoolsParseFullSection 验证完整分池配置能被正确解析。
func TestOutputPoolsParseFullSection(t *testing.T) {
	cfg, err := Load(writeTemp(t, poolBase(`
routing:
  output_pools:
    enabled: true
    short_max_tokens: 128
    medium_max_tokens: 256
    xlong_min_tokens: 1024
    weights:
      short:
        ewma_ttft: 0.30
        queue: 0.20
        tpot: 0
      xlong:
        tpot: 0.25
        decode_tokens: 0.15
    xlong:
      endpoints: ["mock-a", "mock-b"]
      token_budget_per_instance: 4096
`)))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	op := cfg.Routing.OutputPools
	if !op.Enabled {
		t.Fatal("enabled: true 必须被解析为真")
	}
	if op.ShortMaxTokens != 128 || op.MediumMaxTokens != 256 || op.XLongMinTokens != 1024 {
		t.Errorf("档位阈值解析错误：%d/%d/%d", op.ShortMaxTokens, op.MediumMaxTokens, op.XLongMinTokens)
	}
	// 指针语义：配了的档位非 nil，没配的档位必须保持 nil（= 沿用 routing.weights）。
	if op.Weights.Short == nil || op.Weights.XLong == nil {
		t.Fatal("配置了的档位权重不能为 nil")
	}
	if op.Weights.Medium != nil || op.Weights.Long != nil {
		t.Error("未配置的档位权重必须保持 nil（表示沿用 routing.weights），" +
			"否则'只配了短档'会变成'其余三档被清空'")
	}
	// 短档显式把 tpot 配成 0 是合法且常见的：它表示"短请求不看 TPOT"。
	// 这一条同时说明为什么权重字段必须用指针：零值无法与"没写"区分。
	if op.Weights.Short.TPOT != 0 || op.Weights.Short.EWMATTFT != 0.30 {
		t.Errorf("短档权重解析错误: %+v", *op.Weights.Short)
	}
	if len(op.XLong.Endpoints) != 2 || op.XLong.Endpoints[0] != "mock-a" {
		t.Errorf("超长档实例池解析错误: %v", op.XLong.Endpoints)
	}
	if op.XLong.TokenBudgetPerInstance != 4096 {
		t.Errorf("超长档配额解析错误: %d", op.XLong.TokenBudgetPerInstance)
	}
}

// TestOutputPoolsRejectNonIncreasingThresholds 验证阈值配反会被加载期拦下。
//
// 阈值相等或倒置会让某个档位的区间为空，该档永远取不到请求。
// 若不拦，症状只是"这一档没有流量"——而配置看上去完全正常。
func TestOutputPoolsRejectNonIncreasingThresholds(t *testing.T) {
	cases := []struct {
		name string
		body string
	}{
		{"中档不大于短档", "short_max_tokens: 256\n    medium_max_tokens: 128\n    xlong_min_tokens: 1024"},
		{"超长档不大于中档", "short_max_tokens: 128\n    medium_max_tokens: 512\n    xlong_min_tokens: 512"},
		{"短档等于中档", "short_max_tokens: 128\n    medium_max_tokens: 128\n    xlong_min_tokens: 1024"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, poolBase("routing:\n  output_pools:\n    enabled: true\n    "+c.body+"\n")))
			if err == nil {
				t.Fatal("阈值非严格递增必须被拒绝")
			}
			if !strings.Contains(err.Error(), "output_pools") {
				t.Errorf("错误信息必须指向 output_pools，实际: %v", err)
			}
		})
	}
}

// TestOutputPoolsRejectInvalidValues 验证非法取值在加载期被拒绝。
func TestOutputPoolsRejectInvalidValues(t *testing.T) {
	cases := []struct {
		name string
		body string
		want string
	}{
		{
			"负阈值",
			"enabled: true\n    short_max_tokens: -1",
			"不能为负数",
		},
		{
			"负权重",
			"enabled: true\n    weights:\n      long:\n        tpot: -0.1",
			"取值非法",
		},
		{
			"负配额",
			"enabled: true\n    xlong:\n      token_budget_per_instance: -100",
			"不能为负数",
		},
		{
			"空实例池条目",
			"enabled: true\n    xlong:\n      endpoints: [\"mock-a\", \"\"]",
			"不能包含空条目",
		},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, poolBase("routing:\n  output_pools:\n    "+c.body+"\n")))
			if err == nil {
				t.Fatalf("%s 必须被拒绝", c.name)
			}
			if !strings.Contains(err.Error(), c.want) {
				t.Errorf("错误信息应包含 %q，实际: %v", c.want, err)
			}
		})
	}
}
