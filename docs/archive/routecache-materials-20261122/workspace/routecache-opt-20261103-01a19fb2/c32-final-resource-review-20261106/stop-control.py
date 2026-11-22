"""Cooperative cancellation for this diagnostic only; no OS-call interruption."""
import threading
import time


class Cancelled(RuntimeError):
    pass


class StopControl:
    def __init__(self, close, deadline):
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.close = close
        self.deadline = deadline
        self.first_error = None
        self.first_exception = None
        self.secondary_errors = []
        self.events = []
        self.close_thread = None
        self.cleanup_end = None
        self.cancelled_operations = []

    def _event(self, event, **values):
        # Fixed procedure, finite threads and no per-poll/per-file event log.
        if len(self.events) < 256:
            self.events.append(dict(event=event, monotonic=time.monotonic(), **values))

    def fail(self, stage, error):
        if self.is_cancellation(error):
            with self.lock:
                self._event('cancellation_propagated',stage=stage,error=repr(error))
            return
        with self.lock:
            if error is self.first_exception:
                return  # Propagating the original exception is not a secondary error.
            row = dict(stage=stage, error_type=type(error).__name__, error=repr(error),
                       reason=getattr(error, 'reason', None), attempts=getattr(error, 'attempts', None),
                       last_snapshot_present=getattr(error, 'last_snapshot', None) is not None)
            if self.first_error is None:
                self.first_error = row
                self.first_exception = error  # Preserve actual object and untouched raw snapshot.
                self._event('first_error', **row)
            else:
                self.secondary_errors.append(row)
            self.stop.set()
            self._event('cancel_requested', stage=stage)
        self.request_close()

    def is_cancellation(self, error):
        if isinstance(error,Cancelled):return True
        # Only the bound engine's direct scan wrapper denotes cancellation.
        # A history/storage error raised while handling Cancelled remains a
        # genuine failure, even if its context still refers to cancellation.
        if (getattr(error,'reason',None)!='live_inventory_scan_exception'
                or not isinstance(error.__cause__,Cancelled)):
            return False
        from live_inventory_retry_v3 import LiveInventoryFailure
        return isinstance(error,LiveInventoryFailure)

    def secondary(self, stage, error):
        with self.lock:
            row=dict(stage=stage, error_type=type(error).__name__, error=repr(error))
            if self.first_error is None:
                self.first_error=row
                self.first_exception=error
                self.stop.set()
                self._event('first_error',**row)
            self.secondary_errors.append(row)
            self._event('secondary_error', stage=stage, error=repr(error))

    def check(self, stage):
        if self.stop.is_set():
            with self.lock:
                if len(self.cancelled_operations) < 64:
                    self.cancelled_operations.append(stage)
                self._event('operation_cancelled', stage=stage)
            raise Cancelled('Diagnostic cancelled at '+stage)

    def wait(self, seconds):
        return self.stop.wait(seconds)

    def request_close(self):
        with self.lock:
            if self.close_thread is not None:
                return
            # Capture once for the entire cleanup, never once per stage/thread.
            self.cleanup_end = min(self.deadline.end,time.monotonic()+40)
            self._event('close_requested')
            self.close_thread = threading.Thread(target=self._close, name='diagnostic-owned-close', daemon=True)
            self.close_thread.start()

    def cleanup_remaining(self):
        if self.cleanup_end is None:
            raise RuntimeError('Diagnostic cleanup has not started')
        left=min(self.deadline.remaining(cleanup=True),self.cleanup_end-time.monotonic())
        if left<=0:
            raise TimeoutError('Shared original40second diagnostic cleanup deadline exhausted')
        return left

    def _close(self):
        with self.lock:
            self._event('close_started')
        try:
            self.cleanup_remaining()
            self.close()  # Existing exact-owned process/create-time close, never PID-only termination.
        except BaseException as error:
            self.secondary('process_close', error)
        finally:
            with self.lock:
                self._event('close_finished')

    def join(self, thread, stage):
        if thread is None or thread is threading.current_thread() or not thread.is_alive():
            return
        try:
            remaining = self.cleanup_remaining()
            thread.join(timeout=remaining)
            if thread.is_alive():
                raise TimeoutError('Diagnostic thread did not respond by original cleanup deadline: '+stage)
        except BaseException as error:
            self.secondary(stage, error)

    def finish(self, threads=()):
        self.stop.set()
        self.request_close()  # ALWAYS before waiting on any observer/collector thread.
        for stage, thread in threads:
            self.join(thread, stage)
        self.join(self.close_thread, 'process_close_join')

    def snapshot(self):
        with self.lock:
            return dict(first_error=self.first_error, cancellation_requested=self.stop.is_set(),
                        cancelled_operations=list(self.cancelled_operations),
                        secondary_errors=list(self.secondary_errors), events=list(self.events),
                        cleanup_seconds=40,cleanup_end_monotonic=self.cleanup_end,
                        close_thread_alive=self.close_thread.is_alive() if self.close_thread else False,
                        boundary='Cooperative checkpoints only; already-entered synchronous calls are not interrupted.')
