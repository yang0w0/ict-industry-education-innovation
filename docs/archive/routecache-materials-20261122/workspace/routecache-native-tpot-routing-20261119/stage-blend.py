"""Test a small native TPOT weight on the validated low-tail admission settings."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
NINE_SHA = "51ffcfe84b3dca2275874e0619c64cb834c70f3b56d5c62d38df10ac7b5e8119"
TEN_SHA = "22e9c14d1c87bc664b4de889a83926b617017f73debd7c8ba700b4358f4beca9"
ARMS = {"blend0": 0, "blend05": 0.05}
RESTORE_SHA = "de042baf073513aa3d4b6744ce9bc1237bc35face53a2a50acb36212d6315e95"


def stage(expected):
    source = (HERE/"run_native_pending_narrow.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected reference fixture fragment: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-pending-narrow-20261119", "routecache-c64-native-blend-20261119")
    patch("native=base.read(HERE/'gpu0-comparison.safe.json')",
          "native=base.read(HERE/'gpu0-sync-comparison.safe.json')")
    patch("receipt=base.read(HERE/'gpu0-rollback-receipt.safe.json')",
          "receipt_path=HERE/'gpu0-sync-rollback-receipt.safe.json'\n"
          f"    assert base.digest(receipt_path)=={RESTORE_SHA!r}\n"
          "    receipt=base.read(receipt_path)")
    patch("            cap=int(arm.removeprefix('pending'))", "            cap=9")
    patch("max_waiting_requests']==int(arm.removeprefix('pending'))", "max_waiting_requests']==9")
    patch("            config['routing']['weights']['tpot']=0",
          "            config['cache']['l3']['score']['threshold']=0.90\n"
          f"            config['routing']['weights']['tpot']={ARMS!r}[arm]")
    patch("                assert summary['queue_observation']['decode_preferences']==0",
          "                if arm=='blend0': assert summary['queue_observation']['decode_preferences']==0")
    patch("assert exact_route['weights']['tpot']==0 and exact_route['queue']['enabled']",
          f"assert exact_route['weights']['tpot']=={ARMS!r}[arm] and exact_route['queue']['enabled']\n"
          "                assert effective['score']['threshold']==0.90\n"
          "                evidence['configurations'][arm]['effective_l3_score']=effective['score']")
    patch(NINE_SHA, expected["blend0"])
    patch(TEN_SHA, expected["blend05"])
    source = source.replace("'pending9'", "'blend0'").replace("'pending10'", "'blend05'")
    patch("C64 pending-first-token 9 and 10 on total-inflight cap 16",
          "C64 native decode weights 0 and 0.05 with C16 per replica and pending 9")
    source = source.replace("native-pending-narrow-", "native-blend-")
    source = source.replace("NATIVE_PENDING_NARROW_", "NATIVE_BLEND_")
    compile(source, "run_native_blend.py", "exec")
    with (HERE/"run_native_blend.py").open("x", encoding="utf-8") as out:
        out.write(source)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config", type=Path)
    cli.add_argument("--local-configs", action="store_true")
    args = cli.parse_args()
    data = args.config.read_bytes()
    if hashlib.sha256(data).hexdigest() != NINE_SHA:
        raise ValueError("reference threshold-nine configuration differs")
    hashes = {}
    for arm, weight in ARMS.items():
        config = json.loads(data)
        config["cache"]["l3"]["score"]["threshold"] = 0.90
        config["routing"]["weights"]["tpot"] = weight
        encoded = (json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
        hashes[arm] = hashlib.sha256(encoded).hexdigest()
        if args.local_configs:
            with (HERE/f"{arm}.json").open("xb") as out:
                out.write(encoded)
    if not args.local_configs:
        stage(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
