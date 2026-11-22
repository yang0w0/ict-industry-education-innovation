"""Add concrete owner handoff contracts and future metric manifest to a review bundle."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

import review_controller as controller

ROOT=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text('utf8'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(p,value):
    with p.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2)


def main():
    p=argparse.ArgumentParser();p.add_argument('--bundle',type=Path,required=True);args=p.parse_args();bundle=args.bundle.resolve()
    if not bundle.is_relative_to(ROOT):raise ValueError('bundle escaped review directory')
    controller.inspect(bundle)
    meta=read(bundle/'BUNDLE.json');plan=read(bundle/'PLAN.json');pins=read(bundle/'REVIEW-INPUT-SEAL.json')['binding']
    metric_tool=ROOT.parent/'independent_metrics.py'
    manifest=dict(schema='independent-native-acceptance-v1',synthetic=False,
        status='OUTPUT_TEMPLATE_REQUIRES_REAL_OWNER_IDS_AND_FILE_SHA_NOT_A_MEASUREMENT',arms=[])
    for phase in plan['phases']:
        if not phase['phase_id'].startswith('c32'):continue
        binding=read(bundle/phase['binding']);root=Path(binding['data_root'])/'client/artifacts'
        manifest['arms'].append(dict(role=phase['role'],invocation_id=None,concurrency=32,dispatch_seconds=600,
            topology='dual_direct' if phase['role']=='D' else 'full_gateway',full_cache_enabled=phase['role']=='G',
            source_sha256=pins['source_zip']['sha256'],backend_sha256=pins['mock']['sha256'],
            workload_sha256=pins['requests']['sha256'],controller_sha256=None,
            binary_sha256=pins['gateway']['sha256'] if phase['role']=='G' else None,
            config_sha256=meta['G_config_sha256'] if phase['role']=='G' else None,
            **{key:dict(path=str(root/name),sha256=None) for key,name in [
                ('native_samples','profile_export.jsonl'),('native_raw','profile_export_raw.jsonl'),
                ('native_aggregate','profile_export_aiperf.json')]}))
    write(bundle/'REAL-METRIC-MANIFEST.template.json',manifest)
    write(bundle/'RUNTIME-PROOF-REQUIREMENTS.json',dict(status='NO_ACTUAL_RUNTIME_PROOF_SUPPLIED',
        current_full_inventory=None,root_proposal='FULLSCOPE-PROPOSAL.json',frozen_growth_bytes=None,
        continuous_supported_bound=None,stable_RAM=dict(min_available_bytes=14495514624,seconds=30,
            min_samples=31,max_gap_seconds=2,max_last_age_seconds=2,shared_absolute_inventory_window_seconds=60),
        native_RAM_before_launch_bytes=12884901888,runtime_RAM_floor_bytes=8053063680,
        fresh_provision_manifest=None,ordinary_token_proof=None,real_volume_bitmap_bound=None,
        business_cancel_readback_stop_receipts=None,new_actual_financial_receipt_chain=None,
        semantic_exit=dict(reader='review_controller.ClosedEvidenceAdapter',gateway_stdout='each binding roles.gateway.stdout_relative',
            exact_request_and_drained_events=1,http_drained=True,worker_joined=True,pending=0,active_after_join=0,
            profile_failures_during_drain=0,forced_cancel=False,total_budget_ms=8000),
        authorization_record=None,grant_origin='No user authorization record created here',
        review_paths_are_not_approved_runtime_roots=True))
    write(bundle/'OWNER-INTEGRATION-REQUEST.json',dict(status='CONCRETE_REVIEW_READY_OWNER_DECISIONS_REMAIN',
        proposed_G_config=dict(path=str(bundle/'config/G-full.proposed.json'),sha256=meta['G_config_sha256']),
        fixed_upstreams=plan['topology'],source_and_binaries=pins,
        review_controller=dict(path=str(bundle/'review_controller.py'),sha256=sha(bundle/'review_controller.py')),
        legacy_host=meta['legacy_sources']['host_controller'],legacy_one_shot_entry=meta['legacy_sources']['restart_entry'],
        composition='Retain copied HostController sequencing. Future owner wraps its actually-admitted NativeBackend with ClosedEvidenceAdapter after exact source/volume/financial gates. Review never instantiates that backend.',
        exact_minimum_owner_decisions=[
            'Confirm this one complete G candidate SHA and its same two-Mock curves/model alias, or provide one replacement complete file; native typed/full-L3 qualification remains pending',
            'Choose the actual official group/nonce, protected execution+mount+authority roots and controller package identity; review nonce/ordinary paths are not those identities',
            'Settle all real seven-line work and freeze actual finite fees/funding; legacy9800/referenceC64 obligations are not current fees or transfer approval',
            'Bind current complete roots/growth/dependency hashes and the future exclusive resource/volume/token/stop evidence window',
            'Only after the actual executable package and those concrete gates are reviewable: obtain actual specific one-shot user decision; no R13 replay or R14 template promotion'],
        legacy_copy_rule='Private review copy expressly allowed by current task; old R14 post-approval derivation note was not used as a reason to leave these review artifacts unbuilt. Official derivation/seal remains owner responsibility.',
        live_command=None,formal_admission='NO_GO'))
    project=ROOT.parents[2]
    result=read(project/'routecache-parallel-20261113/e2e/versions/final-drain-mock-v12-06/runs/public-run-all-01/RESULT.json')
    replay=[]
    for item in result['signal_fixture_receipts']:
        log=Path(item['path']).parent/'gateway.log'
        try:
            ack=controller.read_closed_drain_log(log);accepted=True;reason=None
        except ValueError as error:accepted=False;ack=None;reason=str(error)
        if accepted!=(item['case']=='success'):raise ValueError('unexpected real-log replay outcome')
        replay.append(dict(case=item['case'],path=str(log),sha256=sha(log),accepted=accepted,reason=reason,
                           expected_outcome=True,acknowledgement=ack))
    write(bundle/'DRAIN-ADAPTER-ACTUAL-LOG-REPLAY.json',dict(status='PASS_FOUR_EXISTING_LOGS',new_HTTP=0,new_jobs=0,cases=replay))
    added=['REAL-METRIC-MANIFEST.template.json','RUNTIME-PROOF-REQUIREMENTS.json','OWNER-INTEGRATION-REQUEST.json',
           'DRAIN-ADAPTER-ACTUAL-LOG-REPLAY.json']
    meta['owned_files_sha256'].update({name:sha(bundle/name) for name in added})
    (bundle/'BUNDLE.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
    controller.inspect(bundle)
    print(json.dumps(dict(status='REVIEW_PACKAGE_HANDOFF_CONTRACTS_COMPLETE',bundle=str(bundle),formal='NO_GO')))


if __name__=='__main__':main()
