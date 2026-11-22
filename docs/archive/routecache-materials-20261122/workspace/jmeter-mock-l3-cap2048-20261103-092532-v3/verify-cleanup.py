"""Read-only verification of this campaign's owned processes and listener ports."""
import datetime as dt
import json
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent
events = [json.loads(line) for line in (ROOT / 'native-stack/lifecycle.jsonl').read_text(encoding='utf-8').splitlines()]
owned = []
for event in events:
    if event.get('event') == 'PROCESS_STARTED':
        owned.append({'kind': 'native', 'pid': event['pid'], 'create_time': event['create_time'], 'name': event['name']})
for path in sorted((ROOT / 'batches').glob('*/jmeter-process.json')):
    event = json.loads(path.read_text(encoding='utf-8'))
    owned.append({'kind': 'jmeter', 'pid': event['pid'], 'create_time': dt.datetime.fromisoformat(event['created_at_utc']).timestamp(), 'name': event['case']})
for record in owned:
    try:
        process = psutil.Process(record['pid'])
        record['observed_create_time'] = process.create_time()
        tolerance = 0.01 if record['kind'] == 'native' else 3
        record['state'] = 'owned_alive' if abs(record['observed_create_time'] - record['create_time']) < tolerance else 'pid_reused_by_different_process'
    except psutil.NoSuchProcess:
        record['state'] = 'exited'
    except psutil.Error as error:
        record.update(state='unknown', error=repr(error))
ports = sorted({int(port) for event in events if event.get('event') == 'PROCESS_PREPARED' for port in event.get('ports', {}).values()})
listeners = [{'port': conn.laddr.port, 'pid': conn.pid, 'address': conn.laddr.ip} for conn in psutil.net_connections(kind='tcp') if conn.status == psutil.CONN_LISTEN and conn.laddr.port in ports]
closures = [event for event in events if event.get('event') in ('STACK_CLOSED', 'STACK_CLOSE_INCOMPLETE')]
stops = [event for event in events if event.get('event') == 'PROCESS_STOPPED']
receipt = {
    'schema': 'routecache_jmeter_cleanup_verification_v1',
    'verified_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
    'read_only_verification': True,
    'native_processes': sum(record['kind'] == 'native' for record in owned),
    'jmeter_processes': sum(record['kind'] == 'jmeter' for record in owned),
    'processes': owned,
    'owned_listener_ports': ports,
    'current_listeners_on_those_ports': listeners,
    'stack_closure_event': closures[-1] if closures else None,
    'forced_stops': [event for event in stops if event.get('forced')],
    'semantic_drained': 'unverified; terminal accounting and process exit are separate evidence',
    'verified': bool(closures and closures[-1]['event'] == 'STACK_CLOSED') and all(record['state'] in ('exited', 'pid_reused_by_different_process') for record in owned) and not listeners,
}
target = ROOT / 'audit/cleanup-verification.json'
target.parent.mkdir(exist_ok=True)
with target.open('x', encoding='utf-8') as stream:
    json.dump(receipt, stream, ensure_ascii=False, indent=2)
print(json.dumps({key: receipt[key] for key in ('verified', 'native_processes', 'jmeter_processes', 'current_listeners_on_those_ports', 'forced_stops')}, ensure_ascii=False))
raise SystemExit(0 if receipt['verified'] else 1)
