"""Offline audit of upstream TTFT feedback coverage and observed origin work.

Consumes finalized bench outputs only. Does not recompute native AIPerf metrics,
contact services, or modify the frozen benchmark harness.
"""
import argparse
import collections
import hashlib
import html
import json
import math
import re
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API_CONTRACT = ROOT.parent / 'routecache-stage-delivery-20261106/ch15-main/docs/interfaces/api.md'
FIELDS = ('upstream_attempt_dispatch_elapsed_ns', 'upstream_first_visible_ttft_ns',
          'upstream_first_visible_ttft_ms', 'upstream_ttft_unobserved_reason',
          'first_visible_ttft_ns', 'first_visible_ttft_ms')

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

def stats(values):
    values = sorted(float(v) for v in values if finite(v))
    if not values:
        return dict(n=0, mean=None, p55=None, p95=None, p99=None, min=None, max=None)
    return dict(n=len(values), mean=statistics.fmean(values), min=values[0], max=values[-1],
                **{f'p{p}': values[math.ceil(len(values) * p / 100) - 1] for p in [55, 95, 99]})

def observed_ms(record, prefix):
    """Convert only an actually present, finite nonnegative clock observation."""
    ms, ns = record.get(prefix + '_ms'), record.get(prefix + '_ns')
    if finite(ms) and ms >= 0:
        return float(ms), 'ms_field'
    if finite(ns) and ns >= 0:
        return ns / 1e6, 'ns_field_unit_conversion'
    return None, 'UNKNOWN'

def sample(row, record, logging_enabled, candidate):
    observed, source = observed_ms(record, 'upstream_first_visible_ttft')
    client, client_source = observed_ms(record, 'first_visible_ttft')
    reason = record.get('upstream_ttft_unobserved_reason')
    reason = reason if isinstance(reason, str) and reason else None
    dispatch = record.get('upstream_attempt_dispatch_elapsed_ns')
    dispatch = dispatch if finite(dispatch) and dispatch >= 0 else None
    cached = bool(row.get('cached'))
    success = bool(row.get('success'))
    cancelled = bool(row.get('cancelled'))
    eligible = observed is not None and reason is None and dispatch is not None and success and bool(row.get('origin')) and not cached and not cancelled
    if reason:
        classification = 'unobserved:' + reason
    elif cached:
        classification = 'cache_replay'
    elif not success or cancelled:
        classification = 'failed_or_cancelled'
    elif eligible:
        classification = 'observable_eligible_upstream'
    elif not logging_enabled:
        classification = 'UNKNOWN:access_logging_disabled'
    elif not record:
        classification = 'UNKNOWN:no_matching_access_record'
    elif not candidate:
        classification = 'legacy:no_upstream_feedback_field'
    else:
        classification = 'UNKNOWN:missing_or_invalid_upstream_field'
    client_ns = record.get('first_visible_ttft_ns')
    upstream_ns = record.get('upstream_first_visible_ttft_ns')
    # Identity is checked only when both clocks were actually logged. No native
    # client timing or aggregate percentile is substituted for an absent clock.
    identity_error = (client_ns - dispatch - upstream_ns
                      if eligible and finite(client_ns) and finite(upstream_ns) else None)
    return dict(request_id=row.get('request_id'), session_id=row.get('session_id'), cohort=row.get('cohort'),
                cached=cached, origin=bool(row.get('origin')), success=success, cancelled=cancelled,
                matching_access_record=bool(record), classification=classification,
                upstream_field_observed=observed is not None, upstream_sample_eligible_by_contract=eligible,
                upstream_first_visible_ttft_ms=observed, upstream_value_source=source,
                upstream_ttft_unobserved_reason=reason,
                upstream_attempt_dispatch_elapsed_ms=dispatch / 1e6 if dispatch is not None else None,
                client_first_visible_ttft_ms=client, client_value_source=client_source,
                same_request_client_minus_upstream_ms=client - observed if eligible and client is not None else None,
                clock_identity_error_ns=identity_error,
                inconsistent_observed_and_unobserved=reason is not None and observed is not None)

def records(path):
    """Read structured log records, tolerating native log prefixes."""
    if not path.exists():
        return
    with path.open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            start = line.find('{')
            if start < 0:
                continue
            try:
                record = json.loads(line[start:])
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            if isinstance(record.get('fields'), dict):
                record = {**record, **record['fields']}
            yield record

