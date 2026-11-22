"""Isolate pending admission caps 10 and 11 on the actual dual-pass configuration."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE_SHA = "6956a8b3c6b6e87373ead09b559032c550b249b0eeb9f8f734e2a7a3267d55a8"
ALT_SHA = "6641b595a2bfebd47039ef3d318526a74b392fd3b013aa6f86183f71a326057d"
WEIGHTS = {"blend0": 0, "blend05": 0.05}


def stage(hashes):
    source = (HERE/"run_native_blend.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected reference fragment: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-native-blend-20261119", "routecache-c64-score90-pending-20261119")
    patch("            cap=9", "            cap=int(arm.removeprefix('pending'))")
    patch("max_waiting_requests']==9", "max_waiting_requests']==int(arm.removeprefix('pending'))")
    patch(f"config['routing']['weights']['tpot']={WEIGHTS!r}[arm]", "config['routing']['weights']['tpot']=0")
    patch(f"exact_route['weights']['tpot']=={WEIGHTS!r}[arm]", "exact_route['weights']['tpot']==0")
    patch("if arm=='blend0': assert summary['queue_observation']['decode_preferences']==0",
          "assert summary['queue_observation']['decode_preferences']==0")
    patch(BASE_SHA, hashes["pending10"])
    patch(ALT_SHA, hashes["pending11"])
    source = source.replace("'blend0'", "'pending10'").replace("'blend05'", "'pending11'")
    patch("C64 native decode weights 0 and 0.05 with C16 per replica and pending 9",
          "C64 pending limits 10 and 11 with the fixed 0.90 score gate")
    source = source.replace("native-blend-", "native-score90-pending-")
    source = source.replace("NATIVE_BLEND_", "NATIVE_SCORE90_PENDING_")
    compile(source, "run_score90_pending.py", "exec")
    with (HERE/"run_score90_pending.py").open("x", encoding="utf-8") as out:
        out.write(source)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config", type=Path)
    cli.add_argument("--local-configs", action="store_true")
    args = cli.parse_args()
    data = args.config.read_bytes()
    if hashlib.sha256(data).hexdigest() != BASE_SHA:
        raise ValueError("the previously passing configuration is not the same")
    hashes = {}
    for cap in (10, 11):
        cfg = json.loads(data)
        cfg["routing"]["admission"]["default"]["max_waiting_requests"] = cap
        encoded = (json.dumps(cfg, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
        hashes[f"pending{cap}"] = hashlib.sha256(encoded).hexdigest()
        if args.local_configs:
            with (HERE/f"pending{cap}-score90.json").open("xb") as stream:
                stream.write(encoded)
    if not args.local_configs:
        stage(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
