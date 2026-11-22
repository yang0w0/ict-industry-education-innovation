"""Synthetic parser controls only. Never creates the actual Go output directory."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import check_split_bench_v9a as oracle

ROOT = Path(__file__).resolve().parent


def main():
    for name in ("run_stage1_v9a.py", "check_split_bench_v9a.py", "bind_request_v9a.py", "selfcheck_split_v9a.py"):
        ast.parse((ROOT/name).read_text(encoding="utf-8-sig"), filename=name)
    folder = ROOT/"offline-parser-controls-09a/SYNTHETIC-NOT-GO"
    folder.mkdir(parents=True, exist_ok=False)
    point = {"valid": True, "admitted": 1, "do_started": 0, "elapsed_ns": 10, "unix_ns": 100}
    identity = {"epoch": "SYNTHETIC-NOT-GO", "generation": 1}
    off = {"v": 1, "attempts": [{"wrote_request_count": 0}]}
    on = {"v": 1, "attempts": [{"capacity": {"valid": True, "choice_do_ordinal": 1, "identity": identity, "selected": point, "actual_do": dict(point, do_started=1)}}], "capacity_choices": [{"valid": True, "choice_do_count": 1, "selected": point, "observation": {"identity": identity, "sample": {"valid": False, "unknown": "missing_sample"}}}]}
    encoded = {arm: json.dumps(value, separators=(",", ":")).encode() for arm, value in (("OFF", off), ("ON", on))}
    def write_original():
        for arm, raw in encoded.items(): (folder/("capacity-"+arm+".expected.json")).write_bytes(raw)
    write_original()
    lines = ["goos: windows", "goarch: amd64", "pkg: "+oracle.PACKAGE, "cpu: SYNTHETIC PARSER CONTROL"]
    for function in oracle.FUNCTIONS:
        for arm in ("OFF", "ON"):
            unit = "snapshotbytes_last" if function == oracle.FUNCTIONS[1] else "logbytes/op"
            for _ in range(3): lines.append(f"{function}/{arm}-2 10 100 ns/op 2 B/op 1 allocs/op {len(encoded[arm])} {unit}")
    lines += ["PASS", "ok "+oracle.PACKAGE+" 1.000s"]
    text = "\n".join(lines)
    assert len(oracle.check(text, folder)["rows"]) == 18
    checked = []
    def reject(name, changed_text=text):
        try: oracle.check(changed_text, folder)
        except (ValueError, KeyError, TypeError): checked.append(name)
        else: raise AssertionError("accepted negative control: "+name)
    reject("missing_row", "\n".join(lines[:4]+lines[5:]))
    reject("extra_row", text+"\n"+lines[4])
    reject("wrong_unit", text.replace("ns/op", "ms/op", 1))
    reject("nonfinite", text.replace("100 ns/op", "NaN ns/op", 1))
    fractional = list(lines)
    fractional[4] = fractional[4].replace(str(len(encoded["OFF"]))+" logbytes/op", "375.25 logbytes/op")
    assert len(oracle.check("\n".join(fractional), folder)["rows"]) == 18
    reject("capture_fractional_bytes", text.replace(str(len(encoded["OFF"]))+" snapshotbytes_last", "1.5 snapshotbytes_last", 1))
    marshal = lines[16]
    assert marshal.startswith(oracle.FUNCTIONS[2]+"/OFF-2")
    reject("marshal_fractional_bytes", text.replace(marshal, marshal.replace(str(len(encoded["OFF"]))+" logbytes/op", "1.5 logbytes/op"), 1))
    reject("wrong_os", text.replace("goos: windows", "goos: linux"))
    reject("failure_line", text+"\nFAIL")
    reject("duplicate_pass", text+"\nPASS")
    reject("marshal_bytes", text.replace(str(len(encoded["ON"]))+" logbytes/op", "1 logbytes/op"))
    path = folder/"capacity-ON.expected.json"
    altered = copy.deepcopy(on); altered["capacity_choices"][0]["observation"]["sample"]["valid"] = True
    path.write_text(json.dumps(altered), encoding="utf-8"); reject("rewritten_unknown"); write_original()
    altered = copy.deepcopy(on); altered["attempts"][0]["capacity"]["choice_do_ordinal"] = True
    path.write_text(json.dumps(altered), encoding="utf-8"); reject("boolean_counter"); write_original()
    extra = folder/"extra.json"; extra.write_text("{}", encoding="utf-8"); reject("extra_fixture")
    receipt = {"scope": "SYNTHETIC_PARSER_CONTROLS_ONLY_NOT_GO_BENCHMARK", "AST": "PASS", "positive_rows": 18, "whole_fractional_logbytes_positive": True, "rejected": checked, "runtime_fixtures_created": False, "Go": "NOT_RUN", "oracle_sha256": hashlib.sha256((ROOT/"check_split_bench_v9a.py").read_bytes()).hexdigest()}
    target = ROOT/"OFFLINE-SPLIT-PARSER-CHECK-09a.json"
    assert not target.exists()
    target.write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__": main()
