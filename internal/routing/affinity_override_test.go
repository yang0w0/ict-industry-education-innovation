package routing

import (
	"math"
	"testing"

	"maas-smart-gateway/internal/registry"
)

// ---- 测试辅助 ----

// affinityOverrideCfg 返回一份启用了「动态覆盖前缀亲和」的配置。
func affinityOverrideCfg(mutate func(*AffinityOverrideConfig)) AffinityOverrideConfig {
	ao := DefaultAffinityOverrideConfig()
	ao.Enabled = true
	if mutate != nil {
		mutate(&ao)
	}
	return ao
}

// setInflightTokens 直接写入实例的实时 Token 工作量。
//
// 必须走 `SetTokensInflightForTest` 而不是改快照：`reg.Instances()` 返回的是
// **快照**，改它不会影响注册中心里的实例，Pick 路径看到的仍是原值。
func setInflightTokens(reg *registry.Registry, id string, tokens int64) {
	reg.Get(id).SetTokensInflightForTest(tokens)
}

// seedTPOT 给实例填一个"新鲜"的 EWMA TPOT 样本（alpha=1，不做平滑）。
//
// 瞬时 TPOT 需要流式进度回调才能产生，测试里用 EWMA 即可——
// `pickInstantTPOT` 在没有瞬时样本时会回退到 EWMA，两条路径在
// `decodePressureOf` 里是同一个量。
func seedTPOT(reg *registry.Registry, id string, tpotMS float64) {
	reg.Get(id).OnRequestDecode(1.0, tpotMS, 64)
}

// decodePressureCase 构造"e1 的 decode 压力是中位数的 ratio 倍"的两实例集群。
//
// 两个实例的 TPOT 相同（10ms），因此压力之比就是 Token 工作量之比：
//
//	median = 10 × (T1+T2) / 2 = 5 × (T1+T2)
//	ratio  = 10 × T1 / median = 2·T1/(T1+T2)
//
// 给定 ratio 可以反解出 T1 = T2 × ratio/(2-ratio)（要求 ratio < 2）。
func decodePressureCase(t *testing.T, ratio float64, mutate func(*Config)) (*Scheduler, *registry.Registry) {
	t.Helper()
	if ratio <= 0 || ratio >= 2 {
		t.Fatalf("测试构造只支持 ratio ∈ (0,2)，实际 %v", ratio)
	}
	const t2 = 1000.0
	t1 := t2 * ratio / (2 - ratio)

	reg := buildRegistry(t, 32768, "e1", "e2")
	seedTTFTAndTPOT(reg, "e1", 100, 10)
	seedTTFTAndTPOT(reg, "e2", 100, 10)
	setInflightTokens(reg, "e1", int64(math.Round(t1)))
	setInflightTokens(reg, "e2", int64(t2))

	s := newSchedWith(t, reg, 100, mutate)
	return s, reg
}

// overrideOf 取出某实例在最近一次 Pick 里的覆盖判定。
func overrideOf(t *testing.T, dec *Decision, instanceID string) ScoreBreakdown {
	t.Helper()
	for _, c := range dec.Candidates {
		if c.InstanceID == instanceID {
			return c
		}
	}
	t.Fatalf("候选里没有 %s（候选数 %d）", instanceID, len(dec.Candidates))
	return ScoreBreakdown{}
}

// ------------------------------------------------------------------
// 一、默认值与向后兼容
// ------------------------------------------------------------------

// TestAffinityOverrideDefaultsDisabled 锁定默认值与阈值。
//
// 默认关闭是"关闭时路由行为与改动前逐位一致"这条承诺的配置层证据；
// 1.2 / 1.5 是用户方案里给定的两个倍数阈值，改动必须是有意的。
func TestAffinityOverrideDefaultsDisabled(t *testing.T) {
	ao := DefaultAffinityOverrideConfig()
	if ao.Enabled {
		t.Error("动态覆盖前缀亲和默认必须关闭：开启它会改变路由行为")
	}
	if ao.ReduceRatio != 1.2 || ao.BreakRatio != 1.5 {
		t.Errorf("默认倍数阈值必须是 1.2 / 1.5，实际 %v / %v", ao.ReduceRatio, ao.BreakRatio)
	}
	if ao.FloorFactor != 0.2 {
		t.Errorf("默认降权下限必须是 0.2，实际 %v", ao.FloorFactor)
	}
	if !ao.BreakOnOverload {
		t.Error("默认必须在实例过载时打破亲和（第 5 项方案明确要求）")
	}
}

