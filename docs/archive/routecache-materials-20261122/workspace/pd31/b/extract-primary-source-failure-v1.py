"""Extract the bounded decisions prefix, never the large native ledger object.

Main executes only after the preceding serialized audit window has closed.
This is diagnostic extraction: it cannot promote a failed group to success.
"""
import argparse
import codecs
import collections
import gzip
import json
import os
from pathlib import Path
import stat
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
    summary = json.loads((run / "summary.json").read_bytes())
    assert audit["evidence_valid"] is False and audit["raw_evidence_failures"] == 0
    assert audit["states"].get("source_validation_failed") == 1
    assert summary["source_audit"] == audit
    ledger = run / "source-ledger.json.gz"
    assert Path(audit["source_ledger_path"]) == ledger
    before = ledger.stat()
    assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1
    limits = dict(decoded_prefix_bytes=128 * 1048576, encoded_prefix_bytes=32 * 1048576,
                  row_bytes=2 * 1048576, output_bytes=1048576, read_chunk_bytes=65536,
                  wall_seconds=60, max_decisions=audit["planned"], max_failed_decisions=16)
    counts, failed = collections.Counter(), []
    decoded_total, encoded_read, decisions = 0, 0, 0
    buffer = ""
    decoder = json.JSONDecoder()
    utf8 = codecs.getincrementaldecoder("utf-8")()
    with ledger.open("rb") as encoded, gzip.GzipFile(fileobj=encoded, mode="rb") as stream:
        assert os.fstat(encoded.fileno()).st_ino == before.st_ino

        def fill():
            nonlocal buffer, decoded_total, encoded_read
            assert time.monotonic() - started <= limits["wall_seconds"]
            chunk = stream.read(limits["read_chunk_bytes"])
            assert chunk, "unexpected end before decisions prefix was complete"
            decoded_total += len(chunk)
            encoded_read = encoded.tell()
            assert decoded_total <= limits["decoded_prefix_bytes"]
            assert encoded_read <= limits["encoded_prefix_bytes"]
            buffer += utf8.decode(chunk)

        def literal(value):
            nonlocal buffer
            while len(buffer) < len(value):
                fill()
            assert buffer.startswith(value), "unexpected primary ledger prefix/separator"
            buffer = buffer[len(value):]

        literal('{"decisions":[')
        while True:
            if not buffer:
                fill()
            if buffer.startswith("]"):
                literal("]")
                break
            while True:
                try:
                    row, end = decoder.raw_decode(buffer)
                    break
                except json.JSONDecodeError:
                    assert len(buffer.encode("utf-8")) <= limits["row_bytes"], "decision row exceeds bound"
                    fill()
            assert isinstance(row, dict) and isinstance(row.get("identity"), dict)
            assert len(buffer[:end].encode("utf-8")) <= limits["row_bytes"]
            buffer = buffer[end:]
            counts[row["state"]] += 1
            decisions += 1
            assert decisions <= limits["max_decisions"]
            if row["state"] not in ("valid_generation", "valid_native_source"):
                assert len(failed) < limits["max_failed_decisions"]
                failed.append(row)
            if not buffer:
                fill()
            if buffer.startswith(","):
                literal(",")
            else:
                literal("]")
                break
        # canonical(sort_keys=True) exports failures immediately after decisions;
        # stopping here leaves the much larger native object unread.
        literal(',"failures":')
        after_handle = os.fstat(encoded.fileno())
        assert (after_handle.st_ino, after_handle.st_size, after_handle.st_mtime_ns) == (before.st_ino, before.st_size, before.st_mtime_ns)
    after_path = ledger.stat()
    assert (after_path.st_ino, after_path.st_size, after_path.st_mtime_ns) == (before.st_ino, before.st_size, before.st_mtime_ns)
    assert decisions == audit["planned"] and dict(counts) == audit["states"]
    assert len(failed) == 1 and failed[0]["state"] == "source_validation_failed"
    assert isinstance(failed[0].get("reason"), str) and failed[0]["reason"]
    report = dict(schema="pd31_B_bounded_primary_source_failure_extract_v1", extraction_complete=True,
        run_root=str(args.run_root), primary_evidence_valid=False, primary_states=dict(counts),
        decisions_count=decisions, failed_decisions=failed, failed_request_identity=failed[0]["identity"],
        failure_reason=failed[0]["reason"], source_ledger_path=str(ledger),
        original_ledger_SHA_from_primary_audit=audit["source_ledger_sha256"],
        source_ledger_full_SHA_independently_verified=False, gzip_full_CRC_EOF_verified=False,
        prefix_only=True, native_object_parsed=False, file_instance_stable=True,
        source_ledger_encoded_total_bytes=before.st_size, encoded_prefix_bytes_read=encoded_read,
        decoded_prefix_bytes_read=decoded_total, limits=limits,
        analysis_cpu_seconds=time.process_time()-cpu, analysis_wall_seconds=time.monotonic()-started,
        old_group_status="failed; diagnostic extraction does not reclassify source proof, request denominator or any metric",
        execution_scope="No service, HTTP, tests, build, retries, full ledger/native parse or source implementation change")
    result = json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()+b"\n"
    assert len(result) <= limits["output_bytes"]
    with args.out.open("xb") as dest:
        dest.write(result)
    print(json.dumps(dict(out=str(args.out), failed_identity=report["failed_request_identity"], reason=report["failure_reason"],
                         decisions=decisions, decoded_prefix_bytes=decoded_total, encoded_prefix_bytes=encoded_read)))


if __name__ == "__main__":
    main()
