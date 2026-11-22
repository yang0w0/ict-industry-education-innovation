"""Document-only Q01-Q10/M4 delta seal. No Go, fixtures, services or network."""
import hashlib
import json
from pathlib import Path
import re
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SHARED = ROOT.parent / 'routecache-parallel-20261113'
INDEX = SHARED / 'routing-performance-lead/first-content-contract-v02/EVIDENCE-INDEX.json'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
assert sha(INDEX) == '6940242e95d2801d8dd5b285deb02383df52aaf01d5204d435422937ce16273d'
index = read(INDEX)
assert len(index['files']) == 14
for r in index['files']:
    assert sha(Path(r['path'])) == r['sha256'], r['path']
old = {
    'analysis/m4-first-content-contract-01/CONTRACT-RECEIPT.json': '3f822ce572f4bb2bcc451bf8ae8e5bc07d73a60e6280a9cb281ab6b530a3803f',
    'analysis/m4-first-content-contract-02/CONTRACT-RECEIPT.json': 'ea26e28d417255734002d0d6c620b7b44923556f0f54d1149a57720c16b0a73d',
    'DELIVERY-RECEIPT-01.json': 'd3ad82c03aeeeeea67f560a8507c816a58222670c063dc512d30afc0e86e98f6',
}
for rel, expected in old.items():
    assert sha(ROOT / rel) == expected
    for f in read(ROOT / rel).get('files', []):
        assert sha(ROOT / f['path']) == f['sha256'], f['path']

delivery = SHARED / 'answer/replay-guard-v12-02/delivery'
archive = delivery / 'source.zip'
source_sha = '2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0'
assert sha(archive) == source_sha
assert sha(delivery / 'FILES-SHA256.json') == '22b43cc257cc39c14a9785208b31b004f1df2e03e2ab2f6a5cab4bde2a222528'
source_map = read(delivery / 'FILES-SHA256.json')
assert len(source_map) == 891
ranges = {
    'internal/registry/registry.go': [(449, 457), (505, 514), (555, 564), (574, 582), (652, 699)],
    'internal/registry/topology.go': [(33, 74), (110, 155), (162, 195)],
    'internal/routing/scheduler.go': [(557, 564), (3952, 3964)],
    'internal/api/server.go': [(1175, 1184), (1204, 1211), (1300, 1308), (1366, 1408), (1544, 1555), (4807, 4843)],
    'internal/api/scalar_observation.go': [(14, 53), (60, 89)],
    'internal/api/observability.go': [(44, 65)],
    'docs/interfaces/registry.md': [(352, 363)],
    'cmd/gateway/main.go': [(598, 615)],
}
evidence = []
with zipfile.ZipFile(archive) as z:
    for rel, blocks in ranges.items():
        data = z.read(rel)
        assert hashlib.sha256(data).hexdigest() == source_map[rel]
        lines = data.decode('utf-8-sig').splitlines()
        evidence.append(dict(path=rel, sha256=source_map[rel],
            excerpts=[dict(first=a, last=b, text='\n'.join(f'{i+1}: {lines[i]}' for i in range(a-1,b))) for a,b in blocks]))
    proposed_name_hits = []
    checked_registry_files = []
    for rel in source_map:
        if rel.startswith('internal/registry/') and rel.endswith('.go') and not rel.endswith('_test.go'):
            checked_registry_files.append(rel)
            for line_no, line in enumerate(z.read(rel).decode('utf-8-sig').splitlines(), 1):
                if re.search(r'\b(registry_epoch|RegistryEpoch|attempt_seq|AttemptSeq)\b', line):
                    proposed_name_hits.append(dict(path=rel, line=line_no))
    assert not proposed_name_hits

def write(name, value):
    path = HERE / name
    assert not path.exists(), name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

write('SOURCE-MAPPING.json', dict(source_zip=str(archive), source_zip_sha256=source_sha,
    source_map_sha256=sha(delivery / 'FILES-SHA256.json'), selected_files=evidence,
    absence_scope=dict(files=checked_registry_files, exact_proposed_names_only=True, hits=proposed_name_hits,
        limitation='No claim that every package has been scanned; published epoch/seq mapping is absent in reviewed M4 source and prior M11 decision.'),
    no_qualification_or_production_mutation=True))

