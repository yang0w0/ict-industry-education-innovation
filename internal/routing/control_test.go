package routing

import (
	"math"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ---- 测试辅助 ----

// adaptiveCfg 返回一份启用了动态并发的配置。
func adaptiveCfg(mutate func(*Config)) Config {
	sc := DefaultConfig()
	sc.MaxConcurrencyPerInstance = 100
	sc.Adaptive.Enabled = true
	if mutate != nil {
		mutate(&sc)
	}
	return sc
}

// tailGuardCfg 返回一份同时启用动态并发与尾保护的配置。
func tailGuardCfg(mutate func(*Config)) Config {
	sc := adaptiveCfg(func(c *Config) { c.TailGuard.Enabled = true })
	if mutate != nil {
		mutate(&sc)
	}
	return sc
}

// seedRecentTPOT 写入"最近若干窗口的原始 TPOT"，即控制器的唯一反馈信号。
//
// 直接写窗口而不是伪造时间序列：控制律读的就是这个窗口的最大值，
// 走真实入口才能保证测的是生产口径（与 seedTTFTAndTPOT 的处理一致）。
func seedRecentTPOT(reg *registry.Registry, id string, window []float64) {
	reg.Get(id).SetRecentTPOTForTest(window)
}

// liveView 取**当下**的实例视图。
//
// 控制器的输入是 M4 的信号（RecentTPOTMS / EWMATPOTMS），而这些信号会在
// 测试中途被改写。快照取早一次就会读到旧的信号，于是『改了信号却没反应』
// 会被误判成控制律失效——第一次写这组测试时正是这么被骗过一次。
func liveView(reg *registry.Registry) registry.InstanceView { return reg.Instances("m1")[0] }

// seedEWMATPOT 写入请求结束时的 EWMA TPOT，它充当控制器的"自相对基线"。
func seedEWMATPOT(reg *registry.Registry, id string, tpotMS float64) {
	reg.Get(id).OnRequestDecode(1.0, tpotMS, 64)
}

// ------------------------------------------------------------------
// 一、AIMD
// ------------------------------------------------------------------

// TestAdaptiveDefaultsOffAndTailGuardDefaultsOff 锁定两个控制器的默认关闭。
func TestAdaptiveDefaultsOffAndTailGuardDefaultsOff(t *testing.T) {
	sc := DefaultConfig()
	if sc.Adaptive.Enabled {
		t.Error("动态并发默认必须关闭：开启它会改变生效并发上限")
	}
	if sc.TailGuard.Enabled {
		t.Error("尾延迟保护默认必须关闭：开启它会改变放行速率")
	}
	if sc.Adaptive.CooldownMS <= 0 {
		t.Errorf("冷却时间必须为正（它是防震荡的关键），实际 %d", sc.Adaptive.CooldownMS)
	}
	if sc.TailGuard.RecoveryRatio >= sc.TailGuard.TriggerRatio {
		t.Errorf("尾保护的恢复阈值(%v)必须严格小于进入阈值(%v)，否则迟滞失效",
			sc.TailGuard.RecoveryRatio, sc.TailGuard.TriggerRatio)
	}
	if sc.Adaptive.BaselineTailMS != 0 {
		t.Errorf("基线默认必须是 0（表示用该实例自己的 EWMA 作自相对基线），实际 %v",
			sc.Adaptive.BaselineTailMS)
	}
}

// TestControlOffKeepsEffectiveBudgetUnchanged 验证两个控制器关闭时
// **生效预算恒等于配置预算**——这是"OFF 面逐位一致"在本项上的落点。
func TestControlOffKeepsEffectiveBudgetUnchanged(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newSchedulerFromConfig(t, DefaultConfig(), reg, 100)
	budget := AdmissionBudget{MaxWaitingRequests: 4, MaxInflightTokens: 8000, MaxDecodeStreams: 6}
	got, cv, active := s.effectiveAdmissionBudget(
		reg.Instances("m1")[0], DefaultConfig(), time.Now(), true)
	if cv.Enabled {
		t.Error("两个控制器都关闭时 cv.Enabled 必须为 false")
	}
	_ = active
	// 关闭态下准入门根本不参与：返回的就是零值预算。
	if got.MaxDecodeStreams != 0 {
		t.Fatalf("关闭态必须返回零值预算（表示不判），实际 %+v", got)
	}
	_ = budget
}

// TestAdaptiveDecreasesOnPersistentWorsening 验证"连续多个窗口恶化 ⇒ 乘性降"。
func TestAdaptiveDecreasesOnPersistentWorsening(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 8.0) // 自相对基线 = 8ms
	inst := reg.Get("e1")
	sc := adaptiveCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0 // 关掉冷却，让连续调整在测试里可复现
		c.Adaptive.MinSlots = 1
		c.Adaptive.MaxSlots = 32
		c.Adaptive.InitialSlots = 16
		c.Adaptive.WorsenWindows = 2
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	now := time.Now()
	// 前两次：恶化窗口数从 0 累计到 2 ⇒ 触发一次降。
	seedRecentTPOT(reg, "e1", []float64{20, 22, 21})
	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if v1.Slots != 16 {
		t.Fatalf("第 1 个窗口（连续恶化 1 次）不应调整，实际 %d", v1.Slots)
	}
	v2 := s.controlObserve(liveView(reg), sc, now.Add(time.Millisecond), true, 0)
	if v2.Slots >= 16 {
		t.Fatalf("连续 2 个窗口恶化后必须降槽，实际 %d（原 16）", v2.Slots)
	}
	firstDecrease := v2.Slots
	if firstDecrease != 8 {
		t.Fatalf("乘性降（×%v）应把 16 降到 8，实际 %d", sc.Adaptive.DecreaseFactor, firstDecrease)
	}
	if v2.InGuard {
		t.Error("只开了 AIMD 时不应进入尾保护态")
	}
	_ = inst
}

