package config

import (
	"strings"
	"testing"
)

// 本文件覆盖本轮新增的四组配置键的**校验**与**解析**：
//
//	routing.amplification_guard.*                     放大守卫
//	routing.admission.*.reserved_decode_slots_long    长请求预留解码槽位
//	routing.queue.aging_ms                            队列老化
//	routing.capacity.{beta_p95_tpot,gamma_queue_wait,
//	                  uncertainty_weight,…}           M10 评分扩展项
//	routing.progress.fallback_tokens_per_chunk        M6 块→Token 折算
//
// 复用 capacity_admission_test.go 的 `routingCfgBase`（以 `routing:` 结尾的
// 最小合法配置），每个用例只追加"要测的那几行"。

// loadRouting 在最小配置后追加一段 routing 子键并加载。
func loadRouting(t *testing.T, body string) (*Config, error) {
	t.Helper()
	return Load(writeTemp(t, routingCfgBase+body))
}

// TestConfigNewKeysParseAndDefaults 锁定新键能被解析且默认关闭。
//
// 逐字段断言而不是只断言"没报错"：`KnownFields(true)` 只保证
// "不认识就报错"，而一个拼错的字段名会被当成"未配置"静默丢掉。
func TestConfigNewKeysParseAndDefaults(t *testing.T) {
	// ① 全部不写 ⇒ 全部保持零值（= 各自机制的默认关闭状态）。
	cfg, err := loadRouting(t, "")
	if err != nil {
		t.Fatalf("加载配置失败: %v", err)
	}
	if cfg.Routing.AmplificationGuard.Enabled {
		t.Error("不写 routing.amplification_guard 时必须默认关闭")
	}
	if cfg.Routing.AmplificationGuard.KneeInflight != 0 {
		t.Errorf("拐点未配置时应为 0（由 M7 收敛为 6），实际 %d",
			cfg.Routing.AmplificationGuard.KneeInflight)
	}
	if cfg.Routing.Queue.AgingMS != 0 {
		t.Errorf("不写 aging_ms 时应为 0（不启用），实际 %d", cfg.Routing.Queue.AgingMS)
	}
	if cfg.Routing.Progress.FallbackTokensPerChunk != 0 {
		t.Errorf("不写折算系数时应为 0（不折算），实际 %v",
			cfg.Routing.Progress.FallbackTokensPerChunk)
	}
	if cfg.Routing.Admission.Default.ReservedDecodeStreamsLong != 0 {
		t.Errorf("不写预留槽位时应为 0，实际 %d",
			cfg.Routing.Admission.Default.ReservedDecodeStreamsLong)
	}

	// ② 全部写满 ⇒ 逐字段可读。
	cfg, err = loadRouting(t, `
  amplification_guard:
    enabled: true
    knee_inflight: 6
    trigger_ratio: 0.85
    recovery_ratio: 0.70
    worsen_windows: 3
    hold_ms: 10000
  queue:
    aging_ms: 800
  admission:
    default:
      max_decode_streams: 4
      reserved_decode_slots_long: 2
  capacity:
    beta_p95_tpot: 0.1
    p95_tpot_normalize_ms: 50
    gamma_queue_wait: 0.05
    queue_wait_normalize_ms: 1000
    uncertainty_weight: 0.02
  progress:
    fallback_tokens_per_chunk: 1
`)
	if err != nil {
		t.Fatalf("加载完整的新键失败: %v", err)
	}
	ag := cfg.Routing.AmplificationGuard
	if !ag.Enabled || ag.KneeInflight != 6 || ag.TriggerRatio != 0.85 ||
		ag.RecoveryRatio != 0.70 || ag.WorsenWindows != 3 || ag.HoldMS != 10000 {
		t.Fatalf("放大守卫未被完整解析: %+v", ag)
	}
	if cfg.Routing.Queue.AgingMS != 800 {
		t.Errorf("aging_ms 解析错误: %d", cfg.Routing.Queue.AgingMS)
	}
	if cfg.Routing.Admission.Default.ReservedDecodeStreamsLong != 2 {
		t.Errorf("reserved_decode_slots_long 解析错误: %d",
			cfg.Routing.Admission.Default.ReservedDecodeStreamsLong)
	}
	cap := cfg.Routing.Capacity
	if cap.BetaP95TPOT != 0.1 || cap.P95TPOTNormalizeMS != 50 ||
		cap.GammaQueueWait != 0.05 || cap.QueueWaitNormalizeMS != 1000 ||
		cap.UncertaintyWeight != 0.02 {
		t.Fatalf("M10 扩展项未被完整解析: %+v", cap)
	}
	if cfg.Routing.Progress.FallbackTokensPerChunk != 1 {
		t.Errorf("折算系数解析错误: %v", cfg.Routing.Progress.FallbackTokensPerChunk)
	}
}

