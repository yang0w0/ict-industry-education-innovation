"""Review artifact bookkeeping only. Does not import or execute reviewed code."""
from pathlib import Path
import datetime
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parents[2]
SOURCE = WORK / 'l3-lifecycle-goal-20261113-01/development-v13-891-observability-01'
assert ROOT.name == 'l3-observability-m11-review-01'
assert SOURCE.is_dir()


def sha(body):
    return hashlib.sha256(body).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(name, value):
    target = (ROOT / name).resolve()
    assert target.is_relative_to(ROOT.resolve())
    target.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def ref(snapshot, start, end, purpose):
    path = ROOT / snapshot
    lines = path.read_bytes().decode('utf-8-sig').split('\n')
    assert 1 <= start <= end <= len(lines), (snapshot, start, end, len(lines))
    return dict(snapshot=snapshot, sha256=sha(path.read_bytes()), start=start, end=end,
                line_convention='1-based LF; CR does not add lines', purpose=purpose)


bindings = [
    ('INPUT-BINDING-V01.json', 'draft-v01'),
    ('INPUT-BINDING-AUX-V01.json', 'draft-v01-aux'),
    ('SUPPORTING-SOURCE-BINDING.json', 'supporting-source'),
    ('SUPPORTING-TEST-BINDING.json', 'supporting-source'),
    ('SUPPORTING-KEY-BINDING.json', 'supporting-source'),
    ('INPUT-BINDING-V02.json', 'draft-v02'),
    ('INPUT-BINDING-V03.json', 'draft-v03'),
    ('INPUT-BINDING-V04.json', 'draft-v04'),
    ('INPUT-BINDING-V05.json', 'draft-v05'),
    ('INPUT-BINDING-V06.json', 'draft-v06'),
    ('INPUT-BINDING-V07.json', 'draft-v07'),
    ('AUTHOR-EVIDENCE-BINDING.json', 'author-evidence'),
]
latest = {}
snapshot_count = 0
for binding_name, folder in bindings:
    for row in read(ROOT / binding_name)['files']:
        relative = row.get('relative_path', row.get('relative'))
        snapshot = ROOT / folder / relative
        want = row.get('sha256', row.get('snapshot_sha256'))
        assert sha(snapshot.read_bytes()) == want
        assert row.get('stable', row.get('stable_around_read')) is True
        assert row['after_sha256'] == want
        latest[relative] = snapshot
        snapshot_count += 1

now = datetime.datetime.now(datetime.timezone.utc).isoformat()
drift = []
for relative, snapshot in sorted(latest.items()):
    before = (SOURCE / relative).read_bytes()
    after = (SOURCE / relative).read_bytes()
    reviewed = sha(snapshot.read_bytes())
    drift.append(dict(relative_path=relative, reviewed_snapshot=snapshot.relative_to(ROOT).as_posix(),
                      reviewed_sha256=reviewed, cutoff_sha256=sha(before),
                      after_sha256=sha(after), stable_around_cutoff_read=before == after,
                      drifted_from_reviewed=reviewed != sha(before)))
save('FINAL-DRIFT-CHECK.json', dict(checked_utc=now, working_tree_not_frozen=True,
     applies_only_to_preserved_snapshots=True, files=drift))

base = ROOT / 'baseline891'
unchanged = ['internal/cache/semantic_observation.go', 'internal/api/cache_handler.go',
             'internal/api/server.go', 'internal/api/semantic_overlap.go', 'internal/api/request_execution.go']
baseline_results = []
for relative in unchanged:
    snapshot = latest['source/' + relative]
    a, b = (base / relative).read_bytes(), snapshot.read_bytes()
    assert a == b
    baseline_results.append(dict(path=relative, sha256=sha(a), reviewed_exact_equal=True))
save('BASELINE-COMPARISON.json', dict(canonical891_zip_sha256=
     '2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0',
     comparison_scope='Five named files only; not a whole-tree equivalence claim', files=baseline_results))

