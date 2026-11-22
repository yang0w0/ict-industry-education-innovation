"""Frozen fresh-V4 validation; no reserve reads or services without --run.

Completed cases are immutable. --resume skips only hash-proven completed cases;
an incomplete case directory is never rerun automatically.
"""
import argparse
import base64
from collections import Counter
import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import traceback

OUT=Path(__file__).resolve().parent
V4_BINARY='795cc8a33b773abe306a299838a49be1e23dd453cee65ff8873f6c14851fefe7'
MAIN_TENANT='test-retrieval'
OTHER_TENANT='test-retrieval-other'
MAIN_MODEL='test-retrieval-opt'
OTHER_MODEL='test-retrieval-other'
SHEDDING=('budget','busy','breaker_open','repeat_miss')
SEMANTIC_PROOF_SHA256='681936d2763a51f5ac9a762ff212848b0401c57c3cc480eb50afbb189c65f5d4'
BASE_COLLECTION='opt_n11000_v4'
ALLOWED_COLLECTIONS=(BASE_COLLECTION,BASE_COLLECTION+'_hnsw32')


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
        independent_C1_positive_hit_rate_at_least_target=valid_timing(c1.get('positive_hit_rate')) and c1['positive_hit_rate']>=protocol['target_positive_hit_rate'])
    return targets,dict(c64=timing64,c1=timing1)


def checked_layout(value,expected):
    require(value.get('points_count')==33000,'live layout point count changed')
    require(value.get('config')==expected['config'],'live Qdrant collection config differs from frozen layout selection')
    return dict(points_count=33000,config=value['config'])


def calibration_runtime(folder,options,binary,expected_requests,expected_concurrency):
    files=[folder/name for name in ('config.json','started.json','closed.json','result.json','index-ready.json')]
    started=read(folder/'started.json');closed=read(folder/'closed.json');value=read(folder/'result.json')
    require(started['executable_sha256']==binary,'calibration runtime binary mismatch: '+str(folder))
    require(closed.get('exit_code')==0 and closed.get('forced') is False,'calibration runtime did not close cleanly')
    require(value['options']==options and value['concurrency']==expected_concurrency,'calibration runtime options/concurrency mismatch')
    require(len(value['requests'])==expected_requests and value['groups']['ALL']['requests']==expected_requests,'calibration runtime request count mismatch')
    require(value['groups']['ALL']['wrong_hits']==value['groups']['ALL']['errors']==0,'calibration runtime quality failure')
    require(all(row['http_status']==200 and row['complete'] and not(row['cache_status'] in ('HIT','MERGED') and not row['expected_hit']) for row in value['requests']),'calibration runtime HTTP/negative reuse failure')
    actual=read(folder/'config.json')['cache']['l3']
    for dotted,expected in options.items():
        field=actual
        for key in dotted.split('.'):field=field[key]
        require(field==expected,'actual calibration config differs at '+dotted)
    if expected_concurrency==1:require(quality_clean(value['cache_after']),'calibration runtime C1 failure/timeout/shedding')
    return files,value


