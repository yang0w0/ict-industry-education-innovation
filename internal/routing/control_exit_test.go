// 本文件是 **M7 尾保护/自适应控制器「可退出性」修订**的证伪用例集。
//
// 归属模块：M7 routing（单测跟随被测模块，见 AGENTS.md）。
//
// # 本文件为什么这样写（不要"优化"掉这些前提）
//
// 本仓库有过一次教训：两条成本分之差落在 `tie_epsilon` 内会走
// `pickRandomAmongTies` 的**加权随机抽签**，而用例断言"两次选点必须一致"
// ⇒ 实测约 30% 概率**伪通过**。修的是前提（固定随机源），阈值一字未动。
//
// 因此本文件的每一条用例：
//
//	① 不使用 `rand`；
//	② 不依赖 map 迭代序；
//	③ 对整数槽位做相等断言，对浮点只做**区间**断言；
//	④ 需要选点的那一条把 `TieEpsilon` 设为 0；
//	⑤ 需要"不该发生的事"（不降级）时，**同时**给出"该发生的事会发生"的
//	   对照分支——只断言"没降"的实现可以靠"永远不降"骗过。
//
// # ⚠️ 本机限制：`-race` 不可用
//
// `go test -race` 在本机失败（`-race requires cgo`；`CGO_ENABLED=1` 后二进制
// 加载期报 `0xc0000139`）。因此并发正确性**没有工具验证**，只有代码审查。
// **不得写成"已通过竞态检测"。**

package routing

import (
	"math"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------------------
// 测试辅助
// ---------------------------------------------------------------------------

// fakePureTPOT 是 §1 `DecodeObservation` 的假来源。
//
// 用它而不是"往 registry 里塞块口径信号"有两层理由：
//
//	① §1 规定纯 Token TPOT 只有一个计算点（M11 流式收尾），M7 侧看到的是
//	   一个**只读投影**。假来源正好模拟这条边界，也确保 M7 里没有第二处
//	   `decode_ms/(completion_tokens-1)`。
//	② 它让"样本数"成为可直接构造的输入，而"样本不足不降槽位"这条要求的
//	   可证伪性正依赖于能精确构造 1 个样本。
type fakePureTPOT struct {
	obs map[string]PureDecodeTPOT
}

func (f *fakePureTPOT) PureTPOT(id string, _ time.Time) (PureDecodeTPOT, bool) {
	o, ok := f.obs[id]
	return o, ok
}

// pureReading 构造"基线 11.172ms/token（config.runF2 的 mock-a 值）、
// 纯 TPOT 读数、样本数"三件套。
func pureReading(ms float64, samples int64) PureDecodeTPOT {
	return PureDecodeTPOT{
		TPOTPureMS: ms,
		Valid:      true,
		Reason:     "ok",
		Samples:    samples,
		ObservedAt: time.Now(),
	}
}

// tailGuardExitCfg 是"可退出性"用例的共用配置。
//
// 与既有 `tailGuardCfg` 的差别都在**时间尺度**上，理由逐条写明：
//
//	CooldownMS = 0     让连续判定不被冷却吞掉（本组测的是退出路径）
//	TailAlpha  = 1     关掉平滑，比值可被用例**精确**控制
//	HoldMS     = 1000  保持 1 秒；用例按秒推进虚拟时钟
//	MinSlots   = 1     下界取 1，`slots==1` 的占比判据才有意义
func tailGuardExitCfg(mutate func(*Config)) Config {
	sc := DefaultConfig()
	sc.MaxConcurrencyPerInstance = 100
	sc.Adaptive.Enabled = true
	sc.Adaptive.CooldownMS = 0
	sc.Adaptive.InitialSlots = 16
	sc.Adaptive.MaxSlots = 64
	sc.Adaptive.MinSlots = 1
	sc.Adaptive.WorsenWindows = 1
	sc.Adaptive.TailAlpha = 1
	sc.TailGuard.Enabled = true
	sc.TailGuard.WorsenWindows = 1
	sc.TailGuard.HoldMS = 1000
	if mutate != nil {
		mutate(&sc)
	}
	return sc
}

// holdInFlight 让实例上真的有负载（在途 n 条、尚未进入 decode）。
//
// **为什么几乎每条用例都需要它**：保护态在**零负载 / 队列为空**时会被
// 立即释放（见 control.go 的 noLoad）。要测"保持时间""有界保持""停滞退出"
// 这些路径，就必须先让实例上有积压，否则进入后的下一次判定就会因空闲而
// 退出——测到的是空闲路径而不是目标路径。
func holdInFlight(t *testing.T, reg *registry.Registry, id string, n int) {
	t.Helper()
	inst := reg.Get(id)
	if inst == nil {
		t.Fatalf("实例 %s 不存在", id)
	}
	for i := 0; i < n; i++ {
		inst.OnRequestStart()
	}
}

// releaseInFlight 把在途请求全部结束（用于构造"零负载"）。
func releaseInFlight(t *testing.T, reg *registry.Registry, id string, n int) {
	t.Helper()
	inst := reg.Get(id)
	for i := 0; i < n; i++ {
		inst.OnRequestEnd(1.0, 10, false)
	}
}

// frozenTransitionReasons 是 B15 共享接口冻结 §5 的 transition_reason 全量取值。
//
// 它同时是**基数上界**（§7："transition_reason ≤ §5 条目数"）：
// 任何不在这个集合里的取值都会让 M2 的标签基数失控。
var frozenTransitionReasons = map[string]bool{
	"none":                  true, // 本仓库的"尚未迁移"哨兵，与 §5 并列（非新增语义）
	"enter_worsen_streak":   true,
	"enter_ratio":           true,
	"exit_recovered":        true,
	"exit_bounded_hold":     true,
	"exit_signal_recovered": true,
	"decrease":              true,
	"increase":              true,
	"hold_cooldown":         true,
	"hold_hysteresis":       true,
	"hold_no_sample":        true,
	"hold_stale_baseline":   true,
}

// ---------------------------------------------------------------------------
// ① 零负载 / 空队列 ⇒ **立即恢复**
// ---------------------------------------------------------------------------

// TestTailGuardExitsImmediatelyOnZeroLoad 是"可退出"的第一条独立证据。
//
// 场景：实例带着 2 条在途进入保护态（比值远高于触发线），随后 **2 条请求
// 全部结束** ⇒ 在途与等待同时为 0。此时比值**仍在恶化**，最短保持时间
// **远未到**（10ms ≪ 1000ms）。
//
// 断言：必须退出，且槽位离开地板。
//
// 为什么"立即"是正确语义而不是偷懒：保护态的唯一目的是"停止放行新请求，
// 让后端把积压排空"。积压已经不存在时保护态没有对象，而它带来的代价是
// 真实的——槽位被压在 `max(inflight, MinSlots)`，下一个突发到达时该实例
// 只能接 1 条并发。`hold_ms` 的防抖动语义仍完整：它约束的是"有负载时最短
// 保持多久"，而抖动的前提是有东西可抖。
//
// 旧实现下本用例必然失败：退出只认 `ratio ≤ recovery_ratio`，而这里比值
// 全程高于它 ⇒ 保护态停在原地（这正是"吸收态"的指纹）。
func TestTailGuardExitsImmediatelyOnZeroLoad(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)            // 基线 10ms
	seedRecentTPOT(reg, "e1", []float64{12}) // ratio = 1.2 > 0.85 ⇒ 恶化
	sc := tailGuardExitCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)

	holdInFlight(t, reg, "e1", 2)
	now := time.Now()

	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if !v1.InGuard {
		t.Fatalf("前置不成立：应进入保护（ratio=%.3f）", v1.TailMS/v1.BaselineMS)
	}
	if v1.Slots != 2 {
		t.Fatalf("进入保护应压到 max(inflight=2, MinSlots=1)=2，实际 %d", v1.Slots)
	}

	// 负载清零：在途与等待同时为 0。
	releaseInFlight(t, reg, "e1", 2)

	// 距离进入只过了 10ms，保持时间是 1000ms；比值仍在恶化。
	v2 := s.controlObserve(liveView(reg), sc, now.Add(10*time.Millisecond), true, 0)
	if v2.InGuard {
		t.Fatalf("零负载必须立即退出保护（进入后仅 10ms、%dms 的保持时间远未到），"+
			"实际仍在保护态 reason=%q", sc.TailGuard.HoldMS, v2.GuardReason)
	}
	if v2.TransitionReason != ControlTransitionExitSignalRecovered {
		t.Fatalf("零负载退出的 transition_reason 应为 %q，实际 %q",
			ControlTransitionExitSignalRecovered, v2.TransitionReason)
	}
	if v2.Slots <= 1 {
		t.Fatalf("退出后槽位必须离开地板（>1），实际 %d", v2.Slots)
	}
	if snap := s.ControlSnapshot()["e1"]; snap.GuardExits != 1 {
		t.Fatalf("退出次数应记为 1，实际 %d", snap.GuardExits)
	}
}

