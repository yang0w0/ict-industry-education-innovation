"""Build a local-only test of one TTFT veto in the archived steady GPU preference."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from replay import sha256


ARCHIVE = Path(__file__).resolve().parent.parent / "routecache-d52-latency-loop-20261118"
REFERENCE = ARCHIVE / "results/c64-planning-point-r3-mock/gateway-r3.exe"
OVERLAY = ARCHIVE / "candidate/planning-point-lookup-r3/local-verified/overlay.json"
BASE = ARCHIVE / "candidate/steady-pack/src"
ROUTING = BASE / "internal/routing"
SOURCE = ROUTING / "first_token_steady_gpu.go"
SCHEDULER = ROUTING / "scheduler.go"
SOURCE_ANCHOR = "\t\tlimit := budgets[row.InstanceID].MaxInflightRequests\n"
VETO = """		// Reuse the first-token prediction and freshness policy before packing.
		if base.TTFTSignalValid && row.TTFTSignalValid && row.Cost > base.Cost &&
			max(base.TTFTSignalAgeMS, row.TTFTSignalAgeMS) <= float64(cfg.MaxSignalAgeMS) {
			continue
		}
"""
REFRESH = """
// Refresh an idle candidate before repeatedly overriding its expired TTFT sample.
// The caller uses the existing probe reservation, capped at one in flight.
func steadyGPURefreshProbe(base ScoreBreakdown, cfg FirstTokenJointConfig) bool {
	return base.EffectiveInflight == 0 && base.TTFTSignalValid &&
		base.TTFTSignalAgeMS > float64(cfg.MaxSignalAgeMS)
}
"""
SCHEDULER_ANCHOR = '\t\t\t\tpreferred = steady\n\t\t\t\tstrategy = "first_token_steady_gpu"\n'
PROBE = """				if strategy != "first_token_cold_gpu" && steadyGPURefreshProbe(preferred, cfg.FirstTokenJoint) {
					firstTokenProbeID = preferred.InstanceID
					strategy = "first_token_stale_probe"
				} else {
					preferred = steady
					strategy = "first_token_steady_gpu"
				}
"""
REFRESH_TEST = """
func TestAuditSteadyGPURefreshOnlyIdleExpiredSample(t *testing.T) {
	config := FirstTokenJointConfig{MaxSignalAgeMS: 5000}
	for _, tc := range []struct {
		row ScoreBreakdown
		want bool
	}{
		{ScoreBreakdown{TTFTSignalValid: true, TTFTSignalAgeMS: 5001}, true},
		{ScoreBreakdown{TTFTSignalValid: true, TTFTSignalAgeMS: 5000}, false},
		{ScoreBreakdown{TTFTSignalValid: true, TTFTSignalAgeMS: 5001, EffectiveInflight: 1}, false},
		{ScoreBreakdown{TTFTSignalAgeMS: 5001}, false},
	} {
		if got := steadyGPURefreshProbe(tc.row, config); got != tc.want {
			t.Errorf("age=%v valid=%v in_flight=%v: probe=%v, want=%v",
				tc.row.TTFTSignalAgeMS, tc.row.TTFTSignalValid, tc.row.EffectiveInflight, got, tc.want)
		}
	}
}
"""
TEST = """package routing

import "testing"

func TestAuditSteadyGPUVetoOnlyForFreshSlowerForecast(t *testing.T) {
	base := ScoreBreakdown{InstanceID: "alt", Cost: 160, TTFTSignalValid: true, TTFTSignalAgeMS: 100}
	primary := ScoreBreakdown{InstanceID: "primary", Cost: 480, EffectiveInflight: 20,
		TTFTSignalValid: true, TTFTSignalAgeMS: 100}
	config := FirstTokenJointConfig{Mode: "enforce", MaxSignalAgeMS: 2000,
		SteadyGPUGroups: map[string]string{"alt": "card", "primary": "card"}}
	load := &steadyLoad{map[string]int64{"card": 20}, map[string]int64{"primary": 20}}
	budgets := map[string]AdmissionBudget{"primary": {MaxInflightRequests: 32}}
	for _, tc := range []struct {
		name string
		cost float64
		age float64
		want string
	}{
		{"fresh and slower", 480, 100, "alt"},
		{"fresh and faster", 150, 100, "primary"},
		{"stale", 480, 3000, "primary"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			row := primary
			row.Cost, row.TTFTSignalAgeMS = tc.cost, tc.age
			got := steadyGPUPreferred([]ScoreBreakdown{base, row}, base, config, load, 0, budgets)
			if got.InstanceID != tc.want {
				t.Fatalf("picked %s, wanted %s", got.InstanceID, tc.want)
			}
		})
	}
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--refresh-idle", action="store_true")
    args = parser.parse_args()
    root = args.out.resolve()
    root.mkdir()
    sources = json.loads(OVERLAY.read_bytes())["Replace"]
    if str(SOURCE) in sources:
        raise RuntimeError("The steady GPU source is already replaced in the archived overlay")
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
    for label in ("reference", "refresh" if args.refresh_idle else "veto"):
        executable = root / f"gateway-{label}.exe"
        mapping = OVERLAY
        if label != "reference":
            base = SOURCE.read_text(encoding="utf-8")
            if base.count(SOURCE_ANCHOR) != 1:
                raise RuntimeError("Steady preference source changed upstream")
            candidate = root / SOURCE.name
            candidate.write_text(base.replace(SOURCE_ANCHOR, VETO + SOURCE_ANCHOR)
                                 + (REFRESH if args.refresh_idle else ""), encoding="utf-8")
            test = root / "first_token_steady_guard_audit_test.go"
            test.write_text(TEST + (REFRESH_TEST if args.refresh_idle else ""), encoding="utf-8")
            mapping = root / "overlay.json"
            replacements = sources | {str(SOURCE): str(candidate), str(ROUTING / test.name): str(test)}
            changed = [str(candidate), str(test)]
            if args.refresh_idle:
                scheduler = root / SCHEDULER.name
                original = Path(sources[str(SCHEDULER)]).read_text(encoding="utf-8")
                if original.count(SCHEDULER_ANCHOR) != 1:
                    raise RuntimeError("Steady scheduler override differs from the archived source")
                scheduler.write_text(original.replace(SCHEDULER_ANCHOR, PROBE), encoding="utf-8")
                replacements[str(SCHEDULER)] = str(scheduler)
                changed.append(str(scheduler))
            subprocess.run(["gofmt", "-w", *changed], env=env, check=True)
            mapping.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
            subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(mapping), "./internal/routing",
                            "-run", "^TestAuditSteadyGPU", "-count=3"],
                           cwd=BASE, env=env, check=True)
        subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-overlay", str(mapping),
                        "-o", str(executable), "./cmd/gateway"], cwd=BASE, env=env, check=True)
        if label == "reference" and sha256(executable) != sha256(REFERENCE):
            raise RuntimeError("Rebuilt reference differs from the original archived Windows executable")
        print(f"{label} SHA-256: {sha256(executable)}", flush=True)


if __name__ == "__main__":
    main()