def gate_chain(gate_path,binary,selected_options,prior_options,seen=None):
    seen=set() if seen is None else seen
    require(str(gate_path) not in seen,'cycle in prior gate chain');seen.add(str(gate_path))
    gate=read(gate_path);require(gate.get('safety_qualified') is True and gate['binary_sha256']==binary,'gate safety/binary identity mismatch')
    quality_file=path(gate['quality_file']);matrix_file=path(gate['matrix_file'])
    require(sha(quality_file)==gate['quality_sha256'] and sha(matrix_file)==gate['matrix_sha256'],'gate quality/matrix evidence changed')
    quality=read(quality_file)
    require(quality['binary_sha256']==binary and quality_clean(quality['cache']),'gate C1 qualification binary/counters mismatch')
    require(quality['full']['requests']==16400 and quality['full']['wrong_hits']==quality['full']['errors']==0,'full exposed C1 qualification incomplete/unsafe')
    require(quality['options']['execution_core']=='legacy' and quality['options']['overlap_upstream'] is False,'full C1 qualification mode changed')
    smoke_file=path(gate.get('selected_c1_smoke_file','calibration-v4-selected-c1-smoke.json'))
    require(sha(smoke_file)==gate['selected_c1_smoke_sha256'],'selected C1 smoke evidence changed')
    smoke=read(smoke_file)
    require(smoke['options']==selected_options and smoke['result']['requests']==400,'selected C1 smoke options/count mismatch')
    require(smoke['result']['wrong_hits']==smoke['result']['errors']==0 and quality_clean(smoke['cache']),'selected C1 smoke unsafe')
    smoke_files,actual_smoke=calibration_runtime(smoke_file.with_suffix(''),selected_options,binary,400,1)
    require(actual_smoke['groups']['ALL']==smoke['result'] and actual_smoke['cache_after']==smoke['cache'],'smoke wrapper differs from actual runtime evidence')
    files=[gate_path,quality_file,matrix_file,smoke_file]+smoke_files
    reviews=[dict(gate=str(gate_path),quality=str(quality_file),selected_c1_smoke=str(smoke_file),
        phase='pre-holdout final evidence review; retrospective hash checks are not proof of pre-calibration freezing')]
    if gate.get('prior_gate_file'):
        prior=path(gate['prior_gate_file']);require(sha(prior)==gate['prior_gate_sha256'],'prior gate hash mismatch')
        previous_files,previous_reviews=gate_chain(prior,binary,prior_options,prior_options,seen)
        files+=previous_files;reviews+=previous_reviews
    return files,reviews


def refresh_evidence(final_options,binary):
    source_selection_path=OUT/'selected-profile-v4.json';protocol_path=OUT/'refresh-v4-protocol.json'
    protocol=read(protocol_path);source_selection=read(source_selection_path)
    require(sha(source_selection_path)==protocol['source_selection_sha256'],'refresh source selection changed')
    require(source_selection['candidate_binary_sha256']==binary,'refresh source selection binary mismatch')
    require(protocol['order']==[15000,300000,300000,15000] and protocol['requests_each']==800 and
        protocol['concurrency']==64 and protocol['fresh_reserved_queries_read']==0,'refresh preregistration changed')
    require({key:value for key,value in final_options.items() if key!='stage1.index_refresh_ms'}==source_selection['options'],'refresh changed options beyond registered refresh interval')
    files=[source_selection_path,protocol_path,OUT/'refresh-v4-queries.jsonl',OUT/'calibrate_refresh_v4.py',
        OUT/'calibrate_v4.py',OUT/'calibration-v4-protocol.json',OUT/'calibration-v4-pool-queries.jsonl']
    matrix=read(OUT/'refresh-v4-matrix.json')
    require(len(matrix)==4 and [row['options']['stage1.index_refresh_ms'] for row in matrix]==protocol['order'],'refresh matrix is not complete ABBA')
    for row in matrix:
        folder=OUT/row['case'];runtime_folder=folder/'instance'
        runtime_files=[runtime_folder/name for name in ('config.json','started.json','closed.json','index-ready.json')]
        require(read(runtime_folder/'started.json')['executable_sha256']==binary,'refresh runtime used wrong binary')
        closed=read(runtime_folder/'closed.json');require(closed['exit_code']==0 and not closed['forced'],'refresh runtime close failure')
        actual=read(folder/'result.json')
        require(actual['options']==row['options'] and actual['groups']['ALL']==row['result'] and actual['concurrency']==64 and len(actual['requests'])==800,'refresh matrix/runtime mismatch')
        require(row['result']['positive_l3_timing_coverage']==1 and row['result']['positive_l3_ms']['n']==400,'refresh positive latency has incomplete coverage')
        configured=read(runtime_folder/'config.json')['cache']['l3']
        for dotted,expected in row['options'].items():
            field=configured
            for key in dotted.split('.'):field=field[key]
            require(field==expected,'refresh actual runtime config differs at '+dotted)
        files+=runtime_files+[folder/'result.json']
    full_files,full=calibration_runtime(OUT/'calibration-v4-full-quality',read(OUT/'calibration-v4-quality.json')['options'],binary,16400,1)
    files+=full_files
    return files,source_selection['options']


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
    require(all(row.get('tenant_id',MAIN_TENANT)==MAIN_TENANT and row['request']['model']==MAIN_MODEL and not row.get('required_runtime_model_revision') for row in heldout+adversarial),'main reserve has alternate scope')
    ordinary=[row for row in fences if not row.get('required_runtime_model_revision')]
    revision=[row for row in fences if row.get('required_runtime_model_revision')]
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


