"""D-only short-capacity reference from already closed immutable small audits."""
import importlib.util
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ict-industry-education-innovation-develop/tests/l3-acceptance'))
import extreme_load as E
root=Path(__file__).resolve().parents[1]
path=root/'a/resolve-finite-case.py'
spec=importlib.util.spec_from_file_location('case_resolution',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
flat=E.read(root/'main/finite-execution-manifest.json')
observations=module.D_observations(root,flat)
rows=[r for r in observations['observations'] if r.get('used_for_reference')]
if observations['highest_observed_short_stable_RPS']!='48' or len(rows)!=9:
    raise ValueError('unexpected D-only frozen scope; do not guess reference')
value=dict(schema='finite_D_short_reference_v1',frozen=True,exact_RPS='48',
    candidate_id='candidate-1',protocol_sha256=E.sha(root/'protocol.json'),
    execution_manifest_sha256=E.sha(root/'main/finite-execution-manifest.json'),
    evidence=[dict(run_id=r['run_id'],exact_RPS=r['exact_RPS'],capacity_pass=r['capacity_pass'],
        audit_sha256=r['audit']['sha256'],plan_sha256=r['plan']['sha256'],runtime_sha256=r['runtime']['sha256']) for r in rows],
    observations=observations,scope='highest observed shortstable, not600s capacity or true maximum',
    first_valid_failure_above_stable='72',nonmonotonic_failure_rates=['18'],
    all_O_benefits_excluded_from_reference_selection=True,
    legacy_D12_reuse_approval=dict(path=str(root/'c/finite-canonical-review.json'),
        sha256=E.sha(root/'c/finite-canonical-review.json')),
    cross_resource_revision='same runner/binary/optimization and sampling behavior; only unused observer-stop threshold changed; old identities retained',
    fixed_low_exclusion='strictly below8/5, never raised to0.1*48',
    reference_rates=dict(low='8/5',mid='24',edge='216/5',over='60'),
    further_escalation='two consecutive D72/96 capacity failures;144+ unverified and not dispatched')
E.save(root/'main/D-short-reference.json',value)
print(dict(exact_RPS=value['exact_RPS'],evidence_count=len(rows),sha256=E.sha(root/'main/D-short-reference.json')))
