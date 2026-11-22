"""Seal source-only review artifacts; no executable or service invocation."""
from pathlib import Path
import difflib
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    source = ROOT/"source"
    plan = json.loads((ROOT/"GO-COMMANDS-03.json").read_text(encoding="utf-8"))
    actual = {str(p.relative_to(source)).replace("\\", "/"): sha(p) for p in source.rglob("*") if p.is_file()}
    assert actual == plan["source_full_map"], "unbound source change"
    parent = json.loads((ROOT/"PARENT-FILES-SHA256.json").read_text(encoding="utf-8"))
    changed = {name: digest for name, digest in actual.items() if parent.get(name) != digest}
    assert len(actual) == 897 and len(changed) == 20
    out = ROOT/"draft-source-03"; out.mkdir(exist_ok=False)
    (out/"FILES-SHA256.json").write_text(json.dumps(actual, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    patch = []
    with zipfile.ZipFile(ROOT/"PARENT-SOURCE.zip") as old:
        for name in sorted(changed):
            before = old.read(name).decode("utf-8-sig") if name in parent else ""
            patch.extend(difflib.unified_diff(before.splitlines(keepends=True), (source/name).read_text(encoding="utf-8").splitlines(keepends=True), fromfile="a/"+name, tofile="b/"+name))
    (out/"MINIMAL-CANDIDATE.diff").write_text("".join(patch), encoding="utf-8")
    with zipfile.ZipFile(out/"source.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for name in sorted(actual): archive.write(source/name, name)
    receipt = {"state": "SOURCE_ONLY_NOT_GO_TESTED_NOT_NATIVE_NOT_ADOPTED", "parent_zip_sha256": "2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0", "source_files": 897, "changed_files": changed,
               "source_zip_sha256": sha(out/"source.zip"), "source_map_sha256": sha(out/"FILES-SHA256.json"), "patch_sha256": sha(out/"MINIMAL-CANDIDATE.diff"),
               "window_request_sha256": sha(ROOT/"WINDOW-REQUEST-03.json"), "plan_sha256": sha(ROOT/"GO-COMMANDS-03.json"), "offline_validation_sha256": sha(ROOT/"OFFLINE-VALIDATION-01.json"),
               "go": "NOT_RUN", "gofmt": "NOT_RUN", "native": "NOT_RUN", "route_policy": "R0 unchanged; observer only", "lease": "NONE"}
    (out/"RECEIPT.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"source_files": 897, "changed_files": 20, "source_zip_sha256": receipt["source_zip_sha256"], "receipt_sha256": sha(out/"RECEIPT.json"), "state": receipt["state"]}))


if __name__ == "__main__": main()