def access_index(path, business_ids):
    indexed = {}
    counts = collections.Counter()
    for record in records(path):
        rid = record.get('request_id')
        if rid not in business_ids:
            continue
        # Prefer the terminal HTTP access record. A fallback record must expose
        # one of the public clock fields; generic scheduling messages do not
        # turn missing access instrumentation into an observed measurement.
        terminal = ('method' in record or 'path' in record) and any(k in record for k in ['status', 'status_code', 'http_status', 'duration_ms'])
        observable = any(k in record for k in FIELDS)
        if not terminal and not observable:
            continue
        rank = 2 if terminal else 1
        counts['matching_records'] += 1
        if rid not in indexed or rank >= indexed[rid][0]:
            indexed[rid] = (rank, record)
    return {rid: value[1] for rid, value in indexed.items()}, dict(counts)

def mock_index(folder, business_ids):
    indexed = collections.defaultdict(list)
    for path in sorted(folder.glob('mock-*.log')):
        for record in records(path):
            rid = record.get('request_id')
            if record.get('event') == 'mock_request_stages' and rid in business_ids:
                indexed[rid].append(record)
    return indexed

def registration_messages(text):
    """Classify only source-proven re-registration request triggers.

    The installed controller requests re-registration after an unknown heartbeat
    or status update. Its normal Registered INFO and registration-ack success
    messages are shared with startup; they never prove re-registration.
    """
    lines = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text).splitlines()
    starts = [i for i, line in enumerate(lines) if 'AIPerf System is PROFILING' in line]
    first_start = starts[0] if starts else None
    ends = [i for i, line in enumerate(lines) if first_start is not None and i > first_start and
            ('Received credits complete from ' in line or 'All results received, initiating shutdown' in line)]
    first_end = ends[0] if ends else None
    phase_known = len(starts) == 1 and first_end is not None
    requests = []
    ambiguous = collections.Counter()
    for i, line in enumerate(lines):
        if first_start is None:
            phase = 'UNKNOWN:no_profile_start_marker'
        elif i < first_start:
            phase = 'startup_before_profile_marker'
        elif first_end is not None and i >= first_end:
            phase = 'after_dispatch_or_processing'
        elif phase_known:
            phase = 'controller_profiling_until_credit_complete'
        else:
            phase = 'UNKNOWN:after_profile_start_without_closed_phase'
        trigger = None
        if 'Received heartbeat from unknown service:' in line:
            trigger = 'unknown_heartbeat_requests_reregistration'
        elif 'Received status update from un-registered service:' in line:
            trigger = 'unknown_status_requests_reregistration'
        if trigger:
            requests.append(dict(line=i + 1, phase=phase, trigger=trigger, excerpt=line[:450]))
        if 'Registered:' in line or re.search(r'\bRegistered (?:Record|Records|Worker|Dataset|Timing)', line) or ('Registration for ' in line and ' succeeded after ' in line):
            ambiguous[phase] += 1
    active = [event for event in requests if event['phase'] == 'controller_profiling_until_credit_complete']
    return dict(profile_start_markers=len(starts), closed_controller_profile_phase=phase_known,
                profile_start_line=first_start + 1 if first_start is not None else None,
                profile_phase_end_line=first_end + 1 if first_end is not None else None,
                explicit_request_triggers_during_profile=len(active), request_trigger_evidence=requests,
                normal_or_ambiguous_registration_messages_ignored=dict(ambiguous),
                runtime_request_status='REQUEST_TRIGGER_OBSERVED_DURING_PROFILE' if active else 'NOT_OBSERVED_IN_AVAILABLE_LOG',
                actual_runtime_reregistration_handshake='UNKNOWN',
                limitation='controller trigger proves its request path, not service receipt/completion; the installed service has no distinct completion log for startup versus re-registration; ordinary duplicate Registered INFO is ignored',
                source_contract=['controller/system_controller_dispatch.py:179-194,203-214,223-233',
                                 'common/base_component_service.py:205-265,271-306',
                                 'controller/system_controller.py:526-548,819-833'])

