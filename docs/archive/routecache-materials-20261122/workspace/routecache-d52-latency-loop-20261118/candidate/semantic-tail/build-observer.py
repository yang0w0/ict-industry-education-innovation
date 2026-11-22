"""Build the Linux diagnostic only after reproducing the actual control binary."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

here=Path(__file__).resolve().parent
workspace=here.parents[2]
frozen=workspace/"routecache-joint4030-local-20261118"
repo=workspace/"routecache-stage-delivery-20261106"/"ch15-main"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    receipt=json.loads((frozen/"build-receipt.json").read_bytes())
    baseline=receipt["binary_sha256"]
    sources=frozen/"source-delta.tar.gz"
    manifest=frozen/"source-manifest.json"
    if sha(sources)!=receipt["source_delta_sha256"] or sha(manifest)!=receipt["source_manifest_sha256"] or sha(frozen/"gateway-candidate")!=baseline:
        raise ValueError("historical source or binary failed verification")
    patch=here/"observe-speculative-worker.patch"
    if sha(patch)!=json.loads((here/"observer-receipt.json").read_bytes())["patch_sha256"]:
        raise ValueError("observation patch differs from tested version")
    env=dict(os.environ,GOTOOLCHAIN=receipt["go_version"],CGO_ENABLED="0",GOOS="linux",GOARCH="amd64",GOAMD64="v1",
             GOFLAGS="",GOWORK="off",GOPROXY="off")
    with tempfile.TemporaryDirectory(dir=here) as td:
        root=Path(td).resolve()
        assert root.parent==here
        tree=root/"historical"
        subprocess.run(["git","clone","-q","--shared","--no-checkout",str(repo),str(tree)],check=True)
        subprocess.run(["git","-c","core.autocrlf=false","checkout","-q","--detach",receipt["base_commit"]],cwd=tree,check=True)
        entries=json.loads(manifest.read_bytes())["files"]
        placed=set()
        with tarfile.open(sources) as ar:
            for member in ar.getmembers():
                if not member.isfile() or member.name in ("source-manifest.json","tracked-changes.patch"): continue
                name=member.name.removeprefix("source/")
                dest=(tree/name).resolve()
                if name not in entries or not dest.is_relative_to(tree) or name in placed: raise ValueError("unbound source entry")
                data=ar.extractfile(member).read()
                if hashlib.sha256(data).hexdigest()!=entries[name]: raise ValueError("source entry SHA mismatch")
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(data)
                placed.add(name)
        if placed!=set(entries): raise ValueError("incomplete source snapshot")
        for name in ("control","observer"):
            if name=="observer":
                subprocess.run(["git","apply","--whitespace=error",str(patch)],cwd=tree,check=True)
            binary=root/name
            subprocess.run(["go","build","-trimpath","-o",str(binary),"./cmd/gateway"],cwd=tree,check=True,env=env)
            if name=="control":
                rebuilt=sha(binary)
                if rebuilt!=baseline: raise ValueError("rebuilt control SHA differs: "+rebuilt)
            else:
                artifact=here/"gateway-observe-semantic-tail"
                binary.replace(artifact)
    proof=dict(control_sha256=baseline,reproduced_control_sha256=rebuilt,source_base_commit=receipt["base_commit"],
               source_manifest_sha256=sha(manifest),source_delta_sha256=sha(sources),patch_sha256=sha(patch),
               diagnostic_binary_sha256=sha(artifact),go_toolchain=env["GOTOOLCHAIN"],goos=env["GOOS"],goarch=env["GOARCH"])
    (here/"build-receipt.json").write_text(json.dumps(proof,indent=2),encoding="utf8")
    print(rebuilt,proof["diagnostic_binary_sha256"])


if __name__=="__main__":
    main()
