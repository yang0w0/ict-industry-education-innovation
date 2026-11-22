"""Lock the qualified fixed V6 profile before independent question authoring."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def absolute(name):
    path=Path(name);return (path if path.is_absolute() else h.OUT/path).resolve()
def main():
    epoch=h.OUT/'epoch-v6';selection_path=epoch/'selected-profile.json';gate_path=epoch/'CALIBRATION-GATE.json'
    selected=read(selection_path);gate=read(gate_path);assert gate['safety_qualified']
    files={selection_path.resolve(),gate_path.resolve()}
    for item in gate['evidence_files']:
        path=absolute(item['file']);assert h.sha(path)==item['sha256'];files.add(path)
    names=['epoch-v6/PROTOCOL.json','epoch-v6/SOURCE-FROZEN.json','epoch-v6/source-before.json','epoch-v6/source-after.json',
        'epoch-v6/tooling-review/REVIEW.json','epoch-v6/data-errata/receipt.json',
        'epoch-v6/TOOLING-COMPATIBILITY-NOTE.json','awake_run_v6.py',
        'epoch-v6/V5-PRIOR-REVIEW.json','epoch-v6/dependencies-current.json','epoch-v6/existing-query-hashes.json','epoch-v5/provider-selection.json',
        'delivery-sha256-v5.json','epoch-v5/source-v5-frozen-archive.json','epoch-v5/source-v5-frozen.zip',
        'bin/candidate-v6-gateway.exe','opt_n11000_v4_hnsw32-points.json','opt_n11000_v4_hnsw32-import-audit.json',
        'opt_n11000_v4-import-audit.json','v4-33k/selection.json','harness.py','harness_v6.py','console_control_v5.py',
        'experiment.py','aiperf_compare.py','aiperf_v6.py','calibrate_v6.py','validate_v6.py',
        'dependencies_v6.py','integrity_reader_v5.py','measure_final_v6.py','lock_parameters_v6.py']
    files.update(absolute(name) for name in names)
    deps=read(epoch/'dependencies-current.json');assert deps['rerank_threads']==deps['embedding_threads']==4 and deps['all_gpu_layers']==0
    folder=absolute(deps['folder']);assert folder.is_relative_to(epoch.resolve()) and not (folder/'stop.json').exists()
    files.update([folder/'commands.json',folder/'started.json',folder/'ready.json'])
    for item in read(folder/'commands.json'):
        command=item['command'];files.add(absolute(command[0]))
        if '-m' in command:files.add(absolute(command[command.index('-m')+1]))
    import aiperf_compare as runner
    files.add(runner.AIPERF.resolve());files.add(runner.MOCK.resolve())
    frozen=read(epoch/'SOURCE-FROZEN.json')
    assert h.sha(h.OUT/'bin/candidate-v6-gateway.exe')==selected['candidate_binary_sha256']==gate['binary_sha256']==frozen['binary_sha256']
    assert h.sha(epoch/'source-after.json')==frozen['source_inventory_sha256']
    assert selected['options']==read(epoch/'PROTOCOL.json')['fixed_runtime_options']
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),parameters_final=True,
        future_generation_state='NOT_GENERATED',future_query_contents_parsed_by_optimizer=0,
        input_sha256={str(path):h.sha(path) for path in sorted(files)},
        scope='Fixed profile qualified on exposed regressions only; no retuning on fresh-v6.')
    with (epoch/'PARAMETERS-LOCK.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(locked_files=len(files),target_reached=gate['target_reached'])))

if __name__=='__main__':main()
