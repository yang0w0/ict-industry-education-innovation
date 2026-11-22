"""Prepare a review-only engineering plan, with no Go/model/bank/service startup."""
from pathlib import Path
import hashlib,json,shutil,sys,importlib.util

ROOT=Path(__file__).resolve().parent
TASK=ROOT.parent
BASE=TASK/'parameter-study-v13-891-01'
PRIVATE=TASK/'development-v13-891-observability-01'
read=lambda p:json.loads(Path(p).read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,data):p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def ref(p):return {'path':str(p),'sha256':sha(p)}

def main():
    old,oldplan=read(BASE/'BINDINGS.json'),read(BASE/'PLAN.json')
    actual=read(ROOT/'COMPONENT-QUALIFICATION-BINDING-01.json')
    qualified=read(PRIVATE/'BINDINGS.json')
    actual_claim=read(PRIVATE/'runs/cache-v13-observation-go-01/CLAIM.json')
    consumed_grant=read(actual_claim['ticket_context']['grant_path'])
    peers=sorted(set(qualified['lease_paths'])|set(consumed_grant['checked_peers']))
    peers=[p for p in peers if Path(p).resolve()!=Path(qualified['coordinator_registration']['path']).resolve()]
    configs=ROOT/'configs';configs.mkdir(exist_ok=True)
    original=oldplan['configs']['G0']
    assert sha(original['path'])==original['sha256']
    for name in ('OFF','ON'):
        shutil.copy2(original['path'],configs/(name+'.json'))
        assert sha(configs/(name+'.json'))==original['sha256']
    limits={'wall_seconds':2400,'return_reserve_seconds':120,'cores':4,
        'job_private_commit_mib':12288,'sampled_tree_rss_threshold_mib':12288,
        'disk_increment_mib':16384,'log_mib':1024,'shared_free_reserve_mib':4096,'return_free_reserve_mib':1024}
    dependencies=oldplan['dependencies']
    for item in dependencies:
        item['command']=[str(ROOT/'controller-kernel/support/mock_judge.py') if x.endswith('support\\mock_judge.py') or x.endswith('support/mock_judge.py') else x for x in item['command']]
    plan={'state':'DRAFT_FOR_CACHE_LEAD_MERGE_ONLY_NOT_REQUESTED_NOT_AUTHORIZED',
        'run_kind':'same_build_diagnostic_switch_engineering','run_id':'cache-893-diagnostic-abba-01',
        'arm_order':['OFF','ON','ON','OFF'],'diagnostic_modes':['off','on','on','off'],
        'configs':{name:ref(configs/(name+'.json')) for name in ('OFF','ON')},
        'concurrency':32,'dispatch_seconds_per_arm':60,'request_drain_seconds':120,'gateway_stop_seconds':8,
        'limits':limits,'per_arm_seconds_max':480,'shared_dependency_seconds_max':240,
        'budget':{'runtime_preflight_seconds':120,'shared_dependency_seconds':240,'four_arm_caps_seconds':1920,
            'verification_return_seconds':120,'semantics':'Total2400 from first wall/monotonic read includes all hashes/setup/probes/logs/copies/4arms/recompute/cleanup/actual independent finalize. Nested phase caps never extend total.'},
        'ports':oldplan['ports'],'dependencies':dependencies,'nodes':oldplan['nodes'],
        'bank_copy_logical_bytes':2209557373,'retained_bank_copies':4,
        'reset':'No Reset API; every arm fresh process/private physical Qdrant collection/storage, exact template/copy hash, valid owner/TTL through arm deadline/group isolation/index eligibility/warm success before load. Previous arm gateway/Qdrant actually stopped before port reuse.',
        'only_variable':'Existing MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS; same actual893 build, raw inputs, config bytes incl phases/log_decisions, node seeds, memo/lifecycle/weights/thresholds/queries/drain budgets fixed.',
        'input_semantics':'Original full frozen public65536 pool; development Mock only, no private792/freshheldout, no future-answer fill, no semantic registry/bank rescan now.',
        'complete_status':'DIAGNOSTIC_ENGINEERING_ABBA_COMPLETE',
        'claim_limits':'One descriptive diagnostic-switch engineeringABBA; not final3ABBA, optimal D/L/weight, fullpublic/race, realmodel or formalD/G40/30.',
        'readiness':'Count or terminal warmup alone is insufficient; runtime index/lifecycle + logical owner/TTL/group + successful warm readiness remain mandatory; failure retained, no load admitted.',
        'metric_contract':ref(ROOT/'METRICS-CONTRACT.json')}
    # Preserve existing native pins; current heavy models/bank/input content hashes are deferred to a new signed preflight.
    excluded={str(BASE/'source.zip'),old['gateway']['path'],old['source_map']['path'],old['tested_source_map']['path'],
        old['public_result']['path'],old['public_return']['path'],old['race_result']['path'],old['race_return']['path']}
    native={v['path']:v for v in old['external_files'].values() if (p:=v['path']) not in excluded
        and 'ENGINEERING891-GATE-BINDING' not in p and 'CACHE-MEMO-MATRIX' not in p and not p.endswith('replay-guard-v12-02\\delivery\\source.zip')}
    # Pin host Python HTTP dependencies without running them or constructing a client.
    package_files={};package_roots={}
    for name in ('httpx','httpcore','anyio','certifi','idna','h11','sniffio','typing_extensions'):
        spec=importlib.util.find_spec(name)
        if spec is None:raise ValueError('native Python dependency unavailable: '+name)
        package_roots[name]=spec.origin
        paths=[Path(spec.origin)] if not spec.submodule_search_locations else [p for base in spec.submodule_search_locations for p in Path(base).rglob('*') if p.is_file() and p.suffix in ('.py','.pyd','.dll','.pem')]
        for p in paths:package_files[str(p)]=ref(p)
    save(ROOT/'PYTHON-NATIVE-DEPENDENCIES.json',{'roots':package_roots,'files':package_files,
        'scope':'Selected existing host HTTP packages pinned by file; runtime module discovery/platform closure remains part of reviewed admission, no install/network/native compatibility claim.'})
    native.update(package_files)
    metadata={v['path']:v for v in qualified['external_files'].values() if 'toolchain@' not in (p:=v['path']) and 'MACHINE-REQUEST-900' not in p and 'PUBLIC-SYNTHETIC' not in p and 'attribution-161' not in p}
    metadata.update({actual['source']['path']:actual['source'],actual['source_map']['path']:actual['source_map'],actual['gateway']['path']:actual['gateway']})
    binding={'source_zip_sha256':actual['source']['sha256'],'source_map_sha256':actual['source_map']['sha256'],
        'component_qualification':ref(ROOT/'COMPONENT-QUALIFICATION-BINDING-01.json'),
        'gateway':actual['gateway'],'mock':old['mock'],'aiperf':next(v for p,v in native.items() if p.endswith('aiperf.exe')),
        'binaries':{'gateway.exe':actual['gateway']['sha256'],'mock-backend.exe':old['mock']['sha256']},
        'public_inputs':old['public_inputs'],'public_labels':old['public_labels'],'original_manifest':old['original_manifest'],
        'bank_manifest':old['bank_manifest'],'bank_template':old['bank_template'],'legacy_root':str(TASK),
        'root_lease':str(TASK/'performance-window.json'),'coordinator_registration':qualified['coordinator_registration'],
        'lease_paths':peers,'metadata_external_files':metadata,'native_external_files':native,
        'engineering_admission':None,'admission_missing':'Original M11 actual same-build handler OFF/ON/final adoption and lead/coordinator exact CFG/input engineering admission. Current18/63 is component only. No old891 public/race transfer.',
        'native_path':'New performance path not run; inherited registry+Job kernel actually used by component only.'}
    save(ROOT/'PLAN.json',plan);save(ROOT/'BINDINGS.json',binding)
    draft={'state':'DRAFT_FOR_CACHE_LEAD_MERGE_ONLY_NOT_REQUESTED','run_id':plan['run_id'],'owner':plan['run_id'],
        'owner_thread':'01a1d1f8-f6c1-7b43-888b-d54d3aba4a66','required_signer':'01a1d26f-bfb4-7330-a17d-5cbcddcda329',
        'scope':[plan['run_id']],'run_kind':plan['run_kind'],'single_use':True,'no_concurrent_heavy_jobs':True,
        'nonce':None,'ticket_id':None,'not_before_unix':None,'expires_unix':None,
        'source_zip_sha256':binding['source_zip_sha256'],'source_map_sha256':binding['source_map_sha256'],
        'binaries':binding['binaries'],'arm_order':plan['arm_order'],'diagnostic_modes':plan['diagnostic_modes'],
        'concurrency':32,'dispatch_seconds_per_arm':60,'request_drain_seconds':120,'gateway_stop_seconds':8,
        'limits':limits,'ports':plan['ports'],'full_cfg_sha256':{n:v['sha256'] for n,v in plan['configs'].items()},
        'plan_sha256':sha(ROOT/'PLAN.json'),'bindings_sha256':sha(ROOT/'BINDINGS.json'),'package_manifest_sha256':None,
        'entry':[sys.executable,'-B',str(ROOT/'performance_controller.py'),'run','--grant','<NEW_REVIEWED_GRANT>','--grant-sha256','<NEW_EXTERNAL_SHA>'],
        'finalize_after_actual_actor_exit':[sys.executable,'-B',str(ROOT/'performance_controller.py'),'finalize','--grant-sha256','<SAME_NEW_EXTERNAL_SHA>'],
        'not_submitted':'Cache lead merges M11, applicable same-source qualification/fullCFG/resources before any window request. This draft rejects run while admission is absent; consumed Go ticket never reused.'}
    save(ROOT/'NATIVE-TICKET-REQUEST.json',draft)
    print(json.dumps({'state':plan['state'],'native':'NOT_RUN','heavy_bank_model_input_hashes':'DEFERRED_TO_NEW_SIGNED_PREFLIGHT','Python_package_pins':len(package_files)}))

if __name__=='__main__':main()