def registration_audit(folder, receipt):
    path = folder / 'aiperf.log'
    result = registration_messages(path.read_text('utf-8', errors='replace')) if path.exists() else dict(
        runtime_request_status='UNKNOWN:no_aiperf_log', actual_runtime_reregistration_handshake='UNKNOWN')
    result.update(log_path='runs/' + folder.name + '/aiperf.log', log_sha256=sha(path) if path.exists() else None,
                  environment_override=receipt.get('bootstrap_environment_override'),
                  previous_registration_environment_value=receipt.get('prior_registration_environment_value'),
                  recovery_protocol_sha256=receipt.get('recovery_protocol_sha256'),
                  note='120-second setting covers registration timeouts, including re-registration if triggered; no absence-of-effect claim follows from INFO logs alone')
    return result

def recovery_context():
    path = ROOT / 'recovery-protocol.json'
    if not path.exists():
        return dict(status='UNKNOWN:no_recovery_protocol')
    protocol = read(path)
    failure = protocol['failed_startup']
    return dict(protocol_path=str(path), protocol_sha256=sha(path),
                variable=protocol['client_evidence']['variable'],
                installed_default_seconds=protocol['client_evidence']['default_seconds'],
                recovery_override_seconds=protocol['client_evidence']['override_seconds'],
                affected_groups=protocol['ordered_groups'],
                source_evidence=protocol['client_evidence']['pointers'],
                failed_attempt=dict(directory=failure['original_failed_directory'],
                                    classification=failure['classification'],
                                    observed_formal_business_requests=failure['observed_formal_business_requests'],
                                    evidence=failure['formal_dispatch_evidence']),
                comparison_limit='first 14 windows and four recovery windows have different registration budgets; configured profile load is unchanged; runtime re-registration effects remain UNKNOWN when not separately observable')

def summarize(samples, mock):
    eligible = [s for s in samples if s['upstream_sample_eligible_by_contract']]
    origin = [s for s in samples if s['origin']]
    observed_terminals = [(s, event) for s in samples for event in mock.get(s['request_id'], [])]
    cached_terminals = [(s, event) for s, event in observed_terminals if s['cached']]
    def costs(events):
        return {key: stats(e.get(key) for _, e in events) for key in
                ['queue_wall_ms', 'prefill_wall_ms', 'first_content_elapsed_ms', 'decode_wall_ms', 'generation_done_elapsed_ms']}
    return dict(requests=len(samples), access_matched=sum(s['matching_access_record'] for s in samples),
                audited_origin_requests=len(origin), observable_eligible_samples=len(eligible),
                observable_coverage_of_audited_origin=(len(eligible) / len(origin) if origin else None),
                upstream_fields_present=sum(s['upstream_field_observed'] for s in samples),
                classifications=dict(collections.Counter(s['classification'] for s in samples)),
                explicit_unobserved_reasons=dict(collections.Counter(s['upstream_ttft_unobserved_reason'] for s in samples if s['upstream_ttft_unobserved_reason'])),
                upstream_first_visible_ttft_ms=stats(s['upstream_first_visible_ttft_ms'] for s in eligible),
                client_first_visible_ttft_ms=stats(s['client_first_visible_ttft_ms'] for s in samples),
                eligible_same_request_client_minus_upstream_ms=stats(s['same_request_client_minus_upstream_ms'] for s in eligible),
                eligible_dispatch_elapsed_ms=stats(s['upstream_attempt_dispatch_elapsed_ms'] for s in eligible),
                clock_identity_error_ns=stats(s['clock_identity_error_ns'] for s in eligible),
                simultaneous_observed_and_unobserved=sum(s['inconsistent_observed_and_unobserved'] for s in samples),
                observed_adapter_dispatch_requests=sum(s['upstream_attempt_dispatch_elapsed_ms'] is not None for s in samples),
                cached_requests_with_adapter_dispatch_anchor=sum(s['cached'] and s['upstream_attempt_dispatch_elapsed_ms'] is not None for s in samples),
                adapter_dispatch_requests_without_mock_terminal=sum(s['upstream_attempt_dispatch_elapsed_ms'] is not None and not mock.get(s['request_id']) for s in samples),
                matched_mock_terminal_requests=sum(bool(mock.get(s['request_id'])) for s in samples),
                matched_mock_terminal_records=len(observed_terminals),
                matched_mock_terminal_statuses=dict(collections.Counter(e.get('status', 'UNKNOWN') for _, e in observed_terminals)),
                matched_mock_backend_ids=dict(collections.Counter(e.get('backend_id', 'UNKNOWN') for _, e in observed_terminals)),
                matched_mock_terminal_costs_ms=costs(observed_terminals),
                cached_requests_with_mock_terminal_record=len({s['request_id'] for s, _ in cached_terminals}),
                cached_mock_terminal_records=len(cached_terminals),
                cached_mock_terminal_statuses=dict(collections.Counter(e.get('status', 'UNKNOWN') for _, e in cached_terminals)),
                cached_mock_terminal_costs_ms=costs(cached_terminals))

