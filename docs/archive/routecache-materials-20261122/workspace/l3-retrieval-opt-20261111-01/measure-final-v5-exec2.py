"""Run the final sealed reserve, then the two authorized one-minute AIPerf arms."""
import argparse
import importlib.util
import json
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

def invoke(name,command,allowed=(0,)):
    logfile=h.OUT/'epoch-v5'/(name+'.log');record=h.OUT/'epoch-v5'/(name+'.json')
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
    prefix='final-v5-exec2';selection='epoch-v5/selected-profile-operating.json';gate='epoch-v5/CALIBRATION-GATE-OPERATING.json'
    phases_path=h.OUT/'epoch-v5/final-measurement-phases-exec2.json'
    post_bank_path=h.OUT/'epoch-v5/post-aiperf-bank-fingerprint-exec2.json';result_path=h.OUT/'epoch-v5/FINAL-RESULT-EXEC2.json'
    for path in (phases_path,post_bank_path,result_path,h.OUT/'aiperf-final-v5-exec2-01',h.OUT/(prefix+'-settings-frozen.json')):
        require(not path.exists(),'prior final attempt exists; no automatic overwrite/rerun: '+str(path))
    command=[sys.executable,'validate_v5_exec2.py','--binary','bin/candidate-v5-gateway.exe',
        '--source-freeze','epoch-v5/SOURCE-FROZEN.json','--source-inventory','epoch-v5/source-after.json',
        '--source-root',str(h.ROOT),'--selection',selection,'--gate',gate,'--reserve-dir','fresh-v5',
        '--proof','fresh-v5/semantic-proof.json','--collection','opt_n11000_v4_hnsw32',
        '--parameter-lock','epoch-v5/EVALUATION-INPUT-LOCK-EXEC2.json',
        '--bank-points','opt_n11000_v4_hnsw32-points.json','--bank-manifest','opt_n11000_v4_hnsw32-import-audit.json',
        '--bank-origin-manifest','opt_n11000_v4-import-audit.json','--audit-manifest','fresh-v5/audit-manifest.json',
        '--layout-selection','v4-33k/selection.json','--protocol','epoch-v5/PROTOCOL.json',
        '--runtime-helper','harness_v5.py','--integrity-reader','integrity_reader_v5.py','--prefix',prefix,
        '--bank-anchors','corpus-10k-expanded/anchors.jsonl','--bank-anchors','fresh-v4/anchors.jsonl',
        '--reserve-manifest','fresh-v5/reserve-manifest.json','--run']
    phases=[]
    try:
        phases.append(invoke('final-preflight-exec2',command+['--preflight-only']))
        preflight=json.loads((h.OUT/(prefix+'-preflight-complete.json')).read_text(encoding='utf-8'))
        require(preflight.get('state')=='PASS_FROZEN_OFFLINE_PREFLIGHT' and preflight.get('HTTP_requests_started')==0 and preflight.get('business_cases_started')==0,'offline preflight receipt incomplete')
        phases.append(invoke('final-validation-exec2',command+['--resume'],(0,2)))
        summary=json.loads((h.OUT/(prefix+'-summary.json')).read_text(encoding='utf-8'))
        require(summary['settings_freeze_sha256']==preflight['settings_freeze_sha256'],'validation resumed a different freeze')
        require(summary['safety_qualified'] is True,'independent safety failed; no acceptance or benchmark retuning')
        require(summary['bank_before']==summary['bank_after'],'validation bank fingerprint changed')
        require(summary['positive_pool']['rows']==2000 and summary['positive_pool']['sha256']==h.sha(h.OUT/(prefix+'-positive-queries.jsonl')),'full 2000-positive benchmark pool differs from validation')
        phases.append(invoke('final-aiperf-exec2',[sys.executable,'aiperf_v5.py','--selection',selection,
            '--collection','opt_n11000_v4_hnsw32','--positive-queries',prefix+'-positive-queries.jsonl',
            '--output','aiperf-final-v5-exec2-01','--run']))
        arm_root=h.OUT/'aiperf-final-v5-exec2-01'
        pair=json.loads((arm_root/'summary.json').read_text(encoding='utf-8'))
        execution=json.loads((arm_root/'execution.json').read_text(encoding='utf-8'))
        receipts={face:json.loads((arm_root/face/'receipt.json').read_text(encoding='utf-8')) for face in ('baseline','gateway')}
        exports={face:json.loads((arm_root/face/'aiperf/profile_export_aiperf.json').read_text(encoding='utf-8')) for face in ('baseline','gateway')}
        check_aiperf_pair(pair,execution,receipts,exports)
        spec=importlib.util.spec_from_file_location('frozen_v5_validator',h.OUT/'validate_v5_exec2.py')
        validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
        import integrity_reader_v5 as reader
        after=validator.fingerprint(reader.scroll('opt_n11000_v4_hnsw32',with_vector=True,base_url=h.Q,expected_count=33000))
        before=summary['bank_before'];require(before==after,'post-AIPerf complete native bank fingerprint changed')
        write_new(post_bank_path,dict(before=before,after=after,unchanged=True,verification_only=True))
        known_gate=json.loads((h.OUT/gate).read_text(encoding='utf-8'))
        write_new(result_path,dict(validation_prefix=prefix,selection=selection,gate=gate,
            aiperf_output='aiperf-final-v5-exec2-01',phases=phases,all_requested_phases_complete=True,
            strict_validation_target_reached=summary['target_reached'],known_mode_target_reached=known_gate['target_reached'],
            known_operating_target_reached=known_gate.get('operating_target_reached'),aiperf_arms=['baseline','gateway'],
            benchmark_all_checks_pass=pair['all_checks_pass']))
    finally:write_new(phases_path,dict(phases=phases))

if __name__=='__main__':main()
