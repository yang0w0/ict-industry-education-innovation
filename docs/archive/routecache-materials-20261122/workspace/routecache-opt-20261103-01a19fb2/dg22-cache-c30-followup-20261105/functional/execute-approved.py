"""User-authorized functional stage: fresh gates, one charge, owned execution."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import psutil

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(BASE))
import bench
from helpers import save, sha


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def main():
    spec = importlib.util.spec_from_file_location('root_parser_function_bootstrap', HERE/'bootstrap.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    plan = module.verify()
    if module.LIVE.exists():
        raise RuntimeError('An activated functional attempt already exists; preserve it')
    admission_root = HERE/'root-admission-01'
    if admission_root.exists():
        raise FileExistsError('Preserve previous admission; choose an independently reviewed revision')
    admission_root.mkdir()
    with bench.dispatch_guard(module.SCOPE):
        owner_path = BASE/'dispatch-owner.json'
        owner = read(owner_path)
        assert owner['pid'] == os.getpid() and owner['state'] == 'active'
        owner['create_time'] = psutil.Process().create_time()
        save(owner_path, owner)
        module.preflight(admission_root)
        module.verify()
        charged = bench.charged()
        reservation = {'scope': module.SCOPE, 'charged_before': charged, 'new_reserved_seconds': 1500,
            'protected_seconds': 14640, 'C64_pending_seconds': 1000, 'same_reservation_promised_twice': False,
            'plan_sha256': sha(module.PLAN), 'resource_admission': str(admission_root/'resource-admission.json')}
        assert charged+1500+14640+1000 <= 86400
        save(admission_root/'budget-reservation.json', reservation)
        bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION', phase=module.SCOPE, path=str(module.LIVE),
            charged_seconds=1500, charged_total_seconds=charged+1500,
            functional_only=True, rule='One original/patched C1 functionality phase1490s outer+10s; keep all failures; no native performance claim')
        admission = {'scope': module.SCOPE, 'root_admitted': True, 'user_authorized': True,
            'plan_sha256': sha(module.PLAN), 'charge_ceiling_seconds': 1500,
            'charged_before': charged, 'charged_total_after_charge': charged+1500, 'owner_pid': os.getpid(),
            'owner_create_time': owner['create_time'], 'executor_sha256': sha(Path(__file__)),
            'resource_admission': str(admission_root/'resource-admission.json'),
            'resource_admission_sha256': sha(admission_root/'resource-admission.json')}
        admission_path = admission_root/'activation-admission.json'
        save(admission_path, admission)
        state, failure = 'failed', None
        try:
            result = module.execute(admission_path, os.getpid())
            state = result['state']
            print(json.dumps({'state': state, 'variants': [
                {'variant': v['variant'], 'counts': v['summary']['counts'], 'actual_Mock_delta': v['mock_delta']}
                for v in result['variants']], 'charged_total_seconds': bench.charged()}), flush=True)
        except BaseException as error:
            failure = repr(error)
            raise
        finally:
            bench.event(event='PHASE_CLOSED', phase=module.SCOPE, path=str(module.LIVE), state=state, failure=failure)


if __name__ == '__main__':
    main()