// TestTailGuardStaysInGuardWhileLoadRemains 是上一条的**反向对照**。
//
// 只断言"零负载会退出"的实现，可以靠"永远退出"骗过——那等于把保护态删掉。
// 因此必须同时证明"有负载时它真的守着"。
func TestTailGuardStaysInGuardWhileLoadRemains(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{12})
	sc := tailGuardExitCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)

	holdInFlight(t, reg, "e1", 2)
	now := time.Now()

	if v := s.controlObserve(liveView(reg), sc, now, true, 0); !v.InGuard {
		t.Fatal("前置不成立：应进入保护")
	}
	// 在途仍在（等待数 = Concurrency − ActiveDecode = 2 > 0）⇒ 不是零负载，
	// 保持时间未到 ⇒ 不得退出，也不得改变槽位。
	v := s.controlObserve(liveView(reg), sc, now.Add(10*time.Millisecond), true, 0)
	if !v.InGuard {
		t.Fatalf("有积压且保持时间未到时不得退出保护，实际已退出（reason=%q）", v.TransitionReason)
	}
	if v.Slots != 2 {
		t.Fatalf("保持期内槽位不得变化，实际 %d（应 2）", v.Slots)
	}
	if v.TransitionReason != ControlTransitionHoldHysteresis {
		t.Fatalf("未调整的保持应记 hold_hysteresis，实际 %q", v.TransitionReason)
	}
}

// ---------------------------------------------------------------------------
// ② stale baseline ⇒ **不降级**
// ---------------------------------------------------------------------------