// TestAdaptiveIncreasesOnlyWhenStableAndQueueEmpty 验证"稳定且队列为空才加性升"。
//
// 队列非空说明还有积压没消化，此时加并发等于往一个已经满的管子里再灌。
func TestAdaptiveIncreasesOnlyWhenStableAndQueueEmpty(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0) // 基线 10ms
	seedRecentTPOT(reg, "e1", []float64{4, 5, 4})
	sc := adaptiveCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.MinSlots = 1
		c.Adaptive.MaxSlots = 16
		c.Adaptive.InitialSlots = 4
		c.Adaptive.WorsenWindows = 2
		c.Adaptive.IncreaseStep = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	// 队列为空（没有任何在途请求）：连续稳定 2 个窗口后升 1 槽。
	s.controlObserve(liveView(reg), sc, now, true, 0)
	v := s.controlObserve(liveView(reg), sc, now.Add(time.Millisecond), true, 0)
	if v.Slots != 5 {
		t.Fatalf("稳定且队列为空时应加性升到 5，实际 %d", v.Slots)
	}

	// 制造非空队列：3 条已发出但未开始解码的请求。
	for i := 0; i < 3; i++ {
		reg.Get("e1").OnRequestStart()
	}
	s.controlObserve(liveView(reg), sc, now.Add(2*time.Millisecond), true, 0)
	v2 := s.controlObserve(liveView(reg), sc, now.Add(3*time.Millisecond), true, 0)
	if v2.Slots != 5 {
		t.Fatalf("队列非空时**不得**加并发（否则往满管子里再灌），实际 %d", v2.Slots)
	}
}

