"""Pure filesystem/clock tests: no HTTP, processes, model fixtures or services."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from perf_day_calendar import (CalendarAdmissionError, ORIGINAL_CALENDAR_DEADLINE_UNIX,
                               check_calendar_admission)


class CalendarAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="calendar-admission-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/"main").mkdir()
        self.caps = dict(hard_limit_bytes=1073741824, early_stop_bytes=805306368, finish_reserve_bytes=67108864)
        self.targets = dict(first_nonempty_content_ttft_p99_reduction=.5,
                            pre_registered_NEW_generation_window_tpot_p99_reduction=.3)
        self.protocol = dict(schema="performance_day_formal_protocol_v2", resources=dict(self.caps),
                             repetition=dict(minimum_final_rounds=3), arrival=dict(formal_seconds=600, formal_count=14400),
                             phases=dict(formal=dict(NEW=7200)))
        self.protocol_path = self.root/"formal.json"
        self.protocol_hash = self.write(self.protocol_path, self.protocol)
        self.auth_path = self.root/"main"/"user-calendar-authorization.json"
        self.auth = dict(schema="pd31_calendar_continuation_user_authorization_v1", user_authorized=True,
                         user_response="保持全部门槛，继续到三轮完成（可跨天）", only_calendar_deadline_extended=True,
                         original_deadline_utc="2026-10-31T15:59:59Z", base_formal_protocol_sha256=self.protocol_hash,
                         until_target_qualified_rounds=3, targets=dict(self.targets), **self.caps,
                         every_face_formal_seconds=600, every_face_formal_count=14400, every_face_NEW_count=7200,
                         window_activation_still_explicit=True, ordinary_entry_enabled=False)
        self.plan = dict(schema="performance_day_direct_formal_series_v2", arm="D", mode="direct_formal",
                         master_root=str(self.root), wall_limit_seconds=1200, cleanup_reserve_seconds=180,
                         audit_timeout_seconds=120, evidence_reserve_seconds=30, drain_seconds=30,
                         formal_protocol_path=str(self.protocol_path), formal_protocol_sha256=self.protocol_hash, **self.caps)
        self.master = dict(deadline_utc="2026-10-31T15:59:59Z", targets=dict(self.targets),
                           final_alternating_rounds_min=3, ordinary_performance_entry_enabled=False,
                           current_service_window=dict(status="closed"), **self.caps)
        self.bind()

    def write(self, path, value):
        data = json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
        path.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def bind(self):
        ref = dict(path=str(self.auth_path), sha256=self.write(self.auth_path, self.auth))
        self.plan["calendar_continuation_authorization"] = dict(ref)
        self.master["calendar_continuation_authorization"] = dict(ref)

    def check(self, plan=None, master=None, now=None):
        return check_calendar_admission(self.plan if plan is None else plan,
                                        self.master if master is None else master,
                                        ORIGINAL_CALENDAR_DEADLINE_UNIX+86400 if now is None else now)

    def test_old_plan_keeps_exact_boundary_and_master_alone_does_not_extend(self):
        plan = dict(self.plan)
        del plan["calendar_continuation_authorization"]
        boundary = ORIGINAL_CALENDAR_DEADLINE_UNIX-plan["wall_limit_seconds"]-120
        self.assertEqual(self.check(plan=plan, now=boundary-1)["policy"], "legacy_day_deadline")
        for now in (boundary, boundary+1, ORIGINAL_CALENDAR_DEADLINE_UNIX+86400):
            with self.subTest(now=now), self.assertRaises(CalendarAdmissionError):
                self.check(plan=plan, now=now)

    def test_explicit_cross_day_receipt_changes_calendar_only_without_activation(self):
        before = copy.deepcopy((self.plan, self.master))
        receipt = self.check()
        self.assertEqual(receipt["policy"], "user_calendar_continuation")
        self.assertIsNone(receipt["effective_calendar_deadline_unix"])
        self.assertTrue(receipt["calendar_only_override"])
        for field in ("window_activation_authorized", "ordinary_entry_authorized", "formal_performance_admission", "per_window_controls_changed"):
            self.assertIs(receipt[field], False)
        self.assertEqual(receipt["existing_wall_limit_seconds"], 1200)
        self.assertEqual(receipt["calendar_closure_margin_seconds"], 120)
        self.assertEqual((self.plan, self.master), before)

    def test_controlled_direct_screen_and_native_keep_same_policy(self):
        plans = [dict(self.plan, mode="direct_screen"),
                 dict(self.plan, schema="pd31_native_batch_v1", mode="candidate_screen", arm="O"),
                 dict(self.plan, schema="pd31_native_batch_v1", mode="candidate_formal", arm="G")]
        for plan in plans:
            with self.subTest(arm=plan["arm"], mode=plan["mode"]):
                self.assertTrue(self.check(plan=plan)["calendar_only_override"])
        for plan in (dict(self.plan, mode="calibration"), dict(self.plan, schema="ordinary_semantic_perf"), dict(self.plan, arm="unknown")):
            with self.assertRaises(CalendarAdmissionError):
                self.check(plan=plan)

    def test_missing_or_malformed_binding_never_falls_back(self):
        for value in (None, False, "true", {}, {"path": str(self.auth_path)},
                      {"path": "relative.json", "sha256": "a"*64},
                      {"path": str(self.auth_path), "sha256": "bad"}):
            plan = dict(self.plan, calendar_continuation_authorization=value)
            with self.subTest(value=value), self.assertRaises(CalendarAdmissionError):
                self.check(plan=plan, now=0)
        master = dict(self.master)
        del master["calendar_continuation_authorization"]
        with self.assertRaises(CalendarAdmissionError):
            self.check(master=master)
        master = copy.deepcopy(self.master)
        master["calendar_continuation_authorization"]["sha256"] = "a"*64
        with self.assertRaises(CalendarAdmissionError):
            self.check(master=master)

    def test_nonbusiness_review_requires_zero_caps_and_cannot_hide_load(self):
        review = dict(self.plan, schema="pd31_serial_nonbusiness_review_v1",
                      business_cap=0, http_cap=0, real_services_cap=0)
        del review["arm"]
        receipt = self.check(plan=review)
        self.assertEqual(receipt["calendar_plan_class"], "nonbusiness_review")
        self.assertFalse(receipt["window_activation_authorized"])
        self.assertFalse(receipt["ordinary_entry_authorized"])
        self.assertTrue(self.check(plan=dict(review, phases=[], business_chat_cap=0))["calendar_only_override"])
        for key in ("business_cap", "http_cap", "real_services_cap"):
            missing = dict(review)
            del missing[key]
            with self.subTest(missing=key), self.assertRaises(CalendarAdmissionError):
                self.check(plan=missing)
            for value in (True, False, 0.0, -1, 1, "0", None):
                with self.subTest(cap=key, value=value), self.assertRaises(CalendarAdmissionError):
                    self.check(plan=dict(review, **{key: value}), now=0)
        for fields in (dict(arm="O"), dict(arm=None), dict(phases=[{"count": 1}]),
                       dict(phases=None), dict(phases={}), dict(business_chat_cap=1),
                       dict(business_chat_cap=True), dict(business_chat_cap=0.0),
                       dict(business_chat_cap=-1)):
            with self.subTest(fields=fields), self.assertRaises(CalendarAdmissionError):
                self.check(plan=dict(review, **fields))

    def test_user_record_sha_owner_and_json_fail_closed(self):
        self.auth_path.write_bytes(b"{}")
        with self.assertRaises(CalendarAdmissionError):
            self.check()
        self.bind()
        outside = self.root/"outside-main.json"
        ref = dict(path=str(outside), sha256=self.write(outside, self.auth))
        self.plan["calendar_continuation_authorization"] = ref
        self.master["calendar_continuation_authorization"] = ref
        with self.assertRaises(CalendarAdmissionError):
            self.check()
        self.bind()
        self.auth_path.write_bytes(b"not-json")
        actual_hash = hashlib.sha256(self.auth_path.read_bytes()).hexdigest()
        for value in (self.plan, self.master):
            value["calendar_continuation_authorization"]["sha256"] = actual_hash
        with self.assertRaises(CalendarAdmissionError):
            self.check()
        self.auth_path.unlink()
        with self.assertRaises(CalendarAdmissionError):
            self.check()

    def test_required_user_flags_are_strict_and_ordinary_entry_stays_closed(self):
        original = dict(self.auth)
        for key in ("user_authorized", "only_calendar_deadline_extended", "window_activation_still_explicit"):
            for value in (False, 1, "true", None):
                with self.subTest(key=key, value=value):
                    self.auth = dict(original, **{key: value})
                    self.bind()
                    with self.assertRaises(CalendarAdmissionError):
                        self.check()
        self.auth = dict(original, ordinary_entry_enabled=True)
        self.bind()
        with self.assertRaises(CalendarAdmissionError):
            self.check()
        self.auth = original
        self.bind()
        with self.assertRaises(CalendarAdmissionError):
            self.check(master=dict(self.master, ordinary_performance_entry_enabled=True))

    def test_targets_rounds_and_resource_caps_cannot_be_changed(self):
        original_auth = copy.deepcopy(self.auth)
        for source_name in ("plan", "master", "auth"):
            for key, value in self.caps.items():
                source = getattr(self, source_name)
                old = source[key]
                source[key] = value+1
                if source_name == "auth":
                    self.bind()
                with self.subTest(source=source_name, key=key), self.assertRaises(CalendarAdmissionError):
                    self.check()
                source[key] = old
                self.bind()
        for source_name in ("auth", "master"):
            source = getattr(self, source_name)
            for key, old in self.targets.items():
                source["targets"][key] = old-.01
                self.bind()
                with self.assertRaises(CalendarAdmissionError):
                    self.check()
                source["targets"][key] = old
        for field, source in (("until_target_qualified_rounds", self.auth), ("final_alternating_rounds_min", self.master)):
            source[field] = 2
            self.bind()
            with self.assertRaises(CalendarAdmissionError):
                self.check()
            source[field] = 3
        self.auth = original_auth
        self.bind()

    def test_original_deadline_metadata_and_recorded_user_response_are_preserved(self):
        with self.assertRaises(CalendarAdmissionError):
            self.check(master=dict(self.master, deadline_utc="2026-11-01T15:59:59Z"))
        for changes in (dict(original_deadline_utc="2026-11-01T15:59:59Z"), dict(user_response=""), dict(schema="unknown")):
            original = self.auth
            self.auth = dict(original, **changes)
            self.bind()
            with self.assertRaises(CalendarAdmissionError):
                self.check()
            self.auth = original
            self.bind()

    def test_base_protocol_sha_and_actual_core_contract_are_bound(self):
        plan = dict(self.plan, formal_protocol_sha256="a"*64)
        with self.assertRaises(CalendarAdmissionError):
            self.check(plan=plan)
        self.protocol_path.write_bytes(b"{}")
        with self.assertRaises(CalendarAdmissionError):
            self.check()
        for mutate in (lambda p: p["arrival"].update(formal_seconds=599),
                       lambda p: p["arrival"].update(formal_count=14399),
                       lambda p: p["phases"]["formal"].update(NEW=7199),
                       lambda p: p["repetition"].update(minimum_final_rounds=2),
                       lambda p: p["resources"].update(hard_limit_bytes=1073741825)):
            modified = copy.deepcopy(self.protocol)
            mutate(modified)
            new_hash = self.write(self.protocol_path, modified)
            self.plan["formal_protocol_sha256"] = new_hash
            self.auth["base_formal_protocol_sha256"] = new_hash
            self.bind()
            with self.assertRaises(CalendarAdmissionError):
                self.check()

    def test_authorized_formal_definition_cannot_be_relaxed_for_screens(self):
        for key in ("every_face_formal_seconds", "every_face_formal_count", "every_face_NEW_count"):
            old = self.auth[key]
            self.auth[key] = old-1
            self.bind()
            with self.assertRaises(CalendarAdmissionError):
                self.check(plan=dict(self.plan, mode="direct_screen"))
            self.auth[key] = old
        self.bind()

    def test_malformed_protocol_sections_are_rejected_as_policy_errors(self):
        for key in ("repetition", "resources", "arrival", "phases"):
            modified = copy.deepcopy(self.protocol)
            modified[key] = []
            new_hash = self.write(self.protocol_path, modified)
            self.plan["formal_protocol_sha256"] = new_hash
            self.auth["base_formal_protocol_sha256"] = new_hash
            self.bind()
            with self.subTest(key=key), self.assertRaises(CalendarAdmissionError):
                self.check()

    def test_invalid_calendar_clock_and_wall_are_not_admitted(self):
        for now in (True, "1793462399", float("nan"), float("inf"), -1):
            with self.subTest(now=now), self.assertRaises(CalendarAdmissionError):
                check_calendar_admission(self.plan, self.master, now)
        for wall in (False, "1200", float("nan"), float("inf"), -1, 0):
            with self.subTest(wall=wall), self.assertRaises(CalendarAdmissionError):
                self.check(plan=dict(self.plan, wall_limit_seconds=wall))

    def test_default_clock_is_injected_without_sleep_or_deadline_rewrite(self):
        with patch("perf_day_calendar.time.time", return_value=ORIGINAL_CALENDAR_DEADLINE_UNIX+86400):
            receipt = check_calendar_admission(self.plan, self.master)
        self.assertEqual(receipt["checked_unix"], ORIGINAL_CALENDAR_DEADLINE_UNIX+86400)
        self.assertEqual(self.master["deadline_utc"], "2026-10-31T15:59:59Z")


if __name__ == "__main__":
    unittest.main()
