"""Offline bounded O1/O2 gateway diagnosis. Main runs in a registered window only."""
import argparse
import collections
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import time

CASES = [
    dict(label="O1", root="pdy1", encoded=7504442, decoded=114805134,
         gzip_sha="5a48c0573a4a94ef52b23deba74ea470468f0bc0d746c5b7ece7035b552a04ed",
         raw_sha="464759bc57f9fc93e65b9ac608290c7987ac4e368d147af3797677bc3452311f",
         csv_sha="ac4812eb5ec439d392c69b8ff60f695455563329c7588fde4bf59bba2ca2ce04"),
    dict(label="O2", root="pdy2", encoded=7885443, decoded=120946961,
         gzip_sha="092bb362bdc6f9ad63ae1b6b418e6aad8d5ace51d1dedbac1f24ea32a0fc2be3",
         raw_sha="784b3ac3441481a67c8c11d1bc0860ef3030617c19d934c759926abfb84c676d",
         csv_sha="beac5ea16153b5055bb2e478d731559ea0709e6bab6958ad13320a91c7b36ef9")]
TRACE_SHA = "4691cc2ea0974828fb0d98fdf1e38de58bd8a2c146fb9cac160b3d0e1cae9ded"
CAPS = dict(encoded_total=15389885, decoded_total=235752095,
            auxiliary_input_total=32*1024*1024, auxiliary_file=12*1024*1024,
            output=16*1024*1024, line=256*1024, lines_per_case=200000,
            representative_pairs=40, maintenance_examples_per_case=12,
            formal_rows_per_case=14400, s1_rows_per_case=1800)
READS = []
USAGE = collections.Counter()
START = time.monotonic()


def check_time():
    if time.monotonic()-START > 120:
        raise ValueError("wall processing cap 120s exceeded")


def read_aux(path, sha):
    size = path.stat().st_size
    if size > CAPS["auxiliary_file"] or USAGE["auxiliary"]+size > CAPS["auxiliary_input_total"]:
        raise ValueError("auxiliary input cap exceeded")
    with path.open("rb") as f:
        raw = f.read(size+1)
    if len(raw) != size:
        raise ValueError("auxiliary file changed")
    got = hashlib.sha256(raw).hexdigest()
    READS.append(dict(path=str(path), bytes=size, sha256=got))
    USAGE["auxiliary"] += size
    if got != sha:
        raise ValueError("frozen input SHA mismatch: "+str(path))
    return raw


def distribution(values, expected):
    values = sorted(values)
    n = len(values)
    return dict(observed=n, expected=expected, missing=expected-n,
                min=values[0] if n else None, max=values[-1] if n else None,
                mean=sum(values)/n if n else None,
                p50=values[math.ceil(n*.5)-1] if n else None,
                p99=values[math.ceil(n*.99)-1] if n else None)


def scalar_fields(objects):
    keys = sorted({k for o in objects for k, v in o.items()
                   if isinstance(v, (str, bool, int, float)) or v is None})
    result = {}
    for key in keys:
        # IDs and timestamps remain in bounded raw representatives; do not create
        # thousands of categorical bins for identities. Every reason is retained.
        if key.endswith(("_id", "_sha256", "_unix_ns")) or key in ("collection", "tenant"):
            continue
        values = [o[key] for o in objects if key in o]
        nonnull = [v for v in values if v is not None]
        if nonnull and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in nonnull):
            finite = [v for v in nonnull if math.isfinite(v)]
            result[key] = distribution(finite, len(objects))
            result[key]["null"] = len(values)-len(nonnull)
        else:
            counter = collections.Counter(json.dumps(v, ensure_ascii=False, sort_keys=True) for v in values)
            exact = key in ("reason", "semantic_reason", "stage", "status", "verdict", "outcome", "error",
                            "terminal_class", "transport_error_class", "cache_status") or key.endswith("_reason")
            if exact or len(counter)<=32:
                result[key] = dict(observed=len(values), missing=len(objects)-len(values), counts=dict(sorted(counter.items())))
            else:
                examples = counter.most_common(8)
                result[key] = dict(observed=len(values), missing=len(objects)-len(values), distinct=len(counter),
                                   most_common_counts=dict(examples), other_count=sum(counter.values())-sum(v for _,v in examples))
    return result


