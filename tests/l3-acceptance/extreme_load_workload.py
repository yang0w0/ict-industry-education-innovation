"""M16: immutable v9-derived inputs for controlled extreme-load experiments.

This module generates files only; it never starts services or sends requests.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _absolute(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("all input/output paths must be absolute")
    return path.resolve()


def _load(data_root):
    data_root = _absolute(data_root)
    manifest_path = data_root / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if manifest.get("schema") != "performance_day_formal_data_v2":
        raise ValueError("expected the frozen v9 v2 workload")
    phases = {}
    for phase in ("source", "warmup", "formal"):
        name = phase + "-trace.jsonl"
        path = data_root / name
        if sha(path) != manifest["files"][name]["sha256"]:
            raise ValueError("frozen workload SHA mismatch: " + name)
        phases[phase] = [json.loads(line) for line in path.read_bytes().splitlines()]
    label_path = data_root / "labels.jsonl"
    if sha(label_path) != manifest["files"]["labels.jsonl"]["sha256"]:
        raise ValueError("frozen label SHA mismatch")
    labels = [json.loads(line) for line in label_path.read_bytes().splitlines()]
    by_i = {row["global_i"]: row for row in labels}
    for rows in phases.values():
        for row in rows:
            if hashlib.sha256(canonical(row)).hexdigest() != by_i[row["i"]]["trace_row_sha256"]:
                raise ValueError("frozen trace/sidecar binding mismatch")
    return manifest, phases, by_i


def _generator(path, manifest):
    if path is None:
        raise ValueError("extending the workload requires the frozen generator path")
    path = _absolute(path)
    if sha(path) != manifest["generator_sha256"]:
        raise ValueError("original generator SHA mismatch")
    spec = importlib.util.spec_from_file_location("extreme_original_workload_generator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(case, category):
    return {"kind": "semantic_rewrite" if category == "REPEAT" else "novel",
            "prompt": case["question"], "intent_id": case["intent_id"],
            "expected_l3_hit": category == "REPEAT", "expected_answer_id": "",
            "max_tokens": 512, "stream": True}


def build_workload(data_root, out, rps, seconds, scenario="mixed", generator_path=None, warmup_rps=None):
    """Return a frozen manifest; output is created exclusively and never replaced.

    For mixed loads, the original frozen order is retained and merely retimed.
    Extension uses unused combinations of the original paraphrase grammar and
    answer-changing arithmetic slots. No vector, score or measured outcome is
    consulted. The finite grammar is exhausted rather than silently recycled.
    """
    if scenario not in {"mixed", "miss", "hot"}:
        raise ValueError("scenario must be mixed, miss or hot")
    if type(rps) is not int or type(seconds) is not int or rps <= 0 or seconds <= 0:
        raise ValueError("rps and seconds must be positive integers")
    if warmup_rps is None:
        warmup_rps = rps
    if type(warmup_rps) is not int or warmup_rps <= 0:
        raise ValueError("warmup_rps must be a positive integer")
    count = rps * seconds
    if scenario == "mixed" and count % 2:
        raise ValueError("mixed request count must preserve exact 50/50 composition")
    out = _absolute(out)
    if out.exists():
        raise FileExistsError(out)
    original_manifest, phases, by_i = _load(data_root)
    cases = {phase: [(copy.deepcopy(row), copy.deepcopy(by_i[row["i"]]["original_case"]),
                      by_i[row["i"]]["category"]) for row in rows]
             for phase, rows in phases.items()}
    formal = cases["formal"]
    generator = None
    extensions = 0
    if scenario == "mixed":
        selected = copy.deepcopy(formal[:count])
        if count > len(formal):
            generator = _generator(generator_path, original_manifest)
            curated_path = Path(__file__).resolve().parent / "cases" / "eval-frozen-20261030.json"
            if sha(curated_path) != original_manifest["curated_sha256"]:
                raise ValueError("original curated case SHA mismatch")
            curated = json.loads(curated_path.read_bytes())
            required_pairs = (count - len(formal)) // 2
            # n<4 belongs to the existing warmup; n=4..902 to v9 formal.
            available_pairs = len(curated["positives"]) * (8192 - 903)
            if required_pairs > available_pairs:
                raise ValueError("independent paraphrase grammar exhausted; do not recycle REPEAT into exact HIT")
            for pair in range(required_pairs):
                template = 903 + pair // len(curated["positives"])
                base = curated["positives"][pair % len(curated["positives"])]
                repeat = dict(base, intent_id=base["seed_ref"],
                              question=generator.wrap(base["question"], template),
                              template_index=template,
                              label_origin="program_authored_equivalence_of_original_curated_core")
                novel = generator.new_arithmetic(7192 + pair, "formal")
                pair_rows = [(_row(repeat, "REPEAT"), repeat, "REPEAT"),
                             (_row(novel, "NEW"), novel, "NEW")]
                # Balanced alternating extensions have no response-driven ordering.
                if pair % 2:
                    pair_rows.reverse()
                selected.extend(pair_rows)
            extensions = count - len(formal)
        if Counter(category for _, _, category in selected) != {"NEW": count // 2, "REPEAT": count // 2}:
            raise ValueError("requested prefix does not preserve 50/50; choose a multiple-of-eight count")
    elif scenario == "miss":
        selected = copy.deepcopy([entry for entry in formal if entry[2] == "NEW"][:count])
        if len(selected) < count:
            generator = _generator(generator_path, original_manifest)
            extensions = count - len(selected)
            for pair in range(extensions):
                novel = generator.new_arithmetic(7192 + pair, "formal")
                selected.append((_row(novel, "NEW"), novel, "NEW"))
    else:
        # This explicit exact-cache scenario intentionally reuses the four seeds.
        selected = []
        for index in range(count):
            _, source, _ = cases["source"][index % 4]
            case = dict(source, label="reuse_allowed", label_origin="frozen_source_exact_hot")
            selected.append((_row(case, "REPEAT"), case, "REPEAT"))
        cases["warmup"] = []
        for index in range(64):
            _, source, _ = cases["source"][index % 4]
            case = dict(source, label="reuse_allowed", label_origin="frozen_source_exact_hot")
            cases["warmup"].append((_row(case, "REPEAT"), case, "REPEAT"))
    cases["formal"] = selected
    all_prompts = []
    new_intents = {"warmup": set(), "formal": set()}
    for phase, entries in cases.items():
        for row, _, category in entries:
            if phase in new_intents and category == "NEW":
                if row["intent_id"] in new_intents[phase]:
                    raise ValueError("duplicate independent NEW intent")
                new_intents[phase].add(row["intent_id"])
            all_prompts.append(row["prompt"])
    if new_intents["formal"] & new_intents["warmup"]:
        raise ValueError("warmup/formal NEW input overlap")
    if scenario != "hot" and len(all_prompts) != len(set(all_prompts)):
        raise ValueError("a non-hot input was recycled")
    out.mkdir(parents=True, exist_ok=False)
    files, labels, ordinal = {}, [], 0
    for phase in ("source", "warmup", "formal"):
        trace_rows = []
        for local, (row, case, category) in enumerate(cases[phase]):
            ordinal += 1
            phase_rps = warmup_rps if phase == "warmup" else rps
            row = dict(row, i=ordinal, at_ms=local * 1000 if phase == "source" else local * 1000 // phase_rps,
                       warmup=phase != "formal")
            trace_rows.append(row)
            labels.append({"global_i": ordinal, "phase": phase, "phase_i": local + 1,
                           "category": category, "original_case": case,
                           "trace_row_sha256": hashlib.sha256(canonical(row)).hexdigest()})
        body = b"".join(canonical(row) + b"\n" for row in trace_rows)
        name = phase + "-trace.jsonl"
        (out / name).write_bytes(body)
        files[name] = {"path": str(out / name), "sha256": hashlib.sha256(body).hexdigest(),
                       "bytes": len(body), "rows": len(trace_rows)}
    body = b"".join(canonical(label) + b"\n" for label in labels)
    (out / "labels.jsonl").write_bytes(body)
    files["labels.jsonl"] = {"path": str(out / "labels.jsonl"), "sha256": hashlib.sha256(body).hexdigest(),
                             "bytes": len(body), "rows": len(labels)}
    result = {"schema": "extreme_load_workload_v1", "scenario": scenario, "rps": rps,
              "source_rps": 1, "warmup_rps": warmup_rps, "seed": original_manifest["seed"],
              "formal_seconds": seconds, "formal": count, "source": 4, "warmup": 64,
              "formal_NEW": len(new_intents["formal"]), "formal_REPEAT": count - len(new_intents["formal"]),
              "files": files, "frozen_v9_manifest_sha256": sha(_absolute(data_root) / "manifest.json"),
              "original_generator_sha256": original_manifest["generator_sha256"],
              "generator_sha256": sha(__file__), "extended_formal_rows": extensions,
              "NEW_intents_unique": len(new_intents["formal"]),
              "warmup_NEW_disjoint": True, "all_non_hot_prompts_unique": scenario != "hot",
              "input_construction": "v9 frozen prefix, retimed; extension uses only unused original grammar and answer-changing arithmetic slots",
              "workunit_distribution": "unchanged Mock tokens-min20/tokens-max80; verify actual complete outputs, never infer equal per-request lengths",
              "labels_limit": original_manifest["label_limitation"],
              "hot_limit": "Four real frozen producer bodies; workunit histogram can differ from newly generated mixed/MISS samples" if scenario == "hot" else None}
    (out / "manifest.json").write_bytes(canonical(result) + b"\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--rps", required=True, type=int)
    parser.add_argument("--seconds", required=True, type=int)
    parser.add_argument("--scenario", choices=("mixed", "miss", "hot"), default="mixed")
    parser.add_argument("--generator")
    parser.add_argument("--warmup-rps", type=int)
    args = parser.parse_args()
    result = build_workload(args.data_root, args.out, args.rps, args.seconds, args.scenario,
                            args.generator, args.warmup_rps)
    print(json.dumps({"manifest": str(Path(args.out) / "manifest.json"),
                      "sha256": sha(Path(args.out) / "manifest.json"), "formal": result["formal"]}))


if __name__ == "__main__":
    main()
