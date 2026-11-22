"""Offline diagnostic metadata and parameter seal; never qualifies V6."""
import argparse
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path

OUT=Path(__file__).resolve().parent
EPOCH=OUT/'epoch-v6-diagnostic'
OLD=OUT/'epoch-v6'
FLAGS=dict(diagnostic_only=True,qualification_pass=False,availability_qualified=False,
           safety_qualified=False,target_reached=False)
EXPECTED_BINARY='212c51ec9853343fd34cc3c1df64405a77c3ff3f4617b33f28f8307eb046ca4e'
EXPECTED_INVENTORY='f7cc43e71246bddc0a4609fc752161d705670e39e5ca9ebdcb485c5394acb005'

def require(ok,message):
    if not ok:raise RuntimeError(message)

def safe(name):
    p=Path(name);p=(p if p.is_absolute() else OUT/p).resolve()
    require(not p.is_relative_to((OUT/'fresh-v6').resolve()),'future reserve forbidden')
    if p.is_relative_to(OUT):
        parts=p.relative_to(OUT).parts[:-1]
        require(not any(x.lower().startswith(('fresh-v6','reserve')) for x in parts),'future subtree forbidden')
    return p

def read(name):return json.loads(safe(name).read_text(encoding='utf-8-sig'))
def sha(name):
    digest=hashlib.sha256()
    with safe(name).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def write(name,value):
    p=safe(name);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2,ensure_ascii=False)
def evidence(paths):return [dict(file=str(safe(p).relative_to(OUT)),sha256=sha(p)) for p in sorted(set(map(safe,paths)))]

def historical_files():
    files=[OLD/n for n in ('PROTOCOL.json','PROTOCOL-WARMOFF.json','AMENDMENT-WARMOFF.json',
        'SOURCE-FROZEN.json','source-after.json','data-errata/receipt.json','data-errata/sha256.json',
        'existing-query-hashes.json','v6-cal-FAILED.json','v6-cal-warmoff-FAILED.json',
        'v6-cal-PROTOCOL.json','v6-cal-warmoff-PROTOCOL.json',
        'awake-calibration-original-failed.json','awake-calibration-warmoff-failed.json')]
    for case in ('v6-cal-quality','v6-cal-warmoff-quality','timeout-diagnosis/full-sequence'):
        files += [OLD/case/n for n in ('config.json','result.json','started.json','closed.json',
                                      'index-ready.json','vector-warm-settled.json','gateway.log')]
    files += [OLD/'timeout-diagnosis'/n for n in ('full-sequence-PLAN.json','full-sequence-RECEIPT.json',
        'full-sequence-awake.json','full-sequence/COMPACT-DIAGNOSIS.json',
        'full-sequence/PHASE-TABLE.txt','full-sequence/REPLAY-INTEGRITY.json')]
    return files

def source_checks():
    frozen=read(OLD/'SOURCE-FROZEN.json')
    require(frozen['source_frozen'] is True,'source not frozen')
    require(frozen['binary_sha256']==EXPECTED_BINARY==sha(OUT/'bin/candidate-v6-gateway.exe'),'binary changed')
    require(frozen['source_inventory_sha256']==EXPECTED_INVENTORY==sha(OLD/'source-after.json'),'inventory changed')
    require(sha(OLD/'PROTOCOL.json')==frozen['protocol_sha256'],'base protocol changed')
    base=read(OLD/'PROTOCOL.json');child=read(OLD/'PROTOCOL-WARMOFF.json');expected=copy.deepcopy(base)
    require(expected['fixed_runtime_options']['disable_vector_snapshot_warm'] is False,'base option changed')
    expected['fixed_runtime_options']['disable_vector_snapshot_warm']=True
    require(child==expected,'warmoff must remain one flag')
    return frozen,child

