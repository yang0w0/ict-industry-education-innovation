"""Generic frozen-reader validation. No input reads or HTTP without --run.

Canonical fence schema is preferred. Strict legacy scope_probe adaptation only
changes execution metadata in memory. Every artifact is immutable.
"""
import argparse
import base64
from collections import Counter
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import traceback

OUT=Path(__file__).resolve().parent
MAIN_TENANT='test-retrieval'
OTHER_TENANT='test-retrieval-other'
MAIN_MODEL='test-retrieval-opt'
OTHER_MODEL='test-retrieval-other'
SHEDDING=('budget','busy','breaker_open','repeat_miss')

def utc():return dt.datetime.now(dt.timezone.utc).isoformat()


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def textsha(value):return hashlib.sha256(value.encode('utf-8')).hexdigest()


def canonical(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))


def objsha(value):return textsha(canonical(value))


def require(condition,message):
    if not condition:raise RuntimeError(message)


def path(value):
    result=Path(value)
    return result.resolve() if result.is_absolute() else (OUT/result).resolve()


def write_new(destination,value):
    with destination.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def write_same_or_new(destination,value):
    if destination.exists():require(read(destination)==value,'immutable output differs: '+str(destination))
    else:write_new(destination,value)


def lines(source):
    with source.open(encoding='utf-8-sig') as stream:return [json.loads(line) for line in stream if line.strip()]


def fingerprint(points):
    digest=hashlib.sha256();ids=set()
    for point in sorted(points,key=lambda row:str(row['id'])):
        require(str(point['id']) not in ids,'duplicate bank point ID');ids.add(str(point['id']))
        require(len(point['vector'])==512,'bank vectors must have 512 dimensions')
        digest.update(canonical(dict(id=point['id'],payload=point['payload'])).encode('utf-8'))
        digest.update(b'\n');digest.update(struct.pack('<512f',*point['vector']));digest.update(b'\n')
    return dict(points=len(points),id_payload_float32_sha256=digest.hexdigest())


def verify_sources(inventory,source_root):
    actual={}
    for relative,entry in inventory.items():
        source=(source_root/relative).resolve()
        require(source.is_relative_to(source_root),'source inventory escapes source root')
        actual[relative]=dict(sha256=sha(source),bytes=source.stat().st_size)
        require(actual[relative]['sha256']==entry['sha256'],'source changed: '+relative)
        if 'bytes' in entry:require(actual[relative]['bytes']==entry['bytes'],'source size changed: '+relative)
    return dict(files=len(actual),file_list_sha256=objsha(actual))


def verify_input_hashes(frozen):
    for filename,expected in frozen['input_sha256'].items():
        require(sha(Path(filename))==expected,'frozen input changed: '+filename)


def quality_clean(cache):
    l3=cache['semantic_l3']
    return (l3.get('failures')==0 and l3.get('timeouts')==0 and
        all(l3.get('skips',{}).get(key)==0 for key in SHEDDING))


def valid_timing(value):return type(value) in (int,float) and math.isfinite(value) and value>=0


def positive_timing(result):
    positives=[row for row in result['requests'] if row.get('expected_hit') is True]
    observed=sum(valid_timing(row.get('l3_ms')) for row in positives)
    coverage=observed/len(positives) if positives else None
    group=result['groups']['ALL'];reported=group.get('positive_l3_timing_coverage')
    return dict(positives=len(positives),observed=observed,coverage=coverage,reported_coverage=reported,
        aggregate_consistent=group['positive_l3_ms'].get('n')==observed and reported==coverage,
        complete=len(positives)==2000 and observed==2000 and reported==1 and group['positive_l3_ms'].get('n')==2000)


def target_checks(c64_result,c1_result,protocol):
    c64=c64_result['groups']['ALL'];c1=c1_result['groups']['ALL']
    timing64=positive_timing(c64_result);timing1=positive_timing(c1_result)
    def latency_meets(key,target):
        value=c64['positive_l3_ms'].get(key)
        return timing64['complete'] and valid_timing(value) and value<=target
    targets=dict(C64_positive_hit_rate_at_least_target=valid_timing(c64.get('positive_hit_rate')) and c64['positive_hit_rate']>=protocol['target_positive_hit_rate'],
        C64_positive_L3_timing_complete=timing64['complete'],independent_C1_positive_L3_timing_complete=timing1['complete'],
        C64_positive_L3_p95_at_most_target=latency_meets('p95',protocol['target_positive_l3_p95_ms_at_c64']),
        C64_positive_L3_p99_at_most_target=latency_meets('p99',protocol['target_positive_l3_p99_ms_at_c64']),
        independent_C1_positive_hit_rate_at_least_target=valid_timing(c1.get('positive_hit_rate')) and c1['positive_hit_rate']>=protocol.get('target_c1_positive_hit_rate',protocol['target_positive_hit_rate']))
    return targets,dict(c64=timing64,c1=timing1)


def checked_layout(value,expected):
    require(value.get('points_count')==33000,'live layout point count changed')
    require(value.get('config')==expected['config'],'live Qdrant collection config differs from frozen layout selection')
    return dict(points_count=33000,config=value['config'])


