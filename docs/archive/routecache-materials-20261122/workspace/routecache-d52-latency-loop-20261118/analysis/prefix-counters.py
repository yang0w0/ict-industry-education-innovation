"""Read model-reported prefix-cache counters across complete D52 windows."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys


def summarize(root):
    result = {}
    settings = set()
    keys = {"prefix_cache_queries_total", "prefix_cache_hits_total", "prompt_tokens_cached_total"}

    def frame(paths):
        totals = Counter()
        for path in paths:
            seen = set()
            for line in path.read_text().splitlines():
                name = line.partition("{")[0].removeprefix("vllm:")
                if name in keys:
                    totals[name] += int(float(line.rsplit(" ", 1)[-1]))
                    seen.add(name)
                if name == "cache_config_info":
                    fields = re.findall(r'(?:[{,])(block_size|mamba_block_size|enable_prefix_caching|mamba_cache_mode|cache_dtype)="([^"]+)"', line)
                    settings.add(tuple(sorted(fields)))
            assert seen == keys
        return totals

    for arm in sorted(root.glob("C*-r*-?")):
        file = arm / "analysis.json"
        if not file.is_file():
            continue
        rows = [json.loads(line) for line in (arm / "requests-audited.jsonl").read_text().splitlines()]
        first = min(r["start_ns"] for r in rows) / 1e6
        last = max(r["end_ns"] for r in rows) / 1e6
        ticks = defaultdict(list)
        for path in (arm / "prometheus").glob("*.prom"):
            ts, _, port = path.stem.partition("-")
            if ts.isdecimal() and port in {"19011","19012","19013","19014"}:
                ticks[int(ts)].append(path)
        full = sorted(ts for ts, paths in ticks.items() if len(paths) == 4)
        before_ts = max(ts for ts in full if ts < first)
        after_ts = max(full)
        assert after_ts >= last
        a, b = frame(ticks[before_ts]), frame(ticks[after_ts])
        token = sorted(r["input_tokens"] for r in rows if r["ok"] and r["cache_status"] not in ("HIT","MERGED"))
        result[arm.name] = {"origin_count": len(token), "median_prompt_tokens": token[len(token)//2],
                            "max_prompt_tokens": max(token), "counters": {k:b[k]-a[k] for k in sorted(keys)}}
    assert len(settings) == 1
    return {"engine_cache_config": dict(settings.pop()), "arms": result}


def main():
    from analyze_remote import collect
    text = Path(__file__).read_text(encoding="utf-8").split("def main():")[0]
    text += "\nprint(json.dumps(summarize(Path(sys.argv[1]))))"
    report = collect(sys.argv[1], text.encode())
    Path(sys.argv[2]).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report["engine_cache_config"], "arms:", len(report["arms"]))


if __name__ == "__main__":
    main()
