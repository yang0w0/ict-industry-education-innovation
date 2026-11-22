"""Local copy-only executor fork; no runtime/model calls."""
from pathlib import Path
import hashlib
import json

OUT=Path(__file__).resolve().parents[1]
def fork(source,destination,changes,insertions=()):
    text=(OUT/source).read_text(encoding='utf-8-sig')
    for before,after in changes:
        assert text.count(before)==1,(source,before,text.count(before))
        text=text.replace(before,after)
    for marker,value in insertions:
        assert text.count(marker)==1
        text=text.replace(marker,value+marker)
    with (OUT/destination).open('x',encoding='utf-8',newline='\n') as stream:stream.write(text)

status_code='''def checked_qualification_status(filename,binary,options):
    status=read(filename)
    require(status.get('status')=='NOT_QUALIFIED','diagnostic status must retain failed qualification')
    require(status.get('diagnostic_only') is True,'diagnostic-only status required')
    for name in ('qualification_pass','availability_qualified','safety_qualified','target_reached'):
        require(status.get(name) is False,'diagnostic status must not qualify: '+name)
    require(status.get('accepted_gate') is None,'diagnostic execution cannot accept a Gate')
    require(status.get('binary_sha256')==binary and status.get('options')==options,'diagnostic status reader/options differ')
    files=[]
    require(bool(status.get('evidence_files')),'historical failed evidence is required')
    for item in status['evidence_files']:
        filename=path(item['file']);require(sha(filename)==item['sha256'],'historical qualification evidence changed')
        files.append(filename)
    return files,dict(status='NOT_QUALIFIED',diagnostic_only=True,qualification_pass=False,
        availability_qualified=False,safety_qualified=False,target_reached=False,
        historical_qualification_attempts=status.get('historical_qualification_attempts'),
        timeout_cause=status.get('timeout_cause'),evidence_files_verified=len(files))


def diagnostic_case_safety(result,verification,concurrency):
    # Original request_safety and its false C1 check remain verbatim in evidence.
    hard=dict(verification['checks'])
    semantic=result['cache_after'].get('semantic_l3',{})
    names=('failures','timeouts')+SHEDDING
    valid=all(type(semantic.get(name)) is int and semantic[name]>=0 for name in names)
    availability=dict(counters_present_and_nonnegative=valid,
        failures=semantic.get('failures'),timeouts=semantic.get('timeouts'),
        shedding={name:semantic.get(name) for name in SHEDDING})
    availability['zero_dependency_failures_timeouts']=valid and semantic['failures']==semantic['timeouts']==0
    if concurrency==1:
        hard.pop('C1_zero_failure_timeout_shedding')
        hard['C1_availability_counters_valid']=valid
        hard['C1_zero_shedding']=valid and all(semantic[name]==0 for name in SHEDDING)
    verification.update(diagnostic_only=True,hard_checks=hard,hard_safety_pass=all(hard.values()),
        current_case_availability=availability,
        qualification_pass=False,availability_qualified=False,
        continuation='Only C1 semantic dependency failure/timeout may be recorded without abort; original strict check retained.')
    return verification


'''