def analyze_arm(bench, arm):
    folder = bench / 'runs' / arm['name']
    rows_path = folder / 'requests-audited.json'
    if not rows_path.exists():
        return None
    if not (folder / 'receipt.json').exists() or read(folder / 'receipt.json').get('state') != 'complete':
        return None
    receipt = read(folder / 'receipt.json')
    rows = read(rows_path)
    config = read(bench / 'configs' / (arm['name'] + '.json'))
    enabled = config.get('logging', {}).get('access_log', False)
    business_ids = {r['request_id'] for r in rows}
    access, selection = access_index(folder / 'gateway.log', business_ids)
    mock = mock_index(folder, business_ids)
    samples = [sample(r, access.get(r['request_id'], {}), enabled, arm.get('candidate', False)) for r in rows]
    by_class = {}
    for name in sorted({s['classification'] for s in samples}):
        by_class[name] = summarize([s for s in samples if s['classification'] == name], mock)
    paths = [rows_path] + sorted(folder.glob('mock-*.log'))
    if (folder / 'gateway.log').exists():
        paths.append(folder / 'gateway.log')
    return dict(name=arm['name'], phase=arm['phase'], concurrency=arm['concurrency'], candidate=arm['candidate'],
                access_log_config_enabled=enabled, record_selection=selection, all=summarize(samples, mock),
                by_cohort={name: summarize([s for s in samples if s['cohort'] == name], mock) for name in ['NEW', 'REPEAT']},
                by_feedback_class=by_class, samples=samples,
                client_registration_audit=registration_audit(folder, receipt),
                evidence_sha256={str(p.relative_to(bench)): sha(p) for p in paths},
                other_origin_cost_counters_reference='summary.json arms[].origin_cost_accounting (not recomputed here)',
                eligibility_note='contract-based eligibility from access/client evidence is not independent proof of the exact M4/M7 internal update count')