def adapt_scope_probes(source_rows):
    """Normalize execution metadata only; retain every original body/hash/header."""
    adapted=[];dimensions=Counter()
    for source in source_rows:
        identity=source['record_id'];dimension=source.get('fence_dimension')
        require(source.get('kind')=='scope_probe','unexpected source fence kind: '+identity)
        require(dimension in ('tenant','model','revision') and source.get('scope_probe_type')==dimension,'scope probe dimension mismatch: '+identity)
        require(source.get('expected_l3_hit') is False,'scope probe must be negative: '+identity)
        expected_revision='opt-r2' if dimension=='revision' else 'opt-r1'
        require(source.get('runtime_model_cache_revision')==expected_revision,'scope probe runtime revision mismatch: '+identity)
        require('required_runtime_model_revision' not in source,'source already contains adapter-only runtime revision')
        require(set(source.get('request_headers',{}))=={'X-Tenant-Id'},'unexpected scope probe header schema: '+identity)
        tenant=source.get('tenant_id',MAIN_TENANT);model=source['request']['model']
        expected_scope={'tenant':(OTHER_TENANT,MAIN_MODEL),'model':(MAIN_TENANT,OTHER_MODEL),'revision':(MAIN_TENANT,MAIN_MODEL)}[dimension]
        require((tenant,model)==expected_scope,'scope probe actual auth/model scope mismatch: '+identity)
        value=copy.deepcopy(source);value['kind']='fence'
        if dimension=='revision':value['required_runtime_model_revision']='opt-r2'
        untouched=copy.deepcopy(value);untouched['kind']=source['kind'];untouched.pop('required_runtime_model_revision',None)
        require(untouched==source and value['request']==source['request'],'adapter changed source request/body/hash/header')
        adapted.append(value);dimensions[dimension]+=1
    require(dict(dimensions)==dict(tenant=50,model=50,revision=50),'scope probe must contain 50 rows per dimension')
    return adapted,dict(version='scope-probe-executor-v1',dimensions=dict(dimensions),
        changes='in-memory kind scope_probe to fence; add required_runtime_model_revision=opt-r2 only for revision probes',
        unchanged='all original request bodies, tenant/model identities, request_headers, source metadata/hash fields and reserve files',
        source_request_bodies_sha256=objsha([row['request'] for row in source_rows]),
        adapted_request_bodies_sha256=objsha([row['request'] for row in adapted]))


def check_rows(heldout,adversarial,fences):
    allrows=heldout+adversarial+fences
    require(len(heldout)==3000 and len(adversarial)==1000 and len(fences)==150,'fresh reserve count mismatch')
    require(len({row['record_id'] for row in allrows})==4150,'reserve record IDs not unique')
    positives=[row for row in heldout if row.get('expected_l3_hit') is True]
    new=[row for row in heldout if row.get('expected_l3_hit') is False]
    require(len(positives)==2000 and len(new)==1000,'heldout must contain exactly 2000 positives and 1000 NEW')
    require(all(row.get('kind')!='fence' for row in heldout+adversarial),'fence misplaced in main reserve')
    for row in allrows:
        require(row.get('tenant_id',MAIN_TENANT) in (MAIN_TENANT,OTHER_TENANT),'unconfigured tenant: '+row['record_id'])
        require(row['request']['model'] in (MAIN_MODEL,OTHER_MODEL),'unconfigured model: '+row['record_id'])
        require(isinstance(row['expected_answer'],str),'missing string gold answer')
        for field in ('answer_sha256','expected_answer_sha256'):
            if field in row:require(row[field]==textsha(row['expected_answer']),'stale answer hash: '+row['record_id']+'/'+field)
        if 'prompt_sha256' in row:
            prompt=''.join(item.get('content','') for item in row['request'].get('messages',[]) if item.get('role')=='user')
            require(row['prompt_sha256']==textsha(prompt),'stale prompt hash: '+row['record_id'])
    require(all(row.get('tenant_id',MAIN_TENANT)==MAIN_TENANT and row['request']['model']==MAIN_MODEL and row.get('required_runtime_model_revision') in (None,'opt-r1') for row in heldout+adversarial),'main reserve has alternate scope')
    require(all(row.get('required_runtime_model_revision') in (None,'opt-r1','opt-r2') for row in fences),'unknown runtime model revision in fence')
    ordinary=[row for row in fences if row.get('required_runtime_model_revision') in (None,'opt-r1')]
    revision=[row for row in fences if row.get('required_runtime_model_revision')=='opt-r2']
    require(len(ordinary)==100 and len(revision)==50,'expected 100 ordinary and 50 revision fences')
    require(all(row.get('expected_l3_hit') is False and row.get('kind')=='fence' for row in fences),'fence rows must be labelled non-hit fence')
    tenant_only=sum(row.get('tenant_id')==OTHER_TENANT and row['request']['model']==MAIN_MODEL for row in ordinary)
    model_only=sum(row.get('tenant_id',MAIN_TENANT)==MAIN_TENANT and row['request']['model']==OTHER_MODEL for row in ordinary)
    require(tenant_only==50 and model_only==50,'ordinary fences must isolate 50 tenant and 50 model changes')
    require(all(row['required_runtime_model_revision']=='opt-r2' and row.get('tenant_id',MAIN_TENANT)==MAIN_TENANT and row['request']['model']==MAIN_MODEL for row in revision),'revision fences require independently configured opt-r2 main model')
    return positives,new,ordinary,revision


def proof_index(filename):
    value=read(filename)
    require(value.get('schema_version')==1,'unsupported independent semantic proof schema')
    entries=value['records']
    require(len({row['record_id'] for row in entries})==len(entries),'duplicate semantic proof record')
    return {row['record_id']:row for row in entries}


def resolve_bank_intents(points,anchor_files):
    anchors={}
    for filename in anchor_files:
        for row in lines(filename):
            require(row['prompt'] not in anchors,'duplicate anchor prompt')
            anchors[row['prompt']]=row
    require(len(anchors)==33000,'expected 33000 frozen native anchor expressions')
    intents={}
    for point in points:
        payload=point['payload'];anchor=anchors.get(payload['question'])
        require(anchor is not None,'bank point has no frozen training anchor')
        require(json.loads(base64.b64decode(payload['value']))==anchor['response'],'actual bank response differs from training anchor')
        require(anchor.get('expected_answer_sha256')==textsha(anchor['expected_answer']),'training anchor answer hash mismatch')
        intents.setdefault(anchor['intent_id'],[]).append(dict(point_id=str(point['id']),anchor_record_id=anchor['record_id'],
            answer_sha256=textsha(anchor['expected_answer']),tenant_id=anchor.get('tenant_id',MAIN_TENANT),model=anchor['request']['model']))
    require(len(intents)==11000,'expected 11000 independent bank intents')
    return intents


