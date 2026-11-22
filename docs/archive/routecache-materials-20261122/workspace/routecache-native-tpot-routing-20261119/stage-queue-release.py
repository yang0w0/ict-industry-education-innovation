"""Freeze short queue recheck and fast-replica pending limits."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE_SHA = "886e86da46625d0932a9fa76d939359b8cdeae284e206e8598db7a99d2f5a1c1"
ALT_SHA = "3e64a6a2bd962d518e56df4185c489a31e0dec54240bd969bb9d176e6a54bae2"
RESTRICT = {"mix62": ("gpu1", "gpu2"), "mix63": ("gpu2",)}
ARMS = {"retry2": {}, "fast10": {"gpu0": {"max_waiting_requests": 10},
                                 "gpu3": {"max_waiting_requests": 10}}}


def stage(configs):
    source = (HERE / "run_native_mixed.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected fixture anchor: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-native-mixed-20261119", "routecache-c64-native-queue-release-20261119")
    patch("max_wait_ms=2000,retry_interval_ms=10", "max_wait_ms=2000,retry_interval_ms=2")
    patch("assert exact_route['queue']['retry_interval_ms']==10",
          "assert exact_route['queue']['retry_interval_ms']==2")
    patch(f"            restricted={RESTRICT!r}[arm]", "            restricted=('gpu1','gpu2')")
    patch("            base.save(file,config)",
          f"            config['routing']['admission']['overrides'].update({ARMS!r}[arm])\n"
          "            base.save(file,config)")
    patch("                assert exact_route['admission']['overrides']=="
          "{node:{'max_inflight_requests':15} for node in " + repr(RESTRICT) + "[arm]}",
          "                expected_overrides={node:{'max_inflight_requests':15} for node in ('gpu1','gpu2')}\n"
          f"                expected_overrides.update({ARMS!r}[arm])\n"
          "                assert exact_route['admission']['overrides']==expected_overrides")
    patch(BASE_SHA, configs["retry2"])
    patch(ALT_SHA, configs["fast10"])
    source = source.replace("'mix62'", "'retry2'").replace("'mix63'", "'fast10'")
    patch("C64 mixed per-instance inflight caps with a pending-first-token cap of 9",
          "C64 queue recheck at 2ms with optional fast-replica pending cap of 10")
    source = source.replace("native-mixed-", "native-queue-release-")
    source = source.replace("NATIVE_MIXED_", "NATIVE_QUEUE_RELEASE_")
    compile(source, "run_native_queue_release.py", "exec")
    with (HERE / "run_native_queue_release.py").open("x", encoding="utf-8") as output:
        output.write(source)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config", type=Path)
    cli.add_argument("--local-configs", action="store_true")
    args = cli.parse_args()
    base = args.config.read_bytes()
    if hashlib.sha256(base).hexdigest() != BASE_SHA:
        raise ValueError("mixed cap reference hash mismatch")
    hashes = {}
    for arm, change in ARMS.items():
        cfg = json.loads(base)
        cfg["routing"]["queue"]["retry_interval_ms"] = 2
        cfg["routing"]["admission"]["overrides"].update(change)
        data = (json.dumps(cfg, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
        hashes[arm] = hashlib.sha256(data).hexdigest()
        if args.local_configs:
            with (HERE / f"{arm}.json").open("xb") as output:
                output.write(data)
    if not args.local_configs:
        stage(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
