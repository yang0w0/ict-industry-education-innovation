import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from datetime import datetime, timezone

fixture = Path(__file__).resolve().parent
round_dir = fixture.parent
repo = round_dir.parent.parent / "routecache-main-integration-20261102-5c07abf"
seal = json.loads((round_dir / "candidate-v7.json").read_text(encoding="utf-8"))
parent = json.loads((round_dir.parent / "round-001/candidate-v4.json").read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {p: sha(repo / p) for p in seal["source_files"]}
if before != seal["source_files"]:
    raise RuntimeError("Frozen v7 source mismatch")

files = ["internal/cache/semantic.go", "internal/cache/semantic_embedding_flight.go", "internal/cache/semantic_runtime_regression_test.go"]
v4root = fixture / "v4"
for name in files:
    target = v4root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(repo / name, target)
reverse = subprocess.run(["git", "apply", "--reverse", *["--include=" + name for name in files], str(round_dir / "m8-patch-v7.diff")], cwd=v4root, capture_output=True, text=True)
if reverse.returncode:
    raise RuntimeError(reverse.stderr)
for name in files:
    path = v4root / name
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
if sha(v4root / files[0]) != parent["source_files"][files[0]]:
    raise RuntimeError("Reconstructed semantic.go does not match v4 receipt")

source = (repo / files[0]).read_text(encoding="utf-8")
v4source = (v4root / files[0]).read_text(encoding="utf-8")
functions = ["semanticEntryFrom", "semanticProfileEntries", "semanticRecordKey", "semanticID", "qdrantSemanticStore.Put"]
def function(text, name):
    if "." in name:
        receiver, method = name.split(".")
        pattern = r"^func \(\w+ \*" + receiver + r"\) " + method + r"\("
    else:
        pattern = r"^func " + name + r"\("
    match = re.search(pattern, text, re.M)
    if not match:
        raise RuntimeError("Missing function " + name)
    end = text.find("\nfunc ", match.start() + 1)
    return text[match.start():end if end >= 0 else len(text)].rstrip()
equal_functions = {name: function(source, name) == function(v4source, name) for name in functions}
if not all(equal_functions.values()):
    raise RuntimeError("Metadata function changed")

empty = fixture / "excluded_test.go"
empty.write_text("package cache\n", encoding="utf-8")
go = round_dir.parent.parent / "tools/go127/bin/go.exe"
env = dict(os.environ, CGO_ENABLED="0", GOMAXPROCS="4")
observed = {}
run_evidence = {}
for version in ["v4", "v7"]:
    replace = {str(repo / "internal/cache/zz_profile_metadata_audit_test.go"): str(fixture / "profile_metadata_audit_test.go")}
    if version == "v4":
        replace.update({str(repo / name): str(v4root / name) for name in files})
        replace[str(repo / "internal/cache/semantic_embedding_question_test.go")] = str(empty)
    overlay = fixture / ("overlay-" + version + ".json")
    overlay.write_text(json.dumps({"Replace": replace}), encoding="utf-8")
    argv = [str(go), "test", "-overlay", str(overlay), "./internal/cache", "-run", "^TestIndependentProfileMetadataAudit$", "-count=1", "-json", "-timeout", "60s"]
    completed = subprocess.run(argv, cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8")
    output = fixture / ("validation-" + version + ".jsonl")
    output.write_text(completed.stdout, encoding="utf-8")
    (fixture / ("validation-" + version + ".stderr")).write_text(completed.stderr, encoding="utf-8")
    records = {}
    joined = []
    for line in completed.stdout.splitlines():
        event = json.loads(line)
        joined.append(event.get("Output", ""))
    for text in "".join(joined).splitlines():
        if "PROFILE_METADATA_AUDIT " in text:
            record = json.loads(text.split("PROFILE_METADATA_AUDIT ", 1)[1])
            records[record["case"]] = record
    run_evidence[version] = {"argv": argv, "exit_code": completed.returncode, "stdout": str(output.relative_to(round_dir)), "stdout_sha256": sha(output), "stderr": completed.stderr, "cases": len(records)}
    if completed.returncode or len(records) != 6:
        raise RuntimeError("Fixture failed: " + version + " " + completed.stderr + completed.stdout[-3000:])
    observed[version] = records

comparisons = []
for name in observed["v4"]:
    old, new = observed["v4"][name], observed["v7"][name]
    comparisons.append({"case": name, "profile_metadata_equal": old["records"] == new["records"], "profile_count": new["profile_count"], "model_input_changed": old["actual_model_input"] != new["actual_model_input"], "v4_actual_model_input": old["actual_model_input"], "v7_actual_model_input": new["actual_model_input"]})
after = {p: sha(repo / p) for p in before}
report = {"schema": "routecache_profile_metadata_audit_v1", "at_utc": datetime.now(timezone.utc).isoformat(), "production_source_changed": before != after, "source_sha256_before": before, "source_sha256_after": after, "v4_reconstruction": {"method": "Reverse only the v7 incremental patch in independent fixture copies; production source is untouched", "semantic_go_sha256": sha(v4root / files[0]), "matches_parent_v4_receipt": True}, "unchanged_functions": equal_functions, "validation": run_evidence, "comparisons": comparisons, "observed_profiles": observed, "metadata_pollution_found": not all(c["profile_metadata_equal"] for c in comparisons), "limits": "Actual profile HTTP Put and index mutation captured against local synthetic embedding/Qdrant handlers; no real BGE, real Qdrant service or load campaign. Runtime log attribution is delegated separately."}
stage1_path = "internal/cache/semantic_stage1.go"
stage1_head = subprocess.run(["git", "show", "HEAD:" + stage1_path], cwd=repo, capture_output=True, check=True).stdout
report["stage1_unchanged_from_head"] = sha(repo / stage1_path) == hashlib.sha256(stage1_head).hexdigest()
report["question_fact_slots_unchanged_from_v4"] = before["internal/cache/semantic_question_fact.go"] == parent["source_files"]["internal/cache/semantic_question_fact.go"]
report["source_evidence"] = [
    {"path": "internal/cache/semantic.go", "lines": [855, 869], "finding": "embedQuestion receives semanticEntry by value; its question local is used only for the actual embedding request. It returns a vector, not rewritten metadata."},
    {"path": "internal/cache/semantic_embedding_flight.go", "lines": [69, 114], "finding": "run rewrites only its local by-value query.Question, and passes only model-input text to embedding workers. It does not write the caller's semanticEntry or index."},
    {"path": "internal/cache/semantic.go", "lines": [1076, 1116], "finding": "profile builds base from raw SemanticInput (1082), obtains vector separately (1089), creates raw metadata profiles (1095), attaches only Vector/Value/timestamps/ID and writes Put (1105); index.add receives the same raw profile (1115)."},
    {"path": "internal/cache/semantic.go", "lines": [2246, 2260], "finding": "semanticEntryFrom retains dialogue.Question/Evidence/Session and extracts safety/fact Slots from the existing raw-question path."},
    {"path": "internal/cache/semantic.go", "lines": [2341, 2352], "finding": "semanticProfileEntries copies base, chunks only Evidence, and derives Slots from raw Question plus the evidence chunk. No embedding helper call."},
    {"path": "internal/cache/semantic.go", "lines": [4092, 4094], "finding": "Qdrant payload stores raw e.Question/Evidence/Session/Slots; vectors are a separate points field. There is no stored Keywords field."},
    {"path": "internal/cache/semantic_stage1.go", "lines": [268, 302], "finding": "Index metadata clones e.Slots and builds keyword keys from e.Question plus e.Evidence (276); indexed Question/Evidence remain raw (277-278)."},
    {"path": "internal/cache/semantic_stage1.go", "lines": [419, 502], "finding": "Plan first checks ready/freshness (426), fence bucket, then mandatory slot intersections (442-480), and only then raw lexical overlap (483-502)."},
    {"path": "internal/cache/semantic_stage1.go", "lines": [544, 586], "finding": "When a slot intersection becomes empty, rejection cause is the dominant tally over the then-surviving candidate subset. Candidate composition can switch slot_conflict versus missing_slot without changing extraction."},
    {"path": "internal/cache/semantic.go", "lines": [1200, 1236], "finding": "Stage1 planning and definite-MISS return precede admitSemanticLookup. More Stage1 rejections can mechanically reduce requests exposed to admission."},
    {"path": "internal/cache/semantic_dependency_admission.go", "lines": [14, 36], "finding": "Hot embedding memo also selects the existing bounded hot workflow capacity; separating this effect from earlier Stage1 exits requires per-request branch evidence."},
]
report["v4_to_v7_incremental_semantic_go_scope"] = "Only rememberEmbedding and embedQuestion signatures/memo identities, profile's embedQuestion argument and foreground's rememberEmbedding argument differ. The five inspected metadata/identity/payload functions are byte-identical after LF reconstruction; the reconstructed v4 semantic.go SHA matches its sealed receipt."
report["causal_interpretation"] = [
    "The suspected canonical embedding text flowing into stored Question, Slots, lexical keys or candidate index is excluded by inspected call flow and the six-case actual HTTP profile/Put/index comparison (11 profile writes per version).",
    "For the same raw query, identical complete fresh metadata snapshot and sufficient local budget, the unchanged Stage1 implementation sees the same inputs; embedding canonicalization is not called on this path.",
    "Embedding vectors/dense ranks and retrieval results can change. Different HIT/MISS history changes which raw requests later enqueue profiles, while changed computation timing can alter profile completion, refresh visibility, TTL age and which snapshot a request sees. These are plausible indirect paths, not established causes for this run.",
    "Stage1 no_key_overlap is measured only after mandatory slot intersections. Its count depends on the raw lexical keys of that surviving subset, not the whole collection or total point count. slot_conflict/missing_slot similarly depend on the candidate subset and majority attribution.",
    "Index readiness/freshness and index truncation/eviction can switch local rejection to escalation; subsequent admission/embedding/search branches then contribute different terminal counters.",
    "A smaller admission counter is not independently proof of faster admission or higher useful reuse, because Stage1 exits occur first. Aggregate end-of-run point counts alone cannot establish per-request candidate identity, learning distribution or snapshot timing. RID/intent/timing attribution remains with the separate diagnosis agent.",
]
report["conclusion"] = "No production correction is justified for the suspected profile-metadata contamination. Preserve the frozen source and negative Round002 result; use the separately joined per-request evidence to distinguish indirect learning/snapshot/candidate effects. Offline fixtures do not establish real-model quality or performance acceptance."
if report["production_source_changed"]:
    raise RuntimeError("Production source changed during audit")
(round_dir / "profile-metadata-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"metadata_pollution_found": report["metadata_pollution_found"], "comparisons": comparisons, "source_unchanged": before == after, "validation": {k: {"exit_code": v["exit_code"], "cases": v["cases"]} for k,v in run_evidence.items()}}, ensure_ascii=False))
