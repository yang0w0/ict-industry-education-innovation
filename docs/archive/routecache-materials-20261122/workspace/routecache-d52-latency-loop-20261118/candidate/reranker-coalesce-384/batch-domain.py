"""Audit one drained byte cut of the private b7626 reranker INFO log.

Server task IDs bind launch, prompt and release records within that server. The
HTTP logger supplies only method, path, peer and terminal status and omits
/v1/health. Its rerank response population must be reconciled with the gateway
counter cuts under exclusive ingress. INFO has no per-HTTP task list or declared
document count, so this audit cannot identify an entirely absent task chain.
"""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import os
import re
import stat


LIMIT = 512
SLOTS = 16
STARTUP_PREFIX = 1024 * 1024
RERANK = {b"/rerank", b"/reranking", b"/v1/rerank", b"/v1/reranking"}
CONTROL = {b"/health", b"/v1/models", b"/metrics"}
SLOT = re.compile(rb"slot +([^ :]+): id +(-?\d+) \| task (-?\d+) \| (.*)")
PROMPT = re.compile(rb"new prompt, n_ctx_slot = (\d+), n_keep = -?\d+, task.n_tokens = (\d+)")
DONE = re.compile(rb"prompt done, n_tokens = (\d+), batch.n_tokens = (\d+)")
RELEASE = re.compile(rb"stop processing: n_tokens = (\d+), truncated = (\d+)")
HTTP = re.compile(rb"srv +log_server_r: request: ([A-Z]+) (\S+) (\S+) (-?\d+)")
CANCEL = re.compile(rb"srv +stop: cancel task, id_task = (\d+)")
SERVER_ERRORS = (
    b"error:", b"failed to get embeddings", b"too large to process", b"larger than the max context",
    b"exceeds the available context", b"empty prompt - releasing slot", b"failed to launch slot with task",
    b"invalid input batch", b"compute error", b"context size has been exceeded", b"failed to find free space",
    b"failed to truncate", b"truncated = 1",
)


@dataclass
class Task:
    tokens: int | None = None
    prompt_done: bool = False
    released: bool = False


def startup_verified(prefix):
    # Frozen b7626 load_model initializes sixteen 512-token slots on the private listener.
    slots = re.findall(rb"(?m)^slot +load_model: id +(\d+) \| task -1 \| new slot, n_ctx = (\d+)\r?$", prefix)
    expected = {key.encode(): str(value).encode() for key, value in
                (("n_ctx", 8192), ("n_ctx_seq", LIMIT), ("n_batch", LIMIT), ("n_ubatch", LIMIT))}
    listening = re.findall(rb"(?m)^main: server is listening on (\S+)\r?$", prefix)
    return (len(slots) == SLOTS and {(int(slot), int(ctx)) for slot, ctx in slots} ==
            {(slot, LIMIT) for slot in range(SLOTS)}
            and listening == [b"http://127.0.0.1:18193"]
            and re.findall(rb"\boffloaded (\d+/\d+) layers to GPU\b", prefix) == [b"13/13"]
            and all(set(re.findall(rb"(?m)^llama_context: +" + key + rb" *= *(\d+)\r?$", prefix)) == {value}
                    for key, value in expected.items()))


def slot_record(line, tasks, active, counts, issues):
    slot_line = SLOT.fullmatch(line)
    if not slot_line:
        issues["malformed_slot_record"] += 1
        return
    caller, slot, instance, body = slot_line.groups()
    slot, task = int(slot), int(instance)
    if not 0 <= slot < SLOTS or task < 0:
        issues["invalid_slot_or_task"] += 1
        return
    if body == b"processing task" and caller == b"launch_slot_":
        counts["launched"] += 1
        if task in tasks or slot in active:
            issues["duplicate_launch_or_busy_slot"] += 1
        else:
            tasks[task], active[slot] = Task(), task
        return
    if task not in tasks or active.get(slot) != task:
        issues["unmatched_task_lifecycle"] += 1
        return

    step = tasks[task]
    if caller == b"update_slots" and (prompt := PROMPT.fullmatch(body)):
        counts["new_prompt"] += 1
        context, tokens = map(int, prompt.groups())
        if context != LIMIT or not 1 <= tokens <= LIMIT:
            issues["out_of_domain_prompt"] += 1
        if step.tokens is not None:
            issues["duplicate_prompt"] += 1
        else:
            step.tokens = tokens
    elif caller == b"update_slots" and (done := DONE.fullmatch(body)):
        counts["prompt_done"] += 1
        tokens, batch = map(int, done.groups())
        if step.prompt_done or step.tokens != tokens or not 1 <= tokens <= batch <= LIMIT:
            issues["invalid_prompt_completion"] += 1
        else:
            step.prompt_done = True
    elif caller == b"release" and (release := RELEASE.fullmatch(body)):
        counts["released"] += 1
        tokens, truncated = map(int, release.groups())
        if truncated:
            issues["truncated_release"] += 1
        if not step.prompt_done or step.tokens != tokens or truncated:
            issues["invalid_release"] += 1
        else:
            step.released = True
        del active[slot]
    else:
        issues["malformed_slot_record"] += 1


