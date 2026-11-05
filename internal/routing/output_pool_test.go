package routing

import (
	"math"
	"testing"

	"maas-smart-gateway/internal/registry"
)

// ---- 测试辅助 ----

// poolCfg 返回一份启用了分池的配置，mutate 可继续调整。
func poolCfg(mutate func(*OutputPoolConfig)) OutputPoolConfig {
	pc := DefaultOutputPoolConfig()
	pc.Enabled = true
	if mutate != nil {
		mutate(&pc)
	}
	return pc
}

// seedTTFTAndTPOT 直接写入 TTFT 与 TPOT 的 EWMA 样本（alpha=1 表示不做平滑），
// 让"短档看 TTFT、长档看 TPOT"这件事在测试里可被精确构造。
func seedTTFTAndTPOT(reg *registry.Registry, id string, ttftMS, tpotMS float64) {
	inst := reg.Get(id)
	inst.OnRequestEnd(1.0, ttftMS, false)
	inst.OnRequestDecode(1.0, tpotMS, 64)
}

// ------------------------------------------------------------------
// 一、档位口径
// ------------------------------------------------------------------

// TestOutputPoolDefaultsDisabled 锁定默认值：分池默认关闭。
//
// 这是"关闭时路由行为与改动前逐位一致"这条承诺的配置层证据。
func TestOutputPoolDefaultsDisabled(t *testing.T) {
	pc := DefaultOutputPoolConfig()
	if pc.Enabled {
		t.Error("长短请求分池默认必须关闭：开启它会改变路由行为")
	}
	if pc.ShortMaxTokens != 128 || pc.MediumMaxTokens != 256 || pc.XLongMinTokens != 1024 {
		t.Errorf("默认档位阈值必须是 128/256/1024（与任务书口径和压测档位表对齐），实际 %d/%d/%d",
			pc.ShortMaxTokens, pc.MediumMaxTokens, pc.XLongMinTokens)
	}
	// 四档权重都必须给出：分池打开后"这一档用什么权重"不能是没有答案的。
	for name, w := range map[string]*Weights{
		"short": pc.ShortWeights, "medium": pc.MediumWeights,
		"long": pc.LongWeights, "xlong": pc.XLongWeights,
	} {
		if w == nil {
			t.Fatalf("%s 档的默认权重不能为 nil", name)
		}
		// 正向权重之和为 1.0：归一化基准与基础权重一致，
		// 否则"长档成本分更低"可能只是归一化基准不同造成的。
		if s := w.Sum(); math.Abs(s-1.0) > 1e-9 {
			t.Errorf("%s 档的正向权重之和应为 1.0，实际 %v", name, s)
		}
	}
}

// TestOutputClassBoundaries 锁定档位的边界语义（左闭右开）。
//
// 边界值与 M14 的档位表逐值对齐：96→short、192→medium、384→long、1024→xlong。
// 这条对齐是"压测 CSV 的 length_tier 与网关档位同名同义"的前提，
// 一旦边界漂移，按档统计就会在两侧各算一套。
func TestOutputClassBoundaries(t *testing.T) {
	p := DefaultOutputPoolConfig()
	cases := []struct {
		tokens int
		want   OutputClass
	}{
		{0, OutputClassShort},
		{1, OutputClassShort},
		{96, OutputClassShort},   // M14 的 short 档上限
		{127, OutputClassShort},  // 短档上界（不含）之内
		{128, OutputClassMedium}, // 中档下界（含）
		{192, OutputClassMedium}, // M14 的 medium 档上限
		{255, OutputClassMedium},
		{256, OutputClassLong},  // 长档下界（含）
		{384, OutputClassLong},  // M14 的 long 档上限
		{1023, OutputClassLong}, // 超长档下界（不含）之内
		{1024, OutputClassXLong},
		{8192, OutputClassXLong},
	}
	for _, c := range cases {
		if got := p.Classify(c.tokens); got != c.want {
			t.Errorf("Classify(%d) = %s，期望 %s", c.tokens, got, c.want)
		}
	}
	// 档位名必须与 M14 的档位名一致（按档统计靠它对齐）。
	if OutputClassShort.String() != "short" || OutputClassMedium.String() != "medium" ||
		OutputClassLong.String() != "long" || OutputClassXLong.String() != "xlong" {
		t.Errorf("档位名必须与压测工具一致，实际 %s/%s/%s/%s",
			OutputClassShort, OutputClassMedium, OutputClassLong, OutputClassXLong)
	}
}

