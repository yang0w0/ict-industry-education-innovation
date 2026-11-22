"""Final joint identity/admission is independent of the consumed893 ancestry."""
from pathlib import Path
import copy
from protocol import read,sha,checked,require,SIGNER
from performance_contract import validate_comparison,same_build_admission,component_qualified

def validate_engineering_lineage(binding,plan):
    ref=binding['engineering_input_base']
    require(ref['sha256']=='657f04d5f77b2a96c9a0fe123cf46cf7d22249433f81ecedfccef7eacfb59d79',
            'R0 engineering must derive from the frozen G0, not public DEFAULT')
    base=read(checked(ref))
    def without_observation(cfg):
        out=copy.deepcopy(cfg)
        for group,key in (('routing','capacity_observer'),('routing','log_decisions'),('metrics','latency_phases')):
            out.get(group,{}).pop(key,None)
        return out
    for record in plan['configs'].values():
        require(without_observation(read(checked(record)))==without_observation(base),
                'R0 fullCFG changed beyond explicitly common observation fields')
    return {'origin':'FROZEN_G0_R0_ENGINEERING','base_sha256':ref['sha256'],
            'queue':base['routing']['weights']['queue'],'weight_fields':len(base['routing']['weights']),
            'endpoints':sum(len(m.get('endpoints',[])) for m in base['models']),
            'public_DEFAULT_HANDLER':'Functional regression scope only; no crossCFG performance subtraction'}

def verify_package(root,hash_bank=False):
    root=Path(root)
    for name,want in read(root/'FILES-SHA256.json').items():
        path=(root/name).resolve();require(path.is_relative_to(root.resolve()),'joint controller package escape')
        require(sha(path)==want,'joint controller package drift: '+name)
    binding,plan=read(root/'BINDINGS.json'),read(root/'PLAN.json')
    engineering=validate_engineering_lineage(binding,plan)
    for ref in binding['metadata_external_files'].values():checked(ref)
    ancestor=read(checked(binding['component_qualification']))
    component_qualified({'component_qualification':binding['component_qualification'],
        'source_zip_sha256':ancestor['source']['sha256'],'gateway':ancestor['gateway']})
    gates={'entry_admitted':False,'ancestor893':'Actual18/63/16+build consumed; reference only, not joint PASS',
        'joint_dynamic':'NOT_RUN_UNBOUND','native_path':'NOT_RUN','fullCFG':binding['fullCFG_state'],
        'old891_public_race':'NOT_TRANSFERRED','source_state':binding['joint_source_state'],
        'engineering_CFG_origin':engineering}
    if binding['joint_source_state']!='FROZEN_FINAL':
        return binding,plan,dict(gates,status='PENDING_FINAL_JOINT_MAP_NEW_BINARY_FULLCFG_AND_QUALIFICATION')
    require(binding['source_zip_sha256']!=ancestor['source']['sha256'],
            '893 source/binary cannot substitute for the joint build')
    for record in (binding['source_zip'],binding['source_map']):checked(record)
    require(binding['source_zip']['sha256']==binding['source_zip_sha256']
            and binding['source_map']['sha256']==binding['source_map_sha256'],'joint source/map binding mismatch')
    if not binding['gateway'].get('path') or not binding['gateway'].get('sha256'):
        return binding,plan,dict(gates,status='FINAL_JOINT_SOURCE_PINNED_NEW_JOINT_BINARY_NOT_BUILT')
    require(binding['gateway']['sha256']!=ancestor['gateway']['sha256'],
            '893 source/binary cannot substitute for the joint build')
    checked(binding['gateway'])
    if not binding.get('joint_qualification') or binding['fullCFG_state']!='JOINT_FULLCFG_FROZEN':
        return binding,plan,dict(gates,status='PENDING_ACTUAL_JOINT_SCOPED_QUALIFICATION_AND_FULLCFG')
    certificate=read(checked(binding['joint_qualification']))
    require(certificate.get('state')=='QUALIFIED_SCOPED_JOINT' and certificate.get('granted_by_thread')==SIGNER,
            'joint qualification not coordinator-bound')
    for key,want in (('source_zip_sha256',binding['source_zip_sha256']),
            ('source_map_sha256',binding['source_map_sha256']),('gateway_sha256',binding['gateway']['sha256'])):
        require(certificate.get(key)==want,'joint qualification source/build mismatch: '+key)
    actual=read(checked(certificate['actual_result']))
    raw_source=actual.get('source_zip_sha256') or actual.get('source',{}).get('source_zip_sha256')
    require(raw_source==binding['source_zip_sha256']
            and actual.get('binaries',{}).get('gateway.exe')==binding['gateway']['sha256'],
            'joint actual-result source/build mismatch')
    require(actual.get('status') in ('PASS','COMPONENT_CHECKS_COMPLETE','SCOPED_JOINT_CHECKS_COMPLETE'),
            'joint actual qualification result not successful')
    consumed=read(checked(certificate['coordinator_consumption']))
    require(consumed.get('state')=='RELEASED' and consumed.get('original_controller_exited') is True
            and consumed.get('finalizer_exited') is True and consumed.get('job_active_processes')==0
            and consumed.get('forced') is False,
            'joint qualification actual return/consumption missing')
    require(consumed.get('runner_result_sha256')==certificate['actual_result']['sha256'],
            'joint qualification consumption chain mismatch')
    validate_comparison(plan)
    admission=same_build_admission(binding,plan)
    return binding,plan,dict(gates,**admission,joint_dynamic='ACTUAL_SCOPED_JOINT_QUALIFICATION_ONLY')
