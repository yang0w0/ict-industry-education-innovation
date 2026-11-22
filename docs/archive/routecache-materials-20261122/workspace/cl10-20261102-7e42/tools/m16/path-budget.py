"""Offline Qdrant atomicwrite path budget for a prospective run root.

Computes the longest atomicwrite child path that Qdrant can create below
<root>/batches/<batch>/run/runtime/qdrant-storage/collections/<collection>.
It starts no service.  The observed Qdrant 1.15.1 collection-creation failure
at 264 characters on a LongPathsEnabled host is the calibration case.
"""
import argparse
import hashlib
import json
import pathlib
import time

LIMIT = 260
RECOMMENDED_MAX = 252
UUID = "0" * 8 + "-" + "0" * 4 + "-" + "0" * 4 + "-" + "0" * 4 + "-" + "0" * 12


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _child(root, batch, collection, storage_parts):
    parts = [str(root).rstrip("\\/"), "batches", batch, "run", "runtime", "qdrant-storage",
             "collections", collection, "0", "segments", UUID, *storage_parts,
             ".atomicwriteXXXXXX", "tmpfile.tmp"]
    return len("\\".join(parts))


def atomicwrite_lengths(root, batch, collection):
    return {
        "payload_storage": _child(root, batch, collection, ["payload_storage"]),
        "vector_storage": _child(root, batch, collection, ["vector_storage", "vectors"]),
    }


def evaluate(root, batch, collection):
    lengths = atomicwrite_lengths(root, batch, collection)
    worst = max(lengths.values())
    return {
        "root": str(root).replace("\\", "/"), "batch": batch, "collection": collection,
        "lengths": lengths, "max": worst, "limit": LIMIT, "margin": LIMIT - worst,
        "recommended_max": RECOMMENDED_MAX,
        "passes_hard_limit": worst < LIMIT,
        "meets_recommended_margin": worst <= RECOMMENDED_MAX,
        "rule": "Qdrant atomicwrite child paths must stay below 260 characters on Windows; 252 leaves an 8-character margin",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--collection", required=True)
    parser.add_argument("--out", type=pathlib.Path)
    args = parser.parse_args()
    result = evaluate(args.root, args.batch, args.collection)
    result.update(schema="m16_path_budget_v1", created_unix_ns=time.time_ns(),
                  tool_path=str(pathlib.Path(__file__).resolve()).replace("\\", "/"),
                  tool_sha256=sha(pathlib.Path(__file__).resolve()), services_started=0, business_HTTP=0)
    if args.out:
        if args.out.exists():
            raise SystemExit("output exists")
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
