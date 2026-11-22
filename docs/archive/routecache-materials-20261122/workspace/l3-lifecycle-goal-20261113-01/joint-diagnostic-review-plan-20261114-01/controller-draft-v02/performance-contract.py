"""Pure metadata/authorization/readiness contracts for the new engineering draft."""
from pathlib import Path
import shutil,hashlib,json
from protocol import read,sha,checked,require,OWNER,SIGNER,bind_diagnostic_mode

def validate_comparison(plan):
    require(plan['arm_order']==['OFF','ON','ON','OFF'],'diagnostic ABBA order drift')
    require(plan['diagnostic_modes']==['off','on','on','off'],'diagnostic mode drift')
    require(set(plan['configs'])=={'OFF','ON'},'unexpected policy arm')
    cfgs=[read(checked(plan['configs'][n])) for n in ('OFF','ON')]
    require(plan['configs']['OFF']['sha256']==plan['configs']['ON']['sha256'] and cfgs[0]==cfgs[1],
            'comparison changes full configuration')
    l3=cfgs[0]['cache']['l3']
    require(cfgs[0]['server']['listen'].startswith('127.0.0.1:'),'controlled loopback ingress required')
    require(all(m['name'].startswith('test-') for m in cfgs[0]['models'])
            and all(t.startswith('test-') for t in cfgs[0]['auth']['key_tenants'].values()),
            'controlled diagnostic namespace required')
    require(l3['query_memo']['enabled'] is False,'QueryMemo must remain OFF')
    require(l3['score']['threshold']==.7 and l3['score']['margin']==.06,'score/margin drift')
    require(plan['dispatch_seconds_per_arm']==60 and plan['request_drain_seconds']==120
            and plan['gateway_stop_seconds']==8 and plan['concurrency']==32,'frozen native timing/load drift')
    require(plan['limits']['return_reserve_seconds']==120 and plan['limits']['wall_seconds']==2400,
            'total/return budget drift')
    require(sum(plan['budget'][k] for k in ('runtime_preflight_seconds','shared_dependency_seconds',
            'four_arm_caps_seconds','verification_return_seconds'))==2400,'total budget allocation inconsistent')
    return True

def component_qualified(binding):
    evidence=read(checked(binding['component_qualification']))
    require(evidence['status']=='ACTUAL_COMPONENT_QUALIFIED_COORDINATOR_CONSUMED','component not qualified/consumed')
    result=read(checked(evidence['actual_result']))
    returned=read(checked(evidence['actual_return']))
    consumed=read(checked(evidence['coordinator_consumption']))
    require(result['status']=='COMPONENT_CHECKS_COMPLETE' and consumed['state']=='RELEASED',
            'actual component/consumption failed')
    require(consumed['original_controller_exited'] is True and consumed['finalizer_exited'] is True
            and consumed['job_active_processes']==0 and not consumed['forced'],'component actual return missing')
    require(returned['result_sha256']==evidence['actual_result']['sha256']
            and consumed['runner_result_sha256']==evidence['actual_result']['sha256']
            and consumed['external_return_sha256']==evidence['actual_return']['sha256'],'component return chain drift')
    require(result['source_zip_sha256']==binding['source_zip_sha256']==consumed['source_sha256']
            and result['binaries']['gateway.exe']==binding['gateway']['sha256']==consumed['built_gateway_sha256'],
            'component source/binary identity mismatch')
    require(result['driver']['actual_test_summary']=={'top':18,'leaf_pass':63,'fail':0,'skip':0},
            'component denominator mismatch')
    checked(evidence['source']);checked(evidence['source_map']);checked(binding['gateway'])
    return evidence

def same_build_admission(binding,plan):
    record=binding.get('engineering_admission')
    if not record:return {'status':'PENDING_HANDLER_AND_LEAD_EXACT_CFG_INPUT_ADMISSION','entry_admitted':False}
    admission=read(checked(record))
    require(admission.get('state')=='APPROVED' and admission.get('granted_by_thread')==SIGNER,
            'same-build engineering admission not coordinator-approved')
    require(admission.get('scope')=='diagnostic_switch_engineering_only','admission scope drift')
    for key,want in {'source_zip_sha256':binding['source_zip_sha256'],
        'source_map_sha256':binding['source_map_sha256'],'gateway_sha256':binding['gateway']['sha256'],
        'full_cfg_sha256':plan['configs']['OFF']['sha256'],'inputs_sha256':binding['public_inputs']['sha256'],
        'labels_sha256':binding['public_labels']['sha256']}.items():
        require(admission.get(key)==want,'engineering admission identity mismatch: '+key)
    handler=read(checked(admission['actual_handler_evidence']))
    require(handler.get('status')=='PASS' and handler.get('source_zip_sha256')==binding['source_zip_sha256']
            and handler.get('gateway_sha256')==binding['gateway']['sha256'],'handler not actual same source/build')
    require(handler.get('OFF')=='PASS' and handler.get('ON')=='PASS'
            and handler.get('lookup_and_final_adoption_separately_checked') is True,'handler OFF/ON/adoption not proven')
    return {'status':'EXACT_CFG_INPUT_ENGINEERING_SCOPE_APPROVED','entry_admitted':True,
            'full_public_race':'NOT_INFERRED_FROM_COMPONENT_OR_HANDLER'}

