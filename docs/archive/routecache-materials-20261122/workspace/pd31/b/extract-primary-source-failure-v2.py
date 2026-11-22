"""Bounded diagnostic prefix extraction; stop at the first primary failed row.

Valid decisions can repeat very large read_event_ids arrays. Their total prefix
is not the native raw input size. V1's128MiB bound failure remains unchanged.
"""
import argparse
import codecs
import collections
import gzip
import json
import os
from pathlib import Path
import stat
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    assert args.run_root.is_absolute() and args.out.is_absolute() and not args.out.exists()
    started, cpu = time.monotonic(), time.process_time()
    run = args.run_root / "run"
    audit = json.loads((run / "source-audit.json").read_bytes())
    plan = json.loads((run / "frozen-plan.json").read_bytes())
    assert audit["evidence_valid"] is False and audit["raw_evidence_failures"] == 0
    assert audit["states"].get("source_validation_failed") == 1
    ledger = run / "source-ledger.json.gz"
    assert Path(audit["source_ledger_path"]) == ledger
    before = ledger.stat()
    assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1
    assert plan["source_limits"]["max_artifact_bytes"] == 805306368
    limits = dict(decoded_prefix_bytes=805306368, encoded_prefix_bytes=before.st_size,
                  row_bytes=2*1048576, output_bytes=1048576, read_chunk_bytes=65536,
                  wall_seconds=120, max_decisions=audit["planned"])
    counts = collections.Counter()
    decoded_total, encoded_read, decisions, complete_array = 0, 0, 0, False
    buffer, failed = "", None
    decoder, utf8 = json.JSONDecoder(), codecs.getincrementaldecoder("utf-8")()
    with ledger.open("rb") as encoded, gzip.GzipFile(fileobj=encoded, mode="rb") as stream:
        assert os.fstat(encoded.fileno()).st_ino == before.st_ino

        def fill():
            nonlocal buffer, decoded_total, encoded_read
            assert time.monotonic()-started <= limits["wall_seconds"]
            remaining = limits["decoded_prefix_bytes"]-decoded_total
            assert remaining > 0, "frozen805306368 decoded prefix cap exhausted"
            chunk = stream.read(min(limits["read_chunk_bytes"], remaining))
            assert chunk, "unexpected end before primary failure was found"
            decoded_total += len(chunk)
            encoded_read = encoded.tell()
            assert encoded_read <= limits["encoded_prefix_bytes"]
            buffer += utf8.decode(chunk)

        def literal(value):
            nonlocal buffer
            while len(buffer) < len(value):
                fill()
            assert buffer.startswith(value), "unexpected canonical primary prefix/separator"
            buffer = buffer[len(value):]

        literal('{"decisions":[')
        while True:
            if not buffer:
                fill()
            if buffer.startswith("]"):
                complete_array = True
                break
            while True:
                try:
                    row, end = decoder.raw_decode(buffer)
                    break
                except json.JSONDecodeError:
                    assert len(buffer.encode("utf-8")) <= limits["row_bytes"], "decision row exceeds2MiB"
                    fill()
            assert isinstance(row, dict) and isinstance(row.get("identity"), dict)
            assert len(buffer[:end].encode("utf-8")) <= limits["row_bytes"]
            buffer = buffer[end:]
            counts[row["state"]] += 1
            decisions += 1
            assert decisions <= limits["max_decisions"]
            assert counts[row["state"]] <= audit["states"].get(row["state"], 0)
            if row["state"] not in ("valid_generation", "valid_native_source"):
                failed = row
                break
            if decisions % 1000 == 0:
                print(json.dumps(dict(prefix_decisions=decisions, decoded_bytes=decoded_total,
                                      encoded_bytes=encoded_read)), file=sys.stderr, flush=True)
            if not buffer:
                fill()
            if buffer.startswith(","):
                literal(",")
            else:
                literal("]")
                complete_array = True
                break
        after = os.fstat(encoded.fileno())
        assert (after.st_ino, after.st_size, after.st_mtime_ns) == (before.st_ino, before.st_size, before.st_mtime_ns)
    after = ledger.stat()
    assert (after.st_ino, after.st_size, after.st_mtime_ns) == (before.st_ino, before.st_size, before.st_mtime_ns)
    assert failed is not None, "canonical decisions ended before primary failed row"
    assert failed["state"] == "source_validation_failed" and isinstance(failed.get("reason"), str) and failed["reason"]
    report = dict(schema="pd31_B_bounded_primary_source_failure_extract_v2", extraction_complete=True,
        source_run=str(args.run_root), primary_evidence_valid=False, primary_states=audit["states"],
        prefix_states=dict(counts), prefix_decisions=decisions, failed_decision_ordinal=decisions-1,
        failed_request_identity=failed["identity"], failure_reason=failed["reason"], failed_decision=failed,
        stopped_immediately_after_failed_decision=True, entire_decisions_array_reconciled=False,
        unique_failure_count_source="Inherited primary source-audit reports exactly1; not independently proven by partial prefix",
        source_ledger_path=str(ledger), original_ledger_SHA_from_primary_audit=audit["source_ledger_sha256"],
        source_ledger_full_SHA_independently_verified=False, gzip_full_CRC_EOF_verified=False,
        native_object_parsed=False, file_instance_stable=True, source_ledger_encoded_total_bytes=before.st_size,
        encoded_prefix_bytes_read=encoded_read, decoded_prefix_bytes_read=decoded_total, limits=limits,
        analysis_cpu_seconds=time.process_time()-cpu, analysis_wall_seconds=time.monotonic()-started,
        historical68_status="V1 total decoded128MiB bound failure retained; no output overwritten",
        old_group_status="failed; diagnostic extraction does not reclassify source proof, denominators or metrics",
        execution_scope="No HTTP, services, tests, build, full native parse or shared implementation change")
    data = json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()+b"\n"
    assert len(data) <= limits["output_bytes"]
    with args.out.open("xb") as dest:
        dest.write(data)
    print(json.dumps(dict(out=str(args.out), failed_identity=failed["identity"], reason=failed["reason"],
                         prefix_decisions=decisions, decoded_bytes=decoded_total, encoded_bytes=encoded_read)))


if __name__ == "__main__":
    main()
