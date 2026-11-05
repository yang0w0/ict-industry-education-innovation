package api

// D 级（**会杀进程**）：`StatsCollector.tpotWindow` 的并发写。
//
// 缺陷形态（实测，不是推演）：一次真机对照轮次里网关以
//
//	fatal error: concurrent map writes
//	  internal/api/observability.go  ← observeDecode
//	  ← publishDecodeObservation ← pipeStream
//
// 直接退出，随后该轮 240/240 请求全部连接失败（`src-opt` 侧记录）。
//
// 成因：`observeDecode` 在**请求 goroutine** 上写 `tpotWindow`，而采集
// goroutine 每 `metrics.stats_interval_ms` 在 `flushDecodeTPOTQuantiles`
// 里 range 同一张表——两边都没有锁（`decodeMu` 只覆盖 `lastDecode` /
// `lastDecodeAt`）。`fatal error` 是**不可恢复**的：`recover()` 拦不住，
// 只能靠同步原语。
//
// 本文件是它的回归测试。为什么必须是**并发压测**而不是单测断言：
// 该缺陷在单线程下永远不出现，而本机 `-race` 不可用（需要 cgo），
// 所以"跑一次没崩"不构成证据——必须让多个请求 goroutine 与采集
// goroutine **真的同时**访问同一张表，并且断言数据完整（不只是"没崩"）。
//
// 变异验证（本文件的判据来自实测，不是推测）：把 `observeDecode` 与
// `flushDecodeTPOTQuantiles` 的 `tpotMu` 去掉后重跑本用例，进程立刻以
// `fatal error: concurrent map writes` 退出（用例随之失败）；加回锁后
// 稳定通过。这条"去掉锁就必崩"的性质就是本用例的牙齿。

import (
	"fmt"
	"sync"
	"testing"
	"time"

	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/routing"
)

// tpotWindowInventory 在锁内清点窗口数与样本数（测试自用的只读视图）。
//
// 它**必须持锁**：否则清点动作本身就会与采集/请求 goroutine 撞车，
// 于是"验证修复的代码"变成"制造同一个崩溃的代码"。
func tpotWindowInventory(c *StatsCollector) (windows, samples int) {
	c.tpotMu.Lock()
	defer c.tpotMu.Unlock()
	for _, w := range c.tpotWindow {
		windows++
		n := w.next
		if w.filled {
			n = len(w.values)
		}
		samples += n
	}
	return windows, samples
}

// TestDecodeTPOTWindowConcurrentWritersAndFlusher 让多个请求 goroutine
// 与采集 goroutine 同时打同一张 `tpotWindow`。
//
// 形态刻意选成"每个 writer 写**互不相同的键**"：并发**插入**（mapassign）
// 是 `concurrent map writes` 最容易命中的路径；若都写同一个键，多半只是
// 同一个 bucket 上反复赋值，反而不容易触发运行时检查。
func TestDecodeTPOTWindowConcurrentWritersAndFlusher(t *testing.T) {
	s, _ := queueTestServer(t, &probeAdapter{}, func(qc *routing.QueueConfig) {
		qc.Enabled = false
	}, nil)
	m := metrics.New()
	s.EnableMetrics(m)
	c := NewStatsCollector(s, nil, time.Hour)

	const (
		writers     = 8
		perWriter   = 500
		wantWindows = writers * perWriter
	)

	stop := make(chan struct{})
	var flusher sync.WaitGroup
	flusher.Add(1)
	go func() {
		defer flusher.Done()
		for {
			select {
			case <-stop:
				return
			default:
				// 与生产同一路径：range 整张表 + 算分位数 + 写 Gauge。
				c.flushDecodeTPOTQuantiles(m)
			}
		}
	}()

	var wg sync.WaitGroup
	for i := 0; i < writers; i++ {
		wg.Add(1)
		go func(w int) {
			defer wg.Done()
			for j := 0; j < perWriter; j++ {
				c.observeDecode(m, "llama-9101", fmt.Sprintf("model-%d-%d", w, j), "medium",
					DecodeObservation{
						CompletionTokens: 64,
						DecodeMS:         1280,
						TPOTPureMS:       20,
						Valid:            true,
						Reason:           metrics.DecodeReasonOK,
					})
			}
		}(i)
	}
	wg.Wait()
	close(stop)
	flusher.Wait()

	// 不只看"没崩"：并发写入必须**一个样本都不丢**。
	// 丢样本是这张表最隐蔽的失效形态——分位数照样算得出来，
	// 只是它算的是一部分流量（P95/P99 会凭空偏移）。
	windows, samples := tpotWindowInventory(c)
	if windows != wantWindows {
		t.Fatalf("并发写入丢失窗口：期望 %d 个，实际 %d 个", wantWindows, windows)
	}
	if samples != wantWindows {
		t.Fatalf("并发写入丢失样本：期望 %d 个，实际 %d 个", wantWindows, samples)
	}

	// 分位数在并发写入之后仍然可算且取值正确。
	// 撕裂的环形缓冲会给出 NaN/Inf 或错误的数，因此这一步是"数据没被写坏"
	// 的判据，而不只是"没崩"。
	//
	// 单位提醒：窗口里存的是**秒**（`observeDecode` 做 `TPOTPureMS / 1000`），
	// 因此 20ms/token 在窗口里是 0.02。
	c.flushDecodeTPOTQuantiles(m)
	if got := tpotQuantileOf(t, c, "model-0-0", "medium", 0.95); got != 0.02 {
		t.Fatalf("窗口 model-0-0 的 P95 应为 0.02 秒（全部样本同值 20ms），实际 %v", got)
	}
}

