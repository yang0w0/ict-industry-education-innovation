"""Read runtime-trace evidence out of a captured Go runtime trace.

A runtime trace is a binary artefact.  Expanding it into text is expensive
(hundreds of megabytes for a loaded three-second capture), so every helper
here **streams** the expansion and keeps only what the analysis needs:

  * the blocking profiles (``sched`` / ``sync`` / ``syscall`` / ``net``) are
    produced by ``go tool trace -pprof=...`` and summarised by ``go tool pprof``;
  * stack evidence is extracted from the parsed expansion by matching the
    goroutine stacks against a small set of named patterns.

Nothing here decides a root cause.  A function appearing on a stack is
**evidence of activity**, never proof of causation: the report keeps the two
apart.
"""
from __future__ import annotations

import collections
import json
import os
from pathlib import Path
import re
import subprocess

# Stack patterns worth naming explicitly.  Each entry says what the pattern
# stands for, so the report cannot silently turn "a goroutine was here" into
# "this is the cause".
STACK_PATTERNS = {
    "accept_loop": {
        "patterns": [r"net\.\(\*Listener\)\.Accept", r"net\.\(\*netFD\)\.accept",
                     r"net/http\.\(\*conn\)", r"internal/poll\.\(\*FD\)\.Accept"],
        "means": "the listener accept loop and the per-connection read loop",
    },
    "access_log": {
        "patterns": [r"internal/accesslog", r"accesslog\.", r"maas-smart-gateway/internal/accesslog"],
        "means": "the structured access-log writer (log output path)",
    },
    "gc": {
        "patterns": [r"runtime\.gcBgMarkWorker", r"runtime\.gcDrain", r"runtime\.suspendG",
                     r"runtime\.stopTheWorld"],
        "means": "garbage collection and stop-the-world phases",
    },
    "scheduler": {
        "patterns": [r"runtime\.mstart", r"runtime\.schedule", r"runtime\.ready",
                     r"runtime\.execute"],
        "means": "the goroutine scheduler itself",
    },
    "netpoll": {
        "patterns": [r"internal/poll\.\(\*NetFD\)\.Read", r"net\.\(\*netFD\)\.Read",
                     r"internal/poll\.\(\*FD\)\.Read"],
        "means": "blocking reads on sockets (network wait)",
    },
}

PROFILE_TYPES = ("sched", "sync", "syscall", "net")


def _go(go_binary: str | None) -> str:
    return go_binary or os.environ.get("MAAS_GATEWAY_GO_BIN") or "go"


def blocking_profile(trace: Path, kind: str, go_binary: str | None = None,
                     work_dir: Path | None = None, top: int = 20) -> dict:
    """Produce one blocking profile from the trace and summarise it."""
    go = _go(go_binary)
    work = work_dir or trace.parent
    work.mkdir(parents=True, exist_ok=True)
    profile = work / f"trace-{kind}.pprof"
    result: dict = {"kind": kind, "profile": profile.name}
    try:
        with profile.open("wb") as handle:
            proc = subprocess.run([go, "tool", "trace", f"-pprof={kind}", str(trace)],
                                  stdout=handle, stderr=subprocess.PIPE, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result
    if proc.returncode != 0:
        result["error"] = (proc.stderr or b"").decode("utf-8", "replace")[:400]
        result["returncode"] = proc.returncode
        return result
    result["profile_bytes"] = profile.stat().st_size
    try:
        summary = subprocess.run([go, "tool", "pprof", "-top", "-nodecount", str(top),
                                  str(profile)], capture_output=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["error"] = f"pprof summary failed: {exc}"
        return result
    text = (summary.stdout or b"").decode("utf-8", "replace")
    result["top"] = text[:8000]
    result["ok"] = True
    return result


def stack_evidence(trace: Path, go_binary: str | None = None,
                    byte_budget: int = 512 << 20) -> dict:
    """Count and sample the named goroutine stacks inside the trace.

    The expansion is streamed and **never stored**: only the counters and a
    bounded sample per pattern survive.
    """
    go = _go(go_binary)
    compiled = {name: [re.compile(pattern) for pattern in spec["patterns"]]
                for name, spec in STACK_PATTERNS.items()}
    counts = collections.Counter()
    samples: dict[str, list[str]] = {name: [] for name in STACK_PATTERNS}
    stack_lines: list[str] = []
    in_stack = False
    consumed = 0
    truncated = False
    try:
        proc = subprocess.Popen([go, "tool", "trace", "-d=parsed", str(trace)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        return {"error": f"cannot run go tool trace: {exc}"}
    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            consumed += len(raw)
            if consumed > byte_budget:
                truncated = True
                break
            line = raw.decode("utf-8", "replace")
            if line.startswith("Stack="):
                in_stack = True
                stack_lines = []
                continue
            if in_stack:
                if line.startswith("\t") or line.startswith("    "):
                    stack_lines.append(line.rstrip())
                    continue
                in_stack = False
                blob = "\n".join(stack_lines)
                for name, expressions in compiled.items():
                    if any(expression.search(blob) for expression in expressions):
                        counts[name] += 1
                        if len(samples[name]) < 3:
                            samples[name].append(blob[:1500])
    finally:
        try:
            if proc.stdout:
                proc.stdout.close()
        except Exception:
            pass
        proc.wait(timeout=300)
    return {
        "expanded_bytes": consumed,
        "expansion_truncated": truncated,
        "counts": dict(counts),
        "samples": samples,
        "means": {name: STACK_PATTERNS[name]["means"] for name in STACK_PATTERNS},
        "note": "a function on a stack is evidence of activity, not evidence of causation",
    }


def analyze_trace(trace: Path, out_dir: Path, go_binary: str | None = None) -> dict:
    """Full read-out of one captured trace."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict = {"trace": str(trace), "bytes": trace.stat().st_size if trace.exists() else 0}
    result["blocking_profiles"] = {kind: blocking_profile(trace, kind, go_binary, out_dir)
                                   for kind in PROFILE_TYPES}
    result["stacks"] = stack_evidence(trace, go_binary)
    (out_dir / "trace-evidence.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