fork('validate_v6.py','validate_diagnostic_v6.py',[
    ("'selection','gate','reserve-dir'","'selection','qualification-status','reserve-dir'"),
    ("default='epoch-v6/PROTOCOL.json'","default='epoch-v6-diagnostic/PROTOCOL.json'"),
    ("default='final-v6'","default='final-v6-diagnostic'"),
    ("'selection','gate','reserve_dir'","'selection','qualification_status','reserve_dir'"),
    ("gate_path=path(args.gate)","status_path=path(args.qualification_status)"),
    ("selection=read(selection_path);gate=read(gate_path);options=copy.deepcopy(selection['options'])","selection=read(selection_path);status=read(status_path);options=copy.deepcopy(selection['options'])"),
    ("selection['candidate_binary_sha256']==gate['binary_sha256']==binary,'current reader/source/selection/gate identity mismatch'","selection['candidate_binary_sha256']==status['binary_sha256']==binary,'current reader/source/selection/status identity mismatch'"),
    ("require(selection['collection']==args.collection and path(selection['calibration_gate'])==gate_path,'selection collection/gate differs from CLI')","require(selection['collection']==args.collection and path(selection['qualification_status'])==status_path,'selection collection/status differs from CLI')\n    require('calibration_gate' not in selection and selection['qualification_status_sha256']==sha(status_path),'diagnostic profile must bind status and have no Gate')\n    require(status['source_freeze_sha256']==sha(source_freeze_path),'status source freeze differs')"),
    ("gate_files,known_modes=checked_gate(gate_path,binary,options)","status_files,known_modes=checked_qualification_status(status_path,binary,options)"),
    ("require(options==read(protocol_path)['fixed_runtime_options'],'V6 selection differs from the preregistered fixed profile')","protocol=read(protocol_path)\n    require(options==protocol['fixed_runtime_options'],'V6 selection differs from the preregistered fixed profile')\n    require(protocol['diagnostic_only'] is True and protocol['diagnostic_continuation'] is True and protocol['qualification_status_sha256']==sha(status_path),'protocol must bind diagnostic status')\n    require(protocol['metrics_latency_phases_enabled'] is False and protocol['diagnostics_enabled'] is False,'diagnostic collection must use original observer-off mode')\n    for item in protocol['parent_evidence']:\n        require(sha(path(item['file']))==item['sha256'],'parent protocol/amendment changed');status_files.append(path(item['file']))"),
    ("config_inputs=[selection_path,gate_path,executable","config_inputs=[selection_path,status_path,executable"),
    ("check_config(config,case_options,revision);planned_configs[suffix]=config","check_config(config,case_options,revision)\n        require(config.get('metrics',{}).get('latency_phases',{}).get('enabled',False) is False,'observer must remain disabled')\n        planned_configs[suffix]=config"),
    ("selection_path,gate_path,bank_points_path","selection_path,status_path,bank_points_path"),
    ("anchor_files+gate_files+audit_files","anchor_files+status_files+audit_files"),
    ("definition=dict(collection=args.collection","definition=dict(diagnostic_only=True,qualification_pass=False,qualification_status=str(status_path),collection=args.collection"),
    ("verification=request_safety(result,rows,proofs,bank_intents,new_ids,adv_ids,concurrency)","verification=diagnostic_case_safety(result,request_safety(result,rows,proofs,bank_intents,new_ids,adv_ids,concurrency),concurrency)"),
    ("        return read(folder/'result.json'),receipt['verification']","        require(receipt['verification']['hard_safety_pass'] is True,'retained diagnostic case has hard safety failure; no continuation')\n        return read(folder/'result.json'),receipt['verification']"),
    ("    return result,verification\n\n\n", "    require(verification['hard_safety_pass'] is True,'hard content/isolation/HTTP/read-only failure; retained case cannot continue')\n    return result,verification\n\n\n"),
    ("safety_qualified=all(value['safety_pass'] for value in verifications.values()),target_checks=targets,target_reached=all(targets.values()),","diagnostic_only=True,qualification_pass=False,safety_qualified=False,availability_qualified=False,target_reached=False,\n        hard_safety_pass=all(value['hard_safety_pass'] for value in verifications.values()),\n        qualification_status=str(status_path),qualification_status_sha256=sha(status_path),\n        original_strict_case_checks_pass=all(value['safety_pass'] for value in verifications.values()),\n        current_case_availability={key:value['current_case_availability'] for key,value in verifications.items()},\n        target_checks=targets,observed_target_checks=targets,observed_target_checks_pass=all(targets.values()),"),
    ("return 0 if summary['safety_qualified'] and summary['target_reached'] else 2","return 2  # Diagnostic completion never changes historical failed qualification."),
],[("def case_run(",status_code)])

