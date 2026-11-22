"""Measure matched closed-loop comparisons and the first dual non-improvement point."""
import csv
import hashlib
from pathlib import Path
import subprocess
import tarfile

import measure
import native
import open_campaign
from verify_arm import analyze
from report_campaign import common_origin

ROOT = native.ROOT
PROBE_SECONDS = 120
CONFIRM_SECONDS = 300


def reduction(control, candidate):
    return 100 * (control - candidate) / control if control and candidate is not None else None


def error_rate(result):
    return result["http_sse_errors"] / max(1, result["counts"]["records"] + result.get("missing_fixed_requests", 0))


def compare(concurrency, stage, direct, gateway, root):
    row = {"concurrency": concurrency, "stage": stage, "source": str(root), "direct": direct, "gateway": gateway}
    flags = {}
    for name, arm in (("direct", direct), ("gateway", gateway)):
        flags[name + "_valid"] = open_campaign.valid(arm) and arm["success_rps"] > 0
    flags["direct_error_rate"] = error_rate(direct) < .005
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
    if open_campaign.cache_violations(gateway):
        row["state"] = "cache_gate_failed"
    elif not all(flags.values()):
        row["state"] = "capacity_limited"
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
    baseline = native.read(ROOT / "preflight.json")
    if native.file_hash(ROOT / "preflight.json") != spec["historical_preflight_sha256"] or not baseline["passed"] or (
            len(baseline["checks"]) != 18 or not all(baseline["checks"].values())):
        raise RuntimeError("The frozen stage-0 receipt is missing or differs")
    summary = {"status":"running","model":spec["model"],"pair_rows":[],
               "criterion":"Both TTFT P99 and paired pure-origin TPOT mean reductions versus same-concurrency Direct <= 0",
               "stability":"Finite native evidence, both transport error rates <0.5%, no healthy ejection or cache violation, Rerank timeout <1%",
               "scout_seconds":PROBE_SECONDS,"confirmation_seconds":CONFIRM_SECONDS,"drain_seconds":120,
               "preflight":{"passed":18,"source":spec["historical_preflight"],"reused":True}}
    rows = summary["pair_rows"]

    def save():
        native.save(ROOT/"closed-sweep.json",summary)
        fields=("concurrency","stage","state","direct_rps","gateway_rps","direct_ttft_p99_ms","gateway_ttft_p99_ms",
                "ttft_reduction_pct","paired_origin_count","direct_origin_tpot_avg","gateway_origin_tpot_avg",
                "origin_tpot_reduction_pct","direct_full_tpot_avg","gateway_full_tpot_avg","direct_transport_errors",
                "gateway_transport_errors","direct_length_truncated","gateway_length_truncated","healthy_ejections",
                "l3_hits","l3_warmup_replays","l3_earlier_persisted_replays","both_no_reduction")
        with (ROOT/"closed-sweep.csv").open("w",newline="",encoding="utf8") as file:
            writer=csv.writer(file)
            writer.writerow(fields)
            for row in rows:
                d,g=row.get("direct",{}),row.get("gateway",{})
                dc,gc=d.get("counts",{}),g.get("counts",{})
                paired=row.get("paired_origin_tpot") or {}
                writer.writerow((row["concurrency"],row["stage"],row["state"],d.get("success_rps"),g.get("success_rps"),
                    (d.get("native_ttft_ms") or {}).get("p99"),(g.get("native_ttft_ms") or {}).get("p99"),
                    row.get("ttft_p99_reduction_pct"),paired.get("n"),paired.get("direct_avg"),paired.get("gateway_avg"),
                    paired.get("change_pct"),row.get("direct_full_tpot_avg_ms"),row.get("gateway_full_tpot_avg_ms"),
                    d.get("http_sse_errors"),g.get("http_sse_errors"),dc.get("length_truncated"),
                    gc.get("length_truncated"),g.get("healthy_ejections"),gc.get("l3_hits"),
                    gc.get("l3_replay_warmup_anchor"),gc.get("l3_replay_earlier_persisted"),row.get("both_no_reduction")))

    def trial(c, stage, seconds=PROBE_SECONDS):
        attempt=sum(row["concurrency"]==c and row["stage"]==stage for row in rows)+1
        row={"concurrency":c,"stage":stage,"seconds":seconds,"state":"running"}
        rows.append(row)
        save()
        for side,gateway in (("direct",False),("gateway",True)):
            name=f"{'1B' if gateway else '1A'}-C{c:03}-{stage}-{attempt:02}-{side}"
            folder=ROOT/name
            try:
                measure.arm(owned,stack,name,measure.ARCHIVED,seconds,gateway,concurrency=c)
                live=native.read(folder/"c64-live-evidence.json") if gateway else {}
                row[side]=analyze(folder)
                measure.archive(folder)
                compact(folder)
            except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError) as exc:
                path=folder/"c64-live-evidence.json"
                live=native.read(path) if path.is_file() else {}
                if folder.is_dir() and not (folder/"raw-aiperf.tar.gz").is_file():
                    measure.archive(folder)
                row.update(failed_arm=name,failure=f"{type(exc).__name__}: {exc}",live=live,
                           state="capacity_limited" if live.get("stop_reason") else "unverified")
                save()
                return row
            if live.get("stop_reason"):
                row["live"]=live
            save()
        row.update(compare(c,stage,row["direct"],row["gateway"],ROOT))
        if row["state"] == "capacity_limited":
            severe = row.get("live",{}).get("stop_reason") or any(
                error_rate(row[key]) >= .005 or row[key].get("healthy_ejections")
                for key in ("direct","gateway")
            )
            if not severe and not all(open_campaign.valid(row[key]) for key in ("direct","gateway")):
                row["state"]="unverified"
        save()
        native.progress("closed_pair_finished",concurrency=c,stage=stage,state_result=row["state"],
                        ttft_reduction=row.get("ttft_p99_reduction_pct"),
                        tpot_reduction=(row.get("paired_origin_tpot") or {}).get("change_pct"),
                        direct_errors=row["direct"]["http_sse_errors"],gateway_errors=row["gateway"]["http_sse_errors"])
        return row

    def accepted(row):
        return row["state"]=="compared" and not row.get("both_no_reduction",False)

    def boundary(row):
        return row["state"]=="capacity_limited" or row["state"]=="compared" and row.get("both_no_reduction",False)

    def finish(status,low=None,high=None):
        summary["status"]=status
        summary["highest_verified_gainful_concurrency"]=low["concurrency"] if low else None
        summary["upper_observed_concurrency"]=high["concurrency"] if high else None
        summary["upper_observed_reason"]=("both_no_reduction" if high.get("both_no_reduction") else high["state"]) if high else None
        save()
        return summary

    low=high=None
    if spec.get("known_baseline_remote"):
        reference=native.read(Path(spec["known_baseline_remote"])/"closed-sweep.json")
        d,e=reference["pair_rows"]
        assert d["concurrency"]==64 and accepted(d) and e["concurrency"]==128 and e["gateway"]["healthy_ejections"]>0
        low=d | {"stage":"historical_600s","reference":spec["known_baseline_local"]}
        high=e | {"stage":"historical_120s","state":"capacity_limited","reference":spec["known_baseline_local"]}
        rows.extend((low,high))
        save()
    else:
        base=trial(64,"scout")
        if accepted(base):
            low=base
            for c in (96,128,160,192,256,384,512):
                row=trial(c,"scout")
                if accepted(row):
                    low=row
                elif boundary(row):
                    high=row
                    break
                else:
                    return finish(row["state"],low,row)
        elif boundary(base):
            high=base
            for c in (32,16,8,4,2,1):
                row=trial(c,"scout")
                if accepted(row):
                    low=row
                    break
                if not boundary(row):
                    return finish(row["state"],low,row)
                high=row
        else:
            return finish(base["state"],None,base)
    if not high:
        return finish("limit_not_observed_through_configured_ceiling",low)
    if not low:
        return finish("no_gainful_stable_point_measured",None,high)

    while high["concurrency"]-low["concurrency"]>1:
        midpoint=(low["concurrency"]+high["concurrency"])//2
        row=trial(midpoint,"bisect")
        if accepted(row):
            low=row
        elif boundary(row):
            high=row
        else:
            return finish(row["state"],low,row)

    test=high if high.get("both_no_reduction") else low
    confirmed=trial(test["concurrency"],"confirm",CONFIRM_SECONDS)
    if high.get("both_no_reduction"):
        if confirmed["state"]=="compared" and confirmed.get("both_no_reduction"):
            return finish("dual_cutoff_confirmed",low,confirmed)
        return finish("dual_cutoff_not_reproduced",low,high)
    if accepted(confirmed):
        return finish("stability_boundary_confirmed",confirmed,high)
    return finish("largest_short_pass_not_reproduced",low,high)
