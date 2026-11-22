"""Verify historical inheritance arithmetic; never replay or write current ledger."""
from pathlib import Path
from decimal import Decimal, ROUND_CEILING
import json
from catalog import Catalog, ROOT, stamp, write_json
from review import Sources

def main():
    s=Sources();d,ref=s.get('routecache-opt-20261103-01a19fb2/budget-inheritance.json')
    rows=d['receipt_deduplication']['unique_receipt_charges']
    calculations=[]
    for row in rows:
        # These are the old named audit's full-window values, not new local walls.
        observed=Decimal(str(row['observed_wall_seconds']));planned=Decimal(str(row['planned_seconds']))
        actual=int((max(observed,planned)+Decimal(10)).to_integral_value(rounding=ROUND_CEILING))
        assert actual==row['charge_seconds']
        calculations.append({'receipt_path':row['path'],'receipt_sha256_in_bound_audit':row['sha256'],'observed_full_wall_as_audited':str(observed),'planned_as_audited':str(planned),'computed_quota_seconds':actual,'basis':row['basis']})
    assert len(rows)==101 and sum(x['computed_quota_seconds'] for x in calculations)==9972
    hist=d['sources']['historical_ledger'];index=ROOT/'SOURCE-INDEX-history.json'
    if not index.exists():
        c=Catalog();item=c.add(Path(hist['path']),'bound_historical_ledger',True);assert item['sha256']==hist['sha256']
        raw=(ROOT/item['snapshot']).read_text(encoding='utf-8');entries=[json.loads(x) for x in raw.splitlines()];last=next(x['charged_total_seconds'] for x in reversed(entries) if x.get('charged_total_seconds') is not None)
        assert last==hist['last_record_charged_total_seconds']==12430
        item['source_id']='history-'+item['source_id']
        write_json(index,{'snapshot_started_asia_shanghai':c.started,'snapshot_finished_asia_shanghai':stamp(),'sources':c.rows,'scope':'One explicitly bound older financial ledger only; no broad original-run scan or current-ledger replay'})
    write_json(ROOT/'INHERITANCE-CHECK.json',{'status':'PASS_BOUND_HISTORICAL_ARITHMETIC','inherited_source_id':ref['source_id'],'historical_ledger_sha256':hist['sha256'],'historical_posted_quota_seconds':12430,'named_unique_audit_rows':101,'named_audit_quota_seconds':9972,'inherited_total_quota_seconds':12430+9972,'imported_duplicates_excluded_in_source_audit':d['receipt_deduplication']['imported_duplicate_receipts'],'unit':'quota_seconds_not_currency','source_boundary':'Recomputed all101 bound historical numeric rows; verified the referenced historical ledger bytes/terminal total. Did not rescan101 old runtime roots or reinterpret current local-work eligibility.','calculations':calculations})
    canonical=json.loads((ROOT/'CANONICAL-REPLAY.json').read_text(encoding='utf-8'));paid=canonical['charge_rows']
    groups={name:{'charge_events':sum(x['phase']==name for x in paid),'quota_seconds':sum(x['charged_quota_seconds'] for x in paid if x['phase']==name)} for name in ['provision','zero-business-launch-probe']}
    assert groups=={'provision':{'charge_events':4,'quota_seconds':920},'zero-business-launch-probe':{'charge_events':4,'quota_seconds':240}}
    write_json(ROOT/'HISTORICAL-RETAINED-FAILURES.json',{'already_in_canonical66072':True,'groups':groups,'total_included_quota_seconds':1160,'not_new_expense_or_refund':True,'currency':None})
    print(json.dumps({'historical':12430,'recomputed_101_rows':9972,'inherited':22402,'retained_failed_provision_and_zero_business_probe':groups,'current_ledger_replayed':False}))

if __name__=='__main__':main()
