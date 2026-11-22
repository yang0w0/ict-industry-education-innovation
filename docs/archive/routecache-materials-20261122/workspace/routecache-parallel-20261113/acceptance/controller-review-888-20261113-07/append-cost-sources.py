"""Bind supplied source review and the newly failed engineering batch; no rerun."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
import independent_metrics as m
import prepare_acceptance as audit


def read(p):return m.read(p)
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf8')


def main():
    p=argparse.ArgumentParser();p.add_argument('--bundle',type=Path,required=True);a=p.parse_args();b=a.bundle.resolve()
    m.require(b.is_relative_to(ROOT),'bundle escaped review directory')
    project=ROOT.parents[2];routing=project/'routecache-origin-routing-goal-20261113-01'
    document=project/'routecache-parallel-20261113/网关优化审查-最终888.md'
    returned=routing/'analysis/window-return-routing-cap16-05-failed-01.json';back=read(returned)
    batch=routing/'runs'/back['run'];arm=batch/'01-G-R0/gateway';receipt=read(arm/'receipt.json')
    aggregate=read(arm/'aiperf/profile_export_aiperf.json')
    m.require(m.sha(batch/'FAILED.json')==back['original_FAILED_sha256'] and
              m.sha(batch/'COMPLETE.json')==back['original_COMPLETE_sha256'],'failed batch original identity drift')
    m.require(back['state']=='RELEASED' and back['native_arms_complete']==1 and
              back['postprocess_completed_arms']==0 and receipt['aiperf_exit_code']==0 and receipt['export_complete'] is True,
              'new native-attempt attribution mismatch')
    m.require(aggregate['request_count']['avg']==aggregate['completed_request_count']['avg']==1670,
              'new native request count drift')
    local_path=routing/'analysis/local-arm-ledger.json';local=read(local_path)
    already=any((routing/x['arm']/x['face']/'receipt.json').resolve()==(arm/'receipt.json').resolve() for x in local['arms'])
    sources=b/'sources';sources.mkdir(exist_ok=True)
    shutil.copyfile(document,sources/document.name)
    shutil.copyfile(returned,sources/returned.name)
    delta=dict(at_utc=datetime.now(timezone.utc).isoformat(),status='ACTUAL_ENGINEERING_WORK_PENDING_OWNER_SETTLEMENT',
        source_review=audit.ref(document),source_review_copy=audit.ref(sources/document.name),
        source_review_table24='Formal DG/GD/DG C32/600s per-arm, per-pair40/30/stretch50/40; matched current plan',
        table23_25_26='Readiness/Reset-inflight/writeback/text-key regressions remain separate followup; no fixes or runs added',
        original_return=audit.ref(returned),original_FAILED=audit.ref(batch/'FAILED.json'),original_COMPLETE=audit.ref(batch/'COMPLETE.json'),
        native_receipt=audit.ref(arm/'receipt.json'),native_aggregate=audit.ref(arm/'aiperf/profile_export_aiperf.json'),
        gateway_sha256=receipt['gateway_sha256'],mock_sha256=receipt['mock_sha256'],role='full gateway R0, not formalD and notB',
        native_issue_seconds=receipt['dispatch_seconds'],native_requests=1670,
        observed_arm_wall_seconds=receipt['finished_unix']-receipt['started_unix'],
        batch_outcome='FAIL_POSTPROCESS_DUPLICATE_invalid_delta_role_packets',candidate_arms=0,valid_pairs=0,
        cleanup='returned; normal/console-interrupt exit codes retained, no forced cleanup claimed',
        native_failure_is_not_no_load=True,charge_seconds='UNKNOWN; no wall/sample→fee conversion, no refund',
        current_legacy_local_table=audit.ref(local_path),legacy_table_complete=local['native_complete_attempts'],
        legacy_table_issue_seconds=local['nominal_completed_dispatch_seconds'],this_arm_already_in_that_table=already,
        combined_known_issue_seconds_without_double_count=local['nominal_completed_dispatch_seconds']+(0 if already else receipt['dispatch_seconds']),
        global_fee_total='UNKNOWN; raw canonical ledger unchanged does not make new work free')
    save(b/'NEW-WORK-DELTA-CAP16-05.json',delta)
    registry=read(b/'WORK-AND-GATE-REGISTER.json')
    registry['prior_route_table_is_not_complete_current_work']=True
    registry['routing_cap16_05_supplement']=delta
    registry['other_work']='Use explicit new cap16-05 supplement in addition to old route35/2100 and all cache/shared/root01/03/build/tests/cleanup; no double count, no reset'
    save(b/'WORK-AND-GATE-REGISTER.json',registry)
    plan=read(b/'PLAN.json');plan['reporting']=dict(primary='every pair native all-request TTFTP99 and arithmetic all-request meanTPOT including replayzeros',
        secondary=['origin-only TPOT mean (not target denominator)','replay count/share','nativeP50/P95/P99/mean per arm',
                   'errors/timeouts/cancellations/wrongreuse','per-node queue/work/resources and stop proofs'],
        no_online_Reset_for_fresh_baseline=True,source_review_tables_23_25_26='followup only, not declared fixed or tested')
    save(b/'PLAN.json',plan)
    refs=[document,returned,batch/'FAILED.json',batch/'COMPLETE.json',arm/'receipt.json',arm/'aiperf/profile_export_aiperf.json',
          project/'routecache-parallel-20261113/holdout/WINDOW-RETURN-native-v7-yaml-02.json',
          project/'routecache-parallel-20261113/e2e/versions/final-drain-mock-v12-06/runs/public-run-all-01/RESULT.json']
    save(b/'SOURCE-INDEX.json',dict(at_utc=datetime.now(timezone.utc).isoformat(),sources=[audit.ref(x) for x in refs],
        note='New receipts indexed read-only; no source-review regression expanded into this controller preparation'))
    meta=read(b/'BUNDLE.json')
    for path in [b/'PLAN.json',b/'WORK-AND-GATE-REGISTER.json',b/'NEW-WORK-DELTA-CAP16-05.json',b/'SOURCE-INDEX.json',
                 sources/document.name,sources/returned.name]:
        meta['owned_files_sha256'][path.relative_to(b).as_posix()]=m.sha(path)
    save(b/'BUNDLE.json',meta)
    print(json.dumps(dict(status='NEW_SOURCE_AND_FAILED_ACTUAL_LOAD_INDEXED',requests=1670,candidates=0,valid_pairs=0,charge_seconds='UNKNOWN')))


if __name__=='__main__':main()
