"""Seal this isolated review delivery; no service or external-state operations."""
from pathlib import Path
import hashlib
import json
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / "review-1794571421138540600"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    archive = ROOT / "controller-review-final888.zip"
    if archive.exists() or (ROOT / "DELIVERY-SHA256.json").exists():
        raise RuntimeError("Existing seal retained; do not overwrite")
    prior = json.loads((BUNDLE / "OWNER-READONLY-PROOF.json").read_text(encoding="utf-8"))
    current = {}
    for name, expected in prior["before"].items():
        path = Path(name)
        actual = {"bytes": path.stat().st_size, "sha256": digest(path)}
        if actual != {key: expected[key] for key in actual}:
            raise RuntimeError(f"Owner evidence changed before sealing: {name}")
        current[name] = actual
    key_files = ["BUNDLE.json", "PLAN.json", "review_controller.py", "config/G-full.proposed.json"]
    receipt = {
        "schema": "FINAL888_REVIEW_DELIVERY_NOT_AUTHORIZATION",
        "sealed_at_utc": datetime.now(timezone.utc).isoformat(),
        "final_bundle": BUNDLE.name,
        "key_sha256": {name: digest(BUNDLE / name) for name in key_files},
        "validation": {"offline_tests_passed": 16, "legacy_modules": 17,
                       "legacy_bindings_dry_checked": 9, "original_worker_CLI_dry_runs": 3,
                       "profile_commands_offline_parsed": 8, "closed_log_replays": 4,
                       "review_execute_exit": 2, "formal_acceptance": "NO_GO"},
        "activation": {"HTTP": 0, "Go_jobs": 0, "native_services": 0,
                       "ledger_writes": 0, "ticket_writes": 0, "volume_token_API_calls": 0},
        "owner_critical_unchanged_at_seal": current,
        "archive_scope": "Final review bundle and root tools/docs only; earlier attempts retained outside archive",
        "portability": "Review snapshot uses bound absolute paths. Owner must rebind/reseal before official use.",
        "financial_status": "Actual new charges and available funding UNKNOWN; 9800 is legacy reference only",
    }
    save(ROOT / "FINAL-RECEIPT.json", receipt)
    selected = sorted(path for path in BUNDLE.rglob("*")
                      if path.is_file() and "__pycache__" not in path.parts)
    selected += sorted(path for path in ROOT.iterdir()
                       if path.is_file() and path.suffix in {".py", ".ps1", ".md", ".txt"})
    selected.append(ROOT / "FINAL-RECEIPT.json")
    entries = {path.relative_to(ROOT).as_posix():
               {"bytes": path.stat().st_size, "sha256": digest(path)} for path in selected}
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipped:
        for path in selected:
            zipped.write(path, path.relative_to(ROOT).as_posix())
        zipped.writestr("ARCHIVE-SHA256.json", json.dumps(entries, ensure_ascii=False, indent=2) + "\n")
    paths = sorted(path for path in ROOT.rglob("*")
                   if path.is_file() and "__pycache__" not in path.parts)
    save(ROOT / "DELIVERY-SHA256.json", {
        "schema": "REVIEW_DELIVERY_SHA256_V1",
        "files": {path.relative_to(ROOT).as_posix():
                  {"bytes": path.stat().st_size, "sha256": digest(path)} for path in paths},
    })
    print(json.dumps({"status": "SEALED_REVIEW_ONLY", "archive": str(archive),
                      "archive_sha256": digest(archive), "archive_files": len(entries),
                      "sealed_files": len(paths)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