fork('measure_final_v6.py','measure_diagnostic_v6.py',[
    ("logfile=h.OUT/'epoch-v6'/(name+'.log');record=h.OUT/'epoch-v6'/(name+'.json')","logfile=h.OUT/'epoch-v6-diagnostic'/(name+'.log');record=h.OUT/'epoch-v6-diagnostic'/(name+'.json')"),
    ("prefix='final-v6';selection='epoch-v6/selected-profile-warmoff.json';gate='epoch-v6/CALIBRATION-GATE-WARMOFF.json'","prefix='final-v6-diagnostic';selection='epoch-v6-diagnostic/selected-profile.json';status='epoch-v6-diagnostic/QUALIFICATION-STATUS.json'"),
    ("h.OUT/'epoch-v6/final-measurement-phases.json'","h.OUT/'epoch-v6-diagnostic/final-measurement-phases.json'"),
    ("h.OUT/'epoch-v6/post-aiperf-bank-fingerprint.json';result_path=h.OUT/'epoch-v6/FINAL-RESULT.json'","h.OUT/'epoch-v6-diagnostic/post-aiperf-bank-fingerprint.json';result_path=h.OUT/'epoch-v6-diagnostic/FINAL-RESULT.json'"),
    ("command=[sys.executable,'validate_v6.py'","deps_path=h.OUT/'epoch-v6-diagnostic/dependencies-current.json'\n    deps=json.loads(deps_path.read_text(encoding='utf-8'))\n    require(deps['status']=='READY' and deps['embedding_threads']==deps['rerank_threads']==4 and deps['all_gpu_layers']==0,'actual dependency resources mismatch')\n    dependency_folder=h.Path(deps['folder']) if hasattr(h,'Path') else __import__('pathlib').Path(deps['folder'])\n    require(dependency_folder.resolve().is_relative_to((h.OUT/'epoch-v6-diagnostic').resolve()) and not (dependency_folder/'stop.json').exists(),'diagnostic providers are not owned/active')\n    require(h.sha(dependency_folder/'commands.json')==deps['commands_sha256'],'actual provider command receipt changed')\n    command=[sys.executable,'validate_diagnostic_v6.py'"),
    ("'--selection',selection,'--gate',gate","'--selection',selection,'--qualification-status',status"),
    ("'--parameter-lock','epoch-v6/EVALUATION-INPUT-LOCK.json'","'--parameter-lock','epoch-v6-diagnostic/EVALUATION-INPUT-LOCK.json'"),
    ("'--protocol','epoch-v6/PROTOCOL-WARMOFF.json'","'--protocol','epoch-v6-diagnostic/PROTOCOL.json'"),
    ("    phases=[]","    for receipt in [deps_path]+[dependency_folder/name for name in ('commands.json','started.json','ready.json')]:\n        command+=['--receipt',str(receipt)]\n    phases=[]"),
    ("require(summary['safety_qualified'] is True,'independent safety failed; no acceptance or benchmark retuning')","require(summary['hard_safety_pass'] is True,'independent hard safety failed; no benchmark continuation')\n        require(summary['diagnostic_only'] is True and all(summary[name] is False for name in ('qualification_pass','safety_qualified','availability_qualified','target_reached')),'diagnostic result must retain known failed qualification')"),
    ("h.OUT/'validate_v6.py'","h.OUT/'validate_diagnostic_v6.py'"),
    ("known_gate=json.loads((h.OUT/gate).read_text(encoding='utf-8'))","known_status=json.loads((h.OUT/status).read_text(encoding='utf-8'))\n        require(known_status['status']=='NOT_QUALIFIED','known failed qualification changed')"),
    ("dict(validation_prefix=prefix,selection=selection,gate=gate,","dict(diagnostic_only=True,qualification_pass=False,safety_qualified=False,availability_qualified=False,target_reached=False,\n            hard_safety_pass=summary['hard_safety_pass'],qualification_status=status,validation_prefix=prefix,selection=selection,"),
    ("strict_validation_target_reached=summary['target_reached'],known_mode_target_reached=known_gate['target_reached'],\n            known_operating_target_reached=known_gate.get('operating_target_reached'),aiperf_arms=['baseline','gateway'],","observed_target_checks=summary['observed_target_checks'],observed_target_checks_pass=summary['observed_target_checks_pass'],\n            current_case_availability=summary['current_case_availability'],known_mode_target_reached=False,aiperf_arms=['baseline','gateway'],"),
])
# All arm paths belong to the new diagnostic namespace; both strict arm checks are unchanged.
p=OUT/'measure_diagnostic_v6.py';text=p.read_text(encoding='utf-8').replace('aiperf-final-v6-01','aiperf-final-v6-diagnostic-01')
text=text.replace("invoke('final-preflight'","invoke('diagnostic-preflight'").replace("invoke('final-validation'","invoke('diagnostic-validation'").replace("invoke('final-aiperf'","invoke('diagnostic-aiperf'")
p.write_text(text,encoding='utf-8',newline='\n')

fork('seal_evaluation_v6.py','seal_evaluation_diagnostic_v6.py',[
    ("epoch=h.OUT/'epoch-v6'","epoch=h.OUT/'epoch-v6-diagnostic'"),
    ("'validate_v6.py','harness_v6.py'","'validate_diagnostic_v6.py','harness_v6.py'"),
    ("'measure_final_v6.py','seal_evaluation_v6.py'","'measure_diagnostic_v6.py','seal_evaluation_diagnostic_v6.py','aiperf_v6.py','aiperf_compare.py','harness.py','experiment.py'"),
    ("value=dict(at_utc=", "value=dict(diagnostic_only=True,qualification_pass=False,availability_qualified=False,safety_qualified=False,target_reached=False,at_utc="),
    ("scope='Hash-only independent reserve seal; no tuning after fresh-v6 outcomes.'","scope='DIAGNOSTIC_ONLY hash-only independent reserve seal; historical qualification FAILED; no tuning after fresh-v6 outcomes.'"),
])
print(json.dumps({name:hashlib.sha256((OUT/name).read_bytes()).hexdigest() for name in ('validate_diagnostic_v6.py','measure_diagnostic_v6.py','seal_evaluation_diagnostic_v6.py')}))