fields = [
    ('IdentityGeneration / InstanceView.IdentityGeneration', 'existing_published', 'registry.go:455,511,555-561; topology.go:57-68,123-130', 'Registry-issued; new identity changes generation, not epoch'),
    ('ScoreBreakdown.BackendIdentityGeneration', 'existing_published', 'scheduler.go:558-563,3957-3959', 'Copy from same selected snapshot'),
    ('fields.backend_identity_generation', 'existing_request_local', 'server.go:4825-4836; retry overwrite1548-1550', 'Diagnostic/current selection scalar, not immutable historical attempt token'),
    ('scalarObservation.attempts/count', 'existing_request_local', 'scalar_observation.go:40-53,75-89', 'Per-request bounded array/count; not cross-request unique uint64 sequence'),
    ('actual adapter.Do boundary', 'existing_call_site', 'server.go:1375-1395,1397-1404', 'Application Do callback; skipped overlap callback makes no actual attempt'),
    ('scalarEvent.ElapsedNS', 'existing_request_local', 'scalar_observation.go:60-64', 'Request-local origin; cannot sort different requests or reconstruct process clock via UnixNS'),
    ('process_session_id/monotonic_origin_id', 'proposed_not_implemented', None, 'One process monotonic domain; generated session evidence required, no PID/wall-clock fallback'),
    ('registry_epoch=(process_session,construction_seq_u64)', 'proposed_not_implemented', 'Future binding near registry.New/main.go:601; not current field', 'One immutable epoch per Registry lifetime; new Registry changes, topology/metrics/cache reset do not'),
    ('SelectedIdentityToken', 'proposed_not_implemented', 'Future selected snapshot to Do; not final fields', 'Copy model/backend/generation/epoch and selected binding before retry; never re-read newer identity to repair'),
    ('generation-state attempt_seq_u64', 'proposed_not_implemented', 'Future per-generation CAS at actual Do', 'Shared across concurrent requests; new actual retry gets new seq; saturation never wraps; missing/exhausted disables new feedback only'),
    ('O/P/committedAt/independent observedAt', 'proposed_not_implemented', None, 'Same process origin ns; new fields inactive; sort K=(O,seq) only in same identity partition'),
    ('firstness_scope_integrity/origin_identity_integrity/O_time_quality/downstream_link_integrity', 'proposed_not_implemented', None, 'W/F-only loss preserves reliable O; first-scope/identity loss differs from timestamp/final-fact loss'),
    ('new_origin_feedback.enabled', 'proposed_not_implemented_default_off', None, 'Absent implementation is not proof of an existing flag; future contract gate needed'),
    ('ordinary_sse final eligibility', 'proposed_not_implemented', None, 'Origin wins + source normal + server delivery complete + no cancel/failure + uncensored + identity/clock/final facts; R not required'),
    ('live producer/subscriber facts', 'existing_product_semantics_new_observation_proposed', 'Q03/Q07 and M11 c989e3c2 decision', 'Complete-frame A preserved; all live excluded from this new M4 training'),
    ('source material/cache policy/server delivery/client R/M4 eligibility', 'independent_facts_not_one_success_flag', 'Q06/Q07', 'Do not change existing complete-material JSON caching merely because downstream write failed'),
]
write('FIELD-MAPPING.json', dict(status='MAPPING_DRAFT_NO_IMPLEMENTATION',
    fields=[dict(field=a, status=b, evidence=c, rule=d) for a,b,c,d in fields],
    epoch_lifecycle=['New process or new Registry -> new epoch', 'Same Registry topology/health/decode/weight/context/cache Reset -> same epoch', 'Identity generation changes inside epoch by existing rules', 'Identity/epoch/seq evidence missing/exhausted -> no new feedback, ordinary R0 unchanged'],
    metadata_design_budget_bytes=561152, metadata_budget_is_not_measured_or_all_owner_bound=True,
    clock_precision='int64 ns is unit, not a claim of 1ns hardware precision'))