// TestSchedulerAffinityOverrideDefaultsDisabled 验证调度器默认配置里也是关闭的。
func TestSchedulerAffinityOverrideDefaultsDisabled(t *testing.T) {
	if DefaultConfig().AffinityOverride.Enabled {
		t.Error("DefaultConfig 里的亲和覆盖必须默认关闭")
	}
}

// TestAffinityOverrideNormalizeEnforcesOrdering 验证兜底后仍然满足
// 「打破阈值 > 降低阈值」。
//
// 配反会让降权区间为空、亲和系数退化成布尔值；直接构造 Config 的调用方
// （测试、嵌入式）绕过了 M0 的校验，因此 M7 必须自己兜住。
func TestAffinityOverrideNormalizeEnforcesOrdering(t *testing.T) {
	got := normalizeAffinityOverrideConfig(AffinityOverrideConfig{
		Enabled: true, ReduceRatio: 1.5, BreakRatio: 1.2, // 配反
	})
	if got.BreakRatio <= got.ReduceRatio {
		t.Fatalf("兜底后必须满足 break > reduce，实际 %v / %v", got.BreakRatio, got.ReduceRatio)
	}
	// 全 0 = 配置里没写 → 用默认值。
	zero := normalizeAffinityOverrideConfig(AffinityOverrideConfig{})
	if zero.ReduceRatio != 1.2 || zero.BreakRatio != 1.5 || zero.FloorFactor != 0.2 {
		t.Fatalf("0 值必须被默认值接管，实际 %v / %v / %v",
			zero.ReduceRatio, zero.BreakRatio, zero.FloorFactor)
	}
	// FloorFactor 越界要被夹回 [0,1]。
	if v := normalizeAffinityOverrideConfig(AffinityOverrideConfig{FloorFactor: 5}).FloorFactor; v != 1 {
		t.Fatalf("floor_factor 必须被夹到 1，实际 %v", v)
	}
}