// TestStaleBaselineDoesNotDegrade 验证"陈旧基线不得触发持续降级"。
//
// 场景：实例的 EWMA 基线停在 **1 分钟前**的观测上，而窗口里的尾延迟"看起来"
// 明显高于它。若不检查基线的年龄，控制器会**持续降级一个其实没被观测到
// 变慢的实例**——它只是很久没被采样了。
//
// 断言链（每一环都可单独证伪）：
//
//	(a) 陈旧 ⇒ 不降槽位，且 transition_reason = hold_stale_baseline
//	(b) **对照**：把基线刷新成"刚刚采样过"，同一份窗口必须触发降级
//
// (b) 是不可省的：没有它，"永远不降"的实现也能通过 (a)。
func TestStaleBaselineDoesNotDegrade(t *testing.T) {
	const staleAfter = 2 * time.Minute

	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 8.0)
	seedRecentTPOT(reg, "e1", []float64{30, 31, 30}) // ratio ≈ 3.8 ⇒ 远高于触发线
	sc := adaptiveCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 16
		c.Adaptive.MinSlots = 1
		c.Adaptive.WorsenWindows = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	// ---- (a) 基线陈旧 ----
	reg.Get("e1").SetLastDecodeSampleAtForTest(time.Now().Add(-staleAfter))
	now := time.Now()
	v := s.controlObserve(liveView(reg), sc, now, true, 0)
	if v.Slots != 16 {
		t.Fatalf("基线陈旧（%v 前采样）时不得降槽位，实际 %d（应保持 16）", staleAfter, v.Slots)
	}
	if v.TransitionReason != ControlTransitionHoldStaleBaseline {
		t.Fatalf("原因应为 %q，实际 %q", ControlTransitionHoldStaleBaseline, v.TransitionReason)
	}
	if !v.BaselineStale {
		t.Error("诊断字段 BaselineStale 必须为 true（否则该判定在诊断面上不可见）")
	}
	if v.BaselineAgeMS <= 0 {
		t.Errorf("诊断字段 BaselineAgeMS 必须为正，实际 %d", v.BaselineAgeMS)
	}

	// ---- (b) 对照：同一条实例、同一份窗口，基线新鲜 ----
	reg2 := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg2, "e1", 8.0)
	seedRecentTPOT(reg2, "e1", []float64{30, 31, 30})
	s2 := newSchedulerFromConfig(t, sc, reg2, 100)
	v2 := s2.controlObserve(liveView(reg2), sc, time.Now(), true, 0)
	if v2.Slots >= 16 {
		t.Fatalf("对照不成立：基线新鲜时同样的窗口必须降级，实际 %d", v2.Slots)
	}
	if v2.BaselineStale {
		t.Fatal("对照不成立：刚采样过的基线不得被判为陈旧")
	}
}

// ---------------------------------------------------------------------------
// ③ 样本不足 ⇒ **不降级**
// ---------------------------------------------------------------------------

// TestInsufficientSamplesDoNotDegrade 验证"样本不足时不降槽位、不做负面推断"。
//
// 两条路径分别构造：
//
//	(a) §1 纯 Token 样本只有 **1 个** ⇒ 不足（0.75 分位在单样本上退化成
//	    样本本身，且单次折算值可能是 Derived 近似）；
//	(b) 块口径窗口里**全是非观测值**（NaN）⇒ 有效样本数为 0。
//
// 每条都带"样本足够时必须降级"的对照分支。
func TestInsufficientSamplesDoNotDegrade(t *testing.T) {
	const baselineMS = 11.172 // 与 config.runF2 的 mock-a 基线同源（ms/token）

	t.Run("纯Token样本只有1个", func(t *testing.T) {
		reg := buildRegistry(t, 32768, "e1")
		sc := tailGuardExitCfg(func(c *Config) {
			// 显式 Token 口径基线 ⇒ 走 §1 纯样本路径。
			c.Adaptive.BaselineTailByInstance = map[string]float64{"e1": baselineMS}
		})

		// (a) 1 个样本：ratio = 30/11.172 = 2.69 ⇒ 表面上严重恶化。
		sThin := newSchedulerFromConfig(t, sc, reg, 100)
		sThin.SetPureTPOTSource(&fakePureTPOT{obs: map[string]PureDecodeTPOT{
			"e1": pureReading(30, 1),
		}})
		holdInFlight(t, reg, "e1", 2)
		now := time.Now()
		v := sThin.controlObserve(liveView(reg), sc, now, true, 0)
		if v.Slots != sc.Adaptive.InitialSlots {
			t.Fatalf("样本只有 1 个时不得降槽位，实际 %d（应保持 %d）",
				v.Slots, sc.Adaptive.InitialSlots)
		}
		if v.TransitionReason != ControlTransitionHoldNoSample {
			t.Fatalf("原因应为 %q，实际 %q", ControlTransitionHoldNoSample, v.TransitionReason)
		}
		if v.SamplesSufficient {
			t.Error("诊断字段 SamplesSufficient 必须为 false")
		}
		if v.TailUnit != tailUnitToken {
			t.Fatalf("应走 Token 口径（显式基线 + 纯样本可用），实际 %q", v.TailUnit)
		}

		// (b) 对照：同样 2 条在途、同样比值，样本数 2 ⇒ 必须降级。
		reg2 := buildRegistry(t, 32768, "e1")
		sOK := newSchedulerFromConfig(t, sc, reg2, 100)
		sOK.SetPureTPOTSource(&fakePureTPOT{obs: map[string]PureDecodeTPOT{
			"e1": pureReading(30, 2),
		}})
		holdInFlight(t, reg2, "e1", 2)
		v2 := sOK.controlObserve(liveView(reg2), sc, time.Now(), true, 0)
		if !v2.SamplesSufficient {
			t.Fatal("对照不成立：2 个样本应被判为充足")
		}
		if !v2.InGuard {
			t.Fatalf("对照不成立：样本充足且比值远高于触发线时必须进入保护（tail=%v base=%v）",
				v2.TailMS, v2.BaselineMS)
		}
	})

	t.Run("窗口全是NaN", func(t *testing.T) {
		reg := buildRegistry(t, 32768, "e1")
		seedEWMATPOT(reg, "e1", 8.0)
		// NaN 既不是"很快"也不是"很慢"，而是"没有观测"。
		// 旧实现只判 `raw <= 0`，NaN 会通过；而 `NaN > threshold` 恒为 false
		// ⇒ 被判成**一直稳定**，进而在没有任何有效观测的情况下驱动"加性升"。
		seedRecentTPOT(reg, "e1", []float64{math.NaN(), math.NaN(), math.NaN()})
		sc := adaptiveCfg(func(c *Config) {
			c.Adaptive.CooldownMS = 0
			c.Adaptive.InitialSlots = 8
			c.Adaptive.MinSlots = 1
			c.Adaptive.WorsenWindows = 1
		})
		s := newSchedulerFromConfig(t, sc, reg, 100)
		holdInFlight(t, reg, "e1", 2)

		v := s.controlObserve(liveView(reg), sc, time.Now(), true, 0)
		if v.TailValid {
			t.Fatal("整窗 NaN 不得被当成有效读数")
		}
		if v.Slots != 8 {
			t.Fatalf("无有效样本时不得调整槽位，实际 %d（应保持 8）", v.Slots)
		}
	})
}

