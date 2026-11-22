"""Independent, offline SSE/GT recomputation after the native window closes."""
import hashlib
import json
import math
import statistics
from pathlib import Path

TEAM = Path(__file__).resolve().parent.parent
ROOT = TEAM / 'member-validation/round08-projection-reuse-native'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def percentile(values, p):
    values = sorted(values)
    at = (len(values) - 1) * p
    lo = math.floor(at)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (at - lo)


def main():
    result = read(ROOT / 'native-result.json')
    assert result['arms'], 'No scored arms; inspect the retained functional/intake failure.'
    assert read(ROOT / 'window-return.json')['all_ports_free']
    pins = read(TEAM / 'member-validation/int4-b-dg-round04/intake.json')['pins']
    assets = {}
    for name in ('inputs.jsonl', 'labels.jsonl'):
        path = next(Path(p) for p in pins if Path(p).name == name)
        assert digest(path) == pins[str(path)]
        assets[name] = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    output = {'status': 'PASS_RAW_SSE_GT_METRICS', 'arms': {}, 'failures': []}
    for arm in result['arms']:
        name = arm['arm']
        root = ROOT / name / 'G'
        rows = [json.loads(line) for line in (root / 'raw/requests.jsonl').read_text(encoding='utf-8').splitlines()]
        ttfts, tpots, origins, bad = [], [], [], []
        for row in rows:
            seq = row['sequence']
            label = assets['labels.jsonl'][seq]
            expected = assets['inputs.jsonl'][seq]['payload']
            if row['sent_payload'] != expected or row['cohort'] != label['cohort']:
                bad.append([seq, 'input_or_cohort'])
            content, times, done, finish, units = [], [], False, False, None
            for packet in row['packets']:
                for line in packet['line'].splitlines():
                    if not line.startswith('data:'):
                        continue
                    value = line[5:].strip()
                    if value == '[DONE]':
                        done = True
                        continue
                    event = json.loads(value)
                    if isinstance(event.get('usage'), dict):
                        units = event['usage'].get('completion_tokens', units)
                    for choice in event.get('choices', []):
                        finish = finish or bool(choice.get('finish_reason'))
                        text = choice.get('delta', {}).get('content')
                        if text:
                            content.append(text)
                            times.append(packet['perf_ns'])
            answer = ''.join(content)
            valid = row['http_status'] == 200 and done and finish and bool(times)
            if row['reused']:
                valid = valid and label['cohort'] == 'REPEAT' and answer == label['expected_answer']
            else:
                valid = valid and answer == 'x' * 128 and len(content) == units == 128
            if not valid:
                bad.append([seq, 'quality'])
                continue
            ttft = (times[0] - row['start_perf_ns']) / 1e6
            tpot = (times[-1] - times[0]) / 1e6 / (len(times) - 1) if len(times) > 1 else 0
            if abs(ttft - row['TTFT_ms']) > 1e-8 or abs(tpot - row['TPOT_ms']) > 1e-8:
                bad.append([seq, 'raw_metric'])
            ttfts.append(ttft)
            tpots.append(tpot)
            if not row['reused']:
                origins.append(tpot)
        assert sorted(r['sequence'] for r in rows) == list(range(len(rows)))
        assert len(read(root / 'raw/primes.json')) == 4
        metrics = {'n': len(rows), 'P99_ms': percentile(ttfts, .99), 'all_TPOT_ms': statistics.mean(tpots),
                   'origin_TPOT_ms': statistics.mean(origins), 'origin_ITL_ms': statistics.mean(origins),
                   'correct_reuse': sum(r['reused'] for r in rows), 'first32': sum(r['sequence'] < 32 for r in rows),
                   'raw_sha256': digest(root / 'raw/requests.jsonl'), 'failures': bad}
        assert len(rows) == arm['n']
        assert abs(metrics['P99_ms'] - arm['TTFT_ms']['p99']) < 1e-8
        assert abs(metrics['all_TPOT_ms'] - arm['all_request_TPOT_ms']['mean']) < 1e-8
        output['arms'][name] = metrics
        output['failures'].extend([[name, *failure] for failure in bad])
    if output['failures']:
        output['status'] = 'HOLD'
    output['scope'] = 'Independent SSE, exact frozen input/GT and TTFT/TPOT; reported RPS/closure and full manifests require separate review. Engineering only; realGPU NOT_RUN/formal_pairs0.'
    path = TEAM / 'integration/round08-raw-recomputed.json'
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(output, ensure_ascii=False))


if __name__ == '__main__':
    main()
