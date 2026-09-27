package registry

import (
	"math"
	"sync"
	"testing"
	"time"
)

// ---- 剩余 Token 工作量（WorkTicket）----
//
// 这一组测试对应本次升级的第一项要求的最后一条：
// **请求完成或断开时立即扣除（断开也要扣——否则会永久高估）**。
// 与 Lease 一样，"乐观计数必须配对释放"这件事只能靠测试守住。

// TestWorkTicketInflightLifecycle 锁定工作量的基本生命周期：
// 登记 → 进度下降 → 释放归零。
func TestWorkTicketInflightLifecycle(t *testing.T) {
	inst := &Instance{ID: "e1", Model: "m1", URL: "http://x", MaxCtx: 4096}
	inst.instantTPOTAlpha = 0.5
	inst.tpotWindow = 8

	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("初始工作量应为 0，实际 %d", got)
	}

	ticket := inst.BeginWork(1000)
	if got := inst.TokensInflight(); got != 1000 {
		t.Fatalf("登记后工作量应为 1000，实际 %d", got)
	}

	// 首 Token 到达：进入 decode 阶段。
	ticket.StartDecode()
	if got := inst.ActiveDecode(); got != 1 {
		t.Fatalf("首 Token 后活跃解码数应为 1，实际 %d", got)
	}

	// 进度推进：剩余量随之下调（幂等语义：传的是**绝对**已生成量）。
	ticket.Advance(200)
	if got := inst.TokensInflight(); got != 800 {
		t.Fatalf("推进 200 后剩余量应为 800，实际 %d", got)
	}
	ticket.Advance(500)
	if got := inst.TokensInflight(); got != 500 {
		t.Fatalf("推进到 500 后剩余量应为 500，实际 %d", got)
	}

	ticket.Finish()
	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("释放后工作量必须归零，实际 %d", got)
	}
	if got := inst.ActiveDecode(); got != 0 {
		t.Fatalf("释放后活跃解码数必须归零，实际 %d", got)
	}
}

// TestWorkTicketDisconnectReleasesInflight 是"断开扣除"的核心断言。
//
// 场景：一个长请求已经开始解码、进度推进到一半，然后客户端断开。
// 断开路径调用 Finish 之后，实例的 tokens_inflight 与活跃解码数
// **必须立即回落**。
//
// 不扣的后果不是"数字不准"这么轻：tokens_inflight 会永久保留这个请求
// 的预计输出量，实例越来越"像过载"，最终被三级过载门长期剔除——
// 而它其实是健康的、甚至已经空闲。用户按一次停止按钮就能让一个后端
// 逐渐退出服务，这是自我维持的降级。
func TestWorkTicketDisconnectReleasesInflight(t *testing.T) {
	inst := &Instance{ID: "e1", Model: "m1", URL: "http://x", MaxCtx: 4096}
	inst.instantTPOTAlpha = 0.5
	inst.tpotWindow = 8

	ticket := inst.BeginWork(4096)
	ticket.StartDecode()
	ticket.Advance(512)
	if got := inst.TokensInflight(); got != 3584 {
		t.Fatalf("断开前剩余量应为 3584，实际 %d", got)
	}

	// 客户端断开：与正常结束走同一个释放入口。
	ticket.Finish()

	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("断开后 tokens_inflight 必须立即归零，实际 %d", got)
	}
	if got := inst.ActiveDecode(); got != 0 {
		t.Fatalf("断开后活跃解码数必须立即归零，实际 %d", got)
	}
	// 再释放一次不得把计数减成负数。
	ticket.Finish()
	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("重复释放不得产生负数，实际 %d", got)
	}
}

// TestWorkTicketFinishBeforeDecodeStillReleases 覆盖"还没收到首 Token
// 就失败/断开"的路径：那时活跃解码数不该被扣（它从来没加上过），
// 但工作量必须归还。
func TestWorkTicketFinishBeforeDecodeStillReleases(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.tpotWindow = 4

	ticket := inst.BeginWork(800)
	ticket.Finish()

	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("未进入 decode 的请求释放后工作量必须归零，实际 %d", got)
	}
	if got := inst.ActiveDecode(); got != 0 {
		t.Fatalf("未进入 decode 的请求释放后活跃解码数必须仍为 0，实际 %d", got)
	}
}