cases_path = SHARED / 'answer/first-content-m11-review-01/V01-V20-DECISIONS.json'
cases = read(cases_path)['cases']
assert [r['id'] for r in cases] == [f'V{i:02}' for i in range(1,21)]
overrides = {
    'V01': 'Q01 preserve891 predicate including parts compatibility; first-content visibility is not answer/cache proof.',
    'V04': 'Q02 raw event-byte E counts separators once; skip uncertainty cannot be repaired by later content.',
    'V05': 'Q06 material completeness/cache eligibility is separate from observer and downstream delivery.',
    'V08': 'Q04 observe O/P without changing winner; qualify only ordinary final, not provisional.',
    'V10': 'Q04 preserve staged/legacy/modular original C; no attempt when Do skipped.',
    'V11': 'Q05 count effective cleanup once, not Close API calls once; canceled final rejected.',
    'V12': 'Q05 current891 abnormal ordering conflict remains; actual Close/pumpJoin/release spy required.',
    'V14': 'Q08 source metadata validity vs completeness and protocol terminal/drain separated.',
    'V15': 'Q09 token copied per actual Do; shared generation seq across concurrent requests/retries; epoch and exhaustion required.',
    'V16': 'Q10 separately lose W/F link vs firstness/identity scope; reliable O survives first case.',
    'V17': 'Q09 process monotonic domain required; old request-relative elapsed_ns is not a shared origin.',
    'V18': 'Q03/Q07 complete-frame A functionality preserved; no new live training. Giant-frame/global-bound/fragment-B promises remain unproved.',
    'V19': 'Q06 add nonstream JSON/tool-only/source-complete with write failure: current cache policy unchanged, O_SSE not_streaming, no new SSE training.',
    'V20': 'Q05/Q07 source terminal pending C is not final success; account/reader/lookup barriers distinct.',
}
extra = [
    ('M4-A01', ['V14','V17','V19'], 'Commit ordinary qualified sample then inject decode/length/scrape/P/final events; O age/value unchanged unless a newly qualified sample applies.'),
    ('M4-A02', ['V10','V15','V17'], 'Two Registry lifetimes in same process may reuse numeric generation but epochs differ. Same Registry unchanged reload retains epoch; URL/revision/re-add changes generation. Many concurrent requests share correct generation-state; seqs unique. Retry copies a new immutable selected token, never final fields; stale/missing/exhausted identity drops feedback while ordinary Do/release proceeds.'),
    ('M4-A03', ['V15','V17','V19'], 'K=(O,seq) lexicographic strictly increases within epoch/model/backend/generation; equal-O higher-seq applies once, lower/duplicate keys do not, foreign epoch/clock never compared. Existing generation counter overflow evidence is missing: new feedback disabled, never wrap/rebind.'),
    ('M4-A04', ['V11','V12','V16','V20'], 'Owner once/token and 128-slot bounded metadata: duplicate/cancel/drop cannot repeat update or release early. W/F-only marker loss leaves reliable O and may train if independent server-complete/all required facts exist; first-range/identity loss makes firstness unknown; final-fact loss blocks training without clearing O.'),
    ('M4-A05', ['V08','V10','V15','V17'], 'Decisions before P, between P and final commit, and after qualified commit: only last may use explicitly enabled new final signal; age from O. Default/off or missing identity means no new model update. Never backfill45 cold dispatches.'),
    ('M4-A06', ['V08','V10','V11','V18','V19'], '24 headers-before-correct-HIT references are888 historical controls with unknown O, not891 new PASS; keep original winner semantics, offline reuse judge only. Live excluded from training; JSON source/cache/write/R/M4 facts kept separate, no cache policy change on write failure.'),
]
write('ASSERTION-MAPPING.json', dict(status='ALL20_AND6_NOT_RUN', original_M11_counts=index['original_review_counts'],
    counts_are_review_not_execution=True, source_cases_sha256=sha(cases_path),
    V01_V20=[dict(id=r['id'], original_review_verdict=r['verdict'], original_execution='NOT_RUN',
        current_execution='NOT_RUN', M4_delta=overrides.get(r['id'], 'Retain original oracle with Q01-Q10 common identity/clock/default-off boundaries; no new execution.')) for r in cases],
    M4_assertions=[dict(id=i, reuse=v, oracle=o, execution='NOT_RUN') for i,v,o in extra],
    historical24='888 only; O UNKNOWN; fixture reconstruction/preservation NOT_RUN',
    cold45='888 only; no valid historical TTFT; future O never backfilled'))

