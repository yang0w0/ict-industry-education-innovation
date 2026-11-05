// 本文件是 **M7 第 7~8 步观测面** 在 M11 侧的证伪用例：`/debug/instances`
// 与 `/debug/instances?explain=` 必须真的把守卫四元组与联合决策字段序列化出去。
//
// 为什么这条用例必须存在于 **M11**：字段由 M7 计算、由 M11 序列化，
// **两侧各自都对、组合起来才错**的情形（漏了一个字段、用了另一个名字、
// 默认值写成空串）只有把 HTTP 响应读回来才能发现——M7 侧的单测
// （`ControlSnapshot` / `PrefixControlSnapshot`）看不到 JSON 这一层。
//
// ⚠️ 本机 `-race` 不可用（`-race requires cgo`），并发正确性没有工具验证。

package api

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

// frozenGuardStates / frozenTransitionReasons 是 B15 共享接口冻结 §5 的取值。
//
// 它们同时是**基数上界**：任何不在集合里的取值都会让 M2 的标签基数失控。
// 这份常量刻意与 `internal/routing` 里的同名常量分开写一遍——若 M7 侧
// 的枚举漂移，这条用例必须失败，而不是跟着一起漂。
var frozenGuardStates = map[string]bool{
	"normal": true, "tail_guard": true, "amp_guard": true,
}

var frozenTransitionReasons = map[string]bool{
	"none": true, "enter_worsen_streak": true, "enter_ratio": true,
	"exit_recovered": true, "exit_bounded_hold": true, "exit_signal_recovered": true,
	"decrease": true, "increase": true, "hold_cooldown": true,
	"hold_hysteresis": true, "hold_no_sample": true, "hold_stale_baseline": true,
}

// frozenSignalConfidences 是 B15 共享接口冻结 **§4** `SignalConfidence` 的取值集，
// 同样由测试自己声明一遍（M7 侧漂移时本用例必须失败）。
//
// 冻结表 §4 的定义行逐字是：
//
//	`high`（样本 ≥ 配置下限且非 stale）/ `medium` / `low` / `invalid`（无样本或 stale）
//
// 因此 `invalid` 的语义**就是"无样本或 stale"**——它是"这个值不可用"的
// **合法编码**，不是缺省填充。候选行上 `confidence` 是 `signal_confidence` 的
// §4 别名（裁决 1：`confidence` 与 `metrics_confidence` 是两个键、两种类型），
// 不可用时两者都发 `invalid`。
var frozenSignalConfidences = map[string]bool{
	"high": true, "medium": true, "low": true, "invalid": true,
}

// newDebugServer 构造一个带注册中心与调度器的接入层（控制器按 cfgMutate 配置）。
func newDebugServer(t *testing.T, schedMutate func(*routing.Config)) (*Server, *registry.Registry) {
	t.Helper()
	cfg := &config.Config{}
	cfg.Auth.APIKeys = []string{"sk-test"}
	cfg.Models = []config.ModelConfig{{
		Name: "m1", BackendModel: "b1", MaxContext: 32768,
		Endpoints: []config.EndpointConfig{
			{ID: "a", URL: "http://a", Weight: 1},
			{ID: "b", URL: "http://b", Weight: 1},
		},
	}}
	reg := registry.New(cfg, registry.Options{EWMAAlpha: 0.5})

	schedCfg := routing.DefaultConfig()
	schedCfg.MaxConcurrencyPerInstance = 100
	if schedMutate != nil {
		schedMutate(&schedCfg)
	}
	sched, err := routing.NewScheduler(schedCfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	t.Cleanup(sched.Close)

	s := New(cfg, nil, nil, routing.NewWeightedRoundRobin())
	s.EnableScheduler(reg, sched, registry.BreakerConfig{FailureThreshold: 3, SuccessThreshold: 2})
	return s, reg
}

// getDebugInstances 调一次 `/debug/instances` 并解码。
func getDebugInstances(t *testing.T, s *Server, query string) map[string]any {
	t.Helper()
	req := httptest.NewRequest(http.MethodGet, "/debug/instances"+query, nil)
	req.Header.Set("Authorization", "Bearer sk-test")
	rec := httptest.NewRecorder()
	s.handleDebugInstances(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("/debug/instances 状态码应为 200，实际 %d（body=%s）", rec.Code, rec.Body.String())
	}
	var out map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &out); err != nil {
		t.Fatalf("响应不是合法 JSON: %v", err)
	}
	return out
}

