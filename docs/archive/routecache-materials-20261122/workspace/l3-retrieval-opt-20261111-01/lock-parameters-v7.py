"""Freeze V7 settings and all runtime identities before reserve authoring."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def absolute(name):
    p=Path(name);return (p if p.is_absolute() else h.OUT/p).resolve()

def main():
    epoch=h.OUT/'epoch-v7';selection_path=epoch/'selected-profile.json';gate_path=epoch/'CALIBRATION-GATE.json'
    selected=read(selection_path);gate=read(gate_path);frozen=read(epoch/'SOURCE-FROZEN.json');protocol=read(epoch/'PROTOCOL.json')
    assert gate['safety_qualified'] is True and selected['options']==protocol['fixed_runtime_options']
    assert h.sha(epoch/'PROTOCOL.json')==frozen['protocol_sha256']
    assert h.sha(h.OUT/'bin/candidate-v7-gateway.exe')==selected['candidate_binary_sha256']==gate['binary_sha256']==frozen['binary_sha256']
    assert h.sha(epoch/'source-after.json')==frozen['source_inventory_sha256']
    assert not (h.OUT/'fresh-v7').exists(),'new reserve must be generated after parameter freeze'
    files={selection_path.resolve(),gate_path.resolve()}
    for item in gate['evidence_files']:
        p=absolute(item['file']);assert h.sha(p)==item['sha256'];files.add(p)
    names=['epoch-v7/PROTOCOL.json','epoch-v7/SOURCE-FROZEN.json','epoch-v7/source-before.json','epoch-v7/source-after.json',
        'epoch-v7/existing-query-hashes.json','epoch-v7/audit-scope-configs.json','epoch-v7/scope-port-plan-review.json',
        'epoch-v7/calibration-result.json','epoch-v7/awake-calibration.json','epoch-v7/dependencies-current.json',
        'epoch-v6/data-errata/receipt.json','epoch-v6/source-v6-frozen.zip','delivery-sha256-v6-diagnostic.json',
        'bin/candidate-v7-gateway.exe','opt_n11000_v4_hnsw32-points.json','opt_n11000_v4_hnsw32-import-audit.json',
        'opt_n11000_v4-import-audit.json','v4-33k/selection.json','harness.py','harness_v7.py','console_control_v5.py',
        'experiment.py','aiperf_compare.py','aiperf_v7.py','calibrate_v7.py','validate_v5_exec2.py',
        'dependencies_v7.py','integrity_reader_v5.py','measure_final_v7.py','lock_parameters_v7.py','seal_evaluation_v7.py','awake_run_v7.py',
        'report_final_v7.py','operating_calibration_v5.py','aiperf_v5.py','harness_v5.py','epoch-v7/tooling-review/receipt.json']
    files.update(absolute(name) for name in names)
    for key in ('independent_review_file','m8_inventory_file'):
        p=absolute(frozen[key]);files.add(p)
    deps=read(epoch/'dependencies-current.json');assert deps['rerank_threads']==deps['embedding_threads']==4 and deps['all_gpu_layers']==0
    folder=absolute(deps['folder']);assert folder.is_relative_to(epoch.resolve()) and not (folder/'stop.json').exists()
    files.update([folder/'commands.json',folder/'started.json',folder/'ready.json'])
    for item in read(folder/'commands.json'):
        command=item['command'];files.add(absolute(command[0]))
        if '-m' in command:files.add(absolute(command[command.index('-m')+1]))
    import aiperf_compare as runner
    files.add(runner.AIPERF.resolve());files.add(runner.MOCK.resolve())
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),parameters_final=True,
        future_generation_state='NOT_GENERATED',future_query_contents_parsed_by_optimizer=0,
        input_sha256={str(p):h.sha(p) for p in sorted(files)},
        scope='Fixed V7 reader/profile after exposed regression only. New reserve must be independent and not used for tuning; V5/V6 failures remain sealed.')
    with (epoch/'PARAMETERS-LOCK.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(locked_files=len(files),calibration_target_reached=gate['target_reached'])))

if __name__=='__main__':main()
