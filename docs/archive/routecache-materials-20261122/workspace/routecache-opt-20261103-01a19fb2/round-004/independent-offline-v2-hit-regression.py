"""Tiny closed fixture only; proves the HIT guard must take precedence."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

B=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(B))
import miss_diag_verify as v1
import miss_diag_verify_v2 as v2
from test_miss_diagnostic import fixture_closed_scalar_pair, write_fixture_jsonl
from test_miss_diag_verify_v2 import empty_snapshot

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    path,logs=fixture_closed_scalar_pair(root)
    assert logs[1]["cache_status"]=="HIT" and logs[1]["cache_layer"]=="L3"
    logs[1].update(semantic_reason="missing_slot",semantic_observation=empty_snapshot(logs[1]["semantic_observation"]))
    write_fixture_jsonl(path,logs)
    old=v1.verify_pair(root,expected=2);new=v2.verify_pair(root,expected=2)
    proof={"fixture":"actual joined HIT/L3 row plus missing_slot reason and valid empty v1; another row has true observed facts",
        "v1_passed":old["passed"],"v1_issues":old["issues"],"v2_passed":new["passed"],"v2_issues":new["issues"],
        "new_exception_flag":new["arms"]["l3"]["rows"][1]["empty_missing_slot_snapshot_allowed"],
        "analyzer_sha256":hashlib.sha256((B/"miss_diag_verify_v2.py").read_bytes()).hexdigest(),
        "finding":"The missing_slot exception must not exempt a real joined HIT/L3 from its original observed-facts requirement.",
        "no_real_data_or_services_changed":True}
    assert old["passed"] is False and new["passed"] is True
    out=B/"diagnostic-miss-001/offline-v2-hit-bypass-regression.json"
    assert not out.exists();out.write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(proof))