// TestOutputPoolNormalizeEnforcesStrictOrdering 验证阈值兜底后仍然严格递增。
//
// 配成相等会让某个档位的区间为空——该档永远取不到请求，症状却只是
// "这一档没有流量"。直接构造 Config 的调用方（测试、嵌入式）绕过了 M0
// 的校验，因此 M7 必须自己兜住。
func TestOutputPoolNormalizeEnforcesStrictOrdering(t *testing.T) {
	got := normalizeOutputPoolConfig(OutputPoolConfig{
		Enabled:         true,
		ShortMaxTokens:  256,
		MediumMaxTokens: 128, // 配反
		XLongMinTokens:  128, // 配反
	})
	if !(got.ShortMaxTokens < got.MediumMaxTokens && got.MediumMaxTokens < got.XLongMinTokens) {
		t.Fatalf("兜底后阈值必须严格递增，实际 %d/%d/%d",
			got.ShortMaxTokens, got.MediumMaxTokens, got.XLongMinTokens)
	}
	// 全 0 = 配置里没写 → 用默认值。
	zero := normalizeOutputPoolConfig(OutputPoolConfig{})
	if zero.ShortMaxTokens != 128 || zero.MediumMaxTokens != 256 || zero.XLongMinTokens != 1024 {
		t.Fatalf("0 值必须被默认值接管，实际 %d/%d/%d",
			zero.ShortMaxTokens, zero.MediumMaxTokens, zero.XLongMinTokens)
	}
}

// TestOutputPoolWeightsForNilKeepsBase 验证"某一档没配就沿用基础权重"。
func TestOutputPoolWeightsForNilKeepsBase(t *testing.T) {
	base := Weights{GPU: 0.4, Concurrency: 0.3, EWMATTFT: 0.2, Queue: 0.1}
	p := OutputPoolConfig{Enabled: true} // 四档都是 nil
	for _, c := range []OutputClass{OutputClassShort, OutputClassMedium, OutputClassLong, OutputClassXLong} {
		if got := p.WeightsFor(c, base); got != base {
			t.Errorf("%s 档未配置权重时必须沿用基础权重，实际 %+v", c, got)
		}
	}
}

// ------------------------------------------------------------------
// 二、向后兼容：分池关闭时与改动前逐位一致
// ------------------------------------------------------------------