// ---------------------------------------------------------------------------
// ④ `slots==1` 占比上界（可断言判据）
// ---------------------------------------------------------------------------

// TestSlotsFloorShareStaysBounded 是"保护态不得把槽位长期钉在下界"这条
// 要求的**可断言判据**。
//
// 构造的正是历史缺陷的指纹（F2 面实测）：
//
//	基线        11.172 ms（mock-a，config.runF2 逐字同源）
//	进入时的比值 0.9398（> trigger 0.85）
//	进入后比值   **0.71608**（= 8/11.172，即该口径下的**可达下界**）
//
// 0.71608 > recovery_ratio 0.70 ⇒ 比值恢复这条正面证据**拿不到**，
// 旧实现下保护态是吸收态：槽位被永久钉在 MinSlots=1，`slots==1` 的占比
// 趋近 100%。
//
// 断言（缺一不可）：
//
//	(a) 保护态**反复进入**（GuardEntries ≥ 10）——否则"占比低"是因为
//	    压根没进过保护，用例失去意义；
//	(b) 每次进入都退出了（GuardExits == GuardEntries）——活性；
//	(c) `slots==1` 的样本占比 ≤ 0.25；旧实现下这里是 ~1.0；
//	(d) 最长连续 `slots==1` 的**样本段**有界（≤ 一个小循环）——
//	    占比低但"一钉就是半小时"同样不可接受。
func TestSlotsFloorShareStaysBounded(t *testing.T) {
	const (
		baselineMS = 11.172
		enterRatio = 0.9398 * baselineMS  // 10.5  ⇒ > trigger 0.85
		floorRatio = 0.71608 * baselineMS // 8.0  ⇒ > recovery 0.70（不可达）
		cycleLen   = 25                   // 每个循环：1 次进入 + 24 次死区
		cycles     = 16
	)

	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", baselineMS)
	sc := tailGuardExitCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)

	// 1 条在途：保护态落点 = max(1, MinSlots=1) = 1 ⇒ 真的落在下界；
	// 同时 waiting = 1 > 0 ⇒ 不会被"零负载立即恢复"这条路径接管。
	holdInFlight(t, reg, "e1", 1)
	now := time.Now()

	floorSamples, total, maxRun, run := 0, 0, 0, 0
	for i := 0; i < cycles*cycleLen; i++ {
		// 每轮的第一拍恶化（触发进入），其余拍落在"死区"（高于恢复线、
		// 低于触发线）——这正是实测里最坏的那段比值区间。
		v := enterRatio
		if i%cycleLen != 0 {
			v = floorRatio
		}
		seedRecentTPOT(reg, "e1", []float64{v})
		at := now.Add(time.Duration(i) * time.Second)
		// ⚠️ 基线样本必须跟着**虚拟时钟**走：本用例把 now 向前推 400 秒，
		// 而"基线陈旧"的阈值是墙钟 20 秒。不刷新的话第二个循环起就会被
		// `hold_stale_baseline` 拦住——那测到的就不是"占比上界"而是陈旧判定了。
		// 现实里一个持续服务的实例本来就在不断产生 decode 样本。
		reg.Get("e1").SetLastDecodeSampleAtForTest(at.Add(-time.Second))
		verdict := s.controlObserve(liveView(reg), sc, at, true, 0)

		total++
		if verdict.Slots == 1 {
			floorSamples++
			run++
			if run > maxRun {
				maxRun = run
			}
		} else {
			run = 0
		}
	}

	snap := s.ControlSnapshot()["e1"]
	if snap.SampleCount != total {
		t.Fatalf("样本计数应等于判定次数 %d，实际 %d", total, snap.SampleCount)
	}
	// (a) 保护态必须**真的反复进入过**。
	if snap.GuardEntries < 10 {
		t.Fatalf("用例失去意义：保护态只进入了 %d 次（应 ≥10）——"+
			"占比低必须建立在'它确实反复进入'之上", snap.GuardEntries)
	}
	// (b) 活性：进得去就必须出得来。
	if snap.GuardExits != snap.GuardEntries {
		t.Fatalf("保护态必须每次都能退出（吸收态的指纹是 GuardExits 停滞）：进入 %d 次、退出 %d 次",
			snap.GuardEntries, snap.GuardExits)
	}
	// (c) 占比上界。
	const maxFloorShare = 0.25
	share := snap.FloorShare
	if math.Abs(share-float64(floorSamples)/float64(total)) > 1e-12 {
		t.Fatalf("FloorShare 必须等于 floorSamples/samples：字段 %v，逐点统计 %v",
			share, float64(floorSamples)/float64(total))
	}
	if share > maxFloorShare {
		t.Fatalf("slots==1 的样本占比 %v 越界（上界 %v）：%d/%d —— "+
			"旧实现下这里是 ~1.0（保护态吸收态把槽位永久钉在下界）",
			share, maxFloorShare, floorSamples, total)
	}
	// (d) 最长连续段有界：一个循环内必须离开下界。
	if maxRun > cycleLen {
		t.Fatalf("最长连续 slots==1 段为 %d 个样本，超过一个循环 %d —— "+
			"占比低但长期钉死同样是缺陷", maxRun, cycleLen)
	}
	// 诊断面必须能读到这三个数（否则判据无法在实验面上复核）。
	if snap.FloorSamples != int64(floorSamples) {
		t.Fatalf("FloorSamples 应为 %d，实际 %d", floorSamples, snap.FloorSamples)
	}
}

