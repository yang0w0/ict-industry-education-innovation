"""Stop only the active trial's load generator after a measured violation."""

from datetime import datetime
from hashlib import file_digest
import json
import os
from pathlib import Path
import signal
import sys
import time


def read(path):
    return json.loads(path.read_bytes())


def children(pid):
    return [int(child) for child in Path(f'/proc/{pid}/task/{pid}/children').read_text().split()]


def argv(pid):
    return Path(f'/proc/{pid}/cmdline').read_bytes().rstrip(b'\0').decode().split('\0')


def owns_profile(pid,folder,command):
    args = argv(pid)
    if args[-len(command):] == command:
        return True
    # AIPerf renames its profile controller after starting.
    proc = Path(f'/proc/{pid}')
    return (args == ['aiperf system_controller'] and
            (proc/'cwd').resolve(strict=True) == folder.parent and
            (proc/'fd'/'1').resolve(strict=True) == folder/'aiperf.log')

def process_start(pid):
    stat = Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
    return stat[19]


def main(scope):
    assert scope == Path('/dev/shm/routecache-decision50-6edb-serial-index600-r2')
    execution = read(scope/'execution.safe.json')
    assert execution['status'] == 'running' and execution['serial_index'] is True
    job, = execution['arms']
    assert job['arm'] == 'G' and job['seconds'] == 600 and job['concurrency'] == 64 and job['phase'] == 'measure'
    folder = (scope/'work'/job['folder']).resolve(strict=True)
    assert folder.is_relative_to(scope)
    receipt = read(folder/'receipt.json')
    command = receipt['command']
    assert 'finished' not in receipt and 'profile' in command and str(folder/'aiperf') in command
    representative, seen = None, 0
    with (folder/'gateway.log').open(encoding='utf-8') as stream:
        for line in stream:
            if not line.startswith('{'):
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                break
            if row.get('msg') != 'request' or row.get('semantic_decision_complete') is not True:
                continue
            stamp = datetime.fromisoformat(row['ts']).timestamp()
            if stamp <= receipt['started']+1 or stamp >= time.time()+1:
                continue
            duration = row.get('semantic_decision_from_ingress_ns')
            if type(duration) is not int:
                continue
            seen += 1
            if duration > 50_000_000:
                representative = {'n_observed_before_stop':seen,'decision_ns':duration,
                                  'reason':row.get('semantic_reason'),'request_id':row.get('request_id'),
                                  'detail':row.get('semantic_observation'),'elapsed_s':stamp-receipt['started']}
                break
    if representative is None:
        print(f'NO_DEADLINE_VIOLATION among {seen} completed measured rows')
        return

    launch = int((scope/'trial.pid').read_text())
    trial, = children(launch)
    assert any(a.endswith('/serial-index-r2/accept_decision50.py') for a in argv(trial))
    # The runner started AIPerf directly. Match its entire frozen command
    # and use a Linux process descriptor to avoid signaling a reused PID.
    load, = [pid for pid in children(trial) if owns_profile(pid,folder,command)]
    started = process_start(load)
    fd = os.pidfd_open(load) if hasattr(os,'pidfd_open') and hasattr(signal,'pidfd_send_signal') else None
    try:
        assert owns_profile(load,folder,command)
        assert 'finished' not in read(folder/'receipt.json')
        target = scope/'early-stop.safe.json'
        with target.open('x',encoding='utf-8') as out:
            json.dump({**representative,'load_pid':load,'proof':'true decision over 50 ms'},out,indent=2)
        if fd is None:
            assert load in children(trial) and process_start(load) == started and owns_profile(load,folder,command)
            os.kill(load,signal.SIGINT)
        else:
            signal.pidfd_send_signal(fd,signal.SIGINT)
        with target.open('rb') as out:
            print('STOP_SENT',load,representative['decision_ns'],file_digest(out,'sha256').hexdigest())
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
