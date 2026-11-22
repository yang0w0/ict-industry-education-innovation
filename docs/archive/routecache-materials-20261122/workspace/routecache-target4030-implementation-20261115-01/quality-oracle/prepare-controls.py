"""Derive exposed development controls from a pinned legacy corpus, offline."""
import argparse
from collections import Counter
import json
from pathlib import Path

from verify_reuse import ROOT, SCOPE, digest, interpret, js, new_contract, oracle_for_request


def prepare(source, output):
    if output.exists():
        raise FileExistsError("control directory already exists")
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    chosen, count, task_keys = [], Counter(), set()
    for row in rows:
        # Ignore author family/facts/expected_answer. Recover the complete body.
        parsed = interpret(row["prompt"])
        family = parsed["family"]
        if count[family] >= 2:
            continue
        count[family] += 1
        request = dict(model="test-quality-oracle", temperature=0, stream=False, max_tokens=128,
                       messages=[dict(role="user", content=parsed["body"] + new_contract(family, parsed["inputs"]))])
        truth = oracle_for_request(request)
        task_keys.add(truth["task_key"])
        case = dict(case_id=f"development-{family}-{count[family]}", request=request,
                    scope={key: digest("synthetic-control/" + key) for key in SCOPE},
                    reuse_policy="ELIGIBLE_IF_SOURCE_PROVEN", control_only=True,
                    source_prompt_sha256=digest(row["prompt"]))
        envelope = dict(id="closed-control", object="chat.completion", created=1, model=request["model"],
                        choices=[dict(index=0, finish_reason="stop", message=dict(role="assistant", content=truth["answer"]))])
        observed = dict(case_id=case["case_id"], request_json=js(request), scope=case["scope"],
                        status_code=200, canceled=False, error=None, cache_status="HIT", cache_layer="L3",
                        completion_json=js(envelope), evidence_kind="SYNTHETIC_INJECTED_OBSERVATION_NOT_GATEWAY")
        chosen.append((case, observed))
    if len(count) != 10 or any(value != 2 for value in count.values()):
        raise ValueError("expected two development controls for each of ten interpreted families")
    output.mkdir(parents=True)
    for name, column in (("cases.jsonl", 0), ("synthetic-observations.jsonl", 1)):
        with (output / name).open("x", encoding="utf-8") as stream:
            stream.writelines(js(pair[column]) + "\n" for pair in chosen)
    report = dict(schema="closed_development_controls_v1", status="PREPARED_NOT_CANDIDATE_TESTED",
                  source_sha256=digest(source.read_bytes()), source_records=len(rows), families=dict(count),
                  controls=len(chosen), canonical_tasks=len(task_keys), private_holdout_read=False, service_calls=0, gateway_calls=0,
                  synthetic_observations="fabricated self-check only; never gateway/candidate evidence",
                  full_request_change="explicit nonstream controls and supported output contract; not original performance workload",
                  vendor_sha256={name: digest((ROOT / "vendor" / name).read_bytes()) for name in ("independent_oracle.py", "body_interpreter.py")},
                  payload_sha256={name: digest((output / name).read_bytes()) for name in ("cases.jsonl", "synthetic-observations.jsonl")})
    with (output / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(js(dict(status=report["status"], controls=len(chosen), families=len(count), gateway_calls=0)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.source.resolve(), args.output.resolve())
