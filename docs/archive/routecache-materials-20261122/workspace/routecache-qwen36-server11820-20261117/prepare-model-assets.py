import hashlib
import json
import pathlib
import shutil
import tarfile
import urllib.request

root = pathlib.Path(__file__).resolve().parent
previous = root.parent / "routecache-qwen36-int4-c32-c1024-20261116"
manifest = json.loads((previous / "model-manifest.json").read_text(encoding="utf-8"))
(root / "model-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
target = root / "model-metadata"
target.mkdir(exist_ok=True)
for item in manifest["files"]:
    if item["sha256"]:
        continue
    dest = target / item["path"]
    cached = previous / "model-metadata" / item["path"]
    if not dest.exists():
        if cached.is_file():
            shutil.copy2(cached, dest)
        else:
            url = manifest["source"] + "/resolve/" + manifest["revision"] + "/" + item["path"] + "?download=true"
            with urllib.request.urlopen(url, timeout=45) as response:
                dest.write_bytes(response.read())
    raw = dest.read_bytes()
    assert len(raw) == item["size"], item["path"]
    assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == item["git_blob_id"], item["path"]
    print("VERIFIED " + item["path"], flush=True)
with tarfile.open(root / "model-metadata.tar.gz", "w:gz") as archive:
    for item in manifest["files"]:
        if not item["sha256"]:
            archive.add(target / item["path"], arcname=item["path"])
print("MODEL_METADATA_READY", flush=True)
