"""Run the final sealed reserve, then the two authorized one-minute AIPerf arms."""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
import harness as h

def require(value,message):
    if not value:raise RuntimeError(message)

def write_new(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)

def check_aiperf_pair(summary,execution,receipts,exports):
    require(execution.get('state')=='PASS' and execution.get('all_checks_pass') is True,'AIPerf execution did not finish PASS')
    require(summary.get('all_checks_pass') is True and set(summary.get('arms',{}))=={'baseline','gateway'},'AIPerf baseline/gateway pair is incomplete')
    for face in ('baseline','gateway'):
        arm=summary['arms'][face];receipt=receipts[face]
        require(arm.get('all_checks_pass') is True and bool(arm.get('checks')) and all(arm['checks'].values()),'AIPerf arm checks failed: '+face)
        require(receipt.get('state')=='finished' and receipt.get('aiperf_exit_code')==0 and receipt.get('export_complete') is True,'AIPerf arm receipt incomplete: '+face)
        require(exports[face].get('is_complete') is True,'AIPerf native export incomplete: '+face)

def verify_full_lock(filename,expected_sha=None):
    """Verify metadata and every byte-bound input; never parse reserve bodies."""
    actual=h.sha(filename)
    require(expected_sha is None or actual==expected_sha,'evaluation lock changed during execution')
    lock=json.loads(filename.read_text(encoding='utf-8'))
    parent=lock['parent_parameter_lock'];parent_path=__import__('pathlib').Path(parent['file'])
    require(h.sha(parent_path)==parent['sha256'],'parent parameter lock changed')
    require(lock['input_sha256'].get(str(parent_path))==parent['sha256'],'parent lock missing from evaluation inputs')
    parent_lock=json.loads(parent_path.read_text(encoding='utf-8'))
    require(parent_lock.get('parameters_final') is True,'parameters not final')
    for name,digest in parent_lock['input_sha256'].items():
        require(lock['input_sha256'].get(name)==digest,'parent input missing or changed in evaluation lock: '+name)
    for name,digest in lock['input_sha256'].items():
        require(h.sha(__import__('pathlib').Path(name))==digest,'frozen evaluation input changed: '+name)
    return actual

