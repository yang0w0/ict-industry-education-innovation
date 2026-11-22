"""Prepare code review evidence from pinned files and synthetic objects only."""
from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
from collector import collect,assess_absence,CONTRACT_SHA256,ROOT_SET_SHA256
from provider import RecordProvider
from fixtures import graph,absence
from test_collector import add_mount_alias

ROOT=Path(__file__).resolve().parent
AUTH=ROOT.parent/'authority-resources-controller'
ANALYSIS=AUTH/'read-window-01-analysis'


def read(path):return json.loads(Path(path).read_text('utf-8-sig'))


def ref(path):
    path=Path(path)
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)


def save(name,value):
    with (ROOT/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def main():
    contract=ANALYSIS/'COLLECTOR-CONTRACT.proposed.json';scope=AUTH/'ROOT-SET.proposed.json'
    if ref(contract)['sha256']!=CONTRACT_SHA256 or ref(scope)['sha256']!=ROOT_SET_SHA256:
        raise ValueError('Adopted contract or33-root source drift')
    source_paths=[contract,scope,ANALYSIS/'MOUNT-MAPPING-18.json',ANALYSIS/'ABSENCE-DIFF-11.json',
        AUTH/'read-window-01/RETURN.json',AUTH/'read-window-01/inventory.json',AUTH/'CONTROLLER-IDENTITY-BINDING.json',
        AUTH/'DESIGNATED-INTERPRETER-BINDING.json',AUTH/'AUTHORIZATION-SOURCE-GRAPH.json',
        AUTH/'NONCE-PROPOSAL.json',AUTH/'RETAINED-PROTECTED-MANIFEST.json',
        AUTH/'CONSUMPTION-REGISTER-READ.json',AUTH/'OWNER-SEALED-READONLY-PROOF.json',
        AUTH/'DELIVERY-SHA256.json',ANALYSIS/'DELIVERY-SHA256.json']
    sources=[ref(path) for path in source_paths]
    save('SOURCE-INDEX.json',dict(sources=sources,source_kind='EXISTING_FILE_BYTES_ONLY_NO_NEW_TARGET_QUERIES'))
    adopted=read(contract)
    save('ADOPTION-SCOPE.json',dict(status='ADOPTED_FOR_OFFLINE_IMPLEMENTATION_AND_VALIDATION_ONLY',
        contract=ref(contract),source_route='Received actual coordinator decision forwarded by validation leader',
        forwarded_by_thread='01a1d4a5-a285-7a91-ba62-c3b0d6c07853',
        decision_owner_thread='01a1d26f-bfb4-7330-a17d-5cbcddcda329',
        actual_measurement_permission=False,new_machine_ticket=None,old_e94_ticket_consumed_and_unusable=True,
        volume_mount_attach_ACL_or_token_permission=False,financial_draft_owner='OTHER_ORIGINAL_FINANCE_MEMBER',
        this_line_financial_draft_created=False))
    save('MOUNT-CANDIDATES-18.json',dict(status='HISTORICAL_ASSOCIATIONS_ONLY_NOT_ALLOWLIST',
        source=ref(contract),candidates=adopted['scope']['known_mount_candidates'],
        actual_current_target_chain=None,measurement_provider='DISABLED'))
    old_identity=read(AUTH/'CONTROLLER-IDENTITY-BINDING.json')
    save('CONTROLLER-AUTHORITY-INTEGRATION.json',dict(status='OFFLINE_INTERFACE_ONLY_NO_OFFICIAL_CONTROLLER_DERIVATION',
        source=ref(AUTH/'CONTROLLER-IDENTITY-BINDING.json'),
        original_controller_modules=[dict(module=x['module'],source=x['original'],copy=x['copy']) for x in old_identity['modules']],
        closed_evidence_adapter=old_identity['wrapper'],designated_interpreter_source=ref(AUTH/'DESIGNATED-INTERPRETER-BINDING.json'),
        authority_source_graph=ref(AUTH/'AUTHORIZATION-SOURCE-GRAPH.json'),
        old_markers_source=ref(AUTH/'CONSUMPTION-REGISTER-READ.json'),
        official_new_controller_identity=None,official_new_nonce=None,official_new_owning_grant=None,
        integration_rule='Synthetic/historical graph_complete never maps to fullscope.complete or runtime admission. Real provider/source/controller/authority/33scope and new ticket must be independently bound before composition.',
        preserved='Original17 modules and ClosedEvidenceAdapter unchanged; no replacement of old guard or worker.'))
    controls=[]
    def record(name,value,expected):
        result=collect(RecordProvider(value));passed=result['graph_complete'] is expected
        if not passed:raise ValueError('Control mismatch: '+name)
        controls.append(dict(name=name,source='SYNTHETIC',expected_graph_complete=expected,
            actual_status=result['status'],host_stock_bytes=result['host_stock_bytes'],
            namespace_totals=result['namespace_file_totals_separate'],partial_counts=result['observed_counts_partial'],
            error_codes=[row['code'] for row in result['errors']],actual_current_measurement=False))
    record('valid_typed_mount_and_file_alias_conservation',graph(),True)
    alias=graph();add_mount_alias(alias);record('same_target_alias_no_double_physical_count',alias,True)
    mutators=[('unknown_reparse',lambda x:x['nodes']['mount'].update(reparse_kind='UNKNOWN')),
        ('GUID_mismatch',lambda x:x['nodes']['mount']['current_chain'].update(observed_target_guid='WRONG')),
        ('permission_unknown',lambda x:x['nodes']['mount']['current_chain']['current_rights'].update(target=None)),
        ('short_bitmap',lambda x:x['nodes']['mount']['current_chain']['bitmap'].update(short_read=True)),
        ('missing_subtree',lambda x:x['nodes'].pop('inner-file')),
        ('metadata_identity_changed',lambda x:x['nodes']['inner-file']['metadata'].update(identity_after=['wrong','file'])),
        ('unknown_allocation',lambda x:x['nodes']['regular'].update(allocated_bytes=None))]
    for name,mutate in mutators:
        value=graph();mutate(value);record(name,value,False)
    one=absence();two=copy.deepcopy(one);two['queries'][1]['os_error']=5
    points=[assess_absence(one),assess_absence(two)]
    if points[0]['absent_at_two_points'] is not True or points[1]['absent_at_two_points'] is not None:
        raise ValueError('Independent child NotFound control mismatch')
    save('SHORT-CONTROLS.json',dict(scope='SYNTHETIC_CPU_RECORDS_ONLY_NOT_MEASUREMENT',graph_controls=controls,
        changed_parent_independent_child_controls=points,
        no_continuous_absence_or_zero_growth_claim=True,original_FAIL_replay='ORIGINAL-FAIL-REPLAY-FINAL.json'))
    cli=[]
    for flags in [[],['--execute']]:
        result=subprocess.run([sys.executable,'-B',str(ROOT/'main.py'),*flags],capture_output=True)
        cli.append(dict(argv=[str(ROOT/'main.py'),*flags],exit_code=result.returncode,
            stdout=result.stdout.decode('utf-8','replace'),stderr=result.stderr.decode('utf-8','replace')))
    if [x['exit_code'] for x in cli]!=[0,2]:raise ValueError('Default/live refusal CLI mismatch')
    save('CLI-DEFAULT-AND-REFUSAL.json',dict(actual_CLI_processes_only=True,results=cli,
        collector_or_target_or_volume_calls=0,HTTP_or_native_services=0))
    save('NEXT-DECISION.json',dict(status='OFFLINE_IMPLEMENTATION_REVIEW_READY_NO_NEW_MEASUREMENT_REQUEST',
        adopted_contract=ref(contract),implemented=['typed-mount current-chain record validator',
            'namespace graph coverage and physical host-backing accounting separation',
            'alias deduplication/cycle/scope/short-read/failure and count-conservation rules',
            'independent first-missing-component exact-child two-point record assessment',
            'default disabled provider and original failure replay without synthetic backfill'],
        unknown_boundaries=['No actual Windows provider, raw target/permission/volume-to-backing acquisition or live capability has been implemented or exercised',
            'Real33-root coverage, real timing/output fit and actual current totals remain NOT_RUN/UNKNOWN',
            'M1 target/volume/backing/rights, M2 exact child raw results, M3 complete actual counts and M4 continuous coverage still missing',
            'No frozen growth, continuous bound, new actual quota, new official controller identity or measurement ticket'],
        next='Review this exact offline implementation; only after an owning decision on a bounded actual provider/code/objects/rights/budget can a single concrete new measurement request be prepared.',
        old_e94_ticket_reusable=False,original_window_FAIL_unchanged=True,
        production_change_or_scanner_or_targeted_probe_requested=False))
    print(json.dumps(dict(status='OFFLINE_IMPLEMENTATION_REVIEW_PREPARED',short_graph_controls=len(controls),
                         independent_child_controls=len(points),CLI_exit_codes=[x['exit_code'] for x in cli])))


if __name__=='__main__':main()
