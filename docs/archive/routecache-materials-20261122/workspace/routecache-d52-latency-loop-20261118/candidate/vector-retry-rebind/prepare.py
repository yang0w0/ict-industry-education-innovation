"""Materialize the two production overlay files from the pinned rebind sources."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "vector-rebind"

EDITS = {
    "semantic.go": [
        (
            "\t\tvar scope stage1RefreshScope\n",
            "\t\tvar originalScope stage1RefreshScope\n",
        ),
        (
            "\t\t\tplannedScope[0].index == s.index && q.diagnostic == nil {\n"
            "\t\t\tscope = plannedScope[0]\n"
            "\t\t\tscope.gate = &s.profileGate\n"
            "\t\t}\n"
            "\t\treset := s.searchFlights.resetEpoch()",
            "\t\t\tplannedScope[0].index == s.index && q.diagnostic == nil {\n"
            "\t\t\toriginalScope = plannedScope[0]\n"
            "\t\t\toriginalScope.gate = &s.profileGate\n"
            "\t\t}\n"
            "\t\tscope := originalScope\n"
            "\t\treset := s.searchFlights.resetEpoch()",
        ),
        (
            "\t\t\tscope = stage1RefreshScope{} // Only the original Stage1 plan can avoid a restart.",
            "\t\t\tscope = stage1RefreshScope{}",
        ),
        (
            "\t\t\t\tplan := s.index.plan(q)\n"
            "\t\t\t\tif plan.Verdict == stage1DefiniteMiss {",
            "\t\t\t\tplan, fresh := s.index.retryRefreshPlan(q, originalScope)\n"
            "\t\t\t\tif err := ctx.Err(); err != nil {\n"
            "\t\t\t\t\treturn semanticSearchOutcome{}, err\n"
            "\t\t\t\t}\n"
            "\t\t\t\tif s.searchFlights.resetEpoch() != reset {\n"
            "\t\t\t\t\treturn semanticSearchOutcome{}, context.Canceled\n"
            "\t\t\t\t}\n"
            "\t\t\t\tscope = fresh\n"
            "\t\t\t\tif plan.Verdict == stage1DefiniteMiss {",
        ),
    ],
    "semantic_stage1.go": [
        (
            "func (x *semanticIndex) planLocked(",
            """// retryRefreshPlan obtains the retry IDs and their proof from the same snapshot.
// The lookup may still hold speculative rerank metadata from the original plan.
func (x *semanticIndex) retryRefreshPlan(q semanticEntry, original stage1RefreshScope) (stage1Plan, stage1RefreshScope) {
	if original.index == x && original.document != nil && len(original.slots) > 0 &&
		original.gate != nil && original.gate.TryRLock() {
		if x.mu.TryRLock() {
			defer original.gate.RUnlock()
			defer x.mu.RUnlock()
			start := time.Now()
			if q.guardedIntegerProof != x.guardedIntegerProof {
				q.guardedIntegerProof = x.guardedIntegerProof
				q.Slots = semanticEntryQuestionFactSlots(q)
			}
			var fresh stage1RefreshScope
			plan := x.planLocked(q, &fresh, start)
			// Replacement, reset, incomplete or uncertain writes and snapshot
			// publication invalidate continuity to the original rerank document.
			if original.revision < x.refreshRebindFloor || fresh.index != x ||
				!maps.Equal(original.slots, fresh.slots) ||
				!matchesStage1RefreshDocument(original.document, fresh.document) ||
				original.document.taskContextFree != fresh.document.taskContextFree {
				return plan, stage1RefreshScope{}
			}
			fresh.gate = original.gate
			return plan, fresh
		}
		original.gate.RUnlock()
	}
	return x.plan(q), stage1RefreshScope{}
}

func (x *semanticIndex) planLocked(""",
        ),
    ],
}


def materialize():
    for name, edits in EDITS.items():
        source = (BASE / name).read_bytes().decode("utf-8")
        for before, after in edits:
            if source.count(before) != 1:
                raise ValueError(f"{name}: expected exactly one match for {before!r}")
            source = source.replace(before, after)
        (HERE / name).write_bytes(source.encode("utf-8"))
