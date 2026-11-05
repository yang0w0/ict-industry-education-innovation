package routing

import (
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ------------------------------------------------------------------
// 向后兼容：decode 负载四项权重为 0 时，调度行为必须与改动前一致
// ------------------------------------------------------------------

// TestDecodeWeightsZeroContributionIsExactZero 是向后兼容的第一条硬证据。
//
// 四项权重为 0 时，它们对成本分的贡献必须**精确等于 0**，
// 且 Sum()（归一化基准）必须与引入之前完全相同（1.0）。
// 这两条同时成立，才谈得上"行为逐位一致"：
// 贡献为 0 保证分子不变，Sum 不变保证分母不变。
func TestDecodeWeightsZeroContributionIsExactZero(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1", "e2")
	s := newTestScheduler(t, reg, 100)

	w := DefaultWeights()
	if w.TPOT != 0 || w.DecodeQueue != 0 || w.DecodeTokens != 0 || w.LongRequest != 0 {
		t.Fatalf("decode 负载四项的默认权重必须为 0（关闭），实际 %+v", w)
	}
	// 改动前的 DefaultWeights() 正向权重之和恰好是 1.0；
	// 新增四项为 0 时必须仍是 1.0，否则归一化基准会变。
	if got := w.Sum(); got != 1.0 {
		t.Fatalf("默认正向权重之和必须保持 1.0，实际 %v", got)
	}

	views := reg.Instances("m1")
	stats := reg.Stats("m1")
	views[0].Signals.EWMATPOTMS = 5
	views[0].Signals.EWMATPOTSamples = 10
	views[0].Signals.LastDecodeSampleAt = time.Now()
	views[0].Signals.DecodeQueueDepth = 0
	views[0].Signals.DecodeQueueDepthVal = true
	views[0].Signals.DecodingTokens = 0
	views[0].Signals.DecodingTokensVal = true
	views[0].Signals.LongRequestRatio = 0
	views[0].Signals.LongRequestSamples = 5

	b := s.score(views[0], 100, stats, w, nil)
	for _, key := range []string{"ewma_tpot", "decode_queue", "decode_tokens", "long_request"} {
		if got := b.Contribution[key]; got != 0 {
			t.Errorf("权重为 0 时 %s 的贡献必须精确为 0，实际 %v", key, got)
		}
	}
}

// TestDecodeSignalsDoNotAffectCostWhenWeightsZero 是第二条硬证据：
// **同一组实例状态下，无论 decode 信号取什么值，成本分与排序都不变。**
//
// 这比"贡献为 0"更强：它证明新增的信号读取路径（含缺失回退 0.5、
// 陈旧回退、归一化）在权重为 0 时整体上不可观测。
// 构造方式：两份完全相同的实例状态，唯一差别是 decode 信号从
// "全部缺失"变成"全部有效且取极端值"。
func TestDecodeSignalsDoNotAffectCostWhenWeightsZero(t *testing.T) {
	mk := func(fill bool) []registry.InstanceView {
		reg := buildRegistry(t, 32768, "e1", "e2")
		views := reg.Instances("m1")

		// 两实例在**旧有的**因子上完全相同，排除旧因子带来的差异。
		for i := range views {
			views[i].Signals.GPUUsage = 0.4
			views[i].Signals.GPUValid = true
			views[i].Signals.Concurrency = 3
			views[i].Signals.QueueDepth = 2
			views[i].Signals.QueueDepthVal = true
			views[i].Signals.EWMATTFTMS = 200
			views[i].Signals.EWMASamples = 10
		}
		if fill {
			// 极端且相反的值：若权重不为 0，这必然造成巨大的成本差。
			views[0].Signals.EWMATPOTMS = 1
			views[0].Signals.EWMATPOTSamples = 100
			views[0].Signals.LastDecodeSampleAt = time.Now()
			views[0].Signals.DecodeQueueDepth = 0
			views[0].Signals.DecodeQueueDepthVal = true
			views[0].Signals.DecodingTokens = 0
			views[0].Signals.DecodingTokensVal = true
			views[0].Signals.LongRequestRatio = 0
			views[0].Signals.LongRequestSamples = 100

			// 取值刻意与"缺失 → 集群中位数回退"的结果不同，
			// 以便下面能断言"两组信号确实产生了不同的归一化值"。
			views[1].Signals.EWMATPOTMS = 10
			views[1].Signals.EWMATPOTSamples = 100
			views[1].Signals.LastDecodeSampleAt = time.Now()
			views[1].Signals.DecodeQueueDepth = 64
			views[1].Signals.DecodeQueueDepthVal = true
			views[1].Signals.DecodingTokens = 100000
			views[1].Signals.DecodingTokensVal = true
			views[1].Signals.LongRequestRatio = 1
			views[1].Signals.LongRequestSamples = 100
		}
		return views
	}

	reg := buildRegistry(t, 32768, "e1", "e2")
	s := newTestScheduler(t, reg, 100)
	w := DefaultWeights()

	emptyViews := mk(false)
	fullViews := mk(true)

	// 用同一份集群统计（MedianTPOTMS 取满值那一份），确保唯一变量是实例信号。
	stats := reg.Stats("m1")
	stats.MedianTPOTMS = 250

	for i := range emptyViews {
		bEmpty := s.score(emptyViews[i], 100, stats, w, nil)
		bFull := s.score(fullViews[i], 100, stats, w, nil)
		if bEmpty.Cost != bFull.Cost {
			t.Errorf("实例 %s：权重为 0 时 decode 信号不得影响成本分，缺失=%v 满值=%v",
				emptyViews[i].ID, bEmpty.Cost, bFull.Cost)
		}
		// 确认测试本身有效：两组信号的归一化值确实不同，
		// 否则上一条断言可能只是"没有构造出差异"而空转通过。
		if bEmpty.TPOTNorm == bFull.TPOTNorm {
			t.Fatalf("测试无效：实例 %s 的两组 TPOT 信号归一化值相同（%v）",
				emptyViews[i].ID, bEmpty.TPOTNorm)
		}
		if bEmpty.DecodeQueueNorm == bFull.DecodeQueueNorm {
			t.Fatalf("测试无效：实例 %s 的两组 decode 队列归一化值相同", emptyViews[i].ID)
		}
	}
}

// TestDecodeWeightsZeroKeepsChosenInstance 是第三条硬证据：端到端选点不变。
//
// 在 decode 信号差异极大的情况下，权重为 0 时必须仍然选中"旧因子更优"的实例；
// 一旦把 TPOT 权重开到足够大，选点必须翻转。后半句同时证明
// "TPOT 感知"确实接入了决策，而不是一个只写不读的死字段。
func TestDecodeWeightsZeroKeepsChosenInstance(t *testing.T) {
	mk := func() *registry.Registry {
		reg := buildRegistry(t, 32768, "fast-ttft", "slow-ttft")
		inst := reg.Get("fast-ttft")
		// fast-ttft 在 TTFT 上明显更优，但 decode 极慢且队列很长。
		inst.OnRequestEnd(1.0, 50, false)
		inst.OnRequestDecode(1.0, 900, 20)

		slow := reg.Get("slow-ttft")
		slow.OnRequestEnd(1.0, 900, false)
		slow.OnRequestDecode(1.0, 5, 20)
		return reg
	}

	// 权重为 0：TTFT 主导，应选 fast-ttft。
	regA := mk()
	scA := DefaultConfig()
	scA.TieEpsilon = 0 // 关掉随机打散，让结果确定
	sA, err := NewScheduler(scA, regA, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	viewA, _, leaseA, err := sA.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	leaseA.Cancel()
	if viewA.ID != "fast-ttft" {
		t.Errorf("权重为 0 时应由 TTFT 主导选中 fast-ttft，实际 %s", viewA.ID)
	}

	// 开启 TPOT 权重：decode 更快的那一侧应当胜出。
	regB := mk()
	scB := DefaultConfig()
	scB.TieEpsilon = 0
	scB.Weights.TPOT = 1.0
	sB, err := NewScheduler(scB, regB, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	viewB, decB, leaseB, err := sB.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	leaseB.Cancel()
	if viewB.ID != "slow-ttft" {
		t.Errorf("开启 TPOT 权重后应选中 decode 更快的 slow-ttft，实际 %s", viewB.ID)
	}

	// 决策明细里要能看出 TPOT 是被真的读到了（可解释性）。
	found := false
	for _, c := range decB.Candidates {
		if c.TPOTSource == "ewma" && c.TPOTValid {
			found = true
		}
	}
	if !found {
		t.Errorf("决策明细应记录 TPOT 的来源与有效性，实际 %+v", decB.Candidates)
	}
}

// TestDecodeQueueWeightSteersAwayFromBusyDecodeInstance 验证 decode 队列项生效。
//
// 两个实例在 TTFT 上完全相同，只有 decode 队列不同：开启该权重后
// 必须选队列短的那个——这是"避免所有请求挤到同一个热点实例"的最小可验证形态。
func TestDecodeQueueWeightSteersAwayFromBusyDecodeInstance(t *testing.T) {
	mk := func() *registry.Registry {
		reg := buildRegistry(t, 32768, "busy", "idle")
		for _, id := range []string{"busy", "idle"} {
			reg.Get(id).OnRequestEnd(1.0, 200, false)
			reg.Get(id).OnRequestDecode(1.0, 20, 30)
		}
		// 通过 UpdateMetrics 写入 decode 队列（真实链路：M5 采集 → M4）。
		reg.Get("busy").UpdateMetrics(registry.BackendMetrics{
			DecodeQueue: registry.Some(int64(15)),
		})
		reg.Get("idle").UpdateMetrics(registry.BackendMetrics{
			DecodeQueue: registry.Some(int64(0)),
		})
		return reg
	}

	reg := mk()
	sc := DefaultConfig()
	sc.TieEpsilon = 0
	sc.Weights.DecodeQueue = 1.0
	s, err := NewScheduler(sc, reg, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	view, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	lease.Cancel()
	if view.ID != "idle" {
		t.Errorf("decode 队列权重开启后应选中队列更短的 idle，实际 %s", view.ID)
	}

	var busyBreak *ScoreBreakdown
	for i := range dec.Candidates {
		if dec.Candidates[i].InstanceID == "busy" {
			busyBreak = &dec.Candidates[i]
		}
	}
	if busyBreak == nil {
		t.Fatal("决策明细应包含 busy 候选")
	}
	if !busyBreak.DecodeQueueValid || busyBreak.RawDecodeQueue != 15 {
		t.Errorf("decode 队列原始值应被记录，实际 %+v", busyBreak)
	}
}

// ------------------------------------------------------------------
// 信号缺失语义：缺失必须按"不确定"处理，绝不当成 0 / 最优
// ------------------------------------------------------------------

// TestMissingDecodeSignalsAreUncertainNotZero 是本轮最关键的一条语义测试。
//
// 用户明确要求：信号不可得时标记为无效并按不确定处理，**绝不清零**。
// 清零会让该实例被误判成"decode 最空闲/最快"，从而吸引全部流量。
//
// 断言两条：
//  1. Norm 取 0.5（中间值），既不是 0（当空闲）也不是 1（当满载）；
//  2. Valid 位为 false，调用方与日志都能看出"这是未知"。
func TestMissingDecodeSignalsAreUncertainNotZero(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newTestScheduler(t, reg, 100)

	views := reg.Instances("m1")
	stats := reg.Stats("m1") // 集群里没有任何 TPOT 样本 → MedianTPOTMS 为 0

	b := s.score(views[0], 100, stats, DefaultWeights(), nil)

	if b.TPOTNorm != 0.5 {
		t.Errorf("TPOT 缺失时必须按不确定处理（0.5），实际 %v", b.TPOTNorm)
	}
	if b.DecodeQueueNorm != 0.5 {
		t.Errorf("decode 队列缺失时必须按不确定处理（0.5），实际 %v", b.DecodeQueueNorm)
	}
	if b.DecodeTokensNorm != 0.5 {
		t.Errorf("生成 Token 数缺失时必须按不确定处理（0.5），实际 %v", b.DecodeTokensNorm)
	}
	if b.LongRequestNorm != 0.5 {
		t.Errorf("长请求占比缺失时必须按不确定处理（0.5），实际 %v", b.LongRequestNorm)
	}
	if b.TPOTValid || b.DecodeQueueValid || b.DecodeTokensValid || b.LongRequestValid {
		t.Errorf("缺失的信号必须标记为无效: %+v", b)
	}
	if b.TPOTSource != "none" {
		t.Errorf("没有任何 TPOT 来源时应记为 none，实际 %q", b.TPOTSource)
	}
}

// TestMissingDecodeSignalsDoNotWinOverKnownGood 验证"未知"不会击败"已知的好"。
//
// 场景：一个实例的 decode 信号完全缺失，另一个有真实的、极好的读数。
// 权重开启时，**已知的好**必须胜出。若缺失被当成 0，缺失的那个会赢——
// 那正是"清零吸引全部流量"的失稳形态。
func TestMissingDecodeSignalsDoNotWinOverKnownGood(t *testing.T) {
	reg := buildRegistry(t, 32768, "unknown", "known")
	for _, id := range []string{"unknown", "known"} {
		reg.Get(id).OnRequestEnd(1.0, 200, false)
	}
	// known：decode 队列为 0，TPOT 10ms（可见地好）。
	reg.Get("known").UpdateMetrics(registry.BackendMetrics{
		DecodeQueue: registry.Some(int64(0)),
	})
	reg.Get("known").OnRequestDecode(1.0, 10, 30)
	// unknown：不写任何 decode 信号。

	sc := DefaultConfig()
	sc.TieEpsilon = 0
	sc.Weights.DecodeQueue = 1.0
	s, err := NewScheduler(sc, reg, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	view, _, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	lease.Cancel()
	if view.ID != "known" {
		t.Errorf("已知 decode 队列为 0 的实例应胜过信号缺失的实例，实际选中 %s", view.ID)
	}
}

// TestNewInstanceUsesClusterMedianTPOTNotZero 验证冷启动不偏置。
//
// 一个还没有任何 decode 样本的实例，若把它的 TPOT 当作 0 参与打分，
// 它会被读成"每 Token 零耗时"（无限快）从而吸走全部长输出请求。
// 正确做法是用集群中位数给它一个起点——与 TTFT 侧的处理完全一致。
func TestNewInstanceUsesClusterMedianTPOTNotZero(t *testing.T) {
	reg := buildRegistry(t, 32768, "warm", "cold")
	reg.Get("warm").OnRequestDecode(1.0, 40, 30)
	// cold 没有任何 decode 样本。

	views := reg.Instances("m1")
	stats := reg.Stats("m1")
	if stats.MedianTPOTMS != 40 {
		t.Fatalf("集群 TPOT 中位数应来自唯一有样本的实例（40），实际 %v", stats.MedianTPOTMS)
	}

	s := newTestScheduler(t, reg, 100)
	var coldBreak *ScoreBreakdown
	for _, v := range views {
		b := s.score(v, 100, stats, DefaultWeights(), nil)
		if v.ID == "cold" {
			cp := b
			coldBreak = &cp
		}
	}
	if coldBreak == nil {
		t.Fatal("应能对 cold 打分")
	}
	if coldBreak.TPOTSource != "cluster" {
		t.Errorf("无样本实例应回退到集群中位数，实际来源 %q", coldBreak.TPOTSource)
	}
	if coldBreak.RawTPOTMS != 40 {
		t.Errorf("回退值应为集群中位数 40，实际 %v", coldBreak.RawTPOTMS)
	}
	// 归一化后不得是 0（那样等于"无限快"）。
	if coldBreak.TPOTNorm <= 0 {
		t.Errorf("冷启动实例的 TPOT 归一化值不得为 0，实际 %v", coldBreak.TPOTNorm)
	}
}

// TestStaleTPOTFallsBackToClusterMedian 验证陈旧的 TPOT 样本会被拉回基准。
//
// 与 TTFT 的 applyStalenessDecay 同源问题：一个很久没被采样的实例，
// 它的 EWMA 停在过去的观测上；把它当当前速度会让倾斜自我强化。
func TestStaleTPOTFallsBackToClusterMedian(t *testing.T) {
	reg := buildRegistry(t, 32768, "stale")
	inst := reg.Get("stale")
	inst.OnRequestDecode(1.0, 5, 30) // 一个很漂亮的旧观测
	inst.SetLastDecodeSampleAtForTest(time.Now().Add(-time.Minute))

	stats := registry.ClusterStats{MedianTPOTMS: 100}
	s := newTestScheduler(t, reg, 100)
	b := s.score(reg.Instances("m1")[0], 100, stats, DefaultWeights(), nil)

	if b.RawTPOTMS != 100 {
		t.Errorf("超过陈旧上限后应完全回退到集群中位数 100，实际 %v", b.RawTPOTMS)
	}
}

// TestValidateRejectsNegativeDecodeWeights 验证新权重同样受非负校验保护。
func TestValidateRejectsNegativeDecodeWeights(t *testing.T) {
	for _, mutate := range []func(*Weights){
		func(w *Weights) { w.TPOT = -0.1 },
		func(w *Weights) { w.DecodeQueue = -0.1 },
		func(w *Weights) { w.DecodeTokens = -0.1 },
		func(w *Weights) { w.LongRequest = -0.1 },
	} {
		w := DefaultWeights()
		mutate(&w)
		if err := w.Validate(); err == nil {
			t.Errorf("负权重必须被拒绝，实际通过: %+v", w)
		}
	}
}

// TestDefaultConfigDecodeNormalizers 锁定新增归一化参数的默认值。
func TestDefaultConfigDecodeNormalizers(t *testing.T) {
	c := DefaultConfig()
	if c.TPOTNormalizeMS != 50 {
		t.Errorf("TPOT 归一化上界默认应为 50ms，实际 %v", c.TPOTNormalizeMS)
	}
	if c.DecodeQueueNormalize != 16 {
		t.Errorf("decode 队列归一化上界默认应为 16，实际 %v", c.DecodeQueueNormalize)
	}
	if c.DecodeTokensNormalize != 2048 {
		t.Errorf("生成 Token 数归一化上界默认应为 2048，实际 %v", c.DecodeTokensNormalize)
	}

	// 非法值兜底。
	sc := Config{Weights: DefaultWeights()}
	s, err := NewScheduler(sc, nil, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	if s.cfg.TPOTNormalizeMS != 50 || s.cfg.DecodeQueueNormalize != 16 || s.cfg.DecodeTokensNormalize != 2048 {
		t.Errorf("非法归一化上界应回落默认值，实际 %+v", s.cfg)
	}
}
