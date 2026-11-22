"""Reuse frozen closed-pair audit with v4 phase-counter source and protocol namespace only."""
from pathlib import Path
import json
import types
import matrix_timed_controller_v4 as c

BASE=Path(__file__).resolve().parent


def main(C=16):
    original=BASE/'audit_closed_matrix_pair_v1.py'
    source=original.read_text('utf-8')
    replacements={
        'import matrix_timed_controller_v2 as controller':'import matrix_timed_controller_v4 as controller',
        'import matrix_timed_verify_v2 as verifier':'import matrix_timed_verify_v4 as verifier',
        "protocol=ROOT/f'protocol-{tag}.json'":"protocol=ROOT/f'protocol-{tag}-v4.json'",
        "h.get('x-cache-status')=='HIT' and h.get('x-cache-layer')=='L3'":"str(h.get('x-cache-status')).upper()=='HIT' and str(h.get('x-cache-layer')).upper()=='L3'",
    }
    for before,after in replacements.items():
        if source.count(before)!=1:raise RuntimeError('Closed audit adaptation anchor changed: '+before)
        source=source.replace(before,after)
    module=types.ModuleType('_closed_pair_v4_independent');module.__file__=str(Path(__file__))
    exec(compile(source,str(original)+'::v4-source-only-adaptation','exec'),module.__dict__)
    module.verifier=types.SimpleNamespace(verify=module.verifier.verify,rows=module.verifier.prior.rows)
    module.audit(C)
    target=c.ROOT/f'c{C:03d}-pair-independent-review-v1.json'
    result=c.read(target);tag=f'c{C:03d}'
    result.update(schema='closed_matrix_pair_independent_review_v4',accepted=True,
        source_auditor_sha256=c.sha(original),adapter_sha256=c.sha(Path(__file__)),
        protocol_sha256=c.sha(c.ROOT/f'protocol-{tag}-v4.json'),plan_sha256=c.sha(c.PLAN),
        checkpoint_sha256=c.sha(c.ROOT/f'checkpoint-{tag}-v4.json'))
    checkpoint=c.read(c.ROOT/f'checkpoint-{tag}-v4.json')
    assert checkpoint['state']=='complete' and checkpoint['completed_windows']==checkpoint['expected_windows']==2
    result['native_phase_source_sha256']={};result['actual_runtime_assets']={}
    for role,state in (('direct','nc'),('gateway','nt')):
        batch=c.ROOT/'batches'/f'{tag}-{role}';gate=c.read(batch/'matrix-integrity-verification.json')
        captured=gate['native_phase_log_capture']
        assert captured['passed'] is True
        for name,digest in captured['source_artifact_sha256'].items():
            assert c.sha(Path(name))==digest;result['native_phase_source_sha256'][name]=digest
        assert gate['native_counters']['errors']==gate['native_counters']['cancelled']==0
        asset=c.ROOT/tag/state/'asset-verification.json';row=c.read(asset)['assets']['gateway']
        assert row['sha256']==row['expected_sha256']==result['candidate_runtime_sha256'] and row['match'] is True
        lifecycle=c.ROOT/tag/state/'lifecycle.jsonl'
        events=[json.loads(line) for line in lifecycle.read_text('utf-8').splitlines()]
        starts=[r for r in events if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='gateway']
        if role=='gateway':assert len(starts)==1 and Path(starts[0]['argv'][0]).resolve()==Path(row['path']).resolve()
        else:assert not starts
        result['actual_runtime_assets'][role]={'asset_path':str(asset),'asset_sha256':c.sha(asset),'gateway':row,
            'lifecycle_sha256':c.sha(lifecycle),'Gateway_process_started':role=='gateway'}
    scalars=c.read(c.ROOT/'batches'/f'{tag}-gateway/matrix-integrity-verification.json')['gateway_scalar_observations']['scalar_records']
    byid={r['request_id']:r for r in scalars}
    for tail in result['O_slowest_TTFT_top5']:
        scalar=byid[tail['response_request_id']]
        tail['same_request_segments_ns']=scalar['segments_ns']
        tail['same_request_gateway_observation']=scalar['gateway_observation']
    result['O_tail_note']='Stages belong to each exact response X-Request-Id. Worker/share observations can overlap; no population-percentile subtraction or summing overlapping stages.'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'accepted':True,'review_sha256':c.sha(target),'comparison':result['comparisons'],
        'reasons':result['O_reason_counts_full_cohort_denominators'],
        'tail5':[{k:v for k,v in r.items() if not k.startswith('same_request')} for r in result['O_slowest_TTFT_top5']]},ensure_ascii=False))


if __name__=='__main__':main()
