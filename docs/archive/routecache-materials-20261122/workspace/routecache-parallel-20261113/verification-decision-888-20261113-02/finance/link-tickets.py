"""Read explicit machine/financial sources; no execution or approval synthesis."""
from pathlib import Path
import json
from catalog import Catalog, ROOT, PARALLEL, CACHE, stamp, write_json
from review import Sources, norm

MAPPING={
 'window-answer-followup-01.json':('ANSWER-FOLLOWUP','answer/followup/WINDOW-RETURN-01.md'),
 'window-answer-replay-guard-v12-01.json':('ANSWER-GUARD','answer/replay-guard-v12-01/window-01/WINDOW-RETURN.json'),
 'window-answer-replay-guard-v12-02.json':('ANSWER-GUARD02','answer/replay-guard-v12-02/window-01/WINDOW-RETURN.json'),
 'window-build-final-v12-01.json':('FINAL-BUILD','route/analysis/window-return-build-final-v12-01.json'),
 'window-build-integer-memo-v10-01.json':('ROOT-OTHER-GO','route/analysis/window-return-build-v10-01.json'),
 'window-build-minimal-v11-01.json':('ROOT-OTHER-GO','route/analysis/window-return-build-minimal-v11-01.json'),
 'window-cancel-observability-01.json':('CANCEL-01','speculation/cancellation-observability-01/evidence/native-01/WINDOW-RETURN.json'),
 'window-cancel-observability-02.json':('CANCEL-02','speculation/cancellation-observability-01/evidence/native-02/WINDOW-RETURN.json'),
 'window-cancel-observability-03.json':('CANCEL-03','speculation/cancellation-observability-01/evidence/native-03/WINDOW-RETURN.json'),
 'window-e2e-final-minimal-v11-01.json':('E2E-HISTORICAL','e2e/versions/final-minimal-v11-05/WINDOW-RETURN.json'),
 'window-e2e-final-v12-01.json':('E2E888','e2e/versions/final-drain-mock-v12-06/WINDOW-RETURN.json'),
 'window-holdout-native-v7-01.json':('HOLDOUT-FAIL','holdout/WINDOW-RETURN-native-v7-01.json'),
 'window-holdout-native-v7-yaml-02.json':('HOLDOUT1272','holdout/WINDOW-RETURN-native-v7-yaml-02.json'),
 'window-m7-overlay-01.json':('M7-OVERLAY','route/analysis/window-return-m7-overlay-01.json'),
 'window-mock-stream-go-01.json':('MOCK03','route/analysis/window-return-mock-stream-go-01.json'),
 'window-mock-stream-native-v12-01.json':('MOCK03','route/analysis/window-return-mock-stream-native-v12-01.json'),
 'window-replicas-native-v8-retry-02.json':('REPLICAS','replicas/WINDOW-RETURN-02.md'),
 'window-return-06-extension-01.json':('RUN-routing_legacy35','route/analysis/window-return-06.json'),
 'window-return-06.json':('RUN-routing_legacy35','route/analysis/window-return-06.json'),
 'window-routing-cap16-05.json':('RUN-routing_cap16_05','route/analysis/window-return-routing-cap16-05-failed-01.json'),
 'window-routing-cap16-06.json':('RUN-routing_cap16_06_snapshot','route/analysis/window-return-routing-cap16-06.json'),
 'window-storage-route-01.json':('STORAGE-ARCHIVE','route/analysis/window-return-storage-01.json'),
}

def main():
    s=Sources()
    # Additional legacy machine grants were named by actual return receipts.
    supplement=ROOT/'SOURCE-INDEX-machine-grants.json'
    if not supplement.exists():
        c=Catalog()
        for rel in ['memo/WINDOW-GRANT-functional-01.json','replicas/WINDOW-GRANT.json','replicas/WINDOW-GRANT-consumed-01.json','holdout/WINDOW-GRANT-01.json','holdout/WINDOW-GRANT-02.json']:
            c.add(PARALLEL/rel,'historical_machine_grant')
        # Follow handed-off primary authorization/consumption refs, not VHDs.
        for key in ['authority-resources-controller/AUTHORIZATION-SOURCE-GRAPH.json','authority-resources-controller/CONSUMPTION-REGISTER-READ.json']:
            graph,_=s.get(key)
            def walk(v):
                if isinstance(v,dict):
                    if isinstance(v.get('path'),str):
                        p=Path(v['path']);name=p.name.lower()
                        if p.suffix.lower() in ('.json','.txt','.md') and any(t in name for t in ['approval','decision','reply','consum','used','marker']):
                            if p.is_file() and p.stat().st_size<1024*1024:
                                row=c.add(p,'historical_primary_authority_or_marker')
                                if v.get('sha256'):assert row['sha256']==v['sha256']
                    for x in v.values():walk(x)
                elif isinstance(v,list):
                    for x in v:walk(x)
            walk(graph)
        for row in c.rows:row['source_id']='machine-'+row['source_id']
        write_json(supplement,{'snapshot_started_asia_shanghai':c.started,'snapshot_finished_asia_shanghai':stamp(),'sources':c.rows,'missing':c.missing,'scope':'Explicit old machine grants and primary authorization refs only, no source/ledger write or scan'})
    links=[]
    for row in s.latest.values():
        if norm(row['path']).startswith(norm(CACHE/'analysis')+'/') and Path(row['path']).name in MAPPING:
            d=s.data(row);name=Path(row['path']).name;decision,ret=MAPPING[name]
            if ret and ret.startswith('route/'):
                suffix='routecache-origin-routing-goal-20261113-01/'+ret.removeprefix('route/')
            else:suffix=ret
            refs=[]
            if suffix:
                try:
                    rr=s.row(suffix);refs.append({'source_id':rr['source_id'],'path':rr['path'],'sha256':rr['sha256']})
                except ValueError:pass
            links.append({'ticket_filename':name,'source_id':row['source_id'],'sha256':row['sha256'],'recorded_state':d.get('state'),'issuer_thread':d.get('granted_by_thread'),'not_before_unix':d.get('not_before_unix'),'expires_unix':d.get('expires_unix'),'declared_run':d.get('run'),'declared_scope':d.get('scope'),'declared_max_seconds_not_fee':d.get('max_seconds'),'decision_key':decision,'return_refs':refs,'return_limit':'A signed grant is not proof of execution; actual source refs decide work. Bounded absence is not a global unused-nonce proof.','financial_approval':False,'fee_seconds_inferred':None})
    resource,rr=s.get('authority-resources-controller/read-window-01/RETURN.json')
    links.append({'ticket_filename':None,'ticket_id':resource['ticket_id'],'sha256':resource['ticket_sha256'],'decision_key':'RESOURCE-READ01','return_refs':[{'source_id':rr['source_id'],'path':rr['path'],'sha256':rr['sha256']}],'original_ticket_content_in_snapshot':False,'financial_approval':False,'fee_seconds_inferred':None,'source_boundary':'Leader-provided ticket SHA matches original RETURN/CLAIM; full original machine ticket path/content was not handed off'})
    write_json(ROOT/'TICKET-WORK-LINKS.json',{'links':links,'count':len(links),'scope':'22 root window records plus1 resource RETURN/CLAIM identity; older component grants separately indexed','missing_final_cap16_06_return_at_cut':False,'money_or_quota_rule_created_by_machine_ticket':False})
    print(json.dumps({'root_ticket_return_links':len(links),'additional_machine_source_rows':len(json.loads(supplement.read_text(encoding='utf-8'))['sources']),'financial_grants_synthesized':0}))

if __name__=='__main__':main()
