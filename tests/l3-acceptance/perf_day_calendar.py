"""M16 calendar admission only; never activates a window or changes its limits."""
from collections.abc import Mapping
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import time

ORIGINAL_CALENDAR_DEADLINE_UNIX = 1793462399
CALENDAR_CLOSURE_MARGIN_SECONDS = 120
_REFERENCE = "calendar_continuation_authorization"
_TARGETS = {"first_nonempty_content_ttft_p99_reduction": .5,
            "pre_registered_NEW_generation_window_tpot_p99_reduction": .3}
_CAPS = {"hard_limit_bytes": 1073741824, "early_stop_bytes": 805306368,
         "finish_reserve_bytes": 67108864}


class CalendarAdmissionError(ValueError):
    """Calendar admission or explicitly requested authorization is invalid."""


def _require(condition, message):
    if not condition:
        raise CalendarAdmissionError(message)


def _number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _reference(value, label):
    _require(isinstance(value, Mapping) and set(value) == {"path", "sha256"}, label+" reference fields invalid")
    _require(isinstance(value["path"], str) and Path(value["path"]).is_absolute(), label+" path must be absolute")
    _require(isinstance(value["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]), label+" SHA256 invalid")
    return dict(value)


def _read(path, expected, label):
    try:
        data = Path(path).read_bytes()
        _require(hashlib.sha256(data).hexdigest() == expected, label+" bytes/SHA256 differ")
        value = json.loads(data)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CalendarAdmissionError(label+" cannot be read: "+str(exc)) from exc
    _require(isinstance(value, Mapping), label+" must be an object")
    return value


def _fixed_int(value, expected, label):
    _require(type(value) is int and value == expected, label+" changed")


def check_calendar_admission(plan, master, now_unix=None):
    """Return a receipt or raise; an absent plan binding retains the original cutoff.

    The explicit reference must match the master's main-owned user record. Only
    the calendar cutoff can be removed. Existing immutable window, monotonic
    wall/drain/stop, resource, source and request-accounting gates remain callers'
    responsibilities. This function has no process/network actions or mutations.
    """
    _require(isinstance(plan, Mapping) and isinstance(master, Mapping), "plan/master must be objects")
    now = time.time() if now_unix is None else now_unix
    wall = plan.get("wall_limit_seconds")
    _require(_number(now) and now >= 0, "calendar clock must be finite nonnegative seconds")
    _require(_number(wall) and wall > 0, "wall limit must remain finite positive seconds")
    latest = now+wall+CALENDAR_CLOSURE_MARGIN_SECONDS
    _require(_number(latest), "calendar upper bound is not finite")
    receipt = dict(schema="performance_day_calendar_admission_v1", policy="legacy_day_deadline",
                   checked_unix=now, original_calendar_deadline_unix=ORIGINAL_CALENDAR_DEADLINE_UNIX,
                   effective_calendar_deadline_unix=ORIGINAL_CALENDAR_DEADLINE_UNIX,
                   calendar_closure_margin_seconds=CALENDAR_CLOSURE_MARGIN_SECONDS,
                   existing_wall_limit_seconds=wall, projected_calendar_upper_bound_unix=latest,
                   calendar_only_override=False, window_activation_authorized=False,
                   ordinary_entry_authorized=False, formal_performance_admission=False,
                   per_window_controls_changed=False)
    if _REFERENCE not in plan:
        _require(latest < ORIGINAL_CALENDAR_DEADLINE_UNIX,
                 "insufficient remaining calendar deadline for wall, drain and evidence closure")
        return receipt
    ref = _reference(plan[_REFERENCE], "plan calendar authorization")
    master_ref = _reference(master.get(_REFERENCE), "master calendar authorization")
    _require(ref == master_ref, "plan/master calendar authorization binding differs")
    root = plan.get("master_root")
    _require(isinstance(root, str) and Path(root).is_absolute(), "master root must be absolute")
    _require(Path(ref["path"]).resolve().parent == (Path(root)/"main").resolve(),
             "calendar authorization must be inside declared master main directory")
    auth = _read(ref["path"], ref["sha256"], "calendar user authorization")
    _require(auth.get("schema") == "pd31_calendar_continuation_user_authorization_v1", "unknown calendar authorization schema")
    for key in ("user_authorized", "only_calendar_deadline_extended", "window_activation_still_explicit"):
        _require(auth.get(key) is True, "calendar authorization requires explicit "+key)
    _require(auth.get("ordinary_entry_enabled") is False and master.get("ordinary_performance_entry_enabled") is False,
             "calendar authorization cannot enable ordinary performance entry")
    _require(isinstance(auth.get("user_response"), str) and bool(auth["user_response"].strip()),
             "calendar authorization lacks recorded user response")
    original_utc = datetime.fromtimestamp(ORIGINAL_CALENDAR_DEADLINE_UNIX, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _require(auth.get("original_deadline_utc") == master.get("deadline_utc") == original_utc,
             "original calendar deadline metadata changed")
    direct = (plan.get("arm") == "D" and plan.get("mode") in ("direct_formal", "direct_screen")
              and plan.get("schema") == "performance_day_direct_formal_series_v2")
    native = plan.get("arm") in ("G", "O") and plan.get("schema") == "pd31_native_batch_v1"
    review = (plan.get("schema") == "pd31_serial_nonbusiness_review_v1"
              and all(type(plan.get(key)) is int and plan[key] == 0
                      for key in ("business_cap", "http_cap", "real_services_cap"))
              and "arm" not in plan
              and ("phases" not in plan or type(plan["phases"]) is list and not plan["phases"])
              and ("business_chat_cap" not in plan
                   or type(plan["business_chat_cap"]) is int and plan["business_chat_cap"] == 0))
    _require(direct or native or review, "calendar continuation requires a controlled face or strict zero-business review")
    _require(auth.get("targets") == master.get("targets") == _TARGETS, "calendar continuation changes50/30 targets")
    _fixed_int(auth.get("until_target_qualified_rounds"), 3, "authorized target rounds")
    _fixed_int(master.get("final_alternating_rounds_min"), 3, "master target rounds")
    for label, source in (("authorization", auth), ("master", master), ("plan", plan)):
        for key, expected in _CAPS.items():
            _fixed_int(source.get(key), expected, label+" "+key)
    proto_ref = _reference(dict(path=plan.get("formal_protocol_path"), sha256=plan.get("formal_protocol_sha256")),
                           "base formal protocol")
    _require(proto_ref["sha256"] == auth.get("base_formal_protocol_sha256"), "calendar base formal protocol binding differs")
    protocol = _read(proto_ref["path"], proto_ref["sha256"], "base formal protocol")
    _require(protocol.get("schema") == "performance_day_formal_protocol_v2", "unknown frozen base protocol")
    for key in ("repetition", "resources", "arrival", "phases"):
        _require(isinstance(protocol.get(key), Mapping), "protocol "+key+" must be an object")
    _require(isinstance(protocol["phases"].get("formal"), Mapping), "protocol formal phase must be an object")
    _fixed_int(protocol.get("repetition", {}).get("minimum_final_rounds"), 3, "protocol target rounds")
    for key, expected in _CAPS.items():
        _fixed_int(protocol.get("resources", {}).get(key), expected, "protocol "+key)
    for auth_key, actual, expected in (
            ("every_face_formal_seconds", protocol.get("arrival", {}).get("formal_seconds"), 600),
            ("every_face_formal_count", protocol.get("arrival", {}).get("formal_count"), 14400),
            ("every_face_NEW_count", protocol.get("phases", {}).get("formal", {}).get("NEW"), 7200)):
        _fixed_int(auth.get(auth_key), expected, "authorized "+auth_key)
        _fixed_int(actual, expected, "protocol "+auth_key)
    receipt.update(policy="user_calendar_continuation", effective_calendar_deadline_unix=None,
                   calendar_only_override=True, calendar_continuation_authorization=ref,
                   calendar_plan_class="direct" if direct else "native" if native else "nonbusiness_review",
                   base_formal_protocol_sha256=proto_ref["sha256"], targets=dict(_TARGETS),
                   until_target_qualified_rounds=3)
    return receipt
