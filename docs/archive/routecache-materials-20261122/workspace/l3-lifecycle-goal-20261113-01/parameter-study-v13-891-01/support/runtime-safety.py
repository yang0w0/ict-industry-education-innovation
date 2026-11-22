"""Injectable clocks and actual-handle cleanup, also exercised without Windows."""
import time


class Budget:
    def __init__(self, wall_start, mono_start, seconds, wall_expiry,
                 wall=time.time, mono=time.monotonic):
        self.wall, self.mono = wall, mono
        self.wall_start, self.mono_start = wall_start, mono_start
        self.wall_deadline = min(wall_start + seconds, wall_expiry)
        self.mono_deadline = mono_start + seconds

    def remaining(self):
        return min(self.wall_deadline - self.wall(), self.mono_deadline - self.mono())

    def snapshot(self):
        return {'wall_start': self.wall_start, 'monotonic_start': self.mono_start,
                'wall_deadline': self.wall_deadline, 'monotonic_deadline': self.mono_deadline,
                'wall_observed': self.wall(), 'monotonic_observed': self.mono(),
                'remaining_seconds': self.remaining(), 'within_budget': self.remaining() >= 0}


def cleanup_created_root(record, terminate_process, terminate_job, wait_handle,
                         poll, remaining):
    """Retain hp for the final audit. A Job0 never substitutes for unassigned-root exit."""
    errors = []
    termination_requested=False
    try:
        if poll(record) is None:
            termination_requested=True
            if record.get('assigned'):
                terminate_job()
            else:
                terminate_process(record['hp'])
    except BaseException as e:
        errors.append('terminate: ' + repr(e))
    try:
        wait_handle(record['hp'], max(0, min(2, remaining())))
    except BaseException as e:
        errors.append('wait: ' + repr(e))
    try:
        code = poll(record)
    except BaseException as e:
        code = None
        errors.append('terminal query: ' + repr(e))
    thread = record.get('ht')
    if thread is not None and not record.get('ht_closed'):
        try:
            thread.Close()
            record['ht_closed'] = True
        except BaseException as e:
            errors.append('thread close: ' + repr(e))
    record['failed_spawn_cleanup'] = {'pid': record.get('pid'), 'assigned': record.get('assigned', False),
            'terminal': code is not None, 'exit_code': code, 'termination_requested':termination_requested,'errors': errors}
    record.setdefault('cleanup_attempts',[]).append(dict(record['failed_spawn_cleanup']))
    return record['failed_spawn_cleanup']


def exhaust_cleanup(actions):
    """A failing diagnostic/query/close cannot skip later cleanup actions."""
    errors = []
    for name, action in actions:
        try:
            action()
        except BaseException as e:
            errors.append({'action': name, 'error': repr(e)})
    return errors