// TestAffinityOverrideOffKeepsCostBitIdentical 是第 5 项**向后兼容**的核心断言。
//
// 关闭时成本分必须逐位一致（`math.Float64bits` 相等）。测试刻意在关闭状态下
// 塞入"如果被读到就一定会改变结果"的配置与信号：
//
//	· reduce=1.0 / break=1.01 / floor=0 —— 任何压力倍数都会立刻打破亲和
//	· BreakOnOverload=true
//	· e1 压着 100000 Token 工作量、e2 只有 100 —— 压力差 1000 倍
//
// 只要关闭时读到其中任何一项，e1 的亲和就会被削掉，选点或成本分必然变化。
func TestAffinityOverrideOffKeepsCostBitIdentical(t *testing.T) {
	type result struct {
		chosen string
		cost   float64
		cands  []ScoreBreakdown
	}
	pick := func(withOverrideCfg bool) result {
		reg := buildRegistry(t, 32768, "e1", "e2")
		seedTTFTAndTPOT(reg, "e1", 100, 10)
		seedTTFTAndTPOT(reg, "e2", 100, 10)
		setInflightTokens(reg, "e1", 100000)
		setInflightTokens(reg, "e2", 100)

		s := newSchedWith(t, reg, 100, func(c *Config) {
			if withOverrideCfg {
				c.AffinityOverride = affinityOverrideCfg(func(ao *AffinityOverrideConfig) {
					ao.Enabled = false // 关键：配置齐全，但开关是关的
					ao.ReduceRatio = 1.0
					ao.BreakRatio = 1.01
					ao.FloorFactor = 0
				})
			}
		})
		s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"e1": 1.0, "e2": 0.1}})

		_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
		if err != nil {
			t.Fatalf("Pick 失败: %v", err)
		}
		if lease != nil {
			lease.Cancel()
		}
		return result{dec.Chosen, dec.Cost, dec.Candidates}
	}

	plain := pick(false)
	withCfg := pick(true)

	if plain.chosen != withCfg.chosen {
		t.Fatalf("关闭时选点不得改变：前 %s，后 %s", plain.chosen, withCfg.chosen)
	}
	if math.Float64bits(plain.cost) != math.Float64bits(withCfg.cost) {
		t.Fatalf("关闭时成本分必须逐位一致：前 %v，后 %v", plain.cost, withCfg.cost)
	}
	if len(plain.cands) != len(withCfg.cands) {
		t.Fatalf("关闭时候选数应一致：前 %d，后 %d", len(plain.cands), len(withCfg.cands))
	}
	for i := range plain.cands {
		if math.Float64bits(plain.cands[i].Cost) != math.Float64bits(withCfg.cands[i].Cost) {
			t.Errorf("候选 %s 的成本分必须逐位一致：前 %v，后 %v",
				plain.cands[i].InstanceID, plain.cands[i].Cost, withCfg.cands[i].Cost)
		}
		// 关闭时归一化亲和度必须是 raw × gate 的原值，且系数恰为 1.0。
		if withCfg.cands[i].AffinityOverrideFactor != 1 {
			t.Errorf("关闭时覆盖系数必须精确等于 1.0，实际 %v（实例 %s）",
				withCfg.cands[i].AffinityOverrideFactor, withCfg.cands[i].InstanceID)
		}
		if withCfg.cands[i].AffinityOverrideMode != AffinityOverrideOff {
			t.Errorf("关闭时模式必须记 %q，实际 %q", AffinityOverrideOff, withCfg.cands[i].AffinityOverrideMode)
		}
		if math.Float64bits(plain.cands[i].AffinityNorm) != math.Float64bits(withCfg.cands[i].AffinityNorm) {
			t.Errorf("候选 %s 的归一化亲和度必须逐位一致：前 %v，后 %v",
				plain.cands[i].InstanceID, plain.cands[i].AffinityNorm, withCfg.cands[i].AffinityNorm)
		}
	}
}

// TestAffinityOverrideOffDoesNotComputeClusterPressure 断言关闭时**一次都不算**
// 集群压力中位数：这既是性能考虑，也让"关闭时不做任何多余计算"可复核。
func TestAffinityOverrideOffDoesNotComputeClusterPressure(t *testing.T) {
	s, _ := decodePressureCase(t, 1.6, func(c *Config) {
		c.AffinityOverride = affinityOverrideCfg(func(ao *AffinityOverrideConfig) {
			ao.Enabled = false
		})
	})
	s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"e1": 1.0, "e2": 1.0}})
	_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	for _, c := range dec.Candidates {
		if c.ClusterMedianDecodePressure != 0 {
			t.Errorf("关闭时不得计算集群压力中位数，实例 %s 得到 %v",
				c.InstanceID, c.ClusterMedianDecodePressure)
		}
	}
}

// ------------------------------------------------------------------
// 二、三条覆盖规则
// ------------------------------------------------------------------

// TestAffinityOverrideKeepsWhenPressureNormal 验证规则一：
// 压力在降低阈值之内时**完整保留**亲和。
func TestAffinityOverrideKeepsWhenPressureNormal(t *testing.T) {
	// ratio = 1.0 < reduce(1.2) → keep
	s, _ := decodePressureCase(t, 1.0, func(c *Config) {
		c.AffinityOverride = affinityOverrideCfg(nil)
	})
	s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"e1": 1.0, "e2": 0.1}})
	_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}

	e1 := overrideOf(t, dec, "e1")
	if e1.AffinityOverrideMode != AffinityOverrideKeep {
		t.Fatalf("ratio=1.0 应保留亲和，实际模式 %q", e1.AffinityOverrideMode)
	}
	if e1.AffinityOverrideFactor != 1 {
		t.Fatalf("保留时系数必须为 1.0，实际 %v", e1.AffinityOverrideFactor)
	}
	if e1.AffinityNorm != e1.AffinityRaw*e1.AffinityGate {
		t.Fatalf("保留时 AffinityNorm 应等于 raw × gate，实际 %v", e1.AffinityNorm)
	}
	// 压力与基准都要如实记录，否则"为什么降权"无法回答。
	if !e1.DecodePressureValid || e1.RawDecodePressure <= 0 || e1.ClusterMedianDecodePressure <= 0 {
		t.Fatalf("压力与集群基准必须被记录：valid=%v pressure=%v median=%v",
			e1.DecodePressureValid, e1.RawDecodePressure, e1.ClusterMedianDecodePressure)
	}
	// 前缀命中收益必须仍然完整可见（这是"两种机制分开"的证据面之一）。
	if e1.AffinityRaw <= 0 {
		t.Fatal("e1 的原始亲和度应大于 0")
	}
}

