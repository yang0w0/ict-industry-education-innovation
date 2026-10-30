"""Decide whether a captured runtime trace really covers the anomaly window.

The central question of this campaign is **not** "did the trace endpoint
answer?" but "does the trace's own recorded interval overlap the interval
during which the anomaly was happening?".

Everything here is therefore computed from timestamps that can be attributed:

  * the anomaly events carry the **client's** wall clock at detection;
  * the trace carries its **own** start wall clock (the ``Sync ... N=1``
    record inside the trace) and its last recorded event;
  * a sustained stall is reconstructed from the client's per-request evidence
    in the CSV (``request_written_elapsed_ns`` / ``first_response_byte_elapsed_ns``).

A trace that only *starts after* the anomaly is explicitly labelled
``after_the_fact``; it is never presented as contemporaneous evidence.
"""
from __future__ import annotations

import csv
import datetime
import json
from pathlib import Path

from diagnose_gateway_runtime import classify_transport_error
import analyze_baseline_ledger as ledger

# The frozen long-wait threshold, unchanged from every earlier campaign.
LONG_WAIT_MS = 10000.0
# The frozen "client TTFT minus handler TTFT" threshold, also unchanged.
CLIENT_MINUS_HANDLER_MS = 1000.0


def load_diagnostic_events(path: Path) -> list[dict]:
    """Read the client's diagnostic event stream."""
    if not path.exists():
        return []
    events = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            events.append({"event": "unparsable", "line": number, "raw": line[:200]})
            continue
        event["_line"] = number
        events.append(event)
    return events


def cross_check_event_classes(events: list[dict]) -> dict:
    """Re-derive the transport class from the raw error text.

    The client classifies in real time; the analyser re-derives it from the
    recorded text with the independent Python classifier.  A disagreement
    would mean the real-time trigger could not be trusted.
    """
    checked = 0
    mismatches = []
    classes: dict[str, int] = {}
    for event in events:
        if event.get("event") != "transport_error":
            continue
        checked += 1
        recorded = event.get("class")
        derived = classify_transport_error(event.get("error", ""))
        classes[recorded] = classes.get(recorded, 0) + 1
        if recorded != derived:
            mismatches.append({"line": event.get("_line"), "recorded": recorded,
                               "derived": derived, "error": event.get("error", "")[:200]})
    return {"checked": checked, "classes": classes, "mismatches": mismatches,
            "ok": not mismatches,
            "note": "connectex alone is not a refusal; both classifiers require explicit wording"}


def event_unix(event: dict) -> float | None:
    raw = event.get("event_unix_ns")
    if isinstance(raw, (int, float)) and raw > 0:
        return raw / 1e9
    return None


def build_episodes(events: list[dict], gap_ms: float) -> list[dict]:
    """Group anomaly events into episodes.

    Two events belong to the same episode when they are at most ``gap_ms``
    apart.  An episode is the *sustained* form of the anomaly: a single
    refusal is an instant, a cluster of refusals is a window.
    """
    stamps = []
    for event in events:
        moment = event_unix(event)
        if moment is None:
            continue
        stamps.append((moment, event))
    stamps.sort(key=lambda item: item[0])
    episodes: list[dict] = []
    for moment, event in stamps:
        if episodes and moment - episodes[-1]["end_unix"] <= gap_ms / 1000.0:
            episode = episodes[-1]
            episode["end_unix"] = moment
            episode["events"].append(event)
        else:
            episodes.append({"start_unix": moment, "end_unix": moment, "events": [event]})
    for episode in episodes:
        episode["span_ms"] = round((episode["end_unix"] - episode["start_unix"]) * 1000, 3)
        episode["event_count"] = len(episode["events"])
        episode["sustained"] = episode["event_count"] > 1 or episode["span_ms"] > 0
        episode["kinds"] = sorted({e.get("event") for e in episode["events"]})
    return episodes