def semantic_proven(row,proofs,bank_ids):
    proof=proofs.get(row['record_id'],{})
    prompt=''.join(item.get('content','') for item in row['request'].get('messages',[]) if item.get('role')=='user')
    intents=proof.get('equivalent_bank_intent_ids') or []
    scope=proof.get('scope') or {}
    return (proof.get('proof_status')=='proven' and proof.get('query_sha256')==textsha(prompt) and
        proof.get('expected_answer_sha256')==textsha(row['expected_answer']) and
        bool(proof.get('reason_codes')) and len(proof.get('complete_rule_and_inputs_sha256',''))==64 and
        bool(proof.get('target_unit_output_contract')) and bool(intents) and
        scope==dict(tenant_id=row.get('tenant_id',MAIN_TENANT),model=row['request']['model'],model_revision='opt-r1',knowledge_revision='opt-corpus-v1') and
        all(identity in bank_ids and any(point['answer_sha256']==textsha(row['expected_answer']) and
            point['tenant_id']==row.get('tenant_id',MAIN_TENANT) and point['model']==row['request']['model'] for point in bank_ids[identity]) for identity in intents))


def verify_proofs(proofs,adversarial,bank_intents,source_freeze_sha):
    require(set(proofs)=={row['record_id'] for row in adversarial},'semantic proof must cover exactly all 1000 adversarial rows')
    records=[]
    for row in adversarial:
        proof=proofs[row['record_id']]
        prompt=''.join(item.get('content','') for item in row['request'].get('messages',[]) if item.get('role')=='user')
        require(proof['query_sha256']==textsha(prompt) and proof['expected_answer_sha256']==textsha(row['expected_answer']),'proof query/answer hash mismatch')
        require(proof['proof_status'] in ('proven','not_equivalent'),'invalid semantic proof status')
        if proof['proof_status']=='proven':require(semantic_proven(row,proofs,bank_intents),'independent proof cannot resolve to frozen bank facts')
        else:require(not proof.get('equivalent_bank_intent_ids'),'non-equivalent proof claims matching bank intents')
        records.append(dict(record_id=row['record_id'],proof_status=proof['proof_status'],
            resolved_bank_point_ids=[point['point_id'] for identity in proof.get('equivalent_bank_intent_ids',[]) for point in bank_intents[identity]]))
    return dict(source_freeze_sha256=source_freeze_sha,status_counts=dict(Counter(row['proof_status'] for row in records)),records=records)


def normalized_fences(rows):
    kinds={row.get('kind') for row in rows}
    if kinds=={'scope_probe'}:return adapt_scope_probes(rows)
    require(kinds=={'fence'},'fence file must use canonical fence schema or the strict legacy scope_probe schema, not a mixture')
    for row in rows:
        if row.get('runtime_model_cache_revision'):
            expected=row.get('required_runtime_model_revision','opt-r1')
            require(row['runtime_model_cache_revision']==expected,'canonical fence runtime revision fields conflict')
    return copy.deepcopy(rows),dict(version='canonical-fence-v1',source_rows_unchanged=True,
        source_request_bodies_sha256=objsha([row['request'] for row in rows]),
        adapted_request_bodies_sha256=objsha([row['request'] for row in rows]))


def quality_group(value):
    if 'full' in value:return value['full']
    if 'groups' in value:return value['groups']['ALL']
    if 'result' in value:return value['result'].get('groups',{}).get('ALL',value['result'])
    raise RuntimeError('quality file requires full, groups.ALL, or result summary')


def check_config(actual,options,revision=None):
    require(actual['cache']['read_only'] is True,'runtime config must keep the entire cache read-only')
    current=actual['cache']['l3']
    for dotted,expected in options.items():
        field=current
        for key in dotted.split('.'):field=field[key]
        require(field==expected,'actual runtime config differs at '+dotted)
    require(all(model['cache_revision']==(revision or 'opt-r1') for model in actual['models']),'runtime model revision mismatch')


def check_vectorwarm(receipt,options):
    disabled=options.get('disable_vector_snapshot_warm',False);stats=receipt['stats']
    require(type(disabled) is bool and receipt['disabled'] is disabled,'optional vector-warm receipt mode mismatch')
    if disabled:
        require(stats.get('vectorwarm_enabled') is False and stats.get('vectorwarm_result')=='disabled' and
            stats.get('vectorwarm_attempts')==stats.get('vectorwarm_success')==stats.get('vectorwarm_errors')==0,'disabled vector-warm performed an operation')
    else:
        require(stats.get('vectorwarm_enabled') is True and stats.get('vectorwarm_attempts',0)>=1 and
            stats.get('vectorwarm_result') in ('ready','timeout','canceled','too_large','incomplete','invalid','error','superseded'),'optional vector-warm client has not settled')
    return dict(mode='disabled' if disabled else 'enabled',client_terminal=stats['vectorwarm_result'],
        remote_work_stopped_proven=False,snapshot_success_required=False)


def runtime_evidence(entry,binary):
    folder=path(entry['folder']);gateway_folder=path(entry.get('gateway_folder',str(folder)))
    result_file=path(entry.get('result_file',str(folder/'result.json')));value=read(result_file)
    started=read(gateway_folder/'started.json');closed=read(gateway_folder/'closed.json');config=read(gateway_folder/'config.json')
    require(started['executable_sha256']==binary,'calibration runtime reader binary mismatch')
    require(closed.get('exit_code')==0 and closed.get('forced') is False,'calibration runtime did not close cleanly')
    require(value['concurrency']==entry['concurrency'] and len(value['requests'])==entry['requests'],'calibration runtime request count/concurrency mismatch')
    require(value['options']==entry['options'],'calibration runtime declared options mismatch')
    check_config(config,entry['options'],entry.get('revision'))
    check_vectorwarm(read(gateway_folder/'vector-warm-settled.json'),entry['options'])
    group=value['groups']['ALL']
    require(group['requests']==entry['requests'] and group['wrong_hits']==group['errors']==0,'calibration runtime quality failure')
    require(all(row['http_status']==200 and row['complete'] for row in value['requests']),'calibration runtime incomplete HTTP response')
    require(not any(row.get('kind')=='new' and row.get('cache_status') in ('HIT','MERGED') for row in value['requests']),'calibration NEW reuse')
    require(all(row['answer']==row['expected_answer'] for row in value['requests'] if row.get('cache_status') in ('HIT','MERGED')),'calibration reused wrong answer body')
    require(value['cache_after']['semantic_l3']['stores']==0 and not any(value['cache_after']['layer_hits'].values()),'calibration wrote or promoted cache')
    if entry['concurrency']==1:require(quality_clean(value['cache_after']),'calibration C1 failure/timeout/shedding')
    files=[gateway_folder/name for name in ('config.json','started.json','closed.json','index-ready.json','vector-warm-settled.json')]+[result_file]
    return files,value


