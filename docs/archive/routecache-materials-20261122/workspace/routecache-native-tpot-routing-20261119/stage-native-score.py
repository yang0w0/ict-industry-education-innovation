"""Screen a small semantic score change against the current mixed-cap fixture."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
MIX_SHA = "886e86da46625d0932a9fa76d939359b8cdeae284e206e8598db7a99d2f5a1c1"
OTHER_SHA = "3e64a6a2bd962d518e56df4185c489a31e0dec54240bd969bb9d176e6a54bae2"
RESTRICT = {"mix62": ("gpu1", "gpu2"), "mix63": ("gpu2",)}
ARMS = {"score92": 0.92, "score90": 0.90}
RESTORE_RECEIPT_SHA = "de042baf073513aa3d4b6744ce9bc1237bc35face53a2a50acb36212d6315e95"


def stage(configs):
    source = (HERE/"run_native_mixed.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("upstream fixture text changed: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-native-mixed-20261119", "routecache-c64-native-score-20261119")
    patch("native=base.read(HERE/'gpu0-comparison.safe.json')",
          "native=base.read(HERE/'gpu0-sync-comparison.safe.json')")
    patch("receipt=base.read(HERE/'gpu0-rollback-receipt.safe.json')",
          "receipt_path=HERE/'gpu0-sync-rollback-receipt.safe.json'\n"
          f"    assert base.digest(receipt_path)=={RESTORE_RECEIPT_SHA!r}\n"
          "    receipt=base.read(receipt_path)")
    patch(f"            restricted={RESTRICT!r}[arm]", "            restricted=('gpu1','gpu2')")
    patch("                assert exact_route['admission']['overrides']=="
          "{node:{'max_inflight_requests':15} for node in " + repr(RESTRICT) + "[arm]}",
          "                assert exact_route['admission']['overrides']=="
          "{node:{'max_inflight_requests':15} for node in ('gpu1','gpu2')}")
    patch("            base.save(file,config)",
          f"            config['cache']['l3']['score']['threshold']={ARMS!r}[arm]\n"
          "            base.save(file,config)")
    patch("                for key,value in treatment[arm].items(): assert effective[key]==value",
          "                for key,value in treatment[arm].items(): assert effective[key]==value\n"
          f"                assert effective['score']['threshold']=={ARMS!r}[arm]\n"
          "                evidence['configurations'][arm]['effective_l3_score']=effective['score']")
    patch(MIX_SHA, configs["score92"])
    patch(OTHER_SHA, configs["score90"])
    source = source.replace("'mix62'", "'score92'").replace("'mix63'", "'score90'")
    patch("C64 mixed per-instance inflight caps with a pending-first-token cap of 9",
          "C64 semantic score threshold 0.92 versus 0.90 with all other gates fixed")
    source = source.replace("native-mixed-", "native-score-")
    source = source.replace("NATIVE_MIXED_", "NATIVE_SCORE_")
    compile(source, "run_native_score.py", "exec")
    with (HERE/"run_native_score.py").open("x", encoding="utf-8") as stream:
        stream.write(source)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--local-configs", action="store_true")
    args = parser.parse_args()
    base = args.config.read_bytes()
    if hashlib.sha256(base).hexdigest() != MIX_SHA:
        raise ValueError("mixed-cap reference configuration mismatch")
    hashes = {}
    for arm, threshold in ARMS.items():
        config = json.loads(base)
        config["cache"]["l3"]["score"]["threshold"] = threshold
        data = (json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
        hashes[arm] = hashlib.sha256(data).hexdigest()
        if args.local_configs:
            with (HERE/f"{arm}.json").open("xb") as out:
                out.write(data)
    if not args.local_configs:
        stage(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
