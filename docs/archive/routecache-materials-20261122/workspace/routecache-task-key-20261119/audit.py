"""Check the sealed planning parser against D52 inputs and reweight its archived origin cohort."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "routecache-d52-latency-loop-20261118"
SOURCE = HERE.parent / "routecache-joint4030-local-20261118/inputs"
POLICY = "14cba39b172e1138ffe4f49d96a9afcc91fa55a2cf9709c3de376d43540c889e"
PLAN = "f31291d9054d11616ed547fdb804385b4e19c13035299bfbce9edcbff559680d"
HASHES = {
    "seed.jsonl": "38913d4b710b9eb94e796955801483846268ec959a785fc016243f4fb7b0a782",
    "seed.labels.jsonl": "1e7f417a18d44d4d3daaf9c0c115c1785f2202b7de2adb985e02d61a3ff1480e",
    "main.jsonl": "991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9",
    "main.labels.jsonl": "4f9c2b8dcdc0f024f56b688366060c3c1df573389bf6c73db872dba0ce362c16",
}

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

trace = module("closed_trace", HERE.parent / "routecache-4030-audit-20261119/replay.py")
mock = module("closed_seed_fixture", ARCHIVE / "results/c64-planning-point-r3-mock/mock_ab.py")

def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",",":"), sort_keys=True).encode("utf-8")

def digest(value):
    return hashlib.sha256(packed(value)).hexdigest()

def load(name, count):
    for suffix in (".jsonl", ".labels.jsonl"):
        path = SOURCE / (name+suffix)
        assert trace.sha256(path) == HASHES[path.name], path.name
    with (SOURCE/(name+".jsonl")).open(encoding="utf-8") as raw, (SOURCE/(name+".labels.jsonl")).open(encoding="utf-8") as gold:
        rows = [(json.loads(body), json.loads(label)) for body,label in zip(raw,gold,strict=True)]
    assert len(rows) == count
    for i, (request,label) in enumerate(rows):
        assert label["index"] == i and digest(request) == label["payload_sha256"]
    assert len({label["payload_sha256"] for _,label in rows}) == count
    return rows

def bind_key(parsed, request):
    if not parsed["recognized"]:
        return None
    # Bind the closed task, complete request options and the prover's context.
    messages = request["messages"]
    bound = request | {"messages": [messages[0], messages[1] | {"content": parsed["task"]}]}
    return digest(["planning-task", PLAN, parsed["context"], bound])

def sse(request, index, text, stop="stop"):
    head = dict(id=f"chatcmpl-fixture-{index}", model=request["model"], object="chat.completion.chunk", created=1)
    content = head | {"choices": [{"index":0,"delta":{"role":"assistant","content":text},"finish_reason":None}]}
    terminal = head | {"choices": [{"index":0,"delta":{},"finish_reason":stop}]}
    return "".join("data: "+json.dumps(row,ensure_ascii=False)+"\n\n" for row in (content,terminal))+"data: [DONE]\n\n"

def verified(parsed):
    return parsed.get("answers",{}).get("origin_metadata",{}).get("valid") is True

def evaluate(seeds, main, binary):
    child = subprocess.Popen([str(binary), "-test.run", "^TestPlanningL3ArchiveReplay$"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, env=os.environ | {"ROUTECACHE_ARCHIVE_REPLAY":"1"},
                             creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        def ask(index, request, expected, raw_sse=""):
            child.stdin.write(packed(dict(index=index, request=request, expected=expected, policy=POLICY, raw_sse=raw_sse))+b"\n")
            child.stdin.flush()
            reply = child.stdout.readline()
            if not reply.startswith(b"{"):
                raise RuntimeError(f"planning replay bridge exited at input {index}")
            parsed = json.loads(reply)
            assert parsed["index"] == index
            return parsed

        key_labels, source_table, coverage = {}, {}, Counter()
        def bind(index, request, label, envelope=""):
            parsed = ask(index, request, label["answer"], envelope)
            key = bind_key(parsed, request)
            kind = label["kind"]
            coverage[f"{kind}_recognized"] += key is not None
            if key:
                assert parsed["oracle_match"], (kind, index)
                previous = key_labels.setdefault(key, label["intent_id"])
                assert previous == label["intent_id"], (kind, index, "canonical key collision")
            return key, parsed

        for i,(request,label) in enumerate(seeds):
            proof, answer = mock.solve(request["messages"][-1]["content"])
            assert answer == label["answer"]
            body = json.dumps({"reason":proof, "result":answer}, separators=(",",":"))
            envelope = sse(request, i, body)
            key, parsed = bind(-i-1, request, label, envelope)
            if key and verified(parsed):
                coverage["verified_fixture_seeds"] += 1
                assert key not in source_table
                source_table[key] = (envelope, parsed["prompt"])

        matched = {}
        for i,(request,label) in enumerate(main):
            key, parsed = bind(i, request, label)
            if key not in source_table:
                continue
            envelope, prompt = source_table[key]
            assert label["kind"] == "semantic", (i,"NEW matched a seed")
            assert parsed["prompt"] != prompt
            reuse = ask(i,request,label["answer"],envelope)
            assert verified(reuse) and bind_key(reuse,request) == key, (i,"source failed verification on query")
            matched[i] = (key, parsed["prompt"])
        coverage["seed_key_matches_verified_with_fixture_answer"] = len(matched)
        coverage["canonical_keys_total"] = len(key_labels)
        coverage["cross_intent_key_collisions"] = 0
        coverage["new_seed_key_matches"] = 0

        request, label = seeds[0]
        key = bind_key(ask(-100, request,label["answer"]), request)
        assert key in source_table
        checks = {}
        for i,(field,value) in enumerate((
                ("max_tokens", request["max_tokens"]-1),("temperature", 0.5),("top_p", 0.6),
                ("stream_options", {"include_usage":False}),("model", "different-model"),
                ("stop", ["break"]),("response_format", {"type":"json_object"}))):
            changed = request | {field:value}
            observed = bind_key(ask(-110-i,changed,label["answer"]),changed)
            checks[field] = observed != key
        for i,(name,transform) in enumerate((
                ("system", lambda m: m[0].update(content=m[0]["content"]+" Follow a different policy.")),
                ("unknown_constraint", lambda m: m[1].update(content=m[1]["content"]+" 要求按千位舍入。")),
                ("tool_context", lambda m: m.insert(1,{"role":"tool","content":"additional context"})))):
            changed = deepcopy(request)
            transform(changed["messages"])
            checks[name] = bind_key(ask(-120-i,changed,label["answer"]),changed) != key
        reason, answer = mock.solve(request["messages"][-1]["content"])
        for i,(name,text,stop) in enumerate((
                ("wrong_result",dict(reason=reason,result=answer+1),"stop"),
                ("wrong_reason",dict(reason="1*1=1,1*1=1",result=answer),"stop"),
                ("truncated",dict(reason=reason,result=answer),"length"),
                ("extra_output",dict(reason=reason,result=answer,unit="MB"),"stop"))):
            checks[name] = not verified(ask(-130-i, request,label["answer"],sse(request,0,json.dumps(text),stop)))
        assert all(checks.values()), checks
        child.stdin.close()
        assert child.stdout.read().strip() == b"PASS" and child.wait() == 0
        return dict(coverage), matched, checks
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()

def measure(matched, main_rows):
    folder = ARCHIVE/"results"/trace.LONG
    bound = dict((n,h) for h,n in (line.split(maxsplit=1) for line in (folder/"SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines()))
    for name in ("D-native-command.safe.json","G-native-command.safe.json","summary.json"):
        assert trace.sha256(folder/name) == bound[name]
    assert all(json.loads((folder/f"{arm}-native-command.safe.json").read_bytes())["input_sha256"] == HASHES["main.jsonl"] for arm in "DG")
    d, _, _, _ = trace.load_trace(folder, "D", bound, 20000)
    g, _, _, _ = trace.load_trace(folder, "G", bound, 20000)
    by_g = {r["session_number"]:r for r in g}
    assert len(by_g)==20000 and len(d)==16640 and all(r["input_kind"]==by_g[r["session_number"]]["input_kind"] for r in d)
    for r in g:
        assert r["monotonic_ns"]["issue"] > 0
        assert r["input_kind"] == main_rows[r["session_number"]][1]["kind"]
    def source_available(r):
        q = r["quality"]
        return (r["group"]=="origin" and r["session_number"] in matched and q["oracle_ok"] is True
                and q["done"] is True and q["truncated"] is False and r["http_status"]==200
                and type(r["monotonic_ns"].get("client_sse_done")) is int
                and r["monotonic_ns"]["client_sse_done"] > r["monotonic_ns"]["issue"])
    witnesses = sorted((r["monotonic_ns"]["client_sse_done"], *matched[r["session_number"]]) for r in g if source_available(r))
    by_key = defaultdict(set)
    dual = set()
    i = 0
    for r in sorted(g,key=lambda r:r["monotonic_ns"]["issue"]):
        session = r["session_number"]
        while i<len(witnesses) and witnesses[i][0]<r["monotonic_ns"]["issue"]:
            at,key,prompt = witnesses[i]
            by_key[key].add(prompt)
            i+=1
        if session in matched:
            key,prompt = matched[session]
            if any(previous!=prompt for previous in by_key[key]):
                dual.add(session)

    def origin(rows):
        ttft = sorted(trace.stage(r,"ttft") for r in rows)
        tpot = trace.tpot_summary(rows)["client"]
        return {"n":len(rows),"ttft_p98_ms":trace.quantile(ttft,.98), "ttft_p99_ms":trace.quantile(ttft,.99),
                "tpot_n":tpot["n"],"tpot_mean_ms":tpot["mean"],"tpot_p99_ms":tpot["p99"]}

    def cohort(keys):
        origins = [r for r in g if r["group"]=="origin" and r["session_number"] not in keys]
        common_pairs = [(a,by_g[a["session_number"]]) for a in d if a["group"]=="origin"
                        and by_g[a["session_number"]]["group"]=="origin" and a["session_number"] not in keys]
        adjusted = sorted(0 if r["session_number"] in keys else trace.stage(r,"ttft") for r in g)
        raw_origin = sum(r["group"]=="origin" for r in g)
        return dict(proposed_keys=len(keys), additionally_avoided_origin=raw_origin-len(origins),
                    first_pass_fast_or_existing_hits=20000-len(origins), gateway_remaining_origin=origin(origins),
                    matched_direct=origin([a for a,b in common_pairs]),matched_gateway=origin([b for a,b in common_pairs]),
                    first_pass_ttft_p99_if_keys_cost_zero_ms=trace.quantile(adjusted,.99))
    perf = {
        "observed": cohort(set()),
        "verified_fixture_seed_key": cohort(set(matched)),
        "earlier_completed_origin_proxy": cohort(dual),
        "ideal_all_semantic": cohort({r["session_number"] for r in g if r["input_kind"]=="semantic"}),
    }
    paired = [(a,by_g[a["session_number"]]) for a in d if a["group"]==by_g[a["session_number"]]["group"]=="origin"]
    quality = {"same_input_origin_pairs":len(paired),
               "D_wrong":sum(a["quality"]["oracle_ok"] is False for a,b in paired),
               "G_wrong":sum(b["quality"]["oracle_ok"] is False for a,b in paired)}
    report = {"archive_sha256": {n:bound[n] for n in ("D-requests.safe.jsonl.gz","G-requests.safe.jsonl.gz","summary.json")},
              "common_direct_p99_ms":trace.quantile(sorted(trace.stage(a,"ttft") for a in d),.99),
              "origin_completion_witness_candidates":len(witnesses),
              "observed_shared_origin_quality":quality,
              "selection_without_rescheduling":perf}
    return report

def project_coverage(repo):
    output = HERE/"current-projection.json"
    overlay = HERE/"current-overlay.json"
    overlay.write_text(json.dumps({"Replace":{
        str(repo/"internal/cache/canonical_local_projection_test.go"):str(HERE/"current-task-projection.go"),
    }}),encoding="utf-8")
    subprocess.run(["go","test","-overlay",str(overlay),"./internal/cache",
                    "-run","^TestLocalCanonicalTaskProjectionCoverage$","-count=1","-timeout=180s"],
                   cwd=repo,env=os.environ | {"RC_TASK_INPUTS":str(SOURCE),"RC_TASK_PROJECTION":str(output)},check=True)
    return {
        "commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True).strip(),
        "coverage":json.loads(output.read_bytes()),
    }

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo",type=Path,required=True)
    args = cli.parse_args()
    binary = HERE/"planning-proof.exe"
    if not binary.is_file():
        subprocess.run(["python","-B",str(ARCHIVE/"analysis/planning_l3_replay.py"),"build",
                        "--native","--binary",str(binary)],check=True)
    seeds, main_rows = load("seed",64), load("main",20000)
    coverage, matched, checks = evaluate(seeds,main_rows,binary)
    print(json.dumps(coverage | {"guard_mutations_passed":sum(checks.values())}),flush=True)
    perf = measure(matched, main_rows)
    current = project_coverage(args.repo.resolve(strict=True))
    result_intents = defaultdict(set)
    for request, label in main_rows:
        result_intents[label["answer"]].add(label["intent_id"])
    receipt = dict(input_sha256=HASHES, candidate_sha256=PLAN, bridge_sha256=trace.sha256(binary), coverage=coverage,
                   mutation_checks=checks, archive=perf, current_project=current,
                   integer_results_shared_by_distinct_intents=sum(len(v)>1 for v in result_intents.values()),
                   fixture_scope="One modeled, independently checked SSE origin answer per verified seed. The replay checks the full retained answer again against each target.",
                   origin_proxy_scope="Earlier archived correct origin SSE completion as earliest possible publication. Full stored answer, identity, writes and live fences are not present in the long archive.",
                   residual_scope="Observed first-pass request timings with selected keys removed from the origin cohort. Original scheduling, queueing and first-pass per-request timings retained.")
    (HERE/"replay-receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(perf["selection_without_rescheduling"], ensure_ascii=True),flush=True)

if __name__=="__main__":
    main()