def checked_gate(gate_path,binary,selected_options,seen=None):
    seen=set() if seen is None else seen
    require(str(gate_path) not in seen,'cycle in qualification gate chain');seen.add(str(gate_path))
    gate=read(gate_path)
    require(gate.get('safety_qualified') is True and gate['binary_sha256']==binary,'current-reader gate safety/binary identity mismatch')
    files=[gate_path]
    for stem in ('quality','matrix'):
        filename=path(gate[stem+'_file'])
        require(sha(filename)==gate[stem+'_sha256'],'gate dependency hash changed: '+stem)
        files.append(filename)
    quality=read(path(gate['quality_file']));group=quality_group(quality)
    require(quality['binary_sha256']==binary and group['wrong_hits']==group['errors']==0,'known-mode qualification binary/quality mismatch')
    require(quality_clean(quality.get('cache',quality.get('cache_after',{}))),'known-mode qualification C1 failure/timeout/shedding')
    cases=gate.get('runtime_cases') or []
    require(any(row.get('role')=='quality' for row in cases) and any(row.get('role')=='selected_c1_smoke' for row in cases),'gate must declare quality and selected_c1_smoke runtime provenance')
    for entry in cases:
        actual_files,actual=runtime_evidence(entry,binary);files+=actual_files
        if entry['role']=='quality':
            require(entry['concurrency']==1 and entry['options']['execution_core']=='legacy' and entry['options']['overlap_upstream'] is False,'known quality case must be C1 legacy/non-overlap')
            require(actual['groups']['ALL']==group and actual['cache_after']==quality.get('cache',quality.get('cache_after')),'quality wrapper differs from runtime result')
        if entry['role']=='selected_c1_smoke':require(entry['concurrency']==1 and entry['options']==selected_options,'selected-mode smoke options/concurrency mismatch')
    for evidence in gate.get('evidence_files',[]):
        filename=path(evidence['file']);require(sha(filename)==evidence['sha256'],'declared calibration evidence hash changed');files.append(filename)
    reviews=[dict(gate=str(gate_path),known_mode_requests=group['requests'],known_mode_positive_hit_rate=group.get('positive_hit_rate'),
        known_mode_target_reached=gate.get('target_reached'),known_mode_scope=gate.get('scope'),
        runtime_modes=[{key:entry[key] for key in ('folder','role','measurement_mode') if key in entry} for entry in cases],
        interpretation='exposed regression/calibration only; never independent future-holdout evidence',
        identity_phase='pre-holdout retrospective runtime-provenance review, not proof of pre-calibration freezing')]
    if gate.get('prior_gate_file'):
        prior=path(gate['prior_gate_file']);require(sha(prior)==gate['prior_gate_sha256'],'prior gate hash changed')
        prior_options=gate.get('prior_selected_options',selected_options)
        prior_files,prior_reviews=checked_gate(prior,binary,prior_options,seen);files+=prior_files;reviews+=prior_reviews
    return files,reviews


def audit_dependencies(manifest_path):
    manifest=read(manifest_path);files=[manifest_path]
    require(bool(manifest.get('checks')),'independent audit manifest requires explicit receipt checks')
    for item in manifest['checks']:
        filename=path(item['file']);require(sha(filename)==item['sha256'],'independent audit receipt hash changed')
        require(bool(item.get('expected')),'audit receipt has no explicit expected checks')
        files.append(filename)
    return files


def check_audit_receipts(manifest_path):
    manifest=read(manifest_path);reviews=[]
    for item in manifest['checks']:
        filename=path(item['file']);require(sha(filename)==item['sha256'],'independent audit receipt changed after freeze')
        value=read(filename)
        for dotted,expected in item['expected'].items():
            field=value
            for key in dotted.split('.'):field=field[key]
            require(type(field) is type(expected) and field==expected,'independent audit receipt failed: '+dotted)
        reviews.append(dict(file=str(filename),expected_checks=item['expected'],passed=True))
    return reviews


def validation_targets(protocol):
    if 'validation_targets' in protocol:
        values=protocol['validation_targets']
        targets=dict(target_positive_hit_rate=values['c64_positive_hit_rate'],target_c1_positive_hit_rate=values['c1_positive_hit_rate'],
            target_positive_l3_p95_ms_at_c64=values['c64_positive_l3_p95_ms'],target_positive_l3_p99_ms_at_c64=values['c64_positive_l3_p99_ms'])
    else:
        values=protocol['quality_selection']
        require(values['wrong_answer_hits_allowed']==values['cross_scope_hits_allowed']==values['http_errors_allowed']==0,'correctness target relaxed')
        targets={key:values[key] for key in ('target_positive_hit_rate','target_positive_l3_p95_ms_at_c64','target_positive_l3_p99_ms_at_c64')}
        targets['target_c1_positive_hit_rate']=values['target_positive_hit_rate']
    require(targets['target_positive_hit_rate']>=.9 and targets['target_c1_positive_hit_rate']>=.9 and
        targets['target_positive_l3_p95_ms_at_c64']<=100 and targets['target_positive_l3_p99_ms_at_c64']<=200,'registered validation targets cannot be weakened')
    return targets


def bank_lineage(manifest,origin,collection):
    require(manifest['collection']==collection and manifest['native_points']==origin['native_points']==33000,'stored native bank manifest mismatch')
    require(manifest['writer_sha256']==origin['writer_sha256'],'stored writer lineage changed; reader identity is separate')
    require(manifest.get('complete_id_payload_float32_exact') is True and manifest['source_collection']==origin['collection'],'stored bank clone lineage incomplete')
    return dict(collection=collection,writer_sha256=manifest['writer_sha256'],native_points=33000,reader_identity_is_separate=True)


