// --- 模块边界声明 ---
// 模块: M0 配置契约 (internal/config/)
// 职责: 本轮新增两个键的解析 / 校验 / 生效值推导的单测。
//
// 允许修改: 本文件、internal/config/ 下的文件。
// 禁止修改: 本文件不含阈值与权重；期望值是就地冻结的字面量。
// 接口文档: docs/interfaces/config.md
// 改接口时必须同步: docs/interfaces/config.md
// ---
package config

import (
	"strings"
	"testing"
)

// TestQueueMaxRedispatchAttemptsParsesAndValidates 锁定 D2 新增键。
func TestQueueMaxRedispatchAttemptsParsesAndValidates(t *testing.T) {
	// ① 缺失 ⇒ 0（"未配置"，不是"0 次"）。
	cfg, _ := loadRouting(t, "\n  queue:\n    enabled: true\n")
	if got := cfg.Routing.Queue.MaxRedispatchAttempts; got != 0 {
		t.Fatalf("不写 max_redispatch_attempts 时应为 0（未配置），实际 %d", got)
	}
	// ② 生效值按窗口推导：ceil(4000/50)+1 = 81。
	cfg, _ = loadRouting(t, "\n  queue:\n    enabled: true\n    max_wait_ms: 4000\n    retry_interval_ms: 50\n")
	if got := cfg.EffectiveQueueMaxRedispatchAttempts(); got != 81 {
		t.Fatalf("max_wait=4000/retry=50 时生效额度应为 81，实际 %d", got)
	}
	// ③ 未写 max_wait_ms / retry_interval_ms ⇒ 用生效默认值 2000 / 50 ⇒ 41。
	cfg, _ = loadRouting(t, "\n  queue:\n    enabled: true\n")
	if got := cfg.EffectiveQueueMaxRedispatchAttempts(); got != 41 {
		t.Fatalf("全部未写时生效额度应为 41，实际 %d", got)
	}
	// ④ 显式值即生效值（回退口）。
	cfg, _ = loadRouting(t, "\n  queue:\n    enabled: true\n    max_wait_ms: 4000\n    max_redispatch_attempts: 3\n")
	if got := cfg.EffectiveQueueMaxRedispatchAttempts(); got != 3 {
		t.Fatalf("显式 3 必须原样生效（回退口），实际 %d", got)
	}
	// ⑤ 负数加载失败。
	if _, err := loadRouting(t, "\n  queue:\n    enabled: true\n    max_redispatch_attempts: -1\n"); err == nil {
		t.Fatal("负数必须被拒绝")
	} else if !strings.Contains(err.Error(), "max_redispatch_attempts") {
		t.Fatalf("错误信息应指出 max_redispatch_attempts，实际: %v", err)
	}
}

// TestTimingMinPromptTokensForUnitRateParsesAndValidates 锁定 A4 前置新增键。
func TestTimingMinPromptTokensForUnitRateParsesAndValidates(t *testing.T) {
	cfg, _ := loadRouting(t, "\n  timing:\n    min_prompt_tokens_for_unit_rate: 256\n")
	if got := cfg.Routing.Timing.MinPromptTokensForUnitRate; got != 256 {
		t.Fatalf("解析错误：%d", got)
	}
	cfg, _ = loadRouting(t, "\n")
	if got := cfg.Routing.Timing.MinPromptTokensForUnitRate; got != 0 {
		t.Fatalf("不写时应为 0（未配置，由 M7 默认 16 接管），实际 %d", got)
	}
	if _, err := loadRouting(t, "\n  timing:\n    min_prompt_tokens_for_unit_rate: -1\n"); err == nil {
		t.Fatal("负数必须被拒绝")
	} else if !strings.Contains(err.Error(), "min_prompt_tokens_for_unit_rate") {
		t.Fatalf("错误信息应指出该键，实际: %v", err)
	}
}
