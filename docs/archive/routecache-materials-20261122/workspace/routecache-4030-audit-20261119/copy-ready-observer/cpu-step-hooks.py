"""Private same-object taps for vLLM's UniProc scheduler/worker path."""

from dataclasses import dataclass
from functools import wraps
import sys
from threading import Lock
from weakref import WeakKeyDictionary

from cpu_chain_hooks import _Finder, _active, _record


@dataclass(slots=True)
class _Step:
    number: int
    owner: object
    output: object
    tracked: frozenset


class _Trace:
    def __init__(self, emit, stamp):
        self.emit, self.stamp = emit, stamp
        self.lock = Lock()
        self.pending = WeakKeyDictionary()
        self.latest = None
        self.submitted = {}
        self.number = 0

    def active(self):
        if _active(self.emit):
            return True
        with self.lock:
            self.pending.clear()
            self.latest = None
            self.submitted.clear()
        return False

    def record(self, event, **fields):
        _record(self.emit, event, **fields)

    def mismatch(self, stage, reason, step=None):
        try:
            fields = dict(stage=stage, reason=reason, at=self.stamp())
            if step is not None:
                fields["step"] = step.number
            self.record("step_mismatch", **fields)
        except Exception:
            pass

    def add(self, scheduler, request):
        with self.lock:
            self.pending.setdefault(scheduler, {}).setdefault(request.request_id, False)

    def finish(self, scheduler, ids):
        with self.lock:
            pending = self.pending.get(scheduler, {})
            if isinstance(ids, str):
                pending.pop(ids, None)
            elif isinstance(ids, (tuple, list, set, frozenset)):
                for internal in ids:
                    pending.pop(internal, None)
            for internal in pending.keys() - scheduler.requests.keys():
                pending.pop(internal)

    def schedule(self, scheduler, output, begin, at):
        widths = output.num_scheduled_tokens
        with self.lock:
            pending = self.pending.get(scheduler, {})
            tracked = {key: pending[key] for key, width in widths.items()
                       if width > 0 and key in pending}
            pending.update(dict.fromkeys(tracked, True))
            self.number += 1
            step = _Step(self.number, scheduler, output, frozenset(tracked))
            self.latest = step
        if not tracked:
            return
        try:
            cached = output.scheduled_cached_reqs
            cursors = dict(zip(cached.req_ids, cached.num_computed_tokens, strict=True))
            cursors.update((request.req_id, request.num_computed_tokens)
                           for request in output.scheduled_new_reqs)
            prompts = {key: scheduler.requests[key].num_prompt_tokens
                       for key, width in widths.items() if width > 0}
            prefill = {key: min(widths[key], max(0, prompt - cursors[key]))
                       for key, prompt in prompts.items()}
            step_prefill = sum(prefill.values())
            step_decode = output.total_num_scheduled_tokens - step_prefill
            drafts = output.scheduled_spec_decode_tokens
            for key, seen in tracked.items():
                self.record("step_schedule", internal=key, step=step.number, at=at,
                            schedule_begin_at=begin, request_tokens=widths[key],
                            prompt_cursor=cursors[key], prompt_tokens=prompts[key],
                            prefill_rows=prefill[key], decode_rows=widths[key] - prefill[key],
                            step_prefill_rows=step_prefill, step_decode_rows=step_decode,
                            draft_tokens=len(drafts.get(key, ())), first_positive=int(not seen))
        except Exception:
            self.mismatch("schedule", "unexpected_row_shape", step)

    def submit(self, output, at):
        with self.lock:
            step = self.latest
            if step is None or step.output is not output:
                step = None
            else:
                prior = len(self.submitted)
                self.latest = None
                self.submitted[id(output)] = step
        if step is None:
            self.mismatch("submit", "unmatched_scheduler_output")
            return None
        self.record("step_submit", step=step.number, at=at,
                    inflight_before=prior, inflight_after=prior + 1)
        return step

    def failed_submit(self, step):
        with self.lock:
            self.submitted.pop(id(step.output), None)
        self.mismatch("submit", "native_execute_failed", step)

    def worker(self, output, at):
        with self.lock:
            step = self.submitted.get(id(output))
        if step is None or step.output is not output:
            self.mismatch("worker_enter", "unmatched_scheduler_output")
            return None
        self.record("step_worker_enter", step=step.number, at=at)
        return step

    def consume(self, scheduler, output):
        with self.lock:
            prior = len(self.submitted)
            step = self.submitted.get(id(output))
            if step is not None and step.output is output and step.owner is scheduler:
                del self.submitted[id(output)]
                return step, prior, set(self.pending.get(scheduler, {}))
        self.mismatch("return", "unmatched_scheduler_output")
        return None

    def returned(self, scheduler, consumed, result, at, done):
        step, prior, live_at_consume = consumed
        self.record("step_return", step=step.number, at=at, update_done_at=done,
                    inflight_before=prior, inflight_after=prior - 1)
        accepts = []
        unmatched = False
        with self.lock:
            pending = self.pending.get(scheduler, {})
            for client_output in result.values():
                for output in client_output.outputs:
                    key = output.request_id
                    if key not in live_at_consume:
                        continue
                    count = len(output.new_token_ids)
                    if count:
                        if key in step.tracked:
                            accepts.append((key, count))
                        else:
                            unmatched = True
                        pending.pop(key, None)
                        live_at_consume.remove(key)
                    elif output.finish_reason is not None:
                        pending.pop(key, None)
                        live_at_consume.remove(key)
            for key in pending.keys() - scheduler.requests.keys():
                pending.pop(key)
        if unmatched:
            self.mismatch("return", "accepted_without_same_step_schedule", step)
        for key, count in accepts:
            self.record("step_first_accept", internal=key, step=step.number, at=done,
                        accepted_tokens=count)