evidence = [
    ref('draft-v01/source/internal/api/server.go', 799, 804, 'Existing opt-in trace allocation'),
    ref('draft-v01/source/internal/api/server.go', 1735, 1738, 'Env+loopback+actual test principal/model gate'),
    ref('draft-v01/source/internal/api/cache_handler.go', 379, 405, 'Actual M11 key input construction'),
    ref('draft-v01/source/internal/api/cache_handler.go', 615, 638, 'Actual principal derivation'),
    ref('draft-v01/source/internal/api/cache_handler.go', 679, 709, 'Revision and Extra/max_ctx'),
    ref('draft-v01-aux/source/internal/api/semantic_overlap.go', 131, 137, 'Actual M11 diagnostic output attachment'),
    ref('draft-v01-aux/source/internal/api/request_execution.go', 246, 256, 'Joined abandoned lookup output'),
    ref('draft-v01/source/internal/cache/semantic.go', 1459, 1508, 'Diagnostic off/on allocations and shadow pointer propagation'),
    ref('draft-v01/source/internal/cache/semantic.go', 1521, 1588, 'Distinct normal/reuse branch and admission'),
    ref('draft-v01/source/internal/cache/semantic.go', 1642, 1716, 'Normal search/filter/shortlist and observed-vs-not-executed'),
    ref('draft-v01/source/internal/cache/semantic.go', 1757, 1824, 'Normal scoring, guard and return causality'),
    ref('draft-v01/source/internal/cache/semantic.go', 1964, 1973, 'Original admission wrapper uses same observed implementation'),
    ref('draft-v01/source/internal/cache/semantic.go', 2754, 2785, 'Seven scopes and Session/Evidence distinction'),
    ref('draft-v01/source/internal/cache/semantic.go', 2815, 2826, 'Native generated point IDs are UUID-shaped'),
    ref('draft-v01/source/internal/cache/semantic.go', 678, 704, 'Memory observed subset is actual map iteration, not ANN'),
    ref('draft-v01/source/internal/cache/semantic.go', 4566, 4590, 'Qdrant observed candidates are returned server points'),
    ref('draft-v01/source/internal/cache/semantic_diagnostic_v13.go', 39, 138, 'Privacy transform, 64hex exception and wire bounds'),
    ref('draft-v01/source/internal/cache/semantic_diagnostic_v13.go', 141, 179, 'Candidate checks, subset fingerprint and fixed reject path'),
    ref('draft-v01-aux/source/internal/cache/semantic_reuse_shadow.go', 295, 296, 'Auxiliary shadow calls evaluator with nil explicit trace'),
    ref('draft-v01-aux/source/internal/cache/semantic_reuse_shadow.go', 425, 469, 'Evaluator restores q trace and retains initial gates'),
    ref('draft-v01-aux/source/internal/cache/semantic_reuse_shadow.go', 525, 558, 'Candidate rejection continues; not terminal request rejection'),
    ref('draft-v01-aux/source/internal/cache/semantic_reuse_shadow.go', 595, 677, 'Reuse score/guard/verifier/final fence and return'),
    ref('draft-v04/export_trace.py', 56, 120, 'Branch-dependent declared order, conditional early stop and UNKNOWN'),
    ref('draft-v04/export_trace.py', 123, 171, 'Candidate/stage scope versus independent lookup terminal outcome'),
    ref('draft-v04/export_trace.py', 214, 224, 'Independent lookup outcomes and reject-count limitation'),
    ref('draft-v04/test_export_offline.py', 90, 111, 'Synthetic A reject/B pass/HIT and conflicting-terminal controls'),
    ref('draft-v01/public_controls.py', 1, 38, 'Public input/hash definition only, never product verdict'),
    ref('draft-v01/source/internal/cache/semantic_diagnostic_v13_test.go', 29, 83, '9 real memory-store calls + 2 evaluator + 1 target helper'),
    ref('draft-v01/source/internal/cache/semantic_diagnostic_v13_test.go', 86, 115, 'Entered reviewer before crossing TTL in fake fixture'),
    ref('draft-v01/source/internal/cache/semantic_observation_test.go', 348, 366, 'Old Observer off/on; not new Diagnostic off/on'),
    ref('supporting-source/source/internal/cache/semantic_source_evidence_test.go', 36, 49, '32-character enqueue scope assertion incompatible with sanitized64'),
    ref('supporting-source/source/internal/cache/semantic_source_evidence_test.go', 62, 76, 'Default-off allocation covers three helpers only'),
    ref('supporting-source/source/internal/cache/semantic_integer_reuse_test.go', 59, 87, 'Actual typed Orchestrator pipeline with fake dependencies'),
    ref('supporting-source/source/internal/cache/semantic_reuse_enforce_test.go', 12, 39, 'Actual typed LookupSemantic enforce with fixture dependencies'),
    ref('supporting-source/source/internal/api/l3_diagnostics_test.go', 8, 26, 'M11 predicate test only, no handler invocation'),
    ref('draft-v03/prepare_qualification.py', 107, 126, 'Proposed expanded Go regex and leaf/top requirements'),
    ref('draft-v03/study_driver.py', 49, 72, 'Actual subprocess command dispatch and observed test-name requirements'),
    ref('supporting-source/source/internal/cache/key.go', 220, 232, 'ShortHash n is hex character count; scope length32 is established'),
    ref('draft-v05/source/internal/cache/semantic_diagnostic_v13.go', 37, 51, 'F2 fixed: raw ID semantics handled before generic64hex passthrough'),
    ref('draft-v05/source/internal/cache/semantic_diagnostic_v13.go', 189, 192, 'F1 fixed: reject helper receives actual path'),
    ref('draft-v05/source/internal/cache/semantic_reuse_shadow.go', 425, 464, 'F1 fixed: callers pass actual shadow/enforce path'),
    ref('draft-v05/source/internal/cache/semantic_source_evidence_test.go', 45, 49, 'F3 fixed: enqueue expected value is the exported scope digest'),
    ref('draft-v06/source/internal/cache/semantic_diagnostic_v13_test.go', 23, 44, 'New Go-source64hex/UUID/raw ID and null/missing/digest controls; NOT_RUN'),
    ref('draft-v06/source/internal/cache/semantic_diagnostic_v13_test.go', 47, 66, 'Actual auxiliary evaluator/observer with manually seeded main events; NOT_RUN'),
    ref('draft-v06/prepare_qualification.py', 113, 133, 'Updated proposed18top/16mandatory new leaves; not current recorded plan'),
]
save('EVIDENCE-RANGES.json', evidence)

