"""Offline C30 memory audit. Never imports/activates any benchmark runner."""
import ast
import collections
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
GIB = 1024 ** 3


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stamp(value):
    return dt.datetime.fromisoformat(value)


def owner_key(process):
    assert isinstance(process.get('pid'), int) and process.get('create_time') is not None
    return process['pid'], str(process['create_time'])


def cli_value(argv, key):
    assert argv.count(key) == 1
    return argv[argv.index(key) + 1]


def limits_from_source():
    tree = ast.parse((BASE / 'admission.py').read_text('utf-8'))
    expr = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == 'LIMITS' for t in n.targets))
    allowed = (ast.Dict, ast.Constant, ast.BinOp, ast.Mult, ast.Pow, ast.Name, ast.Load)
    assert all(isinstance(n, allowed) for n in ast.walk(expr))
    return eval(compile(ast.Expression(expr), '<read-only admission constants>', 'eval'), {'__builtins__': {}, 'GIB': GIB})


def arm(index):
    root = BASE / f'h30/a{index:02d}'
    batch = root / 'batches/c030-gateway'
    paths = {'stable': root / 'stable-headroom.json', 'native_start': batch / 'native-start-headroom.json',
             'resources': batch / 'resources.jsonl', 'launch': batch / 'launch.json',
             'window': batch / 'window.json', 'role_closed': root / 'c030/nt/role-closed.json'}
    stable, start, launch, window, closed = [read(paths[k]) for k in ('stable', 'native_start', 'launch', 'window', 'role_closed')]
    samples = [json.loads(line) for line in paths['resources'].read_text('utf-8').splitlines()]
    assert stable['passed'] is True and stable['seconds'] >= 30 and len(stable['samples']) == 7
    assert all(s['available'] >= 16 * GIB for s in stable['samples'])
    assert start['required'] == 12 * GIB
    assert closed['closed'] is True and not closed['surviving_owned_pids'] and closed['error'] is None
    argv = launch['argv']
    assert cli_value(argv, '--concurrency') == '30'
    assert cli_value(argv, '--workers-max') == '8'
    # The historical CLI spells the record-processor flag explicitly.
    rp_flag = next(flag for flag in ('--record-processors', '--num-record-processors') if flag in argv)
    assert cli_value(argv, rp_flag) == '4'
    assert samples and all(isinstance(s['available_memory_bytes'], int) for s in samples)
    last = stable['samples'][-1]
    assert stamp(last['at_utc']) < stamp(start['at_utc'])
    assert all(stamp(s['at_utc']) >= stamp(start['at_utc']) for s in samples)
    minimum = min(samples, key=lambda s: s['available_memory_bytes'])
    role_owners = {owner_key(p): p['name'] for p in closed['processes']}
    processes = {}
    aggregate = []
    for sample in samples:
        unique = {}
        for p in sample['processes']:
            key = owner_key(p)
            assert key not in unique, 'duplicate PID+creation within resource sample'
            unique[key] = p
            info = processes.setdefault(key, {'pid': p['pid'], 'create_time': p['create_time'],
                'roles_reported': set(), 'samples': 0, 'first_at_utc': sample['at_utc'],
                'last_at_utc': sample['at_utc'], 'rss_peak_bytes': 0,
                'first_cpu_seconds': p['cpu_seconds'], 'last_cpu_seconds': p['cpu_seconds'],
                'ownership': 'stack_closed_exact_PID_creation' if key in role_owners else 'collector_reported_controller_or_client',
                'verified_stack_role': role_owners.get(key)})
            info['roles_reported'].add(p['role'])
            info['samples'] += 1
            info['last_at_utc'] = sample['at_utc']
            info['rss_peak_bytes'] = max(info['rss_peak_bytes'], p['rss'])
            info['last_cpu_seconds'] = p['cpu_seconds']
        by_role = collections.Counter()
        for key, p in unique.items():
            role = role_owners.get(key, p['role'])
            by_role[role] += p['rss']
        aggregate.append({'at_utc': sample['at_utc'], 'owned_RSS_sum_bytes': sum(p['rss'] for p in unique.values()),
                          'process_count': len(unique), 'by_role_RSS_bytes': dict(by_role)})
    for info in processes.values():
        info['roles_reported'] = sorted(info['roles_reported'])
        info['sampled_CPU_delta_seconds'] = info['last_cpu_seconds'] - info['first_cpu_seconds']
        assert info['sampled_CPU_delta_seconds'] >= 0
    at_min = next(s for s in aggregate if s['at_utc'] == minimum['at_utc'])
    peak = max(aggregate, key=lambda s: s['owned_RSS_sum_bytes'])
    times = [stamp(s['at_utc']) for s in samples]
    return {'arm': index, 'historical_layout': {'concurrency': 30, 'workers': 8, 'record_processors': 4},
        'stable_last': last, 'stable_seconds': stable['seconds'], 'native_start': start,
        'native_started_at_utc': window['benchmark_started_at_utc'],
        'runtime_sample_count': len(samples),
        'sample_interval_max_seconds': max((b - a).total_seconds() for a, b in zip(times, times[1:])),
        'first_runtime_sample_at_utc': samples[0]['at_utc'],
        'first_resource_sample_after_native_start_seconds': (times[0] - stamp(window['benchmark_started_at_utc'])).total_seconds(),
        'runtime_sampled_minimum': {'at_utc': minimum['at_utc'], 'available_bytes': minimum['available_memory_bytes']},
        'prearm_to_native_start_drop_bytes': last['available'] - start['available'],
        'prearm_to_runtime_sampled_min_drop_bytes': last['available'] - minimum['available_memory_bytes'],
        'native_start_to_runtime_sampled_min_drop_bytes': start['available'] - minimum['available_memory_bytes'],
        'prearm_owned_RSS': 'UNKNOWN_not_sampled_in_stable_headroom',
        'native_start_owned_RSS': 'UNKNOWN_not_sampled_in_native_start_headroom',
        'runtime_sampled_peak_concurrent_owned_RSS': peak,
        'owned_RSS_at_host_available_minimum': at_min,
        'pid_creation_processes': sorted(processes.values(), key=lambda p: (p['pid'], p['create_time'])),
        'host_CPU_sampled_peak_percent': max(s['host_cpu_percent'] for s in samples),
        'volume_free_sampled_min_bytes': min(s['volume_free_bytes'] for s in samples),
        'sources': {str(p.relative_to(BASE)).replace('\\', '/'): sha(p) for p in paths.values()}}


