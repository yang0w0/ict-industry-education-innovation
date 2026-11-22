"""Restore the frozen gateway or verify the sealed overlay in an existing checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OLD=ROOT/"routecache-joint4030-local-20261118"
SRC=HERE/"src"
REPO=ROOT/"routecache-stage-delivery-20261106"/"ch15-main"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="check the existing base and sealed overlay without writing")
    args = parser.parse_args()
    build=json.loads((OLD/"build-receipt.json").read_bytes())
    manifest=OLD/"source-manifest.json"
    delta=OLD/"source-delta.tar.gz"
    for path, key in ((manifest, "source_manifest_sha256"), (delta, "source_delta_sha256"), (OLD/"gateway-candidate", "binary_sha256")):
        if sha(path) != build[key]:
            raise SystemExit(f"frozen artifact hash mismatch: {path.name}")
    if args.verify:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SRC, text=True).strip()
        if head != build["base_commit"]:
            raise SystemExit("checkout base does not match the build receipt")
    else:
        subprocess.run(["git","clone","--quiet","--shared","--no-checkout",str(REPO),str(SRC)],check=True)
        subprocess.run(["git","-c","core.autocrlf=false","checkout","--quiet","--detach",build["base_commit"]],cwd=SRC,check=True)
    files=json.loads(manifest.read_bytes())["files"]
    seen=set()
    with tarfile.open(delta) as archive:
        for member in archive.getmembers():
            if not member.isfile() or not member.name.startswith("source/"):continue
            name=member.name.removeprefix("source/")
            target=(SRC/name).resolve()
            if not target.is_relative_to(SRC) or name not in files or name in seen:
                raise SystemExit(f"unexpected source delta entry: {name}")
            data=archive.extractfile(member).read()
            if hashlib.sha256(data).hexdigest()!=files[name]:
                raise SystemExit(f"source delta hash mismatch: {name}")
            if args.verify:
                if not target.is_file() or sha(target)!=files[name]:
                    raise SystemExit(f"checkout overlay hash mismatch: {name}")
            else:
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
            seen.add(name)
    if seen!=set(files):
        raise SystemExit("source delta does not cover the manifest")
    print(f"{'Verified' if args.verify else 'Restored'} {len(seen)} sealed overlay files at {build['base_commit']}")
