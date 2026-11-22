"""Read completed native summaries only; never issue HTTP or analyze live raw records."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
completed = []
active = []
for arm in manifest['arms']:
    folder = root / 'runs' / arm['name']
    try:
        receipt = json.loads((folder / 'receipt.json').read_text(encoding='utf-8'))
        if receipt['state'] != 'complete':
            active.append(dict(name=arm['name'], state=receipt['state']))
            continue
        native = json.loads((folder / 'aiperf/profile_export_aiperf.json').read_text(encoding='utf-8'))
    except (FileNotFoundError, json.JSONDecodeError):
        continue
    completed.append(dict(name=arm['name'], n=native['time_to_first_token']['count'],
                          p99_native_ms=round(native['time_to_first_token']['p99'], 3),
                          rps=round(native['request_throughput']['avg'], 4),
                          tpot=round(native['inter_token_latency']['avg'], 4)))
print(json.dumps(dict(complete=len(completed), planned=len(manifest['arms']),
                      last=completed[-4:], active=active), ensure_ascii=False))
