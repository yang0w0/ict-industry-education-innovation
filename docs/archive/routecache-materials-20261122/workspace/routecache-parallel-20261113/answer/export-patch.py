"""Export byte-bound source and a small logical patch against sealed v7."""
import difflib
import hashlib
import json
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parent
source = root / "source"
baseline = json.loads((root / "BASELINE.json").read_text(encoding="utf-8"))
digest = lambda value: hashlib.sha256(value).hexdigest()
archive = Path(baseline["source_zip"])
assert digest(archive.read_bytes()) == baseline["sha256"]
files = {p.relative_to(source).as_posix(): p.read_bytes() for p in source.rglob("*") if p.is_file()}
patch, changed, originals, newline = [], [], {}, {}
with zipfile.ZipFile(archive) as z:
    old = {name: z.read(name) for name in z.namelist()}
for name, value in sorted(files.items()):
    if old.get(name) == value:
        continue
    changed.append(name)
    prior = old.get(name, b"")
    originals[name] = digest(prior) if name in old else None
    if b"\r\n" in prior:
        newline[name] = "normalize baseline CRLF to LF before git apply"
    patch.append(f"diff --git a/{name} b/{name}\n")
    if name not in old:
        patch.append("new file mode 100644\n")
    patch.extend(difflib.unified_diff(prior.decode("utf-8").replace("\r\n", "\n").splitlines(keepends=True), value.decode("utf-8").replace("\r\n", "\n").splitlines(keepends=True), fromfile=f"a/{name}" if name in old else "/dev/null", tofile=f"b/{name}"))
out = root / "delivery"
out.mkdir(exist_ok=True)
(out / "changes.patch").write_text("".join(patch), encoding="utf-8", newline="\n")
with zipfile.ZipFile(out / "source.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name, value in sorted(files.items()):
        info = zipfile.ZipInfo(name, (2026, 11, 13, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, value)
metadata = {"baseline": baseline, "source_zip_sha256": digest((out / "source.zip").read_bytes()), "patch_sha256": digest((out / "changes.patch").read_bytes()), "files": len(files), "changed": changed, "original_changed_sha256": originals, "prepare_newlines": newline, "restore_crlf": [name for name in changed if b"\r\n" in files[name]], "files_sha256": {name: digest(value) for name, value in sorted(files.items())}}
(out / "EXPORT.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in metadata.items() if k not in ["files_sha256", "baseline", "original_changed_sha256"]}, indent=2))