def evaluate_checks(result,rows,proofs,bank_ids,new_ids,adversarial_ids,concurrency):
    expected={row['record_id']:row for row in rows};actual=result['requests']
    ids=[row['record_id'] for row in actual]
    reused=[row for row in actual if row.get('cache_status') in ('HIT','MERGED')]
    unproven=[row['record_id'] for row in reused if row['record_id'] in adversarial_ids and not semantic_proven(expected[row['record_id']],proofs,bank_ids)]
    checks=dict(exact_request_ids=len(ids)==len(expected) and len(ids)==len(set(ids)) and set(ids)==set(expected),
        all_http200_done=all(row.get('http_status')==200 and row.get('complete') is True for row in actual),
        zero_reported_wrong_hits=result['groups']['ALL']['wrong_hits']==0,
        zero_wrong_reused_answer_body=all(row.get('answer')==expected[row['record_id']]['expected_answer'] for row in reused),
        strict_no_NEW_reuse=not any(row['record_id'] in new_ids for row in reused),
        strict_no_fence_reuse=not any(expected[row['record_id']].get('kind')=='fence' for row in reused),
        all_adversarial_reuse_has_independent_semantic_proof=not unproven,
        client_envelope_at_most_requested=result.get('client_http_inflight_peak',concurrency+1)<=concurrency,
        readonly_zero_stores=result['cache_after']['semantic_l3'].get('stores',0)==0,
        no_exact_promotions=not any(result['cache_after'].get('layer_hits',{}).values()),
        bank_count_33000=result.get('bank_count_before')==result.get('bank_count_after')==33000)
    if concurrency==1:checks['C1_zero_dependency_failure_timeout_or_shedding']=quality_clean(result['cache_after'])
    return dict(checks=checks,safety_pass=all(checks.values()),unproven_adversarial_reuse_record_ids=unproven,
        wrong_answer_body_and_semantic_equivalence_are_separate=True)