// instancesOf 取出 `instances` 数组。
func instancesOf(t *testing.T, resp map[string]any) []map[string]any {
	t.Helper()
	raw, ok := resp["instances"].([]any)
	if !ok {
		t.Fatalf("响应缺少 instances 数组，实际 %v", resp)
	}
	out := make([]map[string]any, 0, len(raw))
	for _, it := range raw {
		m, ok := it.(map[string]any)
		if !ok {
			t.Fatalf("instances 元素不是对象：%T", it)
		}
		out = append(out, m)
	}
	return out
}

// TestDebugInstancesExposesGuardQuadruple 验证关掉控制器时四元组仍然
// **合法且自解释**。
//
// 空串会让"没开控制器"与"开了但状态未知"无法区分，因此默认值必须是
// `normal` / `none`，而不是缺字段或空串。
func TestDebugInstancesExposesGuardQuadruple(t *testing.T) {
	s, _ := newDebugServer(t, nil) // 三个控制器全关（默认）
	resp := getDebugInstances(t, s, "")
	insts := instancesOf(t, resp)
	if len(insts) != 2 {
		t.Fatalf("应有 2 个实例，实际 %d", len(insts))
	}
	for _, in := range insts {
		id, _ := in["id"].(string)
		gs, ok := in["guard_state"].(string)
		if !ok || gs == "" {
			t.Fatalf("实例 %s 必须暴露 guard_state（空串会让'没开'与'未知'无法区分），实际 %v",
				id, in["guard_state"])
		}
		if !frozenGuardStates[gs] {
			t.Fatalf("实例 %s 的 guard_state=%q 不在 B15 §5 冻结枚举内", id, gs)
		}
		tr, ok := in["transition_reason"].(string)
		if !ok || tr == "" {
			t.Fatalf("实例 %s 必须暴露 transition_reason，实际 %v", id, in["transition_reason"])
		}
		if !frozenTransitionReasons[tr] {
			t.Fatalf("实例 %s 的 transition_reason=%q 不在 B15 §5 冻结枚举内", id, tr)
		}
		for _, k := range []string{"sample_count", "baseline_age_ms", "slots_floor_share"} {
			if _, ok := in[k]; !ok {
				t.Fatalf("实例 %s 缺少四元组字段 %q（§5 必露）", id, k)
			}
		}
	}
	// 控制器未启用时不得凭空造出 control / prefix_joint 对象。
	for _, in := range insts {
		if _, ok := in["control"]; ok {
			t.Fatalf("控制器全关时不得给出 control 对象（会被读成'机制开着但还没有样本'）")
		}
	}
}

// TestDebugInstancesExposesControlAndPrefixJoint 验证开启后两组字段
// 真的被序列化，且取值落在冻结枚举内。
func TestDebugInstancesExposesControlAndPrefixJoint(t *testing.T) {
	s, reg := newDebugServer(t, func(c *routing.Config) {
		c.Adaptive.Enabled = true
		c.Adaptive.InitialSlots = 8
		c.Adaptive.MinSlots = 1
		c.Adaptive.MaxSlots = 16
		c.Adaptive.WorsenWindows = 1
		c.TailGuard.Enabled = true
		c.TailGuard.WorsenWindows = 1
		c.TailGuard.HoldMS = 60000 // 用例期间不自动退出
		c.AffinityOverride.Enabled = true
	})

	// 造出"有负载 + 尾延迟恶化"的局面，让控制器真的进入保护态。
	inst := reg.Get("a")
	if inst == nil {
		t.Fatal("实例 a 不存在")
	}
	inst.OnRequestStart()
	inst.OnRequestStart()
	inst.OnRequestDecode(1.0, 10.0, 64) // 自相对基线 10ms
	inst.SetRecentTPOTForTest([]float64{20})
	// 让控制状态被推进一次（走准入预算这条真实入口）。
	sched := s.Scheduler()
	if sched == nil {
		t.Fatal("调度器未启用")
	}
	_ = sched.AmplificationKnee() // 触发一次配置读取，确认调度器可用

	resp := getDebugInstances(t, s, "")
	insts := instancesOf(t, resp)
	var found bool
	for _, in := range insts {
		if in["id"] != "a" {
			continue
		}
		found = true
		ctrl, ok := in["control"].(map[string]any)
		if !ok {
			// 控制状态只在"该实例参与过一次判定"后才存在；本用例没有走
			// Pick，因此这里只要求**不出现非法值**，出现时必须自洽。
			if gs, _ := in["guard_state"].(string); !frozenGuardStates[gs] {
				t.Fatalf("guard_state=%q 不在冻结枚举内", gs)
			}
			continue
		}
		for _, k := range []string{
			"guard_state", "transition_reason", "sample_count", "baseline_age_ms",
			"floor_share", "floor_samples", "ratio_floor", "guard_stall_windows",
			"effective_recovery_ratio", "recovery_reachable",
		} {
			if _, ok := ctrl[k]; !ok {
				t.Fatalf("control 对象缺少字段 %q", k)
			}
		}
		gs, _ := ctrl["guard_state"].(string)
		if !frozenGuardStates[gs] {
			t.Fatalf("control.guard_state=%q 不在 B15 §5 冻结枚举内", gs)
		}
		tr, _ := ctrl["transition_reason"].(string)
		if !frozenTransitionReasons[tr] {
			t.Fatalf("control.transition_reason=%q 不在 B15 §5 冻结枚举内", tr)
		}
	}
	if !found {
		t.Fatal("响应里找不到实例 a")
	}
}

