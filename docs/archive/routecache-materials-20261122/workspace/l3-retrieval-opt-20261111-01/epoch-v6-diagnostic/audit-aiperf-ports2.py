"""Offline audit only: installed AIPerf environment/config; no services or HTTP."""
import datetime as dt
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path

OUT=Path(__file__).resolve().parents[1]
BASE=43000
RANGE=5000
os.environ['AIPERF_SERVICE_WINDOWS_TCP_BASE_PORT']=str(BASE)
os.environ['AIPERF_SERVICE_WINDOWS_TCP_PORT_RANGE']=str(RANGE)
from aiperf.common.environment import Environment
from aiperf.config.comm.ipc import ZMQIPCConfig, build_socket_address

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))

assert Environment.SERVICE.WINDOWS_TCP_BASE_PORT==BASE
assert Environment.SERVICE.WINDOWS_TCP_PORT_RANGE==RANGE
assert BASE+RANGE-1==47999
configs={}
for face in ('baseline','gateway'):
    config=ZMQIPCConfig(path=OUT/'aiperf-final-v6-diagnostic-ports2'/face/'temp'/'offline-not-created'/'aiperf')
    pairs=config._addresses_with_salt(config._collision_salt)
    ports=[int(address.rsplit(':',1)[1]) for _,address in pairs]
    assert len(ports)==len(set(ports))
    assert all(BASE<=port<BASE+RANGE for port in ports)
    assert set(ports).isdisjoint({28090,29111,29112,29113,29114})
    configs[face]=dict(collision_salt=config._collision_salt,endpoints=dict(pairs),all_in_control_window=True,unique=True,
        scope='Synthetic fixed path for offline derivation only; live mkdtemp salt yields different addresses within same window.')
failed=OUT/'aiperf-final-v6-diagnostic-01';arm=failed/'baseline'
receipt=read(arm/'receipt.json')
samples=[json.loads(line) for line in (arm/'telemetry.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
zero=all(node[key]==0 for sample in samples for node in sample['nodes'] for key in ('completed','failed','inflight','rejected','waiting','decoding_tokens'))
assert samples and zero
log=(arm/'aiperf-console.log').read_text(encoding='utf-8')
assert "Address in use (addr='tcp://127.0.0.1:29113')" in log
gatewaylog=(arm/'instance/gateway.log').read_text(encoding='utf-8')
assert '"msg":"access"' not in gatewaylog and '/v1/chat/completions' not in gatewaylog
closed={name:read(arm/name) for name in ['aiperf-closed.json','instance/closed.json']+[f'mock-{i}-closed.json' for i in range(1,5)]}
assert all(value['exit_code']==0 and value['forced'] is False for value in closed.values())
assert not (arm/'aiperf/profile_export_aiperf.json').exists() and not (failed/'gateway').exists()
import aiperf.common.environment as environment_module
import aiperf.config.comm.ipc as ipc_module
sources=[Path(environment_module.__file__),Path(ipc_module.__file__)]
evidence=[failed/'execution.json',arm/'receipt.json',arm/'aiperf-console.log',arm/'telemetry.jsonl',arm/'instance/gateway.log']+[arm/name for name in closed]
command=['python','aiperf_v6.py','--selection','epoch-v6-diagnostic/selected-profile.json',
    '--collection','opt_n11000_v4_hnsw32','--positive-queries','final-v6-diagnostic-positive-queries.jsonl',
    '--output','aiperf-final-v6-diagnostic-ports2','--run']
result=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),all_checks_pass=True,
    HTTP_requests=0,benchmark_services_started=0,Go_processes=0,
    installed_version=importlib.metadata.version('aiperf'),
    control_environment={key:os.environ[key] for key in ('AIPERF_SERVICE_WINDOWS_TCP_BASE_PORT','AIPERF_SERVICE_WINDOWS_TCP_PORT_RANGE')},
    control_window_inclusive=[BASE,BASE+RANGE-1],os_ephemeral_window_starts_at=49152,
    primary_source_sha256={str(p):sha(p) for p in sources},offline_configs=configs,
    failed_attempt=dict(state=receipt['state'],initialization_error='ZMQ XSUB bind 29113 collides with owned mock-3 HTTP',
        telemetry_samples=len(samples),all_sampled_Mock_business_counters_zero=zero,gateway_access_business_events=0,
        zero_business_requests_supported=True,profile_export_missing=True,gateway_arm_not_started=True,
        all_owned_close_receipts_clean=True,closed=closed,
        caveat='AIPerf exit0 alone did not imply success; startup lifecycle failed before profiling. No completed export.'),
    failed_evidence_sha256={str(p.relative_to(OUT)):sha(p) for p in evidence},
    unchanged_locked_runner_sha256={name:sha(OUT/name) for name in ('aiperf_compare.py','aiperf_v6.py','harness_v6.py','measure_diagnostic_v6.py')},
    unchanged_inputs_sha256={name:sha(OUT/name) for name in ('epoch-v6-diagnostic/selected-profile.json','final-v6-diagnostic-positive-queries.jsonl')},
    command=command,
    scope='Only inherited Windows IPC-fallback control-port window changes. HTTP model endpoints, C64,60s,50/50 workload,all2000-positive pool and all checks remain original. Root alone runs amended attempt.')
destination=OUT/'epoch-v6-diagnostic/aiperf-ports2-static-review.json'
with destination.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
print(json.dumps(dict(all_checks_pass=True,installed_version=result['installed_version'],window=result['control_window_inclusive'],
    endpoints_per_arm={face:len(value['endpoints']) for face,value in configs.items()},HTTP_requests=0,zero_prior_business_requests=True,
    audit_sha256=sha(Path(__file__)),receipt_sha256=sha(destination))))