missing = [
    'No isolated candidate implementation/hash of epoch/process session/selected token/generation-state CAS exists.',
    'No per-attempt immutable copy and same-generation concurrent seq allocation/exhaustion proof; current request fields/count are insufficient.',
    'No new shared monotonic origin O/P/commit source or firstness/downstream-marker split implementation.',
    'No ordinary-source server-written-complete binding and actual Close/pumpJoin/lookupJoin/release spy fixture; V12 conflict not resolved by this contract.',
    'No public24 controlled fixture mapping for winner/correct reuse; no private GT should be loaded.',
    'No actual memory layout/backing/metadata/drop bounds or generation-state lifecycle verification.',
    'No candidate receipt, narrow commands/deadlines, fresh signed Go ticket; existing891 qualification remains separate unchanged.',
]
write('NARROW-REQUEST.json', dict(status='PRECONDITION_DRAFT_NOT_READY_NOT_GRANTED', ready=False, runnable=False,
    proposed_scope='Future isolated M4 identity/clock/finite metadata + ordinary-SSE controlled fixture only; no Qdrant/realMock/network/native/C32 or cache policy/live protocol change',
    reused_ids=['M4-A01','M4-A02','M4-A03','M4-A04','M4-A05','M4-A06','V01','V08','V10','V12','V15','V16','V17','V19','V20'],
    missing_evidence=missing,
    failure_oracles=['Any seq duplicate/wrap or old-generation/epoch retagging',
        'Any independent age refreshed by decode/final receipt or cross-request relative-clock comparison',
        'Any training from live/nonstream/cache/provisional/canceled/failed/unknown-final scope',
        'Reliable O cleared only due to W/F link loss, or firstness rescued after actual first-range/identity loss',
        'Any winner/cache-policy/byte change, origin leak before C, wrong/NEW reuse, premature release/reader return or hidden join failure',
        'Any enabled feedback on missing finite bound/identity/source evidence; any new business failure caused by feedback-only disable/drop'],
    candidate_source='NOT_CREATED', commands='NOT_SPECIFIED_UNTIL_IMPLEMENTATION_AND_OWNER_REVIEW',
    grant=None, execution='NOT_RUN', signature_authority='sole coordinator via group leader; no existing ticket reused'))

for rel, expected in old.items():
    assert sha(ROOT / rel) == expected
files = [HERE / 'M4-合同差量-v03.txt', HERE / 'SOURCE-MAPPING.json', HERE / 'FIELD-MAPPING.json',
         HERE / 'ASSERTION-MAPPING.json', HERE / 'NARROW-REQUEST.json', Path(__file__)]
receipt = dict(stage='M4-Q01-Q10-DELTA-03', created_unix=time.time(),
    status='OFFLINE_DRAFT_READY_FOR_MERGE_ORDINARY_EXECUTION_NOT_READY_ALL_NOT_RUN',
    shared_index=dict(path=str(INDEX), sha256=sha(INDEX), verified_inputs=14),
    canonical891=dict(source_zip_sha256=source_sha, map_sha256=sha(delivery / 'FILES-SHA256.json'), selected_source_files_verified=len(evidence),
        qualifier_and_production_unchanged=True, no_claim_all891_conformance=True),
    original_review_counts=index['original_review_counts'], original_review_is_not_execution=True,
    existing_generation_vs_new_epoch_seq_distinguished=True, new_epoch_seq_toggle_implemented=False,
    live_new_training='EXCLUDED', ordinary_final_contract='origin winner, source normal, server complete, no cancellation/failure/censoring, valid identity/clock and required final facts',
    W_F_only_marker_loss='preserve reliable O; missing final required facts independently block training',
    JSON_material_cache_server_R_M4_facts='SEPARATE_NO_EXISTING_CACHE_POLICY_CHANGE',
    base_cases=20, M4_assertions=6, all_execution='NOT_RUN', narrow_request_ready=False,
    production_changes=[], Go_native_C32_services=0, old_receipts_preserved=old,
    files=[dict(path=str(p.relative_to(ROOT)), sha256=sha(p), bytes=p.stat().st_size) for p in files])
write('DELTA-RECEIPT.json', receipt)
print(json.dumps(dict(path=str(HERE / 'DELTA-RECEIPT.json'), sha256=sha(HERE / 'DELTA-RECEIPT.json'),
    verified_inputs=14, selected891files=len(evidence), base_cases=20, extra_assertions=6, execution='NOT_RUN', ready=False)))
