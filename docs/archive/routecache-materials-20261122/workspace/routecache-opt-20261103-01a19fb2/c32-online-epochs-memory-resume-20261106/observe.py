"""One bounded read-only memory observation; no inventory, service or load calls."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, sys, time
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
THRESHOLD = 14495514624
LIMIT = 600
INTERVAL = 5

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def identity(p):
    p = Path(p)
    with p.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    return dict(path=str(p), bytes=p.stat().st_size, sha256=digest)

def save_new(p, value):
    with p.open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n'); f.flush(); os.fsync(f.fileno())

def main():
    authorization = read(HERE / 'AUTHORIZATION.json')
    assert authorization['observation_attempts'] == 1
    assert authorization['observation_maximum_seconds'] == LIMIT
    assert authorization['observation_interval_seconds'] == INTERVAL
    assert authorization['recovery_required_bytes'] == THRESHOLD
    preflight = read(HERE / 'identity-preflight.json')
    assert preflight['passed'] is True, 'Identity/budget preflight must pass first'
    assert not (HERE / 'memory-observation.json').exists()
    marker = HERE / 'observation-started.json'
    save_new(marker, dict(observation_attempt=1, pid=os.getpid(), create_time=psutil.Process().create_time(),
        at_utc=datetime.now(timezone.utc).isoformat(), authorization=identity(HERE / 'AUTHORIZATION.json'),
        identity_preflight=identity(HERE / 'identity-preflight.json'), observer=identity(__file__)))
    samples = []
    started = time.monotonic()
    recovered = False
    print(json.dumps(dict(state='observing',maximum_seconds=LIMIT,interval_seconds=INTERVAL,required_bytes=THRESHOLD)), flush=True)
    with (HERE / 'observations.jsonl').open('x', encoding='utf-8') as stream:
        index = 0
        while True:
            due = started + index * INTERVAL
            remaining = due - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            elapsed = time.monotonic() - started
            if elapsed > LIMIT:
                break
            available = psutil.virtual_memory().available
            sample = dict(index=index, at_utc=datetime.now(timezone.utc).isoformat(),
                          elapsed_seconds=elapsed, available_bytes=available)
            stream.write(json.dumps(sample, separators=(',', ':')) + '\n')
            stream.flush(); os.fsync(stream.fileno()); samples.append(sample)
            if available >= THRESHOLD:
                recovered = True
                break
            index += 1
            if index * INTERVAL > LIMIT:
                break
    elapsed = time.monotonic() - started
    summary = dict(passed=True, recovered=recovered, observation_attempt=1, maximum_seconds=LIMIT,
        limit_seconds=LIMIT, interval_seconds=INTERVAL, required_bytes=THRESHOLD,
        elapsed_seconds=elapsed, duration_seconds=elapsed, observations_count=len(samples), samples=samples,
        first_available_bytes=samples[0]['available_bytes'], last_available_bytes=samples[-1]['available_bytes'],
        peak_available_bytes=max(s['available_bytes'] for s in samples),
        observations_file=identity(HERE / 'observations.jsonl'),
        state='RECOVERED' if recovered else 'TIMEOUT',
        note='Read-only system available-memory samples only; no formal inventory, admission, load or accounting. Observation cannot replace the frozen admission gates.')
    save_new(HERE / 'memory-observation.json', summary)
    print(json.dumps({k:summary[k] for k in ('state','elapsed_seconds','observations_count','first_available_bytes','last_available_bytes','peak_available_bytes')}), flush=True)

if __name__ == '__main__':
    main()