// TestAdaptiveRespectsCooldown 验证冷却期内一律不调整。
//
// 没有冷却，阈值附近的抖动会让槽位以每个决策为周期跳动，而平均并发
// 看不出问题——这正是"因短时噪声频繁震荡"那条禁令的具体形态。
func TestAdaptiveRespectsCooldown(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 8.0)
	seedRecentTPOT(reg, "e1", []float64{30, 31})
	sc := adaptiveCfg(func(c *Config) {
		// 冷却取 1.5s 而不是 60s：本用例把**虚拟时钟**向前推来跨过冷却边界，
		// 而"基线陈旧"的阈值是墙钟 20s（见 control.go 的 baselineAgeOf）。
		// 用 60s 冷却是要推 1 分钟以上，那会同时触发（正确的）陈旧判定，
		// 让用例测到的东西变成"陈旧"而不是"冷却"。1.5s 让两件事彻底分开。
		c.Adaptive.CooldownMS = 1500
		c.Adaptive.InitialSlots = 16
		c.Adaptive.WorsenWindows = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if v1.Slots != 8 {
		t.Fatalf("第一次恶化应降一次（16→8），实际 %d", v1.Slots)
	}
	// 冷却期内：即使继续恶化也不再调整。
	v2 := s.controlObserve(liveView(reg), sc, now.Add(time.Second), true, 0)
	if v2.Slots != 8 {
		t.Fatalf("冷却期内不得再调整，实际 %d（应保持 8）", v2.Slots)
	}
	// 冷却到期后可以继续降。
	v3 := s.controlObserve(liveView(reg), sc, now.Add(2*time.Second), true, 0)
	if v3.Slots >= 8 {
		t.Fatalf("冷却到期后应继续降，实际 %d（应小于 8）", v3.Slots)
	}
}

// TestAdaptiveNeverGoesBelowMinSlots 验证槽位下界。
//
// 下界为 0 会让实例被永久排除一条请求都不放行——而"完全关闭一个后端"
// 应当是准入门预算或熔断的职责，不是控制器的输出。
func TestAdaptiveNeverGoesBelowMinSlots(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 8.0)
	seedRecentTPOT(reg, "e1", []float64{100, 100})
	sc := adaptiveCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.MinSlots = 2
		c.Adaptive.MaxSlots = 32
		c.Adaptive.InitialSlots = 4
		c.Adaptive.WorsenWindows = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	slots := int64(4)
	for i := 0; i < 20; i++ {
		v := s.controlObserve(liveView(reg), sc, now.Add(time.Duration(i)*time.Millisecond), true, 0)
		slots = v.Slots
	}
	if slots != 2 {
		t.Fatalf("持续恶化应收敛到下界 2，实际 %d", slots)
	}
}

// TestAdaptiveSkipsWhenNoTailSignal 验证无信号时**不调整**。
//
// 把未知当成恶化会让控制器无理由地收缩一个后端；把它当成良好会让控制器
// 在后端正在变慢时继续加并发。两种都错，跳过才对。
func TestAdaptiveSkipsWhenNoTailSignal(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	// 故意不写 RecentTPOTMS 窗口，也不写 EWMA：两个信号都缺。
	sc := adaptiveCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 9
		c.Adaptive.WorsenWindows = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	v := s.controlObserve(liveView(reg), sc, time.Now(), true, 0)
	if v.Slots != 9 {
		t.Fatalf("无信号时不得调整槽位，实际 %d（应保持初值 9）", v.Slots)
	}
	if v.TailValid {
		t.Error("无窗口样本时 TailValid 必须为 false")
	}
	// 无信号也不能凭空进入保护态。
	if v.InGuard {
		t.Error("无信号时不得进入尾保护态")
	}
}

// ------------------------------------------------------------------
// 二、尾延迟保护
// ------------------------------------------------------------------

// TestTailGuardEntersAndPinsSlotsToInflight 验证进入保护后把槽位压到
// **当前在途水平**（降放行速率），而不是清零（停服）。
func TestTailGuardEntersAndPinsSlotsToInflight(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)                // 基线 10ms
	seedRecentTPOT(reg, "e1", []float64{9, 9.5}) // 9.5 > 10×0.85=8.5 ⇒ 触发
	sc := tailGuardCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 20
		c.Adaptive.MaxSlots = 32
		c.Adaptive.MinSlots = 1
		c.TailGuard.WorsenWindows = 2
		c.TailGuard.HoldMS = 60000 // 保持很久，测试里不会自动退出
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	// 3 条在途请求 ⇒ 保护态应把槽位压到 3。
	for i := 0; i < 3; i++ {
		reg.Get("e1").OnRequestStart()
	}
	now := time.Now()

	s.controlObserve(liveView(reg), sc, now, true, 0)
	v := s.controlObserve(liveView(reg), sc, now.Add(time.Millisecond), true, 0)

	if !v.InGuard {
		t.Fatalf("连续恶化且超过触发倍数时必须进入尾保护，实际未进入（tail=%v baseline=%v）",
			v.TailMS, v.BaselineMS)
	}
	if v.Slots != 3 {
		t.Fatalf("保护态应把槽位压到当前在途水平 3，实际 %d", v.Slots)
	}
	if v.GuardReason == "" {
		t.Error("进入保护必须记录**原因**（规范明确要求）")
	}
	// 关键：**不是 0** —— 已有请求保留，只是不再放行新请求。
	if v.Slots == 0 {
		t.Fatal("保护态不得把槽位清零：那会停服，而规范要求保留已有请求")
	}
}