issues = [
    dict(id='F1', priority='P2', status='OPEN_IN_REVIEWED_SOURCE',
         issue='Auxiliary reuse_shadow rejection has fixed reuse_enforce path',
         trigger='normal lookup carries Diagnostic and ReuseShadow mode=shadow',
         consequence='Raw event path misattributes auxiliary rejection to enforce', evidence_indices=[7, 17, 18, 19]),
    dict(id='F2', priority='P2', status='OPEN_IN_REVIEWED_SOURCE',
         issue='Generic64hex passthrough includes unspecialized raw point ID fields',
         trigger='Typed/memory raw ID is exactly64hex; emitted as top1_id/top2_id/profile_id',
         native_limit='Generated native UUID IDs do get hashed; no runtime leak observed',
         consequence='Unconditional all-raw-point-IDs-hashed contract not established', evidence_indices=[10, 13, 16]),
    dict(id='F3', priority='P2', status='OPEN_IN_REVIEWED_SOURCE',
         issue='Enqueue evidence test still expects32-character unexported scope instead of sanitized64',
         trigger='Proposed expanded regex runs TestSemanticSourceEvidenceEnqueuePreservesCapturedStageViewAndAdmission',
         consequence='Static implementation/assertion conflict; NOT a runtime test result', evidence_indices=[16, 30, 35, 37]),
]
for issue, resolved in zip(issues, [[39, 40], [38], [41]]):
    issue['initial_status'] = issue.pop('status')
    issue['status'] = 'STATIC_FIXED_IN_AUTHOR_V05; GO_NOT_RUN'
    issue['resolution_evidence_indices'] = resolved
save('FINDINGS.json', dict(status='NO_REMAINING_F1_F2_F3_STATIC_BLOCKER_IN_BOUND_V05', evidence_index_base=0,
     findings=issues, known_exporter_fix=dict(status='STATICALLY_FIXED_IN_CAPTURED_V04',
     branch_dependent_earliest=True, candidate_reject_distinct_from_lookup_terminal=True,
     source='draft-v04/export_trace.py', sha256=sha((ROOT/'draft-v04/export_trace.py').read_bytes()),
     reviewer_executed_author_python=False,
     author_execution_evidence='READ: author16 Python tests exit0/logs+inputs bound;6 stored synthetic rows consistent; not Go/M8/M11 execution'),
     recipient_thread='01a1d4a5-9e7a-7651-a8ba-7e789db65f89',
     no_duplicate_implementation_task=True, final_author_tree_not_frozen=True))

control_source = latest['source/internal/cache/semantic_diagnostic_v13_test.go']
other_sources = [control_source,
    ROOT/'supporting-source/source/internal/cache/semantic_integer_reuse_test.go',
    ROOT/'supporting-source/source/internal/cache/semantic_source_evidence_test.go',
    ROOT/'supporting-source/source/internal/cache/semantic_reuse_enforce_test.go']