def stats(items):
    stages = collections.defaultdict(list)
    paths = collections.Counter()
    top = []
    for item in items:
        event = item["event"]
        top.append(dict(cache_status=item["csv"]["cache_status"], terminal_class=item["csv"]["terminal_class"],
                        transport_error_class=item["csv"]["transport_error_class"],
                        semantic_reason=event.get("semantic_reason") if event else "<missing gateway>",
                        semantic_query_ms=event.get("semantic_query_ms") if event else None))
        diag = event.get("l3_diagnostic") if event else None
        seq = diag.get("stages", []) if isinstance(diag, dict) else []
        paths[" > ".join(str(s.get("stage", "<missing>")) for s in seq) or "<missing diagnostic>"] += 1
        for stage in seq:
            stages[str(stage.get("stage", "<missing>"))].append(stage)
            for key in ("profile_enqueue", "source_selected"):
                if isinstance(stage.get(key), dict):
                    stages[str(stage.get("stage"))+"."+key].append(stage[key])
    return dict(requests=len(items), fields=scalar_fields(top), stage_paths=dict(sorted(paths.items())),
                stages={name:dict(occurrences=len(values), fields=scalar_fields(values)) for name, values in sorted(stages.items())})


SCORE_FIELDS = ("top1_semantic", "top1_rerank", "top1_fused", "margin", "threshold", "margin_threshold", "accepted", "target_mismatch")


def compact_decision(item):
    event = item["event"] or {}
    stages = (event.get("l3_diagnostic") or {}).get("stages", [])
    scoring = next((s for s in stages if s.get("stage")=="scoring"), {})
    # One bounded decision record per S1 request, including failed and missing
    # diagnostics. No complete distribution object duplicated per singleton.
    return [item["trace"]["i"], item["trace"]["at_ms"], item["csv"]["cache_status"],
            item["csv"]["terminal_class"], item["csv"]["transport_error_class"], event.get("semantic_reason"),
            [[s.get("stage"), s.get("status"), s.get("reason"), s.get("verdict"), s.get("outcome")] for s in stages],
            [scoring.get(k) for k in SCORE_FIELDS]]


