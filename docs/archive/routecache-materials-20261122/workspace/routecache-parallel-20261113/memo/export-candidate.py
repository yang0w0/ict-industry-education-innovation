"""Package reviewable source and exact byte maps; never mark untested code PASS."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parent


def sha(raw):return hashlib.sha256(raw).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",default="candidate-precheck-01");parser.add_argument("--source-dir",default="source-current");parser.add_argument("--baseline",default="BASELINE-CURRENT.json");args=parser.parse_args()
    assert Path(args.out).name==args.out and args.out not in (".","..")
    out=ROOT/args.out;out.mkdir(exist_ok=False)
    baseline=json.loads((ROOT/args.baseline).read_text(encoding="utf-8"))
    original=Path(baseline["archive"])
    assert sha(original.read_bytes())==baseline["archive_sha256"]
    source=(ROOT/args.source_dir).resolve()
    assert ROOT.resolve() in source.parents
    current={p.relative_to(source).as_posix():p.read_bytes() for p in sorted(source.rglob("*")) if p.is_file()}
    changed={name:raw for name,raw in current.items() if baseline["source_files"].get(name)!=sha(raw)}
    before_files={}
    patch=[]
    with zipfile.ZipFile(original) as before:
        for name,raw in changed.items():
            if name in before.namelist():before_files[name]=before.read(name)
            old=before.read(name).decode("utf-8-sig").splitlines(keepends=True) if name in before.namelist() else []
            patch.extend(difflib.unified_diff(old,raw.decode("utf-8-sig").splitlines(keepends=True),fromfile="a/"+name,tofile="b/"+name))
    (out/"changes.patch").write_text("".join(patch),encoding="utf-8",newline="")
    for filename,files in [("source.zip",current),("changed-files.zip",changed),("before-files.zip",before_files)]:
        with zipfile.ZipFile(out/filename,"x",zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
            for name,raw in files.items():archive.writestr(name,raw)
        with zipfile.ZipFile(out/filename) as archive:
            assert all(sha(archive.read(name))==sha(raw) for name,raw in files.items())
    receipt=dict(status="PRECHECK_UNTESTED_NOT_FOR_DEFAULT_ADOPTION",baseline_archive_sha256=baseline["archive_sha256"],files=len(current),
                 source_files={name:sha(raw) for name,raw in current.items()},changed_files={name:dict(before=baseline["source_files"].get(name),after=sha(raw)) for name,raw in changed.items()},
                 assets={p.name:sha(p.read_bytes()) for p in out.iterdir() if p.is_file()},
                 rollback="Disable cache.l3.query_memo.enabled; instrumentation remains. To remove instrumentation restore only changed production files from baseline after reviewing integration conflicts.",
                 checks="Python offline tests/AST/gofmt only; Go/race/native pending explicit window")
    (out/"EXPORT.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("source_files","changed_files")}))


if __name__=="__main__":main()