// TestWorkTicketProgressRegressionIgnored 锁定"进度不得回退"。
//
// 负增量会算出负的区间 TPOT，而负 TPOT 会被读成"这个实例解码最快"，
// 从而把它优先选中——一个由上报抖动引发的错误决策。
func TestWorkTicketProgressRegressionIgnored(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.tpotWindow = 4

	ticket := inst.BeginWork(1000)
	ticket.StartDecode()
	ticket.Advance(400)
	ticket.Advance(100) // 回退：必须被忽略

	if got := inst.TokensInflight(); got != 600 {
		t.Fatalf("回退的进度不得改变剩余量，期望 600，实际 %d", got)
	}
	if got := ticket.Generated(); got != 400 {
		t.Fatalf("回退的进度不得改变已生成量，期望 400，实际 %d", got)
	}
}

// TestWorkTicketUpdatesInstantTPOTDuringStream 是"流式实时更新瞬时 TPOT"的断言。
//
// 关键点：样本在**请求进行中**就产生了，而不是等到请求结束。
// 这正是本次升级要解决的问题——EWMA TPOT 只在请求结束后更新，
// 对 256 Token 的长请求反应太慢。
func TestWorkTicketUpdatesInstantTPOTDuringStream(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.instantTPOTAlpha = 1.0 // 本测试只关心"有没有更新"，不做平滑断言
	inst.tpotWindow = 4

	if _, ok := inst.InstantTPOTMS(); ok {
		t.Fatal("初始不应有瞬时 TPOT 样本")
	}

	ticket := inst.BeginWork(1000)
	ticket.StartDecode()

	// 三个进度窗口，每窗口约 10ms / 10 块 → raw ≈ 1ms/块。
	for i := int64(1); i <= 3; i++ {
		time.Sleep(10 * time.Millisecond)
		ticket.Advance(i * 10)
	}

	tpot, ok := inst.InstantTPOTMS()
	if !ok {
		t.Fatal("请求进行中就应该产生瞬时 TPOT 样本，实际没有")
	}
	if tpot <= 0 {
		t.Fatalf("瞬时 TPOT 必须为正，实际 %v", tpot)
	}

	sig := inst.Snapshot().Signals
	if sig.InstantTPOTSamples != 3 {
		t.Errorf("三个进度窗口应产生 3 个样本，实际 %d", sig.InstantTPOTSamples)
	}
	// 与"只在请求结束后更新"的 EWMA 严格区分：后者此时仍然是空的。
	if sig.EWMATPOTSamples != 0 {
		t.Errorf("瞬时观测不得写进请求结束才更新的 EWMA TPOT，实际样本数 %d", sig.EWMATPOTSamples)
	}
	if sig.InstantTPOTAt.IsZero() {
		t.Error("必须记录瞬时 TPOT 的时刻，否则新鲜度无法判断")
	}
	// 窗口长度受配置限制，不能无限增长。
	if len(sig.RecentTPOTMS) > 4 {
		t.Errorf("TPOT 观测窗口不得超过配置长度 4，实际 %d", len(sig.RecentTPOTMS))
	}
}