def load_case(base, spec):
    root = base/spec["root"]/"run"
    trace_rows = [json.loads(x) for x in read_aux(root/"formal/trace.jsonl", TRACE_SHA).splitlines()]
    trace = {int(x["i"]): x for x in trace_rows}
    rows = list(csv.DictReader(io.StringIO(read_aux(root/"formal/requests.csv", spec["csv_sha"]).decode("utf-8-sig"))))
    if len(rows) != 14400 or len(trace_rows) != 14400 or len(trace) != 14400:
        raise ValueError("formal denominator mismatch")
    by_id = {r["request_id"]: r for r in rows}
    if len(by_id) != 14400 or len({r["trace_index"] for r in rows}) != 14400:
        raise ValueError("duplicate CSV request_id/trace_index")
    wanted = {}
    for row in rows:
        t = trace[int(row["trace_index"])]
        if row["intent_id"] != t["intent_id"] or row["kind"] != t["kind"]:
            raise ValueError("trace/CSV intent or kind mismatch")
        if t["intent_id"] == "S1":
            if not 0 <= t["at_ms"] < 600000:
                raise ValueError("S1 outside formal time")
            wanted[row["request_id"]] = dict(csv=row, trace=t, event=None,
                template=hashlib.sha256(t["prompt"].encode()).hexdigest())
    if len(wanted) != 1800:
        raise ValueError("S1 denominator mismatch")
    path = root/"runtime/logs/gateway-business.log.gz"
    if path.stat().st_size != spec["encoded"]:
        raise ValueError("gzip encoded length mismatch")
    # Read compressed bytes once, bounded to the frozen exact size; decoded bytes
    # are streamed and never materialized as one full plaintext copy.
    with path.open("rb") as f:
        encoded = f.read(spec["encoded"]+1)
    if len(encoded) != spec["encoded"] or hashlib.sha256(encoded).hexdigest() != spec["gzip_sha"]:
        raise ValueError("gzip frozen identity mismatch")
    USAGE["encoded"] += len(encoded)
    if USAGE["encoded"] > CAPS["encoded_total"]:
        raise ValueError("encoded total cap")
    raw_hash, raw_bytes = hashlib.sha256(), 0
    seen = set()
    counts = collections.Counter()
    messages, maintenance = collections.Counter(), collections.Counter()
    maintenance_examples, errors = [], []
    with gzip.GzipFile(fileobj=io.BytesIO(encoded), mode="rb") as stream:
        while True:
            check_time()
            line = stream.readline(min(CAPS["line"], spec["decoded"]-raw_bytes)+1)
            if not line:
                break
            raw_bytes += len(line)
            USAGE["decoded"] += len(line)
            raw_hash.update(line)
            counts["lines"] += 1
            if len(line)>CAPS["line"] or raw_bytes>spec["decoded"] or USAGE["decoded"]>CAPS["decoded_total"] or counts["lines"]>CAPS["lines_per_case"]:
                raise ValueError("decoded/line/count cap exceeded")
            begin = line.find(b"{")
            if begin < 0:
                counts["non_json_lines"] += 1
                continue
            try:
                event = json.loads(line[begin:])
            except (ValueError, UnicodeError) as exc:
                counts["malformed_json_lines"] += 1
                if len(errors)<8:
                    errors.append(dict(line=counts["lines"], error=str(exc)))
                continue
            msg = str(event.get("msg", "<missing>"))
            messages[msg] += 1
            if msg != "request":
                if any(term in msg.lower() for term in ("expire", "stale", "refresh", "profile", "memo", "generation")):
                    maintenance[msg] += 1
                    if len(maintenance_examples)<CAPS["maintenance_examples_per_case"]:
                        maintenance_examples.append(dict(line=counts["lines"], event=event))
                continue
            counts["request_events"] += 1
            rid = event.get("request_id")
            if rid not in by_id:
                counts["nonformal_request_events"] += 1
                continue
            if rid in seen:
                raise ValueError("duplicate formal gateway request ID: "+str(rid))
            seen.add(rid)
            row = by_id[rid]
            if str(event.get("trace_index")) != row["trace_index"] or event.get("cache_status") != row["cache_status"]:
                raise ValueError("gateway/CSV trace or cache mismatch: "+str(rid))
            if rid in wanted:
                diag = event.get("l3_diagnostic")
                if isinstance(diag, dict) and diag.get("request_id") != rid:
                    raise ValueError("diagnostic request ID mismatch")
                wanted[rid]["event"] = event
    if raw_bytes != spec["decoded"] or raw_hash.hexdigest() != spec["raw_sha"]:
        raise ValueError("decoded frozen identity mismatch")
    READS.append(dict(path=str(path), encoded_bytes=len(encoded), encoded_sha256=spec["gzip_sha"],
                      decoded_bytes=raw_bytes, decoded_sha256=raw_hash.hexdigest(), crc_eof=True))
    counts["formal_joined"] = len(seen)
    missing_ids = sorted(set(by_id)-seen)
    if missing_ids:
        errors.append(dict(missing_formal_request_ids=missing_ids))
    items = sorted(wanted.values(), key=lambda x:x["trace"]["i"])
    missing_diagnostics = [x["csv"]["request_id"] for x in items
                           if not isinstance((x["event"] or {}).get("l3_diagnostic"),dict)]
    if missing_diagnostics:
        errors.append(dict(missing_S1_diagnostic_request_ids=missing_diagnostics))
    templates = {}
    groups = {"all":items, "before340s":[x for x in items if x["trace"]["at_ms"]<340000],
              "from340s":[x for x in items if x["trace"]["at_ms"]>=340000]}
    for start in range(0, 600000, 20000):
        groups[f"bucket/{start//1000:03d}-{start//1000+20:03d}s"] = [x for x in items if start <= x["trace"]["at_ms"] < start+20000]
    for key in sorted({x["template"] for x in items}):
        subset = [x for x in items if x["template"]==key]
        templates[key] = dict(prompt=subset[0]["trace"]["prompt"], count=len(subset),
                              decisions=[compact_decision(x) for x in subset])
    result = dict(label=spec["label"], counts=dict(counts), errors=errors, templates=templates,
                  decision_columns=["trace_index","at_ms","cache_status","terminal_class","transport_error_class","semantic_reason","stage_decisions","scoring"],
                  stage_decision_columns=["stage","status","reason","verdict","outcome"], scoring_columns=SCORE_FIELDS,
                  messages=dict(messages), maintenance_messages=dict(maintenance), maintenance_examples=maintenance_examples,
                  groups={k:stats(v) for k,v in groups.items()})
    return result, {x["trace"]["i"]:x for x in items}


