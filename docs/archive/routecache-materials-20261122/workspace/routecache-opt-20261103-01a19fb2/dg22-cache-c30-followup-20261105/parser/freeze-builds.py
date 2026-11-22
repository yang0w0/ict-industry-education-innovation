"""Build isolated test executables, retaining prior builds by verified hardlink."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def bindings(overlay):
    replacements = json.loads(overlay.read_text(encoding="utf-8"))["Replace"]
    paths = {overlay, *(Path(x) for x in replacements.values())}
    return {str(path): sha(path) for path in sorted(paths)}


def main():
    source_binding = json.loads((OUT / "source-binding.json").read_text(encoding="utf-8"))
    source = Path(source_binding["source_root"])
    for name, expected in source_binding["sha256"].items():
        assert sha(name) == expected, f"Frozen source/input changed: {name}"
    build = (OUT.parent / "functional/builds").resolve()
    assert build.is_relative_to(ROOT.resolve())
    build.mkdir(exist_ok=True, parents=True)
    go = ROOT.parent / "tools/go127/bin/go.exe"
    receipt = {"schema": "c30_function_build_receipt_v2", "at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "source_root": str(source), "source_unchanged": True, "builds": [], "real_function_executed": False}
    for variant in ["original", "patched"]:
        overlay = OUT / f"overlay-{variant}.json"
        executable = build / f"cache-{variant}.test.exe"
        prior = None
        if executable.exists():
            old_sha = sha(executable)
            archived = build / f"cache-{variant}.pre-{old_sha[:16]}.test.exe"
            if not archived.exists():
                os.link(executable, archived)
            assert os.path.samefile(executable, archived) and sha(archived) == old_sha
            prior = {"path": str(archived), "sha256": old_sha, "bytes": archived.stat().st_size,
                     "preservation": "verified hardlink before unlinking only the current output name; prior build had not executed the real functional test"}
            executable.unlink()
        before = bindings(overlay)
        command = [str(go), "test", "-c", "-overlay", str(overlay), "-o", str(executable), "./internal/cache"]
        log = build / f"compile-{variant}-budget.log"
        with log.open("wb") as output:
            process = subprocess.run(command, cwd=source, stdout=output, stderr=subprocess.STDOUT, timeout=120)
        after = bindings(overlay)
        row = {"variant": variant, "binary_path": str(executable), "path": str(executable),
               "build_exit_code": process.returncode, "build_source_sha256": before,
               "build_source_sha256_after": after, "source_hashes_equal": before == after,
               "command": command, "log": str(log), "prior": prior}
        assert process.returncode == 0 and before == after
        row.update({"sha256": sha(executable), "binary_sha256": sha(executable),
                    "bytes": executable.stat().st_size, "binary_bytes": executable.stat().st_size})
        receipt["builds"].append(row)
    for name, expected in source_binding["sha256"].items():
        assert sha(name) == expected
    for name in ["function-protocol.json", "function_lookup_test.go", "parser_inventory_test.go", "parser-overlay.patch"]:
        receipt.setdefault("prepared_asset_sha256", {})[str(OUT / name)] = sha(OUT / name)
    path = build / "build-receipt.json"
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(path), "builds": [{"variant":r["variant"],"path":r["path"],"bytes":r["bytes"],"sha256":r["sha256"]} for r in receipt["builds"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
