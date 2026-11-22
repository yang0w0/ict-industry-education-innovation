"""Final leader-specified closed-work increment. No scanner or ledger replay."""
from pathlib import Path
import json
from catalog import Catalog, ROOT, CACHE, ROUTING, PARALLEL, stamp, write_json

def main():
    out=ROOT/'SOURCE-INDEX-final-cut.json'
    if out.exists():raise RuntimeError('Final cutoff already frozen')
    c=Catalog()
    c.add(ROUTING/'analysis/window-return-routing-cap16-06.json','cap16_06_actual_closed_return',True)
    c.add(ROUTING/'performance-window.json','routing_current_closed_status',True)
    c.add(ROUTING/'HANDOFF.md','routing_handoff_at_final_cut')
    ticket= c.json(CACHE/'analysis/window-answer-replay-guard-v12-02.json','answer02_machine_ticket',True)
    folder=Path(ticket['out'])
    for name in ['WINDOW-RETURN.json','RUN-RESULT.json','GRANTED-TICKET.json','CONSUMED.json']:
        c.add(folder/name,'answer02_actual_closed_metadata',True)
    ret=c.json(folder/'WINDOW-RETURN.json','answer02_actual_closed_metadata')
    assert c.add(folder/'GRANTED-TICKET.json')['sha256']==ret['ticket_sha256']
    assert c.add(folder/'RUN-RESULT.json')['sha256']==ret['run_result_sha256']
    assert c.add(folder/'WINDOW-RETURN.json')['sha256'].startswith('1e4b7b4e')
    for name in ['HANDOFF.md','TASK-STATE.json','performance-window.json']:
        c.add(folder.parent/name,'answer02_final_status')
    resources=ROOT.parent/'authority-resources-controller'
    ret=c.json(resources/'read-window-01/RETURN.json','resource_read_actual_return',True)
    assert c.add(resources/'read-window-01/RETURN.json')['sha256']=='e073f4cacbf60b574c6b5bee79213ffae16b1790d0cc8370dfb8bd2d0dab97e4'
    claim=c.json(resources/'read-window-01/CLAIM.json','resource_machine_claim',True)
    private=c.json(Path(claim['private_claim']),'resource_machine_consumption',True)
    assert c.add(Path(claim['private_claim']))['sha256']==claim['private_claim_sha256']
    for name in ['stderr.json']:
        c.add(resources/'read-window-01'/name,'resource_read_closed_error')
    # Only small named grant/return metadata, never inventory/VHD/request content.
    def refs(value):
        if isinstance(value,dict):
            for k,v in value.items():
                if isinstance(v,str) and Path(v).suffix=='.json' and any(w in k.lower() for w in ['ticket','grant']):
                    p=Path(v)
                    if p.is_file() and p.stat().st_size<65536:c.add(p,'resource_original_machine_ticket')
                elif isinstance(v,(dict,list)):refs(v)
        elif isinstance(value,list):
            for v in value:refs(v)
    refs(private)
    for row in c.rows:row['source_id']='final-'+row['source_id']
    write_json(out,{'snapshot_started_asia_shanghai':c.started,'snapshot_finished_asia_shanghai':stamp(),'sources':c.rows,'missing':c.missing,'scope':'Final increment explicitly named by group lead: closed cap16-06, answer02, resource read; not a continuous audit','after_cutoff_new_work':'EXCLUDED_REQUIRES_SEPARATE_INCREMENT','new_scan_Go_HTTP_native_load_ledger_write':0})
    print(json.dumps({'final_sources':len(c.rows),'final_cutoff':stamp(),'cap16_06_and_answer02_resource_closed_sources_captured':True},ensure_ascii=True))

if __name__=='__main__':main()