// TestAffinityOverrideReducesBetweenThresholds 验证规则二：
// 压力介于两个阈值之间时**线性降权**，且系数落在 (floor, 1) 内。
func TestAffinityOverrideReducesBetweenThresholds(t *testing.T) {
	// ratio = 1.35 ∈ (1.2, 1.5) → reduce
	s, _ := decodePressureCase(t, 1.35, func(c *Config) {
		c.AffinityOverride = affinityOverrideCfg(nil)
	})
	s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"e1": 1.0, "e2": 0.1}})
	_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}

	e1 := overrideOf(t, dec, "e1")
	if e1.AffinityOverrideMode != AffinityOverrideReduce {
		t.Fatalf("ratio=1.35 应降低亲和，实际模式 %q", e1.AffinityOverrideMode)
	}
	if !(e1.AffinityOverrideFactor > 0.2 && e1.AffinityOverrideFactor < 1) {
		t.Fatalf("降权系数应落在 (floor, 1) 内，实际 %v", e1.AffinityOverrideFactor)
	}
	// 最终生效值 = raw × gate × factor，三层缩放都要在账上。
	want := e1.AffinityRaw * e1.AffinityGate * e1.AffinityOverrideFactor
	if math.Abs(e1.AffinityNorm-want) > 1e-12 {
		t.Fatalf("AffinityNorm 应为 raw×gate×factor = %v，实际 %v", want, e1.AffinityNorm)
	}
	// 另一半必须不受影响：e2 压力低于中位数，亲和完整保留。
	e2 := overrideOf(t, dec, "e2")
	if e2.AffinityOverrideMode != AffinityOverrideKeep {
		t.Fatalf("e2 压力正常，应保留亲和，实际 %q", e2.AffinityOverrideMode)
	}
}

// TestAffinityOverrideBreaksAboveBreakRatioAndSwitchesInstance 验证规则三：
// 压力达到打破阈值时亲和归零，**并且选点切换到另一个实例**。
//
// 这条断言的是"打破亲和"这件事的**目的**：让请求离开过载实例。
// 只断言系数为 0 而不看选点，会让"打破了亲和但流量照旧"这种错误通过。
func TestAffinityOverrideBreaksAboveBreakRatioAndSwitchesInstance(t *testing.T) {
	pick := func(enabled bool) (string, ScoreBreakdown) {
		// ratio = 1.6 > break(1.5) → break
		s, _ := decodePressureCase(t, 1.6, func(c *Config) {
			c.AffinityOverride = affinityOverrideCfg(func(ao *AffinityOverrideConfig) {
				ao.Enabled = enabled
			})
		})
		// e1 是热点前缀的缓存持有者（亲和度高），e2 也有一定亲和。
		//
		// e2 取 0.5 而不是很小的值，是为了让**两次**成本差都明显超过
		// TieEpsilon（0.02）：关掉覆盖时 raw×gate 的差是
		// 0.20×(1.0−0.5)×0.5 ≈ 0.05，打开后是 0.20×(0.5−0)×0.5 = 0.05。
		// 若把 e2 配成 0.1，差只剩 0.01，会落进"分差极小时加权随机打散"
		// 的分支——测试就会间歇性失败，而失败原因与被测行为无关。
		s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"e1": 1.0, "e2": 0.5}})
		_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
		if err != nil {
			t.Fatalf("Pick 失败: %v", err)
		}
		if lease != nil {
			lease.Cancel()
		}
		return dec.Chosen, overrideOf(t, dec, "e1")
	}

	offChosen, offE1 := pick(false)
	if offE1.AffinityOverrideMode != AffinityOverrideOff {
		t.Fatalf("关闭时模式应为 %q，实际 %q", AffinityOverrideOff, offE1.AffinityOverrideMode)
	}
	if offChosen != "e1" {
		t.Fatalf("关闭时应选亲和度高的 e1（否则测试构造有误），实际 %s", offChosen)
	}

	onChosen, onE1 := pick(true)
	if onE1.AffinityOverrideMode != AffinityOverrideBreak {
		t.Fatalf("ratio=1.6 应打破亲和，实际模式 %q", onE1.AffinityOverrideMode)
	}
	if onE1.AffinityOverrideFactor != 0 {
		t.Fatalf("打破时系数必须为 0，实际 %v", onE1.AffinityOverrideFactor)
	}
	if onE1.AffinityNorm != 0 {
		t.Fatalf("打破时归一化亲和度必须为 0，实际 %v", onE1.AffinityNorm)
	}
	if onChosen != "e2" {
		t.Fatalf("打破亲和后请求应切换到 e2，实际 %s", onChosen)
	}
}