tops = sorted({name for p in other_sources for name in
               re.findall(r'^func (Test\w+)\(', p.read_text(encoding='utf-8-sig'), re.M)
               if re.match(r'^Test(V13Diagnostic.*|SemanticSourceEvidence.*|SemanticReuseEnforce.*|GuardedIntegerReusePipeline)$', name)})
assert len(tops) == 18
plan = read(ROOT/'draft-v01/PLAN.json')
command = next(x for x in plan['commands'] if x['name']=='public-controls')['argv']
pattern = command[command.index('-run')+1]
selected = [name for name in tops if re.fullmatch(pattern,name)]
assert len(selected) == 5
current_plan = read(ROOT/'draft-v07/PLAN.json')
assert set(current_plan['expected_test_tops']) == set(tops)
assert len(current_plan['expected_new_control_leaves']) == 16
save('ENTRY-COVERAGE.json', dict(
    all_runtime_results='NOT_RUN_BY_REVIEWER',
    initial_recorded_plan_snapshot='draft-v01/PLAN.json', initial_go_argv=command,
    latest_recorded_plan_snapshot='draft-v07/PLAN.json',
    latest_go_argv=next(x for x in current_plan['commands'] if x['name']=='public-controls')['argv'],
    initial_plan_tops_among_initial_v01_source=4,
    initial_plan_wildcard_tops_among_reviewed_v06_source=selected,
    proposed_prepare_script='draft-v06/prepare_qualification.py',
    proposed18_top_names=tops, proposed_mandatory_new_leaves=16, latest_recorded_plan_matches_proposal=True,
    controls=[
        dict(group='public_controls.py12', count=12, entry='Synthetic input definitions/document hashes', layer='INPUT_ONLY', product_oracle=False),
        dict(group='positive+7scopes+expiry', count=9, entry='semanticMemoryStore.Search + sameSemanticFence', layer='REAL_M8_STORE_DIRECT_TYPED_INPUT', m11=False, native_qdrant=False),
        dict(group='history+tool_evidence', count=2, entry='evaluateReuse preconditions', layer='REAL_M8_DECISION_WITH_FIXTURE_DEPENDENCIES', m11=False),
        dict(group='same_answer_different_fact', count=1, entry='semanticEntryFrom + semanticTargetMemo.mismatch', layer='REAL_LOCAL_HELPER_NOT_FULL_LOOKUP', m11=False),
        dict(group='ExpiryAfterReview', count=1, entry='evaluateReuse + fakeStore + httptest reviewer', layer='REAL_M8_DECISION_WITH_FIXTURE_DEPENDENCIES', m11=False),
        dict(group='WirePrivacyAndPrecision', count=1, entry='SemanticTrace.Add', layer='HELPER_ONLY', m11=False),
        dict(group='BranchOwnership', count=2, entry='observeReuseShadow/evaluateReuse early rejection', layer='REAL_M8_SUBFUNCTION_WITH_MANUAL_MAIN_TRACE_EVENTS', full_normal_lookup=False, m11=False),
        dict(group='SourceEvidence', count=3, entry='source/evidence/enqueue helpers', layer='HELPER_AND_QUEUE_ONLY', m11=False, limitation='F3 statically fixed in v05; allocation control does not cover full lookup'),
        dict(group='GuardedIntegerReusePipeline', entry='Orchestrator.StoreSemantic/LookupSemantic', layer='REAL_M8_PRODUCT_PIPELINE_WITH_FAKE_STORE_HTTP_DEPENDENCIES', m11=False),
        dict(group='SemanticReuseEnforce', entry='M8 typed LookupSemantic/evaluator; individual tests differ', layer='M8_REGRESSION_FIXTURE_TESTS', m11=False, latest_recorded_plan_selected=True),
        dict(group='ObserverOffOnEquivalent', entry='semanticCache.lookup + fake services/store', layer='OLD_SCALAR_OBSERVER_SWITCH', new_diagnostic_switch=False),
        dict(group='M11DiagnosticsPredicate', entry='l3DiagnosticsAllowed', layer='M11_HELPER_ONLY', selected_by_cache_package_command=False, handler=False),
        dict(group='Exporter_A_reject_B_pass_HIT', entry='Manual version2 synthetic events into convert/summarize', layer='PYTHON_EXPORT_CONTRACT_ONLY', author_reported_python_tests=16, stored_synthetic_rows=6, author_report_logs_inputs_checked=True, real_M8_or_M11=False),
        dict(group='M11_actual_handler_output', entry='server LookupSemantic -> observeSemanticResult or joined request_execution', layer='STATIC_WIRING_ONLY', requests_executed=0),
    ],
    lookup_terminal_is_not_http_response_selection=True,
    historical161_scope_and_eligible_runtime='UNKNOWN_UNCHANGED',
    new_source_qualification='NOT_RUN', diagnostic_off_on_performance='UNKNOWN',
    query_memo='OFF_UNCHANGED', sse892_p06='NOT_MODIFIED_NOT_REQUALIFIED',
    controller_registration='AUTHOR_AND_LEAD_OWNED; no controller runtime approval from this M11 review'))