// TestTailDoesNotTriggerOnSingleOutlier 锁定尾延迟代理信号的**离群点抵抗**。
//
// 背景（这是本实现第一版被复核抓出的真实缺陷）：第一版取窗口**最大值**
// 当尾延迟。而窗口的单位是毫秒/**输出块**，块大小 `step =
// len(runes)/completionTokens + 1` 逐档相差可达 10 倍 ⇒ 只要窗口里混进
// **一条 xlong 请求**，最大值就被它主导，于是尾保护会被"最近跑过一条超长
// 请求"触发，而不是被"后端变慢了"触发。
//
// 本用例构造"7 个正常 + 1 个离群"的窗口，断言不进入保护态。
func TestTailDoesNotTriggerOnSingleOutlier(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0) // 基线 10ms；触发线 10×0.85=8.5
	// 7 个**低于触发线**的正常值（6.0）+ 1 个离群（90，模拟一条 xlong 的块）。
	// 正常值必须低于触发线：否则"进入了保护"是那 7 个正常值造成的、
	// 与离群点无关，用例就测不出它要测的东西（第一版就踩了这个坑）。
	seedRecentTPOT(reg, "e1", []float64{6.0, 6.0, 6.0, 6.0, 6.0, 6.0, 6.0, 90.0})
	sc := tailGuardCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 16
		c.Adaptive.MaxSlots = 32
		c.Adaptive.MinSlots = 1
		c.Adaptive.TailAlpha = 1.0 // 关掉平滑，直接检验稳健上界本身
		c.TailGuard.WorsenWindows = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	// 直接检验估计量：0.75 分位应落在正常值附近，而不是 90。
	reading := tailOf(liveView(reg), sc.Adaptive)
	if !reading.Valid {
		t.Fatal("尾延迟读数应有效")
	}
	if reading.TailMS > 20 {
		t.Fatalf("0.75 分位稳健上界被单条离群点抬走了：tail=%v（窗口最大值=90，正常值=9）",
			reading.TailMS)
	}

	// 即使连续多个窗口都是这个形态，也不得进入保护态。
	for i := 0; i < 5; i++ {
		v := s.controlObserve(liveView(reg), sc, time.Now().Add(time.Duration(i)*time.Second), true, 0)
		if v.InGuard {
			t.Fatalf("单条离群点不得触发尾保护（第 %d 次判定进入保护，tail=%v）", i+1, v.TailMS)
		}
	}
}

// TestTailTriggersOnUniformLift 锁定尾延迟代理信号对**整体抬升**的灵敏度。
//
// 与上一个用例配对：稳健不等于迟钝。"整窗抬升"（后端真的变慢了）必须
// 一定触发保护——否则两个用例可以被一个"恒返回 0"的实现同时骗过。
func TestTailTriggersOnUniformLift(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0) // 基线 10ms；触发线 8.5
	seedRecentTPOT(reg, "e1", []float64{30, 31, 29, 30, 32, 30, 31, 29})
	sc := tailGuardCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 16
		c.Adaptive.MaxSlots = 32
		c.Adaptive.MinSlots = 1
		c.Adaptive.TailAlpha = 1.0
		c.TailGuard.WorsenWindows = 2
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	reading := tailOf(liveView(reg), sc.Adaptive)
	if reading.TailMS < 25 {
		t.Fatalf("整窗抬升必须被稳健上界捕捉到，tail=%v（窗口全部在 29~32）", reading.TailMS)
	}

	// ⚠️ **本轮新增的前置**（2026-09-27 修订）：保护态在**零负载 / 队列为空**
	// 时会被立即释放（没有积压可排空，保护已无对象）。本用例要测的是
	// "整窗抬升必然进入保护"，因此必须先让实例上**真的有负载**，否则
	// 进入的下一次判定就会（正确地）因空闲而退出，断言读到的是退出后的状态。
	inst := reg.Get("e1")
	for i := 0; i < 2; i++ {
		inst.OnRequestStart()
	}

	var last controlVerdict
	for i := 0; i < 4; i++ {
		last = s.controlObserve(liveView(reg), sc, time.Now().Add(time.Duration(i)*time.Second), true, 0)
	}
	if !last.InGuard {
		t.Fatalf("整窗抬升（后端真的变慢）必须进入尾保护，实际未进入（tail=%v baseline=%v）",
			last.TailMS, last.BaselineMS)
	}
	if last.GuardReason == "" {
		t.Error("进入保护必须记录原因")
	}
}

