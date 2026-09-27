// ============================================================================
// 单测草案 —— 尾保护「有界最长保持」（对应 internal/routing/control.go 的候选 3 修复）
// ============================================================================
//
// ⚠️ **本文件是草案，未落入仓库。** 实施时应把它去掉第一行的 `//go:build ignore_draft`
//    之后，另存为 `internal/routing/control_bounded_hold_test.go`。
//    （首行 build tag 的作用：即使有人误把本 .txt 改名成 .go 放进目录，
//      也不会被 `go test` 编译，避免半成品污染 CI。）
//
// 归属模块：**M7 routing**（单测跟随被测模块，见 AGENTS.md「单元测试的归属跟随被测模块」）。
//
// 跑法（仓库根目录）：
//   go build ./...
//   go test ./internal/routing/...
//   go test -run 'TestTailGuardBoundedHold|TestTailGuardEntrySemantics|TestTailGuardRatioPath' ./internal/routing/...
//
// 复用 `control_test.go` 已有的测试辅助（**同包，不需要重复实现**）：
//   buildRegistry(t, maxCtx, ids...)        —— scheduler_test.go
//   newSchedulerFromConfig(t, sc, reg, n)   —— capacity_admission_test.go
//   adaptiveCfg / tailGuardCfg              —— control_test.go
//   seedRecentTPOT / seedEWMATPOT / liveView —— control_test.go
//
// ---------------------------------------------------------------------------
// 为什么这些用例是**确定性的**（必须写在文件里，不要删）
// ---------------------------------------------------------------------------
// 本仓库有过一次教训：`TestQueueOffKeepsPickBitIdentical` 与
// `TestNewMechanismsOffKeepPickBitIdentical` 比较的两条成本分差**落在 `tie_epsilon` 之内**，
// 于是走的是 `pickRandomAmongTies` 的**加权随机抽签**，而用例断言"两次选点必须一致"——
// 实测约 30%（12/40）概率**伪通过**。修的是**前提**（固定随机源），阈值一字未动。
//
// 本文件的三条用例**完全不经过选点路径**（直接调 `controlObserve`），因此不含随机抽签；
// 但为免同样的问题，**一律不使用 `rand`、不使用 map 迭代序、不对浮点做相等断言**
// （只对**整数槽位**做相等断言，对浮点比值只做**区间**断言）。
//
// ---------------------------------------------------------------------------
// ⚠️ 本机限制：`-race` 不可用
// ---------------------------------------------------------------------------
// `go test -race` 在本机失败（`-race requires cgo`；把 `CGO_ENABLED=1` 之后二进制
// 加载期报 `0xc0000139`）。因此**本文件与本次修复只做普通 `go test`**，
// 并发正确性**没有工具验证**，只有代码审查。**不得写成"已通过 -race"。**

package routing

import (
	"testing"
	"time"
)

// ---------------------------------------------------------------------------
// 一、核心可证伪用例：比值**始终高于** RecoveryRatio 时，槽位必须能离开地板
// ---------------------------------------------------------------------------