def main():
    plan_path = BASE / 'heterogeneous-c30-20261105/plan.json'
    plan = read(plan_path)
    assert (plan['concurrency'], plan['workers'], plan['record_processors']) == (30, 8, 4)
    limits = limits_from_source()
    arms = [arm(i) for i in range(1, 5)]
    startup = max(arms, key=lambda a: a['prearm_to_native_start_drop_bytes'])
    runtime = max(arms, key=lambda a: a['prearm_to_runtime_sampled_min_drop_bytes'])
    old_sources = {
        'admission.py': [[7, 12], [21, 31]],
        'overhead-c64-20261105/run.py': [[145, 180], [221, 242]],
        'acquire_timeout_diagnostic_runner_v4.py': [[117, 177]],
        'acquire_timeout_diagnostic_v4.py': [[617, 619], [658, 674]],
        'matrix_timed_controller_v5.py': [[8, 20], [74, 82]],
        'bench.py': [[28, 47], [187, 207]],
        'native_stack.py': [[183, 190], [233, 251]],
        'strict_runner.py': [[231, 237]],
    }
    references = {}
    for name, ranges in old_sources.items():
        path = BASE / name
        lines = path.read_text('utf-8').splitlines()
        references[name] = {'sha256': sha(path), 'source_ranges': [
            {'first_line': first, 'last_line': last, 'text': '\n'.join(lines[first - 1:last])}
            for first, last in ranges]}
    reg = {
        'scope': 'native_C30_S1_DG22_disabled_ABBA_low_memory_v1',
        'concurrency': 30, 'workers': 4, 'record_processors': 2, 'issue_seconds': 60,
        'order': ['B24', 'DG22', 'DG22', 'B24'],
        'prearm_stable_memory_bytes': max(int(13.5 * GIB), limits['prestart_memory_floor_bytes']),
        'prearm_stable_seconds': 30, 'prearm_sample_interval_seconds': 5,
        'prearm_stable_min_samples': 7,
        'fresh_admission_memory_bytes': max(int(13.5 * GIB), limits['prestart_memory_floor_bytes']),
        'native_start_memory_bytes': max(12 * GIB, limits['prestart_memory_floor_bytes']),
        'runtime_min_available_memory_bytes': max(int(7.5 * GIB), limits['memory_floor_bytes'] + limits['next_action_memory_reserve_bytes']),
        'live_memory_floor_bytes': limits['memory_floor_bytes'],
        'next_action_memory_reserve_bytes': limits['next_action_memory_reserve_bytes'],
        'disk_floor_bytes': limits['disk_floor_bytes'],
        'arm_early_bytes': limits['arm_early_bytes'], 'arm_hard_bytes': limits['arm_hard_bytes'],
        'aggregate_early_bytes': limits['aggregate_early_bytes'], 'aggregate_hard_bytes': limits['aggregate_hard_bytes'],
        'audit_reserve_bytes': limits['audit_reserve_bytes'], 'finish_reserve_bytes': limits['finish_reserve_bytes'],
        'load_limit_seconds': limits['load_limit_seconds'], 'protected_seconds': 14640,
        'arm_charge_seconds': 250, 'planned_ABBA_reservation_seconds': 1000,
        'new_memory_gate_replaces_only': 'old_campaign_16GiB_stable_and_fresh_checks_in_new_C30_adapter;never_edit_old_runner',
        'stronger_applicable_limits_rule': 'max(memory minima), min(resource ceilings);fail_closed_if_applicability_unknown',
        'source_stage_RSS_required': ['prearm', 'post_services_pre_native', 'native_runtime'],
        'RSS_identity_key': ['pid', 'create_time'],
        'memory_drop_attribution': 'host_sample_change_includes_other_processes_and_system;not_owned_process_consumption',
        'CPU_rule': 'retain_host_CPU_and_owned_PID_creation_CPU_sampling;per_success_CPU_regression<=10%;do_not_invent_new_absolute_stop_threshold',
        'ownership_rule': 'global_dispatch_lock+no_conflicting_build_or_AIPerf;never_stop_MC_or_unowned_processes;close_owned_PID_creation_only',
    }
    result = {'schema': 'dg22_c30_memory_scope_audit_v1', 'status': 'PASS_OFFLINE_ONLY',
        'script_sha256': sha(Path(__file__).resolve()), 'historical_plan_sha256': sha(plan_path),
        'arms': arms, 'historical_maximum': {
            'prearm_to_native_start': {'arm': startup['arm'], 'bytes': startup['prearm_to_native_start_drop_bytes'],
                                      'GiB': startup['prearm_to_native_start_drop_bytes'] / GIB},
            'prearm_to_runtime_sampled_minimum': {'arm': runtime['arm'], 'bytes': runtime['prearm_to_runtime_sampled_min_drop_bytes'],
                                                'GiB': runtime['prearm_to_runtime_sampled_min_drop_bytes'] / GIB}},
        'new_prearm_to_native_budget_bytes': int(1.5 * GIB),
        'historical_maximum_below_1_5GiB': startup['prearm_to_native_start_drop_bytes'] < int(1.5 * GIB),
        'gate_scope_conclusion': 'No broader hard16GiB gate found in owning admission/runtime chain.16GiB is old campaign-specific preflight plus fresh check; current user explicitly replaces it only for new C30.New effective minima13.5/12/7.5GiB;general prestart8/live7+0.5 are preserved and weaker.',
        'registration_recommendation': reg, 'owning_source_evidence': references,
        'limits': ['Historical w8/RP4 samples do not measure new w4/RP2 memory savings or guarantee future headroom.',
                   'Host available-memory changes include unrelated applications, file cache, shared pages and system behavior.',
                   'RSS sums are sampled resident working sets;shared pages may be counted per process;not total physical allocation.',
                   'No process RSS existed at historical prearm/native-start checkpoints;leave those stages UNKNOWN.',
                   'Runtime available minimum is a sampled minimum,not continuous peak-memory proof.',
                   'No numeric host-CPU absolute stop threshold appears in reviewed owning runner;existing checks and acceptance limits retained.'],
        'services_started': 0, 'pressure_started': False, 'old_evidence_or_source_modified': False,
    }
    (HERE / 'memory-audit.json').write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    lines = ['# C30 低内存方案审计', '',
        '离线重算通过；不构成当前资源入场许可。所有输入只读，未改旧源码/证据、未启动服务或发压。', '',
        '|历史臂|prearm最后 available GiB|native前 available GiB|runtime采样最低 GiB|前段降幅 GiB|至runtime最低降幅 GiB|',
        '|---|---:|---:|---:|---:|---:|']
    for a in arms:
        lines.append(f"|{a['arm']}|{a['stable_last']['available']/GIB:.6f}|{a['native_start']['available']/GIB:.6f}|{a['runtime_sampled_minimum']['available_bytes']/GIB:.6f}|{a['prearm_to_native_start_drop_bytes']/GIB:.6f}|{a['prearm_to_runtime_sampled_min_drop_bytes']/GIB:.6f}|")
    lines += ['', f"最大前段降幅 {startup['prearm_to_native_start_drop_bytes']/GIB:.9f} GiB（臂{startup['arm']}）；最大至运行采样最低点降幅 {runtime['prearm_to_runtime_sampled_min_drop_bytes']/GIB:.9f} GiB（臂{runtime['arm']}）。13.5→12 GiB 的1.5 GiB阶段余量大于历史0.935459 GiB；仍必须在新臂实测native前≥12，不能以旧降幅豁免。", '',
        '这些是主机 available 的变化，包含其他进程及系统影响，不能称为服务或客户端实际耗用。历史两个启动检查点没有PID RSS；运行采样首点已在AIPerf启动后约9秒。完整PID+creation的RSS峰、同次采样并发RSS和来源身份在JSON中，未把各进程不同时间的峰相加当并发峰。', '',
        '## 门的适用范围', '',
        '- `overhead-c64-20261105/run.py:145–180` 的12 GiB native前门和16 GiB连续30秒/末次fresh门属于旧实验注册；旧C30曾复用该门。当前用户明确授权新C30将该campaign门替为13.5 GiB，须仅在新adapter同时替换stable循环及fresh复检，旧源码不动。',
        '- `admission.py:7–12,21–31` 是更广的继承硬限：prestart8 GiB、live7 GiB、额外512 MiB、disk32 GiB、单臂early768 MiB/hard1 GiB、全局early24 GiB/hard32 GiB。没有更广的16 GiB硬门证据；取严后新门为13.5/12/7.5 GiB。',
        '- `acquire_timeout_diagnostic_runner_v4.py:144–177` 实际运行停止条件为live7+0.5=7.5 GiB，并保留库存完整性、全局/单臂early线、disk、240秒外超时和无损日志采集错误门。final审计的live7不替代更严运行7.5。',
        '- `bench.py:28–47` 的全局dispatch锁和PID+creation归属、`native_stack.py:183–190` 的身份核对不变；不得干预MC及其他软件。预算86400秒、保护14640秒、每激活臂250秒、失败照计和库存/磁盘预测均保留。',
        '- reviewed runner只记录host CPU与归属进程CPU，未发现数值化绝对host CPU stop门；保持既有行为及CPU/成功请求≤10%退化验收，不伪造一个新阈值。', '',
        '## 新注册建议', '',
        '只注册C30/w4/RP2/60s，B24/DG22/DG22/B24。启动前≥13.5 GiB连续30秒（至少7个5秒间隔样本）并立即fresh复查；服务初始化后、创建AIPerf进程前≥12 GiB；运行≥7.5 GiB，并与后续发现的适用硬门取严。三个阶段均保存host available和owned PID/create_time/role/RSS/CPU；CLI/有效worker/processor身份另验。', '',
        '先验证C30/4/2在新装载、校验、窗口、恢复、报告中贯通；错误C64/8/4应被拒。不能调用旧C64 activate。不能以减少客户端进程数量预先声称内存收益。资源不足只记录哪道门、实测值和差额，不降门、不关闭MC。', '',
        '可直接采用的字段与字节值见 [memory-audit.json](memory-audit.json) 的 `registration_recommendation`；源行片段和SHA均封存在同一文件，脚本可只读重跑。']
    (HERE / 'memory-audit.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'historical_maximum': result['historical_maximum'],
                      'effective_prearm_GiB': reg['prearm_stable_memory_bytes']/GIB,
                      'effective_native_start_GiB': reg['native_start_memory_bytes']/GIB,
                      'effective_runtime_GiB': reg['runtime_min_available_memory_bytes']/GIB}))


if __name__ == '__main__':
    if sys.argv[1:]:
        raise SystemExit('usage: memory-audit.py')
    main()