def make_html(result):
    def fmt(value):
        if value is None:
            return 'UNKNOWN'
        return f'{value:.3f}' if isinstance(value, float) else str(value)
    def table(headers, rows):
        return '<table><tr>' + ''.join('<th>' + html.escape(x) + '</th>' for x in headers) + '</tr>' + ''.join(
            '<tr>' + ''.join('<td>' + html.escape(fmt(v)) + '</td>' for v in row) + '</tr>' for row in rows) + '</table>'
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>后端TTFT反馈覆盖</title>',
             '<style>body{font:15px system-ui;margin:28px;color:#17212b}p{line-height:1.6;max-width:1150px}table{border-collapse:collapse;margin:16px 0}td,th{border:1px solid #c9d2dc;padding:7px;text-align:right}th{background:#eaf0f6}td:first-child,th:first-child{text-align:left}</style>',
             '<h1>后端首字反馈覆盖与重叠回源工作</h1>',
             '<p>仅审计新增后端反馈时钟、候选缺测原因、与客户端可见时钟的同请求关系及关联 Mock 终端记录。原生 AIPerf 的性能数值不在这里重复计算；主报告见 bench/report.html。</p>',
             '<p>未观测绝不补 0。隔离模块组关闭 access log，旧版缺少新字段；它们不能用来证明后端样本为零或耗时为零。semantic_lookup_after_headers 表示读取正文前仍等待 L3，后端首字时间未知。资格覆盖率来自外部日志契约，不独立证明内部 M4/M7 的实际更新次数。</p>',
             table(['组', '日志开关', '关联access N', '审计回源N', '合格可观测N', '覆盖率', '后端首可见均值ms', 'P95 ms', 'P99 ms', '客户端首可见均值ms', '明确缺测原因'], [
                 [a['name'], a['access_log_config_enabled'], a['all']['access_matched'], a['all']['audited_origin_requests'],
                  a['all']['observable_eligible_samples'], a['all']['observable_coverage_of_audited_origin'],
                  a['all']['upstream_first_visible_ttft_ms']['mean'], a['all']['upstream_first_visible_ttft_ms']['p95'],
                  a['all']['upstream_first_visible_ttft_ms']['p99'], a['all']['client_first_visible_ttft_ms']['mean'],
                  json.dumps(a['all']['explicit_unobserved_reasons'], ensure_ascii=False)] for a in result['arms']]),
             '<h2>同请求时钟审计</h2>',
             '<p>下面的差值来自同一请求实际记录的时刻，不是两个总体 P99 相减。客户端首可见 − 后端首可见包含回源派发前的全部时间，不能全部解释为 L3。缺少任一时钟则不形成该项样本。</p>',
             table(['组', '派发前耗时平均ms', '客户端减后端平均ms', '时钟等式误差最大ns', '同时有观测与缺测原因N'], [
                 [a['name'], a['all']['eligible_dispatch_elapsed_ms']['mean'], a['all']['eligible_same_request_client_minus_upstream_ms']['mean'],
                  a['all']['clock_identity_error_ns']['max'], a['all']['simultaneous_observed_and_unobserved']] for a in result['arms']]),
             '<h2>实际关联到的 Mock 工作</h2>',
             '<p>派发锚点按契约证明请求进入过 adapter callback；这里只数具有该锚点的请求，不把覆盖后的单一锚点冒充重试总次数。Mock 终端记录证明该请求产生过被 Mock 接收的回源工作。没有记录不能证明适配器未调用；取消终端中缺失的阶段耗时保留 UNKNOWN，也不能据此证明真实远端算力已经释放。</p>',
             table(['组', '有实际派发锚点请求N', 'HIT且有派发锚点N', '有Mock终端记录的业务请求N', '终端状态', 'HIT且有回源终端记录N', 'HIT回源终端状态', 'HIT回源decode平均ms'], [
                 [a['name'], a['all']['observed_adapter_dispatch_requests'], a['all']['cached_requests_with_adapter_dispatch_anchor'],
                  a['all']['matched_mock_terminal_requests'], json.dumps(a['all']['matched_mock_terminal_statuses']),
                  a['all']['cached_requests_with_mock_terminal_record'], json.dumps(a['all']['cached_mock_terminal_statuses']),
                  a['all']['cached_mock_terminal_costs_ms']['decode_wall_ms']['mean']] for a in result['arms']]),
             '<h2>启动失败与注册预算差异</h2>']
    context = result['recovery_context']
    if 'failed_attempt' in context:
        parts.append('<p>原反馈组有一次 AIPerf 服务注册阶段启动失败：安装源码注册默认预算 ' + html.escape(fmt(context['installed_default_seconds'])) +
                     ' 秒，恢复的 4 组统一改为 ' + html.escape(fmt(context['recovery_override_seconds'])) +
                     ' 秒。失败 attempt 的正式业务请求观测数为 ' + html.escape(fmt(context['failed_attempt']['observed_formal_business_requests'])) +
                     '，仅有 4 个明确 warmup 请求，原失败目录完整保留。该失败不加入业务性能请求分母；失败耗时仍属于执行证据。</p>')
        parts.append('<p>该环境变量同时作用于被触发的重新注册。正常重复 Registered INFO 和共用的注册成功消息不能证明重新注册；下面只统计源码明确会触发重新注册请求的未知 heartbeat/status 警告。没有专用握手完成日志，所以是否实际开始/完成运行期重注册保持 UNKNOWN。</p>')
    else:
        parts.append('<p>UNKNOWN：尚无独立恢复协议。</p>')
    recovery_arms = [a for a in result['arms'] if a['client_registration_audit'].get('environment_override')]
    if recovery_arms:
        parts.append(table(['恢复组', '注册预算覆盖', 'profile阶段界限完整', 'profile内明确请求触发N', '实际重注册握手', '正常/模糊注册消息（不算重注册）'], [
            [a['name'], json.dumps(a['client_registration_audit']['environment_override']),
             a['client_registration_audit'].get('closed_controller_profile_phase'),
             a['client_registration_audit'].get('explicit_request_triggers_during_profile'),
             a['client_registration_audit']['actual_runtime_reregistration_handshake'],
             json.dumps(a['client_registration_audit'].get('normal_or_ambiguous_registration_messages_ignored', {}))] for a in recovery_arms]))
    parts.append('<p>完整分类、NEW/REPEAT 分母、逐请求字段、Mock 阶段耗时与证据 SHA 见 upstream-feedback-analysis.json。未完成组：' + html.escape(', '.join(result['not_analyzed'])) + '</p></html>')
    return '\n'.join(parts)

