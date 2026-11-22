"""Stage two queue and admission configurations on the verified test fixture."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
CONTROL_SHA = "95478243754b9939360388a07c5d9a531ad75e4fe5565aa5efc0457126c33467"
SETTINGS = ("total16", "total16_pending8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make_configs(original_controls):
    control = original_controls.read_bytes()
    if digest(control) != CONTROL_SHA:
        raise ValueError("control configuration hash mismatch")
    configs = {}
    for arm in SETTINGS:
        cfg = deepcopy(json.loads(control))
        routing = cfg["routing"]
        routing["max_concurrency_per_instance"] = 16
        routing["queue"].update(enabled=True, max_wait_ms=2000, retry_interval_ms=10)
        if arm == "total16_pending8":
            routing["admission"] = {"enabled": True, "fallback": "off",
                                    "default": {"max_waiting_requests": 8}}
        configs[arm] = (json.dumps(cfg, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    return configs


def stage_runner(config_hashes):
    source = (HERE / "run_native_tpot_ab.py").read_text(encoding="utf-8")
    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected fixture anchor: " + old)
        source = source.replace(old, new, 1)

    patch("b.root/'routecache-native-tpot-ab-20261119'", "b.root/'routecache-c64-native-admission-20261119-r2'")
    patch("            config['routing']['weights']['tpot']=0.15 if arm=='decode' else 0",
          "            config['routing']['weights']['tpot']=0\n"
          "            config['routing']['max_concurrency_per_instance']=16\n"
          "            config['routing']['queue'].update(enabled=True,max_wait_ms=2000,retry_interval_ms=10)\n"
          "            if arm=='decode':\n"
          "                config['routing']['admission']={'enabled':True,'fallback':'off',"
          "'default':{'max_waiting_requests':8}}")
    patch("'95478243754b9939360388a07c5d9a531ad75e4fe5565aa5efc0457126c33467'",
          repr(config_hashes["total16"]))
    patch("'a794868f7de50665f62325386a904d55c605b24036c4902ba93e8e9107329b93'",
          repr(config_hashes["total16_pending8"]))
    patch("    seen, count = set(), 0",
          "    seen, count, waits, redispatch = set(), 0, [], []")
    markers = [line for line in source.splitlines()
               if line.strip().startswith("count +=") and "first_token_decode_preferred=true" in line]
    if len(markers) != 1:
        raise ValueError("missing unique native decode marker counter")
    patch(markers[0],
          markers[0] + '\n'
          '            if row.get("queue_reentries",0) > 0:\n'
          '                waits.append(row.get("queue_wait_ms",0))\n'
          '                redispatch.append(row.get("queue_redispatch_attempts",0))')
    patch("    return count",
          "    return {'decode_preferences':count,'entered':len(waits),"
          "'max_wait_ms':max(waits,default=0),'max_redispatch':max(redispatch,default=0)}")
    patch("summary['admitted_decode_preferences']=count_admitted_decode_preferences(folder/'G')\n"
          "                if arm=='control': assert summary['admitted_decode_preferences']==0",
          "summary['queue_observation']=count_admitted_decode_preferences(folder/'G')\n"
          "                assert summary['queue_observation']['decode_preferences']==0\n"
          "                exact_route=base.read(folder/'gateway.json')['routing']\n"
          "                assert exact_route['max_concurrency_per_instance']==16\n"
          "                assert exact_route['weights']['tpot']==0 and exact_route['queue']['enabled']\n"
          "                assert exact_route['queue']['retry_interval_ms']==10\n"
          "                if arm=='decode': assert exact_route['admission']['default']['max_waiting_requests']==8\n"
          "                evidence['configurations'][arm]['effective_routing']=exact_route")
    source = source.replace("'control'", "'total16'").replace("'decode'", "'total16_pending8'")
    patch("C64 first-token native TPOT weight ablation", "C64 origin admission and pending-first-token ablation")
    source = source.replace("native-tpot-progress.safe.json", "native-admission-progress.safe.json")
    source = source.replace("native-tpot-comparison.safe.json", "native-admission-comparison.safe.json")
    source = source.replace("NATIVE_TPOT_", "NATIVE_ADMISSION_")
    compile(source, "run_native_admission_ab_r2.py", "exec")
    with (HERE / "run_native_admission_ab_r2.py").open("x", encoding="utf-8") as output:
        output.write(source)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--control", required=True, type=Path)
    cli.add_argument("--local-configs", action="store_true")
    args = cli.parse_args()
    configs = make_configs(args.control)
    hashes = {arm: digest(data) for arm, data in configs.items()}
    if args.local_configs:
        for arm, data in configs.items():
            with (HERE / f"{arm}.json").open("xb") as output:
                output.write(data)
    else:
        stage_runner(hashes)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