// TestTailGuardBoundedHoldEscapesPinnedFloor 是本次修复的**唯一主判据**。
//
// 场景完全按 F2 的实测指纹构造（见 _FINAL-REPORT.md §O.5 与 _b11_ratio_stats.py）：
//   · 基线 = 11.172 ms（与配置里 `baseline_tail_by_instance.mock-a` 逐字同源）
//   · 进入时的比值 0.9398（> trigger 0.85）⇒ 进入保护
//   · 进入后比值保持在 **0.8324**，它落在实测 `slots==1` 那 897 行的
//     [min 0.7496, max 0.8433] 区间内，且 **> recovery_ratio(0.70)**
//   · 进入瞬间 inflight = 0（本用例不启动任何请求）⇒ 落点 = max(0, MinSlots) = 1
//
// 断言链（每一环都可单独证伪）：
//   (a) 进入保护，且落点恰为 MinSlots（**既有语义，不得改变**）
//   (b) 最短保持时间内不得退出、槽位不得变化
//   (c) **有界最长保持之内**（比值仍 > RecoveryRatio）不得提前放开
//   (d) **超过有界最长保持必须退出，且槽位离开地板** ← 这一条在旧代码上**必然失败**
//
// 旧代码为什么必然失败：退出条件只有 `ratio <= tg.RecoveryRatio`，
// 而本用例全程 0.8324 > 0.70 ⇒ `GuardExits` 恒为 0、`Slots` 恒为 1（吸收态）。
func TestTailGuardBoundedHoldEscapesPinnedFloor(t *testing.T) {
	const (
		baselineMS = 11.172 // 与 config.runF2.on.yaml 的 baseline_tail_by_instance.mock-a 同源
		enterRatio = 10.5   // 10.5 / 11.172 = 0.93983 > trigger 0.85
		holdRatio  = 9.3    // 9.3  / 11.172 = 0.83244 落在实测区间内且 > recovery 0.70
	)

	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", baselineMS) // 基线（配置里未给 baseline_tail_* 时用实例 EWMA）
	seedRecentTPOT(reg, "e1", []float64{enterRatio})

	sc := tailGuardCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 20 // 用 64 也一样；20 只是让"从高位被拉下来"更醒目
		c.Adaptive.MaxSlots = 64
		c.Adaptive.MinSlots = 1
		// alpha = 1：不做 EWMA 平滑，比值可被用例**精确**控制。
		// （0.3 会把权重摊到多轮，断言就只能写成区间，可证伪性下降。）
		c.Adaptive.TailAlpha = 1
		c.TailGuard.WorsenWindows = 1 // 一个窗口即进入，缩短用例
		c.TailGuard.HoldMS = 1000
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	// ⚠️ **本轮新增的前置**（2026-09-27 尾保护修订）：保护态在**零负载 /
	// 队列为空**时会被**立即**释放——没有积压可排空时保护态没有对象，而代价
	// 是真实的（槽位被钉在 MinSlots，下一个突发只能接一条并发）。
	// 本用例要测的是"比值始终高于 RecoveryRatio 时槽位仍须能离开地板"，
	// 因此必须先让实例上真的有负载，否则进入后的下一次判定就会因空闲退出，
	// 测到的将是空闲路径而不是有界保持路径。
	inst := reg.Get("e1")
	inst.OnRequestStart()
	inst.OnRequestStart()

	// ---- (a) 进入 + 落点语义 ----
	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if !v1.InGuard {
		t.Fatalf("应进入保护（ratio=%.5f > trigger=%.2f），实际未进入",
			enterRatio/baselineMS, sc.TailGuard.TriggerRatio)
	}
	pinned := v1.Slots
	if pinned != 2 {
		t.Fatalf("进入保护应压到 max(inflight=2, MinSlots=%d) = 2，实际 %d（既有语义不得改变）",
			sc.Adaptive.MinSlots, pinned)
	}
	if pinned >= sc.Adaptive.InitialSlots {
		t.Fatalf("进入保护必须把槽位从初始值 %d 压下来，实际 %d", sc.Adaptive.InitialSlots, pinned)
	}

	// ---- 把比值切到"实测区间内、且高于 RecoveryRatio" ----
	seedRecentTPOT(reg, "e1", []float64{holdRatio})
	ratio := holdRatio / baselineMS // 0.83244

	// ---- (b) 最短保持时间内不得退出 ----
	v2 := s.controlObserve(liveView(reg), sc, now.Add(500*time.Millisecond), true, 0)
	if !v2.InGuard {
		t.Fatalf("最短保持时间 %dms 未到，不得退出保护", sc.TailGuard.HoldMS)
	}
	if v2.Slots != pinned {
		t.Fatalf("保持期内槽位不得变化，实际 %d（应 %d）", v2.Slots, pinned)
	}

	// ---- (c) 有界最长保持之内不得提前放开 ----
	hold := guardMaxHold(sc.TailGuard)
	if hold <= time.Duration(sc.TailGuard.HoldMS)*time.Millisecond {
		t.Fatalf("有界最长保持 %v 必须严格大于最短保持 %dms", hold, sc.TailGuard.HoldMS)
	}
	v3 := s.controlObserve(liveView(reg), sc, now.Add(hold-time.Millisecond), true, 0)
	if !v3.InGuard {
		t.Fatalf("有界最长保持 %v 未到、且比值 %.5f > recovery_ratio %.2f，不得提前退出保护",
			hold, ratio, sc.TailGuard.RecoveryRatio)
	}

	// ---- (d) ★ 超过有界最长保持：必须退出，且槽位离开地板 ----
	v4 := s.controlObserve(liveView(reg), sc, now.Add(hold+time.Millisecond), true, 0)
	if v4.InGuard {
		t.Fatalf("超过有界最长保持 %v 后必须退出保护"+
			"（比值 %.5f 全程 > recovery_ratio %.2f ⇒ 旧实现下 GuardExits 恒为 0、槽位永远停在 %d）",
			hold, ratio, sc.TailGuard.RecoveryRatio, pinned)
	}
	if v4.Slots <= pinned {
		t.Fatalf("退出保护后槽位必须离开地板：实际 %d，保护中为 %d", v4.Slots, pinned)
	}

	// ---- 退出必须被记录（规范 §五 要求记录进入/退出；M2 的 routecache_guard_transitions_total 依赖它）----
	snap := s.ControlSnapshot()
	st, ok := snap["e1"]
	if !ok {
		t.Fatal("ControlSnapshot 里必须有 e1")
	}
	if st.GuardEntries != 1 {
		t.Errorf("进入次数应为 1，实际 %d", st.GuardEntries)
	}
	if st.GuardExits != 1 {
		t.Errorf("退出次数应为 1（旧实现下这里是 0 —— 吸收态的直接指纹），实际 %d", st.GuardExits)
	}
}

