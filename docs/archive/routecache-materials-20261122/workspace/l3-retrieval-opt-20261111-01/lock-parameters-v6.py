"""Lock the qualified fixed V6 profile before independent question authoring."""
import datetime as dt
import copy
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def absolute(name):
    path=Path(name);return (path if path.is_absolute() else h.OUT/path).resolve()
def main():
    epoch=h.OUT/'epoch-v6';selection_path=epoch/'selected-profile-warmoff.json';gate_path=epoch/'CALIBRATION-GATE-WARMOFF.json'
    selected=read(selection_path);gate=read(gate_path);assert gate['safety_qualified']
    files={selection_path.resolve(),gate_path.resolve()}
    for item in gate['evidence_files']:
        path=absolute(item['file']);assert h.sha(path)==item['sha256'];files.add(path)
    names=['epoch-v6/PROTOCOL.json','epoch-v6/PROTOCOL-WARMOFF.json','epoch-v6/AMENDMENT-WARMOFF.json',
        'epoch-v6/SOURCE-FROZEN.json','epoch-v6/source-before.json','epoch-v6/source-after.json',
        'epoch-v6/tooling-review/REVIEW.json','epoch-v6/tooling-review-warmoff/REVIEW.json','epoch-v6/data-errata/receipt.json',
        'epoch-v6/TOOLING-COMPATIBILITY-NOTE.json','awake_run_v6.py',
        'epoch-v6/v6-cal-FAILED.json','epoch-v6/v6-cal-PROTOCOL.json','epoch-v6/v6-cal-DATA.json',
        'epoch-v6/awake-calibration-original-failed.json','epoch-v6/awake-calibration-warmoff.json','epoch-v6/calibration-console.log','epoch-v6/calibration-console-run2.log',
        'epoch-v6/V5-PRIOR-REVIEW.json','epoch-v6/dependencies-current.json','epoch-v6/existing-query-hashes.json','epoch-v5/provider-selection.json',
        'delivery-sha256-v5.json','epoch-v5/source-v5-frozen-archive.json','epoch-v5/source-v5-frozen.zip',
        'bin/candidate-v6-gateway.exe','opt_n11000_v4_hnsw32-points.json','opt_n11000_v4_hnsw32-import-audit.json',
        'opt_n11000_v4-import-audit.json','v4-33k/selection.json','harness.py','harness_v6.py','console_control_v5.py',
        'experiment.py','aiperf_compare.py','aiperf_v6.py','calibrate_v6.py','calibrate_v6_warmoff.py','validate_v6.py',
        'dependencies_v6.py','integrity_reader_v5.py','measure_final_v6.py','lock_parameters_v6.py']
    files.update(absolute(name) for name in names)
    failed_folder=epoch/'v6-cal-quality'
    files.update((failed_folder/name).resolve() for name in ('config.json','result.json','started.json','closed.json','index-ready.json','vector-warm-settled.json','gateway.log'))
    deps=read(epoch/'dependencies-current.json');assert deps['rerank_threads']==deps['embedding_threads']==4 and deps['all_gpu_layers']==0
    folder=absolute(deps['folder']);assert folder.is_relative_to(epoch.resolve()) and not (folder/'stop.json').exists()
    files.update([folder/'commands.json',folder/'started.json',folder/'ready.json'])
    for item in read(folder/'commands.json'):
        command=item['command'];files.add(absolute(command[0]))
        if '-m' in command:files.add(absolute(command[command.index('-m')+1]))
    import aiperf_compare as runner
    files.add(runner.AIPERF.resolve());files.add(runner.MOCK.resolve())
    frozen=read(epoch/'SOURCE-FROZEN.json')
    base_protocol=read(epoch/'PROTOCOL.json');child_protocol=read(epoch/'PROTOCOL-WARMOFF.json')
    expected_protocol=copy.deepcopy(base_protocol)
    assert expected_protocol['fixed_runtime_options']['disable_vector_snapshot_warm'] is False
    expected_protocol['fixed_runtime_options']['disable_vector_snapshot_warm']=True
    assert child_protocol==expected_protocol,'warmoff changes must remain exactly one preregistered option'
    assert h.sha(epoch/'PROTOCOL.json')==frozen['protocol_sha256'],'base protocol changed after source freeze'
    assert h.sha(h.OUT/'bin/candidate-v6-gateway.exe')==selected['candidate_binary_sha256']==gate['binary_sha256']==frozen['binary_sha256']
    assert h.sha(epoch/'source-after.json')==frozen['source_inventory_sha256']
    assert selected['options']==child_protocol['fixed_runtime_options']
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),parameters_final=True,
        future_generation_state='NOT_GENERATED',future_query_contents_parsed_by_optimizer=0,
        input_sha256={str(path):h.sha(path) for path in sorted(files)},
        scope='One-flag warmoff child profile qualified on exposed regressions only; original warm-on qualification failed and remains retained. No causal or latency-benefit proof; no retuning on fresh-v6.')
    with (epoch/'PARAMETERS-LOCK.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(locked_files=len(files),target_reached=gate['target_reached'])))

if __name__=='__main__':main()
