"""Seal this private offline preparation, without changing inherited artifacts."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
target = ROOT / "delivery-manifest.json"
if target.exists():
    raise FileExistsError("delivery manifest already exists")
original = ROOT / "../../l3-retrieval-opt-20261111-01/fresh-v7-audit"
vendors = ("independent_oracle.py", "body_interpreter.py")
for name in vendors:
    if sha(ROOT / "vendor" / name) != sha(original / name):
        raise ValueError("inherited independent oracle changed")
files = {path.relative_to(ROOT).as_posix(): sha(path) for path in sorted(ROOT.rglob("*"))
         if path.is_file() and "__pycache__" not in path.parts}
receipt = json.loads((ROOT / "checks-01/receipt.json").read_text(encoding="utf-8"))
report = json.loads((ROOT / "controls-check-01/report.json").read_text(encoding="utf-8"))
manifest = dict(schema="independent_quality_preparation_delivery_v1", files=files,
                inherited_vendor_sha256={name: sha(original / name) for name in vendors},
                inherited_source="../../l3-retrieval-opt-20261111-01/fresh-v7-audit",
                legacy_verifier_component_receipt_sha256=sha(ROOT / "../../verifier-complete-20261112-01/FINAL-RECEIPT.json"),
                legacy_verifier_receipt_qualifies_new_candidate=False,
                offline_tool_checks=receipt["status"], observations_synthetic=True,
                actual_gateway_requests=0, actual_http_requests=0, go_commands=0,
                candidate_quality="NOT_RUN", native_sse_adapter="NOT_IMPLEMENTED",
                native_selected_source_binding="NOT_IMPLEMENTED", proved_safe_reuses=report["proved_safe_reuses"],
                original_performance_population=91947, original_performance_business_truth="UNKNOWN",
                private_holdout_read=False, developer_controls_are_final_holdout=False)
with target.open("x", encoding="utf-8") as stream:
    json.dump(manifest, stream, ensure_ascii=False, indent=2)
print(json.dumps(dict(status=manifest["offline_tool_checks"], files=len(files), proved_safe_reuses=0,
                      candidate_quality="NOT_RUN", manifest_sha256=sha(target))))
