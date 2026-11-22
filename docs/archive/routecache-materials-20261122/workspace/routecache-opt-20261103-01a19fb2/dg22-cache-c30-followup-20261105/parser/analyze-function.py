"""Evaluate only recorded real-dependency functional results, without new calls."""
from pathlib import Path
import argparse
import csv
import gzip
import importlib.util
import io
import json
from collections import Counter


def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def records(p):
    return [json.loads(line) for line in gzip.open(p, "rt", encoding="utf-8")]


def load_variant(path):
    path = Path(path)
    summary = read_json(path / "summary.json")
    rows = records(path / "requests.jsonl.gz")
    mock = records(path / "mock-http.jsonl.gz")
    assert summary["complete"] and len(rows) == 565
    assert sum(r["phase"] == "opportunity" for r in rows) == 544
    assert sum(r["phase"] == "hard_negative" for r in rows) == 21
    assert len(mock) == summary["actual_Mock_Do_calls"] == 4 + sum(r["actual_Mock_Do_calls"] for r in rows)
    assert len({r["id"] for r in mock}) == len(mock)
    for m in mock:
        assert m["actual_Do_calls"] == 1 and m["http_status"] == 200
        assert m["complete_unix_ns"] > m["start_unix_ns"] and "data: [DONE]" in m["response_sse"]
    for r in rows:
        if r["semantic_hit"]:
            assert r["actual_Mock_Do_calls"] == 0 and r["source_correct"] is True
            assert r["source_visible_before_lookup_unix_ns"] < r["lookup_started_unix_ns"]
        else:
            assert r["actual_Mock_Do_calls"] == 1
        assert not r["query_answer_stored"]
    assert all(not r["semantic_hit"] for r in rows if r["phase"] == "hard_negative")
    visible = read_json(path / "prime-visible-snapshot.json")
    primes = {r["question"]: r["content_sha256"] for r in visible["source_requests"]}
    assert len(primes) == 4 and len(visible["qdrant"]["result"]["points"]) == 4
    return summary, rows, primes, read_json(path / "effective-config.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--patched", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--protocol", type=Path, default=Path(__file__).resolve().parent / "function-protocol.json")
    parser.add_argument("--budget-manifest", required=True, type=Path)
    args = parser.parse_args()
    task=Path(__file__).resolve().parent.parent
    spec=importlib.util.spec_from_file_location("independent_functional_verifier",task/"review/verify-functional-evidence.py")
    verifier=importlib.util.module_from_spec(spec);spec.loader.exec_module(verifier)
    independent_original,_=verifier.verify_variant(args.original.parent,args.protocol)
    independent_patched,_=verifier.verify_variant(args.patched.parent,args.protocol)
    assert independent_original["passed"] and independent_patched["passed"]
    original, o_rows, o_primes, o_cfg = load_variant(args.original)
    patched, p_rows, p_primes, p_cfg = load_variant(args.patched)
    assert o_primes == p_primes, "variant prime content differs"
    for key in ["client_model", "backend_model", "tenant", "model_revision", "extra"]:
        assert o_cfg[key] == p_cfg[key]
    def policy(cfg):
        opts = json.loads(json.dumps(cfg["semantic_options"]))
        opts["Embedding"].pop("Endpoint")
        opts["Reranker"].pop("Endpoint")
        opts["VectorStore"].pop("Address")
        opts["VectorStore"].pop("Collection")
        return opts
    assert policy(o_cfg) == policy(p_cfg), "non-runtime policy changed"
    o_by_id = {(r["arm"], r["response_request_id"]): r for r in o_rows if r["phase"] == "opportunity"}
    p_by_id = {(r["arm"], r["response_request_id"]): r for r in p_rows if r["phase"] == "opportunity"}
    assert set(o_by_id) == set(p_by_id) and len(o_by_id) == 544
    pairs = []
    for key, old in o_by_id.items():
        new = p_by_id[key]
        assert old["query"] == new["query"] and old["input_id"] == new["input_id"]
        assert old["raw_client_body"] == new["raw_client_body"]
        if old["semantic_hit"] and new["semantic_hit"]:
            classification = "BOTH_CORRECT_HIT"
        elif not old["semantic_hit"] and new["semantic_hit"]:
            classification = "RECOVERED_CORRECT_HIT"
        elif old["semantic_hit"] and not new["semantic_hit"]:
            classification = "REGRESSION_TO_ORIGIN"
        else:
            classification = "BOTH_ORIGIN"
        pairs.append({"arm": key[0], "response_request_id": key[1], "input_id": old["input_id"],
                      "query": old["query"], "classification": classification,
                      "original_HIT": old["semantic_hit"], "patched_HIT": new["semantic_hit"],
                      "original_reason": old["semantic_reason"], "patched_reason": new["semantic_reason"],
                      "original_Do": old["actual_Mock_Do_calls"], "patched_Do": new["actual_Mock_Do_calls"],
                      "original_score": old["score"], "patched_score": new["score"],
                      "original_margin": old["margin"], "patched_margin": new["margin"],
                      "original_selected_point_id": old.get("selected_actual_point_id"),
                      "patched_selected_point_id": new.get("selected_actual_point_id"),
                      "embedding_model_input_changed": old["embedding_model_question"] != new["embedding_model_question"],
                      "reranker_model_query_changed": old["reranker_model_query"] != new["reranker_model_query"]})
    unique = {}
    for row in pairs:
        unique.setdefault(row["input_id"], []).append(row)
    assert len(unique) == 297
    old_sources={s["question"]:s for s in independent_original["sources"]}
    new_sources={s["question"]:s for s in independent_patched["sources"]}
    assert set(old_sources)==set(new_sources)
    source_comparison=[]
    for question,old in old_sources.items():
        new=new_sources[question]
        source_comparison.append({"question":question,"original_model_input":old["embedding_model_question"],
            "patched_model_input":new["embedding_model_question"],"original_slots":old["parsed_slots"],"patched_slots":new["parsed_slots"],
            "model_input_equal":old["embedding_model_question"]==new["embedding_model_question"],
            "slots_equal":old["parsed_slots"]==new["parsed_slots"],"raw_client_body_equal":old["raw_client_body"]==new["raw_client_body"],
            "original_value_sha256":old["value_sha256"],"patched_value_sha256":new["value_sha256"],
            "value_sha256_equal":old["value_sha256"]==new["value_sha256"],"message_content_sha256_equal":old["content_sha256"]==new["content_sha256"],
            "original_vector_sha256":old["vector_sha256"],"patched_vector_sha256":new["vector_sha256"],
            "actual_stored_vector_equal":old["actual_stored_vector"]==new["actual_stored_vector"]})
    report = {"scope": "C1 four-prime controlled functionality; real models/Qdrant/Mock, not historical closed-loop recovery or native performance",
              "original": original, "patched": patched,
              "occurrences": len(pairs), "fixed_input_IDs": len(unique),
              "classification": dict(Counter(r["classification"] for r in pairs)),
              "per_arm": {str(a): {"denominator": sum(r["arm"] == a for r in pairs),
                                    "classification": dict(Counter(r["classification"] for r in pairs if r["arm"] == a))} for a in [2, 3]},
              "unique_recovered_in_any_occurrence": sum(any(r["classification"] == "RECOVERED_CORRECT_HIT" for r in rows) for rows in unique.values()),
              "unique_recovered_in_every_occurrence": sum(all(r["classification"] == "RECOVERED_CORRECT_HIT" for r in rows) for rows in unique.values()),
              "embedding_model_input_changed_occurrences": sum(r["embedding_model_input_changed"] for r in pairs),
              "threshold": policy(o_cfg)["Score"]["Threshold"], "margin": policy(o_cfg)["Score"]["Margin"],
              "negative_checks_per_variant": 21, "negative_hits": 0, "prime_message_content_equal_between_variants": True,
              "independent_provenance_verification":{"original":True,"patched":True,"verifier":str(task/"review/verify-functional-evidence.py"),"scope":"Actual source point/value/scopes/replayed bytes and raw Mock evidence recomputed; source_correct flag is not the proof"},
              "source_four_comparison":source_comparison,
              "limitation": "The only available candidates are the four pre-run sources. Historical later competing candidates, timing and cache evolution are absent. No TTFT/TPOT claim follows."}
    if args.output.exists():raise ValueError("Independent analysis output must be fresh")
    csv_buffer=io.StringIO(newline="")
    writer=csv.DictWriter(csv_buffer,fieldnames=list(pairs[0]));writer.writeheader();writer.writerows(pairs)
    lines = ["# Controlled parser functionality", "", report["scope"], "",
             f"Actual paired occurrences: 544; fixed-input IDs: 297; threshold={report['threshold']}, margin={report['margin']} unchanged.", "",
             "|Old arm denominator|Recovery classes|", "|---|---|"]
    for arm, entry in report["per_arm"].items():
        lines.append(f"|{arm}: {entry['denominator']}|{json.dumps(entry['classification'], ensure_ascii=False)}|")
    lines += ["", "Each HIT has zero Mock Do and proved selected source/bytes/scopes/expiry; each MISS has one real completed Mock HTTP Do. All 21 negative mutations per variant MISS. Original/patched prime message bytes match.", "", report["limitation"]]
    spec=importlib.util.spec_from_file_location("shared_functional_output_budget",task/"functional/output_budget.py")
    budget_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(budget_module)
    with budget_module.restore_metadata_budget(args.budget_manifest) as quota:
        quota.write_new_bytes(args.output/"functional-recovery.json",(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8"))
        quota.write_new_bytes(args.output/"paired-recovery.csv",csv_buffer.getvalue().encode("utf-8-sig"))
        quota.write_new_bytes(args.output/"FUNCTIONAL.md",("\n".join(lines)+"\n").encode("utf-8"))
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
