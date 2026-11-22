"""GPU gauges during native issuance. All summaries retain their sample counts."""
import argparse
import json
from pathlib import Path
from analyze_remote import collect


def summarize(root):
    from statistics import median
    metrics = ("utilization.gpu", "utilization.memory", "clocks.sm", "clocks.mem",
               "power.draw", "temperature.gpu", "memory.free")
    windows = {}
    for arm in sorted(root.glob("C*-r*-?")):
        if not (arm / "analysis.json").is_file():
            continue
        with (arm / "requests-audited.jsonl").open() as stream:
            start = min(json.loads(line)["start_ns"] for line in stream) / 1e9
        manifest = json.loads((arm / "manifest.json").read_bytes())
        stop = start + manifest["issue_seconds"]
        values = {}
        with (arm / "resources.jsonl").open() as stream:
            for line in stream:
                frame = json.loads(line)
                if not start <= frame["unix"] < stop:
                    continue
                for gpu in frame.get("gpus", []):
                    card = values.setdefault(gpu["uuid"], {metric: [] for metric in metrics})
                    for metric in metrics:
                        try:
                            card[metric].append(float(gpu[metric]))
                        except (KeyError, TypeError, ValueError):
                            continue
        def distribution(raw):
            ordered = sorted(raw)
            return ({"n": len(raw), "min": ordered[0], "median": median(raw),
                     "max": ordered[-1]} if raw else {"n": 0})
        windows[arm.name] = {uuid: {key: distribution(raw) for key, raw in card.items()}
                             for uuid, card in sorted(values.items())}
    return windows


if __name__ == "__main__":
    import inspect
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    src = ("import json,sys\nfrom pathlib import Path\n" + inspect.getsource(summarize)
           + "\nprint(json.dumps(summarize(Path(sys.argv[1])),allow_nan=False))")
    windows = collect(args.remote_job, src.encode())
    args.output.write_text(json.dumps({"windows": windows, "scope":
        "Resource samples timestamped during native issuance, excluding prime and drain. "
        "GPU and memory utilization are duty-cycle gauges. Samples cannot identify a kernel or queue."},
        indent=2), encoding="utf-8")
    print({window: [gpu["utilization.gpu"].get("median") for gpu in cards.values()]
           for window, cards in windows.items()})
