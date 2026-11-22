"""One granted functional gate then one C32/10s observation; no build/test repeat."""
import copy,hashlib,json,os,shutil,socket,sys,time,traceback
from pathlib import Path
import base as c
import observation_analysis as a
E=Path(__file__).resolve().parent;M=E.parent;TEAM=M.parent
RUNTIME=TEAM/'r05-e02'
def save(n,x):a.save(n,x)
def prepare():
    ticket=c.read(TEAM/'round05-sample-ticket-E02.json');assert ticket['state']=='FUNCTIONAL_THEN_SINGLE_C32_10S_SAMPLE_AUTHORIZED' and ticket['wall_cap_seconds']==600
    for p,d in ticket['bindings'].items():assert c.sha(TEAM/p)==d,p
    build=c.read(E/'build-validation.json');assert build['status']=='PASS_BUILD_AND_REQUIRED_CHECKS_ONLY_SAMPLE_NOT_RUN' and build['owner_source_pins_unchanged'] and build['build_copy_pins_unchanged'] and build['no_remaining_owned_jobs']
    original_binary=Path(ticket['candidate_binary']['path']);assert c.sha(original_binary)==ticket['candidate_binary']['sha256']
    binary=E/'bin/gateway-observe.exe';assert c.sha(binary)==build['binary']['sha256']==ticket['candidate_binary']['sha256']=='d1dcd301e18d520dabff32e9e247b55ef6f1e96be8eeba144763db39ce4f47a6'
    owner=TEAM/'member-cache/round05-observation-v1';handoff=c.read(owner/'observation-handoff.json');assert c.sha(Path(handoff['patch']['path']))==ticket['source_patch_sha256']==handoff['patch']['sha256']
    pins=c.read(E/'build-intake.json')
    for p,d in pins['full_source_pins'].items():assert c.sha(owner/'source'/p)==d and c.sha(Path(pins['build_copy'])/p)==d,p
    prior=c.read(M/'int4-b-dg-round04/intake.json')
    for p,d in prior['pins'].items():assert c.sha(Path(p))==d,p
    assert c.sha(M/'int4-b-dg-round04/B.json')==prior['B_sha256']=='d18596d659e68bd9b18796fca57f0989fd8b177393f2dc8872297f2678c86c9e'
    b=c.read(M/'int4-b-dg-round04/B.json');cfg=c.read(E/'observation-config.template.json');expected=copy.deepcopy(b);expected.setdefault('metrics',{}).setdefault('latency_phases',{})['enabled']=True;assert cfg==expected
    profile=c.read(c.NATIVE/'profiles/qwen38-27b-2xa100-int4.json');runtime=c.read(E/'profile/qwen38-27b-2xa100-int4.json');expected=copy.deepcopy(profile)
    for i,r in enumerate(expected['replicas']):r['listen']=f'127.0.0.1:{c.PORTS[i]}'
    assert runtime==expected and c.sha(E/'profile/qwen38-27b-2xa100-int4.json')==prior['runtime_profile_sha256']
    xx=[json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()];yy=[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()];assert len(xx)==len(yy)==65536
    dig=hashlib.sha256()
    for x in xx:
        p=x['payload'];assert p['model']=='test-retrieval-opt' and p['max_tokens']==128 and 'mock_input_units' not in p;dig.update(c.canon({k:v for k,v in p.items() if k!='model'})+b'\n')
    assert dig.hexdigest()==prior['nonmodel_ordered_payload_sha256']
    known=c.read(M/'int4-b-dg-round04/G1/requests-joined.json');w=min((r for r in known if not r['reused'] and r['cohort']=='REPEAT' and r['gateway_observation']['semantic_reason']=='reuse_unproved'),key=lambda r:r['sequence'])
    supported=c.read(M/'int4-dg-diagnostic01/preparation.json')['supported_GT_sequence'];assert supported==7 and w['sequence']==1 and yy[1]['cohort']==yy[7]['cohort']=='REPEAT'
    assert Path(ticket['artifact_root'])==E and Path(ticket['runtime_root'])==RUNTIME and ticket['attempt']=='E02_PATH_ONLY_CONTINUATION_AFTER_ZERO_REQUEST_STARTUP_FAILURE'
    assert c.read(RUNTIME/'OWNER.json')['coordinator']=='01a1d86b-4fd9-7db0-9636-bb30999d9ac5'
    for phase in ('functional','G'):assert not (RUNTIME/phase).exists() and not (E/phase).exists(),'single use; no bank reuse'
    free=[]
    for p in c.PORTS:
        with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
    assert shutil.disk_usage(RUNTIME).free>5_000_000_000 and shutil.disk_usage(E).free>200_000_000
    save('G0.json',cfg)
    save('sample-intake.json',dict(status='BOUND_FOR_SINGLE_GRANTED_BATCH',ticket_sha256=c.sha(TEAM/'round05-sample-ticket-E02.json'),bindings=ticket['bindings'],candidate_binary=dict(path=str(binary),sha256=c.sha(binary),buildinfo=build['binary']['buildinfo']),build_intake_sha256=c.sha(E/'build-intake.json'),patch_sha256=ticket['source_patch_sha256'],baseline_B_sha256=prior['B_sha256'],config_sha256=c.sha(E/'G0.json'),config_diff_from_B=c.diff(b,cfg),runtime_rebinding=c.read(E/'runtime-intake.json')['phase_mapping'],runtime_profile_sha256=c.sha(E/'profile/qwen38-27b-2xa100-int4.json'),prior_asset_pins=prior['pins'],nonmodel_ordered_payload_sha256=dig.hexdigest(),known_reuse_unproved=dict(sequence=1,prior_request_id=w['actual_request_id'],evidence=str(M/'int4-b-dg-round04/G1/requests-joined.json'),sha256=c.sha(M/'int4-b-dg-round04/G1/requests-joined.json')),original_GT_HIT_sequence=supported,ports_free=free,free_runtime_E_bytes=shutil.disk_usage(RUNTIME).free,controller_SHA={n:c.sha(E/n) for n in ('native_controller.py','observation_analysis.py','base.py','helper.py','owned_native.py')},adapter_delta='Disk check now checks actual E02 runtime; prior F failure untouched',sample=dict(C=32,dispatch_seconds=10,grace_seconds=120,original_primes_excluded=4,all_started_included=True),DiagnosticOFF=True,loggingOFF=True,writeON=True,MemoOFF=True,read_only=False,formal_pairs=0,real_GPU='NOT_RUN',body_ready='UNKNOWN',background_contention='UNKNOWN',performance_score='NOT_APPLICABLE_ON_E02_OBSERVATION'))
    return binary,cfg,xx,yy,supported