json_count = 0
for path in ROOT.rglob('*.json'):
    if path.name not in ('REVIEW-RECEIPT.json', 'FILES-SHA256.json', 'REVIEW-SEAL.json', 'VALIDATION.json') or 'draft-' in str(path):
        read(path)
        json_count += 1
save('VALIDATION.json', dict(artifact_only=True, validated_utc=now,
     stable_capture_records=snapshot_count, all_snapshot_hashes_match=True,
     source_evidence_ranges_checked=len(evidence), named_baseline_exact_matches=len(baseline_results),
     json_files_parsed_before_receipt=json_count,
     initial_plan_top_count_in_initial_source=4,
     initial_plan_wildcard_count_in_reviewed_current_source=5, proposed_source_top_count=18,
     go_test_build_gofmt_invocations=0, author_python_script_or_test_invocations=0,
     http_and_service_and_native_invocations=0,
     reason_runtime_not_run='Explicit read-only assignment forbids runtime execution',
     validation_is_not_product_qualification=True))

receipt = dict(status='COMPLETE_READ_ONLY_REVIEW_OF_BOUND_WORKING_DRAFT', created_utc=now,
    review_root=str(ROOT), source_root=str(SOURCE),
    sole_author_preserved=True, source_writes_by_reviewer=0,
    recipient_thread='01a1d4a5-9e7a-7651-a8ba-7e789db65f89',
    verdict='STATIC_GATE_AND_MAIN_CAUSALITY_ACCEPTABLE; F1_F2_F3_STATIC_FIXED_V05; NO_RUNTIME_OR_FINAL_PACKAGE_APPROVAL',
    files={name:sha((ROOT/name).read_bytes()) for name in ['REVIEW.md','FINDINGS.json','ENTRY-COVERAGE.json','EVIDENCE-RANGES.json','BASELINE-COMPARISON.json','FINAL-DRIFT-CHECK.json','VALIDATION.json','CURRENT-PROPOSAL-BINDING.json','AUTHOR-EXPORT-EVIDENCE-AUDIT.json']},
    changed_after_reviewed_snapshot=[x['relative_path'] for x in drift if x['drifted_from_reviewed']],
    source_final_or_frozen=False, authority_to_run=False,
    protected_prior_artifacts_modified=False, query_memo_off_preserved=True,
    go_and_author_python_and_http_and_native=0)
save('REVIEW-RECEIPT.json', receipt)
index = {p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in sorted(ROOT.rglob('*'))
         if p.is_file() and p.name not in ('FILES-SHA256.json','REVIEW-SEAL.json')}
# Only the review root-level index/seal are excluded; author manifests remain indexed.
for p in sorted(ROOT.rglob('FILES-SHA256.json')):
    if p.parent != ROOT:
        index[p.relative_to(ROOT).as_posix()] = sha(p.read_bytes())
save('FILES-SHA256.json', dict(sorted(index.items())))
save('REVIEW-SEAL.json', dict(kind='REVIEW_ARTIFACT_SEAL_ONLY_NOT_AUTHOR_SOURCE_FREEZE', created_utc=now,
     receipt_sha256=sha((ROOT/'REVIEW-RECEIPT.json').read_bytes()),
     index_sha256=sha((ROOT/'FILES-SHA256.json').read_bytes()), indexed_files=len(index)))
for name, want in read(ROOT/'FILES-SHA256.json').items():
    assert sha((ROOT/name).read_bytes()) == want
seal = read(ROOT/'REVIEW-SEAL.json')
assert seal['receipt_sha256'] == sha((ROOT/'REVIEW-RECEIPT.json').read_bytes())
assert seal['index_sha256'] == sha((ROOT/'FILES-SHA256.json').read_bytes())
print(json.dumps(dict(indexed_files=len(index), snapshot_records=snapshot_count,
      evidence_ranges=len(evidence), drifted_files=receipt['changed_after_reviewed_snapshot'],
      receipt_sha256=seal['receipt_sha256'], index_sha256=seal['index_sha256'],
      seal_sha256=sha((ROOT/'REVIEW-SEAL.json').read_bytes()), runtime_invocations=0)))