def stall_intervals(csv_path: Path, records: dict | None = None) -> dict[int, dict]:
    """Reconstruct the write -> first-byte windows from the client's evidence.

    A stall is the interval between "the request was written" and "the first
    response byte arrived".  It is the only anomaly shape in this system that
    is genuinely *sustained*, and therefore the only one a short trace can
    overlap meaningfully.

    The window is only counted when it is **unique and ordered** for that
    request (one write event, one first-byte event, non-negative gap) — the
    same validity rule the frozen criterion uses.

    ``confirmed`` applies the **full** frozen criterion: the write->first-byte
    gap must reach the threshold **and** the client's TTFT minus the handler's
    TTFT must reach its own threshold.  A long client-side wait on its own is
    not an anomaly: a cached response that the gateway replays or merges
    produces exactly that wait without any pre-handler stall.
    """
    records = records or {}
    result: dict[int, dict] = {}
    if not csv_path.exists():
        return result
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("warmup") == "true":
                continue
            if row.get("request_written_observed") != "true":
                continue
            if row.get("first_response_byte_observed") != "true":
                continue
            if row.get("request_write_events") != "1" or row.get("first_response_byte_events") != "1":
                continue
            try:
                started = datetime.datetime.fromisoformat(row["started_at"]).timestamp()
                wrote = int(row["request_written_elapsed_ns"])
                first_byte = int(row["first_response_byte_elapsed_ns"])
            except (KeyError, ValueError, TypeError):
                continue
            wait_ms = (first_byte - wrote) / 1e6
            if wait_ms < 0:
                continue
            try:
                trace_index = int(row["trace_index"])
            except (KeyError, ValueError, TypeError):
                continue
            client_ttft = ledger.client_ttft(row)
            record = records.get(row.get("request_id", ""), {})
            handler_ttft = record.get("first_visible_ttft_ms")
            gap_ms = (client_ttft - handler_ttft
                      if client_ttft is not None and handler_ttft is not None else None)
            result[trace_index] = {
                "trace_index": trace_index,
                "request_id": row.get("request_id", ""),
                "wait_ms": wait_ms,
                "start_unix": started + wrote / 1e9,
                "end_unix": started + first_byte / 1e9,
                "status_code": row.get("status_code", ""),
                "cache_status": row.get("cache_status", ""),
                "error": row.get("error", ""),
                "client_ttft_ms": client_ttft,
                "handler_ttft_ms": handler_ttft,
                "client_minus_handler_ttft_ms": gap_ms,
                "confirmed": bool(wait_ms >= LONG_WAIT_MS and gap_ms is not None
                                  and gap_ms >= CLIENT_MINUS_HANDLER_MS),
            }
    return result


def assess_coverage(traces: list[dict], events: list[dict], stalls: dict[int, dict],
                    episode_gap_ms: float) -> dict:
    """Judge each captured trace against the anomaly intervals.

    ``traces`` is a list of ``{"interval": {...}, "capture": {...}}`` entries.
    """
    transport_events = [e for e in events if e.get("event") == "transport_error"]
    candidate_events = [e for e in events if e.get("event") == "long_wait_candidate"]
    episodes = build_episodes(transport_events + candidate_events, episode_gap_ms)
    # Only a stall that satisfies the **full** frozen criterion is an anomaly.
    # A long client-side wait alone is not: a cached response that the gateway
    # replays or merges produces exactly that wait with no pre-handler stall.
    confirmed_stalls = {index: stall for index, stall in stalls.items() if stall["confirmed"]}
    benign_stalls = {index: stall for index, stall in stalls.items()
                     if stall["wait_ms"] >= LONG_WAIT_MS and not stall["confirmed"]}
    confirmed_indices = set(confirmed_stalls)
    # A long-wait **candidate** is not an anomaly until the frozen criterion
    # confirms it.  An unconfirmed candidate that happened to fall inside the
    # trace window is reported separately and never counted as coverage.
    confirmed_candidates = [e for e in candidate_events
                            if e.get("trace_index") in confirmed_indices]
    unconfirmed_candidates = [e for e in candidate_events
                              if e.get("trace_index") not in confirmed_indices]
    anomaly_events = transport_events + confirmed_candidates
    has_anomaly = bool(anomaly_events) or bool(confirmed_stalls)
    findings = []
    for entry in traces:
        interval = entry.get("interval") or {}
        capture = entry.get("capture") or {}
        finding = {
            "capture_index": capture.get("capture_index"),
            "trace_valid": bool(capture.get("valid")),
            "trace_bytes": capture.get("bytes"),
            "trace_path": capture.get("path"),
            "trace_error": capture.get("error"),
            "recorded_interval": interval,
            "trigger_event_unix": (entry.get("trigger_event") or {}).get("event", {}).get("event_unix_ns", 0) / 1e9
            if entry.get("trigger_event") else None,
        }
        if not capture.get("valid") or not interval.get("ok"):
            finding["coverage"] = "invalid_trace"
            finding["covered_events"] = []
            finding["overlapped_stalls"] = []
            findings.append(finding)
            continue
        start = interval["start_unix"]
        end = interval["end_unix_estimated"]
        covered = []
        for event in anomaly_events:
            moment = event_unix(event)
            if moment is None:
                continue
            if start <= moment <= end:
                covered.append({"line": event.get("_line"), "event": event.get("event"),
                                "class": event.get("class"), "trace_index": event.get("trace_index"),
                                "event_unix": moment})
        candidate_overlaps = []
        for event in unconfirmed_candidates:
            moment = event_unix(event)
            if moment is not None and start <= moment <= end:
                candidate_overlaps.append({"line": event.get("_line"),
                                           "trace_index": event.get("trace_index"),
                                           "event_unix": moment})
        overlapped = []
        for stall in confirmed_stalls.values():
            overlap_ms = (min(end, stall["end_unix"]) - max(start, stall["start_unix"])) * 1000
            if overlap_ms > 0:
                overlapped.append({"trace_index": stall["trace_index"], "wait_ms": stall["wait_ms"],
                                   "overlap_ms": round(overlap_ms, 3),
                                   "client_minus_handler_ttft_ms": stall["client_minus_handler_ttft_ms"],
                                   "stall_start_unix": stall["start_unix"],
                                   "stall_end_unix": stall["end_unix"]})
        overlapped.sort(key=lambda item: item["overlap_ms"], reverse=True)
        finding["covered_events"] = covered
        finding["overlapped_stalls"] = overlapped
        finding["unconfirmed_candidates_in_window"] = candidate_overlaps
        finding["trace_start_unix"] = start
        finding["trace_end_unix"] = end
        finding["benign_long_waits_not_counted"] = len(benign_stalls)
        if covered or overlapped:
            finding["coverage"] = "contemporaneous"
        elif candidate_overlaps:
            # The trace did record a candidate window, but the frozen criterion
            # did not confirm an anomaly there.  This is explicitly **not**
            # contemporaneous anomaly evidence.
            finding["coverage"] = "candidate_only"
        elif not has_anomaly:
            finding["coverage"] = "no_anomaly"
        else:
            finding["coverage"] = "after_the_fact"
        findings.append(finding)
    if not traces:
        coverage_class = "no_anomaly" if not has_anomaly else "no_trace_captured"
    else:
        classes = {f["coverage"] for f in findings}
        coverage_class = "contemporaneous" if "contemporaneous" in classes else (
            "invalid_trace" if classes == {"invalid_trace"} else (
                "no_anomaly" if classes == {"no_anomaly"} else (
                    "candidate_only" if "candidate_only" in classes else "after_the_fact")))
    return {
        "anomaly_event_count": len(anomaly_events),
        "transport_error_event_count": len(transport_events),
        "candidate_event_count": len(candidate_events),
        "unconfirmed_candidate_count": len(unconfirmed_candidates),
        "has_anomaly": has_anomaly,
        "episodes": episodes,
        "confirmed_stall_count": len(confirmed_stalls),
        "benign_long_wait_count": len(benign_stalls),
        "benign_long_waits": sorted(
            [{"trace_index": s["trace_index"], "wait_ms": s["wait_ms"],
              "cache_status": s.get("cache_status", ""),
              "handler_ttft_ms": s.get("handler_ttft_ms"),
              "client_minus_handler_ttft_ms": s.get("client_minus_handler_ttft_ms")}
             for s in benign_stalls.values()], key=lambda item: -item["wait_ms"])[:20],
        "findings": findings,
        "coverage_class": coverage_class,
        "notes": [
            "A trace started after an anomaly is aftermath evidence, not a recording of the anomaly.",
            "Wall-clock comparisons span processes and are limited by wall-clock resolution.",
            "A covered event means the event happened while the trace was recording.",
            "A long-wait candidate is not an anomaly until the full frozen criterion confirms it; "
            "candidate_only means the trace recorded a candidate window that stayed unconfirmed.",
        ],
    }