// TestValidateAmplificationGuard 锁定放大守卫的校验。
//
// 每一条都对应一个**静默失效**的真实症状，而不是"配得难看"：
//
//	knee_inflight 为负      → "在途 > 拐点"永远不成立，守卫静默不触发
//	recovery >= trigger     → 迟滞失效，进入后出不来
//	负窗口数 / 负保持时间    → 计数与时间窗没有意义
func TestValidateAmplificationGuard(t *testing.T) {
	cases := []struct {
		name    string
		body    string
		wantSub string
	}{
		{
			name:    "拐点为负",
			body:    "\n  amplification_guard:\n    knee_inflight: -1\n",
			wantSub: "knee_inflight 不能为负数",
		},
		{
			name: "恢复阈值不小于进入阈值",
			body: "\n  amplification_guard:\n    trigger_ratio: 0.85\n    recovery_ratio: 0.90\n",
			wantSub: "必须小于进入阈值",
		},
		{
			name: "恢复阈值按生效值比较",
			// TriggerRatio 未写 ⇒ 生效值 0.85；恢复阈值 0.90 仍然不许。
			body:    "\n  amplification_guard:\n    recovery_ratio: 0.90\n",
			wantSub: "生效值 0.85",
		},
		{
			name:    "负窗口数",
			body:    "\n  amplification_guard:\n    worsen_windows: -1\n",
			wantSub: "窗口数与保持时间不能为负数",
		},
		{
			name:    "负触发比",
			body:    "\n  amplification_guard:\n    trigger_ratio: -0.5\n",
			wantSub: "trigger_ratio",
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			_, err := loadRouting(t, tc.body)
			if err == nil {
				t.Fatal("应被拒绝，实际通过校验")
			}
			if !strings.Contains(err.Error(), tc.wantSub) {
				t.Fatalf("错误信息应包含 %q，实际: %v", tc.wantSub, err)
			}
		})
	}

	// 合法组合必须通过。
	if _, err := loadRouting(t, `
  amplification_guard:
    enabled: true
    knee_inflight: 6
    trigger_ratio: 0.85
    recovery_ratio: 0.70
`); err != nil {
		t.Fatalf("合法的放大守卫配置必须通过校验，实际: %v", err)
	}
}

// TestValidateReservedDecodeSlots 锁定"长请求保留槽位"的校验。
//
// 保留数 ≥ 上限会让短档生效槽位变成 0 或负数——等价于把短请求完全关掉，
// 而配置看上去只是"给长请求留一点余量"。因此按**生效值**拦下。
func TestValidateReservedDecodeSlots(t *testing.T) {
	cases := []struct {
		name    string
		body    string
		wantSub string
	}{
		{
			name: "default 保留数等于上限",
			body: "\n  admission:\n    default:\n      max_decode_streams: 4\n" +
				"      reserved_decode_slots_long: 4\n",
			wantSub: "必须小于 max_decode_streams",
		},
		{
			name:    "default 保留数为负",
			body:    "\n  admission:\n    default:\n      reserved_decode_slots_long: -1\n",
			wantSub: "reserved_decode_slots_long 不能为负数",
		},
		{
			name: "overrides 组合后越界",
			// 上限由 default 给（4），保留数由 override 给（5）⇒ 生效值越界。
			body: "\n  admission:\n    default:\n      max_decode_streams: 4\n" +
				"    overrides:\n      e1:\n        reserved_decode_slots_long: 5\n",
			wantSub: "生效保留槽位",
		},
		{
			name:    "overrides 保留数为负",
			body:    "\n  admission:\n    overrides:\n      e1:\n        reserved_decode_slots_long: -2\n",
			wantSub: "reserved_decode_slots_long 不能为负数",
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			_, err := loadRouting(t, tc.body)
			if err == nil {
				t.Fatal("应被拒绝，实际通过校验")
			}
			if !strings.Contains(err.Error(), tc.wantSub) {
				t.Fatalf("错误信息应包含 %q，实际: %v", tc.wantSub, err)
			}
		})
	}

	// 上限不限（0）时的各种组合都必须通过：没有上限就没有"让出多少"的问题。
	if _, err := loadRouting(t,
		"\n  admission:\n    default:\n      reserved_decode_slots_long: 3\n"); err != nil {
		t.Fatalf("上限为 0（不限制）时保留数不应被拒绝，实际: %v", err)
	}
	// 保留数严格小于上限：合法。
	if _, err := loadRouting(t,
		"\n  admission:\n    default:\n      max_decode_streams: 4\n      reserved_decode_slots_long: 2\n"); err != nil {
		t.Fatalf("保留数小于上限时应通过，实际: %v", err)
	}
}