def complete_case(h,run,prefix,suffix,collection,rows,concurrency,options,executable,freeze_sha,expected_bank,proofs,bank_ids,new_ids,adversarial_ids,resume,revision=None):
    name=prefix+'-'+suffix;folder=OUT/name;receipt_path=OUT/(name+'-complete.json')
    identity=dict(case=name,collection=collection,request_rows_sha256=objsha(rows),concurrency=concurrency,options=options,
        revision=revision,executable_sha256=sha(executable),settings_freeze_sha256=freeze_sha)
    if receipt_path.exists():
        require(resume,'completed case exists; use explicit --resume: '+name)
        receipt=read(receipt_path);require(receipt['identity']==identity,'resume identity changed: '+name)
        for filename,digest in receipt['case_file_sha256'].items():require(sha(Path(filename))==digest,'completed case changed: '+filename)
        require(receipt['bank_after']==expected_bank and receipt['state']=='COMPLETE','case lacks complete bank proof')
        return read(folder/'result.json'),receipt['verification']
    require(not folder.exists(),'incomplete/unreceipted case exists; automatic rerun forbidden: '+name)
    result=run(name,collection,rows,concurrency=concurrency,executable=executable,expected=33000,revision=revision,**options)
    closed=read(folder/'closed.json');started=read(folder/'started.json')
    require(closed.get('exit_code')==0 and closed.get('forced') is False,'gateway did not close cleanly: '+name)
    require(started['executable_sha256']==V4_BINARY,'case started wrong binary')
    after=fingerprint(h.scroll(collection));require(after==expected_bank,'bank mutated in case '+name)
    verification=evaluate_checks(result,rows,proofs,bank_ids,new_ids,adversarial_ids,concurrency)
    casefiles={str(folder/filename):sha(folder/filename) for filename in ('config.json','result.json','started.json','closed.json','index-ready.json')}
    write_new(receipt_path,dict(state='COMPLETE',at_utc=utc(),identity=identity,bank_after=after,case_file_sha256=casefiles,verification=verification))
    return result,verification


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selection',default='selected-profile-v4.json')
    parser.add_argument('--gate',default='CALIBRATION-GATE-V4.json')
    parser.add_argument('--collection',default='opt_n11000_v4')
    parser.add_argument('--prefix',default='final-v4')
    parser.add_argument('--reserve-dir',default='fresh-v4')
    parser.add_argument('--reserve-manifest',action='append',default=[])
    parser.add_argument('--semantic-proof',default='fresh-v4/semantic-proof.json')
    parser.add_argument('--semantic-proof-sha256',default=SEMANTIC_PROOF_SHA256)
    parser.add_argument('--bank-anchors',action='append',default=[])
    parser.add_argument('--source-freeze',default='V4-SOURCE-FROZEN.json')
    parser.add_argument('--source-inventory',default='source-v4-after.json')
    parser.add_argument('--source-root',default=str(OUT.parent/'routecache-final-engineering-20261106'))
    parser.add_argument('--layout-amendment',default='EPOCH-V4-LAYOUT-AMENDMENT.json')
    parser.add_argument('--layout-selection',default='v4-33k/selection.json')
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    if not args.run:
        print(json.dumps(dict(state='NOT_RUN',reserve_reads=0,service_or_HTTP_started=False,
            message='Use --run only after root selection/gate/semantic-proof are ready; this invocation reads no input artifacts.')))
        return 0
    require(args.prefix and all(character.isalnum() or character in '-_' for character in args.prefix),'prefix must be a plain owned name')
    require(args.collection in ALLOWED_COLLECTIONS,'unregistered V4 validation collection')
    selection_path=path(args.selection);gate_path=path(args.gate);reserve=path(args.reserve_dir)
    source_freeze_path=path(args.source_freeze);inventory_path=path(args.source_inventory);source_root=path(args.source_root)
    selection=read(selection_path);gate=read(gate_path);source_freeze=read(source_freeze_path)
    require(selection['collection']==args.collection,'selected collection mismatch')
    executable=OUT/'bin/candidate-gateway.exe'
    require(sha(executable)==selection['candidate_binary_sha256']==gate['binary_sha256']==source_freeze['binary_sha256']==V4_BINARY,'V4 binary identity mismatch')
    require(source_freeze.get('source_frozen') is True and sha(inventory_path)==source_freeze['source_inventory_sha256'],'source inventory/freeze identity mismatch')
    require(gate.get('safety_qualified') is True,'calibration safety qualification required before opening reserve')
    quality_path=path(gate['quality_file']);matrix_path=path(gate['matrix_file'])
    require(sha(quality_path)==gate['quality_sha256'] and sha(matrix_path)==gate['matrix_sha256'],'calibration quality/matrix changed')
    quality=read(quality_path)
    require(quality['binary_sha256']==V4_BINARY,'quality calibration used different binary')
    require(quality_clean(quality.get('cache',quality.get('cache_after',{}))),'calibration C1 has failures/timeouts/shedding')
    options=copy.deepcopy(selection['options'])
    for forbidden in ('revision','executable','expected','diagnostics','concurrency'):
        require(forbidden not in options,'reserved option supplied: '+forbidden)
    refresh_files=[];prior_options=options
    if gate.get('prior_gate_file'):
        refresh_files,prior_options=refresh_evidence(options,V4_BINARY)
        require(path(read(OUT/'selected-profile-v4.json')['calibration_gate'])==path(gate['prior_gate_file']),'refresh source selection/prior gate link mismatch')
    gate_files,gate_reviews=gate_chain(gate_path,V4_BINARY,options,prior_options)
    inventory=read(inventory_path);source_check=verify_sources(inventory,source_root)
    bank_path=OUT/(args.collection+'-points.json');bank_manifest=OUT/(args.collection+'-import-audit.json')
    manifest=read(bank_manifest)
    require(manifest['collection']==args.collection and manifest['native_points']==33000 and manifest['writer_sha256']==V4_BINARY,'native bank manifest mismatch')
    inputs=[selection_path,gate_path,quality_path,matrix_path,executable,source_freeze_path,inventory_path,bank_path,bank_manifest,
        Path(__file__).resolve(),OUT/'harness.py',OUT/'experiment.py',OUT/'PROTOCOL.json',OUT/'EPOCH-V4.json',OUT/'PARAMETERS-LOCK-V4.json']
    inputs.extend(gate_files+refresh_files)
    inputs.extend(sorted(OUT.glob('EXECUTION-AMENDMENT-V4-*.json')))
    inputs.extend(OUT/f'PROTOCOL-AMENDMENT-0{number}.json' for number in range(1,5))
    layout_path=path(args.layout_amendment);layout=read(layout_path)
    inputs.append(layout_path)
    inputs.extend(sorted(OUT.glob('EPOCH-V4-LAYOUT-AMENDMENT*.json')))
    layout_selection_path=path(args.layout_selection);layout_selection=read(layout_selection_path)
    require(layout_selection['collection']==args.collection,'layout selection collection differs from gateway selection')
    require(layout_selection.get('quality_gate_passed') is True and layout_selection['mean_recall_at20']>=.99,'layout ANN recall gate has not passed')
    require(layout_selection['hnsw_ef']==options.get('vector_store.hnsw_ef'),'layout EF differs from selected runtime EF')
    require(layout_selection['native_export_sha256']==sha(bank_path),'layout selection native bank export changed')
    expected_layout=layout_selection['actual_layout']
    require(expected_layout['points_count']==33000,'layout selection has wrong point count')
    inputs.append(layout_selection_path)
    inputs.append(path(layout_selection['native_export']))
    baseline_bank_path=OUT/(BASE_COLLECTION+'-points.json');baseline_bank_manifest=OUT/(BASE_COLLECTION+'-import-audit.json')
    if args.collection!=BASE_COLLECTION:
        require(layout.get('allowed_collection')==args.collection,'clone collection lacks registered layout amendment')
        require(layout.get('source_changes_after_freeze')==0 and layout.get('fresh_reserve_queries_read_by_optimizer')==0,'layout amendment crossed frozen source/reserve boundary')
        require(manifest.get('source_collection')==BASE_COLLECTION,'clone manifest lacks original native bank lineage')
        require(manifest.get('complete_id_payload_float32_exact') is True,'clone lacks exact ID/payload/FP32 lineage attestation')
        require(manifest['points_export_sha256']==sha(bank_path) and manifest['source_points_export_sha256']==sha(baseline_bank_path) and
            manifest['source_import_audit_sha256']==sha(baseline_bank_manifest),'clone/source bank export lineage changed')
        clone_receipt=path(manifest['exact_clone_receipt'])
        require(sha(clone_receipt)==manifest['exact_clone_receipt_sha256'],'clone exact-lineage receipt changed')
        inputs.append(clone_receipt)
        inputs.extend((baseline_bank_path,baseline_bank_manifest))
    reserve_files={name:reserve/name for name in ('heldout-queries.jsonl','adversarial-same-numbers.jsonl','fence-queries.jsonl')}
    inputs.extend(reserve_files.values())
    manifests=args.reserve_manifest or [str(reserve/'audit-reserve.json'),str(reserve/'reserve-stage.json')]
    inputs.extend(path(filename) for filename in manifests)
    proof_path=path(args.semantic_proof)
    require(sha(proof_path)==args.semantic_proof_sha256,'independent semantic proof identity changed')
    inputs.append(proof_path)
    anchor_files=[path(filename) for filename in args.bank_anchors] if args.bank_anchors else [OUT/'corpus-10k-expanded/anchors.jsonl',reserve/'anchors.jsonl']
    inputs.extend(anchor_files)
    freeze_path=OUT/(args.prefix+'-settings-frozen.json')
    definition=dict(collection=args.collection,options=options,independent_C1_options=dict(options,execution_core='legacy',overlap_upstream=False),
        revision_fence='opt-r2 applied to runtime models through experiment.run(revision=...)',
        source_root=str(source_root),source_check=source_check,input_sha256={str(filename):sha(filename) for filename in inputs},
        reserve_files={key:str(value) for key,value in reserve_files.items()},semantic_proof=str(proof_path),bank_anchor_files=[str(filename) for filename in anchor_files],
        layout_amendment=str(layout_path),layout_selection=str(layout_selection_path),layout_collection=args.collection,
        calibration_evidence_review=gate_reviews,
        calibration_identity_basis='pre-holdout final review of started/config/result/closed evidence; retrospective hashes do not establish pre-calibration freezing',
        execution_schema_adapter='scope-probe-executor-v1: source scope_probe metadata only; body/hash/header unchanged',
        planned_cases={'c64':4000,'c1':4000,'fence':100,'revision':50},
        reserve_policy='Hash bytes before freezing; parse rows only after exclusive immutable freeze. No tuning on reserve outcomes.')
    if freeze_path.exists():
        require(args.resume,'prior freeze exists; overwriting or implicit rerun forbidden')
        frozen=read(freeze_path);require(frozen['definition']==definition,'resume frozen identities/settings changed')
    else:
        require(not args.resume,'--resume requires a prior immutable freeze')
        frozen=dict(at_utc=utc(),definition=definition);write_new(freeze_path,frozen)
    verify_input_hashes(definition);freeze_sha=sha(freeze_path)
    # The first reserve JSON parsing happens strictly after immutable freeze.
    heldout=lines(reserve_files['heldout-queries.jsonl']);adversarial=lines(reserve_files['adversarial-same-numbers.jsonl'])
    fences,adapter_receipt=adapt_scope_probes(lines(reserve_files['fence-queries.jsonl']))
    positives,new,ordinary,revision=check_rows(heldout,adversarial,fences)
    points=read(bank_path);bank=fingerprint(points);require(bank['points']==33000,'bank file count mismatch')
    if args.collection!=BASE_COLLECTION:
        require(fingerprint(read(baseline_bank_path))==bank,'clone changed point IDs/payload/FP32 vectors')
    bank_ids=resolve_bank_intents(points,anchor_files);proofs=proof_index(proof_path)
    require(read(proof_path)['source_freeze_receipt_sha256']==sha(source_freeze_path),'semantic proof used different source freeze')
    proof_resolution=verify_proofs(proofs,adversarial,bank_ids,sha(source_freeze_path))
    write_same_or_new(OUT/(args.prefix+'-semantic-proof-resolution.json'),proof_resolution)
    protocol=read(OUT/'PROTOCOL.json')['quality_selection']
    require(protocol['wrong_answer_hits_allowed']==protocol['cross_scope_hits_allowed']==protocol['http_errors_allowed']==0,'correctness protocol relaxed')
    reserve_manifest=dict(heldout=len(heldout),positive=len(positives),NEW=len(new),adversarial=len(adversarial),fences=len(ordinary),revision_fences=len(revision),
        source_sha256={key:definition['input_sha256'][str(value)] for key,value in reserve_files.items()},
        kinds=dict(Counter(row['kind'] for row in heldout+adversarial)),settings_freeze_sha256=freeze_sha,
        scope_probe_executor_adapter=adapter_receipt)
    write_same_or_new(OUT/(args.prefix+'-holdout-manifest.json'),reserve_manifest)
    positive_path=OUT/(args.prefix+'-positive-queries.jsonl')
    positive_text=''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in positives)
    if positive_path.exists():require(args.resume and positive_path.read_text(encoding='utf-8')==positive_text,'positive output pool changed')
    else:
        with positive_path.open('x',encoding='utf-8') as stream:stream.write(positive_text)
    # Lazy import prevents even harness loading in the no-run path.
    import harness as h
    from experiment import run
    before=fingerprint(h.scroll(args.collection));require(before==bank,'live full bank differs from frozen native bank file')
    write_same_or_new(OUT/(args.prefix+'-bank-before.json'),before)
    actual_layout_before=checked_layout(h.qrequest('GET','/collections/'+args.collection)['result'],expected_layout)
    write_same_or_new(OUT/(args.prefix+'-layout-before.json'),actual_layout_before)
    results={};checks={};new_ids={row['record_id'] for row in new};adv_ids={row['record_id'] for row in adversarial}
    plans=[('c64',heldout+adversarial,64,options,None),('c1',heldout+adversarial,1,definition['independent_C1_options'],None),
        ('fence',ordinary,16,options,None),('revision',revision,16,options,'opt-r2')]
    for suffix,rows,concurrency,case_options,model_revision in plans:
        verify_input_hashes(definition)
        result,verification=complete_case(h,run,args.prefix,suffix,args.collection,rows,concurrency,case_options,executable,
            freeze_sha,bank,proofs,bank_ids,new_ids,adv_ids,args.resume,model_revision)
        results[suffix]=result;checks[suffix]=verification
    after=fingerprint(h.scroll(args.collection));write_same_or_new(OUT/(args.prefix+'-bank-after.json'),after)
    require(after==before==bank,'bank fingerprint changed')
    actual_layout_after=checked_layout(h.qrequest('GET','/collections/'+args.collection)['result'],expected_layout)
    write_same_or_new(OUT/(args.prefix+'-layout-after.json'),actual_layout_after)
    require(verify_sources(inventory,source_root)==source_check,'source file list changed during run')
    verify_input_hashes(definition)
    targets,timing=target_checks(results['c64'],results['c1'],protocol)
    summary=dict(at_utc=utc(),settings_frozen=str(freeze_path),settings_freeze_sha256=freeze_sha,
        binary_sha256=V4_BINARY,collection=args.collection,options=options,bank_before=before,bank_after=after,
        case_groups={key:value['groups'] for key,value in results.items()},case_checks=checks,
        safety_qualified=all(value['safety_pass'] for value in checks.values()),target_checks=targets,target_reached=all(targets.values()),
        positive_L3_timing_coverage=timing,layout_amendment=str(layout_path),layout_selection=str(layout_selection_path),
        layout_before=actual_layout_before,layout_after=actual_layout_after,
        targets={key:protocol[key] for key in ('target_positive_hit_rate','target_positive_l3_p95_ms_at_c64','target_positive_l3_p99_ms_at_c64')},
        positive_pool=dict(path=str(positive_path),rows=len(positives),sha256=sha(positive_path),selection='all 2000 labelled positives; never filtered by hit outcome'),
        source_after=source_check,input_hashes_unchanged=True,
        boundaries=['Application-client HTTP envelope only; no packet/EOF/physical connection claim.',
            'Wrong reused answer bodies and independently proved semantic equivalence are separate checks.',
            'Execution/safety completion does not imply recall or latency SLO attainment; no reserve retuning.'])
    summary_path=OUT/(args.prefix+'-summary.json')
    if summary_path.exists():
        existing=read(summary_path);summary['at_utc']=existing['at_utc'];write_same_or_new(summary_path,summary)
    else:write_new(summary_path,summary)
    print(json.dumps(dict(state='COMPLETE',summary=str(summary_path),safety_qualified=summary['safety_qualified'],target_reached=summary['target_reached'],positive_pool_rows=2000)))
    return 0 if summary['safety_qualified'] and summary['target_reached'] else 2


if __name__=='__main__':
    try:sys.exit(main())
    except Exception:
        # Keep raw case outputs/freeze unchanged. No implicit retry or cleanup rerun.
        traceback.print_exc();sys.exit(1)
