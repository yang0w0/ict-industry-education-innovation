"""One standalone C64 native60 Gateway mechanism probe; import/prepare never dispatch."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
import types

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
for path in (BASE, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import matrix_timed_controller_v4 as parent
import matrix_timed_controller_v5 as sealed

ROOT = HERE / 'probe-001'
PLAN = HERE / 'standalone-probe-plan-v18.json'
SCOPE = 'standalone_c064_native60_metadata_veto_probe_v18'
HEADROOM = 12 * 1024**3
REVISION = 18
INHERITED = 37512
OWN = ('standalone_gateway_probe.py', 'wrapper_verifier.py', 'veto_scalar_gate.py',
       'test_standalone_gateway_probe.py')
PARENT_CONTROLLER_SHA = '9589ef7225d40920802bd5f9925b5e04026968f6688b34b8be6fd16e77b26d83'


def source_path(path):
    return str(Path(path).relative_to(BASE)).replace('\\', '/')


def adapted_source():
    if parent.sha(BASE / 'matrix_timed_controller_v5.py') != PARENT_CONTROLLER_SHA:
        raise RuntimeError('Pinned v5 controller changed')
    source = sealed.adapted_source()
    changes = {
        "ROOT=BASE/'matrix-w8-001'": "ROOT=BASE/" + repr(source_path(ROOT)),
        "PLAN=BASE/'matrix-timed-v5-plan.json'": "PLAN=BASE/" + repr(source_path(PLAN)),
        "ROLES=('direct','gateway')": "ROLES=('gateway',)",
        "return f'c{c:03d}-workers8-v5'": "return f'c{c:03d}-standalone-v18'",
        'HOLD,CHARGE,INHERITED=14640,250,36262': 'HOLD,CHARGE,INHERITED=14640,250,37512',
        'from matrix_timed_verify_v5 import verify': 'from wrapper_verifier import verify',
        'matrix_native_timed_tier_v5': 'standalone_gateway_native_timed_v18',
        "'score_eligible':False,'formal_acceptance':False,'candidate':identity":
            "'score_eligible':False,'formal_acceptance':False,'performance_valid':False,'paired_experiment':False,'formal_pairs_added':0,'candidate':identity",
        "'reused_direct_closed_evidence':c==1": "'reused_direct_closed_evidence':False",
        "'score_eligible':False,'started_at_utc':utc()":
            "'score_eligible':False,'performance_valid':False,'paired_experiment':False,'formal_pairs_added':0,'started_at_utc':utc()"
    }
    for before, after in changes.items():
        source = parent.once(source, before, after)
    if source.count("'expected_windows':2") != 2:
        raise RuntimeError('Expected-window anchors changed')
    source = source.replace("'expected_windows':2", "'expected_windows':1")
    if source.count(sealed.SCOPE) != 2:
        raise RuntimeError('V5 scope anchors changed')
    return source.replace(sealed.SCOPE, SCOPE)


c = types.ModuleType('_standalone_gateway_probe_v18')
c.__file__ = str(BASE / 'matrix_timed_controller_v4.py')
exec(compile(adapted_source(), str(Path(__file__)) + '::pinned-v5-single-arm', 'exec'), c.__dict__)


def headroom_value(available):
    return {'admitted': type(available) is int and available >= HEADROOM,
            'available_memory_bytes': available, 'required_memory_bytes': HEADROOM}


def require_headroom(root, path):
    root, path = Path(root).resolve(strict=True), Path(path)
    if root != ROOT.resolve(strict=True) or not path.resolve().is_relative_to(root):
        raise ValueError('Exact standalone headroom receipt required')
    value = {**headroom_value(c.psutil.virtual_memory().available), 'at_utc': parent.utc()}
    parent.write_new(path, value)
    if value['admitted'] is not True:
        raise RuntimeError('Prospective12GiB startup headroom denied')
    return value


def verify_plan():
    old = sealed.verify_plan()
    plan = parent.read(PLAN)
    expected = {'schema': 'standalone_gateway_probe_plan_v18', 'scope': SCOPE, 'root': str(ROOT),
                'tier': c.tier(64), 'expected_windows': 1, 'new_native_arms': ['gateway'],
                'arm_prediction_bytes': 450 * 1024**2, 'new_native_prediction_bytes': 450 * 1024**2,
                'arm_charge_seconds': 250, 'outer_seconds': 240, 'protected_hold_seconds': 14640,
                'backend_capacity': 1024, 'inherited_charge_floor_seconds': INHERITED,
                'native_start_headroom_bytes': HEADROOM, 'formal_pairs_added': 0,
                'performance_valid': False, 'paired_experiment': False, 'parent_plan_sha256': parent.sha(sealed.PLAN)}
    if any(plan.get(k) != value for k, value in expected.items()):
        raise RuntimeError('Standalone identity/resource/scope drift')
    if (plan.get('native_source_sha256') != old['native_source_sha256']
            or plan.get('common_source_plan') != old['common_source_plan']
            or plan.get('real_functional_probe') != old['real_functional_probe']):
        raise RuntimeError('Original capture qualification changed')
    required = {**old['script_sha256'], 'matrix-timed-v5-plan.json': parent.sha(sealed.PLAN)}
    if any(plan.get('script_sha256', {}).get(name) != digest for name, digest in required.items()):
        raise RuntimeError('Original collector/source binding changed')
    for name in OWN:
        if source_path(HERE / name) not in plan.get('script_sha256', {}):
            raise RuntimeError('Missing owned source fixture binding')
    for name, digest in plan['script_sha256'].items():
        if parent.sha(BASE / name) != digest:
            raise RuntimeError('Frozen source changed: ' + name)
    bindings = plan.get('candidate_binding')
    if not isinstance(bindings, dict) or set(bindings) != {'candidate_sha256', 'binary_sha256', 'build_receipt_sha256', 'independent_review_sha256'}:
        raise RuntimeError('Exact v18 four-file identity required')
    for name, key in (('candidate-v18.json', 'candidate_sha256'), ('build-receipt-v18.json', 'build_receipt_sha256'),
                      ('independent-review-v18.json', 'independent_review_sha256')):
        if parent.sha(HERE / name) != bindings[key]:
            raise RuntimeError('Candidate identity changed: ' + name)
    candidate = parent.read(HERE / 'candidate-v18.json')
    if candidate.get('revision') != 18 or candidate['binary']['sha256'] != bindings['binary_sha256']:
        raise RuntimeError('Candidate revision/binary binding changed')
    if plan.get('adapted_controller_sha256') != hashlib.sha256(adapted_source().encode()).hexdigest():
        raise RuntimeError('Controller adaptation drift')
    if plan.get('adapted_runner_sha256_by_C') != {'64': hashlib.sha256(c.runner_source(64).encode()).hexdigest()}:
        raise RuntimeError('Runner adaptation drift')
    if plan.get('preregistered_stop') != STOP:
        raise RuntimeError('Mechanism stop rules changed')
    return plan


c.verify_plan = verify_plan
_graph = c.graph


def configure_graph(g, bindings):
    # These are private cloned module globals, never original modules or sys.modules.
    acquire = g.acquire
    acquire.ROUND = HERE
    acquire.REVISION = 18
    acquire.EXPECTED_CANDIDATE_SHA256 = bindings['candidate_sha256']
    acquire.EXPECTED_BINARY_SHA256 = bindings['binary_sha256']
    acquire.EXPECTED_BUILD_RECEIPT_SHA256 = bindings['build_receipt_sha256']
    original = acquire.verify_identity

    def verify_identity(root, folder=HERE):
        if Path(folder).resolve(strict=True) != HERE.resolve(strict=True):
            raise ValueError('Only exact takeover v18 candidate allowed')
        if parent.sha(HERE / 'independent-review-v18.json') != bindings['independent_review_sha256']:
            raise RuntimeError('Frozen independent v18 review changed')
        return original(root, folder)

    acquire.verify_identity = verify_identity
    return g


def graph():
    return configure_graph(_graph(), parent.read(PLAN)['candidate_binding'])


c.graph = graph
_runner_source = c.runner_source


def runner_source(concurrency=64):
    source = _runner_source(concurrency)
    source = parent.once(source, "if role not in ('direct', 'gateway'):", "if role not in ('gateway',):")
    anchor = '            proc = subprocess.Popen(argv, cwd=out, env=environment(out), stdout=stdout, stderr=stderr,'
    return parent.once(source, anchor, '            _NATIVE_START_HEADROOM(root, out / "native-start-headroom.json")\n' + anchor)


c.runner_source = runner_source
_local_runner = c.local_runner


def local_runner(root, concurrency=64):
    module = _local_runner(root, concurrency)
    module._NATIVE_START_HEADROOM = require_headroom
    return module


c.local_runner = local_runner
_preflight = c.preflight


def preflight(concurrency=64, root=ROOT, remaining=None):
    # Capturing while any Go build/test or native benchmark is running is prohibited.
    conflicts = []
    for process in c.psutil.process_iter(['pid', 'name']):
        if (process.info['name'] or '').lower() in {'go.exe', 'compile.exe', 'link.exe', 'aiperf.exe'}:
            conflicts.append(process.info)
    if conflicts:
        raise RuntimeError('Build/test/native pressure must stop before collection: ' + repr(conflicts))
    result = _preflight(concurrency, root, remaining)
    require_headroom(root, Path(root) / f'headroom-preflight-{c.tag(concurrency)}-{c.time.time_ns()}.json')
    return result


c.preflight = preflight
_execute = c.execute


def execute(concurrency=64, root=ROOT):
    state = _execute(concurrency, root)
    integrity = parent.read(Path(root) / 'batches/c064-gateway/matrix-integrity-verification.json')
    covered = integrity.get('mechanism_success') is True
    decision = {'standalone_mechanism_diagnostic': True, 'capture_integrity': state.get('capture_integrity'),
                'mechanism_success': covered, 'stop_reason': None if covered else integrity.get('mechanism_stop_reason'),
                'next_native_window_authorized_by_this_diagnostic': False, 'performance_valid': False,
                'formal_pairs_added': 0, 'paired_experiment': False,
                'coverage': integrity.get('mechanism_coverage'),
                'meaning': 'Positive coverage is not causal gain; zero coverage ends this mechanism. Full marker/process closure remains mandatory in either case.'}
    parent.write_new(Path(root) / 'mechanism-decision-v18.json', decision)
    state.update(mechanism_success=covered, mechanism_stopped=not covered,
                 next_native_window_authorized_by_this_diagnostic=False)
    return state


c.execute = execute

STOP = {'new_rerank_modes': ['mixed_veto', 'shortlist_veto'], 'zero_new_mode_count_stops': True,
        'integrity_or_resource_failure_stops': True, 'HIT_correctness_failure_stops': True,
        'NEW_reuse_L1_L2_MERGED_forbidden': True, 'errors_and_cancellations_required': 0,
        'positive_coverage_is_not_causal_gain': True,
        'speculative_RPC_and_worker_internal_durations_unknown': True,
        'fair_pair_requires_separate_full_pair_admission': True}


def prepare():
    old = sealed.verify_plan()
    if PLAN.exists() or ROOT.exists():
        raise FileExistsError('Never overwrite or resume standalone preparation')
    ledger = parent.sha(BASE / 'load-ledger.jsonl')
    candidate = parent.read(HERE / 'candidate-v18.json')
    bindings = {'candidate_sha256': parent.sha(HERE / 'candidate-v18.json'),
                'binary_sha256': candidate['binary']['sha256'],
                'build_receipt_sha256': parent.sha(HERE / 'build-receipt-v18.json'),
                'independent_review_sha256': parent.sha(HERE / 'independent-review-v18.json')}
    g = configure_graph(_graph(), bindings)
    if g.bench.charged() != INHERITED:
        raise RuntimeError('Expected same inherited37512s before new standalone preparation')
    g.acquire.verify_identity(HERE, HERE)  # Original bench.verify_candidate contract is unchanged.
    if g.acquire.build_temp_state(HERE)['empty_or_cleaned'] is not True:
        raise RuntimeError('Canonical v18 build staging not empty')
    for name in OWN:
        if not (HERE / name).is_file():
            raise RuntimeError('Owned controller/fixture missing')
    ROOT.mkdir()
    data = ROOT / 'data/c064'
    data.mkdir(parents=True)
    for name in ('requests.jsonl', 'labels.jsonl', 'workload-audit.json'):
        source, target = sealed.ROOT / 'data/c064' / name, data / name
        with target.open('xb') as handle:
            handle.write(source.read_bytes())
        if parent.sha(source) != parent.sha(target):
            raise RuntimeError('Frozen original input copy differs')
    plan = {'schema': 'standalone_gateway_probe_plan_v18', 'state': 'source_frozen_no_execution_admission',
        'scope': SCOPE, 'root': str(ROOT), 'tier': c.tier(64), 'expected_windows': 1,
        'new_native_arms': ['gateway'], 'parent_plan_sha256': parent.sha(sealed.PLAN),
        'candidate_binding': bindings,
        'script_sha256': {**old['script_sha256'], 'matrix-timed-v5-plan.json': parent.sha(sealed.PLAN),
                          **{source_path(HERE / name): parent.sha(HERE / name) for name in OWN}},
        'native_source_sha256': old['native_source_sha256'], 'common_source_plan': old['common_source_plan'],
        'real_functional_probe': old['real_functional_probe'],
        'adapted_controller_sha256': hashlib.sha256(adapted_source().encode()).hexdigest(),
        'adapted_runner_sha256_by_C': {'64': hashlib.sha256(c.runner_source(64).encode()).hexdigest()},
        'arm_prediction_bytes': 450 * 1024**2, 'new_native_prediction_bytes': 450 * 1024**2,
        'arm_charge_seconds': 250, 'outer_seconds': 240, 'protected_hold_seconds': 14640,
        'backend_capacity': 1024, 'inherited_charge_floor_seconds': INHERITED,
        'native_start_headroom_bytes': HEADROOM, 'preregistered_stop': STOP,
        'historical_control_splicing_allowed': False, 'paired_experiment': False, 'performance_valid': False,
        'formal_pairs_added': 0, 'prepare_runs_services_or_load_or_live_admission': False,
        'meaning': 'Standalone coverage/correctness diagnostic, not first half of an unreserved D/O pair. New veto count0 ends this mechanism for this workload; count>0 establishes coverage only.'}
    parent.write_new(PLAN, plan)
    protocol = c.prepare(64, ROOT)
    if parent.sha(BASE / 'load-ledger.jsonl') != ledger:
        raise RuntimeError('Offline preparation changed ledger')
    return protocol


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'verify', 'preflight', 'run'))
    args = parser.parse_args()
    if args.action == 'prepare':
        value = prepare()
    elif args.action == 'verify':
        value, _ = c.verify_frozen(64, ROOT)
    elif args.action == 'preflight':
        with c.graph().bench.dispatch_guard(SCOPE + '-preflight'):
            value = c.preflight(64, ROOT)
    else:
        value = execute(64, ROOT)
    print(json.dumps({'action': args.action, 'state': value.get('state'), 'scope': SCOPE,
                      'expected_windows': 1, 'paired_experiment': False, 'performance_valid': False,
                      'formal_pairs_added': 0}))