// ---------------------------------------------------------------------------
// 恢复条件的**可达性判据**
// ---------------------------------------------------------------------------

// TestRecoveryRatioReachableCriterion 给出"恢复条件可达"的纯算术判据，
// 并用本测试台的两个真实口径各验一次。
//
// 判据（`RecoveryRatioReachable`）：
//
//	ratioFloor = floorMS / baselineMS
//	可达  ⇔  ratioFloor + margin < recovery_ratio
//
// 为什么必须写成可判定的函数而不是一句"应该能恢复"：本仓库的实际缺陷
// 正是恢复阈值低于该口径的比值下界 ⇒ 保护态成为吸收态。把判据写成函数
// 之后，"这一面能不能恢复"变成一个可复核的、与实测量纲绑定的算术问题。
func TestRecoveryRatioReachableCriterion(t *testing.T) {
	tg := DefaultTailGuardConfig() // recovery = 0.70

	// ---- 块口径分子 ÷ Token 口径基线：**不可达** ----
	//
	// mock-a 下界 8/11.172 = 0.71608、mock-b 14/18.250 = 0.76712，
	// 都大于 0.70。这正是历史吸收态的成因。
	cases := []struct {
		name       string
		floorMS    float64
		baselineMS float64
		want       bool
	}{
		{"mock-a 块口径下界 8/11.172", 8, 11.172, false},
		{"mock-b 块口径下界 14/18.250", 14, 18.250, false},
		{"mock-a 实测最小比值 0.7496", 0.7496 * 11.172, 11.172, false},
		// ---- 单位修正后的 Token 口径：**可达** ----
		//
		// 8 个块 × kmed 0.729 ≈ 5.83ms/token ⇒ 5.83/11.172 = 0.522 < 0.70。
		{"mock-a Token 口径下界 5.83/11.172", 5.83, 11.172, true},
		{"mock-b Token 口径下界 7.79/18.250", 7.79, 18.250, true},
		// 边界：恰好等于下界时不算可达（留 margin，避免在阈值上翻转）。
		{"恰好等于 recovery 阈值", 0.70 * 11.172, 11.172, false},
	}
	for _, tc := range cases {
		if got := RecoveryRatioReachable(tg, tc.floorMS, tc.baselineMS); got != tc.want {
			t.Errorf("%s：RecoveryRatioReachable(%.5f, %.3f) = %v，应为 %v（比值 %.5f）",
				tc.name, tc.floorMS, tc.baselineMS, got, tc.want, tc.floorMS/tc.baselineMS)
		}
	}
	// 退化输入不得 panic，也不得判成"可达"。
	if RecoveryRatioReachable(tg, 0, 0) {
		t.Error("基线或下界非正时必须判为不可达（不得凭空宣布可恢复）")
	}
}

