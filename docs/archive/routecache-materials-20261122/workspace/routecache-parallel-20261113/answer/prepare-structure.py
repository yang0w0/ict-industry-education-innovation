"""Restore only sealed documentary support in a separate QA tree."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

root = Path(__file__).resolve().parent
baseline = json.loads((root / "BASELINE.json").read_text(encoding="utf-8"))
support = Path(baseline["source_zip"]).parents[1] / "v6-structure-support-01"
metadata = json.loads((support / "SUPPORT.json").read_text(encoding="utf-8-sig"))
target = root / "structure-source"
shutil.copytree(root / "source", target, dirs_exist_ok=True)
with zipfile.ZipFile(support / "source-support.zip") as archive:
    for name, expected in metadata["files_sha256"].items():
        value = archive.read(name)
        assert hashlib.sha256(value).hexdigest() == expected, name
        path = target / name
        assert not path.exists() or path.read_bytes() == value, name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
(root / "STRUCTURE-SUPPORT.json").write_text(json.dumps({"source": str(support), "support_json_sha256": hashlib.sha256((support / "SUPPORT.json").read_bytes()).hexdigest(), "support_zip_sha256": hashlib.sha256((support / "source-support.zip").read_bytes()).hexdigest(), "files": metadata["files_sha256"], "native_source_unchanged": True}, indent=2), encoding="utf-8")
print("separate structure QA tree ready; sealed support files:", len(metadata["files_sha256"]))
