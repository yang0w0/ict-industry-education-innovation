package main

import "testing"

func TestAssessPassesLabeledColdComparison(t *testing.T) {
	got := []result{
		{ID: "seed", Phase: "seed", Status: 200, TotalMS: 40},
		{ID: "positive", Phase: "query", ExpectedL3Hit: true, Status: 200, Layer: "L3", SemanticQueryMS: 12, TotalMS: 15},
		{ID: "negative", Phase: "query", ExpectedL3Hit: false, Status: 200, SemanticQueryMS: 11, TotalMS: 42},
	}
	base := []result{
		{ID: "seed", Phase: "seed", Status: 200, TotalMS: 40},
		{ID: "positive", Phase: "query", Status: 200, TotalMS: 70},
		{ID: "negative", Phase: "query", Status: 200, TotalMS: 43},
	}
	r := assess("dataset", "l3", "baseline", got, base, .99, 0, 80, 1)
	if !r.Passed || r.Precision != 1 || r.FalseHitRate != 0 || r.QueryP95MS != 12 || r.NetBenefitMS != 56 {
		t.Fatalf("验收汇总错误: %+v", r)
	}
}

func TestAssessRejectsHardNegativeHit(t *testing.T) {
	got := []result{{ID: "negative", Phase: "query", ExpectedL3Hit: false, Status: 200, Layer: "L3", SemanticQueryMS: 10, TotalMS: 5}}
	base := []result{{ID: "negative", Phase: "query", Status: 200, TotalMS: 50}}
	r := assess("dataset", "l3", "baseline", got, base, .99, 0, 80, 1)
	if r.Passed || r.FalsePositiveHits != 1 || r.FalseHitRate != 1 {
		t.Fatalf("hard negative 错误命中必须拒绝验收: %+v", r)
	}
}