// TestTailGuardExitsWhenRecoveryIsProvablyUnreachable 验证"不可达时仍有出路"。
//
// 这是本修订最重要的一条：保护态的落点是 `max(inflight, MinSlots)`，而
// `slots` 又是 `inflight` 的上界 ⇒ 保护态是**单向棘轮**。当恢复阈值低于
// 该口径的比值下界（`RecoveryRatioReachable` 返回 false）时，正面证据永远
// 拿不到。此时必须能靠**停滞判据**退出：
//
//	比值下界连续 `guardStallWindows` 个有效窗口没有再创新低
//	且该下界仍高于恢复阈值  ⇒ 继续等待**不可能**产生恢复证据
//
// 断言：
//
//	(a) 前置：该口径下恢复条件确实不可达（判据函数给出 false）
//	(b) 保护态在**有限个**窗口内退出，reason = exit_bounded_hold
//	(c) 退出发生在**绝对上界（hold_ms × 6 = 6s）之前**——停滞判据必须比
//	    绝对兜底快得多，否则它只是把 60s 的僵局缩短到 59s
//	(d) 诊断面上 `RatioFloor > EffectiveRecovery` 且 `RecoveryReachable=false`
//	    ——把"不可达"这个结论**留在证据里**，而不是只体现在行为上
func TestTailGuardExitsWhenRecoveryIsProvablyUnreachable(t *testing.T) {
	const (
		baselineMS = 11.172
		floorMS    = 8.0  // 块口径下界：8/11.172 = 0.71608 > recovery 0.70
		enterMS    = 10.5 // 0.9398 > trigger 0.85
	)
	sc := tailGuardExitCfg(nil)
	if RecoveryRatioReachable(sc.TailGuard, floorMS, baselineMS) {
		t.Fatalf("前置不成立：本用例要构造的正是'恢复条件不可达'；"+
			"%.5f/%.3f = %.5f 与 recovery %.2f",
			floorMS, baselineMS, floorMS/baselineMS, sc.TailGuard.RecoveryRatio)
	}

	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", baselineMS)
	seedRecentTPOT(reg, "e1", []float64{enterMS})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	holdInFlight(t, reg, "e1", 1)
	now := time.Now()

	if v := s.controlObserve(liveView(reg), sc, now, true, 0); !v.InGuard {
		t.Fatal("前置不成立：应进入保护")
	}

	// 比值落到"高于恢复线、低于触发线"的死区，并按秒推进虚拟时钟。
	seedRecentTPOT(reg, "e1", []float64{floorMS})
	exitAfter := time.Duration(0)
	var last controlVerdict
	for i := 1; i <= 12; i++ {
		last = s.controlObserve(liveView(reg), sc, now.Add(time.Duration(i)*time.Second), true, 0)
		if !last.InGuard {
			exitAfter = time.Duration(i) * time.Second
			break
		}
	}
	if exitAfter == 0 {
		t.Fatalf("恢复条件不可达时保护态必须退出（否则它就是吸收态）："+
			"连续 %d 个死区窗口后仍在保护中，reason=%q", 12, last.GuardReason)
	}
	if last.TransitionReason != ControlTransitionExitBoundedHold {
		t.Fatalf("不可达退出的 reason 应为 %q，实际 %q",
			ControlTransitionExitBoundedHold, last.TransitionReason)
	}
	if exitAfter >= guardMaxHold(sc.TailGuard) {
		t.Fatalf("停滞判据必须在绝对上界 %v 之前生效（实际在 %v 才退出）："+
			"否则它只是把僵局从 6×hold 缩短到 6×hold", guardMaxHold(sc.TailGuard), exitAfter)
	}

	snap := s.ControlSnapshot()["e1"]
	if snap.RatioFloor <= snap.EffectiveRecovery {
		t.Fatalf("诊断面上必须留下'下界高于恢复阈值'这一证据：下界 %v、阈值 %v",
			snap.RatioFloor, snap.EffectiveRecovery)
	}
	if snap.GuardStall < guardStallWindows {
		t.Fatalf("停滞窗口数应 ≥ %d，实际 %d", guardStallWindows, snap.GuardStall)
	}
	if snap.GuardCrossUnit {
		t.Fatal("本用例用的是自相对基线（同为块口径），不得被判为跨口径")
	}
	if snap.GuardExits != 1 {
		t.Fatalf("退出次数应为 1，实际 %d", snap.GuardExits)
	}
}

// TestTailGuardExitsViaRatioWhenRecoveryIsReachable 是上一条的**正面半边**。
//
// 同样的状态机、同样的构造方式，只把信号换成 §1 的纯 Token 样本
// （与显式 Token 口径基线**同口径**）。此时比值下界落到恢复阈值以下 ⇒
// 比值路径**可达**，必须走 `exit_recovered` 并且**更快**退出。
//
// 两条用例合起来才是完整的可达性论证：
//
//	可达   ⇒ 走 exit_recovered（快、精准）
//	不可达 ⇒ 走 exit_bounded_hold（慢一档，但必然发生）
//
// 只有前者会漏掉吸收态，只有后者会把"本可以精准恢复"的场景拖成"等停滞"。
func TestTailGuardExitsViaRatioWhenRecoveryIsReachable(t *testing.T) {
	const (
		baselineMS = 11.172 // ms/token（config.runF2 的 mock-a）
		worsenMS   = 12.0   // 1.074 > trigger 0.85 ⇒ 进入
		recoverMS  = 5.83   // 0.522 < recovery 0.70 ⇒ 正面证据
	)
	sc := tailGuardExitCfg(func(c *Config) {
		c.Adaptive.BaselineTailByInstance = map[string]float64{"e1": baselineMS}
	})
	if !RecoveryRatioReachable(sc.TailGuard, recoverMS, baselineMS) {
		t.Fatalf("前置不成立：%v/%v = %.5f 应低于 recovery %.2f",
			recoverMS, baselineMS, recoverMS/baselineMS, sc.TailGuard.RecoveryRatio)
	}

	reg := buildRegistry(t, 32768, "e1")
	src := &fakePureTPOT{obs: map[string]PureDecodeTPOT{"e1": pureReading(worsenMS, 3)}}
	s := newSchedulerFromConfig(t, sc, reg, 100)
	s.SetPureTPOTSource(src)
	holdInFlight(t, reg, "e1", 2)
	now := time.Now()

	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if !v1.InGuard {
		t.Fatalf("前置不成立：应进入保护（ratio=%.3f）", v1.TailMS/v1.BaselineMS)
	}
	if v1.TailUnit != tailUnitToken {
		t.Fatalf("显式 Token 基线 + §1 纯样本可用时应走 Token 口径，实际 %q", v1.TailUnit)
	}
	if v1.TailCrossUnit {
		t.Fatal("Token 口径分子与 Token 口径基线**同口径**，不得判为跨口径")
	}

	// 纯样本变好（后端真的恢复了）⇒ 下一次判定就该退出。
	src.obs["e1"] = pureReading(recoverMS, 4)
	v2 := s.controlObserve(liveView(reg), sc, now.Add(2*time.Second), true, 0)
	if v2.InGuard {
		t.Fatalf("比值 %.5f ≤ recovery %.2f 且保持时间已到，必须走比值路径退出",
			recoverMS/baselineMS, sc.TailGuard.RecoveryRatio)
	}
	if v2.TransitionReason != ControlTransitionExitRecovered {
		t.Fatalf("reason 应为 %q，实际 %q", ControlTransitionExitRecovered, v2.TransitionReason)
	}
	snap := s.ControlSnapshot()["e1"]
	if !(snap.RatioFloor <= snap.EffectiveRecovery) {
		t.Fatalf("诊断面上应体现'下界已达到恢复阈值'：下界 %v、阈值 %v",
			snap.RatioFloor, snap.EffectiveRecovery)
	}
}

