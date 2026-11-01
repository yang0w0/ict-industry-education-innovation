"""Compile and activate the bounded D/O schedule; never expands the old matrix.

All mutable evidence is written under an explicitly supplied experiment root.
Only individually approved windows may start the existing controlled runner.
"""
from __future__ import annotations

import argparse
from collections import Counter
import datetime
from fractions import Fraction
import json
from pathlib import Path
import shutil
import time

import extreme_load as E
from full_range_audit import fingerprint, inspect_pair

MIB, GIB = E.MIB, E.GIB
PROTOCOL_ID = 'finite-ten-day-v1'


def reference(path):
    return dict(path=str(path), sha256=E.sha(path))


def compile_schedule(matrix):
    candidate = matrix['candidates'][0]
    runs, cases = [], []
    definitions = (matrix['L1']['capacity_cells'] + matrix['L1']['coverage_cases'] +
                   matrix['L2']['slots'] + matrix['L3']['scenes'])
    for index, case in enumerate(definitions, 1):
        case = dict(case)
        case_id = case.get('case_id', case.get('slot_id', case.get('scene_id')))
        tier = case['tier']
        case['case_id'] = case_id
        cases.append(case)
        for round_number in range(1, 4 if tier == 3 else 2):
            seed = (candidate['L3_seeds'][round_number-1] if tier == 3 else
                    candidate['L1_seed' if tier == 1 else 'L2_seed'])
            order = (['D', 'O'] if round_number % 2 else ['O', 'D']) if tier == 3 else (
                     ['D', 'O'] if index % 2 else ['O', 'D'])
            for position, arm in enumerate(order, 1):
                runs.append(dict(execution_id=f'{case_id}-r{round_number}-{arm.lower()}',
                    case_id=case_id, stage={1:'screen',2:'retest',3:'formal'}[tier],
                    tier=tier, arm=arm, round=round_number, seed=seed,
                    seconds=case['seconds'], order=order, position=position,
                    candidate_id=candidate['candidate_id'],
                    exact_RPS=case.get('exact_RPS'),
                    RPS_resolution_rule=case.get('RPS_resolution_rule',case.get('selection_rule')),
                    status='reuse_only' if case_id == 'l1-cap-01' else 'planned_pending_individual_admission'))
    return dict(schema='finite_flat_execution_manifest_v1', protocol_id=PROTOCOL_ID,
        candidate_id=candidate['candidate_id'], cases=cases, runs=runs,
        scenario_definition='case excludes arm/round/seed; each round binds one seed and one order',
        candidate_2_3='reserved, not instantiated and not authorized',
        dynamic_resolution='exact case resolution and shared input SHA frozen before activation; original selection rule cannot change',
        superseded_old_matrix='not queued; not_executed_after_plan_revision')


