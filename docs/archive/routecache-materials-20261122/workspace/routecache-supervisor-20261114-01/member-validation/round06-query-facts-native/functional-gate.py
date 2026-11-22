import base as c
import functional_audit as a
from pathlib import Path
E=Path(__file__).resolve().parent
def save(n,x):a.save(n,x)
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
