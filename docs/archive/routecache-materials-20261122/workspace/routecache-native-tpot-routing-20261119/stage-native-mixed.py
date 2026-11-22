"""Freeze per-GPU caps based on the reconciled pair with uniform total limit 16."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
RESTRICT = {"mix62": ("gpu1", "gpu2"), "mix63": ("gpu2",)}
UNIFORM15_SHA = "2e2570682d44fda58da5ba494b9fb9f21140e472e73a513bbeef36514551c66e"
UNIFORM16_SHA = "51ffcfe84b3dca2275874e0619c64cb834c70f3b56d5c62d38df10ac7b5e8119"


def stage(config_hashes):
    source = (HERE / "run_native_total_narrow.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected fixture anchor: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-total-narrow-20261119", "routecache-c64-native-mixed-20261119")
    patch("config['routing']['max_concurrency_per_instance']=int(arm.removeprefix('live'))",
          "config['routing']['max_concurrency_per_instance']=16")
    patch("            cap=9", f"            cap=9\n            restricted={RESTRICT!r}[arm]")
    patch("'default':{'max_waiting_requests':cap}}",
          "'default':{'max_waiting_requests':cap},"
          "'overrides':{node:{'max_inflight_requests':15} for node in restricted}}")
    patch("assert exact_route['max_concurrency_per_instance']==int(arm.removeprefix('live'))",
          "assert exact_route['max_concurrency_per_instance']==16\n"
          f"                assert exact_route['admission']['overrides']=="
          "{node:{'max_inflight_requests':15} for node in " + repr(RESTRICT) + "[arm]}")
    patch(UNIFORM15_SHA, config_hashes["mix62"])
    patch(UNIFORM16_SHA, config_hashes["mix63"])
    source = source.replace("'live15'", "'mix62'").replace("'live16'", "'mix63'")
    patch("C64 total-inflight limits 15 and 16 with a pending-first-token cap of 9",
          "C64 mixed per-instance inflight caps with a pending-first-token cap of 9")
    source = source.replace("native-total-narrow-", "native-mixed-")
    source = source.replace("NATIVE_TOTAL_NARROW_", "NATIVE_MIXED_")
    compile(source, "run_native_mixed.py", "exec")
    with (HERE / "run_native_mixed.py").open("x", encoding="utf-8") as output:
        output.write(source)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--local-configs", action="store_true")
    args = parser.parse_args()
    base = args.config.read_bytes()
    if hashlib.sha256(base).hexdigest() != UNIFORM16_SHA:
        raise ValueError("reference does not match the 16-inflight, 9-pending window")
    config = json.loads(base)
    hashes = {}
    for arm, restricted in RESTRICT.items():
        config["routing"]["admission"]["overrides"] = {
            node: {"max_inflight_requests": 15} for node in restricted
        }
        data = (json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
        hashes[arm] = hashlib.sha256(data).hexdigest()
        if args.local_configs:
            with (HERE / f"{arm}_pending9.json").open("xb") as output:
                output.write(data)
    if not args.local_configs:
        stage(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
