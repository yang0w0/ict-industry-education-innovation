"""Frozen-build preflight, with request-level cache and SSE evidence."""
import concurrent.futures
import json
import subprocess
from pathlib import Path
import sys
import threading
import time
import urllib.error

from answer_audit import committed_anchors, compare

import native
import workload as w

ROOT = native.ROOT
PRIOR = Path(sys.argv[1]).resolve()


def observe(port, body, expected, hot=False, structured=False):
    start = time.monotonic_ns()
    try:
        headers, raw = native.http(port, "v1/chat/completions", body, timeout=50)
    except urllib.error.HTTPError as exc:
        return {"status": exc.code, "complete": False, "correct": False,
                "http_error": exc.read(4096).decode(errors="replace")}
    frames, reasoning, ends, usage = [], [], [], {}
    done, refused, error = False, False, False
    for line in raw.decode("utf-8").splitlines():
        if line.startswith("data:"):
            text = line[5:].strip()
            if text == "[DONE]":
                done = True
                continue
            response = json.loads(text)
            error |= bool(response.get("error"))
            if response.get("usage"):
                usage = response["usage"]
            for choice in response.get("choices", []):
                delta = choice.get("delta", {})
                frames.append(delta.get("content") or "")
                refused |= bool(delta.get("refusal") or choice.get("refusal"))
                reasoning.append(delta.get("reasoning") or delta.get("reasoning_content") or "")
                if choice.get("finish_reason"):
                    ends.append(choice["finish_reason"])
    answer = "".join(frames)
    thought_output = any(reasoning) or "<think>" in answer.lower() or "</think>" in answer.lower()
    complete = bool(answer) and ends == ["stop"] and done and bool(usage.get("completion_tokens")) and not error
    facts, strict, punctuation = compare(answer, expected, hot=hot, structured=structured)
    eligible = complete and not thought_output and not refused
    return {"status": 200, "complete": complete, "correct": eligible and facts,
            "fact_correct": eligible and facts, "strict_correct": eligible and strict,
            "punctuation_difference": punctuation if eligible else None,
            "done": done, "finish_reasons": ends, "usage": usage, "answer": answer,
            "thought_output": thought_output, "refused": refused,
            "expected": expected, "headers": dict(headers), "cache_layer": headers.get("X-Cache-Layer"),
            "cache_status": headers.get("X-Cache-Status"), "request_id": headers.get("X-Request-Id"),
            "elapsed_ms": (time.monotonic_ns() - start) / 1e6, "payload_sha256": w.digest(body)}


def access(path):
    if not path.is_file():
        return {}
    records = {}
    for line in path.open(encoding="utf8", errors="replace"):
        if line.startswith("{"):
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if record.get("request_id"):
                records[record["request_id"]] = record
    return records


def annotate(proof, path):
    deadline = time.monotonic() + 3
    while True:
        records = access(path)
        absent = 0
        for row in proof:
            request_id = row.get("request_id")
            if request_id:
                if request_id in records:
                    event = records[request_id]
                    row["semantic_reason"] = event.get("semantic_reason")
                    row["semantic_observation"] = event.get("semantic_observation")
                    row["cache_outcome"] = event.get("cache_outcome")
                    row["backend_id"] = event.get("backend_id")
                else:
                    absent += 1
        if not absent or time.monotonic() >= deadline:
            return
        time.sleep(.05)


def reset_prefix(origins):
    receipts = []
    for port in origins:
        headers, raw = native.http(port, "reset_prefix_cache", {}, timeout=15)
        receipts.append({"port": port, "status": 200, "response": raw.decode(errors="replace")})
    return receipts


def reset_redis(port):
    import subprocess
    executable = native.REDIS / "bin/redis-cli"
    reply = subprocess.check_output([executable, "-p", str(port), "--raw", "FLUSHALL", "SYNC"],
                                    text=True, timeout=15).strip()
    if reply != "OK":
        raise RuntimeError("Dedicated benchmark Redis cache reset failed")
    size = subprocess.check_output([executable, "-p", str(port), "--raw", "DBSIZE"],
                                   text=True, timeout=10).strip()
    if size != "0":
        raise RuntimeError(f"Expected empty benchmark Redis, found {size} keys")
    return int(size)


def launch(owned, folder, stack, epoch):
    return native.serve_gateway(owned, folder, stack["gateway"], stack["origins"], stack["redis"],
                                stack["embedding"], stack["reranker"], epoch, stack["alias"], stack["kv_capacity"])


def wait_stores(port, size, timeout=12):
    stats = native.wait_cache(port, size, timeout)
    if stats["semantic_l3"]["stores"] < size:
        raise RuntimeError(f"Only {stats['semantic_l3']['stores']} of {size} expected anchor writes")
    return stats


def commit_anchor(port, redis_port, count, key, body, observed):
    state = wait_stores(port, count)
    stored = committed_anchors(redis_port, {key: (body, observed["answer"])})[key]
    return stored | {"reported_l3_stores": state["semantic_l3"]["stores"]}


