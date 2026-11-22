"""Only offline file preparation and py_compile; never imports native harness."""
import ast
import hashlib
import json
import py_compile
import shutil
from pathlib import Path

E = Path(__file__).resolve().parent
M = E.parent
TEAM = M.parent
OLD = M / "round06-query-facts-native"
def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
def read(path):
    return json.loads(Path(path).read_text("utf-8-sig"))
def save(name, value):
    (E / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")

assert not (E / "preparation.json").exists()
declaration = TEAM / "round08-screen-predeclaration.json"
assert read(declaration)["state"] == "PREDECLARED_NOT_GRANTED"
copied = []
for name in ("base.py", "helper.py", "owned_native.py", "console_control_v5.py", "mock_judge.py", "sample_resources.py", "audit.py", "functional_gate.py", "B.json", "functional-config.json"):
    shutil.copy2(OLD / name, E / name)
    assert sha(E / name) == sha(OLD / name)
    copied.append(dict(path=name, source=str(OLD / name), sha256=sha(E / name), byte_identical=True))
shutil.copytree(OLD / "profile", E / "profile")
audit = (OLD / "functional_audit.py").read_text("utf-8")
assert audit.count("r06-query-facts-native") == 1
(E / "functional_audit.py").write_text(audit.replace("r06-query-facts-native", "r08-projection-reuse-native"), encoding="utf-8")
old = (OLD / "controller.py").read_text("utf-8")
tree = ast.parse(old)
function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "prepare")
lines = old.splitlines(keepends=True)
driver = "".join(lines[:function.lineno-1]) + "def prepare():\n    from intake import prepare as bound_intake\n    return bound_intake(E,RUNTIME)\n\n" + "".join(lines[function.end_lineno:])
driver = driver.replace("r06-query-facts-native", "r08-projection-reuse-native").replace("query-facts", "projection-reuse")
driver = driver[:driver.index("if __name__=='__main__':")] + "if __name__=='__main__':\n    raise SystemExit('Use ticket-gated controller.py only')\n"
driver = driver.replace("started=time.monotonic();c.END=started+900", "started=time.monotonic();wall=c.read(E/'bindings.json')['native_wall_seconds'];assert type(wall) is int and wall>0;c.END=started+wall")
driver = driver.replace("within_900s", "within_ticket_wall").replace("out['elapsed_seconds']<=900", "out['elapsed_seconds']<=wall")
ast.parse(driver)
(E / "driver.py").write_text(driver, encoding="utf-8")
control = M / "round07-worker-duration/bin/gateway-observe-rerank-fixed.exe"
assert sha(control) == "cdf05facca15d8df634968b99d2ee762fcb3f3ad48c821b6e74eee58a1dc7a50"
candidate = {key:None for key in ("binary_path","binary_sha256","source_path","source_pins_path","source_pins_sha256","patch_path","patch_sha256","build_receipt_path","build_receipt_sha256","build_status","root_qualification_path","root_qualification_sha256","qualification_status_field","qualification_status")}
save("bindings.json",dict(state="PENDING_SEALED_CANDIDATE_BUILD_REVIEW_AND_NATIVE_TICKET", predeclaration_sha256=sha(declaration),
    control=dict(binary_path=str(control),binary_sha256=sha(control)),candidate=candidate,native_ticket_path=None,native_ticket_sha256=None,native_wall_seconds=None))
syntax = E / "syntax"
syntax.mkdir()
for path in E.glob("*.py"):
    py_compile.compile(str(path),cfile=str(syntax/(path.name+"c")),doraise=True)
save("preparation.json",dict(status="PREPARED_OFFLINE_ONLY_NOT_GRANTED", predeclaration_path=str(declaration),predeclaration_sha256=sha(declaration),
    artifact_root=str(E),planned_runtime_root=str(TEAM/"r08-projection-reuse-native"),runtime_created=False,candidate_bindings="ALL_NULL_PENDING_REAL_HANDOFF",
    inherited_logic=["R06 exact5case gate byte-identical", "R06 base/audit/pair/run ABBA unchanged except intake/path/wall binding", "functional audit runtime path rebound"],
    copied_byte_identical=copied,control_binary_SHA256=sha(control),candidate_binary_SHA256=None,banks_copied=0,binaries_copied=0,
    native_ticket=None,native_wall_seconds=None,plan=["candidate functional5", "A1", "B1", "B2 onlyif firstpairPASS", "A2 onlyif firstpairPASS"],
    score=dict(C=32,dispatch_seconds=60,grace_seconds=120,strict_P99_improvement_gt=.02,TPOT_originTPOT_originITL_ratio_max=1.02,RPS_ratio_min=.98,quality_errors=0,all_startup_first32_retained=True,original4primes_excluded=True,output_units=128,observationOFF_both=True),
    functional_observationON=True,CPU_pprof_goroutine_M13trace=False,original_M13_SHA256="3c7b09c198db79a0dc8fc559348fa71ce47a8901112f9813345e8cb539c3b814",
    ordinary_fresh_full_banks_planned=5,Go_build_test_checkconfig_native_HTTP_services_load="NOT_RUN",py_compile="PASS_ALL_PREPARED_PY_FILES",
    execution="controller.py run fails closed before native imports when bindings missing; separate sealed build and native tickets still required",
    old_R07_or_R06_files_modified=False,formal_pairs=0,real_GPU="NOT_RUN"))
save("manifest.json",dict(state="OFFLINE_PREPARATION_ONLY",sha256={str(path.relative_to(E)):sha(path) for path in E.rglob("*") if path.is_file() and path.name != "manifest.json"}))
print(json.dumps(dict(status="PREPARED_OFFLINE_ONLY_NOT_GRANTED",py_compile="PASS",scripts_SHA256={path.name:sha(path) for path in E.glob("*.py")},banks_copied=0,native="NOT_RUN")))