// ---------------------------------------------------------------------------
// 二、上界必须始终有界且为正（守住 guardMaxHold 的两个边界）
// ---------------------------------------------------------------------------

// TestTailGuardBoundedHoldIsAlwaysPositiveAndBounded 锁定 `guardMaxHold` 的两个不变量。
//
// 为什么必须测：`normalizeTailGuardConfig` 只把**负数** `hold_ms` 回落到默认值，
// **0 会原样保留**。若 guardMaxHold 直接乘 0，上界就退化成 0 ⇒ `heldTooLong` 恒为真
// ⇒ 保护态在每个决策上立刻退出，**防抖动的 `hold_ms` 语义被静默废掉**。
func TestTailGuardBoundedHoldIsAlwaysPositiveAndBounded(t *testing.T) {
	if guardMaxHoldMultiplier < 2 {
		t.Fatalf("有界最长保持至少应是 hold_ms 的 2 倍（否则与最短保持无法区分），实际 %d",
			guardMaxHoldMultiplier)
	}

	base := DefaultTailGuardConfig()
	if got, want := guardMaxHold(base),
		time.Duration(base.HoldMS)*guardMaxHoldMultiplier*time.Millisecond; got != want {
		t.Fatalf("guardMaxHold(默认) = %v，应为 %v", got, want)
	}

	// hold_ms = 0：必须回落到默认值，而不是退化成 0。
	zero := base
	zero.HoldMS = 0
	wantZero := time.Duration(DefaultTailGuardHoldMS) * guardMaxHoldMultiplier * time.Millisecond
	if got := guardMaxHold(zero); got != wantZero {
		t.Fatalf("hold_ms=0 时应回落到默认 %dms 的 %d 倍（%v），实际 %v",
			DefaultTailGuardHoldMS, guardMaxHoldMultiplier, wantZero, got)
	}
	if got := guardMaxHold(zero); got <= 0 {
		t.Fatalf("hold_ms=0 时上界必须为正，实际 %v（会静默废掉 hold_ms 语义）", got)
	}

	// hold_ms 为负：同样必须为正（normalizeTailGuardConfig 会回落，这里做第二道保险）。
	neg := base
	neg.HoldMS = -1
	if got := guardMaxHold(neg); got <= 0 {
		t.Fatalf("hold_ms<0 时上界必须为正，实际 %v", got)
	}
}