def invoke(name,command,allowed=(0,)):
    logfile=h.OUT/'epoch-v7'/(name+'.log');record=h.OUT/'epoch-v7'/(name+'.json')
    require(not record.exists(),'retained phase receipt already exists: '+name)
    with logfile.open('xb') as stream:
        start=time.monotonic();result=subprocess.run(command,cwd=h.OUT,stdout=stream,stderr=subprocess.STDOUT)
    receipt=dict(command=command,exit_code=result.returncode,seconds=time.monotonic()-start)
    write_new(record,receipt)
    if result.returncode not in allowed:raise RuntimeError(f'{name} failed; inspect retained log')
    return receipt

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if not args.run:
        print('PREPARED_ONLY; no future inputs or HTTP read');return
    prefix='final-v7';selection='epoch-v7/selected-profile.json';gate='epoch-v7/CALIBRATION-GATE.json'
    # AIPerf/ZMQ must not allocate a control endpoint on Mock ports29111-29114.
    os.environ['AIPERF_SERVICE_WINDOWS_TCP_BASE_PORT']='43000'
    os.environ['AIPERF_SERVICE_WINDOWS_TCP_PORT_RANGE']='5000'
    phases_path=h.OUT/'epoch-v7/final-measurement-phases.json'
    post_bank_path=h.OUT/'epoch-v7/post-aiperf-bank-fingerprint.json';result_path=h.OUT/'epoch-v7/FINAL-RESULT.json'
    for path in (phases_path,post_bank_path,result_path,h.OUT/'aiperf-final-v7-01',h.OUT/(prefix+'-settings-frozen.json')):
        require(not path.exists(),'prior final attempt exists; no automatic overwrite/rerun: '+str(path))
    evaluation_lock=h.OUT/'epoch-v7/EVALUATION-INPUT-LOCK.json';evaluation_lock_sha=verify_full_lock(evaluation_lock)
    deps_path=h.OUT/'epoch-v7/dependencies-current.json';scope_path=h.OUT/'epoch-v7/audit-scope-configs.json'
    deps=json.loads(deps_path.read_text(encoding='utf-8'));dependency_folder=__import__('pathlib').Path(deps['folder'])
    require(deps['status']=='READY' and deps['embedding_threads']==deps['rerank_threads']==4 and deps['all_gpu_layers']==0,'CPU4/4 GPU0 providers required')
    require(dependency_folder.resolve().is_relative_to((h.OUT/'epoch-v7').resolve()) and not (dependency_folder/'stop.json').exists(),'providers not owned/active')
    require(h.sha(dependency_folder/'commands.json')==deps['commands_sha256'],'provider commands changed')
    command=[sys.executable,'validate_v5_exec2.py','--binary','bin/candidate-v7-gateway.exe',
        '--source-freeze','epoch-v7/SOURCE-FROZEN.json','--source-inventory','epoch-v7/source-after.json',
        '--source-root',str(h.ROOT),'--selection',selection,'--gate',gate,'--reserve-dir','fresh-v7',
        '--proof','fresh-v7/semantic-proof.json','--collection','opt_n11000_v4_hnsw32',
        '--parameter-lock','epoch-v7/EVALUATION-INPUT-LOCK.json',
        '--bank-points','opt_n11000_v4_hnsw32-points.json','--bank-manifest','opt_n11000_v4_hnsw32-import-audit.json',
        '--bank-origin-manifest','opt_n11000_v4-import-audit.json','--audit-manifest','fresh-v7/audit-manifest.json',
        '--layout-selection','v4-33k/selection.json','--protocol','epoch-v7/PROTOCOL.json',
        '--runtime-helper','harness_v7.py','--integrity-reader','integrity_reader_v5.py','--prefix',prefix,
        '--bank-anchors','corpus-10k-expanded/anchors.jsonl','--bank-anchors','fresh-v4/anchors.jsonl',
        '--reserve-manifest','fresh-v7/reserve-manifest.json','--run']
    for receipt in [deps_path,scope_path]+[dependency_folder/name for name in ('commands.json','started.json','ready.json')]:
        command+=['--receipt',str(receipt)]
    phases=[]
    try:
        phases.append(invoke('final-preflight',command+['--preflight-only']))
        preflight=json.loads((h.OUT/(prefix+'-preflight-complete.json')).read_text(encoding='utf-8'))
        require(preflight.get('state')=='PASS_FROZEN_OFFLINE_PREFLIGHT' and preflight.get('HTTP_requests_started')==0 and preflight.get('business_cases_started')==0,'offline preflight receipt incomplete')
        planned=json.loads((h.OUT/(prefix+'-planned-configs.json')).read_text(encoding='utf-8'))
        require(planned==json.loads(scope_path.read_text(encoding='utf-8')),'planned configs differ from audited exact scopes')
        verify_full_lock(evaluation_lock,evaluation_lock_sha)
        phases.append(invoke('final-validation',command+['--resume'],(0,2)))
        summary=json.loads((h.OUT/(prefix+'-summary.json')).read_text(encoding='utf-8'))
        require(summary['settings_freeze_sha256']==preflight['settings_freeze_sha256'],'validation resumed a different freeze')
        require(summary['safety_qualified'] is True,'independent safety failed; no acceptance or benchmark retuning')
        require(summary['bank_before']==summary['bank_after'],'validation bank fingerprint changed')
        require(summary['positive_pool']['rows']==2000 and summary['positive_pool']['sha256']==h.sha(h.OUT/(prefix+'-positive-queries.jsonl')),'full 2000-positive benchmark pool differs from validation')
        verify_full_lock(evaluation_lock,evaluation_lock_sha)
        phases.append(invoke('final-aiperf',[sys.executable,'aiperf_v7.py','--selection',selection,
            '--collection','opt_n11000_v4_hnsw32','--positive-queries',prefix+'-positive-queries.jsonl',
            '--output','aiperf-final-v7-01','--run']))
        arm_root=h.OUT/'aiperf-final-v7-01'
        pair=json.loads((arm_root/'summary.json').read_text(encoding='utf-8'))
        execution=json.loads((arm_root/'execution.json').read_text(encoding='utf-8'))
        receipts={face:json.loads((arm_root/face/'receipt.json').read_text(encoding='utf-8')) for face in ('baseline','gateway')}
        exports={face:json.loads((arm_root/face/'aiperf/profile_export_aiperf.json').read_text(encoding='utf-8')) for face in ('baseline','gateway')}
        check_aiperf_pair(pair,execution,receipts,exports)
        verify_full_lock(evaluation_lock,evaluation_lock_sha)
        spec=importlib.util.spec_from_file_location('frozen_v5_validator',h.OUT/'validate_v5_exec2.py')
        validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
        import integrity_reader_v5 as reader
        after=validator.fingerprint(reader.scroll('opt_n11000_v4_hnsw32',with_vector=True,base_url=h.Q,expected_count=33000))
        before=summary['bank_before'];require(before==after,'post-AIPerf complete native bank fingerprint changed')
        inventory=json.loads((h.OUT/'epoch-v7/source-after.json').read_text(encoding='utf-8'))
        require(validator.verify_sources(inventory,h.ROOT)==summary['source_after'],'source changed during AIPerf')
        write_new(post_bank_path,dict(before=before,after=after,unchanged=True,verification_only=True))
        known_gate=json.loads((h.OUT/gate).read_text(encoding='utf-8'))
        write_new(result_path,dict(validation_prefix=prefix,selection=selection,gate=gate,
            aiperf_output='aiperf-final-v7-01',phases=phases,all_requested_phases_complete=True,
            strict_validation_target_reached=summary['target_reached'],known_mode_target_reached=known_gate['target_reached'],
            known_operating_target_reached=known_gate.get('operating_target_reached'),aiperf_arms=['baseline','gateway'],
            evaluation_lock_sha256=evaluation_lock_sha,all_frozen_inputs_verified_before_after_aiperf=True,
            benchmark_all_checks_pass=pair['all_checks_pass']))
    finally:write_new(phases_path,dict(phases=phases))

if __name__=='__main__':main()