def read_summaries(path: Path) -> dict:
    """Read the diagnostic channel's own summary (drops, write errors, delay)."""
    summary_path = Path(str(path) + ".summary.json")
    if not summary_path.exists():
        return {"available": False}
    return {"available": True, **json.loads(summary_path.read_text(encoding="utf-8"))}


# Cache-served responses are produced by the gateway itself: a HIT replays a
# stored answer and a MERGED response joins an in-flight leader.  Neither
# creates a *second* generation at the Mock, so such a request legitimately has
# no Mock stage record of its own.  The frozen C audit counts a complete
# success without a Mock record as a gap, so the gap has to be explained
# rather than silently accepted.
CACHE_SERVED_STATUSES = {"HIT", "MERGED", "STORED_HIT", "MERGE_WAITER"}


def explain_missing_mock_records(csv_path: Path, mock_request_ids: set) -> dict:
    """Split missing Mock records into cache-explained and unexplained gaps."""
    result = dict(total_missing=0, explained_by_cache_served=0, unexplained=0,
                  cache_status_of_missing={}, unexplained_request_ids=[])
    if not csv_path.exists():
        return result
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("warmup") == "true":
                continue
            request_id = (row.get("request_id") or "").strip()
            if not request_id or request_id in mock_request_ids:
                continue
            status = (row.get("cache_status") or "").strip()
            complete = (row.get("status_code") == "200" and row.get("request_state") == "completed"
                        and row.get("response_complete") == "true")
            if not complete:
                continue
            result["total_missing"] += 1
            result["cache_status_of_missing"][status] = \
                result["cache_status_of_missing"].get(status, 0) + 1
            if status in CACHE_SERVED_STATUSES:
                result["explained_by_cache_served"] += 1
            else:
                result["unexplained"] += 1
                if len(result["unexplained_request_ids"]) < 50:
                    result["unexplained_request_ids"].append(request_id)
    result["fully_explained"] = result["unexplained"] == 0
    result["note"] = ("a HIT or MERGED response is produced by the gateway and creates no second "
                      "Mock generation; such a request legitimately has no Mock record of its own")
    return result


def collect_mock_request_ids(folder: Path) -> set:
    """Read the Mock stage records written by this arm."""
    ids: set = set()
    for path in sorted(folder.glob("mock-*.log")):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if record.get("event") == "mock_request_stages" and record.get("request_id"):
                    ids.add(record["request_id"])
    return ids