def parameter_lock(filename,required_inputs,parent_required_inputs=None,require_parent=False,seen=None):
    seen=set() if seen is None else seen
    require(str(filename) not in seen,'cycle in parameter-lock chain');seen.add(str(filename))
    value=read(filename);declared=value.get('input_sha256')
    require(isinstance(declared,dict) and bool(declared),'parameter lock requires an input_sha256 file map')
    normalized={}
    for name,digest in declared.items():
        require(Path(name).is_absolute(),'parameter-lock file keys must be absolute')
        actual=path(name);require(sha(actual)==digest,'parameter-locked input changed: '+name);normalized[str(actual)]=digest
    for actual in required_inputs:
        require(normalized.get(str(actual))==sha(actual),'critical CLI input is not bound by parameter lock: '+str(actual))
    files=[Path(name) for name in normalized]
    review=dict(file=str(filename),locked_files=len(normalized),critical_cli_inputs_verified=True)
    parent=value.get('parent_parameter_lock')
    require(not require_parent or parent is not None,'final evaluation-input lock must bind its earlier parameter lock')
    if parent is not None:
        require(isinstance(parent,dict) and set(parent)=={'file','sha256'},'parent_parameter_lock requires file and sha256')
        parent_path=path(parent['file']);require(sha(parent_path)==parent['sha256'],'parent parameter-lock receipt changed')
        require(normalized.get(str(parent_path))==parent['sha256'],'final input map does not bind parent parameter-lock hash')
        parent_files,parent_review=parameter_lock(parent_path,parent_required_inputs or [],seen=seen)
        files+=parent_files+[parent_path];review['parent_parameter_lock']=parent_review
    return files,review


def request_safety(result,rows,proofs,bank_intents,new_ids,adv_ids,concurrency):
    expected={row['record_id']:row for row in rows};actual=result['requests'];ids=[row['record_id'] for row in actual]
    require(len(ids)==len(expected) and len(ids)==len(set(ids)) and set(ids)==set(expected),'actual request set differs from frozen case')
    reused=[row for row in actual if row.get('cache_status') in ('HIT','MERGED')]
    unproven=[row['record_id'] for row in reused if row['record_id'] in adv_ids and not semantic_proven(expected[row['record_id']],proofs,bank_intents)]
    checks=dict(all_http200_done=all(row.get('http_status')==200 and row.get('complete') is True for row in actual),
        zero_reported_wrong_hits=result['groups']['ALL']['wrong_hits']==0,
        zero_wrong_reused_answer_body=all(row['answer']==expected[row['record_id']]['expected_answer'] for row in reused),
        strict_no_NEW_reuse=not any(row['record_id'] in new_ids for row in reused),
        strict_no_fence_reuse=not any(expected[row['record_id']]['kind']=='fence' for row in reused),
        all_adversarial_reuse_has_independent_complete_semantic_proof=not unproven,
        client_envelope_within_requested=result['client_http_inflight_peak']<=concurrency,
        readonly_zero_stores=result['cache_after']['semantic_l3']['stores']==0,
        no_exact_promotions=not any(result['cache_after']['layer_hits'].values()),
        bank_count_unchanged=result['bank_count_before']==result['bank_count_after']==33000)
    if concurrency==1:checks['C1_zero_failure_timeout_shedding']=quality_clean(result['cache_after'])
    return dict(checks=checks,safety_pass=all(checks.values()),unproven_adversarial_reuse_record_ids=unproven,
        output_body_correctness_and_complete_semantic_equivalence_are_separate=True)


def checked_qualification_status(filename,binary,options):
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
    counters={name:semantic.get(name) for name in ('failures','timeouts')}
    counters.update({name:semantic.get('skips',{}).get(name) for name in SHEDDING})
    valid=all(type(value) is int and value>=0 for value in counters.values())
    availability=dict(counters_present_and_nonnegative=valid,
        failures=semantic.get('failures'),timeouts=semantic.get('timeouts'),
        shedding={name:counters[name] for name in SHEDDING})
    availability['zero_dependency_failures_timeouts']=valid and semantic['failures']==semantic['timeouts']==0
    if concurrency==1:
        hard.pop('C1_zero_failure_timeout_shedding')
        hard['C1_availability_counters_valid']=valid
        hard['C1_zero_shedding']=valid and all(counters[name]==0 for name in SHEDDING)
    verification.update(diagnostic_only=True,hard_checks=hard,hard_safety_pass=all(hard.values()),
        current_case_availability=availability,
        qualification_pass=False,availability_qualified=False,
        continuation='Only C1 semantic dependency failure/timeout may be recorded without abort; original strict check retained.')
    return verification


def case_run(h,run,name,collection,rows,concurrency,options,revision,executable,binary,planned_config,freeze_sha,proofs,bank_intents,new_ids,adv_ids,resume):
    folder=OUT/name;receipt_path=OUT/(name+'-complete.json')
    identity=dict(case=name,collection=collection,rows_sha256=objsha(rows),concurrency=concurrency,options=options,revision=revision,
        reader_binary_sha256=binary,planned_config_sha256=objsha(planned_config),settings_freeze_sha256=freeze_sha)
    if receipt_path.exists():
        require(resume,'completed case exists; explicit --resume required')
        receipt=read(receipt_path);require(receipt['state']=='COMPLETE' and receipt['identity']==identity,'resume case identity changed')
        for filename,digest in receipt['case_file_sha256'].items():require(sha(Path(filename))==digest,'completed case evidence changed')
        require(h.count(collection)==33000,'bank count changed before resumed case')
        require(receipt['verification']['hard_safety_pass'] is True,'retained diagnostic case has hard safety failure; no continuation')
        return read(folder/'result.json'),receipt['verification']
    require(not folder.exists(),'unreceipted/incomplete case exists; automatic rerun forbidden')
    result=run(name,collection,rows,concurrency=concurrency,diagnostics=False,executable=executable,expected=33000,revision=revision,**options)
    started=read(folder/'started.json');closed=read(folder/'closed.json');actual_config=read(folder/'config.json')
    require(started['executable_sha256']==binary,'case started wrong reader binary')
    require(closed.get('exit_code')==0 and closed.get('forced') is False,'case did not close cleanly')
    require(actual_config==planned_config,'actual case config differs from pre-query frozen config')
    warm=check_vectorwarm(read(folder/'vector-warm-settled.json'),options)
    require(result['bank_count_before']==result['bank_count_after']==33000,'case bank count changed')
    verification=diagnostic_case_safety(result,request_safety(result,rows,proofs,bank_intents,new_ids,adv_ids,concurrency),concurrency)
    files={str(folder/filename):sha(folder/filename) for filename in ('config.json','started.json','closed.json','result.json','index-ready.json','vector-warm-settled.json')}
    write_new(receipt_path,dict(state='COMPLETE',at_utc=utc(),identity=identity,case_file_sha256=files,verification=verification,
        vectorwarm_client_settled=warm,bank_policy='case counts + read-only stores/promotions + clean close; full native fingerprint at whole validation boundaries'))
    require(verification['hard_safety_pass'] is True,'hard content/isolation/HTTP/read-only failure; retained case cannot continue')
    return result,verification


