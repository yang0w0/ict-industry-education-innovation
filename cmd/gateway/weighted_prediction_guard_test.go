package main

import (
	"strings"
	"testing"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/routing"
)

func TestWeightedPredictionGuardCostDeltaAssembly(t *testing.T) {
	sc := routing.DefaultConfig()
	applyPredictionGuardConfig(&sc, config.RoutingPredictionGuardConf{Enabled: true, Mode: "enforce", WeightedCostMaxDelta: .1, WeightedTPOTMaxRatio: 1.05, WeightedInflightMax: 16})
	if sc.PredictionGuard.WeightedCostMaxDelta != .1 || !strings.Contains(predictionGuardDescription(sc.PredictionGuard), "weighted_cost_max_delta=0.1000") {
		t.Fatal("M0 cost delta was not assembled into routing evidence")
	}
	if sc.PredictionGuard.WeightedTPOTMaxRatio != 1.05 || sc.PredictionGuard.WeightedInflightMax != 16 || !strings.Contains(predictionGuardDescription(sc.PredictionGuard), "weighted_tpot_max_ratio=1.0500,weighted_inflight_max=16") {
		t.Fatal("decode guard budgets were not assembled into routing evidence")
	}
}