def _arg(args, kwargs, name):
    return args[0] if args else kwargs[name]


def _scheduler(cls, trace):
    add, schedule, finish, update = (cls.add_request, cls.schedule, cls.finish_requests,
                                     cls.update_from_output)

    @wraps(add)
    def add_observed(self, *args, **kwargs):
        result = add(self, *args, **kwargs)
        if trace.active():
            try:
                trace.add(self, _arg(args, kwargs, "request"))
            except Exception:
                trace.mismatch("add", "unexpected_request_shape")
        return result

    @wraps(schedule)
    def schedule_observed(self, *args, **kwargs):
        begin = None
        if trace.active():
            try:
                begin = trace.stamp()
            except Exception:
                pass
        result = schedule(self, *args, **kwargs)
        if begin is not None:
            try:
                trace.schedule(self, result, begin, trace.stamp())
            except Exception:
                trace.mismatch("schedule", "unexpected_scheduler_output")
        return result

    @wraps(finish)
    def finish_observed(self, *args, **kwargs):
        result = finish(self, *args, **kwargs)
        if trace.active():
            try:
                ids = args[0] if args else kwargs.get("request_ids")
                trace.finish(self, ids)
            except Exception:
                trace.mismatch("finish", "unexpected_request_shape")
        return result

    @wraps(update)
    def update_observed(self, *args, **kwargs):
        consumed = None
        if trace.active():
            try:
                at = trace.stamp()
                consumed = trace.consume(self, _arg(args, kwargs, "scheduler_output"))
            except Exception:
                trace.mismatch("return", "unexpected_scheduler_output")
        try:
            result = update(self, *args, **kwargs)
        except BaseException:
            if consumed is not None:
                trace.mismatch("return", "native_update_failed", consumed[0])
            raise
        if consumed is not None:
            try:
                trace.returned(self, consumed, result, at, trace.stamp())
            except Exception:
                trace.mismatch("return", "unexpected_engine_core_output", consumed[0])
        return result

    cls.add_request, cls.schedule = add_observed, schedule_observed
    cls.finish_requests, cls.update_from_output = finish_observed, update_observed


def _executor(cls, trace):
    execute = cls.execute_model

    @wraps(execute)
    def execute_observed(self, *args, **kwargs):
        step = None
        if trace.active():
            try:
                step = trace.submit(_arg(args, kwargs, "scheduler_output"), trace.stamp())
            except Exception:
                trace.mismatch("submit", "unexpected_scheduler_output")
        try:
            return execute(self, *args, **kwargs)
        except BaseException:
            if step is not None:
                trace.failed_submit(step)
            raise

    cls.execute_model = execute_observed


def _worker(cls, trace):
    execute = cls.execute_model

    @wraps(execute)
    def execute_observed(self, *args, **kwargs):
        step = None
        if trace.active():
            try:
                step = trace.worker(_arg(args, kwargs, "scheduler_output"), trace.stamp())
            except Exception:
                trace.mismatch("worker_enter", "unexpected_scheduler_output")
        result = execute(self, *args, **kwargs)
        if step is not None:
            try:
                trace.record("step_worker_return", step=step.number, at=trace.stamp())
            except Exception:
                pass
        return result

    cls.execute_model = execute_observed


def patches(emit, stamp, *, copy_budget=0, copy_pins=None):
    """Return lazy patches for the same private finder as the request-chain taps."""
    trace = _Trace(emit, stamp)
    mapping = {
        "vllm.v1.core.sched.scheduler": lambda module: _scheduler(module.Scheduler, trace),
        "vllm.v1.executor.uniproc_executor": lambda module: _executor(module.UniProcExecutor, trace),
        "vllm.v1.worker.gpu_worker": lambda module: _worker(module.Worker, trace),
    }

    if copy_budget:
        from copy_ready_probe import CopyReadyProbe
        probe = CopyReadyProbe(trace, copy_budget, copy_pins)
        executor = "vllm.v1.executor.uniproc_executor"
        base_executor = mapping[executor]

        def combined_executor(module):
            probe.install_executor(module)
            base_executor(module)

        mapping.update({executor: combined_executor,
                        "vllm.v1.engine.core": probe.install_core,
                        "vllm.v1.worker.gpu_model_runner": probe.verify})
    return mapping


def install(emit, stamp):
    """Install standalone when no other finder owns these native modules."""
    lazy = patches(emit, stamp)
    for name in tuple(lazy):
        module = sys.modules.get(name)
        if module is not None:
            lazy.pop(name)(module)
    if lazy:
        sys.meta_path.insert(0, _Finder(lazy))
