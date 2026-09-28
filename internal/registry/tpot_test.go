package registry

import "testing"

func TestTPOTEWMAUsesOnlySuccessfulSamples(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.OnRequestEndWithTiming(0.5, 100, 10, false)
	inst.OnRequestEndWithTiming(0.5, 100, 30, false)
	s := inst.Snapshot().Signals
	if s.EWMATPOTMS != 20 || s.EWMATPOTSamples != 2 {
		t.Fatalf("TPOT EWMA 应为 20ms/token、样本为 2，实际 %+v", s)
	}

	inst.OnRequestEndWithTiming(0.5, 20000, 20000, true)
	s = inst.Snapshot().Signals
	if s.EWMATPOTMS != 20 || s.EWMATPOTSamples != 2 {
		t.Fatalf("失败请求不得污染 TPOT EWMA，实际 %+v", s)
	}
}

func TestClusterStatsIncludesMedianTPOT(t *testing.T) {
	reg := testRegistry()
	reg.Get("e1").OnRequestEndWithTiming(0.5, 100, 8, false)
	reg.Get("e2").OnRequestEndWithTiming(0.5, 100, 20, false)

	if got := reg.Stats("m1").MedianTPOTMS; got != 14 {
		t.Fatalf("TPOT 中位数应为 14ms/token，实际 %v", got)
	}
}
