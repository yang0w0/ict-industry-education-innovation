"""Closed C64 worker8 independent audit. Writes its final receipt exactly once."""
import csv
from datetime import datetime
import gzip
import json
from pathlib import Path
import types
import matrix_timed_controller_v5 as v
import matrix_timed_verify_v5 as gate
import matrix_timed_verify_v2 as readers
from admission import LIMITS

BASE=Path(__file__).resolve().parent


def main():
    c=v.c;root=v.ROOT;C=64;target=root/'c064-pair-independent-review-v1.json'
    assert not target.exists()
    ledger=c.sha(BASE/'load-ledger.jsonl')
    original=BASE/'audit_closed_matrix_pair_v1.py';source=original.read_text('utf-8')
    # Keep the previously reviewed audit, but return its in-memory result instead of
    # publishing an intermediate receipt before the new headroom/Mock checks finish.
    cut="    target=ROOT/f'{tag}-pair-independent-review-v1.json'"
    assert source.count(cut)==1
    source=source[:source.index(cut)]+'    return result\n'
    anchor="protocol=ROOT/f'protocol-{tag}.json'"
    assert source.count(anchor)==1;source=source.replace(anchor,"protocol=ROOT/'protocol-c064-workers8-v5.json'")
    anchor="h.get('x-cache-status')=='HIT' and h.get('x-cache-layer')=='L3'"
    assert source.count(anchor)==1
    source=source.replace(anchor,"str(h.get('x-cache-status')).upper()=='HIT' and str(h.get('x-cache-layer')).upper()=='L3'")
    module=types.ModuleType('_closed_worker8_v5_independent');module.__file__=str(Path(__file__))
    exec(compile(source,str(original)+'::v5-local-adaptation','exec'),module.__dict__)
    module.ROOT=root;module.controller=c;module.verifier=types.SimpleNamespace(verify=gate.verify,rows=readers.rows)
    result=module.audit(C)
    checkpoint=c.read(root/'checkpoint-c064-workers8-v5.json')
    assert checkpoint['state']=='complete' and checkpoint['completed_windows']==checkpoint['expected_windows']==2
    assert checkpoint['new_activated_windows']==2 and checkpoint['formal_pairs_completed']==0
    result.update(schema='closed_worker8_C64_pair_independent_review_v5',accepted=True,
        scope='new_native60_workers_max8_both_arms_C64_pair_only',
        source_auditor_sha256=c.sha(original),adapter_sha256=c.sha(Path(__file__)),
        protocol_sha256=c.sha(root/'protocol-c064-workers8-v5.json'),plan_sha256=c.sha(v.PLAN),
        checkpoint_sha256=c.sha(root/'checkpoint-c064-workers8-v5.json'))
    result['native_phase_source_sha256']={};result['actual_runtime_assets']={};result['native_start_headroom']={}
    threshold=LIMITS['memory_floor_bytes']+LIMITS['next_action_memory_reserve_bytes']
    for role,state in (('direct','nc'),('gateway','nt')):
        batch=root/'batches'/f'c064-{role}';integrity=c.read(batch/'matrix-integrity-verification.json')
        capture=integrity['native_phase_log_capture'];assert capture['passed'] is True
        for name,digest in capture['source_artifact_sha256'].items():
            assert c.sha(Path(name))==digest;result['native_phase_source_sha256'][name]=digest
        assert integrity['native_counters']['errors']==integrity['native_counters']['cancelled']==0
        head_path=batch/'native-start-headroom.json';head=c.read(head_path)
        assert head['admitted'] is True and head['required_memory_bytes']==v.HEADROOM and head['available_memory_bytes']>=v.HEADROOM
        window=c.read(batch/'window.json')
        assert datetime.fromisoformat(head['at_utc'])<=datetime.fromisoformat(window['benchmark_started_at_utc'])
        samples=list(readers.rows(batch/'resources.jsonl'))
        assert all(s['available_memory_bytes']>=threshold and s['inventory_errors']==[] for s in samples)
        actual_cli=c.validate_cli(c.read(batch/'launch.json')['argv'],64)
        assert actual_cli['workers']==8 and actual_cli['record_processors']==4
        result['native_start_headroom'][role]={'path':str(head_path),'sha256':c.sha(head_path),'record':head,
            'actual_launch_resolved':actual_cli,'live_memory_threshold_bytes':threshold,
            'all_resource_samples_above_original_live_floor':True,'minimum_sampled_available_memory_bytes':min(s['available_memory_bytes'] for s in samples)}
        asset_path=root/'c064'/state/'asset-verification.json';asset=c.read(asset_path)['assets']['gateway']
        assert asset['sha256']==asset['expected_sha256']==result['candidate_runtime_sha256'] and asset['match'] is True
        lifecycle=root/'c064'/state/'lifecycle.jsonl';events=list(readers.rows(lifecycle))
        launched=[r for r in events if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='gateway']
        if role=='gateway':assert len(launched)==1 and Path(launched[0]['argv'][0]).resolve()==Path(asset['path']).resolve()
        else:assert launched==[]
        result['actual_runtime_assets'][role]={'asset_path':str(asset_path),'sha256':c.sha(asset_path),'gateway':asset,'lifecycle_sha256':c.sha(lifecycle)}
    preflight={str(path):{'sha256':c.sha(path),'record':c.read(path)} for path in root.glob('headroom-preflight-*.json')}
    assert preflight
    result['preserved_preflight_headroom_records']=preflight
    with (root/'report-c064/O-requests.csv').open(encoding='utf-8-sig',newline='') as stream:requests={r['response_request_id']:r for r in csv.DictReader(stream)}
    mock=root/'batches/c064-gateway/native/mock.stderr.log.gz';mock_sha=c.sha(mock);events={};unmatched=0
    with gzip.open(mock,'rt',encoding='utf-8') as stream:
        for line in stream:
            index=line.find('{')
            if index<0:continue
            event=json.loads(line[index:])
            if event.get('event')!='mock_request_stages':continue
            identity=event.get('request_id')
            if identity not in requests:unmatched+=1;continue
            assert identity not in events;events[identity]=event
    scalars=c.read(root/'batches/c064-gateway/matrix-integrity-verification.json')['gateway_scalar_observations']['scalar_records']
    byid={record['request_id']:record for record in scalars}
    for tail in result['O_slowest_TTFT_top5']:
        scalar=byid[tail['response_request_id']]
        tail['same_request_segments_ns']=scalar['segments_ns']
        tail['same_request_gateway_observation']=scalar['gateway_observation']
        tail['same_request_semantic_observation']=scalar.get('semantic_observation')
        tail['same_request_backend_mock_stages']=events.get(tail['response_request_id'])
    assert c.sha(mock)==mock_sha
    result['source_sha256'][str(mock)]=mock_sha
    result['existing_backend_stage_evidence']={'path':str(mock),'sha256':mock_sha,'actual_request_events':len(events),
        'MISS_population':sum(r['path']=='MISS' for r in requests.values()),'unmatched_events_not_scored':unmatched,
        'tail_observed':sum(t['same_request_backend_mock_stages'] is not None for t in result['O_slowest_TTFT_top5']),
        'precise_backend_arrival_rate':None,'actual_backend_inflight_trajectory':None,
        'scope':'Original completion-stage logs joined by exact response request ID; relative stage timing, not a backend arrival/occupancy trajectory. Overlapping stages and shared workers are not additive.'}
    assert c.sha(BASE/'load-ledger.jsonl')==ledger
    result['ledger_sha256_unchanged']=ledger
    result['old_failed_worker16_D_not_reused']=True
    result['resource_stop_original_C64_checkpoint_preserved']=v.verify_plan()['retained_failed_C64_sha256']
    result['only_final_receipt_published_once']=True
    with target.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'accepted':True,'review_sha256':c.sha(target),'comparisons':result['comparisons'],
        'arms':{k:{'issued':a['issued'],'cohorts':a['actual_cohorts'],'paths':a['headers_paths'],'occupancy':a['read_marker_occupancy']} for k,a in result['arms'].items()},
        'reasons':result['O_reason_counts_full_cohort_denominators'],
        'tail5':[{k:value for k,value in r.items() if not k.startswith('same_request')} for r in result['O_slowest_TTFT_top5']],
        'headroom':{k:d['record']['available_memory_bytes'] for k,d in result['native_start_headroom'].items()}}))


if __name__=='__main__':main()