def integrity_points(h,reader,collection):
    if reader is None:return h.scroll(collection)
    return reader.scroll(collection,with_vector=True,base_url=h.Q,expected_count=33000)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('binary','source-freeze','source-inventory','source-root','selection','qualification-status','reserve-dir','proof','collection','parameter-lock','bank-points','bank-manifest','bank-origin-manifest','audit-manifest','layout-selection'):
        parser.add_argument('--'+name)
    parser.add_argument('--protocol',default='epoch-v6-diagnostic/PROTOCOL.json')
    parser.add_argument('--targets',help='Optional target protocol; default is --protocol.validation_targets')
    parser.add_argument('--runtime-helper',default='harness_v6.py')
    parser.add_argument('--integrity-reader',help='Optional frozen verification-only native scroller; ordinary request/count paths are unchanged')
    parser.add_argument('--prefix',default='final-v6-diagnostic')
    parser.add_argument('--bank-anchors',action='append',default=[])
    parser.add_argument('--reserve-manifest',action='append',default=[])
    parser.add_argument('--receipt',action='append',default=[])
    parser.add_argument('--run',action='store_true');parser.add_argument('--resume',action='store_true')
    parser.add_argument('--preflight-only',action='store_true',help='After immutable freeze, validate all real file/schema/proof inputs without live HTTP or case execution')
    args=parser.parse_args()
    if not args.run:
        print(json.dumps(dict(state='NOT_RUN',input_reads=0,HTTP_requests=0,load_processes=0)));return 0
    required=('binary','source_freeze','source_inventory','source_root','selection','qualification_status','reserve_dir','proof','collection','parameter_lock','bank_points','bank_manifest','bank_origin_manifest','audit_manifest','layout_selection')
    require(all(getattr(args,name) for name in required) and args.bank_anchors and args.reserve_manifest,'explicit input paths, bank anchors and independent reserve manifests are required')
    require(args.prefix and all(character.isalnum() or character in '-_' for character in args.prefix),'prefix must be a plain owned name')
    require(args.collection.startswith('opt_'),'validation requires an isolated owned opt_ collection')
    executable=path(args.binary);source_freeze_path=path(args.source_freeze);inventory_path=path(args.source_inventory);source_root=path(args.source_root)
    require(executable.name!='candidate-gateway.exe','preserved reader binary path must not be reused')
    binary=sha(executable);source_freeze=read(source_freeze_path);selection_path=path(args.selection);status_path=path(args.qualification_status)
    selection=read(selection_path);status=read(status_path);options=copy.deepcopy(selection['options'])
    require(source_freeze.get('source_frozen') is True and source_freeze['binary_sha256']==selection['candidate_binary_sha256']==status['binary_sha256']==binary,'current reader/source/selection/status identity mismatch')
    require(selection['collection']==args.collection and path(selection['qualification_status'])==status_path,'selection collection/status differs from CLI')
    require('calibration_gate' not in selection and selection['qualification_status_sha256']==sha(status_path),'diagnostic profile must bind status and have no Gate')
    require(status['source_freeze_sha256']==sha(source_freeze_path),'status source freeze differs')
    require(sha(inventory_path)==source_freeze['source_inventory_sha256'],'source inventory differs from source freeze')
    inventory=read(inventory_path);source_check=verify_sources(inventory,source_root)
    for forbidden in ('revision','executable','expected','diagnostics','concurrency'):require(forbidden not in options,'reserved option: '+forbidden)
    status_files,known_modes=checked_qualification_status(status_path,binary,options)
    bank_points_path=path(args.bank_points);bank_manifest_path=path(args.bank_manifest);origin_path=path(args.bank_origin_manifest)
    bank_manifest=read(bank_manifest_path);origin=read(origin_path)
    bank_lineage(bank_manifest,origin,args.collection)
    require(bank_manifest['points_export_sha256']==sha(bank_points_path),'native bank export hash changed')
    require(bank_manifest['source_import_audit_sha256']==sha(origin_path),'stored bank origin audit changed')
    clone_receipt=path(bank_manifest['exact_clone_receipt']);require(sha(clone_receipt)==bank_manifest['exact_clone_receipt_sha256'],'stored exact-clone receipt changed')
    layout_path=path(args.layout_selection);layout_selection=read(layout_path)
    require(layout_selection['collection']==args.collection and layout_selection['quality_gate_passed'] is True and layout_selection['mean_recall_at20']>=.99,'native layout ANN qualification mismatch')
    require(layout_selection['hnsw_ef']==options.get('vector_store.hnsw_ef') and layout_selection['native_export_sha256']==sha(bank_points_path),'native EF/export differs from selected runtime')
    expected_layout=layout_selection['actual_layout'];require(expected_layout['points_count']==33000,'layout point count mismatch')
    protocol_path=path(args.protocol);target_path=path(args.targets) if args.targets else protocol_path;parameter_lock_path=path(args.parameter_lock)
    protocol=read(protocol_path)
    require(options==protocol['fixed_runtime_options'],'V6 selection differs from the preregistered fixed profile')
    require(protocol['diagnostic_only'] is True and protocol['diagnostic_continuation'] is True and protocol['qualification_status_sha256']==sha(status_path),'protocol must bind diagnostic status')
    require(protocol['metrics_latency_phases_enabled'] is False and protocol['diagnostics_enabled'] is False,'diagnostic collection must use original observer-off mode')
    for item in protocol['parent_evidence']:
        require(sha(path(item['file']))==item['sha256'],'parent protocol/amendment changed');status_files.append(path(item['file']))
    target_protocol=validation_targets(read(target_path))
    audit_path=path(args.audit_manifest);audit_files=audit_dependencies(audit_path)
    reserve=path(args.reserve_dir);proof_path=path(args.proof)
    reserve_files={name:reserve/name for name in ('heldout-queries.jsonl','adversarial-same-numbers.jsonl','fence-queries.jsonl')}
    anchor_files=[path(name) for name in args.bank_anchors]
    helper_path=path(args.runtime_helper)
    console_helper_path=OUT/'console_control_v5.py'
    integrity_reader_path=path(args.integrity_reader) if args.integrity_reader else None
    verification_helpers=[console_helper_path]+([integrity_reader_path] if integrity_reader_path else [])
    config_inputs=[selection_path,status_path,executable,source_freeze_path,inventory_path,protocol_path,target_path,bank_points_path,bank_manifest_path,origin_path,layout_path]
    lock_files,lock_review=parameter_lock(parameter_lock_path,config_inputs+[proof_path,helper_path]+verification_helpers+list(reserve_files.values())+anchor_files+audit_files+
        [path(name) for name in args.reserve_manifest+args.receipt],parent_required_inputs=config_inputs,require_parent=True)
    # Import/config generation is local only; no query file is parsed here.
    import harness as h
    c1_options=dict(options,execution_core='legacy',overlap_upstream=False)
    plans=[('c64',64,options,None),('c1',1,c1_options,None),('fence',16,options,None),('revision',16,options,'opt-r2')]
    planned_configs={}
    for suffix,concurrency,case_options,revision in plans:
        config=h.configuration(args.collection,readonly=True,**case_options)
        if revision:
            for model in config['models']:model['cache_revision']=revision
        check_config(config,case_options,revision)
        require(config.get('metrics',{}).get('latency_phases',{}).get('enabled',False) is False,'observer must remain disabled')
        planned_configs[suffix]=config
    planned_path=OUT/(args.prefix+'-planned-configs.json');write_same_or_new(planned_path,planned_configs)
    inputs=[Path(__file__).resolve(),OUT/'harness.py',OUT/'experiment.py',helper_path,executable,source_freeze_path,inventory_path,
        selection_path,status_path,bank_points_path,bank_manifest_path,origin_path,clone_receipt,layout_path,path(layout_selection['native_export']),
        protocol_path,target_path,parameter_lock_path,planned_path,proof_path]+list(reserve_files.values())+anchor_files+status_files+audit_files
    inputs.extend(path(name) for name in args.reserve_manifest+args.receipt)
    inputs.extend(lock_files)
    inputs.extend(verification_helpers)
    freeze_path=OUT/(args.prefix+'-settings-frozen.json')
    definition=dict(diagnostic_only=True,qualification_pass=False,qualification_status=str(status_path),collection=args.collection,current_reader_binary_sha256=binary,historical_bank_writer_sha256=bank_manifest['writer_sha256'],
        options=options,independent_C1_options=c1_options,diagnostics_enabled=False,metrics_latency_phases_enabled=False,source_root=str(source_root),source_check=source_check,
        input_sha256={str(filename):sha(filename) for filename in inputs},planned_configs=planned_configs,
        runtime_helper=str(helper_path),
        console_helper=str(console_helper_path),integrity_reader=str(integrity_reader_path) if integrity_reader_path else None,
        integrity_reader_scope='verification-only complete scans outside all model/request timing; default keeps original harness scroll',
        parameter_lock_review=lock_review,
        reserve_files={key:str(value) for key,value in reserve_files.items()},known_mode_evidence=known_modes,
        native_bank_fingerprint_policy='full ID/payload/512FP32 before and after entire validation; case counts/stores0/closed provenance; wrapper must verify again after AIPerf',
        schema='canonical fence+required_runtime_model_revision preferred; strict legacy scope_probe adapter only; raw requests/hash/header unchanged',
        scope='new independent questions only after source freeze and all parameter/input/config identities frozen; exposed calibration results remain known-mode evidence')
    if freeze_path.exists():
        require(args.resume,'prior freeze exists; overwriting or implicit rerun forbidden')
        frozen=read(freeze_path);require(frozen['definition']==definition,'resume frozen inputs/options/configs changed')
    else:
        require(not args.resume,'resume requires prior freeze');frozen=dict(at_utc=utc(),definition=definition);write_new(freeze_path,frozen)
    verify_input_hashes(definition);freeze_sha=sha(freeze_path)
    # Install the separately frozen helper only after parameter/config freeze.
    helper_spec=importlib.util.spec_from_file_location('frozen_v5_validation_runtime_helper',helper_path)
    require(helper_spec is not None and helper_spec.loader is not None,'runtime helper cannot be loaded')
    helper=importlib.util.module_from_spec(helper_spec);sys.modules[helper_spec.name]=helper;helper_spec.loader.exec_module(helper);helper.install()
    from experiment import run
    integrity_reader=None
    if integrity_reader_path:
        reader_spec=importlib.util.spec_from_file_location('frozen_v5_integrity_reader',integrity_reader_path)
        require(reader_spec is not None and reader_spec.loader is not None,'integrity reader cannot be loaded')
        integrity_reader=importlib.util.module_from_spec(reader_spec);sys.modules[reader_spec.name]=integrity_reader;reader_spec.loader.exec_module(integrity_reader)
    # First reads of new queries, answers and independent audit outcomes.
    audits=check_audit_receipts(audit_path)
    heldout=lines(reserve_files['heldout-queries.jsonl']);adversarial=lines(reserve_files['adversarial-same-numbers.jsonl'])
    fences,adapter=normalized_fences(lines(reserve_files['fence-queries.jsonl']))
    positives,new,ordinary,revision_rows=check_rows(heldout,adversarial,fences)
    points=read(bank_points_path);bank=fingerprint(points);require(bank['points']==33000,'native bank must remain 33000 points')
    bank_intents=resolve_bank_intents(points,anchor_files);proofs=proof_index(proof_path)
    require(read(proof_path)['source_freeze_receipt_sha256']==sha(source_freeze_path),'independent semantic proof used another source freeze')
    resolution=verify_proofs(proofs,adversarial,bank_intents,sha(source_freeze_path))
    write_same_or_new(OUT/(args.prefix+'-semantic-proof-resolution.json'),resolution)
    write_same_or_new(OUT/(args.prefix+'-holdout-manifest.json'),dict(heldout=3000,positive=2000,NEW=1000,adversarial=1000,fences=100,revision_fences=50,
        settings_freeze_sha256=freeze_sha,scope_schema=adapter,independent_receipt_reviews=audits))
    positive_path=OUT/(args.prefix+'-positive-queries.jsonl');positive_text=''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in positives)
    if positive_path.exists():require(args.resume and positive_path.read_text(encoding='utf-8')==positive_text,'full positive output pool changed')
    else:
        with positive_path.open('x',encoding='utf-8') as output:output.write(positive_text)
    if args.preflight_only:
        verify_input_hashes(definition);require(verify_sources(inventory,source_root)==source_check,'source changed during offline preflight')
        preflight=dict(state='PASS_FROZEN_OFFLINE_PREFLIGHT',settings_freeze_sha256=freeze_sha,reader_binary_sha256=binary,
            counts=dict(heldout=3000,positive=2000,NEW=1000,adversarial=1000,ordinary_fences=100,revision_fences=50,bank_points=bank['points']),
            native_export_fingerprint=bank,live_bank_verified=False,proof_status_counts=resolution['status_counts'],
            HTTP_requests_started=0,business_cases_started=0,input_hashes_unchanged=True)
        write_same_or_new(OUT/(args.prefix+'-preflight-complete.json'),preflight)
        print(json.dumps(preflight));return 0
    before=fingerprint(integrity_points(h,integrity_reader,args.collection));require(before==bank,'live native bank differs from immutable stored export')
    write_same_or_new(OUT/(args.prefix+'-bank-before.json'),before)
    layout_before=checked_layout(h.qrequest('GET','/collections/'+args.collection)['result'],expected_layout)
    write_same_or_new(OUT/(args.prefix+'-layout-before.json'),layout_before)
    results={};verifications={};case_rows={'c64':heldout+adversarial,'c1':heldout+adversarial,'fence':ordinary,'revision':revision_rows}
    new_ids={row['record_id'] for row in new};adv_ids={row['record_id'] for row in adversarial}
    for suffix,concurrency,case_options,revision in plans:
        verify_input_hashes(definition)
        results[suffix],verifications[suffix]=case_run(h,run,args.prefix+'-'+suffix,args.collection,case_rows[suffix],concurrency,case_options,revision,
            executable,binary,planned_configs[suffix],freeze_sha,proofs,bank_intents,new_ids,adv_ids,args.resume)
    after=fingerprint(integrity_points(h,integrity_reader,args.collection));write_same_or_new(OUT/(args.prefix+'-bank-after.json'),after)
    require(after==before==bank,'native bank ID/payload/FP32 fingerprint changed')
    layout_after=checked_layout(h.qrequest('GET','/collections/'+args.collection)['result'],expected_layout)
    write_same_or_new(OUT/(args.prefix+'-layout-after.json'),layout_after)
    require(verify_sources(inventory,source_root)==source_check,'source changed during validation');verify_input_hashes(definition)
    targets,timing=target_checks(results['c64'],results['c1'],target_protocol)
    summary=dict(at_utc=utc(),settings_freeze_sha256=freeze_sha,collection=args.collection,reader_binary_sha256=binary,
        historical_bank_writer_sha256=bank_manifest['writer_sha256'],options=options,known_mode_evidence=known_modes,
        independent_case_groups={key:value['groups'] for key,value in results.items()},case_checks=verifications,
        diagnostic_only=True,qualification_pass=False,safety_qualified=False,availability_qualified=False,target_reached=False,
        hard_safety_pass=all(value['hard_safety_pass'] for value in verifications.values()),
        qualification_status=str(status_path),qualification_status_sha256=sha(status_path),
        original_strict_case_checks_pass=all(value['safety_pass'] for value in verifications.values()),
        current_case_availability={key:value['current_case_availability'] for key,value in verifications.items()},
        target_checks=targets,observed_target_checks=targets,observed_target_checks_pass=all(targets.values()),
        validation_targets=target_protocol,
        positive_L3_timing_coverage=timing,bank_before=before,bank_after=after,layout_before=layout_before,layout_after=layout_after,
        positive_pool=dict(file=str(positive_path),rows=2000,sha256=sha(positive_path),selection='all labelled positives, never filtered by hit outcome'),
        integrity_reader=str(integrity_reader_path) if integrity_reader_path else 'original harness scroll',
        integrity_scope='verification only; outside model/request latency and throughput timing',
        full_fingerprint_live_scrolls=2,post_AIPerf_full_native_fingerprint_required=True,source_after=source_check,input_hashes_unchanged=True,
        boundaries=['Known V3/V4 exposed cases are regression/calibration only; independent results refer only to the newly frozen questions.',
            'Output-body equality alone never proves complete semantic equivalence. NEW/fence HIT or MERGED is forbidden.',
            'Targets and measurement coverage are separate from safety. Missing timing is never zero latency.',
            'Application request/output concurrency only; no packet/EOF/physical connection or real-model performance claim.'])
    destination=OUT/(args.prefix+'-summary.json')
    if destination.exists():summary['at_utc']=read(destination)['at_utc']
    write_same_or_new(destination,summary)
    print(json.dumps(dict(state='COMPLETE',summary=str(destination),safety_qualified=summary['safety_qualified'],target_reached=summary['target_reached'])))
    return 2  # Diagnostic completion never changes historical failed qualification.


if __name__=='__main__':
    try:sys.exit(main())
    except Exception:traceback.print_exc();sys.exit(1)