// TestAffinityOverrideBreaksOnOverloadState 验证与三级过载门的**协同**：
// 过载门把实例判成「过载」时，亲和直接归零，且模式记成 overload
// （与按倍数判定的 break 分开，因为两者的处置方式不同）。
func TestAffinityOverrideBreaksOnOverloadState(t *testing.T) {
	s, reg := decodePressureCase(t, 1.0, func(c *Config) { // 压力正常，排除倍数判据的干扰
		c.AffinityOverride = affinityOverrideCfg(nil)
	})
	v := reg.Instances("m1")[0]
	cfg := s.AffinityOverrideConfig()
	in := affinityOverrideInput{Enabled: true, MedianPressure: 10000, MedianValid: true}

	got := s.affinityOverrideFor(v, registry.ClusterStats{}, in, OverloadOverloaded, cfg, prefixBenefit{})
	if got.Mode != AffinityOverrideOverload {
		t.Fatalf("过载态应记 %q，实际 %q", AffinityOverrideOverload, got.Mode)
	}
	if got.Factor != 0 {
		t.Fatalf("过载时应打破亲和（系数 0），实际 %v", got.Factor)
	}

	// BreakOnOverload=false 时那一条不生效，回到按倍数的判定。
	off := cfg
	off.BreakOnOverload = false
	got = s.affinityOverrideFor(v, registry.ClusterStats{}, in, OverloadOverloaded, off, prefixBenefit{})
	if got.Mode != AffinityOverrideKeep {
		t.Fatalf("关闭该条规则后应按倍数判定（压力正常 → keep），实际 %q", got.Mode)
	}
}