// TestWorkTicketSmoothesInstantTPOT 锁定瞬时 TPOT 的平滑口径：
// 首个样本直接作为初值，之后按 alpha 加权。
func TestWorkTicketSmoothesInstantTPOT(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.instantTPOTAlpha = 0.5
	inst.tpotWindow = 8

	ticket := inst.BeginWork(1000)
	ticket.StartDecode()

	time.Sleep(20 * time.Millisecond)
	ticket.Advance(10) // 首个窗口：raw = 20ms/10块 = 2ms/块
	first, ok := inst.InstantTPOTMS()
	if !ok {
		t.Fatal("应产生首个瞬时 TPOT 样本")
	}
	if got := inst.Snapshot().Signals.InstantTPOTMS; got != first {
		t.Fatalf("首个样本应直接作为初值，期望 %v，实际 %v", first, got)
	}

	time.Sleep(40 * time.Millisecond)
	ticket.Advance(20) // 第二个窗口：raw ≈ 4ms/块
	second, _ := inst.InstantTPOTMS()
	if second <= first {
		t.Fatalf("解码变慢后瞬时 TPOT 应变大：先 %v，后 %v", first, second)
	}
	// 平滑：结果必须落在两个原始值之间（而不是直接等于第二个）。
	if second >= 4 {
		t.Errorf("alpha=0.5 时结果应介于 2 与 4 之间，实际 %v", second)
	}
}

// TestConcurrentWorkTicketsBalanceToZero 验证并发下的配对正确性。
//
// 用户明确要求"Token 预占/释放在并发下必须正确"。这里用大量并发
// 登记/推进/释放，断言最终严格回到 0——任何一条路径漏配对都会
// 让这个断言失败。
func TestConcurrentWorkTicketsBalanceToZero(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.instantTPOTAlpha = 0.3
	inst.tpotWindow = 8

	const goroutines = 64
	var wg sync.WaitGroup
	wg.Add(goroutines)
	for i := 0; i < goroutines; i++ {
		go func(n int) {
			defer wg.Done()
			ticket := inst.BeginWork(256)
			ticket.StartDecode()
			ticket.Advance(64)
			ticket.Advance(128)
			ticket.Finish()
		}(i)
	}
	wg.Wait()

	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("并发登记与释放必须严格配平，实际残留 %d", got)
	}
	if got := inst.ActiveDecode(); got != 0 {
		t.Fatalf("并发首 Token 与释放必须严格配平，实际残留 %d", got)
	}
}

// TestBeginWorkNegativeClamped 锁定"负数按 0 处理"。
//
// 负数工作量会把 tokens_inflight 拉低，让本该被判定为过载的实例
// 看起来更空闲，方向是危险的。
func TestBeginWorkNegativeClamped(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.tpotWindow = 4
	ticket := inst.BeginWork(-500)
	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("负数工作量必须按 0 处理，实际 %d", got)
	}
	if got := ticket.Outstanding(); got != 0 {
		t.Fatalf("凭据里的剩余量也必须为 0，实际 %d", got)
	}
	ticket.Finish()
	if got := inst.TokensInflight(); got != 0 {
		t.Fatalf("释放后不得变成负数，实际 %d", got)
	}
}

// TestSnapshotCopiesTPOTWindow 锁定快照的深拷贝语义。
//
// RecentTPOTMS 是切片：浅拷贝会让快照与实例共享底层数组，
// 随后的追加会改写调用方手里那份"快照"——而快照的语义是一致性只读。
func TestSnapshotCopiesTPOTWindow(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.instantTPOTAlpha = 1.0
	inst.tpotWindow = 8

	ticket := inst.BeginWork(1000)
	ticket.StartDecode()
	time.Sleep(5 * time.Millisecond)
	ticket.Advance(10)

	snap := inst.Snapshot()
	if len(snap.Signals.RecentTPOTMS) != 1 {
		t.Fatalf("快照应包含 1 个窗口观测，实际 %d", len(snap.Signals.RecentTPOTMS))
	}
	before := snap.Signals.RecentTPOTMS[0]

	time.Sleep(5 * time.Millisecond)
	ticket.Advance(20)

	if len(snap.Signals.RecentTPOTMS) != 1 || snap.Signals.RecentTPOTMS[0] != before {
		t.Fatalf("快照必须与实例的窗口切片隔离，实际 %v", snap.Signals.RecentTPOTMS)
	}
	if len(inst.Snapshot().Signals.RecentTPOTMS) != 2 {
		t.Fatalf("实例本身应记录 2 个窗口观测，实际 %d",
			len(inst.Snapshot().Signals.RecentTPOTMS))
	}
}

