"""Exact, authorized, same-directory lossless archival of three closed native exports."""
import argparse
import ctypes
from ctypes import wintypes
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import storage_inventory as inventory
from resource_projection import project

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".pending")
    if tmp.exists():
        raise RuntimeError("Existing interrupted journal requires inspection")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def safe_source(text):
    p = Path(text).resolve()
    parents = [
        ROOT.parent / "aiperf-strict5050-c1024-20261103-120039",
        ROOT.parent / "aiperf-openloop-r128-4096-20261103-111500",
    ]
    if p.name != "profile_export.jsonl" or not any(p.is_relative_to(x.resolve()) for x in parents):
        raise RuntimeError("Path outside the exact archive scope")
    return p

def validate(row):
    source = safe_source(row["source"])
    st = source.stat()
    if (st.st_ino != row["physical_file_id"] or st.st_dev != row["volume"] or st.st_nlink != 1
            or st.st_size != row["decoded_bytes"] or st.st_mtime_ns != row["mtime_ns"]
            or digest(source) != row["decoded_sha256"]):
        raise RuntimeError("Original identity/content changed before archival")
    for pathkey, hashkey in (("owner_window", "owner_window_sha256"), ("owner_closed", "owner_closed_sha256")):
        if digest(Path(row[pathkey])) != row[hashkey]:
            raise RuntimeError("Historical closure evidence changed")
    window = load(Path(row["owner_window"]))
    if window.get("state") != "complete" or window.get("exit_code") != 0 or window.get("owned_children_still_alive"):
        raise RuntimeError("Historical owner has no clean completed window")
    return source

def archive_locked(row):
    src = validate(row)
    dest = Path(row["archive"]).resolve()
    if dest != Path(str(src) + ".gz") or dest.exists():
        raise RuntimeError("Archive path changed or already exists")
    tmp = dest.with_name(dest.name + ".c32-pending")
    if tmp.exists():
        raise RuntimeError("Interrupted temporary archive must be reviewed")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    # Allows reads and retirement after verification, blocks a simultaneous writer.
    h = k.CreateFileW(str(src), 0x80000000, 0x00000001 | 0x00000004, None, 3, 0x80, None)
    if h == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        validate(row)
        uncompressed = hashlib.sha256()
        decoded = 0
        with src.open("rb") as stream, tmp.open("xb") as target:
            with gzip.GzipFile(filename="", fileobj=target, mode="wb", compresslevel=1, mtime=0) as zipped:
                while block := stream.read(1024 * 1024):
                    uncompressed.update(block)
                    decoded += len(block)
                    zipped.write(block)
            target.flush()
            os.fsync(target.fileno())
        restored = hashlib.sha256()
        restored_size = 0
        with gzip.open(tmp, "rb") as stream:
            while block := stream.read(1024 * 1024):
                restored.update(block)
                restored_size += len(block)
        if (uncompressed.hexdigest() != row["decoded_sha256"] or restored.hexdigest() != row["decoded_sha256"]
                or decoded != row["decoded_bytes"] or restored_size != decoded):
            raise RuntimeError("Roundtrip SHA or size mismatch: original preserved")
        if tmp.stat().st_size > row["projected_gzip_bytes"] + 65536:
            raise RuntimeError("Measured gzip exceeds the authorized projection")
        receipt = {**row, "archive_sha256": digest(tmp), "archive_bytes": tmp.stat().st_size,
                   "roundtrip_verified": True, "original_retired": False}
        journal = HERE / "storage-application" / (str(row["physical_file_id"]) + ".json")
        save(journal, receipt)
        # Windows rename is no-clobber, both paths are in the same original directory.
        os.rename(tmp, dest)
        validate(row)
        os.unlink(src)
        receipt.update(original_retired=True, checked_at_utc=inventory.utc())
        save(journal, receipt)
        return receipt
    finally:
        k.CloseHandle(h)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("verify", "apply"))
    parser.add_argument("--authorization", type=Path)
    args = parser.parse_args()
    proposal = HERE / "pair-only-three-files-proposal.json"
    plan = load(proposal)
    if len(plan["files"]) != 3:
        raise RuntimeError("Exact three-file plan required")
    for row in plan["files"]:
        validate(row)
    if args.action == "verify":
        print(json.dumps({"read_only": True, "count": 3, "proposal_sha256": digest(proposal),
                          "expected_savings_bytes": plan["aggregate_saving_bytes"]}))
        return
    if args.authorization is None:
        raise RuntimeError("Explicit user authorization receipt required")
    auth = load(args.authorization)
    if auth.get("authorized") is not True or auth.get("proposal_sha256") != digest(proposal):
        raise RuntimeError("Authorization does not cover this exact plan")
    records = [archive_locked(row) for row in plan["files"]]
    save(HERE / "storage-application" / "RESULT.json",
         {"files": records, "raw_path_restoration_required": True,
          "restore_instructions": "For each source, decompress the verified archive into a new same-parent temporary file, verify decoded SHA/size, fsync and no-clobber rename to the original pathname, restore recorded timestamps. Before restoring check sufficient aggregate quota and exclusive ownership. Historical inode is not reconstructible.",
          "actual_logical_savings_bytes": sum(x["decoded_bytes"]-x["archive_bytes"] for x in records)})
    print(json.dumps({"archived": len(records), "new_load": 0,
                      "savings_bytes": sum(x["decoded_bytes"]-x["archive_bytes"] for x in records)}))

if __name__ == "__main__":
    main()