// TestValidateQueueAging 锁定队列 aging 的校验。
//
// 老化阈值 ≥ 等待上限时，长请求会在老化生效**之前**先被等待超时拒绝
// ——aging 看上去开着、实际永远不会生效。
func TestValidateQueueAging(t *testing.T) {
	_, err := loadRouting(t, "\n  queue:\n    aging_ms: 5000\n    max_wait_ms: 2000\n")
	if err == nil {
		t.Fatal("老化阈值不小于等待上限时应被拒绝")
	}
	if !strings.Contains(err.Error(), "aging_ms") {
		t.Fatalf("错误信息应指出 aging_ms，实际: %v", err)
	}

	// 按**生效值**比较：max_wait_ms 未写时生效值是 M7 默认 2000。
	if _, err := loadRouting(t, "\n  queue:\n    aging_ms: 2000\n"); err == nil {
		t.Fatal("max_wait_ms 未写（生效 2000）时 aging_ms=2000 仍应被拒绝")
	}

	if _, err := loadRouting(t, "\n  queue:\n    aging_ms: 800\n"); err != nil {
		t.Fatalf("aging_ms 小于等待上限时应通过，实际: %v", err)
	}
	if _, err := loadRouting(t, "\n  queue:\n    aging_ms: -1\n"); err == nil {
		t.Fatal("aging_ms 为负数应被拒绝")
	}
}

// TestValidateCapacityExtension 锁定 M10 扩展项的校验。
//
// 权重为负会把"尾延迟高"变成**奖励**（方向完全反了），
// 归一化参考为负会让整个加数项翻符号——两者都必须拦下。
func TestValidateCapacityExtension(t *testing.T) {
	negative := map[string]string{
		"beta 为负":      "\n  capacity:\n    beta_p95_tpot: -1\n",
		"gamma 为负":     "\n  capacity:\n    gamma_queue_wait: -1\n",
		"不确定度权重为负":    "\n  capacity:\n    uncertainty_weight: -1\n",
		"p95 参考为负":    "\n  capacity:\n    p95_tpot_normalize_ms: -1\n",
		"排队等待参考为负":    "\n  capacity:\n    queue_wait_normalize_ms: -1\n",
	}
	for name, body := range negative {
		t.Run(name, func(t *testing.T) {
			if _, err := loadRouting(t, body); err == nil {
				t.Fatalf("%s 应被拒绝", name)
			}
		})
	}

	if _, err := loadRouting(t, `
  capacity:
    beta_p95_tpot: 0.1
    gamma_queue_wait: 0.05
    uncertainty_weight: 0.02
    p95_tpot_normalize_ms: 50
    queue_wait_normalize_ms: 1000
`); err != nil {
		t.Fatalf("合法的扩展项配置必须通过，实际: %v", err)
	}
}

// TestValidateProgressFallbackTokensPerChunk 锁定 M6 折算系数的取值区间。
//
// 它是"块 → Token"的乘性因子：负值没有物理含义；而 **0 是有意义的取值**
// （不做折算，与引入 M6 修正之前一致），必须放行。
func TestValidateProgressFallbackTokensPerChunk(t *testing.T) {
	if _, err := loadRouting(t, "\n  progress:\n    fallback_tokens_per_chunk: 0\n"); err != nil {
		t.Fatalf("折算系数为 0（不折算）必须通过，实际: %v", err)
	}
	if _, err := loadRouting(t, "\n  progress:\n    fallback_tokens_per_chunk: 1\n"); err != nil {
		t.Fatalf("折算系数为 1（一块一 Token）必须通过，实际: %v", err)
	}
	if _, err := loadRouting(t, "\n  progress:\n    fallback_tokens_per_chunk: -0.5\n"); err == nil {
		t.Fatal("折算系数为负应被拒绝")
	}
}
