package api

// D8：`routecache_capacity_release_wakeups_total` 的生产者测试。
//
// 缺陷形态（改动前）：M2 侧家族与写入方法都在、M7 侧 `QueueStats.ReleaseWakeups`
// 也一直在数，但**没有任何调用点**把两者接起来。后果是两次队列饱和压测之后
// `/metrics` 里连一条序列都没有——"合并唤醒有没有生效"这条可证伪的验收条件
// 没有数据可读，而读到空白的人只能得出"大概没问题"。
//
// 本文件断言的是 M11 的**透传**契约（`syncCapacityReleaseWakeups`）：
//
//	① 还没有唤醒时**没有序列**（不是"一条 0"）——与 M2 家族"按需建序列"一致
//	② 真的唤醒一次 ⇒ 指标出现且非零
//	③ 指标值必须与 M7 的**数据源** `QueueStats.ReleaseWakeups` 逐项相等
//	   （这一条是"不许自己另数一遍"的机器判据：M11 只做差分透传）
//	④ 重复同步不得重复累加（累计量必须做差分，直接 Add 会指数膨胀）
//
// 队列**未启用**时不写任何序列：这一层没在工作，写一组 0 会读成
// "队列开着且零唤醒"（与 `queueSnapshot` 在未启用时返回 enabled=false 同源）。

import (
	"net/http"
	"testing"
	"time"

	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/routing"
)

// releaseWakeupFamily 是 M2 的家族全名（Namespace + 家族名）。
const releaseWakeupFamily = "routecache_capacity_release_wakeups_total"

// releaseWakeupValue 返回某个 `(lane, coalesced)` 序列的值与**是否存在**。
//
// 与既有 `counterValue` 的区别只有一处，但这一处正是本测试要点：
// 它把"序列不存在"与"序列存在且为 0"分开。M2 的 CounterVec 是**按需建序列**的，
// 所以"没有序列"= 一次都没发生过，"有序列且为 0"= 发生过但被差分成 0（不可能）。
func releaseWakeupValue(t *testing.T, m *metrics.Metrics, lane string, coalesced bool) (float64, bool) {
	t.Helper()
	c := "false"
	if coalesced {
		c = "true"
	}
	families, err := m.Registry().Gather()
	if err != nil {
		t.Fatalf("Gather 失败: %v", err)
	}
	for _, f := range families {
		if f.GetName() != releaseWakeupFamily {
			continue
		}
		for _, metric := range f.GetMetric() {
			var gotLane, gotCoalesced string
			for _, lp := range metric.GetLabel() {
				switch lp.GetName() {
				case "lane":
					gotLane = lp.GetValue()
				case "coalesced":
					gotCoalesced = lp.GetValue()
				}
			}
			if gotLane == lane && gotCoalesced == c {
				return metric.GetCounter().GetValue(), true
			}
		}
	}
	return 0, false
}

// releaseWakeupFromQueue 从 M7 的数据源读出某个 `(lane, coalesced)` 的累计值。
func releaseWakeupFromQueue(st routing.QueueStats, lane routing.QueryLane, coalesced bool) int64 {
	return st.ReleaseWakeups[routing.ReleaseWakeupKey(lane, coalesced)]
}

// wakeupTestServer 构造"队列启用 + 指标启用 + 采集器已挂接"的接入层。
func wakeupTestServer(t *testing.T) (*Server, *metrics.Metrics, *StatsCollector) {
	t.Helper()
	s, reg := queueTestServer(t, &probeAdapter{}, func(qc *routing.QueueConfig) {
		qc.Enabled = true
		qc.ShortCapacity = 8
		qc.LongCapacity = 8
		qc.MaxWaitMS = 3000
		// 兜底节拍拉长：确保这次放行**来自容量释放事件**，
		// 而不是恰好被 50ms 的轮询节拍撞上（否则测不到唤醒本身）。
		qc.RetryIntervalMS = 600
	}, nil)
	m := metrics.New()
	s.EnableMetrics(m)
	c := NewStatsCollector(s, reg, time.Hour)
	// 不跑 Run：手动 sync，让断言与同步点一一对应（消除时序不确定性）。
	return s, m, c
}

