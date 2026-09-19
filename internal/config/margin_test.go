package config

import "testing"

// TestCumulativeShareMarginDistinguishesAbsentFromZero 是本配置项的回归测试。
//
// 背景：这个参数用 *float64 而不是 float64，因为"没配置"与
// "显式配置为 0（关闭门控）"必须能区分开：
//
//	普通 float64 时，YAML 里没写这一项 → 反序列化为 0 →
//	程序无法判断"用户想要默认值"还是"用户想关闭"，
//	而 main.go 里又是"取到非零值才覆盖默认配置"，
//	于是默认值被零值吃掉，门控永远关闭——配置看起来存在，
//	实际从未生效。这类问题在压测里表现为"调了这个参数毫无变化"，
//	极难排查，因此用测试把语义钉死。
func TestCumulativeShareMarginDistinguishesAbsentFromZero(t *testing.T) {
	// 场景一：完全不写 routing 段 → 指针为 nil，代表"用默认值"。
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatalf("加载失败: %v", err)
	}
	if cfg.Routing.CumulativeShareMargin != nil {
		t.Errorf("未配置时该字段应为 nil（表示回落到默认值），实际 %v",
			*cfg.Routing.CumulativeShareMargin)
	}

	// 场景二：显式写 0 → 指针非 nil 且值为 0，代表"关闭门控"。
	withZero := validConfig + `
routing:
  cumulative_share_margin: 0
`
	cfgZero, err := Load(writeTemp(t, withZero))
	if err != nil {
		t.Fatalf("加载失败: %v", err)
	}
	if cfgZero.Routing.CumulativeShareMargin == nil {
		t.Fatal("显式配置的 0 必须能被区分出来（指针不应为 nil）")
	}
	if got := *cfgZero.Routing.CumulativeShareMargin; got != 0 {
		t.Errorf("显式配置的 0 应被保留，实际 %v", got)
	}

	// 场景三：显式写一个非默认值 → 应原样保留，用于消融实验。
	withCustom := validConfig + `
routing:
  cumulative_share_margin: 1.5
`
	cfgCustom, err := Load(writeTemp(t, withCustom))
	if err != nil {
		t.Fatalf("加载失败: %v", err)
	}
	if cfgCustom.Routing.CumulativeShareMargin == nil {
		t.Fatal("显式配置的值不应为 nil")
	}
	if got := *cfgCustom.Routing.CumulativeShareMargin; got != 1.5 {
		t.Errorf("显式配置的值应被保留，实际 %v", got)
	}
}