def prepare(root, v9_root):
    matrix_path = root/'a/finite-matrix.json'
    matrix = E.read(matrix_path)
    if E.sha(matrix_path) != '97b14b77d3616ea0080b4cd8e3bd3dcddd804f32c199937e02a2e70ab12d58ae':
        raise ValueError('reviewed finite matrix differs')
    flat = compile_schedule(matrix)
    if len(flat['runs']) != 144 or sum(r['seconds'] for r in flat['runs']) != 24480:
        raise ValueError('scenario/arm/round accounting differs')
    E.save(root/'main/finite-execution-manifest.json', flat)
    old_o = E.read(root/'batches/b-o-12/plan.json')
    observer = dict(schema='finite_DO_observer_budget_v1', protocol_id=PROTOCOL_ID,
        arms=['D','O'], caps_by_seconds={'60':18*MIB,'180':34*MIB,'600':92*MIB},
        maximum_policy_bytes=128*MIB, observed_peak_bytes_per_second=96065,
        formula='ceil_MiB(96065*(formal_seconds+60)*1.5+1MiB)',
        historical_default_bytes=16*MIB,
        basis=dict(path=str(root/'main/before-finite-activation-v1/observer-budget.json'),
                   sha256=E.sha(root/'main/observer-budget.json')),
        scope='new individually admitted D/O; old G-only approval does not authorize these windows')
    E.save(root/'main/finite-observer-budget.json', observer)
    E.save(root/'main/finite-policy.json',dict(schema='finite_DO_time_limited_policy_v1',
        protocol_id=PROTOCOL_ID, candidate_id='candidate-1', candidate_fingerprint=fingerprint(old_o),
        execution_manifest_path=str(root/'main/finite-execution-manifest.json'),
        execution_manifest_sha256=E.sha(root/'main/finite-execution-manifest.json'),
        matrix=reference(matrix_path), schedule_budget=reference(root/'a/finite-schedule-budget.json'),
        timebox=reference(root/'main/ten-day-timebox-v1.json'),
        observer_budget=reference(root/'main/finite-observer-budget.json'),
        primary_comparison='D/O', G_role='necessary diagnostics only; no new G execution authorized here',
        prior_reserved_load_seconds=1970, all_candidate_load_budget_seconds=86400,
        fixed_low_boundary='8/5', targets=dict(TTFT_P99_reduction='1/2',NEW_P99_reduction='3/10'),
        sample_minimum=dict(screen=100,retest=100,formal=300),
        formal_sequential_stop='first valid performance failure cancels remaining scene rounds; never remove failed round',
        source_or_safety_failure='immediate dispatch stop, controlled drain, preserve full denominator',
        capacity_stop='two consecutive capacity failures stop that arm escalation; generator/safety failure stops immediately',
        new_strategy='new identity; no favorable evidence splicing across candidates',
        resource_scope='individual cell only; no wholesale candidate storage admission',
        deadline_never_resets=True))
    E.save(root/'main/finite-plan-mapping.json',dict(schema='finite_old_new_plan_mapping_v1',
        protocol_id=PROTOCOL_ID, old_protocol=reference(root/'protocol.json'),
        old_matrix=dict(sha256=matrix['old_evidence_retention']['old3420_matrix_sha256'],
            aliases=3420,status='not_executed_after_plan_revision',queued=False),
        old_G_reference_round3=dict(status='not_dispatched_after_time_revision',planned_business=9668,queued=False),
        previous_G_windows='closed diagnostic records retained; no repeated runs',
        reused_old_12=dict(new_case_id='l1-cap-01',runs=['b-d-12','b-o-12'],
            grade='60s short screen only',approval=reference(root/'c/finite-canonical-review.json'),
            new_load_seconds=0,each_physical_window_counted_once=True),
        active_execution_manifest=reference(root/'main/finite-execution-manifest.json'),
        unselected_old_combinations='unverified, never passed; superseded Cartesian not recreated'))
    E.save(root/'main/finite-plan-summary.json',dict(schema='finite_small_plan_summary_v1',
        selected_cases_by_tier={'L1':48,'L2':12,'L3':4},
        single_arm_runs_by_tier={'L1':96,'L2':24,'L3':24},paired_rounds=72,
        formal_seconds_by_tier={'L1':5760,'L2':4320,'L3':14400},
        main_measurement_seconds_per_candidate=24480,
        user_maximum_64_12_4_seconds=26400, candidate_count_instantiated=1,
        old_12_reuse_arms=2, newly_needed_arm_slots_at_most=142,
        selected_coverage=matrix['coverage_array'],
        unsupported_conditions='not admitted pending source/state/length/segment qualification; retained unverified',
        selection='predeclared pairwise 36 + capacity12, fixed10/reaction2 retests and low/mid/edge/worst formal',
        auxiliary_timing=reference(root/'a/finite-schedule-budget.json'),
        unlimited_load_claim=False))


