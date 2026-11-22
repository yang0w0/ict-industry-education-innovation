"""Run weighted routing with two hard prefill caps on the pre-wakeup gateway."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
NINE_SHA = "51ffcfe84b3dca2275874e0619c64cb834c70f3b56d5c62d38df10ac7b5e8119"
TEN_SHA = "22e9c14d1c87bc664b4de889a83926b617017f73debd7c8ba700b4358f4beca9"
CAPS = (8, 9)


def stage(expected):
    source = (HERE / "run_native_pending_narrow.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected frozen fixture anchor: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-pending-narrow-20261119", "routecache-c64-native-weighted-cap-20261119")
    patch("            config['routing']['tie_epsilon']=0.10",
          "            config['routing']['strategy']='weighted_cost'\n"
          "            config['routing']['tie_epsilon']=0.02\n"
          "            config['routing']['queue_normalize']=16\n"
          "            config['prefix']['enabled']=False")
    patch("            cap=int(arm.removeprefix('pending'))", "            cap=int(arm.removeprefix('weighted'))")
    patch("==int(arm.removeprefix('pending'))", "==int(arm.removeprefix('weighted'))")
    patch("                assert exact_route['weights']['tpot']==0 and exact_route['queue']['enabled']",
          "                assert exact_route['strategy']=='weighted_cost' and exact_route['queue_normalize']==16\n"
          "                assert exact_route['weights']['tpot']==0 and exact_route['queue']['enabled']\n"
          "                assert not base.read(folder/'gateway.json')['prefix']['enabled']")
    patch(NINE_SHA, expected["weighted8"])
    patch(TEN_SHA, expected["weighted9"])
    source = source.replace("'pending9'", "'weighted8'").replace("'pending10'", "'weighted9'")
    patch("C64 pending-first-token 9 and 10 on total-inflight cap 16",
          "C64 weighted cost under hard prefill caps 8 and 9")
    source = source.replace("native-pending-narrow-", "native-weighted-cap-")
    source = source.replace("NATIVE_PENDING_NARROW_", "NATIVE_WEIGHTED_CAP_")
    compile(source, "run_native_weighted_cap.py", "exec")
    with (HERE / "run_native_weighted_cap.py").open("x", encoding="utf-8") as out:
        out.write(source)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--local-configs", action="store_true")
    args = parser.parse_args()
    data = args.config.read_bytes()
    if hashlib.sha256(data).hexdigest() != NINE_SHA:
        raise ValueError("unrecognized reference configuration")
    hashes = {}
    for cap in CAPS:
        cfg = json.loads(data)
        cfg["routing"].update(strategy="weighted_cost", tie_epsilon=0.02, queue_normalize=16)
        cfg["prefix"]["enabled"] = False
        cfg["routing"]["admission"]["default"]["max_waiting_requests"] = cap
        arm = f"weighted{cap}"
        encoded = (json.dumps(cfg, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
        hashes[arm] = hashlib.sha256(encoded).hexdigest()
        if args.local_configs:
            with (HERE/f"{arm}.json").open("xb") as stream:
                stream.write(encoded)
    if not args.local_configs:
        stage(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