// tpotQuantileOf 在锁内按 {模型 × 档位} 取分位数（测试自用的只读视图）。
func tpotQuantileOf(t *testing.T, c *StatsCollector, model, class string, q float64) float64 {
	t.Helper()
	c.tpotMu.Lock()
	defer c.tpotMu.Unlock()
	w := c.tpotWindow[model+"\x00"+class]
	if w == nil {
		t.Fatalf("窗口 %s|%s 不存在", model, class)
	}
	v, ok := w.quantile(q)
	if !ok {
		t.Fatalf("窗口 %s|%s 应当有样本", model, class)
	}
	return v
}

// TestDecodeTPOTWindowSingleWriterKeepsValues 锁定"锁没有改变写入语义"。
//
// 加锁最容易引入的副作用是"样本被写丢/写重"，因此这里用单 goroutine
// 的确定性场景把窗口语义钉住：512 容量的环形窗口写满后滚动，
// `next` / `filled` 的既有语义一字未改。
func TestDecodeTPOTWindowSingleWriterKeepsValues(t *testing.T) {
	s, _ := queueTestServer(t, &probeAdapter{}, func(qc *routing.QueueConfig) {
		qc.Enabled = false
	}, nil)
	m := metrics.New()
	s.EnableMetrics(m)
	c := NewStatsCollector(s, nil, time.Hour)

	for i := 0; i < tpotSampleWindow+8; i++ {
		c.observeDecode(m, "b", "m", "medium", DecodeObservation{
			Valid: true, TPOTPureMS: float64(i + 1), Reason: metrics.DecodeReasonOK,
		})
	}
	windows, samples := tpotWindowInventory(c)
	if windows != 1 {
		t.Fatalf("只有一个 {模型 × 档位} 键时应当只有一个窗口，实际 %d", windows)
	}
	if samples != tpotSampleWindow {
		t.Fatalf("环形窗口写满后应保持 %d 个样本，实际 %d", tpotSampleWindow, samples)
	}
	// 无效观测**不得**进窗口（冻结 §1 禁令，与加锁无关的既有语义）。
	c.observeDecode(m, "b", "m", "medium", DecodeObservation{Valid: false, Reason: metrics.DecodeReasonNoLastToken})
	c.observeDecode(m, "b", "m", "medium", DecodeObservation{Valid: true, TPOTPureMS: 0, Reason: metrics.DecodeReasonOK})
	if _, got := tpotWindowInventory(c); got != tpotSampleWindow {
		t.Fatalf("无效观测或 0 值不得进窗口，实际样本数 %d", got)
	}
}