// TestOutputPoolsOffKeepsCostBitIdentical 是向后兼容的核心断言。
//
// 两份**完全相同**的实例状态，唯一差别是其中一份的配置里塞满了分池参数
// （四档权重、超长档专属实例池、极小的超长档配额），但 Enabled 都是 false。
// 若分池关闭时仍有任何一处读了这些字段，成本分就不可能逐位相等。
//
// 测试用 max_tokens=1024（超长档）构造请求：这是最容易"漏读一处"的场景——
// 池过滤会让候选少一个、配额会让请求直接 503，两者都会立刻被这条断言抓到。
func TestOutputPoolsOffKeepsCostBitIdentical(t *testing.T) {
	pick := func(withPoolConfig bool) (string, float64, []ScoreBreakdown, int) {
		reg := buildRegistry(t, 32768, "e1", "e2")
		// 让两个实例之间有明确的成本差，排除 tie-break 的随机性。
		setGPU(reg, "e1", 0.9)
		setGPU(reg, "e2", 0.1)
		seedTTFTAndTPOT(reg, "e1", 100, 40)
		seedTTFTAndTPOT(reg, "e2", 800, 5)

		sc := DefaultConfig()
		sc.MaxConcurrencyPerInstance = 100
		if withPoolConfig {
			// 故意配得"如果被读到就一定会改变结果"：
			// 池里没有 e1、配额小到放不下任何请求、四档权重与基础权重全不同。
			sc.OutputPools = poolCfg(func(p *OutputPoolConfig) {
				p.Enabled = false
				p.ShortWeights = &Weights{GPU: 1}
				p.MediumWeights = &Weights{Concurrency: 1}
				p.LongWeights = &Weights{Queue: 1}
				p.XLongWeights = &Weights{ContextMismatch: 1, TPOT: 0.5}
				p.XLongEndpoints = []string{"e2"}
				p.XLongTokenBudgetPerInstance = 1
			})
		}
		s, err := NewScheduler(sc, reg, fakeEstimator{tokens: 100})
		if err != nil {
			t.Fatalf("创建调度器失败: %v", err)
		}
		_, dec, _, err := s.Pick("m1", []byte(`{"max_tokens":1024}`))
		if err != nil {
			t.Fatalf("Pick 失败: %v", err)
		}
		return dec.Chosen, dec.Cost, dec.Candidates, len(dec.Rejected)
	}

	plainChosen, plainCost, plainCands, plainRejected := pick(false)
	poolChosen, poolCost, poolCands, poolRejected := pick(true)

	if plainChosen != poolChosen {
		t.Fatalf("分池关闭时选点不得改变：前 %s，后 %s", plainChosen, poolChosen)
	}
	if math.Float64bits(plainCost) != math.Float64bits(poolCost) {
		t.Fatalf("分池关闭时成本分必须逐位一致：前 %v，后 %v", plainCost, poolCost)
	}
	if plainRejected != poolRejected {
		t.Fatalf("分池关闭时剔除数不得改变：前 %d，后 %d", plainRejected, poolRejected)
	}
	if len(plainCands) != len(poolCands) {
		t.Fatalf("分池关闭时候选数应一致：前 %d，后 %d", len(plainCands), len(poolCands))
	}
	for i := range plainCands {
		if math.Float64bits(plainCands[i].Cost) != math.Float64bits(poolCands[i].Cost) {
			t.Errorf("候选 %s 的成本分必须逐位一致：前 %v，后 %v",
				plainCands[i].InstanceID, plainCands[i].Cost, poolCands[i].Cost)
		}
	}
	// 代价说明：即使分池关闭，决策明细里仍然记录档位——它是一次纯分类，
	// 不参与任何计算。这条记录让"开启/关闭两轮实验"的按档统计可比。
	for _, c := range poolCands {
		if c.OutputClass != "xlong" {
			t.Errorf("决策明细应如实记录档位（xlong），实际 %q", c.OutputClass)
		}
	}
}

// TestOutputPoolsOffIgnoresConfiguredPoolAndQuota 从**行为**层面再断言一次：
// 分池关闭时，即使配了"e1 不在池内 + 配额小到放不下"，超长请求仍能落到 e1。
func TestOutputPoolsOffIgnoresConfiguredPoolAndQuota(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1", "e2")
	setGPU(reg, "e1", 0.1)
	setGPU(reg, "e2", 0.9)

	s := newSchedWith(t, reg, 100, func(c *Config) {
		c.OutputPools = poolCfg(func(p *OutputPoolConfig) {
			p.Enabled = false
			p.XLongEndpoints = []string{"e2"} // e1 不在池内
			p.XLongTokenBudgetPerInstance = 1 // 配额小到放不下
		})
	})
	view, dec, _, err := s.Pick("m1", []byte(`{"max_tokens":1024}`))
	if err != nil {
		t.Fatalf("分池关闭时不应因池/配额剔除实例，实际报错: %v", err)
	}
	if view.ID != "e1" {
		t.Fatalf("成本更低的 e1 应被选中，实际 %s", view.ID)
	}
	for _, r := range dec.Rejected {
		if r.Reason == ReasonOutputPoolExcluded || r.Reason == ReasonXLongQuota {
			t.Fatalf("分池关闭时不得产生分池类剔除，实际 %+v", r)
		}
	}
}

