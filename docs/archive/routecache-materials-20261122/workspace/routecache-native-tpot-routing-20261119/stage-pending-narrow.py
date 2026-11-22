"""Freeze the adjacent max-waiting settings on the validated admission fixture."""
import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE_SHA = "cdaa4a6a5ecc0cf0aff5ebe0d815dcc1791ae9c32e244196b76f8ebc49834ec0"
CAPS = (9, 10)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def create_runner(hashes):
    source = (HERE / "run_native_admission_ab_r2.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected frozen runner anchor: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-native-admission-20261119-r2", "routecache-c64-pending-narrow-20261119")
    patch("            if arm=='total16_pending8':\n"
          "                config['routing']['admission']={'enabled':True,'fallback':'off',"
          "'default':{'max_waiting_requests':8}}",
          "            cap=int(arm.removeprefix('pending'))\n"
          "            config['routing']['admission']={'enabled':True,'fallback':'off',"
          "'default':{'max_waiting_requests':cap}}")
    patch("                if arm=='total16_pending8': assert exact_route['admission']['default']['max_waiting_requests']==8",
          "                assert exact_route['admission']['default']['max_waiting_requests']==int(arm.removeprefix('pending'))")
    patch("ede5de6c1ffcb5bcfd0f69bbc33059deee78d1e7b86e1a007c6e3291f7f17fcb", hashes["pending9"])
    patch(BASE_SHA, hashes["pending10"])
    source = source.replace("'total16'", "'pending9'").replace("'total16_pending8'", "'pending10'")
    patch("C64 origin admission and pending-first-token ablation", "C64 pending-first-token 9 and 10 on total-inflight cap 16")
    source = source.replace("native-admission-progress.safe.json", "native-pending-narrow-progress.safe.json")
    source = source.replace("native-admission-comparison.safe.json", "native-pending-narrow-comparison.safe.json")
    source = source.replace("NATIVE_ADMISSION_", "NATIVE_PENDING_NARROW_")
    compile(source, "run_native_pending_narrow.py", "exec")
    with (HERE / "run_native_pending_narrow.py").open("x", encoding="utf-8") as output:
        output.write(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_config", type=Path)
    parser.add_argument("--local-configs", action="store_true")
    args = parser.parse_args()
    raw = args.base_config.read_bytes()
    if digest(raw) != BASE_SHA:
        raise ValueError("eight-pending reference configuration hash mismatch")
    config = json.loads(raw)
    hashes = {}
    for cap in CAPS:
        config["routing"]["admission"]["default"]["max_waiting_requests"] = cap
        data = (json.dumps(config, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
        key = f"pending{cap}"
        hashes[key] = digest(data)
        if args.local_configs:
            with (HERE / f"{key}.json").open("xb") as output:
                output.write(data)
    if not args.local_configs:
        create_runner(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