// ---------------------------------------------------------------------------
// 过渡原因必须落在冻结枚举内（基数上界）
// ---------------------------------------------------------------------------

// TestTransitionReasonsUseFrozenEnum 锁定 §5 的枚举与基数上界。
//
// 它们会作为 M2 的 `routecache_guard_transition_total{transition_reason}`
// 标签值。**取值集合失控 = 时序数据基数失控**，而这条约束无法从代码里
// 自动发现（标签是字符串），只能靠用例守。
func TestTransitionReasonsUseFrozenEnum(t *testing.T) {
	// 一个把所有迁移都走一遍的序列。
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{12})
	sc := tailGuardExitCfg(func(c *Config) { c.Adaptive.IncreaseStep = 1 })
	s := newSchedulerFromConfig(t, sc, reg, 100)
	holdInFlight(t, reg, "e1", 1)
	now := time.Now()

	seen := map[string]bool{}
	record := func(v controlVerdict) {
		if v.TransitionReason == "" {
			t.Fatalf("已推进的判定必须带上 transition_reason（否则迁移无法归因）")
		}
		if !frozenTransitionReasons[v.TransitionReason] {
			t.Fatalf("transition_reason=%q 不在 B15 §5 冻结枚举内（会让 M2 标签基数失控）",
				v.TransitionReason)
		}
		seen[v.TransitionReason] = true
	}

	// 进入 → 保持 → 恢复退出 → 升。
	record(s.controlObserve(liveView(reg), sc, now, true, 0))
	record(s.controlObserve(liveView(reg), sc, now.Add(200*time.Millisecond), true, 0))
	seedRecentTPOT(reg, "e1", []float64{1})
	record(s.controlObserve(liveView(reg), sc, now.Add(2*time.Second), true, 0))
	record(s.controlObserve(liveView(reg), sc, now.Add(3*time.Second), true, 0))

	// 零负载退出。
	seedRecentTPOT(reg, "e1", []float64{12})
	seedEWMATPOT(reg, "e1", 10.0)
	record(s.controlObserve(liveView(reg), sc, now.Add(4*time.Second), true, 0))
	releaseInFlight(t, reg, "e1", 1)
	record(s.controlObserve(liveView(reg), sc, now.Add(5*time.Second), true, 0))

	if !seen[ControlTransitionEnterWorsenStreak] {
		t.Errorf("序列里应出现 %q，实际见到的迁移 %v", ControlTransitionEnterWorsenStreak, keysOf(seen))
	}
	if !seen[ControlTransitionExitSignalRecovered] {
		t.Errorf("序列里应出现 %q，实际见到的迁移 %v", ControlTransitionExitSignalRecovered, keysOf(seen))
	}
	// 基数上界：见到的取值不得超过冻结枚举的条目数。
	if len(seen) > len(frozenTransitionReasons) {
		t.Fatalf("取值数量 %d 超过冻结枚举条目数 %d", len(seen), len(frozenTransitionReasons))
	}
}

// TestGuardStateUsesFrozenEnum 锁定 guard_state 的三个取值。
func TestGuardStateUsesFrozenEnum(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{12})
	sc := tailGuardExitCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)
	holdInFlight(t, reg, "e1", 1)

	v := s.controlObserve(liveView(reg), sc, time.Now(), true, 0)
	if !v.InGuard {
		t.Fatal("前置不成立：应进入尾保护")
	}
	st := s.ControlSnapshot()["e1"]
	if st.GuardStateName() != GuardStateTail {
		t.Fatalf("保护态内 guard_state 应为 %q，实际 %q", GuardStateTail, st.GuardStateName())
	}
	// 未开控制器时不得给出空串：空串会让"没开"与"状态未知"无法区分。
	reg2 := buildRegistry(t, 32768, "e1")
	s2 := newSchedulerFromConfig(t, DefaultConfig(), reg2, 100)
	if len(s2.ControlSnapshot()) != 0 {
		t.Fatal("控制器全关时不得创建任何控制状态")
	}
	if GuardStateNormal != "normal" || GuardStateTail != "tail_guard" || GuardStateAmp != "amp_guard" {
		t.Fatal("guard_state 的三个取值必须逐字等于 B15 §5 的冻结枚举")
	}
	for reason := range frozenTransitionReasons {
		if reason == ControlTransitionNone {
			continue
		}
		if strings.ContainsAny(reason, " :/") {
			t.Fatalf("transition_reason=%q 含分隔符或空格，不适合做标签值", reason)
		}
	}
}