def cache_replay_matches(row, stored):
    exact = row.get("answer") == stored["text"]
    row["replay_matches_stored"] = exact
    row["stored_text_sha256"] = stored["text_sha256"]
    return row["correct"] and exact


def cosine(port, left, right):
    raw = native.http(port, "v1/embeddings", {"input": [left, right]}, timeout=10)[1]
    a, b = (v["embedding"] for v in json.loads(raw)["data"])
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = (sum(x*x for x in a) * sum(y*y for y in b)) ** .5
    return dot / norm


def historical_examples():
    ids = ("run-000002", "run-000020", "run-000035", "run-000110", "run-000211")
    warm = {row["session_id"]: row["payload"] for row in w.jsonl(PRIOR / "warmup.jsonl")}
    trace, labels = {}, {}
    for row in w.jsonl(PRIOR / "labels.jsonl"):
        key = row["session_id"]
        if key in warm or key in ids:
            labels[key] = row
        if all(k in labels for k in ids):
            break
    for row in w.jsonl(PRIOR / "requests.jsonl"):
        if row["session_id"] in ids:
            trace[row["session_id"]] = row["payload"]
        if len(trace) == len(ids):
            break
    return warm, trace, labels


def preflight(owned, stack):
    folder = ROOT / "preflight"
    folder.mkdir()
    port, origin = stack["gateway"], stack["origins"]
    redis_port = stack["redis"]
    report = {"passed": False, "replicas": stack["models"],
              "kv_capacity": stack["backends_kv_capacity_tokens"],
              "build": native.read(ROOT / "deployment.json")["build"], "checks": {}}
    ok = report["checks"]
    def check(name, passed):
        ok[name] = bool(passed)
        if not passed:
            raise RuntimeError(f"Mandatory preflight check failed: {name}")

    gh = None
    try:
        native.progress("preflight_start")
        report["prefix_reset"] = reset_prefix(origin)
        check("four_prefix_resets", len(report["prefix_reset"]) == 4)
        warm, example, labels = historical_examples()
        key = "seed-01"
        source = warm[key]
        expected = labels[key]["expected_answer"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            report["four_origin_smoke"] = list(pool.map(lambda p: observe(p, source, expected), origin))
        check("four_real_models", len(report["four_origin_smoke"]) == 4 and
              all(r["correct"] and not r["thought_output"] for r in report["four_origin_smoke"]))
        report["embedding_dimension"] = len(json.loads(native.http(stack["embedding"], "v1/embeddings",
            {"input": ["验证向量维度"]}, timeout=10)[1])["data"][0]["embedding"])
        check("onnx_dimension", report["embedding_dimension"] == 512)

        report["redis_empty_before_start"] = reset_redis(stack["redis"])
        epoch = time.time_ns() // 1000
        first = folder / "l1"
        first.mkdir()
        gh = launch(owned, first, stack, epoch)
        a = observe(port, source, expected)
        report["l1"] = [a]
        if not a["correct"] or a["cache_layer"] is not None:
            check("l1",False)
        root_anchor = commit_anchor(port, redis_port, 1, key, source, a)
        report["l1_l2_anchor_writeback"] = root_anchor
        b = observe(port, source, expected)
        annotate([a, b], first / "gateway.log")
        report["l1"] = [a, b]
        check("l1", cache_replay_matches(b, root_anchor) and b["cache_layer"] == "L1")
        owned.stop(gh)
        next_folder = folder / "l2-and-semantic"
        next_folder.mkdir()
        gh = launch(owned, next_folder, stack, epoch)
        l2 = observe(port, source, expected)
        report["l2"] = l2
        check("l2_redis", cache_replay_matches(l2, root_anchor) and l2["cache_layer"] == "L2")

        barrier = threading.Barrier(10)
        merged_body, merged_answer, _, _ = w.regular(10005, "new", tier="long")
        def simultaneous(_):
            barrier.wait(timeout=5)
            return observe(port, merged_body, merged_answer)
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            merged = list(pool.map(simultaneous, range(10)))
        annotate(merged, next_folder / "gateway.log")
        report["singleflight"] = merged
        producers = [r for r in merged if r["cache_status"] == "MISS"]
        waiters = sum(r["cache_status"] == "MERGED" or r["cache_outcome"] == "MERGE_WAITER" for r in merged)
        check("singleflight", len(producers) == 1 and waiters >= 1
              and all(r["correct"] and r["answer"] == producers[0]["answer"] for r in merged))

        planted = {key: root_anchor}
        report["semantic_anchor_writeback"] = planted
        path_checks = []
        for probe_id, body in example.items():
            label = labels[probe_id]
            anchor_id = label["anchor_id"]
            if anchor_id not in planted:
                before = json.loads(native.http(port, "debug/cache")[1])["semantic_l3"]["stores"]
                observed = observe(port, warm[anchor_id], labels[anchor_id]["expected_answer"])
                if not observed["correct"]:
                    report["failed_semantic_seed"] = {"anchor":anchor_id,"observed":observed}
                    raise RuntimeError(f"Historical scoped smoke anchor failed: {anchor_id}")
                planted[anchor_id] = commit_anchor(port, redis_port, before + 1, anchor_id, warm[anchor_id], observed)
            result = observe(port, body, label["expected_answer"])
            if result["cache_layer"]:
                cache_replay_matches(result, planted[anchor_id])
            result["case"] = probe_id
            result["anchor"] = anchor_id
            result["embedding_cosine"] = cosine(stack["embedding"], warm[anchor_id]["messages"][-1]["content"],
                                               body["messages"][-1]["content"])
            path_checks.append(result)
        annotate(path_checks, next_folder / "gateway.log")
        report["semantic_paths"] = path_checks
        all_replays = all(not row["cache_layer"] or row["correct"] and row["replay_matches_stored"] for row in path_checks)
        for name in ("fast_accept", "rerank"):
            matches = []
            for result in path_checks:
                r = (result.get("semantic_observation") or {}).get("rerank") or {}
                value = result["embedding_cosine"]
                matching = (r.get("mode") == "fast_accept_cosine" and value >= .95) if name == "fast_accept" else (
                    r.get("status") == "completed" and r.get("rpc_done") is True and .85 <= value < .95)
                if result["correct"] and result["cache_layer"] == "L3" and matching:
                    matches.append(result["case"])
            report[f"{name}_matching_probes"] = matches
            check(name, bool(matches) and all_replays)

        report["hard_negatives"] = hard_results = {}
        for kind in w.HARD:
            anchor = next(entry for entry in w.anchor_set() if entry["axis"] == kind)
            body, expected = w.hard(anchor, anchor["batch"])
            before = json.loads(native.http(port, "debug/cache")[1])["semantic_l3"]["stores"]
            seed = observe(port, anchor["payload"], anchor["answer"])
            same_scope = body["messages"][0] == anchor["payload"]["messages"][0] and body["max_tokens"] == anchor["payload"]["max_tokens"]
            case = {"anchor": seed, "test": None, "same_scope": same_scope, "vector_searched": False}
            hard_results[kind] = case
            if not (same_scope and seed["correct"] and seed["cache_layer"] is None):
                check(kind, False)
            try:
                case["anchor_writeback"] = commit_anchor(port, redis_port, before + 1, anchor["id"], anchor["payload"], seed)
            except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
                case["anchor_writeback_error"] = f"{type(exc).__name__}: {exc}"
                ok[kind] = False
                raise
            trial = observe(port, body, expected)
            annotate([seed, trial], next_folder / "gateway.log")
            similar = cosine(stack["embedding"], anchor["payload"]["messages"][-1]["content"], body["messages"][-1]["content"])
            vector = (trial.get("semantic_observation") or {}).get("vector") or {}
            case.update(test=trial, cosine=similar, vector_searched=vector.get("status") == "completed")
            check(kind, trial["correct"] and not trial["cache_layer"] and trial.get("cache_outcome") == "MISS"
                  and bool(trial.get("backend_id")) and case["vector_searched"]
                  and (kind != "hard_attribute" or trial.get("semantic_reason") == "target_mismatch"))

        body, truth, _, _ = w.regular(271821, "structured", True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            tools = list(pool.map(lambda p: observe(p, body, truth), origin))
        report["tool_parser_on_four_origins"] = tools
        tool_supported = all(r["status"] == 200 and r["correct"] for r in tools)
        fallback = all(r["status"] in (400, 422) and
                       ("tool" in r.get("http_error", "").lower()) and
                       ("parser" in r.get("http_error", "").lower() or "auto-tool" in r.get("http_error", "").lower())
                       for r in tools)
        report["tool_supported"] = tool_supported
        report["structured_mode"] = "JSON fallback"
        check("tool_capability_consistent", tool_supported or fallback)
        report["bypass"] = bypass = {}
        for i, kind in enumerate(w.BYPASS):
            body, truth, _, _ = w.regular(273100 + i, kind, False, tier="mid")
            result = observe(port, body, truth, hot=kind == "hot", structured=kind == "structured")
            annotate([result], next_folder / "gateway.log")
            bypass[kind] = result
            vector = (result.get("semantic_observation") or {}).get("vector") or {}
            passed = (result["correct"] and not result["cache_layer"] and not vector.get("rpc_started")
                      and vector.get("status") != "completed"
                      and (kind != "hot" or result.get("cache_status") == "BYPASS"))
            check(f"bypass_{kind}",passed)
        report["debug_cache"] = json.loads(native.http(port, "debug/cache")[1])
        report["passed"] = all(ok.values())
    except BaseException as exc:
        report["exception"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        native.save(ROOT / "preflight.json", report)
        if gh is not None:
            owned.stop(gh)
    if not report["passed"]:
        failures = [name for name, passed in ok.items() if not passed]
        raise RuntimeError(f"Mandatory preflight rejected: {failures}")
    native.progress("preflight_passed", checks=len(ok), structured_mode=report["structured_mode"])
    return report
