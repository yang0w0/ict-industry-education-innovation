"""Read-only owner audit and independent historical recomputation; no live commands."""
import argparse
import ctypes
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import time

import independent_metrics as metrics
import offline_examples

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
ROUTE = PROJECT / 'routecache-origin-routing-goal-20261113-01'
CACHE = PROJECT / 'l3-lifecycle-goal-20261113-01'
OWNER = PROJECT / 'routecache-opt-20261103-01a19fb2'
R13 = OWNER / 'c32-final-restart-seal-r13'
RUNS = R13 / 'runs'
NONCE = 'b7e4c0a95d31f2687ac40e1b93d5f726'
PROVISION = RUNS / ('live-' + NONCE) / 'provision'
HISTORY = PROJECT / 'routecache-final-engineering-20261106/deliverables/final-engineering/historical'


def read(path):
    return metrics.read(path)


def write(path, data):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)


def ref(path):
    path = Path(path)
    return dict(path=str(path), exists=path.is_file(),
                bytes=path.stat().st_size if path.is_file() else None,
                sha256=metrics.sha(path) if path.is_file() else None)


def memory_point():
    if not hasattr(ctypes, 'windll'):
        return dict(status='UNKNOWN', reason='Windows memory API unavailable')
    class Memory(ctypes.Structure):
        _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
            (key, ctypes.c_ulonglong) for key in ('total_phys', 'avail_phys', 'total_page',
                'avail_page', 'total_virtual', 'avail_virtual', 'avail_extended')]
    value = Memory()
    value.length = ctypes.sizeof(value)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
        return dict(status='UNKNOWN', reason='GlobalMemoryStatusEx failed')
    return dict(available_bytes=value.avail_phys, total_bytes=value.total_phys,
                stable_30s_gate='NOT_MEASURED', scope='one read-only point, not admission')


def ledger_audit():
    path = OWNER / 'load-ledger.jsonl'
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    errors = []
    charge = rows[0]['inherited_charged_seconds']
    prefix = b''
    charges = 0
    for number, line in enumerate(raw.splitlines(keepends=True), 1):
        event = json.loads(line)
        if 'previous_ledger_sha256' in event and event['previous_ledger_sha256'] != hashlib.sha256(prefix).hexdigest():
            errors.append(f'prefix chain mismatch at line {number}')
        if event.get('event') == 'LOAD_CHARGED_BEFORE_ACTIVATION':
            charge += event['charged_seconds']
            charges += 1
            if charge != event['charged_total_seconds']:
                errors.append(f'cumulative charge mismatch at line {number}')
        prefix += line
    identity = read(R13 / 'INPUT-IDENTITY.json')
    bound = identity['ledger']
    matches = len(raw) == bound['bytes'] and hashlib.sha256(raw).hexdigest() == bound['sha256']
    old = read(RUNS / 'PLAN.json')['balances']
    return dict(file=ref(path), events=len(rows), independent_charge_total=charge,
                charge_events=charges, prefix_chain_and_charge_errors=errors,
                matches_owner_frozen_ledger=matches, balances_if_unchanged=old if matches else 'UNKNOWN',
                balances_conserve_86400=matches and sum(old.values()) == 86400,
                last_event=rows[-1].get('event'), last_event_at=rows[-1].get('at_utc'),
                R13_events=sum(x.get('session_nonce') == NONCE for x in rows),
                new_local_load_settlement='UNKNOWN; owning ledger has no new local-arm settlement')


def local_arms(root, folder):
    rows = []
    base = root / folder
    if not base.exists():
        return rows
    # Only the documented local receipt layout; no recursive repository scan.
    for batch in sorted(base.iterdir()):
        if not batch.is_dir():
            continue
        for arm in sorted(batch.iterdir()):
            if not arm.is_dir():
                continue
            for face in ('gateway', 'baseline'):
                p = arm / face / 'receipt.json'
                if p.is_file():
                    d = read(p)
                    rows.append(dict(path=str(p), sha256=metrics.sha(p), state=d.get('state'),
                        started_unix=d.get('started_unix'), finished_unix=d.get('finished_unix'),
                        dispatch_seconds=d.get('dispatch_seconds'), concurrency=d.get('concurrency'),
                        all_arm_processes_closed_normally=d.get('all_arm_processes_closed_normally')))
    return rows


