
from pathlib import Path
from collections import Counter
import json
import math
import re
import statistics

root = Path(__file__).resolve().parent
sources = {
    "cuda_baseline": root.parent/"routecache-gateway-c64-cuda-20261119-120603/G/reranker.log",
    "embedding_microbatch_off": root.parent/"routecache-gateway-c64-embedding-p99-20261119-123953/off/G/reranker.log",
    "embedding_microbatch_on": root.parent/"routecache-gateway-c64-embedding-p99-20261119-123953/on/G/reranker.log",
}
pattern = re.compile(r"^(\d+)\.(\d+)\.(\d+)\.(\d+) I slot\s+(launch_slot_|release): id\s+(\d+) \| task\s+(\d+) \| (processing task|stop processing:)")

def metrics(values):
    values = sorted(values)
    return {
        "n":len(values), "mean":statistics.fmean(values),
        **{f"p{p}":values[math.ceil(p*len(values)/100)-1] for p in (50,95,99)},
        "max":values[-1],
    }

result = {
    "scope":"llama-server candidate-pair slot residence from process logs, measured from launch to release",
    "separation":"Task 0/1 are the initial two-candidate probe and task 3 is initialization; all other timed slot tasks in the process are reported separately.",
    "runs":{},
}
for name,path in sources.items():
    started = {}
    durations = {}
    unmatched = Counter()
    with path.open(encoding="utf-8") as log:
        for line in log:
            m = pattern.match(line)
            if not m:
                continue
            minutes, seconds, millis, micros = map(int, m.groups()[:4])
            tick = 60_000_000*minutes + 1_000_000*seconds + 1_000*millis + micros
            event, slot, task = m.groups()[4:7]
            key = (slot, int(task))
            if event == "launch_slot_":
                if key in started or key in durations:
                    raise RuntimeError(f"Duplicate launch for {name} task {key}")
                started[key] = tick
            elif key in started:
                duration = (tick-started.pop(key))/1_000
                if duration < 0:
                    raise RuntimeError(f"Negative slot occupancy {name} task {key}")
                durations[key] = duration
            else:
                unmatched["release"] += 1
    unmatched["launch"] = len(started)
    result["runs"][name] = {
        "raw": str(path.relative_to(root.parent).as_posix()),
        "all_process_ms":metrics(durations.values()),
        "post_initialization_ms":metrics(value for (_,task),value in durations.items() if task not in (0,1,3)),
        "unmatched":dict(unmatched),
    }
(root/"prior-cuda-slot-timing.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result))