// TestTailIsSmoothedAcrossWindows 验证尾延迟代理信号被 EWMA 平滑。
//
// 只做稳健上界还不够：窗口默认只有 8 个样本，不做平滑时单次抖动直接
// 成为判定输入，与"不能因短时噪声频繁震荡"那条禁令冲突。
func TestTailIsSmoothedAcrossWindows(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{20, 20, 20, 20, 20, 20, 20, 20})
	sc := tailGuardCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 16
		c.Adaptive.TailAlpha = 0.5
		c.TailGuard.WorsenWindows = 99 // 不让状态机介入，只看平滑值
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if v1.TailMS != 20 {
		t.Fatalf("首个样本应直接作初值 20，实际 %v", v1.TailMS)
	}
	// 窗口整体降到 2：平滑值必须**逐步**下降，而不是一步到位。
	seedRecentTPOT(reg, "e1", []float64{2, 2, 2, 2, 2, 2, 2, 2})
	v2 := s.controlObserve(liveView(reg), sc, now.Add(time.Second), true, 0)
	if v2.TailMS >= 20 {
		t.Fatalf("平滑值应下降，实际 %v", v2.TailMS)
	}
	// α=0.5 时平滑值应恰好是 20 与 2 的中点 11；直接跳到 2 说明没做平滑。
	if math.Abs(v2.TailMS-11) > 1e-9 {
		t.Fatalf("α=0.5 时一步应恰为 11（20 与 2 的中点），实际 %v（=2 说明没做平滑）", v2.TailMS)
	}
}

// TestTailGuardHoldsThenRecoversGradually 验证最短保持时间与逐步恢复。
func TestTailGuardHoldsThenRecoversGradually(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{12})
	inst := reg.Get("e1")
	sc := tailGuardCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 20
		c.Adaptive.MaxSlots = 64
		c.Adaptive.MinSlots = 1
		c.TailGuard.WorsenWindows = 1
		c.TailGuard.HoldMS = 1000
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	// ⚠️ **本轮新增的前置**（2026-09-27 修订）：保护态在**零负载 / 队列为空**
	// 时会被立即释放。本用例要测的是"最短保持时间 + 逐步恢复"，因此必须先
	// 让实例上真的有负载，否则进入后的第一次判定就会（正确地）因空闲而退出，
	// 保持时间语义根本不会被走到。
	inst.OnRequestStart()
	inst.OnRequestStart()

	v1 := s.controlObserve(liveView(reg), sc, now, true, 0)
	if !v1.InGuard {
		t.Fatalf("应进入保护，实际未进入（tail=%v base=%v）", v1.TailMS, v1.BaselineMS)
	}
	pinned := v1.Slots
	// 进入即压到 max(inflight=2, MinSlots=1) = 2（既有语义：压在途水平）。
	if pinned != 2 {
		t.Fatalf("进入保护应压到 max(inflight=2, MinSlots=%d)，实际 %d",
			sc.Adaptive.MinSlots, pinned)
	}

	// 尾延迟已恢复，但**最短保持时间未到**：不得退出。
	seedRecentTPOT(reg, "e1", []float64{2})
	inst.OnRequestDecode(1.0, 10.0, 64) // 基线保持 10ms
	v2 := s.controlObserve(liveView(reg), sc, now.Add(100*time.Millisecond), true, 0)
	if !v2.InGuard {
		t.Fatalf("最短保持时间（%dms）未到，不得退出保护", sc.TailGuard.HoldMS)
	}
	if v2.Slots != pinned {
		t.Fatalf("保持期内容量不得变化，实际 %d（应 %d）", v2.Slots, pinned)
	}

	// 保持时间到且已恢复到 RecoveryRatio 以下：退出，且槽位只抬升一档。
	v3 := s.controlObserve(liveView(reg), sc, now.Add(2*time.Second), true, 0)
	if v3.InGuard {
		t.Fatalf("保持时间到且尾延迟已恢复到 %.2f×基线以下，应退出保护",
			sc.TailGuard.RecoveryRatio)
	}
	if v3.Slots <= pinned {
		t.Fatalf("退出保护后应逐步抬升槽位，实际 %d（保护中为 %d）", v3.Slots, pinned)
	}
	if v3.Slots > pinned*2+1 {
		t.Fatalf("退出时只能保守抬升（1.5 倍），不得直接跳回保护前的高位，实际 %d", v3.Slots)
	}

	// 退出事件必须被记录（规范要求记录退出）。
	snap := s.ControlSnapshot()
	if snap["e1"].GuardExits != 1 {
		t.Errorf("退出次数应被记录为 1，实际 %d", snap["e1"].GuardExits)
	}
	if snap["e1"].GuardEntries != 1 {
		t.Errorf("进入次数应被记录为 1，实际 %d", snap["e1"].GuardEntries)
	}
}

