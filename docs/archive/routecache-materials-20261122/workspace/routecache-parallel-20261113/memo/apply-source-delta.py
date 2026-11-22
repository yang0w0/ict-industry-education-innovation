"""Apply/rollback exact exported memo file bytes after checking every preimage."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def sha(raw):return hashlib.sha256(raw).hexdigest()


def apply_delta(delivery,target,rollback=False):
    delivery=Path(delivery).resolve();target=Path(target).resolve()
    export=json.loads((delivery/"EXPORT.json").read_text(encoding="utf-8"))
    filename="before-files.zip" if rollback else "changed-files.zip"
    archive=delivery/filename
    assert sha(archive.read_bytes())==export["assets"][filename]
    prepared=[]
    with zipfile.ZipFile(archive) as z:
        for name,record in export["changed_files"].items():
            path=(target/name).resolve()
            assert target in path.parents,name
            want=record["after"] if rollback else record["before"]
            current=sha(path.read_bytes()) if path.exists() else None
            assert current==want,f"changed preimage: {name}"
            expected=record["before"] if rollback else record["after"]
            raw=z.read(name) if expected is not None else None
            assert raw is None or sha(raw)==expected,name
            prepared.append((path,raw))
    for path,raw in prepared:
        if raw is None:path.unlink()
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(raw)
    return len(prepared)


def main():
    p=argparse.ArgumentParser();p.add_argument("delivery",type=Path);p.add_argument("target",type=Path);p.add_argument("--rollback",action="store_true");a=p.parse_args()
    print(json.dumps(dict(files=apply_delta(a.delivery,a.target,a.rollback),rollback=a.rollback)))


if __name__=="__main__":main()