def prepare():
    frozen,child=source_checks();paths=historical_files()
    observer=read(OLD/'timeout-diagnosis/full-sequence/COMPACT-DIAGNOSIS.json')
    require(observer['diagnostic_only'] is True and observer['qualification'] is False,'observer mislabelled')
    groups=observer['groups'];require(groups['requests']==24400 and groups['positives']==7600,'observer count changed')
    status=dict(at_utc=now(),status='NOT_QUALIFIED',**FLAGS,binary_sha256=EXPECTED_BINARY,
        source_inventory_sha256=EXPECTED_INVENTORY,options=child['fixed_runtime_options'],
        source_freeze=str((OLD/'SOURCE-FROZEN.json').relative_to(OUT)),
        source_freeze_sha256=sha(OLD/'SOURCE-FROZEN.json'),accepted_gate=None,
        timeout_cause='UNKNOWN',strict_zero_timeout_target_retained=True,
        historical_qualification_attempts=[dict(folder='epoch-v6/v6-cal-quality',qualification_pass=False,foreground_timeouts=1),
            dict(folder='epoch-v6/v6-cal-warmoff-quality',qualification_pass=False,foreground_timeouts=3)],
        observer_summary=dict(requests=24400,positives=7600,correct_hits=groups['correct_hits'],
            positive_hit_rate=groups['positive_hit_rate'],foreground_timeouts=observer['foreground_timeouts'],
            foreground_failures=observer['foreground_failures'],qualification_pass=False,
            observation_only=True),cached_content_checks_passed=groups['wrong_hits']==groups['errors']==0,
        limits='Observer non-reproduction neither repairs nor overrides either failed qualification; timeout cause and observer latency benefit UNKNOWN. No accepted Gate. Mock only.',
        evidence_files=evidence(paths),future_query_contents_parsed=0)
    status_path=EPOCH/'QUALIFICATION-STATUS.json';write(status_path,status)
    profile=dict(at_utc=now(),collection=frozen['collection'],options=copy.deepcopy(child['fixed_runtime_options']),
        candidate_binary_sha256=EXPECTED_BINARY,**FLAGS,qualification_status='epoch-v6-diagnostic/QUALIFICATION-STATUS.json',
        qualification_status_sha256=sha(status_path),selection_basis='tested_fixed_candidate_for_diagnostic_measurement',
        optimality_claim=False,metrics_latency_phases_enabled=False,diagnostics_enabled=False)
    write(EPOCH/'selected-profile.json',profile)
    protocol=copy.deepcopy(child)
    protocol.update(diagnostic_continuation=True,**FLAGS,qualification_status='epoch-v6-diagnostic/QUALIFICATION-STATUS.json',
        qualification_status_sha256=sha(status_path),parent_protocol='epoch-v6/PROTOCOL-WARMOFF.json',
        parent_protocol_sha256=sha(OLD/'PROTOCOL-WARMOFF.json'),
        source_freeze='epoch-v6/SOURCE-FROZEN.json',source_freeze_sha256=sha(OLD/'SOURCE-FROZEN.json'),
        parent_evidence=evidence([OLD/n for n in ('PROTOCOL.json','PROTOCOL-WARMOFF.json','AMENDMENT-WARMOFF.json')]),
        active_dependencies='epoch-v6-diagnostic/dependencies-current.json',
        metrics_latency_phases_enabled=False,diagnostics_enabled=False,
        continuation_scope='Collect independent questions and baseline/gateway 60s diagnostic only. Original strict targets unchanged; known qualification failure retained. Cache content/NEW/adversary/scope/HTTP-SSE/read-only/source/bank violations abort. Availability failure remains false even if diagnostic completes. No tuning on future questions.')
    write(EPOCH/'PROTOCOL.json',protocol)
    print(json.dumps(dict(state='METADATA_PREPARED',**FLAGS,files=evidence([status_path,EPOCH/'selected-profile.json',EPOCH/'PROTOCOL.json']))))

