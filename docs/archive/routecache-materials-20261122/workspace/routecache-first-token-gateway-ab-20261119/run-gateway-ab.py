
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tarfile


def read_json(path):
    return json.loads(path.read_bytes())


def load_module(path, name):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strip_timing_overlay(source):
    """Disable both compiled-overlay-only observations for this binary pair."""
    start = source.index('        with (folder/"gateway.log").open(encoding="utf-8") as log:')
    stop = source.index('        print(f"READY slots=', start)
    source = source[:start] + source[stop:]
    unavailable = (
        '    env["ROUTECACHE_EMBEDDING_TIMING_FILE"]=str(folder/"embedding-timing.tsv")\n',
        '    env["ROUTECACHE_RERANK_HTTP_TIMING"]="1"\n',
        '    if not (folder/"embedding-timing.tsv").is_file():\n'
        '        raise RuntimeError("embedding timing output was not created")\n',
        '        dump(directory/"embedding-timing-offset.json",{"bytes":(folder/"embedding-timing.tsv").stat().st_size})\n',
    )
    for line in unavailable:
        if source.count(line) != 1:
            raise ValueError("the established benchmark runner source changed")
        source = source.replace(line, "", 1)
    return source


def unpack_pair(archive_path, location, plan, digest):
    if digest(archive_path) != plan["package_sha256"]:
        raise ValueError("gateway package SHA-256 mismatch")
    location.mkdir(mode=0o700)
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        if sorted(m.name for m in members) != ["candidate", "control", "manifest.json"] or not all(
            member.isfile() for member in members
        ):
            raise ValueError("unexpected gateway package contents")
        manifest = json.load(archive.extractfile("manifest.json"))
        for arm in ("control", "candidate"):
            target = location / arm
            with archive.extractfile(arm) as source, target.open("xb") as sink:
                shutil.copyfileobj(source, sink)
            expected = plan["gateway_arms"][arm]["binary_sha256"]
            if digest(target) != expected or manifest[arm + "_sha256"] != expected:
                raise ValueError(f"{arm} gateway SHA-256 mismatch")
            target.chmod(0o700)


