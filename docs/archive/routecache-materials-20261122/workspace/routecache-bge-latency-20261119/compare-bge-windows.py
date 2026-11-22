"""Compare two fresh AIPerf windows and retain backend and slot pressure evidence."""
from collections import defaultdict
from pathlib import Path
import json
import re
import sys

import run_bge_window_v3 as base
import analyze_suite as audit

HERE = Path(__file__).resolve().parent
SLOT = re.compile(r"^slot\s+[^:]+: id\s+(\d+) \| task (\d+) \| (.*)$")
COUNTS = ("vllm:num_requests_running","vllm:num_requests_waiting")


def native_pressure(case, job, rows):
    window = base.SCRATCH / job["folder"]
    clock = base.suite.read(window/"bge-probe-clock.json")
    offset = clock["monotonic_ns"] - clock["unix_ns"]
    first = min(r["start"] for r in rows.values())+offset
    last = max(r["end"] for r in rows.values())+offset
    opened, events = {}, []
    with (window/"bge-trace.tsv").open(encoding="ascii") as stream:
        for line in stream:
            if not line.startswith("L\t"):
                continue
            _,stamp,message = line.split("\t",2)
            hit = SLOT.match(message)
            if not hit:
                continue
            ns = int(stamp)
            task = int(hit[2])
            if hit[3].startswith("processing task"):
                opened[task]=ns
            elif task in opened:
                start = max(first,opened.pop(task))
                end = min(last,ns)
                if start < end:
                    events.extend(((start,1),(end,-1)))
    assert events
    in_use = peak = full = busy = 0
    last_event = min(stamp for stamp,_ in events)
    for stamp, delta in sorted(events):
        if in_use:
            busy += stamp-last_event
        if in_use==16:
            full += stamp-last_event
        in_use += delta
        peak = max(peak,in_use)
        last_event = stamp
    assert in_use==0 and peak<=16
    replicas={}
    for gpu in base.prior.ORIGIN_GPUS:
        replicas[str(gpu)]=defaultdict(list)
    for row in base.suite.jsonl(window/"timeline.jsonl"):
        for gpu, data in replicas.items():
            lines=row["metrics"].get("gpu"+gpu)
            if not isinstance(lines,list):
                continue
            used=base.prior.read_metrics(lines,COUNTS)
            for key in COUNTS:
                if key in used:
                    data[key].append(used[key])
    return {"slot_peak_closed_lower_bound":peak,"slot_busy_s_closed":busy/1e9,
            "slot_full_s_closed":full/1e9,"open_slot_marks_after_run":len(opened),
            "qwen_replica_gauge_stats":{gpu:{key:audit.stats(vals) for key,vals in data.items()}
                                       for gpu,data in replicas.items()},
            "true_origin_count":sum(r["origin"] for r in rows.values())}


def main():
    windows={}
    for case in ("control","candidate"):
        metrics = base.suite.read(HERE/f"{case}-metrics.safe.json")
        job = base.suite.read(HERE/f"{case}-execution.safe.json")
        phase = base.suite.read(HERE/f"{case}-bge-phase.safe.json")
        rows = base.earlier.read_ledger(HERE/f"{case}-requests.safe.jsonl.gz",metrics)
        assert metrics["evidence_complete"] and job["status"]=="finished"
        assert phase["native_coverage"]["cupti_dropped_records"]==0
        windows[case] = (rows,metrics,job)
    d,o=windows["control"],windows["candidate"]
    assert d[2]["config_sha256"]==o[2]["config_sha256"]
    assert d[2]["probe_sha256"]==o[2]["probe_sha256"]
    assert "scheduler_sha256" not in d[2] and "scheduler_sha256" in o[2]
    pair = audit.compare(d[:2],o[:2])
    summary = {"pair":pair, "pressure":{
        case:native_pressure(case,job,rows) for case,(rows,_,job) in windows.items()
    }}
    base.suite.save(HERE/"bge-comparison.safe.json",summary)
    print("PAIR",pair)
    print("PRESSURE",json.dumps(summary["pressure"]))
    print("BGE comparison complete",flush=True)


if __name__=="__main__":
    main()