// TestOnPrefillSampleConvention 锁定 prefill 样本的平滑口径与无效输入语义。
func TestOnPrefillSampleConvention(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}

	// 无效输入：不产生样本。这与 OnRequestEnd / OnRequestDecode 的规则一致。
	inst.OnPrefillSample(0.5, 0, 100)
	inst.OnPrefillSample(0.5, 200, 0)
	if got := inst.Snapshot().Signals.PrefillSamples; got != 0 {
		t.Fatalf("无效输入不得产生 prefill 样本，实际 %d", got)
	}

	// 首个样本直接作为初值：200ms / 100 tokens = 2ms/token。
	inst.OnPrefillSample(0.5, 200, 100)
	sig := inst.Snapshot().Signals
	if sig.PrefillSamples != 1 {
		t.Fatalf("样本数应为 1，实际 %d", sig.PrefillSamples)
	}
	if sig.EWMAPrefillMSPerToken != 2 {
		t.Fatalf("首个样本应直接作为初值 2ms/token，实际 %v", sig.EWMAPrefillMSPerToken)
	}
	if sig.LastPrefillSampleAt.IsZero() {
		t.Error("必须记录 prefill 样本时刻：它的新鲜度必须与 TTFT / TPOT 分开判断")
	}

	// 第二个样本：alpha=0.5 → (2 + 400/100) / 2 = 3。
	inst.OnPrefillSample(0.5, 400, 100)
	if got := inst.Snapshot().Signals.EWMAPrefillMSPerToken; got != 3 {
		t.Fatalf("alpha=0.5 时第二个样本应为 3，实际 %v", got)
	}

	// 非法 alpha 与其余路径使用同一个兜底值 0.2。
	inst2 := &Instance{ID: "e2"}
	inst2.OnPrefillSample(0, 100, 100) // 初值 1
	inst2.OnPrefillSample(0, 200, 100) // 兜底 0.2 → 1*0.8 + 2*0.2 = 1.2
	if got := inst2.Snapshot().Signals.EWMAPrefillMSPerToken; math.Abs(got-1.2) > 1e-9 {
		t.Errorf("非法 alpha 应兜底为 0.2，期望 1.2，实际 %v", got)
	}
}

// TestMarkMetricsStaleKeepsWorkloadSignals 锁定"采集失败不影响请求路径信号"。
//
// 本机 Mock 环境下 /metrics 整条链路是失效的（model_name 标签对不上，
// 每条样本都被筛掉）。这一条测试记录的正是"后端指标全丢时，
// 请求路径的 token 工作量信号依然完好"——它是本次升级能在该环境下
// 生效的前提。
func TestMarkMetricsStaleKeepsWorkloadSignals(t *testing.T) {
	inst := &Instance{ID: "e1", MaxCtx: 4096}
	inst.instantTPOTAlpha = 1.0
	inst.tpotWindow = 4

	ticket := inst.BeginWork(1024)
	ticket.StartDecode()
	time.Sleep(5 * time.Millisecond)
	ticket.Advance(64)
	inst.OnPrefillSample(0.5, 300, 100)

	before := inst.Snapshot().Signals
	inst.MarkMetricsStale("mock 标签不匹配")

	after := inst.Snapshot().Signals
	if after.TokensInflight != before.TokensInflight || after.TokensInflight != 960 {
		t.Errorf("采集失败不得清零 tokens_inflight：前 %d，后 %d",
			before.TokensInflight, after.TokensInflight)
	}
	if after.ActiveDecode != 1 {
		t.Errorf("采集失败不得清零活跃解码数，实际 %d", after.ActiveDecode)
	}
	if after.InstantTPOTSamples == 0 {
		t.Error("采集失败不得清掉请求路径的瞬时 TPOT 样本")
	}
	if after.PrefillSamples == 0 {
		t.Error("采集失败不得清掉请求路径的 prefill 样本")
	}
}