def functional(cfg,xx,yy,supported):
    p=c.setup('functional',cfg,True);root=p['a'];records=[];ok=False
    def case(side,seq,rid,cancel=False):
        row=c.call(root,side,xx[seq]['payload'],yy[seq],rid,seq,cancel);row['case_side']=side;records.append(row);save('functional/raw/cases.json',records);assert row['success'] and not row['wrong_reuse'] and not row['NEW_reuse'];return row
    try:
        miss=case('G',0,'round05-functional-miss');assert not miss['reused'] and miss['usage']['completion_tokens']==128
        direct=case('D',0,'round05-functional-direct');assert direct['usage']['prompt_tokens']==miss['usage']['prompt_tokens'] and direct['nonmodel_parameters_sha256']==miss['nonmodel_parameters_sha256']
        hit=case('G',supported,'round05-functional-hit');assert hit['correct_reuse'] and {k.lower():v for k,v in hit['headers'].items()}['x-cache-layer']=='L3'
        before=c.status(root,'pre-cancel');cancel=case('G',2,'round05-functional-cancel',True);assert not cancel['reused']
        after=c.settle(root,'post-cancel');assert sum(r['cancelled'] for r in after)>sum(r['cancelled'] for r in before)
        witness=case('G',1,'round05-functional-reuse-unproved');assert not witness['reused']
        c.settle(root,'final');c.h.save('cache-after.json',c.h.get(50590,'/debug/cache'));c.h.save('debug-instances.json',c.h.get(50590,'/debug/instances'));ok=True
    finally:c.close(p,'PASS' if ok else 'FAIL')
    summary=a.quality('functional',xx,yy);events=a.gateway_events(root);rid={k.lower():v for k,v in witness['headers'].items()}['x-request-id'];event=events[rid];reuse=event.get('semantic_observation',{}).get('reuse')
    assert event.get('semantic_reason')=='reuse_unproved' and reuse is not None and reuse['clock_basis']=='handler' and reuse['result_reason']=='reuse_unproved','extra original corpus witness did not reach actual reuse export'
    save('functional/export-witness.json',dict(sequence=1,actual_request_id=rid,event=event,raw_request_id=witness['request_id'],extra_case_excluded_from_sample=True))
    return dict(status='PASS_FUNCTIONAL_AND_HTTP_REUSE_EXPORT',quality=summary,extra_witness_request_id=rid)
def run():
    started=time.monotonic();c.END=started+600;out=dict(status='FAILED_RETAINED',functional=None,sample=None,formal_pairs=0,real_GPU='NOT_RUN',performance_score='NOT_APPLICABLE_OBSERVATION_ONLY',body_ready='UNKNOWN',background_contention='UNKNOWN',exact_final_store_count='UNKNOWN')
    try:
        assert not (E/'observation-result.json').exists(),'single authorized batch only'
        binary,cfg,xx,yy,supported=prepare();c.GATEWAY_BINARY=binary;c.RUNTIME_ROOT=RUNTIME;c.DISPATCH_SECONDS=10
        temp=RUNTIME/'check-config-temp';temp.mkdir();argv=[str(binary),'-config',str(E/'G0.json'),'-check-config']
        with (E/'candidate-check-config.log').open('xb') as f:
            job=c.Owned(argv,E,dict(os.environ,GOMAXPROCS='2',TEMP=str(temp),TMP=str(temp)),f)
            try:code=job.wait(15)
            finally:closed=job.close()
        save('candidate-check-config.json',dict(argv=argv,exit_code=code,closure=closed));assert code==0 and not closed['forced'] and closed['job_after']['active_processes']==0
        print('functional START',flush=True);out['functional']=functional(cfg,xx,yy,supported);save('sample-progress.json',out);print('functional CLOSED_AND_PASS',flush=True)
        print('single G C32/10s START',flush=True);summary=c.arm('G',cfg,xx,yy);out['sample']=dict(raw_controller_summary=summary,quality=a.quality('G',xx,yy));out['status']='COMPLETE_FUNCTIONAL_AND_SINGLE_OBSERVATION'
    except BaseException:out['error']=traceback.format_exc();print(out['error'],flush=True)
    finally:
        out['elapsed_seconds']=time.monotonic()-started;out['within_600s']=out['elapsed_seconds']<=600;save('observation-result.json',out);a.finalize(out)
    return int(bool(out.get('error') or out.get('analysis_error')))
if __name__=='__main__':
    if sys.argv[1:]==['prepare']:prepare();print('prepared; no services/HTTP started')
    else:assert sys.argv[1:]==['run'];raise SystemExit(run())
