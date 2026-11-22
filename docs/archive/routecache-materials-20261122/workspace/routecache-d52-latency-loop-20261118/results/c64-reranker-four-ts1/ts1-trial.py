"""Stage and run the single owned C64 TS1 diagnostic window."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import secrets
import shutil
import sys
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
RUNNER = PROJECT / "runner"
if (RUNNER / "planning_policy_trial.py").is_file():
    sys.path.insert(0, str(RUNNER))

import planning_defer_trial as defer
import planning_policy_trial as planning
from build_server_ts1 import PREFLIGHT_SHA, PROOF_NAME, TOUCHED
from ts1_runtime import CUPTI_LIBRARY, CUPTI_TRACE, GATEWAY_ENV, GATEWAY_SHA, SERVER_BINARY, SERVER_TRACE


JOB = "latency-loop-ts1"
ARM = "capture"
SCORE_REF = "ts1-warm-reference.json"
SCORE_SHA = "285d0e761639ecaaf3764a3e17d59a288556f7b03d975d7be9e3b3cd4c931218"
MODULES = defer.bundle_spec(False, no_speculation_ab=True)[0]
LOCAL = ("ts1_trial.py", "ts1_runtime.py", "four_timestamp_report.py")
SERVER_BUILD = ("build_server_ts1.py", "server-ts1.patch", "routecache_ts1_server.h")
SERVER_PREFLIGHT = "reranker-ts1-build-preflight.safe.json"
PROBE_ORDINAL = 2**63 - 1


def patch(source, *edits):
    for before, after in edits:
        planning.require(source.count(before) == 1, f"Sealed TS1 runner anchor changed: {before.strip()}")
        source = source.replace(before, after, 1)
    return source


def planning_adapter(source):
    return patch(source,
                 ('phase == "short" and len(overrides) == 2', 'phase == "short" and len(overrides) in (1, 2)'),
                 ("short_reranker=None, short_handoff=None):",
                  "short_reranker=None, short_handoff=None, short_reranker_lock=False):"),
                 ("short_reranker(campaign, root, source, label, case, window_config, save, capacity_guard))",
                  "short_reranker(campaign, root, source, label, case, window_config, save, capacity_guard,\n"
                  "                                         **({'lock': lock} if short_reranker_lock else {})))"))


def reranker_adapter(source):
    return patch(source,
                 ("        self.executable = Path(self.argv[0])",
                  "        self.original_executable = Path(self.argv[0])\n"
                  '        if "ts1" in receipt:\n            self.argv[0] = receipt["ts1"]["executable"]\n'
                  "        self.executable = Path(self.argv[0])"),
                 ('and self.executable.samefile(Path(f"/proc/{original.pid}/exe"))',
                  'and self.original_executable.samefile(Path(f"/proc/{original.pid}/exe"))'),
                 ('        resident.get(self.campaign, self.port, "/health")',
                  '        if "ts1" in self.receipt:\n'
                  "            from ts1_runtime import verify_libraries\n"
                  '            verify_libraries(self.receipt["ts1"], proc.pid)\n'
                  '        resident.get(self.campaign, self.port, "/health")'),
                 ('        receipt["cupti_library_sha256"] = sha(cupti.library)',
                  '        receipt["cupti_library_sha256"] = sha(cupti.library)\n'
                  "        from ts1_runtime import TS1Trace\n"
                  "        if isinstance(cupti, TS1Trace):\n"
                  "            binding = cupti.bind(root, executable)\n"
                  '            receipt.update(ts1=binding, executable_sha256=binding["executable_sha256"])\n'
                  '            argv[0] = binding["executable"]\n'
                  "            trampoline = CPU_TRAMPOLINE"),
                 ("OUTPUT_RESERVE_BYTES + cupti.max_bytes)",
                  'OUTPUT_RESERVE_BYTES + cupti.max_bytes + receipt.get("ts1", {}).get("server_max_bytes", 0))'))


def scope_adapter(source):
    return patch(source,
                 ("def identity_snapshot(campaign, extra, case, gateway_birth):",
                  "def identity_snapshot(campaign, extra, case, gateway_birth, *, gateway_sha256=GATEWAY_SHA):"),
                 ("owned.sha(binary) == GATEWAY_SHA", "owned.sha(binary) == gateway_sha256"),
                 ("gateway_sha256=GATEWAY_SHA,", "gateway_sha256=gateway_sha256,"))


def verify(root):
    manifest = planning.read(root / defer.MANIFEST)
    inventory = set(MODULES) | set(LOCAL) | set(SERVER_BUILD)
    inventory.update(("state.py", "scope.py", "cupti_report.py", SCORE_REF, SERVER_PREFLIGHT, "candidate.bin"))
    planning.require(root.name == JOB and set(manifest) == inventory and manifest["candidate.bin"] == GATEWAY_SHA
                     and manifest[SCORE_REF] == SCORE_SHA and manifest[SERVER_PREFLIGHT] == PREFLIGHT_SHA,
                     "TS1 inventory or pinned input differs")
    for name, digest in manifest.items():
        path = root / name
        planning.require(path.is_file() and not path.is_symlink() and planning.sha(path) == digest,
                         f"TS1 staged file differs: {name}")
    return len(manifest)


def stage(root):
    planning.require(root.name == JOB, "Use a fresh latency-loop-ts1 private directory")
    cupti = PROJECT / "candidate/reranker-cupti"
    files = {name: RUNNER / name for name in MODULES} | {name: HERE / name for name in (*LOCAL, *SERVER_BUILD)}
    files.update({"scope.py": cupti / "scope.py", "cupti_report.py": cupti / "cupti_report.py", "state.py": defer.STATE,
                  "candidate.bin": HERE / "gateway-local/gateway-ts1",
                  SERVER_PREFLIGHT: PROJECT / "analysis" / SERVER_PREFLIGHT,
                  SCORE_REF: PROJECT / "results/c64-reranker-cupti/reranker-cupti-score-parity.safe.json"})
    planning.require(planning.sha(files["candidate.bin"]) == GATEWAY_SHA and planning.sha(files[SCORE_REF]) == SCORE_SHA,
                     "TS1 local candidate or warm reference differs")
    adapters = {"planning_policy_trial.py": planning_adapter, "extra_reranker.py": reranker_adapter, "scope.py": scope_adapter}
    patched = {name: adapter(files[name].read_text(encoding="utf-8")) for name, adapter in adapters.items()}
    root.mkdir(mode=0o700)
    for name, source in files.items():
        if name in patched:
            (root / name).write_text(patched[name], encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(source, root / name)
    manifest = {name: planning.sha(root / name) for name in files}
    (root / defer.MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return verify(root)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def probe_chain(path, cupti, documents):
    with path.open("rb") as stream:
        events = [json.loads(line) for line in stream if line.endswith(b"\n")]
    tagged = [row for row in events if row.get("lane") == "lookup" and row.get("ordinal") == PROBE_ORDINAL]
    body = [row for row in tagged if row["event"] == "body"]
    terminal = [row for row in tagged if row["event"] == "http_terminal"]
    enqueued = [row for row in tagged if row["event"] == "enqueue"]
    finished = {row["batch"]: row for row in events if row["event"] == "batch_end" and row.get("result") == 0}
    tasks = {row["task"]: row["mono_ns"] for row in enqueued}
    decoded = set()
    joined = {}
    for row in events:
        end = finished.get(row.get("batch"))
        if (row["event"] == "batch_start" and row.get("complete") is True and row.get("correlation") is True
                and end is not None and (row["tid"] == end["tid"]) and row["mono_ns"] < end["mono_ns"]):
            members = {member["task"] for member in row["members"]
                       if member["task"] in tasks and tasks[member["task"]] <= row["mono_ns"]}
            if members:
                decoded.update(members)
                joined[row["batch"]] = (row["tid"], row["mono_ns"], end["mono_ns"])
    api_counts, spans, launched = {}, {}, set()
    with cupti.open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                break
            row = json.loads(line)
            if row["event"] == "ts1_batch" and row["batch_id"] in joined:
                batch_id = row["batch_id"]
                tid, start, end = joined[batch_id]
                if row["tid"] == tid and row["start_ns"] <= start <= end <= row["end_ns"]:
                    spans[batch_id] = row["api_count"]
            elif row["event"] == "ts1_api":
                batch_id, correlation, tid, _, _, kind, start, end, _, _, result = row["v"]
                if batch_id in joined:
                    api_counts[batch_id] = api_counts.get(batch_id, 0) + 1
                    worker, left, right = joined[batch_id]
                    if kind == "launch" and correlation > 0 and result == 0 and tid == worker and left <= start <= end <= right:
                        launched.add(batch_id)
    passed = (len(body) == len(terminal) == 1 and terminal[0]["status"] == "completed"
              and len(tasks) == len(enqueued) == documents
              and {row["doc"] for row in enqueued} == set(range(documents))
              and all(body[0]["mono_ns"] <= at <= terminal[0]["mono_ns"] for at in tasks.values())
              and decoded == set(tasks) and bool(launched) and all(spans.get(batch) == api_counts.get(batch, 0) for batch in joined))
    return dict(passed=passed, expected_documents=documents, enqueued_tasks=len(tasks), decoded_tasks=len(decoded),
                decode_batches=len(joined), batches_with_cuda_launch=len(launched))


def tagged_probe(extra, endpoint, token, payload, probe_scores):
    url = urlsplit(endpoint)
    planning.require(url.scheme == "http" and url.netloc == "127.0.0.1:18193",
                     "The tagged probe must target the owned loopback reranker")
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(address, data, timeout):
        headers = {"Content-Type": "application/json", "X-RouteCache-TS1": f"{token}:lookup:{PROBE_ORDINAL}"}
        with opener.open(Request(address, data=json.dumps(data).encode(), headers=headers), timeout=timeout) as response:
            return response.status, response.read(1024 * 1024)

    extra.drain()
    observed = probe_scores(request, endpoint, payload)
    extra.drain()
    root = Path(extra.receipt["cwd"])
    return observed, probe_chain(root / SERVER_TRACE, root / CUPTI_TRACE, len(payload["documents"]))


def measurement(token, server_sha):
    from extra_reranker import CUPTI_EXPANDED_MAX_BYTES, temporary_reranker
    from resident_reranker_position_trial import _reranker
    from reranker_position_evidence import compare_scores, monitor_class, probe_payloads, probe_scores
    from ts1_runtime import TS1Trace, capture_ts1

    @contextmanager
    def window(campaign, root, source, label, case, config, save, capacity_guard, *, lock):
        planning.require(label == ARM, "TS1 admits exactly one measured arm")
        capacity_guard()
        endpoint = _reranker(config)
        planning.require(not endpoint.get("api_key"), "TS1 requires the private 18193 endpoint")
        inputs = root / "inputs"
        payloads = list(probe_payloads(inputs / "main.jsonl", inputs / "main.labels.jsonl", endpoint["model"]))
        reference = planning.read(root / SCORE_REF)["probes"]
        planning.require(len(payloads) == len(reference) == 8, "TS1 requires all eight frozen score groups")
        options = TS1Trace(root / CUPTI_LIBRARY, root / CUPTI_TRACE, token, latency=True, launch_api=True,
                           max_bytes=CUPTI_EXPANDED_MAX_BYTES, binary_sha256=server_sha)
        with temporary_reranker(campaign, job_root=root, expected_root=source, gpu=1, ubatch=512, cupti=options) as extra:
            warm = []
            for _ in range(2):
                warm = []
                for payload in payloads:
                    extra.drain()
                    warm.append(probe_scores(campaign.request, endpoint["endpoint"], payload))
            extra.drain()
            paired = [(("A", "B"), {"A": old["responses"]["A"], "B": actual})
                      for old, actual in zip(reference, warm, strict=True)]
            parity = compare_scores(payloads, paired)
            save(f"{case.name}-ts1-score-parity.safe.json", parity)
            planning.require(parity["pass_"] is True and
                             [row["payload_sha256"] for row in parity["probes"]] == [row["payload_sha256"] for row in reference],
                             "TS1 warm scores, order or probe inputs changed")
            observed, probe = tagged_probe(extra, endpoint["endpoint"], token, payloads[0], probe_scores)
            scored = compare_scores(payloads[:1], [(("A", "B"), {"A": warm[0], "B": observed})])
            save(f"{case.name}-ts1-chain-probe.safe.json", dict(probe, scores_match=scored["pass_"],
                                                               timing_scope="before native and outside HTTP attempt cuts"))
            planning.require(probe["passed"] is True and scored["pass_"] is True,
                             "The tagged TS1 request/task/decode chain or scores are unproved")
            drained, monitor = campaign.drained, campaign.Monitor

            def drain_with_clone(*args, **kwargs):
                drained(*args, **kwargs)
                extra.drain()

            @contextmanager
            def capture(_seconds, guard):
                with capture_ts1(campaign, extra, case, lock):
                    yield guard

            campaign.drained = drain_with_clone
            campaign.Monitor = monitor_class(monitor, extra_name="reranker-gpu1-ts1")
            try:
                yield capture
                drain_with_clone()
                extra.verify(require_drained=True)
            finally:
                campaign.drained, campaign.Monitor = drained, monitor

    return window


def summarize(root, labels, save):
    from four_timestamp_report import report

    case = planning.case_path(root, ARM)
    native = planning.arm_report(case, labels, *planning.STAGES["short"], planning.POLICY)[0]
    save("ts1-native.safe.json", dict(native=native, formal_acceptance=False))
    save("ts1-timestamps.safe.json", report(case, root / SERVER_TRACE, root / CUPTI_TRACE, case / "scope.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("stage", "preflight"):
        actions.add_parser(action).add_argument("directory", type=Path)
    run = actions.add_parser("run")
    run.add_argument("--execute", action="store_true", required=True)
    run.add_argument("--confirm-exclusive-ingress", action="store_true", required=True)
    run.add_argument("--reviewed-policy-sha256", required=True)
    run.add_argument("--server-sha256", required=True)
    run.add_argument("--library-sha256", required=True)
    args = parser.parse_args()
    if args.action in ("stage", "preflight"):
        print((stage if args.action == "stage" else verify)(args.directory.resolve()))
        return
    planning.require(sys.platform == "linux" and args.reviewed_policy_sha256 == planning.POLICY,
                     "TS1 requires the reviewed Linux private runner")
    verify(HERE)
    for name, digest in ((SERVER_BINARY, args.server_sha256), (CUPTI_LIBRARY, args.library_sha256)):
        path = HERE / name
        planning.require(path.is_file() and not path.is_symlink() and planning.sha(path) == digest,
                         f"The reviewed native artifact differs: {name}")
    proof_path = HERE / PROOF_NAME
    planning.require(proof_path.is_file() and not proof_path.is_symlink(), "The isolated TS1 server build receipt is missing")
    build = planning.read(proof_path)
    planning.require(build.get("schema") == "routecache.reranker-ts1.server-build.v1"
                     and build.get("binary") == str(HERE / SERVER_BINARY)
                     and build.get("binary_sha256") == args.server_sha256 and build.get("preflight_sha256") == PREFLIGHT_SHA
                     and build.get("compiled") == list(TOUCHED)
                     and build.get("patch_sha256") == planning.sha(HERE / "server-ts1.patch")
                     and build.get("source_sha256", {}).get("routecache_ts1_server.h") ==
                     planning.sha(HERE / "routecache_ts1_server.h"),
                     "The isolated TS1 build receipt differs from the reviewed executable or sources")
    token = secrets.token_hex(16)
    env = {ARM: {defer.FLAG: "1", "ROUTECACHE_RERANK_HTTP_TIMING": "1", "ROUTECACHE_RERANK_NO_SPECULATION": "0",
                 GATEWAY_ENV: token}}
    planning.run("short", GATEWAY_SHA, None, None, HERE, system_output=True, short_arm_env=env,
                 short_reranker=measurement(token, args.server_sha256), short_reranker_lock=True, summary=summarize)


if __name__ == "__main__":
    main()
