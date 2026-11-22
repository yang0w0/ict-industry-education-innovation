import collections
import hashlib
import itertools
import json
import pathlib
import random
import sys

root = pathlib.Path(__file__).resolve().parent
path = root.parent / "routecache-joint4030-local-20261118/inputs"
archive = {
    "seed.jsonl": "38913d4b710b9eb94e796955801483846268ec959a785fc016243f4fb7b0a782",
    "seed.labels.jsonl": "1e7f417a18d44d4d3daaf9c0c115c1785f2202b7de2adb985e02d61a3ff1480e",
    "main.jsonl": "991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9",
    "main.labels.jsonl": "4f9c2b8dcdc0f024f56b688366060c3c1df573389bf6c73db872dba0ce362c16",
}
selected = {}
roles = collections.Counter()
input_hashes = {}
for scenario in ("seed", "main"):
    payload = path / f"{scenario}.jsonl"
    oracle = path / f"{scenario}.labels.jsonl"
    for p in (payload, oracle):
        with p.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if p.name in archive and actual != archive[p.name]:
            sys.exit(f"D52 archive hash mismatch for {p.name}")
        input_hashes[p.name] = actual
    with payload.open(encoding="utf-8") as inputs, oracle.open(encoding="utf-8") as labels:
        for body_line, label_line in zip(inputs, labels, strict=True):
            body, label = json.loads(body_line), json.loads(label_line)
            canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            if hashlib.sha256(canonical).hexdigest() != label["payload_sha256"]:
                sys.exit(f"payload binding failure at {scenario}:{label['index']}")
            roles.update(m["role"] for m in body["messages"])
            group = (label["kind"], label["length_tier"])
            row = {
                "id": str(label["index"]) if scenario == "main" else str(label["intent_id"]),
                "phase": "seed" if scenario == "seed" else "query",
                "split": str(label["kind"]),
                "expected_answer_id": str(label["answer"]),
                "expected_l3_hit": label["kind"] == "semantic",
                "messages": body["messages"],
                "intent_id": label["intent_id"],
            }
            selected.setdefault(group, []).append(row)
warm_by_intent = collections.defaultdict(list)
for (kind, tier), rows in sorted(selected.items()):
    if kind == "semantic":
        for row in rows:
            if len(warm_by_intent[row["intent_id"]]) < 4:
                warm_by_intent[row["intent_id"]].append(row)
warm_rows = [row for rows in warm_by_intent.values() for row in rows]
warm_ids = {row["id"] for row in warm_rows}
randomizer = random.Random(64)
sample = []
for (kind, tier), rows in sorted(selected.items()):
    population = [row for row in rows if row["id"] not in warm_ids]
    sample += rows if kind == "seed" else randomizer.sample(population, 256)
seeds, queries = [x for x in sample if x["phase"] == "seed"], [x for x in sample if x["phase"] == "query"]
randomizer.shuffle(queries)
with (root / "d52-stratified.jsonl").open("w", encoding="utf-8") as out:
    for row in itertools.chain(seeds, queries):
        out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
with (root / "d52-warmed.jsonl").open("w", encoding="utf-8") as out:
    for row in itertools.chain(seeds, [dict(row, phase="seed", id="warm-"+row["id"]) for row in warm_rows], queries):
        out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
(root / "d52-dataset.json").write_text(json.dumps({
    "input_sha256": input_hashes, "roles_in_full_input": dict(roles),
    "rows_by_kind_tier_in_full_input": {f"{k}/{t}": len(rows) for (k,t), rows in sorted(selected.items())},
    "sample_queries_by_kind": dict(collections.Counter(x["split"] for x in queries)),
    "sample_seeds": len(seeds), "simulated_warm_entries": len(warm_rows), "sample_seed": 64,
}, indent=2) + "\n")
print(f"{len(seeds)} seeds, {len(queries)} queries from verified D52 payloads")