// ------------------------------------------------------------------
// 三、分池打开后：不同档位走不同的调度逻辑
// ------------------------------------------------------------------

// TestOutputPoolsPickDifferentInstancesByClass 是"不能让 32 Token 与
// 1024 Token 请求共用同一调度逻辑"这条要求的直接断言。
//
// 构造一个刻意矛盾的两实例集群：
//
//	e1  TTFT 100ms / TPOT 40ms   预填充快、解码慢（短请求的答案）
//	e2  TTFT 800ms / TPOT  5ms   预填充慢、解码快（长请求的答案）
//
// 两个请求的差别**只有 max_tokens**（96 与 1024），其余完全相同。
// 分池关闭时两者必然选同一台；分池打开后短档必须选 e1、超长档必须选 e2。
func TestOutputPoolsPickDifferentInstancesByClass(t *testing.T) {
	pickWith := func(enabled bool, body string) (string, string) {
		reg := buildRegistry(t, 32768, "e1", "e2")
		seedTTFTAndTPOT(reg, "e1", 100, 40)
		seedTTFTAndTPOT(reg, "e2", 800, 5)
		s := newSchedWith(t, reg, 100, func(c *Config) {
			c.OutputPools = poolCfg(func(p *OutputPoolConfig) { p.Enabled = enabled })
		})
		_, dec, _, err := s.Pick("m1", []byte(body))
		if err != nil {
			t.Fatalf("Pick 失败: %v", err)
		}
		return dec.Chosen, dec.OutputClass
	}

	// 关闭时：两个长度档选同一台——这正是分池要解决的问题。
	offShort, offShortClass := pickWith(false, `{"max_tokens":96}`)
	offXLong, offXLongClass := pickWith(false, `{"max_tokens":1024}`)
	if offShortClass != "short" || offXLongClass != "xlong" {
		t.Fatalf("档位分类必须与分池开关无关，实际 %s / %s", offShortClass, offXLongClass)
	}
	if offShort != offXLong {
		t.Fatalf("分池关闭时两个长度档应选同一台（否则说明测试构造有误），实际 %s / %s", offShort, offXLong)
	}

	// 打开后：短档选预填充快的 e1，超长档选解码快的 e2。
	onShort, _ := pickWith(true, `{"max_tokens":96}`)
	onXLong, _ := pickWith(true, `{"max_tokens":1024}`)
	if onShort != "e1" {
		t.Errorf("短档应选 TTFT 更优的 e1，实际 %s", onShort)
	}
	if onXLong != "e2" {
		t.Errorf("超长档应选 TPOT 更优的 e2，实际 %s", onXLong)
	}
	if onShort == onXLong {
		t.Errorf("分池打开后不同长度档不得选同一台，实际都是 %s", onShort)
	}
}