def verify_package(root,hash_bank=False):
    root=Path(root)
    for name,want in read(root/'FILES-SHA256.json').items():
        target=(root/name).resolve();require(target.is_relative_to(root.resolve()),'package escape')
        require(sha(target)==want,'performance package drift: '+name)
    binding,plan=read(root/'BINDINGS.json'),read(root/'PLAN.json')
    for ref in binding['metadata_external_files'].values():checked(ref)
    require(binding['coordinator_registration']['path'] not in binding['lease_paths'],
            'coordinator register must not be an ordinary peer')
    validate_comparison(plan);component_qualified(binding)
    gate=same_build_admission(binding,plan)
    return binding,plan,dict(gate,native_path='NOT_RUN_NEW_CONTROLLER',
        native_dependency_bank_hashes='REQUIRED_UNDER_NEW_SIGNED_PREFLIGHT_NOT_RESCANNED_NOW',
        old891_public_race='REFERENCE_NOT_REASSIGNED')

def copy_fresh_bank(template,bank,manifest,output,time_left):
    template,bank,output=map(Path,(template,bank,output))
    require(bank.resolve().is_relative_to(output.resolve()) and not bank.exists(),'fresh owned bank target required')
    allowed={'storage_path','snapshots_path','temp_path'}
    for name in manifest:
        rel=Path(name)
        require(not rel.is_absolute() and '..' not in rel.parts and rel.parts[0] in allowed,
                'bank manifest path escape')
    actual=set()
    for role in allowed:
        source=template/role;require(source.resolve().is_relative_to(template.resolve()),'template role escape')
        for p in source.rglob('*'):
            require(p.resolve().is_relative_to(template.resolve()),'template file escape')
            if p.is_file():actual.add(p.relative_to(template).as_posix())
    require(actual==set(manifest),'unsealed/missing bank template files')
    bank.mkdir()
    for role in sorted(allowed):
        require(time_left()>0,'bank copy total/sub-budget exhausted')
        shutil.copytree(template/role,bank/role)
    copied={}
    for name,want in manifest.items():
        require(time_left()>0,'bank verification total/sub-budget exhausted')
        require((bank/name).resolve().is_relative_to(bank.resolve()),'copied bank escape')
        copied[name]=sha(bank/name);require(copied[name]==want,'copied bank bytes drift')
    return copied

def runtime_bank_fingerprint(points,expected=33000):
    identities=[str(p.get('id')) for p in points]
    require(len(points)==expected and len(set(identities))==expected,'runtime point identity/count mismatch')
    rows=[{'id':p['id'],'payload':p.get('payload',{})} for p in points]
    rows.sort(key=lambda p:str(p['id']))
    body=json.dumps(rows,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    return {'points':len(rows),'id_payload_sha256':hashlib.sha256(body).hexdigest(),
        'scope':'Actual initial physical collection scroll only, before gateway/load; vectors tied by exact physical copy, not re-exported. Not per-query eligible universe.',
        'vectors_runtime_rehashed':False}

def bind_runtime_gateway(argv,gateway,cfg,output,env,mode):
    if Path(argv[0]).resolve()!=Path(gateway).resolve():return None
    require(len(argv)==5 and argv[1]=='-config' and argv[3:]==['-semantic-shutdown-drain','8s'],
            'unregistered gateway CLI override; R0 config and8s stop only')
    require('-config' in argv,'actual gateway config argument missing')
    path=Path(argv[argv.index('-config')+1])
    require(path.resolve().is_relative_to(Path(output).resolve()),'runtime gateway CFG outside owned run')
    frozen=checked(cfg)
    require(read(path)==read(frozen),'harness changed full runtime CFG')
    # Restore exact frozen serialization before CreateProcess; values must already match.
    path.write_bytes(frozen.read_bytes())
    require(sha(path)==cfg['sha256'],'runtime full CFG bytes differ')
    bind_diagnostic_mode(argv,gateway,env,mode)
    return {'path':str(path),'full_cfg_sha256':sha(path),'diagnostic_mode':mode,
        'actual_argv':list(argv),'routing_override':'NONE; locked R0 fullCFG',
        'actual_environment_value':env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS']}
