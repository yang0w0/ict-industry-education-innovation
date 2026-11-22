import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import planning_policy_trial as trial


def write(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")


def lines(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


class PlanningPolicyTrialTest(unittest.TestCase):
    def arm(self, case, mode, hits, bad_new=False):
        (case / "native").mkdir(parents=True)
        write(case / "manifest.json", dict(role="G", concurrency=64, issue_seconds=60,
                                           input_sha256=trial.INPUT, gateway_sha256=trial.GATEWAY))
        write(case / "native/command.json", dict(input_sha256=trial.INPUT, resolved=dict(
            concurrency=64, duration=60, requests=64, grace=240, format="raw_payload", sampling="sequential")))
        write(case / "native-result.json", dict(returncode=0, error=None, cleanup_alive=[]))
        write(case / "analysis.json", dict(counts=dict(native_raw_records=64, native_metric_records=64),
                                            native_summary=dict(is_complete=True, was_cancelled=False)))
        write(case / "cache-seeds.json", [dict(oracle_ok=True, status=200, done=True, finish_reasons=["stop"])] * 64)
        write(case / "planning-residents.json", dict(drained_before=True, drained_after=True, same_residents=True,
              policy_sha256=mode, identities_sha256="stable", normalized_config_sha256="fixed", seed_protocol="one",
              points_after_prime=64))
        requests, labels, events = [], [], []
        for i in range(64):
            hit = i in hits or (i == 63 and bad_new)
            kind = "semantic" if i < 32 else "new"
            labels.append(dict(payload_sha256=str(i), kind=kind))
            requests.append(dict(session_num=i, request_id=f"req-{i}", start_ns=1, end_ns=i + 1001,
                payload_sha256=str(i), kind=kind, cache_status="HIT" if hit else "MISS", cache_layer="L3" if hit else "",
                ok=True, oracle_ok=True, status=200, done=True, truncated=False, error="", measurement_errors=[],
                native_input_matches_usage=True, native_output_matches_usage=True, backend="" if hit else "test",
                ttft_ms=1 + i, delivery_tpot_ms=10 + i))
            events.append(dict(msg="request", request_id=f"req-{i}", phase_segments=dict(cache_semantic_ms=i),
                semantic_reason="verified_planning" if mode and hit and i < 32 else "low_margin",
                semantic_observation=dict(rerank=dict(rpc_started=not hit, rpc_done=not hit))))
        lines(case / "requests-audited.jsonl", requests)
        lines(case / "gateway.log", events)
        return trial.arm_report(case, labels, 64, 60, mode)

    def test_exact_pair_keeps_quality_and_common_origin_denominators(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            off = self.arm(root / "off", None, {0, 1})
            on = self.arm(root / "on", trial.POLICY, {1, 2, 3})
            result = trial.pair_report(off, on)
            self.assertTrue(all(result["checks"].values()))
            self.assertEqual((result["retained"], result["added"], result["regressed"], result["net"]), (1, 2, 1, 1))
            self.assertEqual(result["common_origin_tpot_ms"]["on"]["n"], 60)
            self.assertEqual(result["on"]["l3_hit_ms"]["p50"], 2)
            self.assertEqual(result["on"]["rerank_rpc_done"], 61)
            rejected = self.arm(root / "misuse", trial.POLICY, {1, 2, 3}, bad_new=True)
            self.assertFalse(trial.pair_report(off, rejected)["checks"]["on_arm_quality"])
            off[0]["gateway_sha256"] = on[0]["gateway_sha256"] = "f" * 64
            self.assertFalse(trial.pair_report(off, on)["checks"]["matched_fixed_scope"])
            self.assertTrue(trial.pair_report(off, on, binary_sha="f" * 64)["checks"]["matched_fixed_scope"])

    def test_full_gate_selects_only_the_bound_complete_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            off = self.arm(root / "off", None, {0})
            on = self.arm(root / "on", trial.POLICY, {0, 1})
            evidence = self.arm(trial.case_path(root, "policy-evidence"), trial.POLICY, {0, 1})
            evidence[0]["gateway_sha256"] = "f" * 64
            trace = trial.case_path(root, "policy-evidence") / "planning-events.private.jsonl"
            trace.write_text("{}\n", encoding="utf-8")
            labels = [dict(kind="semantic" if i < 32 else "new") for i in range(2000)]
            rows = [dict(index=i, strict_sources_proven=i < 2) for i in range(32)]
            proof_path = root / "recovered.safe.json"
            rows_path = root / "recovered.safe.jsonl"
            selected = dict(replay_proof=Path(proof_path.name), replay_rows=rows_path)

            def seal(summary_path, ledger_path, ledger, dropped=0):
                lines(ledger_path, ledger)
                write(summary_path, dict(input_sha256=trial.INPUT, input_labels_sha256=trial.LABELS,
                      policy_sha256=trial.POLICY, gateway_sha256=evidence[0]["gateway_sha256"],
                      manifest_sha256=trial.sha(trace.parent / "manifest.json"),
                      events_sha256=trial.sha(trace), rows_sha256=trial.sha(ledger_path),
                      audited_sha256=evidence[0]["audited_sha256"], first_pass_count=2000,
                      semantic_count=len(ledger), strict_sources_proven=sum(row["strict_sources_proven"] for row in ledger),
                      trace=dict(complete=True, dropped=dropped)))

            def check(**paths):
                with patch.object(trial, "arm_report", side_effect=[off, on, evidence]):
                    return trial.short_proof(root, root, labels, **paths)

            legacy_paths = (root / trial.SHORT_PROOF, root / trial.SHORT_ROWS)
            seal(*legacy_paths, [dict(row, strict_sources_proven=False) for row in rows])
            legacy = [path.read_bytes() for path in legacy_paths]
            seal(proof_path, rows_path, rows)
            with self.assertRaisesRegex(ValueError, "Raw stop"):
                check()
            self.assertEqual(check(**selected), on[0])
            with self.assertRaisesRegex(ValueError, "Supply both"):
                check(replay_proof=proof_path)
            with self.assertRaisesRegex(ValueError, "inside the evidence root"):
                check(replay_proof=Path("../wrong.safe.json"), replay_rows=rows_path)
            with self.assertRaisesRegex(ValueError, "Replay digest.*rows_sha256"):
                check(replay_proof=proof_path, replay_rows=legacy_paths[1])
            with rows_path.open("a", encoding="utf-8") as ledger:
                ledger.write("{}\n")
            with self.assertRaisesRegex(ValueError, "Replay digest.*rows_sha256"):
                check(**selected)
            seal(proof_path, rows_path, [*rows[:-1], dict(index=32, strict_sources_proven=False)])
            with self.assertRaisesRegex(ValueError, "Raw stop"):
                check(**selected)
            seal(proof_path, rows_path, rows, dropped=1)
            with self.assertRaisesRegex(ValueError, "Raw stop"):
                check(**selected)
            seal(proof_path, rows_path, rows)
            trace.write_text("{}\n{}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Replay digest.*events_sha256"):
                check(**selected)
            self.assertEqual([path.read_bytes() for path in legacy_paths], legacy)

    def test_full_cli_passes_replay_paths_to_the_exact_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            args = ["planning_policy_trial.py", "run", "full", "--execute", "--system-output",
                    "--reviewed-policy-sha256", trial.POLICY, "--short-root", str(root), "--evidence-root", str(root),
                    "--replay-proof", "new.safe.json", "--replay-rows", "new.safe.jsonl"]
            with patch.object(sys, "argv", args), patch.object(trial, "run") as run:
                trial.main()
            run.assert_called_once_with("full", trial.GATEWAY, root, root, Path(trial.__file__).resolve().parent,
                                        system_output=True, replay_proof=Path("new.safe.json"),
                                        replay_rows=Path("new.safe.jsonl"))


if __name__ == "__main__":
    unittest.main()
