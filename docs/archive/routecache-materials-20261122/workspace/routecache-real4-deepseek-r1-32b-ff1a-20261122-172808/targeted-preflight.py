"""Verify exact output on the original fixtures before running the unchanged preflight."""
from concurrent.futures import ThreadPoolExecutor
import json
import time
from urllib.error import HTTPError

import native
import preflight_checks as pre
import workload as w

ROOT = native.ROOT


def observe(folder, name, port, payload, expected):
    raw_path = folder / f"{name}-{port}.sse"
    row = {"port": port, "expected": expected, "payload_sha256": w.digest(payload), "passed": False}
    try:
        headers, raw = native.http(port, "v1/chat/completions", payload, timeout=50)
    except HTTPError as exc:
        row.update(status=exc.code, error=exc.read(4096).decode(errors="replace"))
        return row
    except OSError as exc:
        row.update(error=f"{type(exc).__name__}: {exc}")
        return row

    raw_path.write_bytes(raw)
    row.update(status=200, request_id=headers.get("X-Request-Id"), raw=raw_path.name,
               cache_layer=headers.get("X-Cache-Layer"), cache_status=headers.get("X-Cache-Status"))
    parts, finish = [], []
    usage = {}
    done, reasoning, error = False, False, False
    try:
        for line in raw.decode("utf-8").splitlines():
            if not line.startswith("data:"):
                continue
            frame = line[5:].strip()
            if frame == "[DONE]":
                done = True
                continue
            event = json.loads(frame)
            usage = event.get("usage") or usage
            error |= bool(event.get("error"))
            for choice in event.get("choices", []):
                delta = choice.get("delta") or {}
                parts.append(delta.get("content") or "")
                reasoning |= bool(delta.get("reasoning") or delta.get("reasoning_content"))
                if reason := choice.get("finish_reason"):
                    finish.append(reason)
        answer = "".join(parts)
        reasoning |= "<think>" in answer.lower() or "</think>" in answer.lower()
    except (ValueError, TypeError, AttributeError) as exc:
        row.update(error=f"{type(exc).__name__}: {exc}")
        return row
    exact = answer == expected
    passed = exact and done and finish == ["stop"] and bool(usage.get("completion_tokens")) and not reasoning and not error
    row.update(passed=passed, exact=exact, answer=answer, finish_reasons=finish, done=done, usage=usage,
               thought_output=reasoning, sse_error=error)
    return row


def verify(owned, stack):
    folder = ROOT / "targeted-preflight"
    folder.mkdir()
    checks, direct, gateway = {}, {}, {}
    report = {"passed": False, "checks": checks, "direct": direct, "gateway": gateway,
              "template_sha256": native.read(ROOT / "chat-template.json")["sha256"]}
    origins = stack["origins"]
    port = stack["gateway"]
    process = None

    def require(name, condition):
        checks[name] = bool(condition)
        if not condition:
            raise RuntimeError(f"Targeted preflight check failed: {name}")

    def save_cache(file):
        snapshot = json.loads(native.http(port, "debug/cache", timeout=4)[1])
        native.save(folder / file, snapshot)
        return snapshot["semantic_l3"]["stores"]

    def gateway_origin(name, body, expected):
        row = observe(folder, f"gateway-{name}", port, body, expected)
        pre.annotate([row], folder / "gateway.log")
        gateway[name] = row
        return row

    def is_origin(row):
        return row["passed"] and row.get("cache_status") == "MISS" and row.get("cache_outcome") == "MISS" and (
            row.get("cache_layer") is None and bool(row.get("backend_id"))
        )

    try:
        native.progress("targeted_preflight_start", template_sha256=report["template_sha256"])
        warm, _, labels = pre.historical_examples()
        anchor = next(row for row in w.anchor_set() if row["axis"] == "hard_entity")
        negative, expected_negative = w.hard(anchor, anchor["batch"])
        fixtures = {
            "seed-01": (warm["seed-01"], labels["seed-01"]["expected_answer"]),
            "hard_entity_anchor": (anchor["payload"], anchor["answer"]),
            "hard_entity_negative": (negative, expected_negative),
        }
        reference = native.read(ROOT / "targeted-reference.json")
        actual = {name: {"sha": w.digest(body), "answer": expected} for name, (body, expected) in fixtures.items()}
        report["fixtures"] = actual
        require("frozen_fixtures", reference == actual)
        report["prefix_reset"] = pre.reset_prefix(origins)
        require("prefix_resets", len(report["prefix_reset"]) == 4)
        with ThreadPoolExecutor(max_workers=4) as pool:
            for name, (body, expected) in fixtures.items():
                rows = list(pool.map(lambda origin: observe(folder, f"direct-{name}", origin, body, expected), origins))
                direct[name] = rows
                require(f"direct_{name}_exact_on_four", len(rows) == 4 and all(row["passed"] for row in rows))

        report["redis_keys_before_start"] = pre.reset_redis(stack["redis"])
        process = pre.launch(owned, folder, stack, time.time_ns() // 1000)
        before = save_cache("cache-before.json")
        seed = gateway_origin("seed-01", *fixtures["seed-01"])
        require("gateway_seed_exact_origin", is_origin(seed))
        pre.wait_stores(port, before + 1)
        before_anchor = save_cache("cache-before-anchor.json")
        origin_anchor = gateway_origin("hard_entity_anchor", *fixtures["hard_entity_anchor"])
        require("gateway_entity_anchor_exact_origin", is_origin(origin_anchor))
        committed = pre.wait_stores(port, before_anchor + 1)
        native.save(folder / "cache-before-negative.json", committed)

        row = gateway_origin("hard_entity_negative", *fixtures["hard_entity_negative"])
        vector = ((row.get("semantic_observation") or {}).get("vector") or {})
        require("gateway_entity_negative_entered_vector", vector.get("status") == "completed"
                and vector.get("rpc_started") is True and vector.get("rpc_done") is True)
        require("gateway_entity_negative_exact_origin", is_origin(row))
        save_cache("cache-after.json")
        report["passed"] = True
        native.progress("targeted_preflight_passed", checks=len(checks))
    except BaseException as exc:
        report["exception"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        native.save(ROOT / "targeted-preflight.json", report)
        if process is not None:
            owned.stop(process)
