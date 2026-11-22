"""Exercise the actual owned fixture, independent HTTP auth probes and original run-all."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
from round_runtime import HERE, LEDGER, hc, runtime

REPO = Path(hc.read(LEDGER.parent/'source-seal-r005/receipt.json')['repo'])
OUT = HERE/'run-all-01'
sys.path.insert(0, str(REPO/'tests/tail-opt'))
import run_all_isolated as fixture

owned = []
records = []
original_spawn = fixture.base.spawn
original_run = subprocess.run


def spawn(command, log_path, env):
    proc = original_spawn(command, log_path, env)
    owned.append(proc)
    records.append(dict(pid=proc.pid, command=command, started_unix=time.time()))
    return proc


def full_suite(command, **kwargs):
    if not any(str(x).endswith('tests/run-all.ps1') or str(x).endswith('tests\\run-all.ps1') for x in command):
        return original_run(command, **kwargs)
    env = dict(kwargs['env'])
    text = (OUT/'gateway.yaml').read_text('utf-8')
    assert env['GATEWAY_ADMIN_KEY'] != env['GATEWAY_KEY']
    assert f"  admin_api_keys: [{env['GATEWAY_ADMIN_KEY']}]" in text
    assert not re.search(r'(?mi)^\s*allow_admin_with_api_key:\s*true\b', text)
    probes = []
    for endpoint in ['/debug/affinity', '/debug/ratelimit']:
        for role, key, expected in [('business', env['GATEWAY_KEY'], 403), ('admin', env['GATEWAY_ADMIN_KEY'], 200), ('missing', None, 401), ('wrong', 'sk-test-wrong-local-only', 403)]:
            headers = {'Authorization': 'Bearer '+key} if key else {}
            request = urllib.request.Request(env['GATEWAY_BASE']+endpoint, headers=headers)
            try:
                response = urllib.request.urlopen(request, timeout=10)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                body = response.read()
                payload = json.loads(body)
                code = payload.get('error', {}).get('code')
                probes.append(dict(endpoint=endpoint, credential_role=role, status=response.status, expected_status=expected,
                    error_code=code, passed=response.status==expected and (role!='business' or code=='admin_forbidden'),
                    response=payload, completed_unix=time.time()))
    auth = dict(schema='c64-r007-independent-admin-auth-v1', status='PASS' if all(p['passed'] for p in probes) else 'FAIL',
        probes=probes, configuration_sha256=hc.sha(OUT/'gateway.yaml'), separate_keys=True,
        production_admin_fallback_enabled=False, test_assertions_modified=False, performance_evidence=False)
    hc.write_new(OUT/'admin-auth-check.json', auth)
    assert auth['status']=='PASS', 'Independent HTTP authentication matrix failed; full suite not started'
    env['C64_R007_RUNALL_OUTPUT'] = str(OUT)
    kwargs['env'] = env
    actual = [command[0], '-NoProfile', '-File', str(HERE/'capture_runall.ps1')]
    hc.write_new(OUT/'entry-command.json', dict(original=command, capture_wrapper=actual, runall_sha256=hc.sha(REPO/'tests/run-all.ps1')))
    proc = subprocess.Popen(actual, **kwargs)
    owned.append(proc)
    records.append(dict(pid=proc.pid, command=actual, started_unix=time.time()))
    return subprocess.CompletedProcess(command, proc.wait(timeout=600))


def main():
    started = time.time()
    code = 1
    error = None
    fixture.base.spawn = spawn
    fixture.subprocess.run = full_suite
    sys.argv = [str(REPO/'tests/tail-opt/run_all_isolated.py'), '--binaries', str(HERE/'regression-bin'), '--out', str(OUT)]
    with runtime('m16-runall-01'):
        try:
            fixture.main()
        except SystemExit as exc:
            code = int(exc.code or 0)
        except BaseException as exc:
            error = repr(exc)
            raise
        finally:
            for proc in reversed(owned):
                if proc.poll() is None:
                    original_run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                proc.wait(timeout=10)
            for record, proc in zip(records, owned):
                record.update(exit_code=proc.returncode, observed_exited=True)
            result = dict(schema='c64-r007-m16-runtime-v1', status='PASS' if code==0 and error is None else 'FAIL',
                exit_code=code, error=error, elapsed_seconds=time.time()-started, processes=records,
                unobserved_descendant_full_lifecycle='UNKNOWN', full_host_cpu_exclusivity_claim=False,
                original_fixture_executed=True, original_full_runall_executed=(OUT/'entry-command.json').exists(),
                gateway_binary_sha256=hc.sha(HERE/'regression-bin/gateway.exe'), fixture_sha256=hc.sha(REPO/'tests/tail-opt/run_all_isolated.py'),
                runall_sha256=hc.sha(REPO/'tests/run-all.ps1'), execution_policy_changed=False,
                production_source_changed=False, performance_evidence=False, task_complete=False)
            hc.write_new(HERE/'m16-runtime-result.json', result)
    print(json.dumps(dict(status=result['status'], exit_code=code, elapsed_seconds=result['elapsed_seconds'], roots_observed_exited=len(records))), flush=True)
    raise SystemExit(code)


if __name__=='__main__':
    main()
