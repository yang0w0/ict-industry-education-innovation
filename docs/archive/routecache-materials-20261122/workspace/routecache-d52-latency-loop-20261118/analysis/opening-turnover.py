"""Count observed origin slot turnover at the paired C256 TTFT deadline."""
import argparse
import inspect
import json
from pathlib import Path
from analyze_remote import collect


def measure(root):
    output = {}
    for path in sorted(root.glob("C256-*-result.json")):
        pair = json.loads(path.read_bytes())
        arm = root / (path.name.removesuffix("-result.json") + "-G")
        rows = [json.loads(line) for line in (arm / "requests-audited.jsonl").open()]
        if len(rows) != pair["G"]["requests"] or not all(r["ok"] for r in rows):
            raise ValueError("Requires a complete successful gateway window")
        first_terminal = min(r["end_ns"] for r in rows)
        opening = {r["request_id"]: r for r in rows if r["start_ns"] < first_terminal}
        if len(opening) != 256 or any(r["cache_status"] in ("HIT", "MERGED") for r in opening.values()):
            raise ValueError("Expected 256 distinct opening origins")
        dispatch = {}
        with (arm / "gateway.log").open() as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                rid = event.get("request_id")
                if event.get("msg") != "request" or rid not in opening:
                    continue
                stamp = event["handler_enter_unix_ns"] + event["upstream_attempt_dispatch_elapsed_ns"]
                if rid in dispatch or not opening[rid]["start_ns"] <= stamp <= opening[rid]["end_ns"]:
                    raise ValueError("Invalid or duplicate opening dispatch")
                dispatch[rid] = stamp
        if dispatch.keys() != opening.keys():
            raise ValueError("Incomplete opening dispatch accounting")
        ttft_budget = .60 * pair["D"]["ttft_p99_ms"]
        decode_target = .70 * pair["D"]["origin_tpot_mean_ms"]
        deadline = max(r["start_ns"] for r in opening.values()) + round(ttft_budget * 1e6)
        groups = {}
        first_wave_savings = {"dispatch_to_visible": [], "visible_decode": [], "both": []}
        for rid, row in opening.items():
            group = "dispatched_before_first_client_terminal" if dispatch[rid] < first_terminal else "later_dispatch"
            counts = groups.setdefault(group, dict(origins=0, terminal=0, before_dispatch=0,
                    awaiting_visible=0, after_visible_before_terminal=0, terminal_at_target_decode=0,
                    terminal_current_or_faster_target_decode=0))
            counts["origins"] += 1
            first = row["start_ns"] + round(row["ttft_ms"] * 1e6)
            decode = round(row["decode_ms"] * 1e6)
            tail = row["end_ns"] - first - decode
            if not dispatch[rid] <= first <= row["end_ns"] or tail < -2 or row["output_tokens"] <= 1:
                raise ValueError("Invalid visible/terminal clock or unverifiable token count")
            if row["end_ns"] <= deadline:
                counts["terminal"] += 1
            elif dispatch[rid] > deadline:
                counts["before_dispatch"] += 1
            elif first > deadline:
                counts["awaiting_visible"] += 1
            else:
                counts["after_visible_before_terminal"] += 1
            fixed_decode = round(decode_target * (row["output_tokens"] - 1) * 1e6)
            counts["terminal_at_target_decode"] += int(first + fixed_decode + tail <= deadline)
            counts["terminal_current_or_faster_target_decode"] += int(first + min(decode, fixed_decode) + tail <= deadline)
            if group == "dispatched_before_first_client_terminal":
                late = max(0, row["end_ns"] - deadline)
                upstream = first - dispatch[rid]
                for label, duration in (("dispatch_to_visible", upstream), ("visible_decode", decode),
                                        ("both", upstream + decode)):
                    if duration > 0 and late <= duration:
                        first_wave_savings[label].append(late / duration)
        allowed_late = len(rows) - 1 - ((len(rows) - 1) * 99 // 100)
        releases = max(0, 256 - allowed_late - 128)
        output[arm.name] = dict(successful=len(rows), ttft_budget_ms=ttft_budget,
                direct_based_tpot_target_ms=decode_target, openings=256,
                minimum_on_time_openings=256-allowed_late,
                minimum_releases_above_128_active_slots=releases,
                first_wave_only_uniform_duration_reduction={
                    k: {"reachable_at_zero_duration": len(v), "fraction_needed":
                        0.0 if releases == 0 else sorted(v)[releases - 1] if len(v) >= releases else None}
                    for k, v in first_wave_savings.items()},
                actual_first_tokens_by_own_deadline=sum(r["ttft_ms"] <= ttft_budget for r in opening.values()),
                other_origin_terminals_by_latest_deadline=sum(
                    r["request_id"] not in opening and r["cache_status"] not in ("HIT", "MERGED")
                    and r["end_ns"] <= deadline for r in rows),
                groups=groups)
    if not output:
        raise ValueError("No completed C256 pair")
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("remote_job")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    source = "import json,sys\nfrom pathlib import Path\n" + inspect.getsource(measure)
    windows = collect(args.remote_job, (source + "\nprint(json.dumps(measure(Path(sys.argv[1]))))").encode())
    report = {"windows": windows, "scope": "Client terminal is a proxy for release. The latest opening "
              "deadline is optimistic. At-target counts freeze observed dispatch, first content, output "
              "tokens and post-content tail. Earlier releases could change these clocks and admit further "
              "waves. The uniform reduction sensitivity asks what would release the required count from "
              "the initial dispatch cohort alone with all other clocks fixed, including tail. Dispatch-to-visible "
              "includes all upstream waiting and computation. These arithmetic counts cannot forecast changed "
              "scheduling or establish impossibility."}
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    for name, row in windows.items():
        print(name, row["groups"])
