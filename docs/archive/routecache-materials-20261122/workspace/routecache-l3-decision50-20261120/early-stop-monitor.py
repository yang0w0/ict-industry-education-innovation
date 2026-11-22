"""Watch measured decision clocks of this trial's live gateway."""

from datetime import datetime
from collections import deque
import json
import os
from pathlib import Path
import signal
import subprocess
import time


class ProfileStopped(RuntimeError):
    pass


class HostTiming:
    def __init__(self):
        self.samples = deque(maxlen=320)
        self.gc = deque(maxlen=35)
        self.path = Path('/sys/fs/cgroup/cpu.stat')
        self.enabled = os.environ.get('RC_DECISION_HOST_TIMING') == '1' and self.path.is_file()

    def sample(self):
        if self.enabled:
            values = {k:int(v) for k,v in (line.split() for line in self.path.read_text().splitlines())}
            self.samples.append({'unix_ns':time.time_ns(), **values})

    def capture(self, line):
        if self.enabled and line.startswith('gc ') and ' ms clock,' in line:
            self.gc.append({'seen_unix_ns':time.time_ns(),'event':line.strip()})

    def evidence(self, stamp):
        if not self.enabled:
            return {}
        self.sample()
        return {'host_timing':{'request_log_timestamp':stamp,'cpu':list(self.samples),'gc':list(self.gc)}}


def first_violation(log,started,host):
    while True:
        position = log.tell()
        line = log.readline()
        if not line.endswith('\n'):
            log.seek(position)
            return None
        if not line.startswith('{'):
            host.capture(line)
            continue
        row = json.loads(line)
        if row.get('msg') != 'request' or type(row.get('semantic_decision_from_ingress_ns')) is not int:
            continue
        timestamp = datetime.fromisoformat(row['ts']).timestamp()
        if timestamp < started:
            continue
        duration = row['semantic_decision_from_ingress_ns']
        complete = row.get('semantic_decision_complete') is True
        if duration > 50_000_000 or not complete:
            return {'elapsed_s':timestamp-started,'decision_ns':duration,
                    'decision_complete':complete,'semantic_reason':row.get('semantic_reason'),
                    'observation':row.get('semantic_observation'),'request_id':row.get('request_id'),
                    **host.evidence(row['ts'])}


def profile(command,*,folder,receipt,cwd,env,stdout,stderr,timeout,check):
    assert check is False and str(folder/'aiperf') in command
    host = HostTiming()
    with (folder/'gateway.log').open(encoding='utf-8') as gateway:
        gateway.seek(0,2)
        with subprocess.Popen(command,cwd=cwd,env=env,stdout=stdout,stderr=stderr) as load:
            deadline = time.monotonic()+timeout
            try:
                while load.poll() is None:
                    host.sample()
                    failure = first_violation(gateway,receipt['started'],host)
                    if failure:
                        with (folder/'early-stop.safe.json').open('x',encoding='utf-8') as target:
                            json.dump({**failure,'load_pid':load.pid},target,indent=2)
                        print('EARLY_STOP',json.dumps({k:v for k,v in failure.items() if k != 'host_timing'},
                                                    separators=(',',':')),flush=True)
                        load.send_signal(signal.SIGINT)
                        try:
                            load.wait(timeout=25)
                        except subprocess.TimeoutExpired:
                            load.terminate()
                            load.wait(timeout=10)
                        raise ProfileStopped('measured decision gate violation')
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(command,timeout)
                    time.sleep(0.01 if host.enabled else 0.05)
                return subprocess.CompletedProcess(command,load.returncode)
            except BaseException:
                if load.poll() is None:
                    load.kill()
                raise