def self_test():
    row = dict(success=True, cancelled=False, cached=False, origin=True, request_id='fixture')
    empty = sample(row, {}, False, True)
    assert empty['upstream_first_visible_ttft_ms'] is None
    assert empty['client_first_visible_ttft_ms'] is None
    assert not empty['upstream_sample_eligible_by_contract']
    assert observed_ms({'upstream_first_visible_ttft_ms': True}, 'upstream_first_visible_ttft')[0] is None
    record = dict(upstream_attempt_dispatch_elapsed_ns=100000000, upstream_first_visible_ttft_ns=200000000,
                  first_visible_ttft_ns=300000000)
    good = sample(row, record, True, True)
    assert good['upstream_sample_eligible_by_contract'] and good['clock_identity_error_ns'] == 0
    assert good['upstream_first_visible_ttft_ms'] == 200
    unknown = sample(row, {**record, 'upstream_ttft_unobserved_reason': 'semantic_lookup_after_headers'}, True, True)
    assert not unknown['upstream_sample_eligible_by_contract'] and unknown['inconsistent_observed_and_unobserved']
    assert not sample({**row, 'cached': True}, record, True, True)['upstream_sample_eligible_by_contract']
    assert not sample({**row, 'cancelled': True}, record, True, True)['upstream_sample_eligible_by_contract']
    assert stats([None, True, float('nan')])['mean'] is None
    initial = registration_messages('Registered: Record_Processor (id1)\nRegistered Record Processor (id1)\nAIPerf System is PROFILING\nRegistered Record Processor (id1)\nReceived credits complete from timing_manager')
    assert initial['explicit_request_triggers_during_profile'] == 0
    assert initial['actual_runtime_reregistration_handshake'] == 'UNKNOWN'
    explicit = registration_messages('Received heartbeat from unknown service: startup\nAIPerf System is PROFILING\nReceived heartbeat from unknown service: worker\nReceived credits complete from timing_manager\nReceived heartbeat from unknown service: after')
    assert explicit['explicit_request_triggers_during_profile'] == 1
    assert explicit['actual_runtime_reregistration_handshake'] == 'UNKNOWN'
    incomplete = registration_messages('AIPerf System is PROFILING\nReceived heartbeat from unknown service: worker')
    assert not incomplete['closed_controller_profile_phase'] and incomplete['explicit_request_triggers_during_profile'] == 0
    print('SELF_TEST_PASS: missing/invalid/unknown/cache/cancel/clock identity')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bench-root', type=Path, default=ROOT / 'bench')
    parser.add_argument('--output-dir', type=Path, default=ROOT)
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    begin = time.perf_counter()
    assert args.bench_root.is_absolute(), '--bench-root must be an absolute path'
    bench, out = args.bench_root.resolve(), args.output_dir.resolve()
    assert out != bench and bench not in out.parents, 'never write in the frozen bench directory'
    manifest = read(bench / 'manifest.json')
    arms = [analyze_arm(bench, arm) for arm in manifest['arms']]
    complete = [arm for arm in arms if arm is not None]
    assert complete, 'no requests-audited.json found; run the main offline analyze.py first'
    result = dict(schema='upstream-feedback-audit-v1', created_unix=time.time(), arms=complete,
                  not_analyzed=[arm['name'] for arm, analysis in zip(manifest['arms'], arms) if analysis is None],
                  manifest_sha256=sha(bench / 'manifest.json'), api_contract_sha256=sha(API_CONTRACT),
                  bench_root=str(bench), recovery_context=recovery_context(),
                  script_sha256=sha(Path(__file__)),
                  definition='actual dispatch to first complete visible content event; explicit unknown, cancellation and replay excluded from eligible feedback',
                  limitations=['access-log coverage is not independent proof of M4/M7 internal update counts',
                               'no native AIPerf percentile or throughput recomputation',
                               'matched Mock terminal work is observed; missing records and remote release remain UNKNOWN'],
                  elapsed_seconds=time.perf_counter() - begin)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'upstream-feedback-analysis.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (out / 'upstream-feedback-analysis.html').write_text(make_html(result), encoding='utf-8')
    print(json.dumps([dict(arm=a['name'], matched_access=a['all']['access_matched'], eligible=a['all']['observable_eligible_samples'],
                           reasons=a['all']['explicit_unobserved_reasons']) for a in complete], ensure_ascii=False))

if __name__ == '__main__':
    main()
