"""Join the original decisions and score frozen question/seed pairs on CPU."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
from hashlib import file_digest
from itertools import batched, islice
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx


HERE = Path(__file__).resolve().parent
RUN = HERE.parent
WORK = RUN.parent
SOURCE = WORK / "ict-industry-education-innovation-develop"
CPU_SERVER = WORK / "tools/l3/llamacpp/llama-server.exe"
MODELS = WORK / "tools/l3/models"
GO = WORK / "tools/go127/bin/go.exe"
sys.path.insert(0, str(RUN))
from fixture import Case, seed_roles


def read_lines(path):
    with path.open(encoding="utf-8") as handle:
        yield from map(json.loads, handle)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(dump(row) + "\n")


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def prepare():
    rows = sorted(read_lines(RUN / "G/requests.safe.jsonl"), key=lambda row: row["ordinal"])
    assert len(rows) == 7150
    result = json.loads((RUN / "results.safe.json").read_bytes())
    assert digest(RUN / "frozen-inputs.safe.jsonl") == result["workload"]["frozen_sha256"]
    ids = {row["gateway_id"] for row in rows}
    assert len(ids) == len(rows)
    with (RUN / "G/gateway.safe.log").open(encoding="utf-8") as access:
        entries = (json.loads(line) for line in access if line.lstrip().startswith("{"))
        logs = {row["request_id"]: row for row in entries
                if row.get("msg") == "request" and row.get("request_id") in ids}
    assert len(logs) == len(rows)
    original_trace_rows = sum("l3_diagnostic" in row for row in logs.values())
    reference = {(case.length, case.output, case.scope): case for case in seed_roles()}
    control = {}
    for case in reference.values():
        control.setdefault((case.length, case.output, case.intent), case)
    paired = []
    frozen = islice(read_lines(RUN / "frozen-inputs.safe.jsonl"), len(rows))
    for plan, result_row in zip(frozen, rows, strict=True):
        assert (plan["ordinal"], plan["body_sha256"]) == (result_row["ordinal"], result_row["body_sha256"])
        case = Case(**{k:v for k,v in plan.items() if k not in ("body_sha256", "fixture_key")})
        seed = (control[case.length, case.output, case.intent] if case.locality == "cold"
                else reference[case.length, case.output, case.scope])
        assert seed.intent == case.intent
        assert (seed.answer == case.answer) == (case.kind == "semantic")
        same_prompt = seed.request()["messages"][0] == case.request()["messages"][0]
        assert same_prompt == (case.locality != "cold")
        log = logs[result_row["gateway_id"]]
        historical = {k: log.get(k) for k in ("semantic_reason", "semantic_query_ms")}
        paired.append({
            "ordinal": case.ordinal, "gateway_id": result_row["gateway_id"], "input_sha256": plan["body_sha256"],
            "cohort": case.kind, "intent": case.intent, "length": case.length, "output": case.output,
            "locality": case.locality, "scope": case.scope, "question": case.question, "gold": case.answer,
            "seed_ordinal": seed.ordinal, "seed_scope": seed.scope, "seed_question": seed.question,
            "seed_answer": seed.answer, "same_prompt_scope": same_prompt,
            "historical_layer": result_row["layer"], "historical_correct": result_row["correct"], **historical,
        })
    assert sum(r["cohort"] == "semantic" and r["same_prompt_scope"] for r in paired) == 2682
    write_rows(HERE / "request-pairs.safe.jsonl", paired)
    overlay = HERE / "slot-overlay.json"
    slot_code = str(SOURCE / "internal/cache/recall_cpu_probe_external_test.go")
    overlay.write_text(json.dumps({"Replace": {slot_code: str(HERE / "slot_probe.go")}}), encoding="utf-8")
    env = os.environ | {"RC_RECALL_PAIRS": str(HERE / "request-pairs.safe.jsonl"),
                        "RC_RECALL_SLOT_FEATURES": str(HERE / "slot-features.safe.jsonl")}
    with (HERE / "slot-probe.safe.log").open("wb") as log:
        subprocess.run([GO, "test", "-overlay", overlay, "./internal/cache", "-run", "^TestExternalRecallProbe$",
                        "-count=1", "-timeout=3m"], cwd=SOURCE, env=env, stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=210)
    assert sum(1 for _ in read_lines(HERE / "slot-features.safe.jsonl")) == len(paired)
    meta = {
        "historical_source": "600s full gateway",
        "historical_diagnostic_trace_rows": original_trace_rows,
        "historical_logs_sha256": digest(RUN / "G/gateway.safe.log"),
        "scope_design": "same prompt and generation settings; cold uses an out-of-scope same-intent reference",
        "scoring_design": "one frozen prewarm seed per request; no live candidate set or margin",
        "cache_source_head": subprocess.check_output(["git","rev-parse","HEAD"], cwd=SOURCE, text=True).strip(),
        "slot_source_sha256": {name: digest(SOURCE / "internal/cache" / name) for name in (
            "semantic.go", "semantic_question_fact.go", "semantic_model_question.go", "semantic_rerank_query.go")},
        "decision_counts": dict(Counter(r["semantic_reason"] for r in paired)),
    }
    (HERE / "diagnostic.safe.json").write_text(dump(meta) + "\n", encoding="utf-8")
    print("Historical requests and CPU slot pairs ready", len(paired), "original traces", original_trace_rows, flush=True)


@contextmanager
def model_server(label, mode, model, context, parallel, threads):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    args = [CPU_SERVER, "-m", MODELS / model, "--host", "127.0.0.1", "--port", str(port),
            "--no-webui", mode, "--device", "none", "-ngl", "0", "-c", str(context),
            "-np", str(parallel), "-t", str(threads), "-tb", str(threads)]
    with (HERE / f"cpu-{label}.safe.log").open("wb") as log:
        proc = subprocess.Popen(args, env=os.environ | {"CUDA_VISIBLE_DEVICES": "-1"}, cwd=HERE,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            start = time.monotonic()
            with httpx.Client(trust_env=False, timeout=1) as client:
                while time.monotonic() - start < 45 and proc.poll() is None:
                    try:
                        if client.get(url + "/health").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.25)
                else:
                    raise RuntimeError(f"{label} backend failed readiness with exit {proc.poll()}")
            print("CPU", label, "ready", flush=True)
            yield url
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=8)


def fetch_embedding(rows):
    texts = list(dict.fromkeys([r["seed_embed"] for r in rows] + [r["query_embed"] for r in rows]))
    model = "bge-small-zh-v1.5-f16.gguf"
    vectors = {}
    with model_server("embedding", "--embedding", model, 4096, 4, 6) as url:
        with httpx.Client(base_url=url, trust_env=False, timeout=45, limits=httpx.Limits(max_connections=8)) as client:
            def batch_call(batch):
                response = client.post("/v1/embeddings", json={"model": "BAAI/bge-small-zh-v1.5", "input": list(batch)})
                response.raise_for_status()
                elements = sorted(response.json()["data"], key=lambda item: item["index"])
                result = {}
                for text, item in zip(batch, elements, strict=True):
                    vector = item["embedding"]
                    assert len(vector) == 512 and all(math.isfinite(v) for v in vector)
                    norm = math.sqrt(sum(v*v for v in vector))
                    assert norm > 0
                    result[text] = [v/norm for v in vector]
                return result

            with ThreadPoolExecutor(max_workers=4) as pool:
                for i, batch_result in enumerate(pool.map(batch_call, batched(texts, 16)), 1):
                    vectors.update(batch_result)
                    if i % 50 == 0:
                        print("CPU embedding", len(vectors), "/", len(texts), flush=True)
    return vectors


def sigmoid(value):
    return 1 / (1 + math.exp(-value)) if value >= 0 else (math.exp(value) / (1 + math.exp(value)))


def evaluate():
    rows = list(read_lines(HERE / "slot-features.safe.jsonl"))
    assert len(rows) == 7150
    sem_file = HERE / "cpu-cosine.safe.jsonl"
    if not sem_file.exists():
        vectors = fetch_embedding(rows)
        def similarity(row):
            dot = sum(a*b for a, b in zip(vectors[row["query_embed"]], vectors[row["seed_embed"]], strict=True))
            return {"ordinal": row["ordinal"], "cpu_semantic": min(1, max(0, dot))}
        write_rows(sem_file, map(similarity, rows))
    ranked = HERE / "cpu-rerank.safe.jsonl"
    identity = lambda r: (r["query_rerank"], r["seed_document"])
    seen = {tuple(row["key"]) for row in read_lines(ranked)} if ranked.exists() else set()
    keys = list(dict.fromkeys(identity(r) for r in rows))
    missing = [key for key in keys if key not in seen]
    if missing:
        model = "bge-reranker-base-q4_k_m.gguf"
        with model_server("rerank", "--reranking", model, 4096, 6, 8) as url:
            with httpx.Client(base_url=url, trust_env=False, timeout=60, limits=httpx.Limits(max_connections=8)) as client:
                def pair_call(key):
                    query, doc = key
                    res = client.post("/rerank", json={"model": "BAAI/bge-reranker-base", "query": query,
                                                     "documents": [doc], "texts": [doc]})
                    res.raise_for_status()
                    obj = res.json()
                    values = obj if isinstance(obj, list) else (obj.get("results") or obj["data"])
                    item, = values
                    assert item["index"] == 0
                    raw = item.get("relevance_score", item.get("score"))
                    assert isinstance(raw, (int, float)) and math.isfinite(raw)
                    return {"key": key, "cpu_rerank_logit": raw, "cpu_rerank": sigmoid(raw)}

                with ThreadPoolExecutor(max_workers=6) as pool, ranked.open("a", encoding="utf-8", newline="\n") as f:
                    for n, item in enumerate(pool.map(pair_call, missing), len(seen) + 1):
                        f.write(dump(item) + "\n")
                        if n % 100 == 0:
                            f.flush()
                        if n % 250 == 0:
                            print("CPU rerank", n, "/", len(keys), flush=True)
    print("CPU scores ready", len(keys), "unique rerank pairs", flush=True)


def export():
    pairs = list(read_lines(HERE / "request-pairs.safe.jsonl"))
    slots = list(read_lines(HERE / "slot-features.safe.jsonl"))
    cosine = list(read_lines(HERE / "cpu-cosine.safe.jsonl"))
    scores = {tuple(row.pop("key")): row for row in read_lines(HERE / "cpu-rerank.safe.jsonl")}
    output = []
    for p, s, c in zip(pairs, slots, cosine, strict=True):
        assert p["ordinal"] == s["ordinal"] == c["ordinal"]
        score = scores[(s["query_rerank"], s["seed_document"])]
        query, seed = s["query_slots"] or {}, s["seed_slots"] or {}
        delta = {key: [query.get(key), seed.get(key)] for key in sorted(query.keys() | seed.keys())
                 if query.get(key) != seed.get(key)}
        output.append(p | s | c | score | {"cpu_fused": c["cpu_semantic"] * score["cpu_rerank"], "slot_delta": delta})
    assert len(output) == 7150
    with (HERE / "request-diagnostics.safe.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(output[0].keys()))
        writer.writeheader()
        for row in output:
            writer.writerow({k: dump(v) if isinstance(v, (dict, list)) else v for k, v in row.items()})
    print("Exported", len(output), "rows", flush=True)


if __name__ == "__main__":
    steps = {"prepare": prepare, "evaluate": evaluate, "export": export}
    for step in sys.argv[1:] or list(steps):
        steps[step]()
