"""One fresh admission after one bounded memory observation; frozen ep32 execution."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, importlib.util, json, math, os, sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
PREVIOUS = BASE / 'c32-online-epochs-resume17-20261106'
FROZEN = BASE / 'c32-online-epochs-shortpath-20261106'
BINDING = HERE / 'execution-binding.json'
OBSERVATION = HERE / 'memory-observation.json'
SCOPE = 'native_C32_DG22P_frozen_vs_online_epochs_ABBA_600s_v2_shortpath'
REQUIRED_BYTES = 14495514624


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def observation_file():
    path = Path(read(OBSERVATION)['observations_file']['path'])
    if not path.is_absolute() or path.resolve().parent != HERE.resolve():
        raise RuntimeError('Observation data must remain in this new evidence directory')
    return path


def required_files():
    return [HERE / 'AUTHORIZATION.json', HERE / 'identity-preflight.json',
            HERE / 'observe.py', OBSERVATION, observation_file(),
            HERE / 'control.py', HERE / 'launch_owned.py',
            PREVIOUS / 'control.py', PREVIOUS / 'execution-binding.json',
            PREVIOUS / 'resource-admission.json',
            FROZEN / 'runner/plan.json', FROZEN / 'preparation-readiness.json',
            BASE / 'c32-online-epochs-abba-20261106/adjudication/freeze-v2.json']


def build_binding():
    """Root saves this returned object once, after observation and identity PASS."""
    if BINDING.exists():
        raise FileExistsError(BINDING)
    return dict(schema='online_epochs_memory_resume_execution_binding_v1', passed=True,
                scope=SCOPE, one_new_observation=True, one_new_admission=True,
                only_frozen_receipt_paths_redirected=True,
                original_plan_sha256=identity(FROZEN / 'runner/plan.json')['sha256'],
                artifacts=[identity(path) for path in required_files()],
                at_utc=datetime.now(timezone.utc).isoformat())


def validate_observation():
    receipt = read(OBSERVATION)
    if (receipt.get('passed') is not True or receipt.get('recovered') is not True
            or receipt.get('observation_attempt') != 1
            or receipt.get('interval_seconds') != 5 or receipt.get('maximum_seconds') != 600
            or receipt.get('limit_seconds') != 600 or receipt.get('required_bytes') != REQUIRED_BYTES):
        raise RuntimeError('One successful authorized memory observation is required')
    elapsed = receipt.get('elapsed_seconds')
    if (not isinstance(elapsed, (int, float)) or isinstance(elapsed, bool)
            or not math.isfinite(elapsed) or not 0 <= elapsed <= 600
            or receipt.get('duration_seconds') != elapsed):
        raise RuntimeError('Memory observation exceeded the authorized duration')
    path = observation_file()
    if identity(path) != receipt['observations_file']:
        raise RuntimeError('Observation JSONL identity changed')
    if path.stat().st_size > 1024 * 1024:
        raise RuntimeError('Observation receipt is outside the bounded sample capacity')
    samples = [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if (not 1 <= len(samples) <= 121 or receipt.get('observations_count') != len(samples)
            or receipt.get('samples') != samples):
        raise RuntimeError('Observation sample count or duplicate representation differs')
    last = -1
    for sample in samples:
        at, available = sample.get('elapsed_seconds'), sample.get('available_bytes')
        if (not isinstance(at, (float, int)) or isinstance(at, bool) or not math.isfinite(at)
                or not 0 <= at <= 600 or at <= last or at > elapsed
                or not isinstance(available, int) or isinstance(available, bool) or available < 0):
            raise RuntimeError('Invalid bounded memory sample')
        last = at
    if (samples[-1]['available_bytes'] < REQUIRED_BYTES
            or receipt.get('last_available_bytes') != samples[-1]['available_bytes']
            or receipt.get('first_available_bytes') != samples[0]['available_bytes']
            or receipt.get('peak_available_bytes') != max(row['available_bytes'] for row in samples)):
        raise RuntimeError('Recovered memory is not supported by the recorded samples')


def validate_binding():
    binding = read(BINDING)
    if (binding.get('passed') is not True or binding.get('scope') != SCOPE
            or binding.get('one_new_observation') is not True or binding.get('one_new_admission') is not True
            or binding.get('only_frozen_receipt_paths_redirected') is not True):
        raise RuntimeError('Exact new memory-resume authorization binding required')
    records = binding['artifacts']
    required = required_files()
    if {Path(row['path']).resolve() for row in records} != {p.resolve() for p in required} or len(records) != len(required):
        raise RuntimeError('Execution binding artifact set differs')
    for row in records:
        if identity(row['path']) != row:
            raise RuntimeError('Execution binding artifact changed: ' + row['path'])
    if identity(FROZEN / 'runner/plan.json')['sha256'] != binding.get('original_plan_sha256'):
        raise RuntimeError('Frozen plan changed')
    if read(HERE / 'identity-preflight.json').get('passed') is not True:
        raise RuntimeError('Fresh independent identity preflight did not pass')
    previous = load('_memory_resume_previous_binding', PREVIOUS / 'control.py')
    previous.validate_binding()
    validate_observation()
    return binding


def frozen_runner():
    module = load('_memory_resume_frozen_runner', FROZEN / 'runner/run.py')
    module.ADMISSION = HERE / 'resource-admission.json'
    module.RESERVATION = HERE / 'group-reservation.json'
    return module


def admission():
    marker = HERE / 'admission-attempt.json'
    outputs = {FROZEN / 'post-diagnostic-stock.json': HERE / 'post-observation-stock.json',
               FROZEN / 'resource-admission.json': HERE / 'resource-admission.json'}
    for target in outputs.values():
        if target.exists():
            raise FileExistsError('Consumed admission is never repeated: ' + str(target))
    module = load('_memory_resume_frozen_formal_admission', FROZEN / 'control/formal_admission.py')
    with marker.open('x', encoding='utf-8') as stream:
        json.dump(dict(at_utc=datetime.now(timezone.utc).isoformat(), attempt=1,
                       authorization=identity(HERE / 'AUTHORIZATION.json'), binding=identity(BINDING),
                       observation=identity(OBSERVATION), pid=os.getpid(),
                       ledger_before=identity(BASE / 'load-ledger.jsonl')), stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    original_identity = module.identity

    def redirected_identity(path):
        return original_identity(outputs.get(Path(path), Path(path)))

    def save_new(path, value):
        path = Path(path)
        if path not in outputs:
            raise RuntimeError('Unexpected frozen admission write: ' + str(path))
        with outputs[path].open('x', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())

    module.identity = redirected_identity
    module.save = save_new
    module.main()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('verify', 'admission', 'admit', 'run', 'close'))
    parser.add_argument('index', type=int, nargs='?')
    args = parser.parse_args()
    if (args.action == 'run') != (args.index is not None):
        parser.error('Only run requires an index')
    if args.index is not None and args.index not in range(1, 5):
        parser.error('run index must be 1..4')
    validate_binding()
    runner = frozen_runner()
    runner.verify()
    if args.action == 'verify':
        result = dict(passed=True, binding=identity(BINDING), plan_sha256=runner.sha(runner.PLAN), services_started=0)
    elif args.action == 'admission':
        admission()
        return
    elif args.action == 'admit':
        result = runner.admit()
    elif args.action == 'run':
        result = runner.run(args.index)
    else:
        result = runner.close_reservation()
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
