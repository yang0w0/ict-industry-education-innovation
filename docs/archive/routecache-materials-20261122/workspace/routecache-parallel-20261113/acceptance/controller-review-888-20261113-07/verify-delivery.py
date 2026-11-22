"""Read-only byte verification for the delivery and ZIP member manifest."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parent


def sha(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


def main():
    manifest = json.loads((ROOT / "DELIVERY-SHA256.json").read_text(encoding="utf-8"))
    for name, expected in manifest["files"].items():
        path = (ROOT / name).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError(f"Invalid/missing delivery path: {name}")
        with path.open("rb") as stream:
            actual = {"bytes": path.stat().st_size, "sha256": sha(stream)}
        if actual != expected:
            raise ValueError(f"Delivery bytes differ: {name}")
    with zipfile.ZipFile(ROOT / "controller-review-final888.zip") as zipped:
        members = json.loads(zipped.read("ARCHIVE-SHA256.json"))
        names = zipped.namelist()
        if len(names) != len(set(names)) or set(names) != set(members) | {"ARCHIVE-SHA256.json"}:
            raise ValueError("Unexpected/duplicate ZIP members")
        for name, expected in members.items():
            with zipped.open(name) as stream:
                actual = {"bytes": zipped.getinfo(name).file_size, "sha256": sha(stream)}
            if actual != expected:
                raise ValueError(f"ZIP bytes differ: {name}")
    print(json.dumps({"status": "PASS_BYTE_INTEGRITY_ONLY", "files": len(manifest["files"]),
                      "archive_members_verified": len(members),
                      "formal_acceptance": "NO_GO", "HTTP": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