def historical(out):
    summary = read(HISTORY / 'SUMMARY.json')
    arms = []
    evidence = []
    for arm in summary['arms']:
        paths = arm['evidence']
        data, _, _ = metrics.audit_native(paths['raw_trace'], paths['native_aggregate'], paths['native_raw'])
        native = read(paths['native_aggregate'])
        phase = native['input_config']['phases']
        metrics.require(len(phase) == 1 and phase[0]['concurrency'] == 32 and
                        phase[0]['duration'] == 600, 'historical C32/600 native config drift')
        launch = read(paths['launch'])
        urls = native['input_config']['endpoint']['urls']
        data.update(role=arm['role'], issue_seconds=phase[0]['duration'], native_urls=urls,
                    input_sha256=launch['inputs_sha256'],
                    summary_count_match=data['issued'] == arm['issued'] == arm['success'],
                    summary_P99_match=metrics.close(data['ttft_ms']['p99'], arm['native_TTFT_ms']['p99']),
                    summary_TPOT_match=metrics.close(data['all_request_mean_tpot_ms_per_output_unit']['mean'],
                                                   arm['all_request_TPOT_ms_per_Mock_unit']['mean']))
        metrics.require(data['summary_count_match'] and data['summary_P99_match'] and data['summary_TPOT_match'],
                        'historical summary disagrees with independent raw arithmetic')
        arms.append(data)
        evidence.extend(ref(paths[key]) for key in ('raw_trace', 'native_aggregate', 'native_raw', 'launch', 'window'))
    pair = metrics.pair_result(arms[0], arms[1])
    result = dict(status='PASS_HISTORICAL_ARITHMETIC_ONLY', arms=arms, pair=pair,
                  TTFT_P50_regression_pct=100*(arms[1]['ttft_ms']['p50']/arms[0]['ttft_ms']['p50']-1),
                  TPOT_P50_regression_pct=100*(arms[1]['all_request_mean_tpot_ms_per_output_unit']['p50']/
                                             arms[0]['all_request_mean_tpot_ms_per_output_unit']['p50']-1),
                  evidence=evidence, series_complete=False,
                  missing_series_arms=['pair2-G', 'pair2-D', 'pair3-D', 'pair3-G'],
                  current_candidate_formal_performance='NOT_RUN', real_PPU_Qwen='NOT_RUN',
                  unit='TTFT ms; TPOT ms per Mock output work unit, equal weight per request, zeros included',
                  limitation='One historical D/G pair, old frozen binary; does not establish current DG/GD/DG or real model acceptance')
    write(out / 'HISTORICAL-RECOMPUTE.json', result)
    return dict(status=result['status'], pair=pair, arms=[dict(role=a['role'], issued=a['issued'],
                 zero_hit=a['zero_hit'], zero_other=a['zero_other']) for a in arms])


