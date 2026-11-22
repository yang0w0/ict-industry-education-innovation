"""Measure matched closed-loop comparisons and the first dual non-improvement point."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

import measure
import native
import open_campaign
from preflight_checks import preflight
from report_campaign import common_origin

ROOT = native.ROOT
PROBE_SECONDS = 120
CONFIRM_SECONDS = 600


def reduction(control, candidate):
    return 100 * (control - candidate) / control if control and candidate is not None else None


def error_rate(result):
    return result["http_sse_errors"] / max(1, result["counts"]["records"] + result.get("missing_fixed_requests", 0))


def compare(concurrency, stage, direct, gateway, root):
    row = {"concurrency": concurrency, "stage": stage, "source": str(root), "direct": direct, "gateway": gateway}
    flags = {}
    for name, arm in (("direct", direct), ("gateway", gateway)):
        flags[name + "_valid"] = open_campaign.valid(arm) and arm["success_rps"] > 0
    flags["gateway_error_rate"] = error_rate(gateway) < .005
    flags["gateway_no_healthy_ejections"] = gateway["healthy_ejections"] == 0
    flags["gateway_rerank_timeout"] = open_campaign.rerank_timeout_rate(gateway) < .01
    flags["gateway_cache_safety"] = not open_campaign.cache_violations(gateway)
    c = gateway["counts"]
    flags["gateway_bypass"] = c["bypass_compliant"] == c["bypass_total"]
    flags["gateway_replay_verified"] = c["cache_hits"] == c["cache_hits_replay_exact"] == c["cache_hits_fact_correct"]
    paired = common_origin(direct,gateway,root)
    td, tg = [arm["native_ttft_ms"]["p99"] for arm in (direct,gateway)]
    d, g = [arm["metrics"]["tpot"]["avg"] for arm in (direct,gateway)]
    row.update(flags=flags, direct_ttft_p99_ms=td, gateway_ttft_p99_ms=tg, ttft_p99_reduction_pct=reduction(td,tg),
               paired_origin_tpot=paired, direct_full_tpot_avg_ms=d,gateway_full_tpot_avg_ms=g,
               full_tpot_avg_reduction_pct=reduction(d,g))
    if not all(flags.values()):
        row["state"] = "gate_failed"
    elif paired is None or row["ttft_p99_reduction_pct"] is None:
        row["state"] = "insufficient_metrics"
    else:
        row["state"] = "compared"
        row["both_no_reduction"] = row["ttft_p99_reduction_pct"] <= 0 and paired["change_pct"] <= 0
    return row


def compact(folder):
    """Keep a verified raw archive and drop only the duplicate staging JSONL exports."""
    archive = folder / "raw-aiperf.tar.gz"
    declared = native.read(folder / "archive-sha256.json")[archive.name]
    if native.file_hash(archive) != declared:
        raise RuntimeError(f"Raw archive changed for {folder.name}")
    members = ("aiperf/profile_export_raw.jsonl", "aiperf/profile_export.jsonl")
    with tarfile.open(archive, "r:gz") as tf:
        paths = [(member, folder / member) for member in members if (folder / member).is_file()]
        for member, file in paths:
            with tf.extractfile(member) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest() != native.file_hash(file):
                    raise RuntimeError(f"Archived raw file changed: {member}")
    for _, file in paths:
        file.unlink()


def run(owned, stack):
    spec = native.read(ROOT / "closed-plan.json")
    summary = {"status": "running", "model": spec["model"], "pair_rows": [], "absolute_config_bound": 512,
               "criterion": "same-concurrency TTFT P99 and matched origin TPOT mean reductions both <= 0"}
    rows = summary["pair_rows"]

    def save():
        native.save(ROOT / "closed-sweep.json",summary)
        columns = ("concurrency","stage","state","direct_success_rps","gateway_success_rps",
                   "direct_ttft_p99_ms","gateway_ttft_p99_ms","ttft_p99_reduction_pct",
                   "paired_origin_requests","direct_paired_origin_tpot_avg","gateway_paired_origin_tpot_avg",
                   "paired_origin_tpot_reduction_pct","direct_full_tpot_avg_ms","gateway_full_tpot_avg_ms",
                   "full_tpot_avg_reduction_pct","direct_errors","gateway_errors","both_no_reduction")
        with (ROOT / "closed-sweep.csv").open("w",newline="",encoding="utf8") as handle:
            writer=csv.writer(handle)
            writer.writerow(columns)
            for row in rows:
                d,g=row.get("direct",{}),row.get("gateway",{})
                pair=row.get("paired_origin_tpot") or {}
                writer.writerow((row["concurrency"],row["stage"],row["state"],d.get("success_rps"),g.get("success_rps"),
                      row.get("direct_ttft_p99_ms"),row.get("gateway_ttft_p99_ms"),row.get("ttft_p99_reduction_pct"),
                      pair.get("n"),pair.get("direct_avg"),pair.get("gateway_avg"),pair.get("change_pct"),
                      row.get("direct_full_tpot_avg_ms"),row.get("gateway_full_tpot_avg_ms"),row.get("full_tpot_avg_reduction_pct"),
                      d.get("http_sse_errors"),g.get("http_sse_errors"),row.get("both_no_reduction")))

    def trial(c, stage, seconds):
        row={"concurrency":c,"stage":stage,"source":str(ROOT),"state":"running"}
        rows.append(row)
        save()
        for side,gateway in (("direct",False),("gateway",True)):
            name=f"{'1B' if gateway else '1A'}-C{c:03}-{stage}-{side}"
            folder=ROOT/name
            try:
                measure.arm(owned,stack,name,measure.ARCHIVED,seconds,gateway,concurrency=c)
                outcome=open_campaign.analyze_and_archive(folder)
                row[side]=outcome
                compact(folder)
            except (ValueError,KeyError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
                if folder.is_dir() and not (folder/"raw-aiperf.tar.gz").is_file():
                    measure.archive(folder)
                row.update(state="arm_failed", failure=f"{type(exc).__name__}: {exc}",failed_arm=name)
                save()
                return row
            if not open_campaign.valid(outcome) or outcome["success_rps"] <= 0:
                row.update(state="invalid_evidence",failed_arm=name)
                save()
                return row
            save()
        row.update(compare(c,stage,row["direct"],row["gateway"],ROOT))
        save()
        native.progress("closed_pair_finished",concurrency=c,stage=stage,state_result=row["state"],
                        ttft_reduction=row.get("ttft_p99_reduction_pct"),
                        tpot_reduction=(row.get("paired_origin_tpot") or {}).get("change_pct"))
        return row

    save()
    if spec.get("baseline_path"):
        prior=Path(spec["baseline_path"])
        receipt=native.read(prior/"preflight.json")
        if not (receipt["passed"] and len(receipt["checks"])==18 and all(receipt["checks"].values())):
            raise RuntimeError("The reusable DeepSeek C64 is missing a passing preflight")
        original=native.read(prior/"summary.json")
        result=original["runs"]
        first=compare(64,"existing_600s",result["closed_direct"],result["closed_gateway"],prior)
        rows.append(first)
        summary["preflight"]={"passed":18,"source":str(prior)}
        save()
    else:
        receipt=preflight(owned,stack)
        if not (receipt["passed"] and len(receipt["checks"])==18 and all(receipt["checks"].values())):
            raise RuntimeError("Closed-loop measurement requires 18/18 preflight")
        summary["preflight"]={"passed":18,"source":str(ROOT)}
        first=trial(64,"baseline_600s",CONFIRM_SECONDS)

    def stop(row):
        summary.update(status=row["state"],stopped_at_concurrency=row["concurrency"])
        save()
        return summary

    if first["state"]!="compared":
        return stop(first)
    high=64 if first["both_no_reduction"] else None
    low=None if high else 64
    if high is not None:
        for c in (32,16,8,4,2,1):
            row=trial(c,"lower_scout",PROBE_SECONDS)
            if row["state"]!="compared":
                return stop(row)
            if not row["both_no_reduction"]:
                low=c
                break
            high=c
    if high is None:
        for c in (128,192,256,384,512):
            row=trial(c,"scout",PROBE_SECONDS)
            if row["state"]!="compared":
                summary["last_valid_concurrency"]=low
                return stop(row)
            if row["both_no_reduction"]:
                high=c
                break
            low=c
    if high is None:
        summary.update(status="no_dual_cutoff_within_tested_range",last_valid_concurrency=low)
        save()
        return summary

    if low is not None:
        while high-low>1:
            c=(low+high)//2
            row=trial(c,"bisect",PROBE_SECONDS)
            if row["state"]!="compared":
                summary["last_valid_concurrency"]=low
                return stop(row)
            if row["both_no_reduction"]:
                high=c
            else:
                low=c
    confirmed=first if high==64 else trial(high,"confirm_600s",CONFIRM_SECONDS)
    if confirmed["state"]!="compared":
        summary["last_valid_concurrency"]=low
        return stop(confirmed)
    if confirmed["both_no_reduction"]:
        summary.update(status="dual_cutoff_confirmed",first_joint_no_gain_concurrency=high,
                       adjacent_lower_with_gain_concurrency=low)
    else:
        summary.update(status="dual_cutoff_not_reproduced",short_probe_boundary=high,last_valid_concurrency=high)
    save()
    return summary