def freeze_finite(root, v9_root):
    policy_path = root/'main/finite-policy.json'
    policy = E.read(policy_path)
    original = E.read(root/'protocol.json')
    identity = E.inspect_v9(v9_root/'main/pdh901-plan.json')
    if not identity['valid']:
        raise ValueError('original v9 source/assets changed')
    old_manifest = E.read(root/'source-manifest.json')
    frozen_v9 = E.read(v9_root/'c/formal-direct-plans-series-v9/manifest.json')['source_hashes']
    snapshot = []
    for path, expected in frozen_v9.items():
        actual = E.sha(path)
        if actual != expected and Path(path).resolve() != E.REPO/'docs/interfaces/tests.md':
            raise ValueError('production or original runner drift: '+path)
        snapshot.append(dict(path=path,sha256=actual,v9_sha256=expected,
            variance='new M16 interface documentation' if actual!=expected else None))
    additional = [Path(__file__),Path(__file__).with_name('extreme_load.py'),
        Path(__file__).with_name('extreme_load_stack.py'),Path(__file__).with_name('extreme_load_workload.py'),
        Path(__file__).with_name('extreme_load_audit.py'),Path(__file__).with_name('full_range_workload.py'),
        Path(__file__).with_name('full_range_audit.py'),
        v9_root/'main/final-candidate-v9.json',v9_root/'main/final-completion-v9.json',
        policy_path,root/'main/finite-execution-manifest.json',root/'main/finite-observer-budget.json',
        root/'main/finite-plan-mapping.json',root/'main/finite-plan-summary.json',
        root/'main/ten-day-timebox-v1.json',root/'main/user-time-scale-revision.txt',
        root/'a/finite-matrix.json',root/'a/finite-schedule-budget.json']
    seen = {r['path'] for r in snapshot}
    for path in additional:
        if str(path) not in seen:
            snapshot.append(dict(path=str(path),sha256=E.sha(path),scope='finite_activation'))
    snap = E.resource_snapshot(root)
    if (snap['resources']['host_available_physical_bytes'] < 7*GIB+512*MIB or
            snap['volume_free_bytes'] < 32*GIB):
        raise ValueError('current activation resource floor not met')
    archive = root/'main/before-finite-activation-v1'
    archive.mkdir(exist_ok=False)
    for name in ('protocol.json','source-manifest.json','budget-plan.json',
                 'workload-manifest.json','acceptance-matrix.json','frozen-input-bindings.json'):
        (root/name).replace(archive/name)
    for name in ('protocol-review.json','observer-budget-review.json'):
        path = root/'c'/name
        if path.exists():
            shutil.copy2(path,archive/('c-'+name))
    shutil.copy2(root/'main/observer-budget.json',archive/'observer-budget.json')
    # The new observer has no circular self/master hash requirement.
    (root/'main/observer-budget.json').unlink()
    shutil.copy2(root/'main/finite-observer-budget.json',root/'main/observer-budget.json')
    E.save(root/'source-manifest.json',dict(schema='finite_source_manifest_v1',
        head=E.git('rev-parse','HEAD'),branch=E.git('branch','--show-current'),
        git_commit_equals_tested_snapshot=False,sources=snapshot,identity=identity,
        prior_manifest_sha256=E.sha(archive/'source-manifest.json'),
        source_set_definition='v9 frozen408 plus explicitly listed finite M16 and immutable policy inputs; not Go353/union370'))
    protocol = {key:original[key] for key in ('v9_root','v9_plan_sha256','ports','configuration_differences',
        'optimization_pack','unchanged','metrics','stops')}
    protocol.update(schema='finite_DO_time_limited_protocol_v1',protocol_id=PROTOCOL_ID,
        created_unix_ns=time.time_ns(),status='frozen_configuration_not_live_progress',
        ordinary_performance_entry_enabled=False,arms=['D','O'],primary_comparison='D/O',
        roles=dict(D='direct unchanged seeded Mock, no Gateway',O='unchanged v9 optimized Gateway and real semantic dependencies',
            G='archived necessary reference/diagnostics only, not an added primary arm'),
        finite=dict(protocol_id=PROTOCOL_ID,policy_sha256=E.sha(policy_path),
            execution_manifest_sha256=policy['execution_manifest_sha256'],
            observer_budget_sha256=E.sha(root/'main/observer-budget.json')),
        source_manifest_sha256=E.sha(root/'source-manifest.json'),
        timebox=policy['timebox'],fixed_low_boundary='8/5',
        capacity=dict(original['capacity'],steps=[12,18,24,36,48,72,96,144,192,256],
            extension_once_if_256_stable=[],refinements_max_total=2,
            refinements_max_per_arm=None,reference_scope='highest valid shortstable D point, not600s capacity confirmation'),
        diagnostics=dict(enabled=True,interval_seconds=1,endpoints=['Mock /metrics','O /metrics'],
            budget=reference(root/'main/observer-budget.json'),all_observer_cost_included=True),
        workload=dict(original['workload'],finite_case_input_manifest_required=True),
        grades={'screen':60,'retest':180,'formal':600},
        scenario_selection=policy['matrix'],formal_failure_stop=policy['formal_sequential_stop'],
        legacy_protocol=reference(archive/'protocol.json'),
        limits='finite coverage only; missing/N/A/insufficient/failed not passed; Mock not real generating model performance')
    E.save(root/'protocol.json',protocol)
    old_budget = E.read(archive/'budget-plan.json')
    old_budget.update(schema='finite_budget_plan_v1',initial=snap,
        memory_basis=dict(path=str(root/'c/memory-floor-7gib-qualification-review.json'),
            sha256=E.sha(root/'c/memory-floor-7gib-qualification-review.json'),
            scope='observed qualification basis; each new D/O cell independently forecasts and monitors actual growth'),
        aggregate_admission='per cell only; full candidate forecast can exceed24GiB early; no wholesale approval')
    E.save(root/'budget-plan.json',old_budget)
    E.save(root/'workload-manifest.json',dict(schema='finite_input_registry_v1',
        protocol_sha256=E.sha(root/'protocol.json'),matrix=policy['matrix'],
        per_pair_same_input_manifest=True,exact_input_bindings_before_dispatch=True,
        trace_recipes=dict(capacity='original-v9-prefix-retimed',coverage='full_range_workload scaled whole profile'),
        seeds=E.read(root/'a/finite-matrix.json')['candidates'][0]))
    E.save(root/'acceptance-matrix.json',dict(schema='finite_acceptance_registry_v1',
        protocol_sha256=E.sha(root/'protocol.json'),execution_manifest=reference(root/'main/finite-execution-manifest.json'),
        summary=reference(root/'main/finite-plan-summary.json'),
        initial_state='old12 authorized for shortscreen reuse; all other finite slots unexecuted',
        denominators='source/warm/formal retained separately and summed; incomplete baseline cannot pass',
        targets=policy['targets'],unlimited_claim=False))
    E.save(root/'frozen-input-bindings.json',dict(files={name:E.sha(root/name) for name in
        ('protocol.json','source-manifest.json','budget-plan.json','workload-manifest.json','acceptance-matrix.json',
         'main/finite-policy.json','main/finite-execution-manifest.json','main/observer-budget.json',
         'main/ten-day-timebox-v1.json')}))
    E.event(root,'FINITE_FREEZE_COMPLETE',protocol_sha256=E.sha(root/'protocol.json'),
            execution_manifest_sha256=policy['execution_manifest_sha256'],source_count=len(snapshot),
            previous_source_count=len(old_manifest['sources']),all_new_execution_pending_C=True)


