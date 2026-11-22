from collections import Counter
import base64
import hashlib
import importlib.util
import json
import statistics
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from accept import (BASELINE_SHA, EXPORTER, HOST, INPUT, INPUT_HASHES, INPUT_ROOT, LEVELS, MODEL, PORTS, PROD,
                    PROD_SHA, PROTOCOLS, JIT_EVIDENCE, Evidence, audit, audit_arm, audit_seed_rows, p99, performance_checks, safe_window)


SHA = "a" * 64


def arm_fixture(level, role, start):
    argv = ["python", "-m", "aiperf", "profile", "--streaming", "--use-server-token-count", "--export-http-trace"]
    flags = {"model": MODEL, "endpoint-type": "chat", "custom-dataset-type": "raw_payload",
             "dataset-sampling-strategy": "sequential", "concurrency": str(level), "benchmark-duration": "60",
             "benchmark-grace-period": "240", "request-timeout-seconds": "240", "request-count": "20000",
             "random-seed": "20261116", "workers-max": "4", "record-processors": "2", "tokenizer": "builtin",
             "url-strategy": "round_robin", "export-level": "raw", "input-file": "/fixture/inputs/main.jsonl"}
    for name, value in flags.items():
        argv.extend((f"--{name}", value))
    for port in PORTS if role == "D" else (28093,):
        argv.extend(("--url", f"http://127.0.0.1:{port}"))
    command = dict(argv=argv, input_sha256=INPUT, resolved=dict(concurrency=level, duration=60, requests=20000,
                                                              grace=240, format="raw_payload", sampling="sequential"))
    native = dict(returncode=0, error=None, cleanup_alive=[])
    engines = [dict(port=port, gpu=str(i // 2), pid=100 + i, create_time=1000,
                    args=["/fixture/bin/vllm", "--served-model-name", MODEL, "--max-num-seqs", "32", "--max-model-len", "32768"])
               for i, port in enumerate(PORTS)]
    manifest = dict(concurrency=level, role=role, start_unix=start-1, issue_seconds=60, input_sha256=INPUT,
                    gateway_sha256=SHA, engine_identities=engines, full_attempts_retained=True,
                    native=dict(grace_seconds=240, timeout_seconds=240, random_seed=20261116,
                                workers=4, processors=2, startup_allowance_seconds=90))
    latency, tpot = (100, 10) if role == "D" else (60, 7)
    rows = [dict(session_num=i + 1, start_ns=(start + (59 if i == level else 0))*10**9,
                 end_ns=(start + (60 if i == level else 1))*10**9, ok=True, status=200, done=True,
                 error="", measurement_errors=[], kind="new", oracle_ok=True, truncated=False,
                 ttft_ms=latency, delivery_tpot_ms=tpot, cache_status="") for i in range(level + 1)]
    gauges = {str(port): {f"vllm:num_requests_{word}{{model_name=\"{MODEL}\"}}": {"after": 0}
                          for word in ("running", "waiting")} for port in PORTS}
    analysis = dict(concurrency=level, role=role, issue_seconds=60, prometheus=gauges,
                    native_summary=dict(is_complete=True, was_cancelled=False), request_start_unix=start,
                    peak_observed_client_concurrency=level, dispatch_span_seconds=59, drain_seconds=0)
    refresh(analysis, rows)
    return analysis, manifest, command, native, rows


def refresh(analysis, rows):
    success = [row for row in rows if row["ok"]]
    ttft = [row["ttft_ms"] for row in success if row["ttft_ms"] is not None]
    origins = [row for row in success if row["cache_status"] not in ("HIT", "MERGED")]
    tpot = [row["delivery_tpot_ms"] for row in origins if row["delivery_tpot_ms"] is not None]
    counts = dict(requests=len(rows), native_raw_records=len(rows), native_metric_records=len(rows), successful=len(success),
                  failed=len(rows)-len(success), truncated=sum(row["truncated"] for row in rows),
                  oracle_wrong=sum(row["oracle_ok"] is False for row in success), oracle_unmeasured=0,
                  new_cache_reuse=sum(row["kind"] == "new" and row["cache_status"] in ("HIT", "MERGED") for row in success),
                  cache_status=dict(Counter(row["cache_status"] for row in success)),
                  successful_requests_missing_usage=sum(bool(row["measurement_errors"]) for row in success),
                  errors=dict(Counter(row["error"] for row in rows if not row["ok"])),
                  measurement_errors=dict(Counter(error for row in rows for error in row["measurement_errors"])))
    analysis.update(counts=counts, metrics=dict(ttft_ms=dict(n=len(ttft), p99=p99(ttft))),
                    groups=dict(generation=dict(requests=len(origins), delivery_tpot_ms=dict(n=len(tpot), mean=statistics.mean(tpot), p99=p99(tpot)))),
                    success_rps_including_drain=len(success)/60)


def evidence_fixture(root, protocol="historical", repeats=3, *, resident_c64=False, jit=True):
    hashes = {}
    windows, bounds = {}, {}

    def write(name, obj, lines=False):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = ("\n".join(map(json.dumps, obj)) if lines else json.dumps(obj)).encode()
        path.write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()

    ident = "boundary-fixture"
    sha = BASELINE_SHA if protocol == "matched" else SHA
    levels = (64,) if resident_c64 else LEVELS
    plan = dict(id=ident, levels=list(levels), repeats=repeats, seconds=60,
                candidate_sha=None if protocol == "matched" else sha, overlay={}, engine=None)
    if resident_c64:
        plan["resident_c64_acceptance"] = True
    if protocol:
        plan.update(seed_protocol=protocol, protocol_id=PROTOCOLS[protocol])
    write("spec.json", plan)
    frozen = dict(plan, gateway_sha256=sha, input_sha256=INPUT)
    upload = {"spec.json": hashes["spec.json"], "run_pair.py": SHA, "state.py": SHA, "candidate.bin": sha}
    if resident_c64:
        stage_source = Path(__file__).with_name("resident_c64_stages.py")
        upload.update({"resident_runner.py": SHA, "resident_services.py": SHA,
                       stage_source.name: hashlib.sha256(stage_source.read_bytes()).hexdigest()})
    if protocol:
        frozen["input_hashes"] = INPUT_HASHES
        upload["seed_protocol.py"] = SHA
    write("campaign-plan.json", frozen)
    write("upload-sha256.json", upload)
    host_hashes = {PROD: PROD_SHA, **{INPUT_ROOT + name: digest for name, digest in INPUT_HASHES.items()}}
    snapshot = dict(hostname=HOST, boot=1, hashes=host_hashes, gpu_clients=dict(exit=0, rows=[]),
                    listeners={}, recognized_tasks=[], gpu=dict(exit=0, rows=[f"{i}, RTX PRO 6000 Blackwell, GPU-{i}" for i in (0, 1)]))
    write("before.json", snapshot)
    write("after.json", snapshot)
    write("cleanup.json", dict(lock_released=True, inventory_matches=True, services=[dict(alive=False)]))
    write("status.json", dict(stage="COMPLETE"))
    seeds = [dict(intent_id=str(i), status=200, done=True, finish_reasons=["stop"], expected=i, oracle_ok=True,
                  answer=json.dumps(dict(result=i, reason="fixture"))) for i in range(64)]
    quality = dict(seed_count=64, seed_correct=64, reused=0, oracle_correct=0, oracle_wrong=0, new_reused=0)
    results = []
    for i, (repeat, level) in enumerate((r, c) for r in range(1, repeats + 1) for c in levels):
        base = f"C{level}-{ident}-r{repeat}"
        for j, role in enumerate("DG"):
            tag = f"{base}-{role}"
            analysis, manifest, command, native, rows = arm_fixture(level, role, 1700000000 + i * 180 + j * 80)
            if resident_c64 and role == "G":
                for row in rows:
                    row["cache_status"] = "MISS"
                refresh(analysis, rows)
            write(f"{tag}/analysis.json", dict(analysis, folder=tag))
            write(f"{tag}/manifest.json", dict(manifest, gateway_sha256=sha))
            write(f"{tag}/native/command.json", command)
            write(f"{tag}/native-result.json", native)
            write(f"{tag}/requests-audited.jsonl", rows, lines=True)
            bounds[tag] = [min(r["start_ns"] for r in rows), max(r["end_ns"] for r in rows)]
            windows[tag] = {str(port): dict(count=0, by_kernel={}, first_warning_seconds_from_issue={}) for port in PORTS}
        write(f"{base}-G/cache-seeds.json", seeds)
        write(f"{base}-G/reuse-quality.json", quality)
        results.append(dict(concurrency=level, repeat=repeat, quality=quality, checks=dict(same_engine_processes=True)))
        if protocol:
            results[-1]["protocol_id"] = PROTOCOLS[protocol]
        write(f"{base}-result.json", results[-1])
    matrix = dict(completed_pairs=len(results), pairs=results)
    if protocol:
        matrix.update(protocol_id=PROTOCOLS[protocol], all_four_three_rounds_passed=not resident_c64 and protocol == "historical" and repeats == 3,
                      matched_diagnostic_four_tiers_passed=protocol == "matched" and repeats == 3)
    write("matrix-result.json", matrix)
    if jit:
        write(JIT_EVIDENCE, dict(schema="routecache.d52.inference-jit.v1", campaign_plan_sha256=hashes["campaign-plan.json"],
                                 window_bounds_ns=bounds, captured_unix_ns=max(end for start,end in bounds.values())+1,
                                 engine_log_sha256={str(port): SHA for port in PORTS}, windows=windows))
    (root / "transfer.json").write_text(json.dumps(hashes), encoding="utf-8")
    return write, hashes, ident


class ResidentC64Scope(unittest.TestCase):
    def test_exact_scope_and_no_partial_formal_credit(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            write, hashes, ident = evidence_fixture(root, resident_c64=True)
            with (patch("resident_c64_inventory.audit_inventory", return_value={"real_d52_and_clean_release": True}),
                  patch("resident_c64_stages.audit_stages", return_value=({"stages_complete": True}, {})),
                  patch("resident_c64_stages.audit_first_pass", return_value={"status": "缺证据"})):
                result = audit(root, SHA, resident_c64=True)
                self.assertEqual(result["scope"], "FORMAL_C64_RESIDENT")
                self.assertEqual(list(result["tiers"]), ["C64"])
                self.assertEqual(result["passed_pairs"], 3)
                self.assertFalse(result["full_matrix_acceptance"])
                self.assertFalse(audit(root, SHA)["formal_acceptance"])
                self.assertFalse(audit(root, "b" * 64, resident_c64=True)["formal_acceptance"])
                pairs = result["tiers"]["C64"]["pairs"]
                self.assertEqual(pairs[0]["arms"]["G"]["origin_tpot_mean_minus_25_ms"], -18)
                for role, value in (("D", 500), ("G", 300)):
                    tag = f"C64-{ident}-r2-{role}"
                    rows = [json.loads(line) for line in (root / tag / "requests-audited.jsonl").read_text().splitlines()]
                    analysis = json.loads((root / tag / "analysis.json").read_bytes())
                    for row in rows:
                        row["ttft_ms"] = value
                    refresh(analysis, rows)
                    write(f"{tag}/analysis.json", analysis)
                    write(f"{tag}/requests-audited.jsonl", rows, lines=True)
                (root / "transfer.json").write_text(json.dumps(hashes), encoding="utf-8")
                result = audit(root, SHA, resident_c64=True)
                self.assertEqual(result["status"], "FAIL")
                self.assertEqual(result["passed_pairs"], 0)
                self.assertEqual(result["observed_passing_pairs"], 2)
                second = result["tiers"]["C64"]["pairs"][1]["checks"]
                self.assertTrue(second["ttft_p99_40pct"])
                self.assertFalse(second["ttft_p99_strictly_under_300_ms"])


class PerformanceBoundaries(unittest.TestCase):
    def setUp(self):
        self.direct = dict(ttft_p99_ms=100, origin_tpot_mean_ms=10,
                           origin_tpot_p99_ms=12, rps=50)
        self.gateway = dict(ttft_p99_ms=60, origin_tpot_mean_ms=7,
                            origin_tpot_p99_ms=12, rps=50)

    def test_exact_thresholds_pass(self):
        self.assertTrue(all(performance_checks(self.direct, self.gateway).values()))

    def test_each_threshold_fails_independently(self):
        cases = (
            ("ttft_p99_ms", 60.0001, "ttft_p99_40pct"),
            ("origin_tpot_mean_ms", 7.0001, "origin_tpot_mean_30pct"),
            ("origin_tpot_p99_ms", 12.0001, "origin_tpot_p99_not_worse"),
            ("rps", 49.9999, "rps_not_worse"),
        )
        for field, adverse_value, expected_failure in cases:
            with self.subTest(field=field):
                gateway = dict(self.gateway, **{field: adverse_value})
                checks = performance_checks(self.direct, gateway)
                self.assertEqual({key for key, passed in checks.items() if not passed},
                                 {expected_failure})


class JITGate(unittest.TestCase):
    def test_observer_binds_and_counts_actual_log_bins(self):
        path = Path(__file__).parents[1] / "analysis" / "jit_events.py"
        spec = importlib.util.spec_from_file_location("jit_events", path)
        observer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(observer)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tag = "C32-test-r1-D"
            arm = root/tag
            arm.mkdir()
            (root/"campaign-plan.json").write_text("{}",encoding="utf-8")
            (arm/"analysis.json").write_text("{}",encoding="utf-8")
            (arm/"requests-audited.jsonl").write_text(json.dumps(
                dict(start_ns=1700000000500000000,end_ns=1700000002500000000))+"\n",encoding="utf-8")
            for port in PORTS:
                prefix = "INFO 11-14 22:13:19 engine ready\n"
                if port == PORTS[0]:
                    prefix += "WARNING 11-14 22:13:20 Triton kernel JIT compilation during inference: test.op.\n"
                (root/f"vllm-{port}.log").write_text(prefix,encoding="utf-8")
            proof = observer.scan_local(root, 0)
            self.assertEqual(proof["window_bounds_ns"][tag],[1700000000500000000,1700000002500000000])
            self.assertEqual(proof["windows"][tag][str(PORTS[0])]["by_kernel"],{"test.op":1})
            self.assertEqual(proof["windows"][tag][str(PORTS[0])]["first_warning_seconds_from_issue"],{"test.op":-.5})
            self.assertEqual(proof["windows"][tag][str(PORTS[1])]["count"],0)
            self.assertEqual(proof["campaign_plan_sha256"],hashlib.sha256(b"{}").hexdigest())

    def test_formal_requires_sealed_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            evidence_fixture(root, jit=False)
            result = audit(root, SHA)
            self.assertIn(JIT_EVIDENCE, result["missing"])
            self.assertFalse(result["formal_acceptance"])
            self.assertEqual(audit(root, diagnostic=True)["status"], "PASS")

    def test_in_window_warning_and_binding_veto(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write, hashes, ident = evidence_fixture(root)
            proof = json.loads((root/JIT_EVIDENCE).read_bytes())
            arm = f"C32-{ident}-r1-D"
            def seal():
                write(JIT_EVIDENCE, proof)
                (root/"transfer.json").write_text(json.dumps(hashes),encoding="utf-8")
            zero = proof["windows"][arm]["19011"]
            proof["windows"][arm]["19011"] = dict(count=1, by_kernel={"op":1}, first_warning_seconds_from_issue={"op":.01})
            seal()
            result = audit(root, SHA)
            pair = result["tiers"]["C32"]["pairs"][0]
            self.assertEqual((pair["pre_jit_status"],pair["status"]),("PASS","FAIL"))
            self.assertFalse(result["formal_acceptance"])
            self.assertEqual(pair["inference_jit"]["D"]["intersecting_warnings"],1)
            proof["windows"][arm]["19011"] = zero
            proof["window_bounds_ns"][arm][0] += 1
            seal()
            self.assertEqual(audit(root, SHA)["status"],"FAIL")
            proof["window_bounds_ns"][arm][0] -= 1
            proof["campaign_plan_sha256"] = "b" * 64
            seal()
            self.assertFalse(audit(root, SHA)["campaign_checks"]["inference_jit_bound"])

    def test_external_capture_is_diagnostic_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            evidence_fixture(root)
            observations = json.loads((root/JIT_EVIDENCE).read_bytes())
            self.assertFalse(audit(root, diagnostic=True, jit_observations=observations)["formal_acceptance"])
            with self.assertRaises(ValueError):
                audit(root, SHA, jit_observations=observations)


class EvidenceBoundaries(unittest.TestCase):
    def test_empty_directory_reports_each_tier_missing(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            result = audit(Path(folder))
        self.assertEqual(result["status"], "缺证据")
        self.assertEqual({tier: row["status"] for tier, row in result["tiers"].items()},
                         {f"C{level}": "缺证据" for level in (32, 64, 128, 256)})

    def test_full_contract_and_rejected_evidence(self):
        # Temporary fixtures only. These results never enter the D52 evidence directory.
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            write, hashes, ident = evidence_fixture(root)
            passed = audit(root, SHA)
            self.assertEqual(passed["status"], "PASS", passed["campaign_checks"])
            self.assertEqual(passed["passed_pairs"], 12)
            self.assertEqual(passed["tiers"]["C256"]["pairs"][0]["native_slots"], 128)
            self.assertEqual(audit(root, "b" * 64)["status"], "FAIL")

            def replace(name, value):
                write(name, value)
                (root / "transfer.json").write_text(json.dumps(hashes), encoding="utf-8")

            before = json.loads((root / "before.json").read_bytes())
            replace("before.json", dict(before, hostname="local-mock"))
            mock = audit(root, SHA)
            self.assertEqual(mock["status"], "FAIL")
            self.assertFalse(mock["campaign_checks"]["real_d52_and_clean_release"])
            replace("before.json", before)
            matrix = json.loads((root / "matrix-result.json").read_bytes())
            replace("matrix-result.json", dict(matrix, pairs=[matrix["pairs"][1], matrix["pairs"][0], *matrix["pairs"][2:]]))
            self.assertFalse(audit(root, SHA)["campaign_checks"]["exact_ordered_matrix"])
            replace("matrix-result.json", matrix)
            frozen = json.loads((root / "campaign-plan.json").read_bytes())
            reduced = {k: v for k, v in INPUT_HASHES.items() if k != "seed.labels.jsonl"}
            replace("campaign-plan.json", dict(frozen, input_hashes=reduced))
            self.assertEqual(audit(root, SHA)["status"], "缺证据")
            replace("campaign-plan.json", dict(frozen, input_hashes={**INPUT_HASHES, "seed.labels.jsonl": SHA}))
            self.assertEqual(audit(root, SHA)["status"], "FAIL")
            replace("campaign-plan.json", frozen)
            (root / f"C256-{ident}-r2-G/requests-audited.jsonl").unlink()
            incomplete = audit(root, SHA)
            self.assertEqual(incomplete["status"], "缺证据")
            self.assertEqual(incomplete["tiers"]["C256"]["status"], "缺证据")

    def test_matched_scope_cannot_formally_pass(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            evidence_fixture(root, protocol="matched")
            formal = audit(root, BASELINE_SHA)
            diagnostic = audit(root, diagnostic=True)
        self.assertFalse(formal["campaign_checks"]["formal_seed_protocol"])
        self.assertEqual(formal["status"], "FAIL")
        self.assertEqual(diagnostic["status"], "PASS")
        self.assertEqual(diagnostic["scope"], "DIAGNOSTIC")
        self.assertFalse(diagnostic["formal_acceptance"])

    def test_legacy_single_round_diagnostic(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            evidence_fixture(root, protocol=None, repeats=1)
            diagnostic = audit(root, diagnostic=True)
        self.assertEqual(diagnostic["status"], "PASS")
        self.assertTrue(diagnostic["archive_complete"])
        self.assertTrue(diagnostic["legacy_protocol"])
        self.assertFalse(diagnostic["formal_acceptance"])
        self.assertEqual(diagnostic["planned_pairs"], 4)

    def test_zero_response_retains_attempt_and_usage_events(self):
        analysis, manifest, command, native, rows = arm_fixture(128, "D", 1700000000)
        rows[-1].update(ok=False, done=False, status=0, oracle_ok=None, ttft_ms=None, delivery_tpot_ms=None,
                        error="ServerDisconnectedError", measurement_errors=["missing_output_usage", "missing_input_usage"])
        refresh(analysis, rows)
        result = audit_arm(analysis, manifest, command, native, rows, 128, "D")
        self.assertEqual(result["attempts"], dict(total=129, successful=128, failed=1))
        self.assertEqual(result["failure_counts"], dict(transport_requests=1, measurement_requests=1,
                                                       transport_requests_without_http_status=1,
                                                       measurement_events=2, measurement_on_successful_requests=0))
        self.assertEqual(result["flat"]["rps"], 128 / 60)
        self.assertTrue(result["checks"]["complete_records"])
        self.assertTrue(result["checks"]["analysis_matches_requests"])
        self.assertFalse(result["checks"]["zero_transport_failures"])
        self.assertFalse(result["checks"]["complete_measurements"])

    def test_proxy_cap_cannot_certify_c256(self):
        analysis, manifest, command, native, rows = arm_fixture(256, "G", 1700000000)
        for row in rows[128:256]:
            row["start_ns"] += 2 * 10**9
            row["end_ns"] += 2 * 10**9
        analysis["peak_observed_client_concurrency"] = 128
        analysis["gateway_proxy_limit"] = 256
        result = audit_arm(analysis, manifest, command, native, rows, 256, "G")
        self.assertEqual(result["client_peak"], 128)
        self.assertFalse(result["checks"]["client_peak"])

    def test_bad_reuse_missing_metric_and_short_dispatch(self):
        analysis, manifest, command, native, rows = arm_fixture(32, "G", 1700000000)
        rows[0].update(cache_status="HIT", oracle_ok=False)
        rows[1]["delivery_tpot_ms"] = None
        rows[-1]["start_ns"] -= 2 * 10**9
        refresh(analysis, rows)
        result = audit_arm(analysis, manifest, command, native, rows, 32, "G")
        self.assertFalse(result["checks"]["reuse_correct"])
        self.assertFalse(result["checks"]["complete_measurements"])
        self.assertFalse(result["checks"]["issue_coverage"])
        self.assertEqual(result["reuse"]["new_reused"], 1)
        self.assertEqual(result["reuse"]["oracle_wrong"], 1)
        self.assertEqual(len(result["errors"]["metric_missing"]["origin_tpot"]), 1)

    def test_waiting_backend_blocks_drain(self):
        analysis, manifest, command, native, rows = arm_fixture(32, "D", 1700000000)
        gauge = f'vllm:num_requests_waiting{{model_name="{MODEL}"}}'
        analysis["prometheus"][str(PORTS[0])][gauge]["after"] = 1
        result = audit_arm(analysis, manifest, command, native, rows, 32, "D")
        self.assertFalse(result["checks"]["drained"])

    def test_historical_real_arm_format(self):
        archive = Path(__file__).resolve().parents[2] / "routecache-batch8192-confirm-c64-20261118/c64-evidence.tar.gz"
        if not archive.is_file():
            self.skipTest("historical archive is absent")
        with tarfile.open(archive) as tar:
            files = {member.name: member for member in tar}
            for role in "DG":
                prefix = f"C64-{role}/"

                def read(name):
                    return json.load(tar.extractfile(files[prefix + name]))

                rows = [json.loads(line) for line in tar.extractfile(files[prefix + "requests-audited.jsonl"])]
                arm = audit_arm(read("analysis.json"), read("manifest.json"), read("native/command.json"),
                                read("native-result.json"), rows, 64, role)
                self.assertTrue(arm["checks"]["analysis_matches_requests"])
                self.assertTrue(arm["checks"]["drained"])
                self.assertEqual(arm["client_peak"], 64)
                self.assertEqual(len(arm["errors"]["transport"]), 1 if role == "D" else 0)
            self.assertEqual(audit_seed_rows(read("cache-seeds.json"))["seed_correct"], 64)

    def test_safe_export_chain_and_seed_gate(self):
        if not EXPORTER.is_file():
            self.skipTest("runner safe exporter is absent")
        spec = importlib.util.spec_from_file_location("safe_export_fixture", EXPORTER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        exporter_sha = hashlib.sha256(EXPORTER.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            arm = root / "C32-boundary-fixture-r1-G"
            arm.mkdir()
            analysis, _, _, _, rows = arm_fixture(32, "G", 1700000000)
            (arm / "analysis.json").write_text(json.dumps(analysis), encoding="utf-8")
            original = arm / "requests-audited.jsonl"
            original.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            seeds = [dict(intent_id=f"seed-{n}", status=200, done=True, finish_reasons=["stop"], oracle_ok=True,
                          expected=n, answer=json.dumps(dict(result=n if n else 1, reason="fixture"))) for n in range(64)]
            (arm / "cache-seeds.json").write_text(json.dumps(seeds), encoding="utf-8")
            exported = module.export(arm, exporter_sha)
            for filename, data in exported["files"].items():
                (arm / filename).write_bytes(base64.b64decode(data))
            original.unlink()
            (arm / "cache-seeds.json").unlink()
            (root / "transfer.json").write_text("{}", encoding="utf-8")

            def publish_proof(proof):
                path = arm / "safe-export.json"
                path.write_text(json.dumps(proof), encoding="utf-8")
                names = [path, *(arm / name for name in exported["files"])]
                hashes = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in names}
                (root / "transfer-extra.json").write_text(json.dumps(hashes), encoding="utf-8")

            proof = exported["proof"]
            publish_proof(proof)
            store = Evidence(root)
            requests, quality, _ = safe_window(store, arm.name, "G", exporter_sha)
            self.assertEqual((store.missing, store.invalid), ([], []))
            self.assertEqual(len(requests), 33)
            self.assertEqual(quality["seed_correct"], 63)
            self.assertEqual(quality["failed_seed_ordinals"], [1])
            mismatch = Evidence(root)
            safe_window(mismatch, arm.name, "G", "b" * 64)
            self.assertTrue(any("exporter SHA-256 mismatch" in error for error in mismatch.invalid))
            original.write_text("{}", encoding="utf-8")
            mismatch = Evidence(root)
            safe_window(mismatch, arm.name, "G", exporter_sha)
            self.assertTrue(any("source, output SHA-256" in error for error in mismatch.invalid))
            proof["files"]["requests-audited.safe.jsonl"].pop("source_sha256")
            publish_proof(proof)
            incomplete = Evidence(root)
            safe_window(incomplete, arm.name, "G", exporter_sha)
            self.assertTrue(any("source_sha256" in missing for missing in incomplete.missing))


if __name__ == "__main__":
    unittest.main()
