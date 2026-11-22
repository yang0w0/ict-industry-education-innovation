"""Read-only E02 rerank audit and round05-parent observation design."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
E02 = BASE / 'member-validation/round05-observation-E02'
PARENT = OUT / 'round05-observation-v1'
SOURCE = PARENT / 'source'


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def pin(p):
    return dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest())


intake = load(E02 / 'build-intake.json')
code_ranges = {
    'internal/cache/semantic_speculation.go': [[11, 27], [37, 76], [86, 141]],
    'internal/cache/semantic.go': [[1606, 1643], [1714, 1756], [1863, 1871], [2569, 2624], [2634, 2649], [2681, 2711]],
    'internal/cache/semantic_rerank_memo.go': [[64, 99], [108, 172], [222, 249]],
    'internal/cache/semantic_observation.go': [[14, 27], [155, 196], [338, 343]],
    'internal/cache/semantic_reuse_shadow.go': [[280, 330]],
    'internal/api/server.go': [[815, 826]],
}
code = []
for rel, ranges in code_ranges.items():
    item = pin(SOURCE / rel)
    assert item['sha256'] == intake['full_source_pins'][rel], rel
    item['line_ranges'] = ranges
    code.append(item)
static = load(PARENT / 'STATIC-CHECKS.json')
assert next(x for x in static['changed_files'] if x['path'] == 'internal/cache/semantic_reuse_shadow.go')['candidate_sha256'] == code[-2]['sha256']
assert code[-2]['sha256'] == '1febea3a9a747684e93822d6d8dc4a83178aaace956c27eb78025149bc1d2d4f'

joined_path = E02 / 'G/requests-observation-joined.json'
joined = load(joined_path)
gateway_path = E02 / 'G/logs/gateway.log'
gateway_lines = gateway_path.read_text(encoding='utf-8-sig').splitlines()
hits = []
for index, row in enumerate(joined):
    if not row['reused']:
        continue
    e = row['event']
    original_line = gateway_lines[e['source_log_line'] - 1]
    original = json.loads(original_line[original_line.index('{'):])
    assert original['request_id'] == row['actual_request_id']
    assert original['semantic_observation'] == e['semantic_observation']
    assert e['semantic_reason'] == 'accepted' and 'reuse' not in e['semantic_observation']
    o = e['semantic_observation']
    hits.append(dict(sequence=row['sequence'], first32=row['sequence'] < 32,
        actual_request_id=row['actual_request_id'], TTFT_ms=row['TTFT_ms'],
        rerank=o['rerank'], embedding=o['embedding'], vector=o['vector'],
        service_slot_task_mapping=None, service_queue_ms=None, service_eval_ms=None,
        pointer=dict(file=str(joined_path), json_pointer=f'/{index}',
                     gateway_file=str(gateway_path), gateway_line=e['source_log_line'])))
first = sorted([h for h in hits if h['first32']], key=lambda h: h['sequence'])
assert len(joined) == 139 and len(hits) == 43 and len(first) == 6
assert [h['sequence'] for h in first] == [5, 7, 9, 11, 13, 17]

logpath = E02 / 'G/logs/reranker.log'
loglines = logpath.read_text(encoding='utf-8-sig').splitlines()
pattern = re.compile(r'^(\S+)\s+\w+\s+slot\s+(launch_slot_|release):\s+id\s+(\d+)\s*\|\s*task\s+(-?\d+)\s*\|')
starts, pairs, unexpected = {}, [], []
for n, line in enumerate(loglines, 1):
    match = pattern.match(line)
    if not match:
        continue
    stamp, event, slot, task = match.groups()
    key = (slot, task)
    if event == 'launch_slot_':
        assert key not in starts
        starts[key] = dict(line=n, relative_clock_text=stamp)
    elif key in starts:
        pairs.append(dict(slot=int(slot), task=int(task), launch=starts.pop(key),
            release=dict(line=n, relative_clock_text=stamp), actual_request_id=None,
            relation='same logged slot/task only; not a gateway request or full RPC'))
    else:
        unexpected.append(n)
assert len(pairs) == 87 and not starts and not unexpected
identifiers = {h['actual_request_id'] for h in hits}
assert not any(rid in line for rid in identifiers for line in loglines)
request_markers = [n for n, line in enumerate(loglines, 1)
    if re.search(r'request[_ -]?id|x-request|traceparent|correlation|rpc[_ -]?id|unix[_ -]?ns|\d{4}-\d{2}-\d{2}T', line, re.I)]
assert not request_markers


def field(name, source, meaning, availability='PROPOSED_NEW_SCALAR'):
    return dict(name=name, source=source, meaning=meaning, availability=availability,
        missing='null; never fabricate zero or wait for completion')


schema_fields = [
    field('caller.kind', 'semantic.go:1718–1732 / 1863–1871', 'apply_wait or pool_run; preserve existing rerank.caller_ns meaning', 'EXISTING_MODE_AND_CALLER_REUSE'),
    field('caller.begin/end_elapsed_ns', 'lookup goroutine around existing apply or timedRerankPoolObserved', 'same caller handler origin; elapsed includes scheduling/waits, not CPU'),
    field('caller.speculation_id', 'existing semanticRerankSpeculation instance created at semantic_speculation.go:56', 'opaque lookup-local ordinal plus existing outer request_id; identifies this actual speculative invocation, not OS goroutine or remote task'),
    field('caller.speculation_outcome', 'existing apply branches/result selection', 'finite enum used/mismatch/admission_busy/canceled/error/not_started; observing must not change branch'),
    field('speculation.created_elapsed_ns', 'existing speculation.started', 'creation before goroutine starts; not actual worker start', 'EXISTING_TIME_VALUE_PROJECTED'),
    field('speculation.run_begin/end_elapsed_ns', 'existing worker started at62 and terminal elapsed at75', 'runObserved envelope on actual speculative goroutine; starts after candidate assembly; no claim of entire goroutine lifetime', 'EXISTING_TIME_VALUES_PROJECTED_AFTER_RESULT'),
    field('speculation.run_wall_ns', 'semanticSpeculativeScore.elapsed', 'worker run envelope; distinct from caller apply wait and may overlap embedding/vector', 'EXISTING_BUFFERED_RESULT_VALUE'),
    field('speculation.completed_dependency', 'local SemanticDependencyObservation passed to runObserved at64–68', 'publish a value copy in existing semanticSpeculativeScore only after runObserved returns; mode/gate/gate_wait/shared_wait/work/remaining/status/rpc flags retain original nullable semantics', 'EXISTING_SCALARS_NOT_CURRENTLY_EXPORTED'),
    field('dependency.worker_id', 'existing semanticWorkObservation created by semanticObserveWork / semanticRerankFlight.observation', 'optional opaque process-local observed-worker token assigned once to existing owner; joins retain same token; no key, pointer, request content or goroutine ID; null for memo/unobserved worker'),
    field('dependency.execution_kind', 'runPoolObserved actual direct/new/join/memo branch', 'reuse observed mode; speculative wrapper is not automatically the actual RPC owner', 'EXISTING_MODE_REUSE'),
    field('rpc.http_build_begin/end_elapsed_ns', 'rerankWithClient:2573–2588', 'same existing RPC-owner goroutine around docs/marshal/request/header construction; never retain those bytes'),
    field('rpc.do_enter_elapsed_ns', 'immediately before doSemanticHTTP at2592', 'client.Do call boundary; does not prove request bytes were written'),
    field('rpc.request_write_begin/end_elapsed_ns', 'no exact write callback in parent doSemanticHTTP:2706–2711', 'remain null in minimal design; no generic httptrace or body wrapper added', 'UNOBSERVED_BY_MINIMAL_SCHEMA'),
    field('rpc.headers_return_elapsed_ns', 'successful doSemanticHTTP return at2592–2596', 'response headers available at Do return; not server receive, first header byte, or eval completion'),
    field('rpc.read_begin/end_elapsed_ns', 'readSemanticResponse at2610–2613', 'bounded body-read call envelope; end may have error, not necessarily complete body'),
    field('rpc.decode_begin/end_elapsed_ns', 'existing JSON shape/decode branch2618–2624', 'JSON decode envelope; not downstream score assignment at2634–2649'),
    field('rpc.end_elapsed_ns/status', 'defer on existing rerankWithClient invocation', 'register recorder defer before existing Body.Close defer: existing close runs first, then terminal timestamp; all exits finite status completed/http_error/read_error/decode_error/canceled/deadline; do not close twice'),
    field('service.request_id/slot/task/enqueue/eval_begin/eval_end', 'not present in current reranker response contract or correlated logs', 'all null; local tokens cannot manufacture service linkage or queue/eval measurements', 'UNKNOWN_CURRENT_INTERFACE'),
]

report = dict(
    status='OFFLINE_AUDIT_COMPLETE_DESIGN_ONLY_NOT_IMPLEMENTED',
    conclusions_one_screen=[
        'E02保留139业务/43 normal HIT/首32六例[5,7,9,11,13,17]分母；不与round06拼接计分。',
        'reranker.log共277行，87 launch/87 release按(slot,task)可靠配对；其中含prime/其他业务任务，不能分配给六例HIT。未发现请求/RPC标识、UTC锚或服务相对钟到gateway钟的已证明映射：请求级关联UNKNOWN。',
        '首六例rerank mode为new×4、speculative×2。speculative caller_ns是apply调用等待；speculation.elapsed是worker返回跨度或未取到结果时的回退跨度，供trace elapsed使用，二者不得互换。',
        '最小设计优先把现有worker的已完成SemanticDependencyObservation与已有elapsed沿现有buffered result不可变发布；不新增等待，未收到既有结果或未完成则null。',
        '再用现有RPC-owner同goroutine的build/Do-return/read/decode边界；精确write事件、服务enqueue/eval仍UNKNOWN，不先引入通用httptrace。',
        '基于round05父本，query-facts未采纳；仅设计，默认OFF，无payload、新RPC/goroutine/client/等待或proof/选择改变。'
    ],
    baseline=dict(source=str(SOURCE), source_build_intake=pin(E02/'build-intake.json'),
        observation_static=pin(PARENT/'STATIC-CHECKS.json'),
        retained_binary_sha256='d1dcd301e18d520dabff32e9e247b55ef6f1e96be8eeba144763db39ce4f47a6',
        query_facts_adopted=False, verified_source_files=code),
    audit=dict(input=pin(joined_path), gateway=pin(gateway_path),
        denominator=dict(business=139, accepted_normal_HIT=43, first32_normal_HIT=6, after32_normal_HIT=37),
        first32_normal_HIT=first, all_normal_HIT_evidence=hits,
        service_log=pin(logpath), service_log_lines=len(loglines),
        service_pairing=dict(key=['slot','task'], pairs_n=len(pairs), launch_n=87, release_n=87,
            unmatched_launch_n=0, unmatched_release_n=0, pairs=pairs,
            clock='logger relative text retained verbatim; no asserted UTC/handler conversion or pure-eval duration',
            scope='entire log including startup/prime; no claim these 87 tasks equal 87 business RPCs'),
        request_bridge=dict(status='UNKNOWN_NO_RELIABLE_JOIN', matched_HIT_n=0,
            absent_id_or_absolute_clock_marker_lines=request_markers,
            required_missing=['gateway-to-RPC-to-service request/task identity', 'proven service logger relative-time anchor and error bound', 'service receive/enqueue/eval markers'],
            evidence=['all 43 actual_request_id values absent from all277 log lines', 'service log launch/release fields only carry process-local slot/task, relative clock, token count and truncated/is_child flags', 'processes.json has process/argv identity, not a logger clock epoch or per-RPC mapping'],
            prohibited_inferences=['no row-order/time-proximity/slot-order matching', 'no assumption one task equals one HTTP batch or one normal HIT', 'no client-minus-server or caller-minus-task duration CPU residual']),
        process_manifest=pin(E02/'G/processes.json')),
    semantics=dict(
        caller='semantic.go:1731 = time.Since(applyStarted); direct/new path Caller from timedRerankPoolObserved:1864–1869. The first two speculative cases are sequences7 and11.',
        diagnostic_elapsed='semantic.go:1734–1736 uses speculation.elapsed for trace rerank.elapsed_ms. apply sets it from result.elapsed atspeculation.go:112 or fallback time.Since(s.started) at91–94. Thus trace elapsed alone does not prove a completed worker RPC.',
        lost_observation='speculation.go:64–68 allocates worker observation when observed, but result at75 currently publishes scores/error/elapsed only; parent caller therefore has null speculative gate/work/RPC fields.',
        sharing='speculative runObserved may use direct, memo, flight new or join; actual RPC ownership is semanticWorkObservation/flight, not inferred from outer speculative mode.',
        rpc_flags='semanticObserveRPC starts at2589 after HTTP build; deferred RPCCompleted means function scope exited, including error paths, not HTTP success. Keep accompanying status.'),
    minimal_schema=dict(path='semantic_observation.rerank.boundary_v1', version=1,
        default='OFF via existing phaseStats/SemanticObserver gate; no diagnostic object/IDs/timestamps on disabled path',
        clock='capture time.Time in owning goroutine; only after existing completion publication convert to caller Observer.Origin (handler) or explicitly lookup-local fallback. Shared-worker times may precede joining caller and be negative; never relabel owner-origin elapsed as caller-origin elapsed.',
        fixed_shape='one optional speculation record plus one optional actual fallback record, each with at most one existing RPC-owner snapshot; no unbounded per-document/event list or registry',
        fields=schema_fields,
        publication=[
            'Stage1 minimum: add only a nullable value snapshot of already completed local worker observation to existing semanticSpeculativeScore; preserve result channel capacity1 and the exact existing send/receive/select branches. Its Caller duration is currently unobserved inside runObserved and stays null; expose existing result.elapsed under run_wall_ns, not that Caller field.',
            'Actual speculative invocation identity is attached to existing speculation object/result, scoped by existing outer access request_id; distinct fallback identity, never label new fallback as speculative RPC.',
            'Actual shared RPC worker token, if later added, belongs to existing observed semanticWorkObservation/flight and is assigned once using bounded scalar state. Joins copy the same token only after existing done receive; memo or originally unobserved flight yields null.',
            'RPC boundary facts are written only by existing actual RPC-owner goroutine into its private observed worker holder. Publish after existing flight.done or speculation.result. Never hand a live mutable pointer to the lookup caller.',
            'On mismatch, canceled apply, busy fallback, unfinished or unobserved worker, export only facts already synchronously available; completed worker snapshot stays null. Do not drain/wait/poll a result for diagnostics or join a detached worker.',
            'Use existing timestamps, scalar modes/durations and flags first; new optional boundary timestamps do not alter deadlines, admission, cancellation or RPC calls. Do not replace existing caller_ns with worker elapsed.'
        ],
        invariants=['no query/document/evidence/answer/GT, payload length fingerprints, model-input hash, URL, authorization or raw errors stored',
            'no new RPC, goroutine, client, connection, retry, timeout, reader, body preread, blocking wait, service header or proof/selection/fence change',
            'no new locks or waits for observation; completed-copy publication uses existing synchronization only',
            'zero only for actually observed zero; missing/unexecuted/incomplete facts null',
            'same cached scores, candidate checks, selection, cancellation, terminal accounting and scorer phaseOFF behavior'],
        proposed_files_only=['internal/cache/semantic_speculation.go','internal/cache/semantic_observation.go','internal/cache/semantic.go','internal/cache/semantic_rerank_memo.go'],
        implementation='NOT_IMPLEMENTED; schema review only'),
    unknowns_even_with_design=['client.Do span mixes connection pool/connect/write/transit/service queue/eval until headers; exact write remains null',
        'read span mixes response production/transit/read scheduling; decode span is wall time not CPU',
        'service receive/enqueue/slot allocation/eval completion and HTTP-batch-to-task mapping remain UNKNOWN under current interface',
        'slot launch-release is service slot occupancy envelope, not isolated eval or request queue time',
        'missing request-specific CPU profile cannot be replaced by residual subtraction',
        'a M8-only local token does not create an externally echoed service correlation or cross-process clock bridge'],
    validation=dict(status='PASS_OFFLINE', normal_HIT_original_gateway_joins=43,
        first32_HIT_n=6, service_pairs=87, verified_round05_source_pins=len(code),
        source_written=False, Go='NOT_RUN', native='NOT_RUN', HTTP='NOT_RUN', services='NOT_RUN',
        new_candidate='NOT_CREATED', subagents='NOT_CREATED', mixed_window_score=False),
    builder=pin(Path(__file__))
)
target = OUT/'round07-rerank-boundary-design.json'
target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
assert load(target)['audit']['request_bridge']['status'] == 'UNKNOWN_NO_RELIABLE_JOIN'
print(json.dumps(dict(status='PASS_OFFLINE', report=str(target), normal_HIT=43, first32=6, service_pairs=87, request_bridge='UNKNOWN'), ensure_ascii=False))
