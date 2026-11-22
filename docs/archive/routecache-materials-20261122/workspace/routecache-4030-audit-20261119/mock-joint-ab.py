"""Run a local C64 AIPerf diagnostic with adjacent joint-routing controls."""

import argparse
from contextlib import ExitStack, contextmanager, redirect_stderr
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import sys


AUDIT = Path(__file__).resolve().parent
HARNESS = (AUDIT.parent / "routecache-d52-latency-loop-20261118" / "results"
           / "aiperf-four-mock-c64-20261119")


def load(name, path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--followup-only", action="store_true", help="Omit the already captured direct and first enforce arms")
    kind.add_argument("--steady-veto", type=Path, help="Repeat the local steady-policy intervention with this binary")
    kind.add_argument("--steady-refresh", type=Path, nargs=2, metavar=("VETO", "REFRESH"),
                      help="Bracket two idle-refresh windows with their veto-only control")
    kind.add_argument("--four-host", action="store_true",
                      help="Compare steady preference on four independent configured GPU groups")
    kind.add_argument("--qdrant-diagnostic", type=Path,
                      help="Run one repeat of the four-group steady-on window with an instrumented gateway")
    kind.add_argument("--source-wait-ab", type=Path, nargs=2, metavar=("REFERENCE", "WAIT"),
                      help="Bracket source-confirmation waiting with its instrumented reference")
    kind.add_argument("--query-transport-ab", type=Path,
                      help="Compare query close and reuse in the same instrumented gateway")
    args = parser.parse_args()
    four_groups = any((args.four_host, args.qdrant_diagnostic, args.source_wait_ab, args.query_transport_ab))
    root = args.out.resolve()
    runner = load("run", HARNESS / "run.py")
    reporter = load("original_mock_reporter", HARNESS / "report.py")
    root.mkdir()
    original_config = runner.gateway_config
    original_launch = runner.fixture.launch
    count, duration = 20_000, 60
    seeds = runner.staged_inputs(root, count)
    labels = list(reporter.json_rows(root / "labels.jsonl"))
    initial = (("direct", "baseline", None, None), ("enforce-1", "gateway", "enforce", True))
    followup = (("enforce-cohort-off", "gateway", "enforce", False),
                ("shadow-cohort-off", "gateway", "shadow", False), ("enforce-2", "gateway", "enforce", True))
    plan = followup if args.followup_only else initial + followup
    binaries = {}
    if args.steady_veto:
        runner.fixture.GATEWAY = args.steady_veto.resolve(strict=True)
        plan = (("steady-veto-1", "gateway", "enforce", True), ("steady-veto-2", "gateway", "enforce", True))
    if args.steady_refresh:
        veto, refresh = (path.resolve(strict=True) for path in args.steady_refresh)
        binaries = {"veto-1": veto, "refresh-1": refresh, "refresh-2": refresh, "veto-2": veto}
        plan = tuple((label, "gateway", "enforce", True) for label in binaries)
    if args.four_host:
        plan = tuple((label, "gateway", "enforce", False) for label in
                     ("steady-on-1", "steady-off-1", "steady-off-2", "steady-on-2"))
    if args.qdrant_diagnostic:
        runner.fixture.GATEWAY = args.qdrant_diagnostic.resolve(strict=True)
        plan = (("steady-on-1", "gateway", "enforce", False),)
    if args.source_wait_ab:
        reference, wait = (path.resolve(strict=True) for path in args.source_wait_ab)
        binaries = {"steady-on-reference-1": reference, "steady-on-wait-1": wait,
                    "steady-on-wait-2": wait, "steady-on-reference-2": reference}
        plan = tuple((label, "gateway", "enforce", False) for label in binaries)
    probe, port_range, measurements = None, None, {}
    if args.query_transport_ab:
        import mock_qdrant_socket_probe as probe

        port_range = probe.dynamic_tcp_ports()
        runner.fixture.GATEWAY = args.query_transport_ab.resolve(strict=True)
        measurements = {label: "-reuse-" in label for label in
                        ("steady-on-close-1", "steady-on-reuse-1", "steady-on-reuse-2", "steady-on-close-2")}
        plan = tuple((label, "gateway", "enforce", False) for label in measurements)
    identity = {str(path): runner.fixture.digest(path) for path in (
        root / "inputs.jsonl", root / "labels.jsonl", HARNESS / "run.py", HARNESS / "report.py",
        runner.fixture.GATEWAY, runner.fixture.CONFIG, runner.AIPERF, *set(binaries.values()))}
    protocol = dict(concurrency=64, seconds=duration, seeds=64, native_slots_per_node=32, plan=plan, hashes=identity,
                    arm_binaries={label: str(path) for label, path in binaries.items()},
                    configured_mock_groups=4 if four_groups else 2, formal_acceptance=False)
    if probe:
        for path in (Path(__file__).resolve(), Path(probe.__file__).resolve(), runner.fixture.QDRANT):
            identity[str(path)] = runner.fixture.digest(path)
        protocol.update(qdrant_query_reuse=measurements,
                        tcp_dynamic_range={"start": port_range.start, "count": len(port_range)})
    runner.fixture.write_json(root / "plan.json", protocol)
    summaries, normalized_configs = {}, {}
    for label, face, mode, cohort in plan:
        directory = root / label
        directory.mkdir()
        (directory / "inputs.jsonl").hardlink_to(root / "inputs.jsonl")

        qdrant_port = None

        def experiment_config(path, ports, gateway, qdrant, dependency):
            nonlocal qdrant_port
            qdrant_port = qdrant
            original_config(path, ports, gateway, qdrant, dependency)
            content = path.read_text(encoding="utf-8")
            pattern = r"(?m)(^  first_token_joint:\n    mode: )enforce$"
            configured, modes = re.subn(pattern, rf"\g<1>{mode}", content)
            configured, cohorts = re.subn(r"(?m)(^    prefill_cohort: )true$",
                                           rf"\g<1>{str(cohort).lower()}", configured)
            if modes != 1 or cohorts != 1 or configured.count("max_inflight_requests: 32") != 4:
                raise RuntimeError("Joint setting or the four native slot limits changed upstream")
            normalized = re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:PORT", content)
            normalized_configs[label] = normalized
            if any(v != normalized for v in normalized_configs.values()):
                raise RuntimeError("Gateway arms differ in other configuration fields")
            if four_groups:
                for field in ("cold_gpu_groups", "steady_gpu_groups"):
                    enabled = field == "cold_gpu_groups" or label.startswith("steady-on")
                    replacement = f"    {field}: {{}}\n"
                    if enabled:
                        replacement = f"    {field}:\n" + "".join(
                            f"      {instance}: mock-gpu-{i}\n" for i, (_, instance, _, _) in enumerate(runner.NODES))
                    configured, changed = re.subn(rf"(?m)^    {field}:\n(?:^      [^\n]+\n){{4}}",
                                                   lambda _match: replacement, configured)
                    if changed != 1:
                        raise RuntimeError(f"Expected the four original {field} entries")
            path.write_text(configured, encoding="utf-8")

        runner.gateway_config = experiment_config
        if binaries:
            runner.fixture.GATEWAY = binaries[label]
        if probe:
            @contextmanager
            def observed_launch(argv, cwd, path, env):
                with ExitStack() as stack:
                    if argv[0] == runner.fixture.GATEWAY:
                        env = env | {"ROUTECACHE_AUDIT_QDRANT_QUERY_REUSE": str(measurements[label]).lower()}
                    if argv[0] == runner.AIPERF:
                        if qdrant_port is None:
                            raise RuntimeError("Qdrant port missing before AIPerf")
                        stack.enter_context(probe.record(cwd / "qdrant-tcp4.jsonl", port_range, qdrant_port))
                    yield stack.enter_context(original_launch(argv, cwd, path, env))

            runner.fixture.launch = observed_launch
        print(label, flush=True)
        with (directory / "fixture-stderr.txt").open("x", encoding="utf-8") as stderr:
            with redirect_stderr(stderr):
                runner.run_face(directory, face, count, seeds, duration)
        rows, status = reporter.measure_face(directory / face, labels, None, duration)
        results = list(rows.values())
        by_node = {}
        for node in json.loads((directory / face / "nodes.json").read_bytes()):
            matching = [row for row in results if row["mock"] and row["mock"]["event"]["mock_node"] == node["node"]]
            if len(matching) != node["requests"]:
                raise RuntimeError("Client and Mock node counts differ")
            by_node[node["node"]] = dict(n=len(matching), peak=node["peak"],
                                         queue_ms=reporter.stats(row["mock"]["phase_ms"]["queue_ms"] for row in matching))
        hit = [row for row in results if row["request"]["cache_layer"] == "L3"]
        if any(row["request"]["kind"] != "semantic" for row in hit):
            raise RuntimeError("Unexpected cache reuse on a new request")
        summaries[label] = dict(mode=mode, prefill_cohort=cohort, status=status, all=reporter.summarize(results),
                                  steady_gpu_groups=not four_groups or label.startswith("steady-on"),
                                  origins=reporter.summarize([row for row in results if row["mock"]]),
                                  l3_hits=len(hit), nodes=by_node)
        runner.fixture.write_json(root / "summary.json", summaries)


if __name__ == "__main__":
    main()
