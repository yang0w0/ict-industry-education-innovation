"""Stage the tested nine-pending configuration at two adjacent total limits."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
NINE_SHA = "51ffcfe84b3dca2275874e0619c64cb834c70f3b56d5c62d38df10ac7b5e8119"
TEN_SHA = "22e9c14d1c87bc664b4de889a83926b617017f73debd7c8ba700b4358f4beca9"


def stage(config_hashes):
    source = (HERE / "run_native_pending_narrow.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected fixture anchor: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-pending-narrow-20261119", "routecache-c64-total-narrow-20261119")
    patch("            config['routing']['max_concurrency_per_instance']=16",
          "            config['routing']['max_concurrency_per_instance']=int(arm.removeprefix('live'))")
    patch("            cap=int(arm.removeprefix('pending'))", "            cap=9")
    patch("assert exact_route['max_concurrency_per_instance']==16",
          "assert exact_route['max_concurrency_per_instance']==int(arm.removeprefix('live'))")
    patch("assert exact_route['admission']['default']['max_waiting_requests']==int(arm.removeprefix('pending'))",
          "assert exact_route['admission']['default']['max_waiting_requests']==9")
    patch(NINE_SHA, config_hashes["live15"])
    patch(TEN_SHA, config_hashes["live16"])
    source = source.replace("'pending9'", "'live15'").replace("'pending10'", "'live16'")
    patch("C64 pending-first-token 9 and 10 on total-inflight cap 16",
          "C64 total-inflight limits 15 and 16 with a pending-first-token cap of 9")
    source = source.replace("native-pending-narrow-", "native-total-narrow-")
    source = source.replace("NATIVE_PENDING_NARROW_", "NATIVE_TOTAL_NARROW_")
    compile(source, "run_native_total_narrow.py", "exec")
    with (HERE / "run_native_total_narrow.py").open("x", encoding="utf-8") as output:
        output.write(source)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--local-configs", action="store_true")
    args = parser.parse_args()
    base = args.config.read_bytes()
    if hashlib.sha256(base).hexdigest() != NINE_SHA:
        raise ValueError("reference configuration does not match the real threshold-nine window")
    config = json.loads(base)
    hashes = {}
    for limit in (15, 16):
        config["routing"]["max_concurrency_per_instance"] = limit
        data = (json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
        arm = f"live{limit}"
        hashes[arm] = hashlib.sha256(data).hexdigest()
        if args.local_configs:
            with (HERE / f"{arm}_pending9.json").open("xb") as output:
                output.write(data)
    if not args.local_configs:
        stage(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
