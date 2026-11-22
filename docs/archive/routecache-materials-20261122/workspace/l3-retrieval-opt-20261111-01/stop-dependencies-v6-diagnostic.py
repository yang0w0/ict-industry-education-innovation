"""Stop only the controller named by the owned UTF-8 receipt."""
import argparse
import datetime as dt
import json
from pathlib import Path
import harness as h

parser=argparse.ArgumentParser();parser.add_argument('--threads',type=int,choices=[4,8],required=True)
args=parser.parse_args()
receipt=json.loads((h.OUT/'epoch-v6-diagnostic/dependencies-current.json').read_text(encoding='utf-8'))
folder=Path(receipt['folder']).resolve();parent=(h.OUT/'epoch-v6-diagnostic').resolve()
assert receipt['rerank_threads']==args.threads and folder.is_relative_to(parent)
assert folder.name.startswith(f'dependencies-t{args.threads}-')
assert receipt['stop_file']==str(folder/'stop.json')
with (folder/'stop.json').open('x',encoding='utf-8') as stream:
    json.dump(dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),reason='Owned controller phase complete'),stream)
print(json.dumps(dict(stop_file=str(folder/'stop.json'))))
