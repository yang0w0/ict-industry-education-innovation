"""Run the final sealed reserve, then the two authorized one-minute AIPerf arms."""
import argparse
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path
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

def invoke(name,command,allowed=(0,)):
    logfile=h.OUT/'epoch-v6-diagnostic'/(name+'.log');record=h.OUT/'epoch-v6-diagnostic'/(name+'.json')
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
    prefix='final-v6-diagnostic';selection='epoch-v6-diagnostic/selected-profile.json';status='epoch-v6-diagnostic/QUALIFICATION-STATUS.json'
    phases_path=h.OUT/'epoch-v6-diagnostic/final-measurement-phases.json'
    post_bank_path=h.OUT/'epoch-v6-diagnostic/post-aiperf-bank-fingerprint.json';result_path=h.OUT/'epoch-v6-diagnostic/FINAL-RESULT.json'
    for path in (phases_path,post_bank_path,result_path,h.OUT/'aiperf-final-v6-diagnostic-01',h.OUT/(prefix+'-settings-frozen.json')):
        require(not path.exists(),'prior final attempt exists; no automatic overwrite/rerun: '+str(path))
    deps_path=h.OUT/'epoch-v6-diagnostic/dependencies-current.json'
    scope_path=h.OUT/'epoch-v6-diagnostic/audit-scope-configs.json'
    deps=json.loads(deps_path.read_text(encoding='utf-8'))
    require(deps['status']=='READY' and deps['embedding_threads']==deps['rerank_threads']==4 and deps['all_gpu_layers']==0,'actual dependency resources mismatch')
    dependency_folder=Path(deps['folder'])
    require(dependency_folder.resolve().is_relative_to((h.OUT/'epoch-v6-diagnostic').resolve()) and not (dependency_folder/'stop.json').exists(),'diagnostic providers are not owned/active')
    require(h.sha(dependency_folder/'commands.json')==deps['commands_sha256'],'actual provider command receipt changed')
    command=[sys.executable,'validate_diagnostic_v6.py','--binary','bin/candidate-v6-gateway.exe',
        '--source-freeze','epoch-v6/SOURCE-FROZEN.json','--source-inventory','epoch-v6/source-after.json',
        '--source-root',str(h.ROOT),'--selection',selection,'--qualification-status',status,'--reserve-dir','fresh-v6',
        '--proof','fresh-v6/semantic-proof.json','--collection','opt_n11000_v4_hnsw32',
        '--parameter-lock','epoch-v6-diagnostic/EVALUATION-INPUT-LOCK.json',
        '--bank-points','opt_n11000_v4_hnsw32-points.json','--bank-manifest','opt_n11000_v4_hnsw32-import-audit.json',
        '--bank-origin-manifest','opt_n11000_v4-import-audit.json','--audit-manifest','fresh-v6/audit-manifest.json',
        '--layout-selection','v4-33k/selection.json','--protocol','epoch-v6-diagnostic/PROTOCOL.json',
        '--runtime-helper','harness_v6.py','--integrity-reader','integrity_reader_v5.py','--prefix',prefix,
        '--bank-anchors','corpus-10k-expanded/anchors.jsonl','--bank-anchors','fresh-v4/anchors.jsonl',
        '--reserve-manifest','fresh-v6/reserve-manifest.json','--run']
    for receipt in [deps_path,scope_path]+[dependency_folder/name for name in ('commands.json','started.json','ready.json')]:
        command+=['--receipt',str(receipt)]
    phases=[]
    try:
        phases.append(invoke('diagnostic-preflight',command+['--preflight-only']))
        preflight=json.loads((h.OUT/(prefix+'-preflight-complete.json')).read_text(encoding='utf-8'))
        require(preflight.get('state')=='PASS_FROZEN_OFFLINE_PREFLIGHT' and preflight.get('HTTP_requests_started')==0 and preflight.get('business_cases_started')==0,'offline preflight receipt incomplete')
        planned=json.loads((h.OUT/(prefix+'-planned-configs.json')).read_text(encoding='utf-8'))
        require(planned==json.loads(scope_path.read_text(encoding='utf-8')),'runtime planned scopes differ from independently audited configurations')
        phases.append(invoke('diagnostic-validation',command+['--resume'],(0,2)))
        summary=json.loads((h.OUT/(prefix+'-summary.json')).read_text(encoding='utf-8'))
        require(summary['settings_freeze_sha256']==preflight['settings_freeze_sha256'],'validation resumed a different freeze')
        require(summary['hard_safety_pass'] is True,'independent hard safety failed; no benchmark continuation')
        require(summary['diagnostic_only'] is True and all(summary[name] is False for name in ('qualification_pass','safety_qualified','availability_qualified','target_reached')),'diagnostic result must retain known failed qualification')
        require(summary['bank_before']==summary['bank_after'],'validation bank fingerprint changed')
        require(summary['positive_pool']['rows']==2000 and summary['positive_pool']['sha256']==h.sha(h.OUT/(prefix+'-positive-queries.jsonl')),'full 2000-positive benchmark pool differs from validation')
        phases.append(invoke('diagnostic-aiperf',[sys.executable,'aiperf_v6.py','--selection',selection,
            '--collection','opt_n11000_v4_hnsw32','--positive-queries',prefix+'-positive-queries.jsonl',
            '--output','aiperf-final-v6-diagnostic-01','--run']))
        arm_root=h.OUT/'aiperf-final-v6-diagnostic-01'
        pair=json.loads((arm_root/'summary.json').read_text(encoding='utf-8'))
        execution=json.loads((arm_root/'execution.json').read_text(encoding='utf-8'))
        receipts={face:json.loads((arm_root/face/'receipt.json').read_text(encoding='utf-8')) for face in ('baseline','gateway')}
        exports={face:json.loads((arm_root/face/'aiperf/profile_export_aiperf.json').read_text(encoding='utf-8')) for face in ('baseline','gateway')}
        check_aiperf_pair(pair,execution,receipts,exports)
        spec=importlib.util.spec_from_file_location('frozen_v6_validator',h.OUT/'validate_diagnostic_v6.py')
        validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
        import integrity_reader_v5 as reader
        after=validator.fingerprint(reader.scroll('opt_n11000_v4_hnsw32',with_vector=True,base_url=h.Q,expected_count=33000))
        before=summary['bank_before'];require(before==after,'post-AIPerf complete native bank fingerprint changed')
        write_new(post_bank_path,dict(before=before,after=after,unchanged=True,verification_only=True))
        known_status=json.loads((h.OUT/status).read_text(encoding='utf-8'))
        require(known_status['status']=='NOT_QUALIFIED','known failed qualification changed')
        write_new(result_path,dict(diagnostic_only=True,qualification_pass=False,safety_qualified=False,availability_qualified=False,target_reached=False,
            hard_safety_pass=summary['hard_safety_pass'],qualification_status=status,validation_prefix=prefix,selection=selection,
            aiperf_output='aiperf-final-v6-diagnostic-01',phases=phases,all_requested_phases_complete=True,
            observed_target_checks=summary['observed_target_checks'],observed_target_checks_pass=summary['observed_target_checks_pass'],
            current_case_availability=summary['current_case_availability'],known_mode_target_reached=False,aiperf_arms=['baseline','gateway'],
            benchmark_all_checks_pass=pair['all_checks_pass']))
    finally:write_new(phases_path,dict(phases=phases))

if __name__=='__main__':main()
