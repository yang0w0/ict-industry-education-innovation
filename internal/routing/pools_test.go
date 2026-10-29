package routing

import (
	"testing"

	"maas-smart-gateway/internal/registry"
)

// poolViews 构造一组实例视图，顺序即候选顺序。
func poolViews(ids ...string) []registry.InstanceView {
	views := make([]registry.InstanceView, 0, len(ids))
	for _, id := range ids {
		views = append(views, registry.InstanceView{ID: id})
	}
	return views
}

func poolIDs(views []registry.InstanceView) []string {
	ids := make([]string, 0, len(views))
	for _, v := range views {
		ids = append(ids, v.ID)
	}
	return ids
}

func sameIDs(a, b []string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

func TestPoolFilterDisabledKeepsCandidatesUnchanged(t *testing.T) {
	candidates := poolViews("a", "b", "c")
	cfg := PoolConfig{
		Enabled:           true,
		TTFTMembers:       []string{"a"},
		TPOTMembers:       []string{"b"},
		TTFTReservedSlots: 2,
		TPOTReservedSlots: 2,
		TTFTOverflow:      PoolOverflowReject,
	}
	// 关闭时即便配置了池，也必须原样返回：不剔除、不分配。
	disabled := cfg
	disabled.Enabled = false
	got, rejected := FilterPoolCandidates(candidates, PoolClassTTFT, disabled, 8,
		func(string) int64 { return 0 }, func(string) int64 { return 0 })
	if len(rejected) != 0 {
		t.Fatalf("关闭分池时不应有剔除记录: %+v", rejected)
	}
	if !sameIDs(poolIDs(got), []string{"a", "b", "c"}) {
		t.Fatalf("关闭分池时候选被改动: %v", poolIDs(got))
	}
	// 关闭时必须复用同一块底层数组（不复制、不分配）。
	if len(got) > 0 && len(candidates) > 0 && &got[0] != &candidates[0] {
		t.Fatal("关闭分池时候选必须原样返回同一底层数组")
	}
}

func TestPoolClassOfThresholdBoundary(t *testing.T) {
	cfg := PoolConfig{TPOTOutputTokenThreshold: 256}
	if got := PoolClassOf(255, cfg); got != PoolClassTTFT {
		t.Fatalf("255 应为 ttft，得到 %s", got)
	}
	// 阈值是闭区间下界：等于阈值即归 TPOT 池。
	if got := PoolClassOf(256, cfg); got != PoolClassTPOT {
		t.Fatalf("256 应为 tpot，得到 %s", got)
	}
	if got := PoolClassOf(1024, cfg); got != PoolClassTPOT {
		t.Fatalf("1024 应为 tpot，得到 %s", got)
	}
	// 阈值 <= 0 时全部按 TTFT 敏感处理。
	for _, threshold := range []int{0, -1} {
		zero := PoolConfig{TPOTOutputTokenThreshold: threshold}
		for _, tokens := range []int{0, 1, 255, 256, 100000} {
			if got := PoolClassOf(tokens, zero); got != PoolClassTTFT {
				t.Fatalf("阈值 %d 下 %d token 应为 ttft，得到 %s", threshold, tokens, got)
			}
		}
	}
}

func TestPoolFilterRejectOverflowRemovesForeign(t *testing.T) {
	candidates := poolViews("ttft-1", "tpot-1", "tpot-2")
	cfg := PoolConfig{
		Enabled:           true,
		TTFTMembers:       []string{"ttft-1"},
		TPOTMembers:       []string{"tpot-1", "tpot-2"},
		TTFTReservedSlots: 1,
		TPOTReservedSlots: 1,
		TTFTOverflow:      PoolOverflowReject,
		TPOTOverflow:      PoolOverflowReject,
	}
	got, rejected := FilterPoolCandidates(candidates, PoolClassTTFT, cfg, 8,
		func(string) int64 { return 0 }, func(string) int64 { return 0 })
	if !sameIDs(poolIDs(got), []string{"ttft-1"}) {
		t.Fatalf("拒绝溢出时只应保留本池实例，得到 %v", poolIDs(got))
	}
	if len(rejected) != 2 {
		t.Fatalf("应有两条剔除记录，得到 %d", len(rejected))
	}
	for _, r := range rejected {
		if r.Reason != ReasonPoolForeign {
			t.Fatalf("剔除原因应为 %s，得到 %s", ReasonPoolForeign, r.Reason)
		}
	}
}

func TestPoolFilterSharedOverflowRespectsReservedSlots(t *testing.T) {
	candidates := poolViews("ttft-1", "tpot-1")
	cfg := PoolConfig{
		Enabled:           true,
		TTFTMembers:       []string{"ttft-1"},
		TPOTMembers:       []string{"tpot-1"},
		TTFTReservedSlots: 2,
		TPOTReservedSlots: 3,
		TTFTOverflow:      PoolOverflowShared,
		TPOTOverflow:      PoolOverflowShared,
	}
	// 外池实例的可借上限 = maxConcurrency - 外池保留槽位 = 10 - 3 = 7。
	//
	// 扣掉 held 之后得到的是**外池实际占用**：inflight 里有一部分是归属池
	// 自己在预留阶段占用的，它不算外池的债。
	inflight := map[string]int64{"tpot-1": 5}
	got, rejected := FilterPoolCandidates(candidates, PoolClassTTFT, cfg, 10,
		func(id string) int64 { return inflight[id] },
		func(id string) int64 {
			if id == "tpot-1" {
				return 1
			}
			return 0
		})
	if !sameIDs(poolIDs(got), []string{"ttft-1", "tpot-1"}) {
		t.Fatalf("余额充足时外池实例应被保留，得到 %v", poolIDs(got))
	}
	if len(rejected) != 0 {
		t.Fatalf("余额充足时不应剔除，得到 %+v", rejected)
	}

	// 外池占用达到可借上限（7）后必须剔除，原因区别于"跨池溢出"。
	// 在途 8、归属池预留占用 1 ⇒ 外池实际占用 7。
	inflight["tpot-1"] = 8
	got, rejected = FilterPoolCandidates(candidates, PoolClassTTFT, cfg, 10,
		func(id string) int64 { return inflight[id] },
		func(id string) int64 {
			if id == "tpot-1" {
				return 1
			}
			return 0
		})
	if !sameIDs(poolIDs(got), []string{"ttft-1"}) {
		t.Fatalf("余额耗尽后外池实例应被剔除，得到 %v", poolIDs(got))
	}
	if len(rejected) != 1 {
		t.Fatalf("应有一条剔除记录，得到 %d", len(rejected))
	}
	if rejected[0].Reason != ReasonPoolReserved {
		t.Fatalf("剔除原因应为 %s，得到 %s", ReasonPoolReserved, rejected[0].Reason)
	}
}

func TestPoolFilterSupplementalOrdersOwnPoolFirst(t *testing.T) {
	candidates := poolViews("tpot-1", "ttft-1", "tpot-2", "ttft-2")
	cfg := PoolConfig{
		Enabled:           true,
		TTFTMembers:       []string{"ttft-1", "ttft-2"},
		TPOTMembers:       []string{"tpot-1", "tpot-2"},
		TTFTReservedSlots: 1,
		TPOTReservedSlots: 1,
		TTFTOverflow:      PoolOverflowSupplemental,
		TPOTOverflow:      PoolOverflowSupplemental,
	}
	got, rejected := FilterPoolCandidates(candidates, PoolClassTTFT, cfg, 10,
		func(string) int64 { return 0 }, func(string) int64 { return 0 })
	if len(rejected) != 0 {
		t.Fatalf("补充策略下不应剔除，得到 %+v", rejected)
	}
	want := []string{"ttft-1", "ttft-2", "tpot-1", "tpot-2"}
	if !sameIDs(poolIDs(got), want) {
		t.Fatalf("本池应排在外池之前且组内保序，得到 %v", poolIDs(got))
	}

	// 反向类别：TPOT 请求看到的顺序也应是自己池在前。
	got, _ = FilterPoolCandidates(candidates, PoolClassTPOT, cfg, 10,
		func(string) int64 { return 0 }, func(string) int64 { return 0 })
	want = []string{"tpot-1", "tpot-2", "ttft-1", "ttft-2"}
	if !sameIDs(poolIDs(got), want) {
		t.Fatalf("TPOT 请求应优先本池，得到 %v", poolIDs(got))
	}
}

func TestPoolAccountingHoldRelease(t *testing.T) {
	acc := NewPoolAccounting()
	if acc.Held("i1") != 0 {
		t.Fatal("初始占用应为 0")
	}
	acc.Hold("i1")
	acc.Hold("i1")
	acc.Hold("i2")
	if acc.Held("i1") != 2 || acc.Held("i2") != 1 {
		t.Fatalf("占用计数不对: i1=%d i2=%d", acc.Held("i1"), acc.Held("i2"))
	}
	acc.Release("i1")
	if acc.Held("i1") != 1 {
		t.Fatalf("释放后占用应为 1，得到 %d", acc.Held("i1"))
	}
	// 多余释放不得让计数变成负数。
	acc.Release("i1")
	acc.Release("i1")
	if acc.Held("i1") != 0 {
		t.Fatalf("计数不得为负，得到 %d", acc.Held("i1"))
	}
	acc.Release("never-held")
	if acc.Held("never-held") != 0 {
		t.Fatal("未占用的实例释放后仍应为 0")
	}
}

func TestPoolFilterInstanceInNeitherPoolIsForeign(t *testing.T) {
	candidates := poolViews("ttft-1", "stranger")
	cfg := PoolConfig{
		Enabled:           true,
		TTFTMembers:       []string{"ttft-1"},
		TPOTMembers:       []string{"tpot-1"},
		TTFTReservedSlots: 1,
		TPOTReservedSlots: 1,
		TTFTOverflow:      PoolOverflowReject,
		TPOTOverflow:      PoolOverflowReject,
	}
	// 不属于任何池的实例对两类都是外来的：拒绝策略下必须被剔除。
	got, rejected := FilterPoolCandidates(candidates, PoolClassTTFT, cfg, 10,
		func(string) int64 { return 0 }, func(string) int64 { return 0 })
	if !sameIDs(poolIDs(got), []string{"ttft-1"}) {
		t.Fatalf("无池实例对 TTFT 池是外来者，得到 %v", poolIDs(got))
	}
	if len(rejected) != 1 || rejected[0].InstanceID != "stranger" {
		t.Fatalf("应剔除 stranger，得到 %+v", rejected)
	}
	if rejected[0].Reason != ReasonPoolForeign {
		t.Fatalf("原因应为 %s，得到 %s", ReasonPoolForeign, rejected[0].Reason)
	}

	got, rejected = FilterPoolCandidates(candidates, PoolClassTPOT, cfg, 10,
		func(string) int64 { return 0 }, func(string) int64 { return 0 })
	// 无池实例对 TPOT 池同样是外来者，因此一并被剔除。
	if len(got) != 0 {
		t.Fatalf("TPOT 池的成员不在候选中，无池实例应被剔除，得到 %v", poolIDs(got))
	}
	if len(rejected) != 2 {
		t.Fatalf("应剔除 ttft-1 与 stranger，得到 %+v", rejected)
	}
	for _, r := range rejected {
		if r.Reason != ReasonPoolForeign {
			t.Fatalf("原因应为 %s，得到 %s", ReasonPoolForeign, r.Reason)
		}
	}

	// 共享策略下，无池实例没有归属池的保留容量要保护，只受并发上限约束。
	shared := cfg
	shared.TTFTOverflow = PoolOverflowShared
	shared.TPOTOverflow = PoolOverflowShared
	got, rejected = FilterPoolCandidates(candidates, PoolClassTTFT, shared, 10,
		func(string) int64 { return 0 }, func(string) int64 { return 0 })
	if !sameIDs(poolIDs(got), []string{"ttft-1", "stranger"}) {
		t.Fatalf("共享策略下无池实例应保留，得到 %v", poolIDs(got))
	}
	if len(rejected) != 0 {
		t.Fatalf("共享策略下不应剔除，得到 %+v", rejected)
	}
}

func TestPoolMembersUnknownClassIsNil(t *testing.T) {
	cfg := PoolConfig{TTFTMembers: []string{"a"}, TPOTMembers: []string{"b"}}
	if PoolMembers(cfg, "unknown") != nil {
		t.Fatal("未知类别的成员集合应为 nil")
	}
	ttft := PoolMembers(cfg, PoolClassTTFT)
	if _, ok := ttft["a"]; !ok {
		t.Fatal("TTFT 池应包含 a")
	}
	if _, ok := ttft["b"]; ok {
		t.Fatal("TTFT 池不应包含 b")
	}
	tpot := PoolMembers(cfg, PoolClassTPOT)
	if _, ok := tpot["b"]; !ok {
		t.Fatal("TPOT 池应包含 b")
	}
}
