"""Compare answer correctness on matched real-origin inputs in completed D/G windows."""
import argparse
import inspect
import json
from pathlib import Path
from analyze_remote import collect


def measure(root):
    from collections import Counter, defaultdict

    def read(arm):
        with (arm / "requests-audited.jsonl").open() as stream:
            rows = sorted(map(json.loads, stream), key=lambda r:r["session_num"])
        counts = Counter()
        keyed = {}
        for row in rows:
            payload = row["payload_sha256"]
            if not payload:
                raise ValueError("Missing native input digest")
            counts[payload] += 1
            keyed[(payload, counts[payload])] = row
        return keyed

    result = {}
    for f in sorted(root.glob("C*-r*-result.json")):
        base = f.name.removesuffix("-result.json")
        d, g = [read(root / (base + "-" + role)) for role in ("D", "G")]
        def origin(row):
            return row["ok"] and row["cache_status"] not in ("HIT", "MERGED")
        pairs = [(d[k], v) for k,v in g.items() if k in d and origin(v) and origin(d[k])]
        joint, backend, kind = Counter(), Counter(), Counter()
        same = 0
        for left, right in pairs:
            if left["kind"] != right["kind"] or left["intent_id"] != right["intent_id"]:
                raise ValueError("Matched payloads have different evaluation labels")
            if type(left["oracle_ok"]) is not bool or type(right["oracle_ok"]) is not bool:
                raise ValueError("Matched origin lacks measured correctness")
            combo = ("correct" if left["oracle_ok"] else "wrong") + "_" + ("correct" if right["oracle_ok"] else "wrong")
            joint[combo] += 1
            kind[(right["kind"], combo)] += 1
            backend[(str(right["backend"]), combo)] += 1
            same += left["answer_sha256"] == right["answer_sha256"]
        result[base] = {"matched_origin_pairs":len(pairs), "identical_native_answers":same, "direct_then_gateway":dict(joint),
                        "by_kind":{"|".join(k):n for k,n in sorted(kind.items())},
                        "by_gateway_backend":{"|".join(k):n for k,n in sorted(backend.items())},
                        "all_origins": {role: {"total":sum(origin(row) for row in arm.values()),
                                              "wrong":sum(origin(row) and row["oracle_ok"] is False for row in arm.values())}
                                        for role,arm in (("D",d),("G",g))}}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    code = "import sys,json\nfrom pathlib import Path\n" + inspect.getsource(measure)
    windows = collect(args.remote_job, (code + "\nprint(json.dumps(measure(Path(sys.argv[1]))))").encode())
    args.output.write_text(json.dumps({"windows":windows, "scope":"Same native payload digest and occurrence. Model answers are measured per origin. The two arms had different co-runners and routing. These counts do not prove the cause of a different answer."}, indent=2), encoding="utf8")
    for name,x in windows.items():
        print(name,x["matched_origin_pairs"],x["direct_then_gateway"])