// TestOutputPoolsXLongPoolRestrictsCandidates 验证超长档的独立实例池。
//
// 关键的两面都要断言：超长档被限制在池内，**且**其余档不受影响——
// 只断言前一半会让"池把所有档都限制了"这种错误通过。
func TestOutputPoolsXLongPoolRestrictsCandidates(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1", "e2")
	// 让 e1 在两个档位上都是"更便宜"的那台，排除成本差异的干扰：
	// 超长档被移到 e2 只可能是因为池约束，而不是因为 e2 更划算。
	setGPU(reg, "e1", 0.1)
	setGPU(reg, "e2", 0.9)

	s := newSchedWith(t, reg, 100, func(c *Config) {
		c.OutputPools = poolCfg(func(p *OutputPoolConfig) {
			p.XLongEndpoints = []string{"e2"}
		})
	})

	// 超长档：只允许 e2，e1 必须被剔除且原因正确。
	view, dec, _, err := s.Pick("m1", []byte(`{"max_tokens":1024}`))
	if err != nil {
		t.Fatalf("超长档应能落到池内的 e2，实际报错: %v", err)
	}
	if view.ID != "e2" {
		t.Fatalf("超长档必须落在池内的 e2，实际 %s", view.ID)
	}
	foundPoolReject := false
	for _, r := range dec.Rejected {
		if r.InstanceID == "e1" && r.Reason == ReasonOutputPoolExcluded {
			foundPoolReject = true
		}
	}
	if !foundPoolReject {
		t.Fatalf("池外的 e1 必须被剔除并记 ReasonOutputPoolExcluded，实际 %+v", dec.Rejected)
	}

	// 短档：不受池约束，仍可选到成本更低的 e1。
	viewShort, decShort, _, err := s.Pick("m1", []byte(`{"max_tokens":96}`))
	if err != nil {
		t.Fatalf("短档不应受超长档实例池影响，实际报错: %v", err)
	}
	if viewShort.ID != "e1" {
		t.Errorf("短档应选成本更低的 e1，实际 %s", viewShort.ID)
	}
	for _, r := range decShort.Rejected {
		if r.Reason == ReasonOutputPoolExcluded {
			t.Errorf("实例池只应约束超长档，短档出现了池剔除: %+v", r)
		}
	}
}

