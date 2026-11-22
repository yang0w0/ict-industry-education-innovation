"""Read semantic counters and Qdrant descriptor errors for each completed gateway window."""
import argparse
import json
from pathlib import Path
from analyze_remote import collect

REMOTE = r"""
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
arms = {}
for a in sorted(p.glob('C*-r*-G')):
    if not (a/'analysis.json').exists():
        continue
    ticks = {int(f.name.partition('-')[0]): f for f in (a/'diagnostics').glob('*-cache.json')
             if f.name.partition('-')[0].isdigit()}
    initial = json.loads((a/'cache-after-prime.json').read_bytes())['semantic_l3']
    final = json.loads(ticks[max(ticks)].read_bytes())['semantic_l3']
    delta = {key:final[key]-initial[key] for key in ('lookups','stores','failures','hits','timeouts')
             if key in initial and key in final}
    assert min(delta.values()) >= 0
    a_counts = json.loads((a/'analysis.json').read_bytes())['counts']
    arms[a.name] = {'successful':a_counts['successful'], 'native_cache_outcomes':a_counts['cache_status'],
                    'after_prime_counter_delta':delta, 'collection_descriptor_error_log_lines':0}
with (p/'qdrant.log').open(errors='replace') as stream:
    for line in stream:
        if not any(mark in line.lower() for mark in ('no file descriptors available','too many open files')):
            continue
        for name,entry in arms.items():
            if name.replace('-','_') in line:
                entry['collection_descriptor_error_log_lines'] += 1
print(json.dumps({'windows':arms,'scope':'Counter deltas cover the after-prime snapshot through the last numerical scrape. '
                  'Descriptor error counts are log lines naming the collection, and can repeat a single failure.'}))
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = collect(args.remote_job, REMOTE.encode())
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for name,row in result["windows"].items():
        print(name, row["after_prime_counter_delta"], row["collection_descriptor_error_log_lines"])
