"""Complete source-derived binding tables and bounded, explicitly unissued decisions."""
from pathlib import Path
import json
import sys
from unittest.mock import patch
from collect_sources import ROOT, OLD, OWNER, R13, read, ref, sha, save, critical


def main():
    packet_path = R13/'runs/finance-packet.json'
    packet = read(packet_path)
    helper = Path(packet['session']['helper_python']['path'])
    actual_helper = ref(helper)
    if actual_helper['sha256'] != packet['session']['helper_python']['sha256']:
        raise ValueError('Designated interpreter drift')
    site = helper.parent.parent/'Lib/site-packages/psutil'
    interpreter = dict(status='FILE_BOUND_ORIGINAL_DESIGNATED_HELPER_NOT_NEW_PROCESS',
        source=ref(packet_path), helper=actual_helper, ordinary_sid=packet['session']['controller']['sid'],
        pyvenv_cfg=ref(helper.parent.parent/'pyvenv.cfg'), psutil_init=ref(site/'__init__.py'),
        psutil_native_extensions=[ref(path) for path in sorted(site.glob('*psutil_windows*.pyd'))],
        exact_argv_prefix=[str(helper),'-E','-S','-B'],
        future_obligations=['Bind actual PID+creation FILETIME+SID+image SHA before GroupMutex/marker/finance',
            'Retain ensure_designated_psutil under -E -S -B; do not remove -S or use relative entry',
            'Actual restricted worker SID/token/manifest source must come from new owning provision receipts'],
        current_observer_is_not_designated_controller=True, formal_controller_pid=None)
    save('DESIGNATED-INTERPRETER-BINDING.json',interpreter)
    binding = read(ROOT/'CONTROLLER-IDENTITY-BINDING.json')
    binding['review_observer_interpreter'] = binding.pop('proposed_interpreter')
    binding['proposed_designated_controller_interpreter'] = actual_helper
    binding['designated_source'] = ref(ROOT/'DESIGNATED-INTERPRETER-BINDING.json')
    save('CONTROLLER-IDENTITY-BINDING.json',binding)
    sys.path.insert(0,str(ROOT/'controller-review'))
    import review_controller
    with patch('subprocess.Popen',side_effect=AssertionError('No activation in simulation')), \
         patch('socket.socket',side_effect=AssertionError('No HTTP in simulation')):
        simulated = review_controller.simulate(ROOT/'controller-review','worker:c32-p1-g')
    save('NEW-BINDING-FIRST-FAILURE-SIMULATION.json',simulated)
    manifest = read(ROOT/'RETAINED-PROTECTED-MANIFEST.json')
    points = {row['path']:row for row in read(ROOT/'POINT-METADATA.json')['roots_and_known_backings']}
    old_files = []
    for volume in manifest['summary']['volumes']:
        point = points[volume['backing_path']]
        old = volume['file']
        expected_id = [old['file_id'][0],int.from_bytes(bytes.fromhex(old['file_id'][1]),'little')]
        old_files.append(dict(phase=volume['phase_id'],kind=volume['kind'],path=volume['backing_path'],
            size_matches=point.get('size_point_bytes')==old['eof_bytes'],
            file_id_matches=point.get('identity')==expected_id,
            footer_matches=point.get('footer_sha256')==old['fixed_footer']['footer_sha256'],
            full_VHD_content_rehashed=False, new888_authority=False))
    save('RETAINED-VHD-IDENTITY-COMPARISON.json',dict(source=manifest['source'],files=old_files,
        all18_metadata_match=all(row['size_matches'] and row['file_id_matches'] and row['footer_matches'] for row in old_files),
        note='Same observed fileID/size/footer points only, not full-content or mounted/current authority proof'))
    proposal = read(ROOT/'NONCE-PROPOSAL.json')
    resource = read(ROOT/'RESOURCE-WINDOW-REQUEST.json')
    review = read(ROOT/'CONTROLLER-INSPECT.json')
    save('DECISION-BOUNDARIES.json',dict(
        prepared_G_sha256=sha(ROOT/'controller-review/config/G-full.proposed.json'),
        adoption='PREPARATION_FIXED_ONLY; native typed/full-L3 qualification and formal adoption remain separate',
        roots=proposal['proposed_roots'], candidate_nonce=proposal['candidate_nonce'], nonce_status='UNISSUED_PROPOSAL',
        actual_owning_grant=None, proposed_formal_invocation_marker=None, formal_controller_identity=None,
        binding_status=review['status'], actual_R13_marker='CONSUMED', actual_R14_template='PENDING_NOT_APPROVAL',
        resources=dict(exact_scope=ref(ROOT/'ROOT-SET.proposed.json'),request=ref(ROOT/'RESOURCE-WINDOW-REQUEST.json'),
            exclusive_ticket=None,full_inventory=None,stable_RAM=None,frozen_growth_upper_bound=None,
            exact_fixed18_VHD_backing_bytes=resource['growth']['exact_fixed18_VHD_backing_bytes'],continuous_bound=None),
        finance=dict(owner='validation leader integrates finance subdirectory independently',
            exact_amount_original_currency=None,rate=None,current_charges=None,available_funding=None,
            old_reference_seconds=9800,C64_separately_protected_seconds=1030,
            required_originals=['Original fee rate/application rules and original-currency billing receipts',
                'Complete real seven-line reconciliation and owning new finite seconds/funding decision']),
        next_owning_decisions=[
            'Issue only a concrete read-only60s machine window against resource request SHA after all performance lines normally return',
            'Confirm these exact execution/backing/mount/authority/probe roots and new controller/interpreter package identity, or give an exact replacement',
            'Owning formal derivation must update old hardcoded nonce/root/scope-count/grant and finance constants, preserve -E -S -B and all failure gates, then reseal/rebind',
            'Use finance reconciliation to set exact amounts or supported intervals/finite seconds; 230/9800 and 30GiB are not reused authorizations',
            'Only actual new authority can issue/consume an official nonce, provision or authorize a formal run'],
        service_or_HTTP_or_Go_or_formal_load_authorized=False))
    after = critical()
    save('OWNER-FINAL-READONLY-PROOF.json',dict(before=read(ROOT/'OWNER-BEFORE.json'),after=after,
        unchanged=after==read(ROOT/'OWNER-BEFORE.json'),ledger_writes=0,ticket_writes=0,
        nonce_issuance=0,nonce_consumption=0,volume_mutations=0,process_stops=0,Go_jobs=0,HTTP=0))
    if after != read(ROOT/'OWNER-BEFORE.json'):
        raise ValueError('Critical external drift')
    print(json.dumps(dict(status='EVIDENCE_BOUND_NOT_AUTHORIZED',retained_VHD_metadata_match=
        read(ROOT/'RETAINED-VHD-IDENTITY-COMPARISON.json')['all18_metadata_match'],
        owning_decisions='DECISION-BOUNDARIES.json')))


if __name__ == '__main__':
    main()