// TestOutputPoolsXLongQuotaIsAtomic 验证超长档的严格 Token 配额**与并发名额
// 一起原子预留**：配额够放一个请求、不够放两个时，第二个请求必须被拒。
//
// 只看硬过滤里的读检查是不够的：读检查与预留之间隔着打分与排序，
// 一批并发请求会同时读到"配额还剩一点"然后一起涌入。这条断言通过
// "第一次 Pick 的预留仍挂在账上"来验证预留确实计入了配额判断。
func TestOutputPoolsXLongQuotaIsAtomic(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	sc := DefaultConfig()
	sc.MaxConcurrencyPerInstance = 100
	sc.OutputPools = poolCfg(func(p *OutputPoolConfig) {
		// 配额 2000；单请求工作量 = prompt 100 + 输出 1024 + 安全余量 128 = 1252。
		p.XLongTokenBudgetPerInstance = 2000
	})
	s, err := NewScheduler(sc, reg, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	body := []byte(`{"max_tokens":1024}`)
	_, _, lease1, err := s.Pick("m1", body)
	if err != nil {
		t.Fatalf("第一个超长请求应在配额内被接纳，实际报错: %v", err)
	}
	if lease1 == nil {
		t.Fatal("Pick 必须返回租约")
	}
	if got := s.ReservedTokens(); got != 1252 {
		t.Fatalf("租约应预占 1252 Token 工作量，实际 %d", got)
	}

	// 第二个请求：真实在途仍是 0（第一个还没 Commit），但预留必须被算进去。
	_, dec2, lease2, err := s.Pick("m1", body)
	if err == nil {
		lease2.Cancel()
		t.Fatalf("配额已被第一个请求的预留占满，第二个必须被拒，实际选中 %s", dec2.Chosen)
	}
	if err != ErrAllAtCapacity {
		t.Fatalf("配额满属于「忙」，必须是 ErrAllAtCapacity（503）而不是 %v", err)
	}
	// 释放后应立刻恢复可接纳。
	lease1.Cancel()
	if _, _, lease3, err := s.Pick("m1", body); err != nil {
		t.Fatalf("释放预留后应重新可接纳，实际报错: %v", err)
	} else {
		lease3.Cancel()
	}
}

// TestOutputPoolsXLongQuotaReportsBusyNotBroken 验证配额耗尽时的错误语义。
//
// 全部候选都被"池外"与"配额满"剔除时，返回的必须是 ErrAllAtCapacity（503，
// 可重试）而不是 ErrNoEndpoint（502，网关故障）：这两种原因描述的
// 都是"系统没坏，是策略或额度限制"，把它们报成故障会污染错误率指标，
// 也会让值班的人去修一个根本没坏的实例。
func TestOutputPoolsXLongQuotaReportsBusyNotBroken(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1", "e2")
	reg.Get("e1").SetTokensInflightForTest(5000)
	reg.Get("e2").SetTokensInflightForTest(5000)

	s := newSchedWith(t, reg, 100, func(c *Config) {
		c.OutputPools = poolCfg(func(p *OutputPoolConfig) {
			p.XLongTokenBudgetPerInstance = 1000 // 两台都已超配额
			p.XLongEndpoints = []string{"e1"}    // e2 在池外
		})
	})
	_, dec, _, err := s.Pick("m1", []byte(`{"max_tokens":1024}`))
	if err != ErrAllAtCapacity {
		t.Fatalf("配额满 + 池外剔除必须映射为 ErrAllAtCapacity（503），实际 %v", err)
	}
	var sawQuota, sawPool bool
	for _, r := range dec.Rejected {
		switch r.Reason {
		case ReasonXLongQuota:
			sawQuota = true
		case ReasonOutputPoolExcluded:
			sawPool = true
		}
	}
	if !sawQuota || !sawPool {
		t.Fatalf("两种剔除原因都应被记录（quota=%v pool=%v），实际 %+v", sawQuota, sawPool, dec.Rejected)
	}
}

// TestOutputPoolsCoexistWithOverloadGate 验证分池与三级过载门**协同而非打架**。
//
// 拥塞态"只接短请求"这件事**只由过载门负责**（`CongestedMaxOutputTokens`），
// 分池不重复实现它。本测试把过载门推到拥塞态，然后：
//
//	长档请求（384）被剔除 → 原因必须是 ReasonCongested（过载门的口径）
//	短档请求（96）          → 正常通过
//
// 若分池也自己实现了一遍"只接短请求"，这里会看到两个机制各剔一次，
// 或者看到分池把长请求的错误归类成自己的原因——两者都说明出现了重复实现。
func TestOutputPoolsCoexistWithOverloadGate(t *testing.T) {
	newGateSched := func(t *testing.T) *Scheduler {
		reg := buildRegistry(t, 32768, "e1")
		// 预算 2000、当前工作量 1100 → ratio 0.55：进入拥塞（≥0.5），未到过载（<0.8）。
		// 预算必须留得下"在途工作量 + 本次请求的工作量"，否则被拒的原因是
		// Token 预算的原子预留（既有机制）而不是本测试要验证的拥塞门——
		// 那会让这条断言看上去通过、实际测的是另一件事。
		reg.Get("e1").SetTokensInflightForTest(1100)
		sc := DefaultConfig()
		sc.MaxConcurrencyPerInstance = 100
		sc.Overload = overloadCfg(2000, nil)
		sc.OutputPools = poolCfg(nil)
		s, err := NewScheduler(sc, reg, fakeEstimator{tokens: 100})
		if err != nil {
			t.Fatalf("创建调度器失败: %v", err)
		}
		return s
	}

	// 长档（384 > 拥塞态上限 256）：必须被过载门剔除。
	s := newGateSched(t)
	_, dec, _, err := s.Pick("m1", []byte(`{"max_tokens":384}`))
	if err != ErrAllAtCapacity {
		t.Fatalf("拥塞态下的长请求应被拒（503），实际 %v", err)
	}
	sawCongested := false
	for _, r := range dec.Rejected {
		if r.Reason == ReasonCongested {
			sawCongested = true
		}
		if r.Reason == ReasonOutputPoolExcluded || r.Reason == ReasonXLongQuota {
			t.Errorf("长档（非超长）不应触发分池剔除，实际 %+v", r)
		}
	}
	if !sawCongested {
		t.Fatalf("长请求被拒的原因必须是过载门的 ReasonCongested，实际 %+v", dec.Rejected)
	}

	// 短档（96 ≤ 256）：拥塞态仍然接收。
	s2 := newGateSched(t)
	if _, _, lease, err := s2.Pick("m1", []byte(`{"max_tokens":96}`)); err != nil {
		t.Fatalf("拥塞态必须仍然接收短请求，实际报错: %v", err)
	} else {
		lease.Cancel()
	}
}
