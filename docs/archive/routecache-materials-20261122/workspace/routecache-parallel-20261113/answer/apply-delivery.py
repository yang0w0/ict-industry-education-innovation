"""Apply delivery only to an exact sealed baseline; verify every output byte."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("target", type=Path)
args = parser.parse_args()
target = args.target.resolve()
metadata = json.loads((root / "delivery/EXPORT.json").read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(root / "delivery/changes.patch") == metadata["patch_sha256"]
for name, expected in metadata["original_changed_sha256"].items():
    p = target / name
    assert (not p.exists()) if expected is None else p.is_file() and sha(p) == expected, name
for name in metadata["prepare_newlines"]:
    p = target / name
    p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "apply", str(root / "delivery/changes.patch")], cwd=target, check=True)
for name in metadata["restore_crlf"]:
    p = target / name
    p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
for name, expected in metadata["files_sha256"].items():
    assert sha(target / name) == expected, name
print("patch reproduced every candidate file SHA:", metadata["files"])