def prepare_input(b, job, plan):
    labels, inputs = b.bench.read_frozen(b.base, b.ref)
    trace = sorted(labels.values(), key=lambda row: row["sequence"])
    order = tuple(plan["input_order"]["block_offsets"])
    if order != (0, 1, 2, 3, 5, 4, 7, 6):
        raise ValueError("unexpected input order")
    sequenced = []
    for start in range(0, len(trace), 8):
        rotate = (start // 8) % 4
        sequenced.extend(trace[start + offset] for offset in order[rotate:] + order[:rotate])
    for index, row in enumerate(sequenced):
        labels[row["session_id"]] = dict(row, sequence=index)
    groups = (
        ("workload", ({"session_id": r["session_id"], "payload": inputs[r["session_id"]]} for r in sequenced)),
        ("labels", (labels[r["session_id"]] for r in sequenced)),
    )
    for stem, data in groups:
        path = job / (stem + ".jsonl")
        with path.open("x", encoding="utf8", newline="\n") as stream:
            for row in data:
                stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")
        if b.base.digest(path) != plan[stem + "_sha256"]:
            raise ValueError(f"generated {stem} bytes differ from the frozen plan")
    return labels, inputs


def verify_wire(b, directory, labels, inputs, reconciled):
    identities = set()
    for raw in b.req.rows(directory / "aiperf/profile_export_raw.jsonl"):
        metadata = raw["metadata"]
        if metadata.get("benchmark_phase") != "profiling":
            continue
        key = metadata["conversation_id"]
        assert key not in identities and raw["payload"] == inputs[key], key
        identities.add(key)
        packets = [packet["value"] for frame in raw["responses"] for packet in frame["packets"]]
        assert packets and packets[-1] == "[DONE]" and packets.count("[DONE]") == 1, key
        bodies = [json.loads(value) for value in packets[:-1]]
        assert all(isinstance(body, dict) and body.get("error") is None for body in bodies), key
        choices = [choice for body in bodies for choice in body.get("choices", [])]
        assert [choice["finish_reason"] for choice in choices if choice.get("finish_reason")] == ["stop"], key
        answer = "".join((choice.get("delta") or {}).get("content") or "" for choice in choices).strip()
        assert answer == labels[key]["expected"], key
    assert identities == {row["session_id"] for row in reconciled}


def run(args):
    b = load_module(args.reference_runner, "frozen_balanced_window")
    base = b.base
    plan = read_json(args.plan)
    if args.output.parent != b.root:
        raise ValueError("choose a new experiment directory beside the frozen reference")
    if base.digest(args.plan) != args.plan_sha256:
        raise ValueError("plan SHA-256 mismatch")
    expected = base.read(args.reference_runner.parent / "engines-after.json")
    b.job = job = args.output
    with base.job_lock():
        base.guard()
        base.asset_check()
        assert base.snapshots(2048) == expected
        job.mkdir(mode=0o700)
        base.save(job / "engines-before.json", expected)
        unpack_pair(args.package, job / "gateway-pair", plan, base.digest)
        assert base.digest(b.old / "gateway.json") == plan["source_gateway_config_sha256"]
        cfg = base.read(b.old / "gateway.json")
        cfg["routing"].update(strategy="first_token", queue_normalize=32)
        base.save(job / "gateway.json", cfg)
        assert base.digest(job / "gateway.json") == plan["gateway_config_sha256"]
        labels, inputs = prepare_input(b, job, plan)
        result = {"scope": "same-machine C64 gateway binary pair", "plan_sha256": args.plan_sha256,
                  "package_sha256": plan["package_sha256"], "formal_acceptance": False, "arms": {}}
        try:
            for item in (".aiperf", "hf-cache"):
                (job / item).symlink_to(b.ref / "b2048" / item, target_is_directory=True)
            (job / "seeds.json").symlink_to(b.ref / "data/seeds.json")
            (job / "batch-mode").write_text("off\n")
            (job / "concurrency").write_text("64\n")
            entry = job / "run.py"
            entry.write_bytes((b.c.direct / "run.py").read_bytes())
            direct = load_module(entry, "gateway_pair_direct")
            direct.validate_direct_command = lambda argv: b.inspect_command(argv, direct.urls)
            b.prime(direct)
            base.stamp("GATEWAY_PAIR_D_START")
            direct.run_arm("D")
            raw_d, summary, signature = b.read_window(job, "D", direct, labels, inputs)
            verify_wire(b, job / "D", labels, inputs, raw_d)
            for gpu in range(4):
                same_node = [row for row in raw_d if row["backend"] in (f"gpu{gpu}", f"127.0.0.1:{8000+gpu}")]
                mix = Counter(row["intent"] for row in same_node if row["cohort"] == "REPEAT")
                assert len(mix) == 4 and all(abs(8 * n - len(same_node)) <= 40 for n in mix.values())
            result["arms"]["D"] = summary
            base.save(job / "progress.safe.json", result)
            for arm in ("control", "candidate"):
                base.guard()
                assert base.snapshots(2048) == expected
                container = job.parent / (job.name + "-g-" + arm)
                container.mkdir(mode=0o700)
                (container / "gateway.json").symlink_to(job / "gateway.json")
                window, runner = b.c.original_stage(container, b.ref, base, 256)
                for name, target in (("gateway", job / "gateway-pair" / arm),
                                     ("labels.jsonl", job / "labels.jsonl"),
                                     ("workload.jsonl", job / "workload.jsonl")):
                    link = window / name
                    assert link.is_symlink()
                    link.unlink()
                    link.symlink_to(target)
                code_file = window / "run.py"
                text = strip_timing_overlay(code_file.read_text(encoding="utf8"))
                command, slot_check = runner.reranker_command, runner.slot_context
                code_file.write_text(text, encoding="utf8")
                exec(compile(text, str(code_file), "exec"), runner.__dict__)
                runner.reranker_command, runner.slot_context = command, slot_check
                b.prime(runner)
                base.stamp("GATEWAY_PAIR_G_START " + arm)
                runner.run_arm("G")
                rows, summary, argv = b.read_window(window, "G", runner, labels, inputs)
                verify_wire(b, window / "G", labels, inputs, rows)
                assert signature == argv
                result["arms"][arm] = summary | {
                    "against_D": b.compare(raw_d, rows), "binary_sha256": base.digest(window / "gateway")
                }
                base.save(job / "progress.safe.json", result)
        finally:
            base.guard()
            assert base.snapshots(2048) == expected
            base.save(job / "engines-after.json", expected)
        result.update(engine_identity_preserved=True, loopback_ports_clean=True)
        base.save(job / "comparison.safe.json", result)
        base.stamp("GATEWAY_PAIR_DONE")


def main():
    parser = argparse.ArgumentParser(description="Run both sealed gateway builds on the established four-card C64 fixture.")
    for name in ("reference-runner", "package", "plan", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--plan-sha256", required=True)
    args = parser.parse_args()
    for name in ("reference_runner", "package", "plan", "output"):
        value = getattr(args, name)
        if not value.is_absolute():
            parser.error("absolute paths required")
        setattr(args, name, value.resolve(strict=name != "output"))
    run(args)


if __name__ == "__main__":
    main()