def audit_log(path, start, end):
    """Verify prepare-to-release lengths and server HTTP response counts, without an RPC ID join."""
    issues, counts, http, controls, routes = (Counter() for _ in range(5))
    tasks, active, canceled = {}, {}, set()
    result = dict(schema="routecache.reranker-coalesce-384.server-cut.v1", passed=False,
                  start=start, end=end, rerank_http_rows=None, issues=issues,
                  cross_process_request_association=False)
    try:
        with open(path, "rb") as stream:
            source = os.fstat(stream.fileno())
            if not (stat.S_ISREG(source.st_mode) and type(start) is int and type(end) is int
                    and 0 < start < end <= source.st_size):
                issues["invalid_byte_cut"] += 1
                return result
            for offset in (start, end):
                stream.seek(offset - 1)
                if stream.read(1) != b"\n":
                    issues["unaligned_byte_cut"] += 1
                    return result
            stream.seek(0)
            prefix = stream.read(min(start, STARTUP_PREFIX))
            startup_ok = startup_verified(prefix)
            if not startup_ok:
                issues["startup_unverified"] += 1
            stream.seek(start)
            digest, remaining = sha256(), end - start
            while remaining:
                row = stream.readline(remaining)
                if not row.endswith(b"\n"):
                    issues["cut_read_incomplete"] += 1
                    return result
                digest.update(row)
                remaining -= len(row)
                line = row.rstrip(b"\r\n")
                if line.startswith(b"slot ") and any(part in line for part in
                        (b"| processing task", b"| new prompt", b"| prompt done", b"| stop processing:")):
                    slot_record(line, tasks, active, counts, issues)
                elif b"log_server_r: request:" in line:
                    matched = HTTP.fullmatch(line)
                    if matched is None:
                        issues["malformed_http_record"] += 1
                        continue
                    method, route, peer, code = matched.groups()
                    if peer == b"127.0.0.1" and method == b"POST" and route in RERANK:
                        http[int(code)] += 1
                        routes[route.decode()] += 1
                    elif peer == b"127.0.0.1" and method == b"GET" and route in CONTROL and code == b"200":
                        controls[route.decode()] += 1
                    else:
                        issues["unaccounted_http_traffic"] += 1
                elif b"cancel task, id_task" in line:
                    issues["explicit_task_cancel"] += 1
                    if match := CANCEL.fullmatch(line):
                        canceled.add(int(match[1]))
                    else:
                        issues["malformed_cancel_record"] += 1
                elif any(marker in line.lower() for marker in SERVER_ERRORS):
                    issues["server_error_or_length_warning"] += 1
    except OSError:
        issues["log_unreadable"] += 1
        return result

    terminal_count = sum(task.released for task in tasks.values())
    http_count = sum(http.values())
    lengths = [task.tokens for task in tasks.values() if task.tokens is not None]
    if terminal_count != len(tasks):
        issues["incomplete_task_chains"] += len(tasks) - terminal_count
    if not http_count or terminal_count < http_count:
        issues["too_few_terminal_tasks_or_http_rows"] += 1
    if http[200] != http_count:
        issues["rerank_http_non_200"] += http_count - http[200]
    return result | dict(passed=not issues, cut_sha256=digest.hexdigest(), startup_verified=startup_ok,
                         startup_prefix_sha256=sha256(prefix).hexdigest(), rerank_http_rows=http_count,
                         rerank_http_status=dict(http), rerank_routes=dict(routes), control_http_rows=dict(controls),
                         task_records=dict(counts), complete_tasks=terminal_count, canceled_task_ids=sorted(canceled),
                         max_task_tokens=max(lengths, default=None), tasks_above_384=sum(n > 384 for n in lengths))
