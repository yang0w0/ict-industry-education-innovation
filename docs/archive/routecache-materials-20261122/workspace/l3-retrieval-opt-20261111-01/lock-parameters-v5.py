"""Seal selected parameters before any independent V5 questions are authored."""
import datetime as dt
import argparse
import json
from pathlib import Path
import harness as h

epoch=h.OUT/'epoch-v5'
parser=argparse.ArgumentParser()
parser.add_argument('--selection',default='epoch-v5/selected-profile-operating.json')
parser.add_argument('--gate',default='epoch-v5/CALIBRATION-GATE-OPERATING.json')
args=parser.parse_args()
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def absolute(name):
    value=Path(name);return (value if value.is_absolute() else h.OUT/value).resolve()
selection_path=absolute(args.selection);gate_path=absolute(args.gate)
selection=read(selection_path);gate=read(gate_path)
assert gate['safety_qualified']
files={selection_path,gate_path}
for item in gate['evidence_files']:
    value=absolute(item['file']);assert h.sha(value)==item['sha256'];files.add(value)
for name in ['epoch-v5/selected-profile.json','epoch-v5/CALIBRATION-GATE.json','epoch-v5/SOURCE-FROZEN.json',
    'epoch-v5/source-after.json','epoch-v5/PROTOCOL.json','epoch-v5/provider-selection.json',
    'epoch-v5/provider-score-diagnostic.json','epoch-v5/dependencies-current.json','epoch-v5/TOOLING-AMENDMENT-01.json',
    'bin/candidate-v5-gateway.exe','opt_n11000_v4_hnsw32-points.json','opt_n11000_v4_hnsw32-import-audit.json',
    'opt_n11000_v4-points.json','opt_n11000_v4-import-audit.json','v4-33k/selection.json',
    'harness.py','harness_v5.py','console_control_v5.py','experiment.py','aiperf_compare.py','aiperf_v5.py',
    'calibrate_v5.py','validate_v5.py','dependencies_v5.py']:
    files.add(absolute(name))
dependencies=read(epoch/'dependencies-current.json');provider=read(epoch/'provider-selection.json')
assert dependencies['rerank_threads']==provider['rerank_threads']
folder=absolute(dependencies['folder']);assert folder.is_relative_to(epoch.resolve()) and not (folder/'stop.json').exists()
files.update([folder/'commands.json',folder/'started.json',folder/'ready.json'])
for item in read(folder/'commands.json'):
    command=item['command'];files.add(absolute(command[0]))
    if '-m' in command:files.add(absolute(command[command.index('-m')+1]))
frozen=read(epoch/'SOURCE-FROZEN.json')
assert h.sha(h.OUT/'bin/candidate-v5-gateway.exe')==selection['candidate_binary_sha256']==gate['binary_sha256']==frozen['binary_sha256']
assert h.sha(epoch/'source-after.json')==frozen['source_inventory_sha256']
value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),parameters_final=True,
    future_generation_state='NOT_GENERATED',future_query_contents_parsed_by_optimizer=0,
    input_sha256={str(path):h.sha(path) for path in sorted(files)},
    scope='Parameters locked before independent question authoring; no retuning on new outcomes. Mock-only latency/correctness scope.')
with (epoch/'PARAMETERS-LOCK.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
print(json.dumps(dict(locked_files=len(files),target_reached=gate['target_reached'])))