def materialize(root, case_id):
    E.check_frozen(root)
    protocol = E.read(root/'protocol.json')
    flat = E.read(root/'main/finite-execution-manifest.json')
    case = next(c for c in flat['cases'] if c['case_id']==case_id)
    if case['tier']!=1 or case.get('exact_RPS') is None or case_id=='l1-cap-01':
        raise ValueError('this command only materializes fixed L1 rates; reuse/resolution must not be guessed')
    rate = Fraction(case['exact_RPS'])
    source = Path(protocol['v9_root'])
    inputs = root/'main/finite-inputs'/case_id
    inputs.parent.mkdir(exist_ok=True)
    if case['kind']=='capacity':
        if rate.denominator!=1:
            raise ValueError('original capacity prefix requires integer rate')
        data = E.build_workload(source/'c/formal-data-v2',inputs,int(rate),case['seconds'],'mixed',
                                 source/'c/build_formal_data.py',warmup_rps=12)
        normalized = dict(data,schema='finite_legacy_prefix_input_v1',input_materialized=True,
            cell_input_status='supported_pending_runtime_qualification',profile='steady',cache_state='warm',
            real_input_length='short',hit_condition='original-mix',peak_rps_rational=str(rate),
            segments=[dict(id='steady',start=0,end=case['seconds'],rate_multiple='1')],
            legacy_manifest=reference(inputs/'manifest.json'),
            planned_denominators=dict(source=data['source'],warmup=data['warmup'],formal=data['formal'],
                formal_NEW=data['formal_NEW'],formal_REPEAT=data['formal_REPEAT'],
                all_business=data['source']+data['warmup']+data['formal']))
        manifest = inputs/'controller-manifest.json'
        E.save(manifest,normalized)
    else:
        from full_range_workload import build_workload
        build_workload(source/'c/formal-data-v2',inputs,rate,case['profile'],case['hit_condition'],
            case['cache_state'],case['input_length'],source/'c/build_formal_data.py',seconds=case['seconds'])
        manifest=inputs/'manifest.json'
    windows = root/'main/finite-windows'
    windows.mkdir(exist_ok=True)
    for run in (r for r in flat['runs'] if r['case_id']==case_id):
        window = dict(run,name='f1-'+run['execution_id'],cell_id=case_id,
            peak_rps=str(rate),scenario={'all-miss':'miss','all-hit':'hot'}.get(case['hit_condition'],'mixed'),
            input_admission='warm-short-steady',workload_manifest=str(manifest),
            workload_manifest_sha256=E.sha(manifest),
            protocol_sha256=E.sha(root/'protocol.json'),finite_policy_sha256=E.sha(root/'main/finite-policy.json'),
            execution_manifest_sha256=E.sha(root/'main/finite-execution-manifest.json'))
        E.save(windows/(window['name']+'.json'),window)
    return manifest


