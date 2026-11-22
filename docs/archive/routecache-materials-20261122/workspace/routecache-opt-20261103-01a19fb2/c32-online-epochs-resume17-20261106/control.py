"""Resume the unused frozen ep32 group with separate authorization receipts."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, importlib.util, json, os, sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FROZEN = BASE / 'c32-online-epochs-shortpath-20261106'
BINDING = HERE / 'execution-binding.json'
SCOPE = 'native_C32_DG22P_frozen_vs_online_epochs_ABBA_600s_v2_shortpath'
SOURCE = BASE.parent / 'aiperf-baseline-l3-c2-4096-20261103-100101/batches/c1024-baseline/artifacts/profile_export_raw.jsonl'
ARCHIVE = BASE / 'evidence-archives/online-epochs-space-v2/17-baseline-4524353fa589-profile_export_raw.jsonl.gz'
ARCHIVE_SHA = '7b2d383280acac95ad6e8bb90b19fb6ae4d665ee71600c90855a79a453299d2a'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def required_files():
    return [HERE / 'AUTHORIZATION.json', HERE / 'audit-identity.json',
            HERE / 'audit-runner-verify.json', HERE / 'archive17/completion.json',
            HERE / 'control.py', HERE / 'launch_owned.py',
            FROZEN / 'runner/plan.json', FROZEN / 'preparation-readiness.json',
            BASE / 'c32-online-epochs-abba-20261106/adjudication/freeze-v2.json']


def build_binding():
    """Return the immutable binding for the root to save with exclusive creation."""
    if BINDING.exists():
        raise FileExistsError(BINDING)
    return dict(schema='online_epochs_resume17_execution_binding_v1', passed=True,
                scope=SCOPE, authorization_count=17, only_frozen_receipt_paths_redirected=True,
                original_plan_sha256=identity(FROZEN / 'runner/plan.json')['sha256'],
                artifacts=[identity(path) for path in required_files()],
                at_utc=datetime.now(timezone.utc).isoformat())


def validate_binding():
    binding = read(BINDING)
    if (not binding.get('passed') or binding.get('scope') != SCOPE or binding.get('authorization_count') != 17
            or binding.get('only_frozen_receipt_paths_redirected') is not True):
        raise RuntimeError('Exact resume17 execution binding required')
    records = binding['artifacts']
    if {Path(row['path']).resolve() for row in records} != {p.resolve() for p in required_files()} or len(records) != len(required_files()):
        raise RuntimeError('Execution binding artifact set differs')
    for row in records:
        if identity(row['path']) != row:
            raise RuntimeError('Execution binding artifact changed: ' + row['path'])
    if identity(FROZEN / 'runner/plan.json')['sha256'] != binding.get('original_plan_sha256'):
        raise RuntimeError('Frozen plan changed')
    if read(HERE / 'audit-identity.json').get('passed') is not True:
        raise RuntimeError('Independent identity audit did not pass')
    if read(HERE / 'audit-runner-verify.json').get('passed') is not True:
        raise RuntimeError('Independent frozen runner verification did not pass')
    completion = read(HERE / 'archive17/completion.json')
    if (completion.get('passed') is not True or completion.get('original_removed') is not True
            or completion.get('source_absent') is not True or completion.get('source') != str(SOURCE)
            or completion.get('roundtrip_bytes') != 118631831
            or completion.get('roundtrip_sha256') != '4524353fa589e65ab2d342496e3d0f98601bc03f5c427d0c07ffab17aaf9499c'
            or completion.get('protected_evidence_unchanged') is not True):
        raise RuntimeError('Archive17 completion did not pass')
    if SOURCE.exists():
        raise RuntimeError('Authorized original has not been removed after verification')
    archive = identity(ARCHIVE)
    if archive['bytes'] != 7309708 or archive['sha256'] != ARCHIVE_SHA:
        raise RuntimeError('Archive17 identity changed')
    if completion.get('archive') != archive:
        raise RuntimeError('Archive17 completion mapping differs')
    return binding


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def frozen_runner():
    module = load('_resume17_frozen_runner', FROZEN / 'runner/run.py')
    # The frozen code, scope, plan, physical campaign and all resource gates stay intact.
    module.ADMISSION = HERE / 'resource-admission.json'
    module.RESERVATION = HERE / 'group-reservation.json'
    return module


def admission():
    module = load('_resume17_frozen_formal_admission', FROZEN / 'control/formal_admission.py')
    outputs = {FROZEN / 'post-diagnostic-stock.json': HERE / 'post-archive17-stock.json',
               FROZEN / 'resource-admission.json': HERE / 'resource-admission.json'}
    for target in outputs.values():
        if target.exists():
            raise FileExistsError('Consumed admission is never repeated: ' + str(target))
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
