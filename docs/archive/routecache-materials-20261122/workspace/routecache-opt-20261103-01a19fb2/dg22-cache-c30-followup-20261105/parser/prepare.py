"""Prepare isolated Go overlays and an offline parser inventory; no compilation."""
from pathlib import Path
import csv
import hashlib
import json

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    seal = json.loads((ROOT / "scheduler-followup-20261105/native-dg22/source-candidate.json").read_text(encoding="utf-8"))
    source = Path(seal["source_root"])
    rows = []
    path = ROOT / "dg22-cache-c30-20261105/audit/missing-slot-all.csv"
    for row in csv.DictReader(path.open(encoding="utf-8-sig")):
        prime = json.loads(row["available_prime_source"])
        rows.append({"arm": int(row["arm"]), "input_id": row["fixed_input_id"],
                     "response_request_id": row["response_request_id"], "query": row["query"],
                     "source_question": prime["source_question"],
                     "source_json": prime["source_json"], "source_sse": prime["source_sse"],
                     "source_payload_sha256": prime["payload_sha256"]})
    assert len(rows) == 544
    (OUT / "opportunities.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    names = ["semantic_question_fact.go", "semantic_embedding_question.go"]
    for kind in ["original", "patched"]:
        (OUT / kind).mkdir(exist_ok=True)
        for name in names:
            dest = OUT / kind / name
            if not dest.exists():
                dest.write_bytes((source / "internal/cache" / name).read_bytes())
    test = str(source / "internal/cache/semantic_c30_parser_inventory_test.go")
    for kind in ["original", "patched"]:
        replace = {str(source / "internal/cache" / name): str(OUT / kind / name) for name in names}
        replace[test] = str(OUT / "parser_inventory_test.go")
        replace[str(source / "internal/cache/semantic_c30_function_lookup_test.go")] = str(OUT / "function_lookup_test.go")
        (OUT / f"overlay-{kind}.json").write_text(json.dumps({"Replace": replace}, indent=2) + "\n", encoding="utf-8")
    manifest = {str(p): sha(p) for p in sorted((source / "internal/cache").glob("*.go"))}
    manifest[str(path)] = sha(path)
    manifest[str(source / "go.mod")] = sha(source / "go.mod")
    (OUT / "source-binding.json").write_text(json.dumps({"source_root": str(source), "sha256": manifest,
        "scope": "Only M8 module was read. Original sources are untouched; overlays are independent new files.",
        "input_rows": len(rows), "unique_query_texts": len({r["query"] for r in rows})}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"source_root": str(source), "input_rows": len(rows), "prepared": True}))


if __name__ == "__main__":
    main()
