"""Verify the supplied final888 E2E evidence only; never reruns tests/services."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
import independent_metrics as m
import prepare_acceptance as audit

E2E=ROOT.parents[1]/'e2e'
VERSION=E2E/'versions/final-drain-mock-v12-06'
RUN=VERSION/'runs/public-run-all-01'
PREVIOUS=ROOT.parent/'admission-final888-20261113-05/snapshot-1794568487246016200/ADMISSION-888.json'
RESULT_SHA='660ebd38c3b4a640b2b53261c1367a291260f8ab1e6099a398f05ddea60ad666'
RETURN_SHA='bc409a7d8b82b9a1e49019fed96be92813db5edb0bd4282ae373c43bf37c77e5'
RETURN_LEASE_SHA='c524185a04dc63fee11abacfd42cec06ec40ddc65dd9259d97dbb23c11e7830c'
OWNER_LEASE_SHA='8a8c150c34952af06d26c0143793175674dcd00e2f0148fd1d9c5cd513db6b5d'


def dump(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def pinned(path,wanted):
    m.require(m.sha(path)==wanted,'evidence SHA mismatch: '+str(path))
    return m.read(path)


def main():
    out=ROOT/('verified-'+str(time.time_ns()));out.mkdir()
    previous=m.read(PREVIOUS)
    critical_paths=[Path(p) for p in previous['read_only']['before']]
    before={str(p):audit.ref(p) for p in critical_paths}
    result=pinned(RUN/'RESULT.json',RESULT_SHA)
    returned=pinned(VERSION/'WINDOW-RETURN.json',RETURN_SHA)
    leases=pinned(VERSION/'WINDOW-RETURN-LEASE.json',RETURN_LEASE_SHA)
    owner_lease=pinned(E2E/'performance-window.json',OWNER_LEASE_SHA)
    expected_binary={key:previous['sealed_members'][key]['sha256'] for key in ['gateway.exe','mock-backend.exe']}
    m.require(result['source_files']==888 and result['source_version']=='final-drain-mock-v12-06' and
              result['source_zip_sha256']==previous['sealed_members']['source.zip']['sha256'] and
              result['binaries']==expected_binary and result['post_run_identity']['binaries']==expected_binary and
              result['post_run_identity']['source_manifest_sha256']==result['source_manifest_sha256'],
              'result is not the same frozen888/source/binaries')
    for name,wanted in expected_binary.items():
        m.require(m.sha(VERSION/'bin'/name)==wanted,'current E2E binary drift')
    m.require(result['status']=='PASS' and result['exit_code']==0 and result['functional_gate_passed'] is True and
              result['all_expected_suites_passed'] is True,'functional result is not PASS')
    m.require(len(result['suite_summary'])==10 and all(x['passed'] is True for x in result['suite_summary']),
              'not all ten suites passed')
    m.require(result['SDK_checks']=={'passed':13,'failed':0} and result['SDK_13_passed'] is True,'SDK13 mismatch')
    raw_log=(RUN/'run-all.log').read_bytes()
    m.require(m.sha(RUN/'run-all.log')==returned['raw_run_all_sha256'],'raw run-all log drift')
    # The log combines legacy Windows Chinese encoding and UTF8 child output.
    # Validate unambiguous ASCII markers against original bytes; never replace/rewrite bytes.
    tail=raw_log[raw_log.rfind(b'################'):]
    labels=[re.sub(rb'^\s*\[PASS\]\s*',b'',x).strip() for x in tail.splitlines()
            if re.match(rb'^\s*\[PASS\]\s*',x)]
    fixed={b'structure-gate.ps1',b'go vet',b'smoke-p0.ps1',b'p1-routing.ps1',b'p2-cache.ps1',
           b'p3-prefix.ps1',b'p2_singleflight.py',b'p4-reliability.ps1',b'contract_openai_sdk.py'}
    m.require(len(labels)==10 and len([x for x in labels if x.startswith(b'go test')])==1 and
              fixed.issubset(set(labels)) and b'[FAIL]' not in raw_log,'raw ten-suite summary mismatch')
    m.require(b'--- go vet ---' in raw_log and b'--- go test ---' in raw_log and b'-race' in raw_log and
              'CGO0' in result['race'],'missing non-race fullGo/vet evidence')
    config=m.read(RUN/'config.json')
    m.require(m.sha(RUN/'config.json')==result['config_sha256'] and config['cache']['l3']['enabled'] is False,
              'public script L3 scope differs')
    signals=[]
    expected_codes={'put503':1,'total_budget_timeout':1,'embedding503':1,'success':0}
    for item in result['signal_fixture_receipts']:
        p=Path(item['path']).resolve()
        m.require(p.is_relative_to(RUN.resolve()),'signal receipt outside this run')
        signal=pinned(p,item['receipt_sha256'])
        m.require(m.sha(p.parent/'gateway.log')==item['raw_log_sha256']==signal['raw_log_sha256'],
                  'signal raw log mismatch')
        signal_config=m.read(p.parent/'config.json')
        m.require(signal_config['cache']['l3']['enabled'] is True,'signal fixture did not enable L3')
        m.require(signal['case'] in expected_codes and signal['passed'] is True and
                  signal['exit_code']==expected_codes[signal['case']] and signal['helper_reaped'] is True and
                  signal['forced_cleanup'] is False and signal['dependency_active_after_reap']==0 and
                  item['binary_sha256']==expected_binary['gateway.exe'],'signal closure/scope/result mismatch')
        signals.append(dict(case=signal['case'],exit_code=signal['exit_code'],expected_negative_exit=signal['exit_code']!=0,
            unique_puts=signal['unique_puts'],L3_enabled=True,helper_reaped=True,forced_cleanup=False,
            receipt=audit.ref(p),raw_log=audit.ref(p.parent/'gateway.log')))
    m.require({x['case'] for x in signals}==set(expected_codes) and len(signals)==4,'four signal cases not complete')
    closes={}
    for item in result['closures']:
        p=RUN/(item['role']+'-closed.json');closed=m.read(p)
        m.require(closed==item and closed['forced'] is False and closed['exit_code']==0,
                  'outer service closure mismatch')
        closes[item['role']]=audit.ref(p)
    m.require(set(closes)=={'gateway','mock-a','mock-b','mock-c'},'outer four-service set differs')
    run_close=m.read(RUN/'run-all-closed.json')
    m.require(run_close['exit_code']==0 and run_close['forced'] is False and
              run_close['pid']==m.read(RUN/'run-all-started.json')['pid'],'original run-all closure mismatch')
    m.require(result['all_closed_no_force'] and result['all_resource_handles_terminal'] and
              result['resource_handles_after_close']==[],'resource handle closure is incomplete')
    m.require(returned['state']==leases['state']==owner_lease['state']=='RELEASED' and
              returned['RESULT_sha256']==leases['RESULT_sha256']==RESULT_SHA and
              leases['WINDOW_RETURN_sha256']==RETURN_SHA and returned['original_run_all_invocations']==1 and
              returned['ticket_consumed_once'] is True and returned['outer_closures']==result['closures'] and
              returned['ports_verified_free']==result['ports_verified_free'], 'dedicated return/lease chain differs')
    for item in leases['leases'].values():
        snapshot=pinned(Path(item['snapshot']),item['sha256'])
        m.require(item['sha256']==OWNER_LEASE_SHA and snapshot['state']=='RELEASED','release lease snapshot mismatch')
    consumed=m.read(result['grant_consumption'])
    m.require(consumed['authority_sha256']==returned['ticket_sha256'] and
              consumed['grant_sha256']==m.sha(RUN/'grant.json') and Path(consumed['out'])==RUN,
              'engineering ticket consumption binding differs')
    budget=audit.ledger_audit()
    r14_grant=m.read(audit.OWNER/'c32-final-restart-seal-r14-20261108/runs/PENDING-APPROVAL-GRANT.json')
    after={str(p):audit.ref(p) for p in critical_paths}
    m.require(before==after,'owner budget/authorization changed during verification')
    report=dict(status='PASS_SCOPED_FUNCTIONAL_DELTA',at_utc=datetime.now(timezone.utc).isoformat(),
        previous_admission=audit.ref(PREVIOUS),functional_before='NOT_RUN',
        functional_after='PASS_WITH_ACTUAL_FINAL888_PUBLIC_E2E_EVIDENCE',
        result=audit.ref(RUN/'RESULT.json'),run_all_log=audit.ref(RUN/'run-all.log'),
        raw_log_read_mode='mixed encodings; original bytes retained, ASCII ten-suite markers checked',
        source_files=888,binaries=expected_binary,source_zip_sha256=result['source_zip_sha256'],
        suites_passed=10,SDK_passed=13,signal_cases=signals,outer_closures=closes,
        dedicated_return=audit.ref(VERSION/'WINDOW-RETURN.json'),return_leases=audit.ref(VERSION/'WINDOW-RETURN-LEASE.json'),
        owner_lease=audit.ref(E2E/'performance-window.json'),ports_verified_free_per_receipts=result['ports_verified_free'],
        scope=dict(public_script_gateway_L3_enabled=False,signal_gateway_L3_enabled=True,
            signal_dependencies='controlled fake HTTP dependencies; not real model or generic L3 system qualification',
            full_Go_vet='PASS_CGO0_NON_RACE',race_history='Original parent race failure retained; limited fixture supplement and RedisSKIP unchanged',
            live_port_probe_by_this_line=False,formal_performance='NOT_RUN',PPU_Qwen='NOT_RUN'),
        engineering_window='This consumed one-shot publicE2E ticket is not formalD/G authorization; subsequentholdout ticket is separate and unused by this line',
        E2E_script_seconds=result['seconds'],exact_E2E_global_charge_seconds='UNKNOWN; script wall time is not an accounting posting',
        current_ledger=budget,R13='Consumed invocation preserved',
        R14=dict(template=r14_grant['is_template'],test_only=r14_grant['test_only'],status=r14_grant['status'],scope='old-source preparation, not final888 actual approval'),
        formal_admission='NO_GO',
        unchanged_gaps=['current full resource inventory/growth/stableRAM/continuous gates',
            'all seven-line actual charge reconciliation and exact new finite budget',
            'one complete final G config/model/cache/observability and same dual-upstream directD topology',
            'actual final888 owning controller/group bindings and composition proof',
            'actual new once-only formal authorization; any transfer/quota change only at known amount',
            'new formalDG/GD/DG six600s arms and full owner gate chain'],
        minimum_next='Group lead may close only the scoped final888 functional gate; preserve independent formalNO_GO and hand current remaining engineering/resource/accounting items to coordination without rerunningE2E',
        read_only=dict(before=before,after=after,unchanged=True,tests_rerun=0,Go_jobs=0,native_jobs=0,
            HTTP=0,load=0,ledger_writes=0,authorization_writes=0,other_line_messages=0))
    reference=out/'reference';reference.mkdir()
    for p in [RUN/'RESULT.json',RUN/'run-all.log',VERSION/'WINDOW-RETURN.json',VERSION/'WINDOW-RETURN-LEASE.json']:
        shutil.copyfile(p,reference/p.name)
    dump(out/'FUNCTIONAL-DELTA.json',report)
    print(json.dumps(dict(status=report['status'],out=str(out),suites=10,SDK=13,signal_cases=4,
                         formal_admission='NO_GO',experiments_repeated=0),ensure_ascii=False))


if __name__=='__main__':main()