def compare(left, right):
    if set(left) != set(right):
        raise ValueError("paired S1 index set mismatch")
    transitions, reps, signatures = collections.Counter(), [], set()
    representative_period_counts = collections.Counter()
    score_deltas = collections.defaultdict(list)
    score_expected = collections.Counter()
    paired_scoring = []
    for index in sorted(left):
        a, b = left[index], right[index]
        if a["trace"] != b["trace"]:
            raise ValueError("paired trace differs")
        period = "before340s" if a["trace"]["at_ms"]<340000 else "from340s"
        events = [x["event"] or {} for x in (a,b)]
        reasons = [e.get("semantic_reason", "<missing>") for e in events]
        transition = (period, a["csv"]["cache_status"], b["csv"]["cache_status"], *reasons)
        transitions[json.dumps(transition, ensure_ascii=False)] += 1
        stage_maps = []
        for event in events:
            diag = event.get("l3_diagnostic") or {}
            stage_maps.append({s.get("stage"):s for s in diag.get("stages",[])})
        for stage in ("stage1", "embedding", "qdrant", "rerank", "scoring", "entry"):
            for field in ("top1_semantic", "top1_rerank", "top1_fused", "margin", "elapsed_ms", "candidate_count", "remaining_budget_ms"):
                key = "/".join((period,stage,field))
                score_expected[key] += 1
                vals = [s.get(stage,{}).get(field) for s in stage_maps]
                if all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in vals):
                    score_deltas[key].append(vals[1]-vals[0])
        delta = []
        for field in SCORE_FIELDS[:6]:
            vals = [s.get("scoring",{}).get(field) for s in stage_maps]
            delta.append(vals[1]-vals[0] if all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in vals) else None)
        paired_scoring.append([index, a["template"], *delta])
        # Prefer first example of each actual transition/template/period. Keeping
        # both unchanged and changed outcomes avoids selecting successes only.
        signature = (transition, a["template"])
        if signature not in signatures and representative_period_counts[period]<CAPS["representative_pairs"]//2:
            signatures.add(signature)
            representative_period_counts[period] += 1
            reps.append(dict(trace_index=index, at_ms=a["trace"]["at_ms"], template=a["template"],
                             O1={"request_id":a["csv"]["request_id"], "terminal_class":a["csv"]["terminal_class"],
                                 "cache_status":a["csv"]["cache_status"], "semantic_reason":reasons[0], "diagnostic":events[0].get("l3_diagnostic")},
                             O2={"request_id":b["csv"]["request_id"], "terminal_class":b["csv"]["terminal_class"],
                                 "cache_status":b["csv"]["cache_status"], "semantic_reason":reasons[1], "diagnostic":events[1].get("l3_diagnostic")}))
    return dict(paired=1800, transition_key=["period","O1_cache","O2_cache","O1_reason","O2_reason"],
                transitions=dict(transitions), score_delta_O2_minus_O1={k:distribution(v,score_expected[k]) for k,v in score_deltas.items()},
                paired_scoring_columns=["trace_index","template_sha256",*SCORE_FIELDS[:6]], paired_scoring_delta_O2_minus_O1=paired_scoring,
                representatives=reps, representative_rule="first per transition/template/period, at most20 per period and40 total; raw diagnostics unmodified",
                score_delta_note="paired only when same stage/field is observed in both; absence is not zero; template-period stage tables retain missing and failure counts")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.base.is_absolute() or not args.base.is_dir() or not args.out.is_absolute() or not args.out.parent.is_dir():
        raise ValueError("existing absolute base and output parent required")
    # Reserve output before any evidence read; an existing output is never touched.
    with args.out.open("xb") as dest:
        result = dict(schema="pd31_B_v6_S1_gateway_diagnostic_v1", status="failed", errors=[],
                      revision=2, caps=CAPS, wall_cap_seconds=120, started_unix_ns=time.time_ns(),
                      script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      caveats=["diagnosis only, not formal/CI acceptance", "all formal/S1 terminal outcomes retained",
                               "before/from340s uses frozen trace schedule, not inferred service timestamp",
                               "profile_enqueue accepted does not establish persistence or visibility",
                               "TTL/time coincidence does not establish causation", "no native, Mock or service execution"])
        exitcode = 1
        try:
            results, indices = [], []
            result["cases"] = results
            for spec in CASES:
                r, i = load_case(args.base, spec)
                results.append(r)
                indices.append(i)
            result["comparison"] = compare(*indices)
            check_time()
            if any(r["errors"] for r in results):
                raise ValueError("incomplete/malformed gateway evidence; counts retained")
            result["status"] = "complete"
            exitcode = 0
        except Exception as exc:
            result["errors"].append(dict(type=type(exc).__name__, message=str(exc)))
        result.update(inputs=READS, usage=dict(USAGE), finished_unix_ns=time.time_ns(), elapsed_seconds=time.monotonic()-START)
        raw = json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
        if len(raw)>CAPS["output"]:
            result = dict(schema=result["schema"], status="failed", errors=["output cap exceeded; no partial success"],
                          attempted_output_bytes=len(raw), caps=CAPS, inputs=READS, usage=dict(USAGE))
            raw = json.dumps(result,ensure_ascii=False).encode("utf-8")
            exitcode = 1
        dest.write(raw+b"\n")
    print(json.dumps(dict(status=result["status"], output=str(args.out), bytes=len(raw)+1)))
    return exitcode


if __name__ == "__main__":
    sys.exit(main())