def seal():
    frozen,child=source_checks();status=read(EPOCH/'QUALIFICATION-STATUS.json');selected=read(EPOCH/'selected-profile.json');protocol=read(EPOCH/'PROTOCOL.json')
    for value in (status,selected,protocol):
        require(all(value.get(k)==v for k,v in FLAGS.items()),'diagnostic status changed')
    require(status['status']=='NOT_QUALIFIED' and status['timeout_cause']=='UNKNOWN' and not status['accepted_gate'],'qualification status changed')
    require('calibration_gate' not in selected,'must not invent accepted gate')
    require(selected['options']==protocol['fixed_runtime_options']==child['fixed_runtime_options'],'fixed runtime changed')
    require(protocol['validation_targets']==child['validation_targets'],'target relaxed')
    require(protocol['metrics_latency_phases_enabled'] is False and protocol['diagnostics_enabled'] is False,'observer settings forbidden')
    files=set(map(safe,historical_files()))|{safe(__file__),EPOCH/'QUALIFICATION-STATUS.json',EPOCH/'selected-profile.json',EPOCH/'PROTOCOL.json'}
    for item in status['evidence_files']:
        require(sha(item['file'])==item['sha256'],'historical evidence changed');files.add(safe(item['file']))
    # The existing exposed-input manifest binds all GT/proof/old data and helper bytes.
    known=read(OLD/'v6-cal-warmoff-PROTOCOL.json')['input_sha256']
    for name,digest in known.items():
        p=safe(name);require(sha(p)==digest,'exposed input changed: '+name);files.add(p)
    names=['bin/candidate-v6-gateway.exe','v4-33k/selection.json','opt_n11000_v4_hnsw32-points.json',
        'opt_n11000_v4_hnsw32-import-audit.json','opt_n11000_v4-import-audit.json','epoch-v5/provider-selection.json',
        'epoch-v6/existing-query-hashes.json','epoch-v6/data-errata/receipt.json','epoch-v6/data-errata/sha256.json',
        'epoch-v6-diagnostic/dependencies-current.json','delivery-sha256-v5.json']
    files.update(map(safe,names))
    deps=read(EPOCH/'dependencies-current.json')
    require(deps['embedding_threads']==deps['rerank_threads']==4 and deps['all_gpu_layers']==0,'provider resource mismatch')
    folder=safe(deps['folder']);require(folder.is_relative_to(EPOCH.resolve()) and not (folder/'stop.json').exists(),'inactive dependency instance')
    files.update(folder/n for n in ('commands.json','started.json','ready.json'))
    current=read(folder/'commands.json');old_deps=read(OLD/'dependencies-current.json');previous=read(safe(old_deps['folder'])/'commands.json')
    require([x['command'] for x in current]==[x['command'] for x in previous],'provider command bytes changed')
    for item in current:
        command=item['command'];files.add(safe(command[0]))
        if '-m' in command:files.add(safe(command[command.index('-m')+1]))
    # Executable and model bytes from actual commands, plus prior provider selection and native bank.
    value=dict(at_utc=now(),parameters_final=True,**FLAGS,qualification_status='NOT_QUALIFIED',
        future_generation_state='NOT_GENERATED',future_query_contents_parsed_by_optimizer=0,
        source_freeze='epoch-v6/SOURCE-FROZEN.json',source_freeze_sha256=sha(OLD/'SOURCE-FROZEN.json'),
        binary_sha256=EXPECTED_BINARY,source_inventory_sha256=EXPECTED_INVENTORY,
        options=selected['options'],validation_targets=protocol['validation_targets'],
        active_dependencies='epoch-v6-diagnostic/dependencies-current.json',
        input_sha256={str(p):sha(p) for p in sorted(files)},
        executor_binding='Final EVAL lock must additionally bind diagnostic validator/driver and their helpers before execution.',
        scope='DIAGNOSTIC_ONLY. Fixed tested candidate, never qualified or globally optimal; prior qualification failures retained; no future questions read.')
    write(EPOCH/'PARAMETERS-LOCK.json',value)
    print(json.dumps(dict(state='DIAGNOSTIC_PARAMETERS_LOCKED',locked_files=len(files),**FLAGS)))

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group();g.add_argument('--prepare',action='store_true');g.add_argument('--seal',action='store_true');args=p.parse_args()
    if args.prepare:prepare()
    elif args.seal:seal()
    else:print('PREPARED_ONLY: --prepare writes immutable diagnostic metadata; --seal binds renewed active dependencies. No HTTP/Go/future reads.')

if __name__=='__main__':main()
