import hashlib
import json
import pathlib
import shutil
import zipfile

root = pathlib.Path(__file__).resolve().parent
owner = root.parent / "routecache-qwen36-improvements-20261116/v5-tail-race"
receipt = json.loads((owner / "package-receipt.json").read_text(encoding="utf-8"))
source = pathlib.Path(receipt["archive"])
assert hashlib.sha256(source.read_bytes()).hexdigest() == receipt["sha256"]
archive = root / "gateway-v5.zip"
shutil.copy2(source, archive)
destination = root / "gateway-v5"
destination.mkdir(exist_ok=True)
with zipfile.ZipFile(archive) as bundle:
    names = bundle.namelist()
    manifest_name = next(name for name in names if name.endswith("file-manifest.json"))
    prefix = manifest_name.removesuffix("file-manifest.json")
    manifest = json.loads(bundle.read(manifest_name))
    for name, digest in manifest.items():
        raw = bundle.read(prefix + name)
        assert hashlib.sha256(raw).hexdigest() == digest, name
        target = destination / name
        assert target.resolve().is_relative_to(destination.resolve())
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (destination / "file-manifest.json").write_bytes(bundle.read(manifest_name))
frozen = {"owner_thread": "01a1e504-fca8-7ab3-90e1-83a04be14098", "owner_title": "分析真机报告并改进", "archive": str(archive), "archive_sha256": receipt["sha256"], "files_verified": len(manifest), "gateway_sha256": manifest["gateway"], "source_sha256": manifest["core-source.tar.gz"], "replicas_per_gpu": 2, "tail_race_default": False}
(root / "gateway-version.json").write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
previous = root.parent / "routecache-qwen36-int4-c32-c1024-20261116"
with zipfile.ZipFile(previous / "evidence.zip") as bundle:
    (root / "base-gateway.json").write_bytes(bundle.read("C32-G/gateway.json"))
    with zipfile.ZipFile(root / "benchmark-prerequisites.zip", "w", compression=zipfile.ZIP_DEFLATED) as output:
        for name in bundle.namelist():
            if name.startswith("inputs/") or name.startswith("pinned-harness/"):
                output.writestr(name, bundle.read(name))
print(json.dumps(frozen, ensure_ascii=False))
