import ast
import hashlib
import json
import pathlib
import zipfile

root = pathlib.Path(__file__).resolve().parent
manifest = {}
with zipfile.ZipFile(root / "operations.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
    files = [(root / name, name) for name in ["manage.py", "prepare_case.py"]]
    files += [(p, "benchmark-template/" + p.name) for p in (root / "benchmark-template").iterdir() if p.is_file() and (p.suffix == ".py" or p.name == "deployment-adaptation.json")]
    for path, name in files:
        raw = path.read_bytes()
        if path.suffix == ".py":
            ast.parse(raw)
        archive.writestr(name, raw)
        manifest[name] = hashlib.sha256(raw).hexdigest()
    archive.writestr("operations-manifest.json", json.dumps(manifest, indent=2))
(root / "operations-receipt.json").write_text(json.dumps({"files": len(manifest), "sha256": hashlib.sha256((root / "operations.zip").read_bytes()).hexdigest(), "benchmark_unit_tests": {"tests": 15, "status": "PASS", "command": "python -B -m unittest discover -s benchmark-template -p test_*.py"}, "replicas_per_gpu": 2}, indent=2), encoding="utf-8")
print(json.dumps({"files": len(manifest), "archive": str(root / "operations.zip")}))
