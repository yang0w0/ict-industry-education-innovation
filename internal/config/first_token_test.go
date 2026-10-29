package config

import "testing"

func TestFirstTokenStrategyLoadsWithoutChangingDefault(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+"\nrouting:\n  strategy: first_token\n"))
	if err != nil {
		t.Fatal(err)
	}
	if cfg.RoutingStrategy() != RoutingStrategyFirstToken {
		t.Fatalf("unexpected strategy: %s", cfg.RoutingStrategy())
	}
	base, err := Load(writeTemp(t, validConfig))
	if err != nil || base.RoutingStrategy() != RoutingStrategyWeightedCost {
		t.Fatalf("default strategy changed: %v", err)
	}
}
