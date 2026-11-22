"""Measure Qdrant wire and server phases under the frozen C64 load."""

import json
from pathlib import Path
import sys
import time

from trial_model_admission import Trial, tune


def summarize_vector(trial, label):
    folder = trial.work / next(arm['folder'] for arm in trial.state['arms'] if arm['name'] == label)
    rows = []
    with (folder/'gateway.log').open(encoding='utf-8') as log:
        for line in log:
            if not line.startswith('{'):
                continue
            item = json.loads(line)
            if item.get('msg') != 'request':
                continue
            observation = (item.get('semantic_observation') or {}).get('vector', {})
            wire = observation.get('qdrant')
            if wire and observation.get('mode') == 'new' and observation.get('status') == 'completed':
                rows.append((observation['work_ns'], wire))
    assert rows, 'missing complete vector RPC observations'

    def describe(samples):
        def values(field, multiplier):
            return (w[field]*multiplier for _,w in samples if type(w.get(field)) is int)

        stats = trial.analysis.stats
        times = {field.replace('_ns','_ms'):stats(values(field,1e-6))
                 for field in ('headers_ns','read_ns','decode_ns','server_ns')}
        return {**times, 'n':len(samples), 'work_ms':stats(t*1e-6 for t,_ in samples),
                'response_kib':stats(values('response_bytes',1/1024)),
                'transport_decoded':sum(w.get('transport_decoded') is True for _,w in samples),
                'chunked':sum(w.get('chunked') is True for _,w in samples),
                'headers_less_server_ms':stats((w['headers_ns']-w['server_ns'])*1e-6
                                                for _,w in samples if w.get('server_ns') is not None)}

    result = {'all':describe(rows), 'under_40ms':describe([(t,w) for t,w in rows if t < 40_000_000]),
              'at_least_40ms':describe([(t,w) for t,w in rows if t >= 40_000_000])}
    trial.suite.save(trial.out/'live-vector.safe.json', result)


def main(out,binary):
    assert out.parent == Path('/dev/shm') and out.name == 'routecache-decision50-6edb-vector-live'
    trial = Trial(out)
    trial.state['arm_binary_sha256'] = {}
    try:
        with trial.base.job_lock():
            trial.state.update(status='running', diagnostic_only=True)
            trial.publish()
            trial.arm('vector-live',120,binary)
        summarize_vector(trial,'vector-live')
        trial.state.update(status='finished',finished_unix=time.time())
        trial.publish()
        print('LIVE_VECTOR_TRACED',flush=True)
    except BaseException as exc:
        trial.state.update(status='failed',failure_type=type(exc).__name__,finished_unix=time.time())
        trial.publish()
        raise


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True))