// TestCapacityReleaseWakeupProducerPublishesRealWakeups 是 D8 的主验收。
func TestCapacityReleaseWakeupProducerPublishesRealWakeups(t *testing.T) {
	s, m, c := wakeupTestServer(t)
	queue := s.Scheduler().Queue()
	if queue == nil || !queue.Enabled() {
		t.Fatal("测试构造有误：队列应当是启用的")
	}

	// ① 队列启用、但还没有任何唤醒 ⇒ 家族里**没有序列**。
	c.sync()
	if v, ok := releaseWakeupValue(t, m, metrics.ReleaseLaneShort, false); ok {
		t.Fatalf("还没有发生唤醒时不应出现序列，实际 short|false=%v", v)
	}

	// ② 占满两个实例的名额（queueTestServer 的并发上限是 1）。
	sched := s.Scheduler()
	var leases []*routing.Lease
	for i := 0; i < 4; i++ {
		_, _, lease, err := sched.Pick("m1", []byte(chatBody))
		if err != nil {
			break
		}
		if lease != nil {
			leases = append(leases, lease)
			t.Cleanup(lease.Cancel)
		}
	}
	if len(leases) == 0 {
		t.Fatal("未能占住任何名额（测试构造有误）")
	}

	// ③ 一个真实请求进入等待队列：它必然拿不到名额。
	done := make(chan *httptestRecorder, 1)
	go func() { done <- doChatRec(s, chatBody) }()

	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) && queue.Depth(routing.LaneShort) == 0 {
		time.Sleep(2 * time.Millisecond)
	}
	if queue.Depth(routing.LaneShort) == 0 {
		t.Fatal("请求应当进入等待队列（没有等待者就不会产生唤醒）")
	}

	// ④ 归还一个名额：M7 的 `releaseReservation` 在**出锁之后**发布容量释放
	//    事件，队列循环消费它并对等待者做定向放行 ⇒ 唤醒计数 +1。
	leases[0].Cancel()

	select {
	case got := <-done:
		if got.Code != http.StatusOK {
			t.Fatalf("被唤醒的等待者应当成功返回 200，实际 %d：%s", got.Code, got.Body)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("容量释放之后等待者没有被唤醒（定向唤醒链路断了）")
	}

	// ⑤ 采集侧同步一次 ⇒ 差值透传。给队列一个稳定的静默窗口。
	time.Sleep(30 * time.Millisecond)
	c.sync()

	total := 0.0
	for _, lane := range metrics.ReleaseLanes {
		for _, coalesced := range []bool{true, false} {
			v, _ := releaseWakeupValue(t, m, lane, coalesced)
			total += v
		}
	}
	if total == 0 {
		t.Fatalf("容量释放唤醒必须被透传成 %s，实际 /metrics 上一条非零序列都没有", releaseWakeupFamily)
	}

	// ⑥ 与 M7 的**数据源**逐项对账：M11 只做透传，不得自己另数一遍。
	st := queue.Stats()
	wantShort := float64(releaseWakeupFromQueue(st, routing.LaneShort, false) +
		releaseWakeupFromQueue(st, routing.LaneShort, true))
	gotShort, _ := releaseWakeupValue(t, m, metrics.ReleaseLaneShort, false)
	gotShortCo, _ := releaseWakeupValue(t, m, metrics.ReleaseLaneShort, true)
	if gotShort+gotShortCo != wantShort {
		t.Fatalf("short 档唤醒必须与 QueueStats.ReleaseWakeups 逐项相等：指标 %v+%v，数据源 %v",
			gotShort, gotShortCo, wantShort)
	}

	// ⑦ 重复同步不得重复累加（累计量必须差分，直接 Add 会指数膨胀）。
	c.sync()
	after, _ := releaseWakeupValue(t, m, metrics.ReleaseLaneShort, false)
	afterCo, _ := releaseWakeupValue(t, m, metrics.ReleaseLaneShort, true)
	if after+afterCo != gotShort+gotShortCo {
		t.Fatalf("重复同步不得重复累加：%v -> %v", gotShort+gotShortCo, after+afterCo)
	}
}

// TestCapacityReleaseWakeupProducerSilentWhenQueueDisabled 锁定"未启用时不写入"。
//
// 与 `TestQueueSnapshotWhenDisabled` 是同一条约定：没有队列时这个家族
// 必须**没有序列**，否则读到一个 0 会得出"队列开着、合并唤醒完美生效"。
func TestCapacityReleaseWakeupProducerSilentWhenQueueDisabled(t *testing.T) {
	s, reg := queueTestServer(t, &probeAdapter{}, func(qc *routing.QueueConfig) {
		qc.Enabled = false
	}, nil)
	m := metrics.New()
	s.EnableMetrics(m)
	c := NewStatsCollector(s, reg, time.Hour)

	c.sync()
	for _, lane := range metrics.ReleaseLanes {
		for _, coalesced := range []bool{true, false} {
			if v, ok := releaseWakeupValue(t, m, lane, coalesced); ok {
				t.Fatalf("队列未启用时不得写入唤醒序列，实际 %s|%v=%v", lane, coalesced, v)
			}
		}
	}
}

// TestCapacityReleaseWakeupLaneMapping 锁定 lane 名在两套命名空间里的对照。
//
// M2 用标签值（`ReleaseLanes` = short/long），M7 用 `QueryLane.String()`。
// 若两者漂移，症状是"一条永远为 0 的序列"，而不是报错——因此用一条
// 直接断言把对照关系钉住。
func TestCapacityReleaseWakeupLaneMapping(t *testing.T) {
	short, ok := releaseLaneOf(metrics.ReleaseLaneShort)
	if !ok || short != routing.LaneShort {
		t.Fatalf("short 档映射错误: %v/%v", short, ok)
	}
	long, ok := releaseLaneOf(metrics.ReleaseLaneLong)
	if !ok || long != routing.LaneLong {
		t.Fatalf("long 档映射错误: %v/%v", long, ok)
	}
	// M7 的第三档（无档位）**不得**被映射到任何 M2 标签值上：
	// M2 的标签枚举是 Grafana 红线，`unspecified` 只能留在 M7 的运行时读数里。
	if _, ok := releaseLaneOf(routing.LaneUnspecified.String()); ok {
		t.Fatal("`unspecified` 档不得映射成 M2 的标签值（标签枚举是 Grafana 红线）")
	}
	// 枚举漂移（改名）时必须是"跳过"，不得兜底到无档位。
	if _, ok := releaseLaneOf("no_such_lane"); ok {
		t.Fatal("未知 lane 不得被接受")
	}
}