// TestAffinityOverrideNoSignalKeepsAffinity 验证"未知 ≠ 过载"：
// 没有 TPOT 样本、算不出压力时**不做任何干预**。
//
// 把未知当成"压力很高"会无理由地关掉亲和；当成"压力为 0"则会让基准被
// 压低、把正常实例误判为超阈值。两种都不对，不干预才对。
func TestAffinityOverrideNoSignalKeepsAffinity(t *testing.T) {
	s, reg := decodePressureCase(t, 1.6, func(c *Config) {
		c.AffinityOverride = affinityOverrideCfg(nil)
	})
	cfg := s.AffinityOverrideConfig()
	v := reg.Instances("m1")[0]

	// 集群中位数无效。
	got := s.affinityOverrideFor(v, registry.ClusterStats{},
		affinityOverrideInput{Enabled: true, MedianValid: false}, OverloadNormal, cfg, prefixBenefit{})
	if got.Mode != AffinityOverrideNoSignal || got.Factor != 1 {
		t.Fatalf("集群基准无效时应按不确定处理（no_signal/1.0），实际 %q / %v", got.Mode, got.Factor)
	}

	// 该实例自己算不出压力（在途工作量为 0 时压力是**真实的 0**，
	// 因此这里用一个"有工作量但没有 TPOT 样本"的实例来构造"算不出"）。
	reg2 := buildRegistry(t, 32768, "e1")
	setInflightTokens(reg2, "e1", 5000) // 有工作量，但从未产生 TPOT 样本
	s2 := newSchedWith(t, reg2, 100, func(c *Config) {
		c.AffinityOverride = affinityOverrideCfg(nil)
	})
	v2 := reg2.Instances("m1")[0]
	got = s2.affinityOverrideFor(v2, registry.ClusterStats{},
		affinityOverrideInput{Enabled: true, MedianPressure: 1000, MedianValid: true},
		OverloadNormal, s2.AffinityOverrideConfig(), prefixBenefit{})
	if got.PressureValid {
		t.Fatal("没有 TPOT 样本时压力必须标记为无效")
	}
	if got.Mode != AffinityOverrideNoSignal || got.Factor != 1 {
		t.Fatalf("算不出压力时应按不确定处理（no_signal/1.0），实际 %q / %v", got.Mode, got.Factor)
	}
}

// TestAffinityOverrideThresholdsComeFromConfig 验证两个倍数阈值与降权幅度
// **确实来自配置**（铁律 6）。
//
// 同一个压力倍数在两组阈值下必须给出不同的判定：
// 1.6 倍在默认阈值（1.2/1.5）下是 break，在放宽到 2.0/3.0 后是 keep。
func TestAffinityOverrideThresholdsComeFromConfig(t *testing.T) {
	run := func(mutate func(*AffinityOverrideConfig)) string {
		s, _ := decodePressureCase(t, 1.6, func(c *Config) {
			c.AffinityOverride = affinityOverrideCfg(mutate)
		})
		s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"e1": 1.0}})
		_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
		if err != nil {
			t.Fatalf("Pick 失败: %v", err)
		}
		if lease != nil {
			lease.Cancel()
		}
		return overrideOf(t, dec, "e1").AffinityOverrideMode
	}

	if got := run(nil); got != AffinityOverrideBreak {
		t.Fatalf("默认阈值下 1.6 倍应打破亲和，实际 %q", got)
	}
	if got := run(func(ao *AffinityOverrideConfig) {
		ao.ReduceRatio = 2.0
		ao.BreakRatio = 3.0
	}); got != AffinityOverrideKeep {
		t.Fatalf("放宽阈值后 1.6 倍应保留亲和，实际 %q", got)
	}
	if got := run(func(ao *AffinityOverrideConfig) {
		ao.ReduceRatio = 1.5
		ao.BreakRatio = 1.6
	}); got != AffinityOverrideBreak {
		t.Fatalf("收紧阈值后 1.6 倍应打破亲和，实际 %q", got)
	}
	// 降权幅度也必须来自配置：floor=0.9 时 1.35 倍只被削掉很少。
	s, _ := decodePressureCase(t, 1.35, func(c *Config) {
		c.AffinityOverride = affinityOverrideCfg(func(ao *AffinityOverrideConfig) {
			ao.FloorFactor = 0.9
		})
	})
	s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"e1": 1.0}})
	_, dec, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	if f := overrideOf(t, dec, "e1").AffinityOverrideFactor; f < 0.9 {
		t.Fatalf("floor=0.9 时降权系数不得低于 0.9，实际 %v", f)
	}
}

// TestAffinityOverrideDescription 验证启动日志里的一句话描述能反映开关状态。
func TestAffinityOverrideDescription(t *testing.T) {
	if got := DefaultAffinityOverrideConfig().AffinityOverrideDescription(); got != "off" {
		t.Fatalf("关闭时描述应为 off，实际 %q", got)
	}
	on := affinityOverrideCfg(nil).AffinityOverrideDescription()
	if on == "off" || on == "" {
		t.Fatalf("开启时描述不得为 off/空，实际 %q", on)
	}
}
