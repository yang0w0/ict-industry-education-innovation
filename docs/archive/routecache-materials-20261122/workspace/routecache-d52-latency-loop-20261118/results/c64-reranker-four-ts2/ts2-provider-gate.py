from pathlib import Path
import json
import sys
import ts1_canary
import ts1_trial

CORE=("graph_build","graph_alloc","input_binding","graph_compute_async")
original=ts1_canary.independent_canary

def require_phase_coverage(*args,**kwargs):
    outcome=original(*args,**kwargs)
    phases=outcome.get("host_phases",{})
    coverage=phases.get("coverage") or {}
    counts={name:coverage.get(name,{}).get("calls",0) for name in CORE}
    header=(outcome.get("headers",{}).get("cupti") or [{}])[0]
    capability={name:header.get("ts1_host_phase_"+name) for name in ("requested","supported","enabled")}
    phase_pass=(phases.get("active") is True and phases.get("bound") is True
        and all(x is True for x in capability.values()) and all(type(x) is int and x>0 for x in counts.values()))
    decision={"reviewed_canary_pass":outcome.get("passed") is True,"host_phase_pass":phase_pass,
              "capability":capability,"host_phase_calls":counts,"scoped_kernels":outcome.get("scoped_kernels"),
              "trial_admitted":outcome.get("passed") is True and phase_pass}
    root=Path(ts1_trial.HERE)
    with (root/"ts2-provider-gate.safe.json").open("x",encoding="utf-8") as f:
        json.dump(decision,f,indent=2)
        f.write("\n")
    print("phase gate",json.dumps(decision,separators=(",",":")),flush=True)
    return dict(outcome,passed=decision["trial_admitted"])

ts1_canary.independent_canary=require_phase_coverage
ts1_trial.main()