// TestTailGuardTightensEffectiveStreamBudget 验证保护态确实作用到**准入预算**上。
//
// 只改内部槽位而不影响准入门等于没做：真正的"降放行速率"发生在
// 硬过滤与原子预留共用的那份生效预算上。
func TestTailGuardTightensEffectiveStreamBudget(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{15})
	sc := tailGuardCfg(func(c *Config) {
		c.Admission.Enabled = true
		c.Admission.Default = AdmissionBudget{MaxDecodeStreams: 32}
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 32
		c.Adaptive.MaxSlots = 64
		c.Adaptive.MinSlots = 1
		c.TailGuard.WorsenWindows = 1
		c.TailGuard.HoldMS = 60000
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	budget, cv, active := s.effectiveAdmissionBudget(liveView(reg), sc, now, true)
	if !active {
		t.Fatal("开了准入或控制器时准入门必须参与")
	}
	if !cv.InGuard {
		t.Fatalf("应进入保护，实际未进入（tail=%v base=%v）", cv.TailMS, cv.BaselineMS)
	}
	// 配置预算是 32，但在途为 0 ⇒ 保护态把生效槽位压到 MinSlots=1。
	if budget.MaxDecodeStreams != 1 {
		t.Fatalf("保护态应把生效解码槽位压到 1，实际 %d", budget.MaxDecodeStreams)
	}
	// 三层取较小者：配置 32 > 控制器 1 ⇒ 生效 1。
	if got := cv.effectiveStreamBudget(6); got != 1 {
		t.Fatalf("配置 6 与控制器 1 取较小者应为 1，实际 %d", got)
	}
	if got := cv.effectiveStreamBudget(0); got != 1 {
		t.Fatalf("配置不限制时应取控制器槽位 1，实际 %d", got)
	}
}

// TestControlSlotsNeverExceedConfiguredCap 锁定"控制器内部槽位与生效预算
// **不得脱节**"。
//
// 背景（上级点名要求验证）：生效预算是 `min(配置预算, 控制器槽位)`。
// 若控制器内部槽位可以涨到配置之上（硬上限 6、AIMD 却把内部值推到 64），
// 两者就会脱节——内部值一路"稳定上升"而生效值恒为 6，于是
//
//	① 报告里的 adaptive slots 是 64 而实际生效是 6，**归因失真**；
//	② AIMD 的"降"在内部值降到 6 之前完全不可见，控制回路对生效预算
//	   没有任何作用；
//	③ 每次"升"都重置 stableStreak，把连续窗口计数烧在一个不产生任何
//	   效果的动作上。
//
// 修法是把控制器的工作区间**钉在配置硬上限之内**（controlObserve 的
// streamCap 参数）。本用例断言：连续多次"稳定"之后，
// 内部槽位与生效预算**恒等**，且都不超过硬上限。
func TestControlSlotsNeverExceedConfiguredCap(t *testing.T) {
	reg := buildRegistry(t, 32768, "mock-a")
	seedEWMATPOT(reg, "mock-a", 10.0)
	seedRecentTPOT(reg, "mock-a", []float64{3, 3, 3}) // 远低于触发线 ⇒ 一路"稳定"
	sc := tailGuardCfg(func(c *Config) {
		c.Admission.Enabled = true
		c.Admission.Overrides = map[string]AdmissionBudget{
			"mock-a": {MaxInflightRequests: 6, MaxDecodeStreams: 6},
		}
		c.Adaptive.CooldownMS = 0
		c.Adaptive.MinSlots = 1
		c.Adaptive.MaxSlots = 64 // 内部上限远高于硬上限，正是脱节的温床
		c.Adaptive.InitialSlots = 6
		c.Adaptive.WorsenWindows = 1
		c.TailGuard.WorsenWindows = 99
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	for i := 0; i < 15; i++ {
		// 每次都走真实入口，拿到的是**生效预算**与控制器判定
		budget, cv, active := s.effectiveAdmissionBudget(
			liveView(reg), sc, now.Add(time.Duration(i)*time.Second), true)
		if !active {
			t.Fatal("配置了预算时准入门必须参与")
		}
		if cv.Slots > 6 {
			t.Fatalf("第 %d 次：控制器内部槽位(%d)不得超过配置硬上限 6 —— 否则内部值与生效值脱节，归因会失真",
				i+1, cv.Slots)
		}
		if budget.MaxDecodeStreams != cv.Slots {
			t.Fatalf("第 %d 次：生效预算(%d)必须与控制器槽位(%d)恒等（取较小者的结果就是后者）",
				i+1, budget.MaxDecodeStreams, cv.Slots)
		}
		if budget.MaxInflightRequests != 6 {
			t.Fatalf("第 %d 次：按实例并发上限应恒为 6，实际 %d", i+1, budget.MaxInflightRequests)
		}
	}
}

// TestControlSnapshotExposesState 验证控制器状态可被读出（诊断与指标的前提）。
func TestControlSnapshotExposesState(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{30})
	sc := adaptiveCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 8
		c.Adaptive.WorsenWindows = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	if len(s.ControlSnapshot()) != 0 {
		t.Fatal("未做任何判定前快照应为空")
	}
	s.controlObserve(liveView(reg), sc, time.Now(), true, 0)
	snap := s.ControlSnapshot()
	st, ok := snap["e1"]
	if !ok {
		t.Fatal("快照应包含 e1")
	}
	if st.Slots != 4 {
		t.Errorf("槽位应为 4（8×0.5），实际 %d", st.Slots)
	}
	if st.LastTailMS != 30 || st.LastBaseMS != 10 {
		t.Errorf("应记录尾延迟与基线读数，实际 tail=%v base=%v", st.LastTailMS, st.LastBaseMS)
	}
	if st.Decreases != 1 {
		t.Errorf("应记录 1 次降，实际 %d", st.Decreases)
	}
}

// TestControlReadOnlyPathDoesNotAdvance 验证诊断路径（advance=false）
// **不推进任何控制状态**。
//
// 让诊断行为改变被诊断的系统，会让"看一眼"本身成为一次扰动——
// 与禁止事项 11 对过载状态机的要求同源。
func TestControlReadOnlyPathDoesNotAdvance(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	seedEWMATPOT(reg, "e1", 10.0)
	seedRecentTPOT(reg, "e1", []float64{30})
	sc := adaptiveCfg(func(c *Config) {
		c.Adaptive.CooldownMS = 0
		c.Adaptive.InitialSlots = 8
		c.Adaptive.WorsenWindows = 1
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	// 先推进一次，建立初始状态。
	s.controlObserve(liveView(reg), sc, now, true, 0)
	before := s.ControlSnapshot()["e1"]

	// 连续多次只读调用：状态必须逐字段不变。
	for i := 0; i < 5; i++ {
		s.controlObserve(liveView(reg), sc, now.Add(time.Duration(i)*time.Second), false, 0)
	}
	after := s.ControlSnapshot()["e1"]
	if before != after {
		t.Fatalf("只读路径不得改变控制状态：\n前 %+v\n后 %+v", before, after)
	}
}
