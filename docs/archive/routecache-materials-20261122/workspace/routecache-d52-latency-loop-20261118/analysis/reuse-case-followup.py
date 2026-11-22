"""Follow reference wrong L3 responses in a fresh same-tier gateway window."""
import argparse
import inspect
import json
from pathlib import Path
from analyze_remote import collect


def compare(control, candidate):
    from collections import Counter, defaultdict

    def indexed(path):
        with (path / "requests-audited.jsonl").open() as stream:
            rows = sorted(map(json.loads, stream), key=lambda r: r["session_num"])
        occurrence = Counter()
        out = {}
        for row in rows:
            k = row["payload_sha256"]
            occurrence[k] += 1
            out[(k, occurrence[k])] = row
        return out

    def outcome(row):
        if not row["ok"]:
            return "failed"
        status = "reuse" if row["cache_status"] in ("HIT","MERGED") else "origin"
        return status + ("_correct" if row["oracle_ok"] is True else "_wrong" if row["oracle_ok"] is False else "_unmeasured")

    ref, trial = indexed(control), indexed(candidate)
    groups = defaultdict(list)
    for key, row in ref.items():
        if row["cache_layer"] == "L3" and outcome(row) == "reuse_wrong":
            groups[(row["intent_id"], row["answer_sha256"])].append(key)
    output = []
    for (intent, answer), keys in groups.items():
        same_inputs = [trial[key] for key in keys if key in trial]
        if any(row["intent_id"] != intent for row in same_inputs):
            raise ValueError("Matched inputs have different evaluation labels")
        target = [r for r in trial.values() if r["intent_id"] == intent]
        output.append({"control_wrong_reuse": len(keys), "matched_input_occurrences": len(same_inputs),
                       "matched_input_outcomes": dict(Counter(map(outcome, same_inputs))),
                       "all_candidate_target_outcomes": dict(Counter(map(outcome, target))),
                       "candidate_target_same_control_wrong_bytes": dict(Counter(outcome(r) for r in target if r["answer_sha256"] == answer))})
    return {"control_wrong_answers": output, "control_attempts":len(ref), "candidate_attempts":len(trial)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    code = "import sys,json\nfrom pathlib import Path\n" + inspect.getsource(compare)
    driver = """
root=Path(sys.argv[1])
prior=root.parent/'latency-loop-joint-mtp2-kv41-ka-20261118-a'
out={}
for result in sorted(root.glob('C*-r*-result.json')):
    p=json.loads(result.read_bytes())
    c=p['concurrency']
    arm=result.name.removesuffix('-result.json')+'-G'
    if c in (32,64):
        out[arm]=compare(prior/f'C{c}-joint-mtp2-kv41-ka-20261118-a-r1-G',root/arm)
print(json.dumps(out))
"""
    data = collect(args.remote_job, (code + driver).encode())
    args.output.write_text(json.dumps({"windows":data,"scope":"Evaluation-only matching by exact native input digest and its occurrence, then by intent and output digest. New co-runners, generated answers and cache chronology can differ."}, indent=2),encoding="utf8")
    for name,x in data.items():
        print(name, x["control_wrong_answers"])
