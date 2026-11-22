"""Prepare verified, lossless gzip copies; never replace historical originals."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import sys
import time
import traceback

from storage_inventory import (GIB, allocated_file_bytes, frozen_roots, inventory,
                               resource_observation, utc)

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT / "constraints-audit.json"
OUT = ROOT / "evidence-archives"
RECEIPT = ROOT / "archive-preparation.json"
CHUNK = 1024 ** 2
STOP_AGGREGATE = 31 * GIB
MIN_MEMORY = 7 * GIB
MIN_DISK = 32 * GIB


def stat_identity(path):
    s = path.stat()
    return {"bytes": s.st_size, "mtime_ns": s.st_mtime_ns, "device": s.st_dev,
            "inode": s.st_ino, "links": s.st_nlink}


def powershell_quote(value):
    return "'" + value.replace("'", "''") + "'"


def restore_command(source, archive, expected_sha, expected_bytes):
    code = ("import gzip,pathlib,shutil,hashlib; s=pathlib.Path(" + repr(str(archive)) +
            "); d=pathlib.Path(" + repr(str(source)) + ");\n" +
            "with gzip.open(s,'rb') as i, d.open('xb') as o: shutil.copyfileobj(i,o,1024*1024)\n" +
            "with d.open('rb') as r: assert hashlib.file_digest(r,'sha256').hexdigest()==" +
            repr(expected_sha) + "\nassert d.stat().st_size==" + str(expected_bytes))
    return "python -c " + powershell_quote(code)


def save(state):
    pending = ROOT / "archive-preparation.json.tmp"
    pending.write_text(json.dumps(state, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
    pending.replace(RECEIPT)


class Guard:
    def __init__(self, roots, state):
        self.roots = roots
        self.state = state
        self.last_scan = 0
        self.latest = None

    def check(self, force=False):
        host = resource_observation(ROOT)
        if host["available_memory_bytes"] < MIN_MEMORY:
            raise RuntimeError("available memory below inherited7GiB guard")
        if host["disk_free_bytes"] < MIN_DISK:
            raise RuntimeError("volume free disk below inherited32GiB guard")
        if force or time.monotonic() - self.last_scan >= 3:
            self.latest = inventory(self.roots)
            self.last_scan = time.monotonic()
            if self.latest["errors"]:
                raise RuntimeError("evidence inventory incomplete")
            observation = {"at_utc": utc(), "gate_bytes": self.latest["gate_bytes"], **host}
            self.state["resource_checks"].append(observation)
            if self.latest["gate_bytes"] >= STOP_AGGREGATE:
                raise RuntimeError("aggregate reaches31GiB archive-preparation stop")
        return self.latest


def digest_file(path, guard):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            guard.check()
            digest.update(chunk)
    return digest.hexdigest()


def prepare():
    if RECEIPT.exists() or OUT.exists():
        raise RuntimeError("Exclusive archive preparation already exists; no overwrite/retry")
    OUT.mkdir()
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    roots = frozen_roots(AUDIT)
    state = {"schema": "lossless_archive_preparation_v1", "started_at_utc": utc(),
             "state": "preparing", "originals_changed": False, "sources_replaced": False,
             "ownership": "Only this script, storage_inventory.py, evidence-archives/ and receipt belong to this agent; historical owners remain unverified",
             "source_audit_sha256": hashlib.sha256(AUDIT.read_bytes()).hexdigest(),
             "limits": {"aggregate_stop_bytes": STOP_AGGREGATE, "memory_floor_bytes": MIN_MEMORY,
                        "disk_free_floor_bytes": MIN_DISK},
             "resource_checks": [], "archives": [], "partial_archive": None,
             "archive_bytes_added": 0, "completed_archives": 0}
    guard = Guard(roots, state)
    try:
        initial = guard.check(force=True)
        state["initial_inventory"] = initial
        save(state)
        for index, candidate in enumerate(audit["compression_plan_preparation_only"]["candidates"], 1):
            source = Path(candidate["path"]).resolve(strict=True)
            if not any(root == source or root in source.parents for root in roots) or ROOT in source.parents:
                raise RuntimeError("Source outside explicitly frozen historical roots")
            before = stat_identity(source)
            if before["bytes"] != candidate["bytes"]:
                raise RuntimeError("Source size changed since reviewed compression plan")
            target = OUT / (f"{index:02d}-" + source.parents[2].name + "-" + source.name + ".gz")
            if target.exists():
                raise RuntimeError("Archive target exists")
            row = {"source": str(source), "archive": str(target), "source_stat_before": before,
                   "source_allocated_bytes": allocated_file_bytes(source)[0],
                   "source_sha256_expected": candidate["existing_manifest_sha256"],
                   "source_owner_transferred": False, "historical_process_ownership": "unknown; no service log inspection or process mutation",
                   "source_hardlinked": before["links"] > 1, "state": "writing"}
            state["partial_archive"] = row
            save(state)
            source_digest = hashlib.sha256()
            read_bytes = 0
            with source.open("rb") as incoming, target.open("xb") as raw:
                with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=1, mtime=0) as packed:
                    while chunk := incoming.read(CHUNK):
                        guard.check()
                        source_digest.update(chunk)
                        read_bytes += len(chunk)
                        packed.write(chunk)
            row.update(source_bytes=read_bytes, source_sha256=source_digest.hexdigest(),
                       archive_bytes=target.stat().st_size, source_stat_after=stat_identity(source))
            if row["source_stat_after"] != before:
                raise RuntimeError("Original source stat changed during compression")
            expected = row["source_sha256_expected"]
            if expected is not None and row["source_sha256"] != expected:
                raise RuntimeError("Original source SHA differs from existing manifest")
            decoded = hashlib.sha256()
            decoded_bytes = 0
            with gzip.open(target, "rb") as stream:
                while chunk := stream.read(CHUNK):
                    guard.check()
                    decoded.update(chunk)
                    decoded_bytes += len(chunk)
            row.update(decoded_sha256=decoded.hexdigest(), decoded_bytes=decoded_bytes,
                       archive_sha256=digest_file(target, guard), source_stat_final=stat_identity(source))
            if decoded_bytes != read_bytes or decoded.hexdigest() != row["source_sha256"]:
                raise RuntimeError("Full gzip round-trip SHA/length verification failed")
            if row["source_stat_final"] != before:
                raise RuntimeError("Original source stat changed during verification")
            row.update(state="verified_copy_only", full_manifest_sha_matches=expected is not None,
                       decoded_bytes_and_sha_match=True, original_stat_unchanged=True,
                       reclaim_after_authorized_source_replacement_bytes=read_bytes-row["archive_bytes"],
                       restore_policy="After explicit authorization and original-path vacancy only; exclusive create, then compare SHA and bytes; do not overwrite an existing original",
                       restore_command=restore_command(source, target, row["source_sha256"], read_bytes))
            state["archives"].append(row)
            state["partial_archive"] = None
            state["completed_archives"] += 1
            state["archive_bytes_added"] += row["archive_bytes"]
            save(state)
            guard.check(force=True)
            print(json.dumps({"event": "archive_verified", "index": index, "source": str(source),
                              "archive_bytes": row["archive_bytes"], "source_bytes": read_bytes,
                              "aggregate_bytes": guard.latest["gate_bytes"]}, ensure_ascii=True), flush=True)
        state["state"] = "complete_preparation_only"
    except Exception as error:
        state.update(state="stopped_partial", stop_reason=repr(error), traceback=traceback.format_exc())
        print(json.dumps({"event": "archive_preparation_stopped", "reason": repr(error)}, ensure_ascii=True), flush=True)
    finally:
        state["finished_at_utc"] = utc()
        state["producer_script_sha256"] = {
            name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
            for name in ("prepare_archives.py", "storage_inventory.py")}
        state["archive_bytes_added"] = sum(p.stat().st_size for p in OUT.iterdir() if p.is_file())
        state["final_inventory"] = inventory(roots)
        state["final_resources"] = resource_observation(ROOT)
        current = state["final_inventory"]["gate_bytes"]
        reserve = GIB
        needed = None if current is None else max(0, current+reserve-24*GIB+1)
        reclaim = allocated_reclaim = 0
        projected = current
        selected = []
        for row in sorted(state["archives"], key=lambda r:r["source_bytes"], reverse=True):
            if row["source_hardlinked"]:
                continue
            # Copies already count in current. Removing an authorized original frees its full logical bytes.
            reclaim += row["source_bytes"]
            allocated_reclaim += row["source_allocated_bytes"]
            selected.append(row["source"])
            if current is not None:
                projected = max(state["final_inventory"]["logical_bytes"]-reclaim,
                                state["final_inventory"]["allocated_bytes"]-allocated_reclaim)
            if needed is not None and projected is not None and projected+reserve < 24*GIB:
                break
        state["next_screen_resource_recovery"] = {
            "next_full_action_reserve_bytes": reserve,
            "source_bytes_to_remove_from_live_inventory_needed": needed,
            "minimum_files_by_largest_source_first": len(selected) if needed is not None and projected is not None and projected+reserve < 24*GIB else None,
            "exact_source_paths_requiring_ownership_and_approval": selected,
            "selected_source_logical_bytes": reclaim,
            "selected_source_allocated_bytes": allocated_reclaim,
            "projected_max_logical_allocated_after_authorized_removal_bytes": projected if selected else current,
            "note": "Minimum by source logical bytes, from verified copies only; final max(logical,allocated), archive allocation and ongoing growth require a fresh authoritative scan before any load. No source removal is authorized or performed."}
        save(state)
        print(json.dumps({"state": state["state"], "completed_archives": state["completed_archives"],
                          "archive_bytes_added": state["archive_bytes_added"],
                          "aggregate_bytes": current, "minimum_source_files": state["next_screen_resource_recovery"]["minimum_files_by_largest_source_first"]}, ensure_ascii=True), flush=True)
    return 0 if state["state"] == "complete_preparation_only" else 2


if __name__ == "__main__":
    sys.exit(prepare())
