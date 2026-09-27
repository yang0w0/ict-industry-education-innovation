package routing

import (
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ------------------------------------------------------------------
// M9-①：队列 aging（长请求不能永久饿死）
// ------------------------------------------------------------------

// TestQueueAgingGrantsStarvedLongWaiter 锁定老化机制的核心行为。
//
// 放行顺序是"短请求优先 + 长请求保底份额"，而保底份额按**次数**分配、
// 不看等待时长：在"短请求持续到达"的负载下，一个长请求可以一次次被
// 保底额度排在后面。aging 给的是第二条出口——**年龄到了就放它一次**。
//
// 用例刻意构造"保底额度还没攒够"（longCredit < 1）的局面：
// 没有 aging 时这一轮必然放行短请求。
func TestQueueAgingGrantsStarvedLongWaiter(t *testing.T) {
	cfg := DefaultQueueConfig()
	cfg.Enabled = true // 只为了让 NewQueue 起循环；本用例直接调 grantOne
	cfg.AgingMS = 5
	q := NewQueue(cfg)
	defer q.Close()

	// 直接构造两个等待者：长请求"已经等了很久"，短请求刚到。
	old := &queueWaiter{lane: LaneLong, ch: make(chan error, 1),
		enqueuedAt: time.Now().Add(-50 * time.Millisecond)}
	fresh := &queueWaiter{lane: LaneShort, ch: make(chan error, 1), enqueuedAt: time.Now()}
	q.mu.Lock()
	q.long = append(q.long, old)
	q.short = append(q.short, fresh)
	q.longCredit = 0 // 保底额度不足 ⇒ 没有 aging 时短请求必胜
	q.mu.Unlock()

	if !q.grantOne() {
		t.Fatal("应当有可放行的等待者")
	}
	if got := <-old.ch; got != nil {
		t.Fatalf("等待者应被放行（收到 nil），实际 %v", got)
	}
	if q.Depth(LaneLong) != 0 {
		t.Fatal("被放行的长请求必须从长队列里摘掉")
	}
	st := q.Stats()
	if st.AgedGrants != 1 {
		t.Fatalf("因老化放行的次数应为 1，实际 %d", st.AgedGrants)
	}
	if st.LongGranted != 1 || st.ShortGranted != 0 {
		t.Fatalf("本次应放行长请求，实际 long=%d short=%d", st.LongGranted, st.ShortGranted)
	}
	// 老化是一次**透支**：放行后额度归零，否则连续老化会把"短请求优先"
	// 整条语义推翻。
	if q.longCredit != 0 {
		t.Fatalf("老化放行后额度必须归零，实际 %v", q.longCredit)
	}
}

// TestQueueAgingOffKeepsShortFirst 锁定"aging 关闭 ⇒ 放行顺序不变"。
//
// 同一个局面（长请求等得久、保底额度不足），AgingMS=0 时必须仍然
// 放行短请求——这条保证是"OFF 面行为逐位一致"在队列这一层的形式。
func TestQueueAgingOffKeepsShortFirst(t *testing.T) {
	cfg := DefaultQueueConfig()
	cfg.Enabled = true
	cfg.AgingMS = 0
	q := NewQueue(cfg)
	defer q.Close()

	old := &queueWaiter{lane: LaneLong, ch: make(chan error, 1),
		enqueuedAt: time.Now().Add(-time.Hour)}
	fresh := &queueWaiter{lane: LaneShort, ch: make(chan error, 1), enqueuedAt: time.Now()}
	q.mu.Lock()
	q.long = append(q.long, old)
	q.short = append(q.short, fresh)
	q.longCredit = 0
	q.mu.Unlock()

	if !q.grantOne() {
		t.Fatal("应当有可放行的等待者")
	}
	if got := <-fresh.ch; got != nil {
		t.Fatalf("等待者应被放行，实际 %v", got)
	}
	st := q.Stats()
	if st.AgedGrants != 0 {
		t.Fatalf("aging 关闭时不得出现老化放行，实际 %d", st.AgedGrants)
	}
	if st.ShortGranted != 1 {
		t.Fatalf("aging 关闭时应放行短请求，实际 short=%d long=%d",
			st.ShortGranted, st.LongGranted)
	}
}

// TestQueueAgingAboveMaxWaitIsDisabled 锁定"老化阈值 ≥ 等待上限 ⇒ 不生效"的兜底。
//
// 那种组合下长请求会在老化之前先被等待超时拒绝，aging 看上去开着、
// 实际永远不生效。M0 会拒绝加载这种配置，直接构造 Config 的调用方
// （测试、嵌入式使用）由规范化兜底。这里两个方向都验：阈值被收敛到 0。
func TestQueueAgingAboveMaxWaitIsDisabled(t *testing.T) {
	cfg := normalizeQueueConfig(QueueConfig{
		Enabled: true, AgingMS: 9000, MaxWaitMS: 2000,
	})
	if cfg.AgingMS != 0 {
		t.Fatalf("老化阈值不小于等待上限时应被收敛为 0（不启用），实际 %d", cfg.AgingMS)
	}
}

// ------------------------------------------------------------------
// M9-②：long / xlong 预留解码槽位
// ------------------------------------------------------------------

// TestReservedDecodeSlotsGiveLongClassesMoreRoom 锁定预留语义。
//
//	max_decode_streams = 4、reserved_decode_slots_long = 2 时：
//	  short / medium 档生效槽位 = 4 − 2 = 2
//	  long  / xlong 档生效槽位 = 4
//
// 用例直接把三个量摆在桌面上比对，而不是通过 Pick 间接观察：
// 这条规则是**纯函数**，把它测成"经过一整条选点链路的副作用"会让
// 失败时无法判断是预留算错了还是别的地方错了。
func TestReservedDecodeSlotsGiveLongClassesMoreRoom(t *testing.T) {
	b := AdmissionBudget{MaxDecodeStreams: 4, ReservedDecodeStreamsLong: 2}
	cases := []struct {
		class OutputClass
		want  int64
	}{
		{OutputClassShort, 2},
		{OutputClassMedium, 2},
		{OutputClassLong, 4},
		{OutputClassXLong, 4},
	}
	for _, tc := range cases {
		if got := effectiveDecodeStreamLimit(b, tc.class); got != tc.want {
			t.Errorf("%s 档生效槽位应为 %d，实际 %d", tc.class, tc.want, got)
		}
	}
}

// TestReservedDecodeSlotsDisabledWhenZero 锁定"不配置 ⇒ 恒等变换"。
//
// 预留为 0 或上限为 0（不限制）时，四个档位必须拿到同一个值——
// 这是"OFF 面行为不变"在这一维上的形式。
func TestReservedDecodeSlotsDisabledWhenZero(t *testing.T) {
	for _, b := range []AdmissionBudget{
		{MaxDecodeStreams: 4},                  // 没配预留
		{ReservedDecodeStreamsLong: 2},         // 没配上限（= 不限制）
		{},                                     // 都没配
	} {
		for _, c := range []OutputClass{OutputClassShort, OutputClassMedium, OutputClassLong, OutputClassXLong} {
			if got := effectiveDecodeStreamLimit(b, c); got != b.MaxDecodeStreams {
				t.Errorf("预算 %+v 下 %s 档应返回上限原值 %d，实际 %d",
					b, c, b.MaxDecodeStreams, got)
			}
		}
	}
}

// TestReservedDecodeSlotsClampWhenMisconfigured 锁定配错时的兜底方向。
//
// 保留数 ≥ 上限时（M0 会拒绝加载，但直接构造 Config 的调用方绕过了校验），
// 短档必须被夹到"上限 − 1"而不是 0：夹到 0 等于把短请求完全关掉。
func TestReservedDecodeSlotsClampWhenMisconfigured(t *testing.T) {
	b := AdmissionBudget{MaxDecodeStreams: 4, ReservedDecodeStreamsLong: 9}
	// 保留数被夹到上限 − 1 = 3 ⇒ 短档还剩 1 条流。
	// **不是 0**：夹到 0 等于把短请求完全关掉，而配置看上去只是
	// "给长请求多留一点余量"。
	if got := effectiveDecodeStreamLimit(b, OutputClassShort); got != 1 {
		t.Fatalf("保留数被配得过大时短档应夹到 1 条流，实际 %d", got)
	}
	if got := effectiveDecodeStreamLimit(b, OutputClassLong); got != 4 {
		t.Fatalf("长档始终用满上限 4，实际 %d", got)
	}
}

// TestAdmissionVerdictAppliesReservedSlotsByClass 端到端确认预留真的进了判定。
//
// 判定函数必须按档位给出**不同的**结论：在途解码流为 3 时，
// short 档（生效槽位 2）应被剔除，long 档（生效槽位 4）应放行。
// 只看纯函数不足够——它可能根本没被调用。
func TestAdmissionVerdictAppliesReservedSlotsByClass(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newTestScheduler(t, reg, 100)

	// 让实例上出现 3 条正在解码的流（StartDecode 之后 ActiveDecode +1）。
	inst := reg.Get("e1")
	for i := 0; i < 3; i++ {
		tk := inst.BeginWork(128)
		tk.StartDecode()
	}
	v := inst.Snapshot()
	cfg := s.cfgSnapshotForTest()
	budget := AdmissionBudget{MaxDecodeStreams: 4, ReservedDecodeStreamsLong: 2}

	if _, _, _, _, drop := s.admissionVerdict(v, cfg, budget, OutputClassShort); !drop {
		t.Fatal("short 档在解码流 3 ≥ 生效槽位 2 时应被剔除")
	}
	if _, _, _, _, drop := s.admissionVerdict(v, cfg, budget, OutputClassLong); drop {
		t.Fatal("long 档在解码流 3 < 上限 4 时不应被剔除")
	}
	// 剔除的归因维度必须与"已收到首 Token 的流数"口径一致。
	_, detail, gate, dim, _ := s.admissionVerdict(v, cfg, budget, OutputClassShort)
	if gate != GateCapacity || dim != DimensionDecodeStreams {
		t.Fatalf("门与维度应为 capacity/decode_streams，实际 %s/%s", gate, dim)
	}
	if detail == "" {
		t.Fatal("剔除说明不得为空")
	}
}

// 确保 registry 包被引用（本文件用到 registry.Instance 的字段类型）。
var _ = registry.InstanceView{}