def prepare(out, with_history):
    metrics.require(out.resolve().is_relative_to(ROOT), 'all outputs must stay inside acceptance')
    out.mkdir(exist_ok=False)
    critical = [OWNER/'load-ledger.jsonl', RUNS/('invocation-'+NONCE+'.json'),
                RUNS/'actual-user-decision-record.json', RUNS/'APPROVAL-RECEIPT.json',
                RUNS/'PLAN.json', R13/'executor/restart_entry.py']
    before = {str(p): ref(p) for p in critical}
    reference_files = [ROUTE/'analysis/formal-admission.json', ROUTE/'tools/formal_bridge.py',
        ROUTE/'formal-preparation-original-v5/PLAN-NO-GO.json', ROUTE/'TASK-STATE.json',
        ROUTE/'INTEGRATION-v7.json', CACHE/'handoff-cache.md',
        CACHE/'handoff/v7-functional-gate-repro-02/EXPORT.json',
        CACHE/'handoff/v7-functional-gate-repro-02/source.zip',
        ROUTE/'build-integrated-v7-v1/RECEIPT.json', ROUTE/'build-integrated-v7-v1/gateway.exe',
        ROUTE/'build-v5/gateway.exe', R13/'INPUT-IDENTITY.json', R13/'plans/budget.json',
        R13/'executor/financial_provider.py', R13/'executor/provision_supervisor.py',
        R13/'executor/resource_policy.py', R13/'volume/scope.py',
        RUNS/'entry-index.json', RUNS/'NINE-PHASE-TEMPLATE.json',
        PROVISION/'fresh-preflight.json', PROVISION/'fresh-stock.json',
        PROVISION/'provision-supervisor-result.json', HISTORY/'SUMMARY.json',
        ROUTE/'source/docs/interfaces/backend.md',
        ROUTE/'source/tools/final_acceptance/native_reproduce.py']
    inputs = {str(p): ref(p) for p in reference_files + critical}
    copies = out/'source-reference'
    copies.mkdir()
    for label, p in [('formal_bridge.py', ROUTE/'tools/formal_bridge.py'),
                     ('owner_restart_entry.py', R13/'executor/restart_entry.py'),
                     ('owner_financial_provider.py', R13/'executor/financial_provider.py'),
                     ('cache_EXPORT.json', CACHE/'handoff/v7-functional-gate-repro-02/EXPORT.json')]:
        shutil.copyfile(p, copies/label)
    # Frozen source archive is preserved locally; no active source tree is copied or executed.
    shutil.copyfile(CACHE/'handoff/v7-functional-gate-repro-02/source.zip', copies/'cache-source.zip')
    export = read(CACHE/'handoff/v7-functional-gate-repro-02/EXPORT.json')
    metrics.require(metrics.sha(copies/'cache-source.zip') == export['candidate_source_zip_sha256'],
                    'cache source archive differs from sealed EXPORT')
    ledger = ledger_audit()
    plan, oldprep = read(RUNS/'PLAN.json'), read(ROUTE/'formal-preparation-original-v5/PLAN-NO-GO.json')
    preflight, terminal = read(PROVISION/'fresh-preflight.json'), read(PROVISION/'provision-supervisor-result.json')
    integration = read(ROUTE/'INTEGRATION-v7.json')
    route_rows = local_arms(ROUTE, 'runs')
    cache_rows = local_arms(CACHE, 'service')
    local = dict(scope='receipt inventory only; not global charge or full project load inventory',
                 route_arms=route_rows, cache_arms=cache_rows,
                 completed_route_dispatch_seconds=sum(x['dispatch_seconds'] or 0 for x in route_rows if x['finished_unix']),
                 completed_cache_dispatch_seconds=sum(x['dispatch_seconds'] or 0 for x in cache_rows if x['finished_unix']),
                 accounting='Owner must include startups, primes, failed/unfinished arms, cleanup and all other roots; no automatic refund')
    write(out/'LOCAL-LOAD-RECONCILIATION.json', local)
    windows = {}
    for owner, root in [('routing', ROUTE), ('cache', CACHE)]:
        p = root/'performance-window.json'
        data = read(p)
        windows[owner] = dict(file=ref(p), state=data.get('state'), phase=data.get('phase'),
                             released_unix=data.get('released_unix'), started_unix=data.get('started_unix'),
                             note='State snapshot only; explicit owner handover is still required for live work')
    fullscope = read(RUNS/'bindings/c32-p1-d.json')['fullscope']
    missing_roots = [str(p) for p in (CACHE, ROUTE, ROOT.parent) if str(p) not in fullscope['roots']]
    blockers = [
        dict(id='A1', owner='原路由集成负责人', missing='联合版本最终源码/二进制/完整有效配置/原48k输入/控制器重新封存绑定；旧prepare仅build-v5，当前integration-v7尚无本线原生联合验收',
             entry=str(ROUTE/'tools/formal_bridge.py')+' prepare (原入口仅作参考；本目录提供只读prepare)'),
        dict(id='A2', owner='原路由集成负责人＋原账本控制器负责人', missing='全局新负载核账；包括两主线及并行线启动、预热、失败、清理；当前66072仅封存账本值',
             entry=str(R13/'executor/financial_provider.py')+'（仅拥有者受控入口，禁止本线调用写入）'),
        dict(id='A3', owner='原资源控制器负责人', missing='保留原资源根和历史VHD，纳入新根及冻结增长；重新证明完整库存、配额、连续写DB约束与允许的卷/token/停止专项',
             entry=str(R13/'executor/provision_supervisor.py')+' preflight / '+str(R13/'volume/storage_inventory_v5.py')),
        dict(id='A4', owner='原两线窗口负责人', missing='独占机器明确移交；新组单一60s时限内完整库存＋30s稳定RAM，至少31点、间隔≤2s、末点年龄≤2s；13.5GiB可用门',
             entry=str(ROOT/'WINDOW-REQUEST.md')),
        dict(id='A5', owner='原路由集成负责人准备具体计划；用户决定授权变更', missing='新组新nonce/新根/新批准绑定；R13永久标记已存在、授权一次性消耗且失败即停；30GiB只属R13不能继承',
             entry=str(R13/'executor/restart_entry.py')+'（旧组只读参考；load_index会拒绝已消费标记）'),
        dict(id='A6', owner='原路由集成负责人统一执行', missing='新组全部准入通过后才可运行三对D直连/G完整开启，每臂600s；每对同时40/30，冲刺50/40；完整正确性/零队列/退出/资源收据',
             entry=str(ROOT/'independent_metrics.py')+' <新封存manifest.json> --out <本目录新结果.json>'),
    ]
    quota = preflight['effective_this_group_early_bytes']
    stock = preflight['actual_stock_gate_bytes']
    growth = preflight['future_growth_bytes']
    result = dict(schema='independent-formal-preparation-v1', status='NO_GO_FOR_FORMAL_EXECUTION',
        at_utc=datetime.now(timezone.utc).isoformat(), read_only=True, ledger=ledger,
        authorization=dict(R13_marker=ref(critical[1]), marker_exists=critical[1].exists(),
            once_only_consumed=critical[1].exists(), R13_terminal=terminal['status'],
            failure_stage=terminal['failure_stage'], business_started=terminal['following_business_phases_started'],
            ledger_unchanged_in_failed_preflight=preflight['ledger_sha256_before']==preflight['ledger_sha256_after'],
            R13_230_transfer_applied=False if ledger['matches_owner_frozen_ledger'] else 'UNKNOWN',
            current_combined_version_authorization='NOT_PRESENT_IN_REVIEWED_CHAIN',
            no_inferred_authorization_from_this_preparation=True),
        version=dict(cache_export=export, integrated_source_map_sha256=metrics.sha(ROUTE/'INTEGRATION-v7.json'),
            integrated_build=ref(ROUTE/'build-integrated-v7-v1/gateway.exe'),
            integration_stage=integration['stage'], integration_validation=integration['own_validation'],
            prior_prepare_binary=oldprep['bindings']['binary_sha256'],
            prior_prepare_is_current_integrated_build=oldprep['bindings']['binary_sha256']==metrics.sha(ROUTE/'build-integrated-v7-v1/gateway.exe')),
        historical_resource_failure=dict(stock_bytes=stock, frozen_growth_bytes=growth,
            required_bytes=stock+growth, R13_group_quota_bytes=quota,
            over_quota_bytes=stock+growth-quota,
            strict_gate='stock + frozen growth < quota (equality fails)',
            required_reduction_bytes_at_same_R13_quota=max(0,stock+growth-quota+1),
            current_inventory='UNKNOWN; no new full inventory, no inferred admission from old scan'),
        current_resource_point=dict(memory=memory_point(), disk_free_bytes=shutil.disk_usage(PROJECT).free,
            historical_free_disk_min_bytes=preflight['disk_free_min_bytes'],
            complete_inventory='NOT_RUN', supported_continuous_bound='UNKNOWN',
            roots_missing_from_old_fullscope=missing_roots),
        budget=dict(old_plan_total_seconds=plan['full_plan_seconds'], C32_seconds=6*1315,
            provision_seconds=230, real_diagnostic_seconds=650, C64_seconds=1030,
            non_C64_needed_seconds=8770, old_unreserved_seconds=8540,
            old_plan_minimum_transfer_before_new_load_seconds=230,
            current_shortfall_seconds='UNKNOWN until owning global reconciliation/new finite plan; never 230 by assumption',
            protected_and_C64_cannot_be_reassigned_without_bound_authorization=True),
        local_load_summary={k:v for k,v in local.items() if k not in ('route_arms','cache_arms')},
        windows=windows, blockers=blockers,
        real_PPU_Qwen=dict(status='NOT_RUN', authorized_endpoint='NOT_SUPPLIED_IN_REVIEWED_CHAIN',
            inherited_scope='Previously excluded real hardware remains outside formal fixed-Mock scope',
            required=['Explicit authorized backend and bounded budget/window; no new paid service inferred',
                'Exact PPU hardware/driver/runtime and Qwen model weights/version/quantization/context binding',
                'Configured OpenAI-compatible chat SSE, streaming complete/DONE/error/cancel semantics and authoritative usage/tokenizer',
                'Two directly reachable comparable upstreams for D and the same upstream set behind full G, same data/generation settings',
                'Embedding/reranker/vector-store/model mapping, tenant/cache revisions and routing load metrics/provenance available',
                'New resource/health/stop/correctness receipt chain; Mock work units never labelled real Qwen tokens']),
        formal_definition=dict(order=['D','G','G','D','D','G'], concurrency=32, dispatch_seconds_per_arm=600,
            minimum_each_pair=dict(native_TTFT_P99_reduction=.4, all_request_mean_TPOT_reduction=.3),
            stretch_each_pair=dict(native_TTFT_P99_reduction=.5, all_request_mean_TPOT_reduction=.4),
            percentiles='linear interpolation at (n-1)*p, p50/p95/p99 and mean',
            TPOT='arithmetic mean of every request native inter_token_latency; ms; replay zeros retained',
            pool_cannot_replace_any_pair=True, local_gateway_B_is_direct_D=False),
        formal_performance='NOT_RUN_ON_CURRENT_VERSION')
    result['offline_examples'] = offline_examples.build(out/'offline-examples')
    if with_history:
        result['historical_recompute'] = historical(out)
    after = {str(p): ref(p) for p in critical}
    write(out/'READ-ONLY-PROOF.json', dict(before=before, after=after,
        owning_critical_bytes_unchanged=before==after,
        services_started=0, formal_load_started=0, volume_API_calls=0, ledger_writes=0, marker_writes=0))
    metrics.require(before == after, 'owning inputs changed concurrently: re-audit required')
    write(out/'INPUTS-SHA256.json', inputs)
    write(out/'CURRENT-ADMISSION.json', result)
    print(json.dumps(dict(status=result['status'], output=str(out),
                         charged=ledger['independent_charge_total'], blockers=len(blockers)), ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/('prepare-'+str(time.time_ns())))
    parser.add_argument('--with-history', action='store_true', help='Read frozen native data; no traffic')
    args = parser.parse_args()
    prepare(args.out.resolve(), args.with_history)


if __name__ == '__main__':
    main()