def run_prepared_pair(root, case_id):
    """One pair only, with no implicit retries, substitutions or escalation."""
    E.check_frozen(root)
    flat=E.read(root/'main/finite-execution-manifest.json')
    slots=[r for r in flat['runs'] if r['case_id']==case_id]
    if not slots or any(r['stage']!='screen' or r['round']!=1 for r in slots):
        raise ValueError('only one registered screen pair is enabled')
    for run in slots:
        window=E.read(root/'main/finite-windows'/('f1-'+run['execution_id']+'.json'))
        result=E.run_cell(root,window['name'],window['arm'],float(Fraction(window['peak_rps'])),
            window['seconds'],window['scenario'],window['seed'],window['stage'])
        if not result.get('experiment_valid'):
            raise ValueError('invalid/resource-limited arm; paired continuation held, denominator retained')
    pair=pair_reference(root,case_id)
    E.save(root/'main'/('pair-'+case_id+'.json'),pair)
    verdict=json.loads(json.dumps(inspect_pair(pair),default=str))
    E.save(root/'main'/('verdict-'+case_id+'.json'),verdict)
    E.event(root,'FINITE_PAIR_CLOSED',case_id=case_id,verdict=verdict)
    return verdict


def pair_reference(root,case_id,reused=False):
    policy=E.read(root/'main/finite-policy.json')
    flat=E.read(root/'main/finite-execution-manifest.json')
    slots=[r for r in flat['runs'] if r['case_id']==case_id and r['round']==1]
    pair=dict(case_id=case_id,tier='L1',round=1,rps=slots[0]['exact_RPS'],scenario='mixed',
        seed=slots[0]['seed'],seconds=60,candidate_fingerprint=policy['candidate_fingerprint'],
        reuse_authorized=reused)
    for run in slots:
        name='b-'+run['arm'].lower()+'-12' if reused else 'f1-'+run['execution_id']
        directory=root/'batches'/name
        pair[run['arm']]=dict(audit=reference(directory/'independent-review.json'),
                              plan=reference(directory/'plan.json'))
    if reused:
        pair.update(reused=True,reuse_reason='C canonical review exact assets/config/inputs/clock rules',reuse_scope_matches=True)
    return pair


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--v9-root',type=Path)
    parser.add_argument('action',choices=['prepare','freeze','materialize','run-pair','reuse-12'])
    parser.add_argument('--case-id')
    args=parser.parse_args()
    if not args.root.is_absolute():
        raise ValueError('absolute experiment root required')
    if args.action=='prepare':
        prepare(args.root,args.v9_root)
    elif args.action=='freeze':
        freeze_finite(args.root,args.v9_root)
    elif args.action=='materialize':
        materialize(args.root,args.case_id)
    elif args.action=='run-pair':
        run_prepared_pair(args.root,args.case_id)
    else:
        E.check_frozen(args.root)
        pair=pair_reference(args.root,'l1-cap-01',True)
        E.save(args.root/'main/pair-l1-cap-01.json',pair)
        E.save(args.root/'main/verdict-l1-cap-01.json',json.loads(json.dumps(inspect_pair(pair),default=str)))


if __name__=='__main__':
    main()
