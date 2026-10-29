package cache

import "testing"

func TestSemanticEnabledRequiresConstructedL3(t *testing.T) {
	var absent *Orchestrator
	if absent.SemanticEnabled() || (&Orchestrator{}).SemanticEnabled() {
		t.Fatal("absent L3 must not consume semantic inputs")
	}
	for _, mode := range []string{"shadow", "enforce"} {
		o := &Orchestrator{semantic: &semanticCache{opts: SemanticOptions{Mode: mode}}}
		if !o.SemanticEnabled() {
			t.Fatalf("constructed %s L3 must consume semantic inputs", mode)
		}
	}
}
