"""At most two development bundles; never invokes formal scans or services."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, ast, difflib, hashlib, importlib.util, json, os, shutil, sys, time, traceback, unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OLD = BASE / 'c32-observation-contract2-20261106'
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(HERE))
DELIVERY_CAP = 64 * 1024**2
CASE_CAP = 16 * 1024**2
TERMINAL_RESERVE = 128 * 1024


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def total_bytes():
    total = 0
    def denied(error):
        raise error
    for directory, dirs, names in os.walk(HERE, followlinks=False, onerror=denied):
        dirs[:] = [n for n in dirs if not os.lstat(Path(directory) / n).st_file_attributes & 1024]
        for name in names:
            total += os.lstat(Path(directory) / name).st_size
    return total


def save(path, value):
    raw = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf8')
    if total_bytes() + len(raw) > DELIVERY_CAP:
        raise RuntimeError('Delivery capacity exhausted; stop without bypass evidence')
    with Path(path).open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def verify_preserved():
    previous = read(HERE / 'preserved-before.json')
    for row in previous['previous_evidence'] + previous['production'] + [previous['ledger']]:
        if identity(row['path']) != row:
            raise RuntimeError('Preserved input drift: ' + row['path'])
    return previous['ledger']


def source_paths():
    return sorted([*HERE.glob('*.py'), *(HERE / 'runner').glob('*.py'),
                   *(HERE / 'archive6').glob('*.py'), HERE / 'AUTHORIZATION.json',
                   HERE / 'preserved-before.json'], key=str)


def baseline_names():
    result = {}
    paths = ('test_offline.py', 'archive6/test_archive6.py', 'test_coverage_watch.py',
             'test_diagnostic.py', 'test_formal_source.py', 'test_formal_logs.py')
    for name in paths:
        tree = ast.parse((OLD / name).read_text(encoding='utf8'))
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                for method in node.body:
                    if isinstance(method, ast.FunctionDef) and method.name.startswith('test_'):
                        if method.name in result:
                            raise RuntimeError('Ambiguous baseline method')
                        result[method.name] = name + ':' + method.name
    for name in ('test_parent_replaced_during_second_scan_cannot_return_complete',
                 'test_retry_parent_is_checked_after_complete_log_before_return',
                 'test_historical_root_mixed_with_eligible_errors_is_fatal',
                 'test_shared_deadline_stops_actual_scan_without_complete_return'):
        result[name] = 'test_v3_engine_regression.py:' + name
    if len(result) != 54:
        raise RuntimeError('Original54 baseline denominator changed')
    return result


def flatten(suite):
    for value in suite:
        if isinstance(value, unittest.TestSuite):
            yield from flatten(value)
        else:
            yield value


class BudgetStop(RuntimeError):
    fatal_evidence = True


class CaseResult(unittest.TextTestResult):
    def preserve_exception(self, test, err):
        error = err[1]
        if not any(hasattr(error, name) for name in ('reason','attempts','last_snapshot')):
            return
        if getattr(error, '_offline_evidence_saved', False):
            return
        from failure_evidence import capture_failure, EvidencePersistenceError
        try:
            proof = capture_failure(error, self.round_dir/'evidence'/('unexpected-'+test._testMethodName),
                budget_root=HERE, context=dict(test=test.id(), unexpected_case_exception=True))
            self.rows[test.id()]['unexpected_failure_evidence'] = proof
            error._offline_evidence_saved = True
        except EvidencePersistenceError as persistence_error:
            self.rows[test.id()]['unexpected_failure_evidence_write_error'] = persistence_error.record
            self.fatal_evidence_error = repr(persistence_error)
            self.stop()

    def startTest(self, test):
        if total_bytes() + CASE_CAP + TERMINAL_RESERVE > DELIVERY_CAP:
            raise BudgetStop('Insufficient total delivery budget for one bounded case and terminal receipt')
        self.rows[test.id()]['status'] = 'RUNNING'
        super().startTest(test)

    def addSuccess(self, test):
        self.rows[test.id()]['status'] = 'PASS'
        super().addSuccess(test)

    def addFailure(self, test, err):
        self.rows[test.id()].update(status='FAIL', traceback=self._exc_info_to_string(err, test))
        super().addFailure(test, err)

    def addError(self, test, err):
        self.preserve_exception(test, err)
        self.rows[test.id()].update(status='FAIL', traceback=self._exc_info_to_string(err, test))
        if getattr(err[1], 'fatal_evidence', False):
            self.fatal_evidence_error = repr(err[1])
            self.stop()
        super().addError(test, err)

    def addSkip(self, test, reason):
        self.rows[test.id()].update(status='NOT_RUN', reason=reason)
        super().addSkip(test, reason)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.preserve_exception(test, err)
            self.rows[test.id()].update(status='FAIL', traceback=self._exc_info_to_string(err, test))
            if getattr(err[1], 'fatal_evidence', False):
                self.fatal_evidence_error = repr(err[1])
                self.stop()
        super().addSubTest(test, subtest, err)

    def stopTest(self, test):
        if total_bytes() + TERMINAL_RESERVE > DELIVERY_CAP:
            self.fatal_evidence_error = 'Delivery evidence capacity exhausted'
            self.stop()
        super().stopTest(test)


def run(number):
    authorization = read(HERE / 'AUTHORIZATION.json')
    if number not in (1, 2) or authorization['allowed_development_rounds'] != 2:
        raise RuntimeError('Exactly two development rounds are authorized at most')
    round_dir = HERE / 'rounds' / f'r{number:02d}'
    if round_dir.exists():
        raise FileExistsError('Never overwrite or rerun a development round')
    if number == 2:
        prior = read(HERE / 'rounds/r01/bundle-result.json')
        if prior['passed'] or prior.get('fatal_evidence_error'):
            raise RuntimeError('Round2 requires a repairable recorded Round1 failure')
    ledger = verify_preserved()
    round_dir.mkdir(parents=True)
    snapshots = round_dir / 'sources'
    snapshots.mkdir()
    source_rows, patches = [], []
    for path in source_paths():
        if total_bytes() + path.stat().st_size + CASE_CAP + TERMINAL_RESERVE > DELIVERY_CAP:
            raise BudgetStop('Source snapshot exceeds bounded delivery budget before write')
        relative = path.relative_to(HERE)
        target = snapshots / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        active, snapshot = identity(path), identity(target)
        if (active['bytes'], active['sha256']) != (snapshot['bytes'], snapshot['sha256']):
            raise RuntimeError('Source copy differs from active source')
        source_rows.append(dict(active=active, snapshot=snapshot))
        previous = OLD / relative
        before = previous.read_text(encoding='utf8').splitlines(True) if previous.is_file() else []
        patches.extend(difflib.unified_diff(before, path.read_text(encoding='utf8').splitlines(True),
                                          fromfile=str(previous), tofile=str(path), n=3))
    patch = ''.join(patches).encode('utf8')
    if total_bytes() + len(patch) + CASE_CAP + TERMINAL_RESERVE > DELIVERY_CAP:
        raise BudgetStop('Source snapshots/diff exceed bounded delivery budget')
    with (round_dir / 'source.patch').open('xb') as stream:
        stream.write(patch); stream.flush(); os.fsync(stream.fileno())
    save(round_dir / 'source-freeze.json', dict(development_round=number, artifacts=source_rows,
         ledger_before=ledger, authorization=identity(HERE / 'AUTHORIZATION.json')))
    spec = importlib.util.spec_from_file_location('_offline_development_bundle', HERE / 'test_offline.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    suite = module.build_suite(round_dir)
    cases = list(flatten(suite))
    baseline = baseline_names()
    if {t._testMethodName for t in cases} & set(baseline) != set(baseline):
        raise RuntimeError('Related bundle omitted original baseline cases')
    rows = {t.id(): dict(test=t.id(), method=t._testMethodName,
            baseline_case=baseline.get(t._testMethodName), status='NOT_RUN') for t in cases}
    if len(rows) != len(cases):
        raise RuntimeError('Duplicate cases would corrupt denominator')
    mapped = [row['baseline_case'] for row in rows.values() if row['baseline_case'] is not None]
    if len(mapped) != 54 or len(set(mapped)) != 54:
        raise RuntimeError('Original54 baseline cases must each occur exactly once')
    save(round_dir / 'STARTED.json', dict(development_round=number, planned_tests=len(cases),
         baseline_tests=54, additional_tests=len(cases)-54, source_freeze=identity(round_dir/'source-freeze.json'),
         at_utc=datetime.now(timezone.utc).isoformat(), no_services_or_load=True))
    result = None
    started = time.monotonic()
    fatal = None
    framework_failure = None
    with (round_dir / 'bundle.log').open('x', encoding='utf8') as log:
        def result_factory(*args, **kwargs):
            nonlocal result
            result = CaseResult(*args, **kwargs)
            result.rows = rows
            result.round_dir = round_dir
            result.fatal_evidence_error = None
            return result
        try:
            unittest.TextTestRunner(stream=log, verbosity=2, failfast=False,
                                    resultclass=result_factory).run(suite)
        except BaseException as error:
            if getattr(error, 'fatal_evidence', False):
                fatal = repr(error)
            else:
                framework_failure = repr(error)
            log.write(traceback.format_exc())
        log.flush(); os.fsync(log.fileno())
    ledger_after = verify_preserved()
    for row in source_rows:
        if identity(row['active']['path']) != row['active']:
            fatal = 'Source drift during development round'
    for row in rows.values():
        if row['status'] == 'RUNNING':
            row.update(status='NOT_RUN', reason='Aborted before test outcome')
    counts = {status: sum(r['status'] == status for r in rows.values()) for status in ('PASS','FAIL','NOT_RUN')}
    fatal = fatal or getattr(result, 'fatal_evidence_error', None)
    passed = not fatal and not framework_failure and counts['PASS'] == len(cases) and result.wasSuccessful() and ledger_after == ledger
    receipt = dict(passed=passed, development_round=number, planned_tests=len(cases),
        tests_run=result.testsRun if result else 0, baseline_tests=54, additional_tests=len(cases)-54,
        counts=counts, cases=list(rows.values()), elapsed_seconds=time.monotonic()-started,
        fatal_evidence_error=fatal, framework_failure=framework_failure, observations=module.OBSERVATIONS,
        source_freeze=identity(round_dir/'source-freeze.json'), source_diff=identity(round_dir/'source.patch'),
        ledger_before=ledger, ledger_after=ledger_after, delivery_observed_bytes_before_receipt=total_bytes(),
        services_started=0, full_original_root_scans=0, new_charge_seconds=0, new_reserved_seconds=0)
    try:
        save(round_dir / 'bundle-result.json', receipt)
    except BaseException as error:
        emergency = dict(passed=False, development_round=number,
            fatal_evidence_error=repr(error), actual_full_receipt_saved=False,
            planned_tests=len(cases), tests_run=result.testsRun if result else 0,
            counts=counts, cases=[{k:v for k,v in row.items() if k != 'traceback'} for row in rows.values()],
            source_freeze=identity(round_dir/'source-freeze.json'),
            evidence_state='Full result write failed; snapshots are not reconstructed',
            new_charge_seconds=0, new_reserved_seconds=0)
        save(round_dir / 'bundle-save-failure.json', emergency)
        raise
    print(json.dumps(dict(passed=passed, development_round=number, counts=counts,
                          result=identity(round_dir/'bundle-result.json'), fatal_evidence_error=fatal)))
    return 0 if passed else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--round', type=int, choices=(1,2), required=True)
    number = parser.parse_args().round
    try:
        code = run(number)
    except Exception as error:
        folder = HERE/'rounds'/f'r{number:02d}'
        if not folder.exists() or (folder/'bundle-result.json').exists() or (folder/'bundle-save-failure.json').exists():
            raise
        names = baseline_names()
        for filename in ('test_failure_evidence.py','test_fullscope_adapter.py'):
            tree = ast.parse((HERE/filename).read_text(encoding='utf8'))
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    for method in node.body:
                        if isinstance(method, ast.FunctionDef) and method.name.startswith('test_'):
                            names.setdefault(method.name, None)
        fatal = repr(error) if getattr(error, 'fatal_evidence', False) or 'Preserved input drift' in str(error) else None
        save(folder/'bundle-result.json', dict(passed=False, development_round=number,
            tests_run=0, planned_tests=len(names), baseline_tests=54, additional_tests=len(names)-54,
            counts=dict(PASS=0,FAIL=0,NOT_RUN=len(names)), fatal_evidence_error=fatal,
            framework_failure=repr(error), traceback=traceback.format_exc(),
            cases=[dict(method=n,baseline_case=b,status='NOT_RUN') for n,b in names.items()],
            new_charge_seconds=0,new_reserved_seconds=0))
        print(json.dumps(dict(passed=False,development_round=number,framework_failure=repr(error),
                              result=identity(folder/'bundle-result.json'))))
        code = 2
    raise SystemExit(code)