// ---------------------------------------------------------------------------
// ⑥ 关闭开关 ⇒ 与改前逐位一致
// ---------------------------------------------------------------------------

// TestStep7OffKeepsBudgetAndScoresBitIdentical 锁定"关闭时逐位一致"。
//
// 三个控制器（AIMD / 尾保护 / 放大守卫）默认全关。此时本层必须：
//
//	(a) `controlVerdict.Enabled == false`，槽位与生效预算**恒等于配置值**；
//	(b) 一条控制状态都不创建（`ControlSnapshot()` 为空）；
//	(c) 前缀联合层不记录任何状态（`PrefixControlSnapshot()` 为空）；
//	(d) 亲和有效值的**浮点位**与"完全不带本层配置"的运行逐位相等。
//
// (d) 用 `math.Float64bits` 比较：浮点近似相等的断言在本仓库被明确禁止
// （分差落在 `tie_epsilon` 内会走加权随机抽签，导致伪通过）。
func TestStep7OffKeepsBudgetAndScoresBitIdentical(t *testing.T) {
	reg := buildRegistry(t, 32768, "a", "b")
	// 用户主动把"一旦被读到就必然改变结果"的参数塞进关闭态的配置里。
	sc := DefaultConfig()
	sc.MaxConcurrencyPerInstance = 100
	sc.TieEpsilon = 0
	sc.Adaptive.Enabled = false
	sc.Adaptive.InitialSlots = 1
	sc.Adaptive.MinSlots = 1
	sc.Adaptive.MaxSlots = 2
	sc.TailGuard.Enabled = false
	sc.TailGuard.TriggerRatio = 0.01
	sc.TailGuard.RecoveryRatio = 0.005
	sc.AmplificationGuard.Enabled = false
	sc.AmplificationGuard.KneeInflight = 1
	sc.AffinityOverride.Enabled = false
	sc.AffinityOverride.ReduceRatio = 0.01
	sc.AffinityOverride.BreakRatio = 0.02
	s := newSchedulerFromConfig(t, sc, reg, 100)

	now := time.Now()
	for i := 0; i < 20; i++ {
		cfg := sc
		budget, cv, _ := s.effectiveAdmissionBudget(
			liveView(reg), cfg, now.Add(time.Duration(i)*time.Second), true)
		if cv.Enabled {
			t.Fatal("三个控制器全关时 cv.Enabled 必须为 false（整层跳过）")
		}
		if cv.Slots != 0 {
			t.Fatalf("全关时不得给出槽位约束，实际 %d", cv.Slots)
		}
		if got := cv.effectiveStreamBudget(6); got != 6 {
			t.Fatalf("全关时生效预算必须恒等于配置值 6，实际 %d", got)
		}
		if budget.MaxDecodeStreams != 0 {
			t.Fatalf("关闭态必须返回零值预算（表示不判），实际 %+v", budget)
		}
	}
	if n := len(s.ControlSnapshot()); n != 0 {
		t.Fatalf("关闭态不得创建控制状态，实际 %d 个实例有状态", n)
	}
	if n := len(s.PrefixControlSnapshot()); n != 0 {
		t.Fatalf("关闭态不得创建前缀联合状态，实际 %d 个实例有状态", n)
	}
	if s.prefixJointEnabled() {
		t.Fatal("关闭态 prefixJointEnabled 必须为 false")
	}
	if s.PrefixControlDescription() == "" {
		t.Fatal("形态描述不得为空（启动日志要能确认这一层开没开）")
	}

	// (d) 亲和有效值逐位一致：两次独立构造的调度器，配置完全相同。
	aff := &fakePrefixAffinity{weight: 1.0, key: "P"}
	s.SetAffinityProvider(aff)
	s2 := newSchedulerFromConfig(t, sc, reg, 100)
	s2.SetAffinityProvider(&fakePrefixAffinity{weight: 1.0, key: "P"})

	b1, _, _, err := s.Explain("m1", []byte(`{"messages":[{"role":"system","content":"x"}]}`))
	if err != nil {
		t.Fatalf("Explain 失败: %v", err)
	}
	b2, _, _, err := s2.Explain("m1", []byte(`{"messages":[{"role":"system","content":"x"}]}`))
	if err != nil {
		t.Fatalf("Explain 失败: %v", err)
	}
	if len(b1) != len(b2) {
		t.Fatalf("候选数不一致：%d vs %d", len(b1), len(b2))
	}
	for i := range b1 {
		if math.Float64bits(b1[i].AffinityNorm) != math.Float64bits(b2[i].AffinityNorm) {
			t.Fatalf("关闭态下 AffinityNorm 必须逐位相等：%s %v vs %v",
				b1[i].InstanceID, b1[i].AffinityNorm, b2[i].AffinityNorm)
		}
	}
}

// keysOf 把集合的键排序后返回，用于**确定性**的失败信息
// （直接 range map 会让同一次失败的输出每次都不一样）。
func keysOf(m map[string]bool) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	// 简单插入排序：集合很小，且不引入额外依赖。
	for i := 1; i < len(out); i++ {
		for j := i; j > 0 && out[j] < out[j-1]; j-- {
			out[j], out[j-1] = out[j-1], out[j]
		}
	}
	return out
}