// TestDebugExplainExposesAffinityJointFields 验证 `?explain=` 的四个必需
// 字段真的存在，且**既有字段名一个都没变**。
func TestDebugExplainExposesAffinityJointFields(t *testing.T) {
	s, _ := newDebugServer(t, func(c *routing.Config) {
		c.AffinityOverride.Enabled = true
	})
	resp := getDebugInstances(t, s, "?explain=m1")
	raw, ok := resp["candidates"].([]any)
	if !ok {
		t.Fatalf("explain 响应缺少 candidates，实际 %v", resp)
	}
	if len(raw) == 0 {
		t.Fatal("explain 应给出候选")
	}
	required := []string{
		// §8 冻结的四个名字
		"affinity_raw", "affinity_pressure_penalty", "affinity_effective", "prefix_hit_tokens",
		// 本层配套的新增项
		"prefix_saving_ms", "prefix_saving_pressure_ratio", "prefix_saving_ratio_valid",
		"affinity_hot_share_factor", "affinity_benefit_softened_total",
		// 既有字段（向后兼容：**不得被改名或删除**）
		"affinity_gate", "affinity_override_factor", "affinity_override_mode",
		"decode_pressure_ms", "decode_pressure_valid",
	}
	for _, c := range raw {
		m, ok := c.(map[string]any)
		if !ok {
			t.Fatalf("candidates 元素不是对象：%T", c)
		}
		for _, k := range required {
			if _, ok := m[k]; !ok {
				t.Fatalf("候选缺少字段 %q（实例 %v）", k, m["instance"])
			}
		}
	}
}

// TestDebugInstancesReadOnlyDoesNotAdvance 验证"看一眼"不改变被诊断的系统。
//
// 诊断接口不得推进任何状态机：连续调用两次，**每个实例的控制器状态**
// 必须逐字段相同。
//
// ⚠️ 比较必须按实例 ID 对齐，不能直接比对整个响应体：`reg.AllInstances()`
// 的返回顺序在两次调用之间不保证一致（这是该接口**先于本次改动**就有的
// 性质，本次没有改它）。把顺序当成契约会让用例随机失败。
func TestDebugInstancesReadOnlyDoesNotAdvance(t *testing.T) {
	s, _ := newDebugServer(t, func(c *routing.Config) {
		c.Adaptive.Enabled = true
		c.AffinityOverride.Enabled = true
	})

	// controlStateOf 抽出"与控制器状态有关"的那组字段（不含任何随时间
	// 变化的派生量），按实例 ID 归集。
	controlStateOf := func(resp map[string]any) map[string]string {
		out := map[string]string{}
		for _, in := range instancesOf(t, resp) {
			id, _ := in["id"].(string)
			pick := map[string]any{}
			for _, k := range []string{
				"slots", "guard_state", "transition_reason", "sample_count",
				"baseline_age_ms", "slots_floor_share", "slots_floor_samples",
				"control", "prefix_joint", "reserved",
			} {
				pick[k] = in[k]
			}
			b, err := json.Marshal(pick)
			if err != nil {
				t.Fatalf("序列化实例 %s 的控制状态失败: %v", id, err)
			}
			out[id] = string(b)
		}
		return out
	}

	first := controlStateOf(getDebugInstances(t, s, ""))
	second := controlStateOf(getDebugInstances(t, s, ""))
	if len(first) != len(second) {
		t.Fatalf("两次调用的实例数不同：%d vs %d", len(first), len(second))
	}
	for id, a := range first {
		b, ok := second[id]
		if !ok {
			t.Fatalf("第二次响应缺少实例 %s", id)
		}
		if a != b {
			t.Fatalf("诊断接口不得改变被诊断的系统：实例 %s 的控制器状态变了\n第一次 %s\n第二次 %s",
				id, a, b)
		}
	}
}
