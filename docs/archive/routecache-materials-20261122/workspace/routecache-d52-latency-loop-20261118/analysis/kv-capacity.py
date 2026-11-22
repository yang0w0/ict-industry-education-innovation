"""Measure running requests, capacity waits and KV occupancy in completed D52 windows."""
import argparse
import json
from pathlib import Path

from analyze_remote import collect


REMOTE = r"""
import json, pathlib, re, statistics, sys
root = pathlib.Path(sys.argv[1])
ports = (19011, 19012, 19013, 19014)
def reading(path):
    result = {}
    for line in path.read_text().splitlines():
        if not line.startswith('vllm:'):
            continue
        series, value = line.rsplit(' ', 1)
        key = series[5:].partition('{')[0]
        if key == 'num_requests_waiting_by_reason':
            label = re.search(r'reason="([^"]+)"', series)
            if label is None:
                continue
            key = label.group(1)
        if key in ('capacity', 'deferred', 'num_requests_running', 'kv_cache_usage_perc'):
            assert key not in result
            result[key] = float(value)
    assert set(result) == {'capacity','deferred','num_requests_running','kv_cache_usage_perc'}
    assert 0 <= result['kv_cache_usage_perc'] <= 1
    return result
startup = {}
for port in ports:
    lines = (root/f'vllm-{port}.log').read_text(errors='replace')
    matches = re.findall(r'Available KV cache memory:\s*([0-9.]+) GiB', lines)
    assert len(matches) == 1
    startup[port] = float(matches[0])
windows = {}
for arm in sorted(root.glob('C*-r*-*')):
    if not (arm/'analysis.json').is_file():
        continue
    times = [(v['start_ns'],v['end_ns']) for v in map(json.loads,(arm/'requests-audited.jsonl').open())]
    start, end = min(a for a,b in times)/1e6, max(b for a,b in times if b)/1e6
    prom = arm/'prometheus'
    ticks = sorted(int(f.name.partition('-')[0]) for f in prom.glob('*-19011.prom')
                   if f.name.partition('-')[0].isdigit() and start <= int(f.name.partition('-')[0]) <= end)
    frames = [{port:reading(prom/f'{t}-{port}.prom') for port in ports} for t in ticks
              if all((prom/f'{t}-{port}.prom').is_file() for port in ports)]
    assert frames
    per_port = {}
    for port in ports:
        observations = [frame[port] for frame in frames]
        waiting = [r['kv_cache_usage_perc'] for r in observations if r['capacity'] > 0]
        per_port[port] = {'running_max':int(max(r['num_requests_running'] for r in observations)),
            'capacity_wait_max':int(max(r['capacity'] for r in observations)),
            'deferred_max':int(max(r['deferred'] for r in observations)),
            'samples_with_capacity_wait':len(waiting),
            'kv_usage_median_when_waiting':statistics.median(waiting) if waiting else None}
    running = [sum(frame[port]['num_requests_running'] for port in ports) for frame in frames]
    capacity = [sum(frame[port]['capacity'] for port in ports) for frame in frames]
    windows[arm.name] = {'matched_frames':len(frames),'observed_primary_port_frames':len(ticks),
        'running_max_combined':int(max(running)), 'running_mean_combined':statistics.mean(running),
        'capacity_wait_mean_combined':statistics.mean(capacity), 'ports':per_port}
print(json.dumps({'startup_available_kv_gib':startup,'windows':windows,
                  'scope':'Four-port samples inside the native issue-to-drain interval. Waiting reason and KV usage are contemporaneous gauges.'}))
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = collect(args.remote_job, REMOTE.encode())
    args.output.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print({name:(v["running_max_combined"],round(v["capacity_wait_mean_combined"],2))
           for name,v in data["windows"].items()})