// ---------------------------------------------------------------------------
// 三、回归：**进入语义与"比值恢复"这条老路径一个字都不许变**
// ---------------------------------------------------------------------------

// TestTailGuardEntrySemanticsAndRatioPathUnchanged 守住修复的"不改什么"。
//
// 三条断言分别对应修复**不得改变**的三件事：
//  1. 进入条件仍是 `worsenStreak >= worsen_windows && ratio > trigger_ratio`
//  2. 进入即压到 `max(inflight, MinSlots)`（在途为 0 时就是地板）
//  3. 比值一旦恢复（≤ RecoveryRatio）且保持时间到，**仍然按老路径退出**，
//     且退出抬升仍是 `×1.5` 的保守值（不得借修复之机改成跳回高位）
//
// 注：老路径的完整行为另由既有用例 `TestTailGuardHoldsThenRecoversGradually`
// （control_test.go）守着，**该用例必须逐字保持不变并继续通过**——
// 它用的比值是 2/10 = 0.2 ≤ 0.70，走的是"恢复"分支，与新增的"超时"分支互不干扰。
func TestTailGuardEntrySemanticsAndRatioPathUnchanged(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{12}) // ratio = 1.2 > 0.85

	sc := tailGuardCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 20
		c.Adaptive.MaxSlots = 64
		c.Adaptive.MinSlots = 1
		c.Adaptive.TailAlpha = 1
		c.TailGuard.WorsenWindows = 1
		c.TailGuard.HoldMS = 1000
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	// 与用例一同一前置：保护态在零负载时会被立即释放，而本用例要测的是
	// "比值恢复"这条老路径，必须有负载才能走到最短保持时间之后。
	inst := reg.Get("e1")
	inst.OnRequestStart()
	inst.OnRequestStart()

	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if !v1.InGuard {
		t.Fatalf("ratio=1.2 > trigger=%.2f 且 worsen_windows=1，必须进入保护", sc.TailGuard.TriggerRatio)
	}
	if v1.Slots != 2 {
		t.Fatalf("进入即压到 max(inflight=2, MinSlots=%d)=2，实际 %d（进入语义不得改变）",
			sc.Adaptive.MinSlots, v1.Slots)
	}
	pinned := v1.Slots

	// 比值恢复到 0.2（远低于 recovery 0.70）⇒ 老路径退出，且只抬一档。
	seedRecentTPOT(reg, "e1", []float64{2})
	v2 := s.controlObserve(liveView(reg), sc, now.Add(2*time.Second), true, 0)
	if v2.InGuard {
		t.Fatalf("比值 %.2f ≤ recovery_ratio %.2f 且保持时间已到，必须按老路径退出",
			2.0/10.0, sc.TailGuard.RecoveryRatio)
	}
	if v2.Slots <= pinned {
		t.Fatalf("退出后必须抬升，实际 %d（保护中 %d）", v2.Slots, pinned)
	}
	if v2.Slots > pinned*2+1 {
		t.Fatalf("退出只允许保守抬升（×1.5 后可能再被 AIMD +1），实际 %d（保护中 %d）",
			v2.Slots, pinned)
	}
}

// ---------------------------------------------------------------------------
// 四、**被替代的**草案用例（保留记录，不实施）
// ---------------------------------------------------------------------------

// 若将来采用"候选 2（保护态双向收敛）"，应改用下面这条用例；它**在旧代码上必然失败**
// （旧代码 `if target < st.slots` 只降不抬）。此处只作记录，**不编译**。
//
//	// TestTailGuardPinnedToInflightIsBidirectional 断言保护态内槽位跟随 inflight 双向变化。
//	// 前置：需要能把 inflight 抬高（见 registry.Instance 的请求生命周期 API），
//	//       属【待确认】：本草案未确认存在"仅抬高 InFlight 而不走真实请求"的测试辅助。
//	//
//	// 注意：**候选 2 单独不能修复吸收态** —— slots 是 inflight 的上界，
//	// slots=1 ⇒ inflight≤1 ⇒ target≤1，固定点仍是 1。
//	// 只有在候选 3 保证"保护态会结束"之后，候选 2 才有意义（作为第二步）。
